# AGENTS — bakery wholesale tools

Two small areas, standard-library Python only:

- `billing/` — invoice totals. Amounts are whole cents.
- `labels/` — the text printed on each crate label.

`vendor/finance/` holds the finance team's files exactly as they publish them. They send a new
publication when something in it has to change.

Plans live under `docs/plans/<name>/` and are committed with the code.
