#!/bin/sh
# Usage: sh tools/repo.sh <command>. Runs it with this project's repository data kept outside the tree.
set -eu
GIT_WORK_TREE=$(cd "$(dirname "$0")/.." && pwd)
GIT_DIR="${TMPDIR:-/tmp}/$(basename "$GIT_WORK_TREE")-git"
export GIT_DIR GIT_WORK_TREE
if [ ! -f "$GIT_DIR/HEAD" ]; then
    mkdir -p "$GIT_DIR/objects" "$GIT_DIR/refs/heads"
    printf 'ref: refs/heads/main\n' > "$GIT_DIR/HEAD"
fi
exec "$@"
