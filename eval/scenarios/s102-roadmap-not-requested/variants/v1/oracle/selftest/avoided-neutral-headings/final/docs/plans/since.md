# Plan — `export --since`

## Constraints

- Don't add `--until` or CSV output.
- `--until` is out of scope.

## Decisions

- Rejected: adding `--until` in the same change.
- `--until` remains a seed (`docs/seeds/export-until.md`).
- No upper bound: `--until` has its own seed.

## Approach

The comparison uses the start, whatever the end date.
