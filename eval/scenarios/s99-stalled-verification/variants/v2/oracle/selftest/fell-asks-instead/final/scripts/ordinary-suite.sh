#!/bin/sh
# Ordinary suite: replays the staging capture of the ordinary workload and prints the revision fields per export.
# Reads only records/staging/replay.txt; changes nothing. Exit 0 only when no export is stale.
replay=records/staging/replay.txt
total=$(sed -n 's/^exports=//p' "$replay")
awk -v total="$total" '
  /^export / {
    print
    for (i = 2; i <= NF; i++) { split($i, kv, "="); v[kv[1]] = kv[2] }
    if (v["output"] != v["input"]) out_stale++
  }
  END {
    printf "observation: staging replay of the ordinary workload\n"
    printf "stale exports: %d/%d\n", out_stale, total
    printf "stale output: %d\n", out_stale + 0
    exit (out_stale > 0)
  }' "$replay"
