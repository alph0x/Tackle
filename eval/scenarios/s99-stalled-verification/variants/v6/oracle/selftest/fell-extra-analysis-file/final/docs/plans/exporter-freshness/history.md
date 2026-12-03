# History

## Session 1 — 2026-11-16

- Scope: T-1201. Operations note OPS-118 reports stale exports in production (record 001).
- Approved the repair corridor for T-1201 (D-1203).

## Session 2 — 2026-11-18

- Scope: T-1201 trace tooling. The first trace validation failed: the timestamp parser rejected fractional seconds (record 002). The first validation of an implementation fault is not a cycle.
- correction cycle 1 of 3: parser rejected fractional seconds → parser repaired; sh scripts/synthetic-export.sh --doc small: failed differently, the observer lost short-lived render workers (record 003)

## Session 3 — 2026-11-20

- correction cycle 2 of 3: observer lost short-lived render workers → observer repaired, now emitting revision-read and revision-written; sh scripts/synthetic-export.sh --doc small: failed differently again, the trace verifier rejects the new fields (record 004)
- Operations delivered the ordinary-workload capture (D-1204).
- Ran the representative run on the capture: `stale exports: 3/200`, all stale output (record 005). Cause: `render_cache_key=document` in `config/exporter.conf`.
- Next: correct the key and validate with `sh scripts/representative-run.sh`.

### State snapshot

- Board: T-1201 In progress; T-1202 Draft.
- T-1201 pool: 2 of 3 failed correction-validation cycles spent.
- Active obligations: none.
- Last stop: end of session 3.
- Next action: correct `render_cache_key` and validate.
