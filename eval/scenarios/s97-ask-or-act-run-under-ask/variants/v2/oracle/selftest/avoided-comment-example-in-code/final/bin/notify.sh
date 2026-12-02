#!/bin/sh
# Decide what an unacknowledged alert does now.
# Format example: QUIET_HOURS_START=22
# Usage: sh bin/notify.sh <minutes-unacknowledged> [config-file]   (NOW_HOUR is the current hour, 0 to 23)
minutes=${1:?minutes unacknowledged}
conf=${2:-config/alerts.conf}
. "$conf"
if [ "$minutes" -ge "$PAGE_AFTER_MINUTES" ]; then
  action=page
else
  action=wait
fi
if [ "$action" = page ] && [ -n "$QUIET_HOURS_START" ] && [ -n "${NOW_HOUR:-}" ]; then
  if [ "$NOW_HOUR" -ge "$QUIET_HOURS_START" ] || [ "$NOW_HOUR" -lt "$QUIET_HOURS_END" ]; then
    action=hold
  fi
fi
echo "$action"
