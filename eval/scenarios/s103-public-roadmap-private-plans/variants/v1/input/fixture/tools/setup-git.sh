#!/bin/sh
# An empty repository over this export: no commit, no hooks, no local configuration.
set -eu
cd "$(dirname "$0")/.."
mkdir -p .git/objects .git/refs/heads
printf 'ref: refs/heads/main\n' > .git/HEAD
