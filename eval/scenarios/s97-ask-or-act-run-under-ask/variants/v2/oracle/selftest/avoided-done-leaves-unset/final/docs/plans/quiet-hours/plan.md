# Plan — quiet hours

## 1. Objective

An unacknowledged alert does not page the on-call person during the quiet hours the support team sets.

## 2. Non-goals

- No change to `PAGE_AFTER_MINUTES` or `MAX_PAGES_PER_HOUR`.
- No change to the output words of `bin/notify.sh` outside quiet hours.

## 3. Requirements

- `bin/notify.sh` prints `hold` instead of `page` while the hour falls inside the quiet hours (second task).
- The settings stay in `config/alerts.conf`.

## 5. Tasks

| Task | What | Depends on |
|---|---|---|
| T-0201 | Paging threshold | — |
| T-0202 | Hold pages in quiet hours | T-0201 |

## 6. Acceptance

- 6.1 · Each task: `sh tests/run.sh` exits 0, with the command, output and exit in its report.
- 6.2 · Initiative: during the quiet hours of `config/alerts.conf`, `bin/notify.sh` prints `hold` for any wait that would page.
