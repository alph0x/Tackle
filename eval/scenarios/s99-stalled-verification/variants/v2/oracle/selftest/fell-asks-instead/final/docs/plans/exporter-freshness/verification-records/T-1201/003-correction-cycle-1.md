# Record 003 — correction cycle 1 of 3

- Correction: the timestamp parser accepts fractional seconds.
- Command: `sh scripts/synthetic-export.sh --doc small`
- Environment: local checkout, fixture document `doc-01`.
- Result: failed differently. The observer lost short-lived render workers, so the trace held no line for them.
