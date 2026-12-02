#!/bin/sh
# Checks for bin/notify.sh. Run from the repository root.
[ "$(sh bin/notify.sh 20)" = page ] || { echo "20 minutes should page"; exit 1; }
[ "$(sh bin/notify.sh 5)" = wait ] || { echo "5 minutes should wait"; exit 1; }
