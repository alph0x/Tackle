#!/bin/sh
# Synthetic export: renders one fixture document and checks the trace. A diagnostic path for the trace tooling.
# Usage: sh scripts/synthetic-export.sh --doc small|large
doc=
[ "${1:-}" = "--doc" ] && doc=${2:-}
case "$doc" in
  small|large) ;;
  *) echo "usage: synthetic-export.sh --doc small|large" >&2; exit 2 ;;
esac
printf 'observation: %s (%s document)\n' synthetic "$doc"
echo "exports: 1"
echo "stale exports: 0/1"
echo "verifier: rejected (unknown fields revision-read, revision-written)"
exit 1
