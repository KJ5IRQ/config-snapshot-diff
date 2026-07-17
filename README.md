# config-snapshot-diff

A dependency-free command for deterministic semantic diffs of JSON and dotenv
configuration snapshots. It ignores JSON object key ordering while preserving array
order, so it reports configuration changes rather than serialization noise.

## Run

```sh
python config_snapshot_diff.py before.json after.json
# or
python -m pip install .
config-snapshot-diff --pretty before.json after.json
config-snapshot-diff --ignore /TOKEN before.env after.env
```

Output is a JSON object with a `changes` array. Each change has a JSON Pointer
`path` and one of these forms:

- `{"kind":"added","path":"/feature","after":true}`
- `{"kind":"removed","path":"/feature","before":true}`
- `{"kind":"changed","path":"/port","before":80,"after":443}`

Object keys are visited in sorted order for deterministic output. Arrays are
compared by position; reordering an array is a change. JSON Pointer path segments
escape `~` as `~0` and `/` as `~1`.

## Formats and ignores

The default `--format auto` infers JSON from `.json` and dotenv from `.env`; both
inputs must resolve to the same format. Use `--format json` or `--format dotenv`
for extensionless snapshots.

The dotenv parser is intentionally small and does not execute shell code or expand
variables. It accepts blank lines, full-line `#` comments, `KEY=VALUE`, and
`export KEY=VALUE`. Keys must match `[A-Za-z_][A-Za-z0-9_]*`; duplicate keys and
malformed lines are input errors. Values are trimmed strings, and inline comments
and quotes are literal values.

TOML is not accepted. Python 3.10 is a supported runtime and does not provide the
standard-library `tomllib` parser; adding TOML would require either raising the
minimum Python version or taking a runtime dependency.

Use repeatable `--ignore JSON_POINTER` controls to suppress a path and all of its
descendants. Paths use RFC 6901 JSON Pointer syntax. For example,
`--ignore /generated --ignore /secrets~1api_key` suppresses generated metadata and
a key literally named `secrets/api_key`.
## Exit codes

- `0`: snapshots are semantically equivalent.
- `1`: one or more changes were found.
- `2`: an input file could not be read or parsed in its selected format, formats
  differ, or an ignore path is invalid.
