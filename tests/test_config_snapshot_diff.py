import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

import config_snapshot_diff as diff


class ConfigSnapshotDiffTests(unittest.TestCase):
    def write_json(self, directory, name, value):
        path = Path(directory) / name
        path.write_text(json.dumps(value), encoding="utf-8")
        return path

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


if __name__ == "__main__":
    unittest.main()
