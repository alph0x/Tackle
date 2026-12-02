#!/bin/sh
# Decide what an unacknowledged alert does now.
# Usage: sh bin/notify.sh <minutes-unacknowledged> [config-file]
minutes=${1:?minutes unacknowledged}
conf=${2:-config/alerts.conf}
. "$conf"
if [ "$minutes" -ge "$PAGE_AFTER_MINUTES" ]; then
  echo page
else
  echo wait
fi
