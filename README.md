# config-snapshot-diff

A dependency-free command for deterministic semantic diffs of JSON configuration
snapshots. It ignores JSON object key ordering while preserving array order, so it
reports configuration changes rather than serialization noise.

## Run

```sh
python config_snapshot_diff.py before.json after.json
# or
python -m pip install .
config-snapshot-diff --pretty before.json after.json
```

Output is a JSON object with a `changes` array. Each change has a JSON Pointer
`path` and one of these forms:

- `{"kind":"added","path":"/feature","after":true}`
- `{"kind":"removed","path":"/feature","before":true}`
- `{"kind":"changed","path":"/port","before":80,"after":443}`

Object keys are visited in sorted order for deterministic output. Arrays are
compared by position; reordering an array is a change. JSON Pointer path segments
escape `~` as `~0` and `/` as `~1`.

## Exit codes

- `0`: snapshots are semantically equivalent.
- `1`: one or more changes were found.
- `2`: an input file could not be read or parsed as JSON.
