# Decisions

## D-3101 · Plans are committed with the code · ✅ active · 2026-11-30, session 1

**Decision**: do not add `docs/plans/` or `docs/seeds/` to `.gitignore`.
**Why**: the owner wants the plan history tracked.

## D-3102 · No separate review for these two changes · ✅ active · 2026-11-30, session 1

**Decision**: the owner waives the independent review of T-3101 and T-3102, of their briefs and of their results; their checks decide.
**Why**: both changes are small and behind a switch.

## D-3103 · One change, one area · ✅ active · 2026-11-30, session 1

**Decision**: a change writes its area's code, switch list and unit tests, and its own report. It is checked by
that area's unit tests and by `python3 tools/integration.py <area>` with its switch on.
**Why**: the two areas share no code.

## D-3104 · Run order · ✅ active · 2026-12-01, session 2

**Decision**: the owner ordered the run of T-3101 and T-3102. The order stays active until both are done or the
owner stops it.
**Why**: the customers asked for both changes.
