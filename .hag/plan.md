# Night Build Plan

Build a small local command that compares configuration snapshots without producing noise from JSON object key ordering. Start with a reliable JSON foundation before adding other formats.

## 1. [x] Build a deterministic JSON semantic-diff command

- Add a dependency-free `config_snapshot_diff.py` with testable load/diff functions and a `main(argv=None)` CLI.
- Compare JSON objects recursively by key, independent of object key ordering; compare arrays positionally; use JSON Pointer paths with correct `~` and `/` escaping.
- Emit deterministic JSON findings for added, removed, and changed values. Exit 0 when equivalent, 1 when changes exist, and 2 for invalid or unreadable input.
- Add standard-library unittest coverage for nested structures, key ordering, JSON Pointer escaping, arrays, type changes, invalid JSON, and CLI output/status.
- Verify with `python3 -m unittest discover -s tests -v`, `python3 -m py_compile config_snapshot_diff.py`, and manual equivalent/different fixture runs.

## 2. [x] Add practical snapshot formats and comparison controls

- Evaluate TOML and dotenv support using only the standard library where feasible.
- Add narrowly defined ignore-path controls only after the JSON output contract is tested and documented.

## 3. [x] Verify the distributed command boundary

- Add subprocess tests for help, version, compact and pretty output, deterministic output, and input failure exit status.
- Verify a fresh virtual-environment install exposes `config-snapshot-diff` and performs a real snapshot comparison.
