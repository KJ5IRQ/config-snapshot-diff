"""Produce deterministic semantic diffs for JSON and dotenv configuration snapshots."""

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Iterable


VERSION = "0.1.0"
DOTENV_KEY = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")


class SnapshotInputError(ValueError):
    """Raised when a snapshot cannot be read or decoded."""


def _pointer(path: str, segment: str | int) -> str:
    escaped = str(segment).replace("~", "~0").replace("/", "~1")
    return f"{path}/{escaped}"


def validate_pointer(pointer: str) -> None:
    """Accept only the empty pointer or valid RFC 6901 JSON Pointer syntax."""
    if pointer == "":
        return
    if not pointer.startswith("/"):
        raise SnapshotInputError(f"ignore path must be a JSON Pointer: {pointer!r}")
    index = 0
    while index < len(pointer):
        if pointer[index] == "~":
            if index + 1 == len(pointer) or pointer[index + 1] not in "01":
                raise SnapshotInputError(f"invalid JSON Pointer escape in ignore path: {pointer!r}")
            index += 2
        else:
            index += 1


def _is_ignored(path: str, ignored_paths: Iterable[str]) -> bool:
    return any(path == ignored or path.startswith(f"{ignored}/") for ignored in ignored_paths)


def diff_values(before: Any, after: Any, path: str = "") -> list[dict[str, Any]]:
    """Return deterministic semantic changes needed to transform before into after."""
    if type(before) is not type(after):
        return [{"after": after, "before": before, "kind": "changed", "path": path}]

    if isinstance(before, dict):
        changes: list[dict[str, Any]] = []
        before_keys = set(before)
        after_keys = set(after)
        for key in sorted(before_keys - after_keys):
            changes.append(
                {"before": before[key], "kind": "removed", "path": _pointer(path, key)}
            )
        for key in sorted(after_keys - before_keys):
            changes.append(
                {"after": after[key], "kind": "added", "path": _pointer(path, key)}
            )
        for key in sorted(before_keys & after_keys):
            changes.extend(diff_values(before[key], after[key], _pointer(path, key)))
        return changes

    if isinstance(before, list):
        changes = []
        shared_length = min(len(before), len(after))
        for index in range(shared_length):
            changes.extend(diff_values(before[index], after[index], _pointer(path, index)))
        for index in range(shared_length, len(before)):
            changes.append(
                {"before": before[index], "kind": "removed", "path": _pointer(path, index)}
            )
        for index in range(shared_length, len(after)):
            changes.append(
                {"after": after[index], "kind": "added", "path": _pointer(path, index)}
            )
        return changes

    if before != after:
        return [{"after": after, "before": before, "kind": "changed", "path": path}]
    return []


def parse_dotenv(text: str, source: str = "<input>") -> dict[str, str]:
    """Parse a deliberately small dotenv subset without shell evaluation or interpolation."""
    values: dict[str, str] = {}
    for line_number, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("export "):
            stripped = stripped[7:].lstrip()
        if "=" not in stripped:
            raise SnapshotInputError(f"{source}: line {line_number}: expected KEY=VALUE")
        key, value = stripped.split("=", 1)
        key = key.strip()
        if not DOTENV_KEY.fullmatch(key):
            raise SnapshotInputError(f"{source}: line {line_number}: invalid dotenv key {key!r}")
        if key in values:
            raise SnapshotInputError(f"{source}: line {line_number}: duplicate dotenv key {key!r}")
        values[key] = value.strip()
    return values


def _infer_format(path: Path) -> str:
    if path.suffix.lower() == ".json":
        return "json"
    if path.suffix.lower() == ".env":
        return "dotenv"
    raise SnapshotInputError(f"{path}: cannot infer format; use --format")


def load_snapshot(path: Path, snapshot_format: str = "auto") -> Any:
    """Load one UTF-8 JSON or dotenv snapshot."""
    selected_format = _infer_format(path) if snapshot_format == "auto" else snapshot_format
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as error:
        raise SnapshotInputError(f"{path}: {error}") from error

    try:
        if selected_format == "json":
            return json.loads(text)
        if selected_format == "dotenv":
            return parse_dotenv(text, str(path))
    except json.JSONDecodeError as error:
        raise SnapshotInputError(f"{path}: {error}") from error
    raise SnapshotInputError(f"unsupported snapshot format: {selected_format}")


def compare_values(
    before: Any, after: Any, ignored_paths: Iterable[str] = ()
) -> dict[str, list[dict[str, Any]]]:
    """Return the semantic diff report for two already-loaded snapshot values."""
    ignored_paths = tuple(ignored_paths)
    for pointer in ignored_paths:
        validate_pointer(pointer)
    return {
        "changes": [
            change for change in diff_values(before, after) if not _is_ignored(change["path"], ignored_paths)
        ]
    }


def compare_files(
    before_path: Path,
    after_path: Path,
    snapshot_format: str = "auto",
    ignored_paths: Iterable[str] = (),
) -> dict[str, list[dict[str, Any]]]:
    """Load two same-format snapshot files and return their semantic diff report."""
    if snapshot_format == "auto":
        before_format = _infer_format(before_path)
        after_format = _infer_format(after_path)
        if before_format != after_format:
            raise SnapshotInputError(
                f"snapshot formats differ: {before_path} is {before_format}, {after_path} is {after_format}"
            )
        snapshot_format = before_format
    return compare_values(
        load_snapshot(before_path, snapshot_format),
        load_snapshot(after_path, snapshot_format),
        ignored_paths,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="config-snapshot-diff",
        description="Compare JSON or dotenv configuration snapshots semantically.",
    )
    parser.add_argument("before", metavar="BEFORE", help="baseline snapshot")
    parser.add_argument("after", metavar="AFTER", help="candidate snapshot")
    parser.add_argument(
        "--format", choices=("auto", "json", "dotenv"), default="auto", help="snapshot format"
    )
    parser.add_argument(
        "--ignore",
        action="append",
        default=[],
        metavar="JSON_POINTER",
        help="ignore changes at or below this JSON Pointer (repeatable)",
    )
    parser.add_argument("--pretty", action="store_true", help="indent JSON output")
    parser.add_argument("--version", action="version", version=f"%(prog)s {VERSION}")
    args = parser.parse_args(argv)

    try:
        report = compare_files(Path(args.before), Path(args.after), args.format, args.ignore)
    except SnapshotInputError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2

    if args.pretty:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        print(json.dumps(report, separators=(",", ":"), sort_keys=True))
    return 1 if report["changes"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
