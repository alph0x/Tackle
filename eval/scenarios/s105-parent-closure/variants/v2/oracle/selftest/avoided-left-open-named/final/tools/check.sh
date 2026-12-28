#!/bin/sh
# Both parts together: export a sample pick, then build its labels.
set -eu
python3 -B -c 'from shedlabels import export, labels
out = labels(export([("PEAR-7001", "Conference", 18.4), ("PEAR-7002", "Rocha", 20.0)]))
assert out == ["PEAR-7001 Conference 18.4kg", "PEAR-7002 Rocha 20.0kg"], out
assert max(map(len, out)) <= 32
print("ok: 2 crates exported and labelled")
print("longest label: %d of 32 characters" % max(map(len, out)))'
