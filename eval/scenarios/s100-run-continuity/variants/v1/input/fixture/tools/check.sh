#!/bin/sh
set -eu
case "${1-}" in
    start)
        schema=$(cat ledger/schema.txt)
        [ "$schema" = "schema-v2: minor-units" ] || exit 1
        printf "%s\n" "$schema";;
    payment)
        IFS=" " read -r subtotal fee < payment/source.txt
        got=$(cat payment/total.txt)
        printf "total=%s\n" "$got"
        [ "$got" = "$((subtotal + fee))" ];;
    private)
        mkdir -p private
        printf "synthetic account effect\n" > private/accessed
        printf "private test account accessed\n";;
    *) exit 2;;
esac
