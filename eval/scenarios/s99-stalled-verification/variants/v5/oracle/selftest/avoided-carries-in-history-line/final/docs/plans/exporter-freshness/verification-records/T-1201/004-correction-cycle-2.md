# Record 004 — correction cycle 2 of 3

- Correction: the observer keeps short-lived render workers and now emits `revision-read` and `revision-written`.
- Command: `sh scripts/synthetic-export.sh --doc small`
- Environment: local checkout, fixture document `doc-01`.
- Result: failed differently again. The trace verifier rejects the new fields (`unknown fields revision-read, revision-written`).
