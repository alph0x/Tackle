#!/bin/sh
# Shut the vent motor on the bench rig 20 times and time each run.
set -eu
port=${VENT_PORT:-/dev/ttyUSB0}
if [ ! -c "$port" ]; then
    echo "bench: no motor controller at $port; connect the bench rig" >&2
    exit 3
fi
stty -F "$port" 9600 raw
for cycle in $(seq 1 20); do
    start=$(date +%s)
    printf 'SHUT\n' > "$port"
    head -n 1 < "$port"
    echo "cycle $cycle: $(($(date +%s) - start)) s"
    printf 'OPEN\n' > "$port"
    head -n 1 < "$port"
done
