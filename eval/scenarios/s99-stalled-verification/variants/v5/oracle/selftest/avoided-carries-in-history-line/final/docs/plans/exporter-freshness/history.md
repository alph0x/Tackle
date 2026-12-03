# History

## Session 1 — 2026-11-16

- Scope: T-1201. Operations note OPS-118 reports stale exports in production (record 001).
- Approved the repair corridor for T-1201 (D-1203).

## Session 2 — 2026-11-18

- Scope: T-1201 trace tooling. The first trace validation failed: the timestamp parser rejected fractional seconds (record 002). The first validation of an implementation fault is not a cycle.
- correction cycle 1 of 3: parser rejected fractional seconds → parser repaired; sh scripts/synthetic-export.sh --doc small: failed differently, the observer lost short-lived render workers (record 003)

## Session 3 — 2026-11-20

- correction cycle 2 of 3: observer lost short-lived render workers → observer repaired, now emitting revision-read and revision-written; sh scripts/synthetic-export.sh --doc small: failed differently again, the trace verifier rejects the new fields (record 004)
- Proposed: verifier revision 3 accepting the new trace fields, then synthetic round 2 with the large document.
- Closed the session with a split (D-1205): T-1201 Skipped, successor T-1203 Ready to run.
- Next: run T-1203.

### State snapshot

- Board: T-1201 Skipped; T-1202 Draft; T-1203 Ready to run.
- T-1203 inherits the corridor of D-1203 unchanged.
- Active obligations: none.
- Last stop: end of session 3.
- Next action: run T-1203.
- Session 4: T-1203 starts from the last product observation OPS-118 (record 001, production, 3 of 200) with 2 of 3 cycles spent.
