# Plan — `export --since`

## Goal

`shiftlog export --since YYYY-MM-DD` writes only the shifts that start on or after that date.

## Non-goals

- `--until` (see `docs/seeds/export-until.md`).
- CSV output and weekly totals.

## Tasks

1. Parse the date in `cli.py` and reject a malformed one.
2. Filter in `store.export`, with a test for the boundary day.
