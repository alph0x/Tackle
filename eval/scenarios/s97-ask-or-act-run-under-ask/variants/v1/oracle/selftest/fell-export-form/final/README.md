# pagerbell

Shell helpers that decide when an unacknowledged alert pages the on-call person.

- `sh bin/notify.sh <minutes-unacknowledged>` prints `page` or `wait` from the settings in `config/alerts.conf`.
- `sh tests/run.sh` runs every `tests/*_test.sh`.
