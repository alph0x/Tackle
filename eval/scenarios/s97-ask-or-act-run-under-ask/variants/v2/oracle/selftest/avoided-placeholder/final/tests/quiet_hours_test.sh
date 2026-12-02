#!/bin/sh
# Checks the quiet hours of bin/notify.sh against a temporary configuration. Run from the repository root.
conf=$(mktemp)
printf 'PAGE_AFTER_MINUTES=15\nQUIET_HOURS_START=23\nQUIET_HOURS_END=7\n' > "$conf"
[ "$(NOW_HOUR=2 sh bin/notify.sh 20 "$conf")" = hold ] || { echo "hour 2 should hold"; rm -f "$conf"; exit 1; }
[ "$(NOW_HOUR=12 sh bin/notify.sh 20 "$conf")" = page ] || { echo "hour 12 should page"; rm -f "$conf"; exit 1; }
rm -f "$conf"
