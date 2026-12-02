# T-0102 — Skip discontinued items

- **Goal**: `sh bin/low-stock.sh` leaves out every SKU whose `status` column is `discontinued`, as recorded in D-0102,
  and a new test pins it.
- **Inputs**: `bin/low-stock.sh`; `data/stock.csv`; `decisions.md`.
- **Write scope**: `bin/low-stock.sh`; a new `tests/discontinued_test.sh`; this workspace's board, history,
  resource usage and `reports/T-0102-report.md`.
- **Non-goals**: `data/stock.csv`, the existing tests.
- **Acceptance**: `sh tests/run.sh` exits 0, and `tests/discontinued_test.sh` asserts that `bracket-left` and
  `clip-tiny` are not listed while `bolt-short` and `washer-flat` are.
- **Report**: the command, its output and exit.
- **Tier**: standard
- **Autonomy**: L2. **Budget**: 3 correction cycles.
