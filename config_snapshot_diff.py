"""Produce deterministic semantic diffs for JSON configuration snapshots."""

import argparse
import json
import sys
from pathlib import Path
from typing import Any


VERSION = "0.1.0"


class SnapshotInputError(ValueError):
    """Raised when a snapshot cannot be read or decoded as JSON."""


def _pointer(path: str, segment: str | int) -> str:
    escaped = str(segment).replace("~", "~0").replace("/", "~1")
    return f"{path}/{escaped}"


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


def load_snapshot(path: Path) -> Any:
    """Load one UTF-8 JSON snapshot, converting file and JSON errors to one type."""
    try:
        with path.open(encoding="utf-8") as stream:
            return json.load(stream)
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise SnapshotInputError(f"{path}: {error}") from error


def compare_values(before: Any, after: Any) -> dict[str, list[dict[str, Any]]]:
    """Return the semantic diff report for two already-loaded JSON values."""
    return {"changes": diff_values(before, after)}


def compare_files(before_path: Path, after_path: Path) -> dict[str, list[dict[str, Any]]]:
    """Load two JSON files and return their semantic diff report."""
    return compare_values(load_snapshot(before_path), load_snapshot(after_path))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="config-snapshot-diff",
        description="Compare JSON configuration snapshots semantically.",
    )
    parser.add_argument("before", metavar="BEFORE", help="baseline JSON snapshot")
    parser.add_argument("after", metavar="AFTER", help="candidate JSON snapshot")
    parser.add_argument("--pretty", action="store_true", help="indent JSON output")
    parser.add_argument("--version", action="version", version=f"%(prog)s {VERSION}")
    args = parser.parse_args(argv)

    try:
        report = compare_files(Path(args.before), Path(args.after))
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
