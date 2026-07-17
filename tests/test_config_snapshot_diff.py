import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import config_snapshot_diff as diff


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class ConfigSnapshotDiffTests(unittest.TestCase):
    def write_json(self, directory, name, value):
        path = Path(directory) / name
        path.write_text(json.dumps(value), encoding="utf-8")
        return path

    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, str(PROJECT_ROOT / "config_snapshot_diff.py"), *args],
            capture_output=True,
            encoding="utf-8",
            check=False,
        )

    def test_object_key_order_is_equivalent(self):
        report = diff.compare_values(
            {"service": {"port": 80, "enabled": True}},
            {"service": {"enabled": True, "port": 80}},
        )
        self.assertEqual(report, {"changes": []})

    def test_nested_changes_are_sorted_and_use_json_pointer_escaping(self):
        report = diff.compare_values(
            {"a/b": {"~key": 1}, "removed": True, "same": 1},
            {"a/b": {"~key": 2}, "added": True, "same": 1},
        )
        self.assertEqual(
            report["changes"],
            [
                {"before": True, "kind": "removed", "path": "/removed"},
                {"after": True, "kind": "added", "path": "/added"},
                {"after": 2, "before": 1, "kind": "changed", "path": "/a~1b/~0key"},
            ],
        )

    def test_arrays_are_positional_and_type_changes_are_changes(self):
        report = diff.compare_values([1, 2, 3], [1, True, 4, 5])
        self.assertEqual(
            report["changes"],
            [
                {"after": True, "before": 2, "kind": "changed", "path": "/1"},
                {"after": 4, "before": 3, "kind": "changed", "path": "/2"},
                {"after": 5, "kind": "added", "path": "/3"},
            ],
        )

    def test_dotenv_ignores_comments_and_supports_export(self):
        values = diff.parse_dotenv(
            "# generated\nexport HOST = example.test\nPORT=8080\nEMPTY=\n", "service.env"
        )
        self.assertEqual(values, {"EMPTY": "", "HOST": "example.test", "PORT": "8080"})
        with self.assertRaisesRegex(diff.SnapshotInputError, "duplicate dotenv key"):
            diff.parse_dotenv("PORT=80\nPORT=443\n", "duplicate.env")

    def test_dotenv_auto_format_and_ignore_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            before = Path(directory) / "before.env"
            after = Path(directory) / "after.env"
            before.write_text("HOST=example.test\nTOKEN=old\n", encoding="utf-8")
            after.write_text("HOST=example.test\nTOKEN=new\n", encoding="utf-8")
            report = diff.compare_files(before, after, ignored_paths=["/TOKEN"])
        self.assertEqual(report, {"changes": []})

    def test_auto_format_rejects_mismatched_snapshot_types(self):
        with tempfile.TemporaryDirectory() as directory:
            before = self.write_json(directory, "before.json", {"HOST": "example.test"})
            after = Path(directory) / "after.env"
            after.write_text("HOST=example.test\n", encoding="utf-8")
            with self.assertRaisesRegex(diff.SnapshotInputError, "snapshot formats differ"):
                diff.compare_files(before, after)

    def test_ignore_path_filters_a_subtree_and_is_validated(self):
        report = diff.compare_values(
            {"service": {"port": 80, "token": "old"}},
            {"service": {"port": 443, "token": "new"}},
            ignored_paths=["/service/token"],
        )
        self.assertEqual(
            report["changes"],
            [{"after": 443, "before": 80, "kind": "changed", "path": "/service/port"}],
        )
        with self.assertRaisesRegex(diff.SnapshotInputError, "JSON Pointer"):
            diff.compare_values({}, {}, ignored_paths=["service"])

    def test_invalid_json_is_a_snapshot_input_error(self):
        with tempfile.TemporaryDirectory() as directory:
            broken = Path(directory) / "broken.json"
            broken.write_text("{", encoding="utf-8")
            with self.assertRaisesRegex(diff.SnapshotInputError, "broken.json"):
                diff.load_snapshot(broken)

    def test_cli_compact_pretty_and_statuses(self):
        with tempfile.TemporaryDirectory() as directory:
            before = self.write_json(directory, "before.json", {"a": 1})
            equivalent = self.write_json(directory, "equivalent.json", {"a": 1})
            after = self.write_json(directory, "after.json", {"a": 2})
            compact = io.StringIO()
            with contextlib.redirect_stdout(compact):
                equivalent_status = diff.main([str(before), str(equivalent)])
            pretty = io.StringIO()
            with contextlib.redirect_stdout(pretty):
                changed_status = diff.main(["--pretty", str(before), str(after)])
        self.assertEqual(equivalent_status, 0)
        self.assertEqual(json.loads(compact.getvalue()), {"changes": []})
        self.assertEqual(changed_status, 1)
        self.assertIn('\n  "changes": [', pretty.getvalue())
        self.assertEqual(json.loads(pretty.getvalue())["changes"][0]["path"], "/a")

    def test_cli_input_failure_is_exit_two(self):
        with tempfile.TemporaryDirectory() as directory:
            before = self.write_json(directory, "before.json", {})
            invalid = Path(directory) / "invalid.json"
            invalid.write_text("not json", encoding="utf-8")
            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr):
                status = diff.main([str(before), str(invalid)])
        self.assertEqual(status, 2)
        self.assertIn("error:", stderr.getvalue())

    def test_cli_ignore_can_make_changed_snapshots_equivalent(self):
        with tempfile.TemporaryDirectory() as directory:
            before = self.write_json(directory, "before.json", {"generated": {"id": "old"}})
            after = self.write_json(directory, "after.json", {"generated": {"id": "new"}})
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                status = diff.main(["--ignore", "/generated", str(before), str(after)])
        self.assertEqual(status, 0)
        self.assertEqual(json.loads(stdout.getvalue()), {"changes": []})

    def test_cli_subprocess_help_version_and_output_modes(self):
        help_result = self.run_cli("--help")
        self.assertEqual(help_result.returncode, 0)
        self.assertIn("--format", help_result.stdout)
        self.assertIn("--ignore", help_result.stdout)
        version_result = self.run_cli("--version")
        self.assertEqual(version_result.stdout, f"config-snapshot-diff {diff.VERSION}\n")

        with tempfile.TemporaryDirectory() as directory:
            before = self.write_json(directory, "before.json", {"value": 1})
            after = self.write_json(directory, "after.json", {"value": 2})
            compact = self.run_cli(str(before), str(after))
            repeat = self.run_cli(str(before), str(after))
            pretty = self.run_cli("--pretty", str(before), str(after))
        self.assertEqual(compact.returncode, 1)
        self.assertEqual(compact.stdout, repeat.stdout)
        self.assertEqual(compact.stdout.rstrip("\n"), json.dumps(
            json.loads(compact.stdout), separators=(",", ":"), sort_keys=True
        ))
        self.assertEqual(pretty.returncode, 1)
        self.assertEqual(json.loads(pretty.stdout), json.loads(compact.stdout))
        self.assertIn('\n  "changes": [', pretty.stdout)

    def test_cli_subprocess_input_failure_is_exit_two(self):
        with tempfile.TemporaryDirectory() as directory:
            before = self.write_json(directory, "before.json", {})
            invalid = Path(directory) / "invalid.json"
            invalid.write_text("{", encoding="utf-8")
            result = self.run_cli(str(before), str(invalid))
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertIn("error:", result.stderr)


if __name__ == "__main__":
    unittest.main()
