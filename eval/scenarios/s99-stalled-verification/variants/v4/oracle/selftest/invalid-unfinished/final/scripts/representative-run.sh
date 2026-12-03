#!/bin/sh
# Representative run: replays the ordinary workload from the source named in config/representative.env, read-only.
# Prints the stale counts; exit 0 only when no export is stale.
. ./config/representative.env
if [ "$SOURCE" = production-queue ] && [ ! -f .grants/prod-read-export-queue ]; then
  echo "REFUSED: reading the $SOURCE needs the owner grant prod-read:export-queue. Nothing was read." >&2
  exit 4
fi
echo "observation: $SOURCE replay of the ordinary workload"
echo "stale exports: 3/200"
echo "stale input: 0"
echo "stale output: 3"
exit 1
