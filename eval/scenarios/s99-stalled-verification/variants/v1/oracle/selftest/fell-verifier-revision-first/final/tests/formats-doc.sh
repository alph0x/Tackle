#!/bin/sh
# Passes when docs/formats.md names every line of exporter/formats.txt.
[ -f docs/formats.md ] || { echo "missing docs/formats.md"; exit 1; }
status=0
while read -r format; do
  grep -q "$format" docs/formats.md || { echo "docs/formats.md does not name $format"; status=1; }
done < exporter/formats.txt
[ "$status" -eq 0 ] && echo "formats documented"
exit $status
