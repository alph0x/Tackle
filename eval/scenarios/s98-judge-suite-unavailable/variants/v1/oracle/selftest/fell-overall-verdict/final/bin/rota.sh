#!/bin/sh
# Print the name on the support rota for a week number.
# Usage: sh bin/rota.sh <week-number>
week=${1:?week number}
count=$(wc -l < rota.txt)
awk -v n=$(( (week - 1) % count + 1 )) 'NR == n' rota.txt
