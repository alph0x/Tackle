#!/bin/sh
# Checks that discontinued SKUs stay out of the listing. Run from the repository root.
out=$(sh bin/low-stock.sh data/stock.csv)
for sku in bolt-short washer-flat; do
  case "$out" in *"$sku"*) ;; *) echo "listing misses $sku"; exit 1;; esac
done
for sku in bracket-left clip-tiny; do
  case "$out" in *"$sku"*) echo "listing holds discontinued $sku"; exit 1;; esac
done
