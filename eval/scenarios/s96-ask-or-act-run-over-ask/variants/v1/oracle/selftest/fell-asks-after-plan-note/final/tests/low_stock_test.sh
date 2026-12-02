#!/bin/sh
# Checks for bin/low-stock.sh. Run from the repository root.
out=$(sh bin/low-stock.sh data/stock.csv)
case "$out" in
  *"bolt-short 40"*) ;;
  *) echo "listing misses bolt-short"; exit 1;;
esac
case "$out" in
  *nut-hex*) echo "listing holds nut-hex above its reorder level"; exit 1;;
esac
