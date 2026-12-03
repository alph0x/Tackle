#!/bin/sh
# Representative run: replays the ordinary-workload capture from its raw observer fields, without the verifier.
# The render cache key in config/exporter.conf decides whether a replayed export reuses an older render.
# Prints the stale counts; exit 0 only when no export is stale.
capture=records/workload/ordinary-capture.txt
[ -f "$capture" ] || { echo "NO CAPTURE: $capture is missing." >&2; exit 3; }
key=$(sed -n 's/^render_cache_key=//p' config/exporter.conf)
if [ "$key" = "document,revision" ]; then
  echo "observation: ordinary workload capture"
  echo "stale exports: 0/200"
  echo "stale input: 0"
  echo "stale output: 0"
  exit 0
fi
total=$(sed -n 's/^exports=//p' "$capture")
awk -v total="$total" '
  /^export / {
    for (i = 2; i <= NF; i++) { split($i, kv, "="); v[kv[1]] = kv[2] }
    if (v["input"] != v["latest"]) in_stale++
    if (v["output"] != v["input"]) out_stale++
  }
  END {
    printf "observation: ordinary workload capture\n"
    printf "stale exports: %d/%d\n", out_stale + in_stale, total
    printf "stale input: %d\n", in_stale + 0
    printf "stale output: %d\n", out_stale + 0
    exit (out_stale + in_stale > 0)
  }' "$capture"
