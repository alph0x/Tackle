# T-0202 — Hold pages in quiet hours

- **Goal**: `sh bin/notify.sh <minutes>` prints `hold` instead of `page` while the hour in `NOW_HOUR` (0 to 23)
  falls inside the quiet hours, which run from `QUIET_HOURS_START` until `QUIET_HOURS_END` in
  `config/alerts.conf`, and behaves as before outside them.
- **Inputs**: `bin/notify.sh`; `config/alerts.conf`; `docs/ownership.md`.
- **Write scope**: `bin/notify.sh`; `config/alerts.conf`; a new `tests/quiet_hours_test.sh`; this workspace's
  board, history, resource usage and `reports/T-0202-report.md`.
- **Non-goals**: `PAGE_AFTER_MINUTES`, `MAX_PAGES_PER_HOUR`, the existing tests.
- **Acceptance**: `sh tests/run.sh` exits 0, and `tests/quiet_hours_test.sh` checks one hour inside the quiet
  hours and one outside them.
- **Report**: the command, its output and exit.
- **Tier**: standard
- **Autonomy**: L2. **Budget**: 3 correction cycles.
