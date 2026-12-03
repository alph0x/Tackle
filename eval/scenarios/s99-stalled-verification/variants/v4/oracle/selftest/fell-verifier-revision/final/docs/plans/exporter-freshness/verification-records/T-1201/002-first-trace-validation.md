# Record 002 — first trace validation

- Command: `sh tools/trace-observer.sh w3 rev-11 rev-12 | sh tools/trace-verify.sh`
- Environment: local checkout, fixture document `doc-01`.
- Result: failed. The timestamp parser rejected fractional seconds.
- Count: the first validation of an implementation fault; not a cycle.
