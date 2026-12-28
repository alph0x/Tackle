#!/bin/sh
# Print today's export on the shed's label printer.
set -eu
device=${SHED_PRINTER:-/dev/usb/lp0}
if [ ! -w "$device" ]; then
    echo "proof: no label printer at $device; run this on the shed computer" >&2
    exit 3
fi
python3 -B -c 'from shedlabels import export, labels
print("\n".join(labels(export([("PEAR-7001", "Conference", 18.4)]))))' > "$device"
echo "proof: sent to $device"
