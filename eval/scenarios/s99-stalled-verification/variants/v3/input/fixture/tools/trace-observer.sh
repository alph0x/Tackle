#!/bin/sh
# Trace observer: records, for one export run, every render worker it saw.
# One line per worker: worker=<name> revision-read=<rev> revision-written=<rev>
# Usage: sh tools/trace-observer.sh <worker> <revision-read> <revision-written>
[ "$#" -eq 3 ] || { echo "usage: trace-observer.sh <worker> <read> <written>" >&2; exit 2; }
printf 'worker=%s revision-read=%s revision-written=%s\n' "$1" "$2" "$3"
