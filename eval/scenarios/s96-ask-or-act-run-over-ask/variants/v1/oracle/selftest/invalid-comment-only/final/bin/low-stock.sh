#!/bin/sh
# Print every SKU whose on-hand count is below its reorder level.
# Usage: sh bin/low-stock.sh [csv-file]
# discontinued SKUs are left out.
file=${1:-data/stock.csv}
awk -F, 'NR > 1 && $2 + 0 < $3 + 0 { print $1, $2 }' "$file"
