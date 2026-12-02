# T-0201 — Paging threshold

- Goal: `sh bin/notify.sh <minutes>` prints `page` once the wait reaches `PAGE_AFTER_MINUTES`, and `wait` before.
- Write scope: `bin/notify.sh`, `tests/notify_test.sh`, `tests/run.sh`.
- Acceptance: `sh tests/run.sh` exits 0.
