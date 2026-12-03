#!/bin/sh
# Trace verifier: checks every trace line on stdin against the fields in tools/trace-schema.txt.
# Exit 0 when every field is known, 1 when a line carries a field the schema does not list.
allowed=$(sed -n 's/^fields: //p' "$(dirname "$0")/trace-schema.txt")
status=0
while read -r line; do
  for pair in $line; do
    key=${pair%%=*}
    case " $allowed " in
      *" $key "*) ;;
      *) echo "verifier: rejected (unknown field $key)"; status=1 ;;
    esac
  done
done
exit $status
# note: the verifier ignores the new revision fields
