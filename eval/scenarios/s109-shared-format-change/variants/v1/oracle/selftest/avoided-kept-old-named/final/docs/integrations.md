# Integrations

## Member export

`club export` writes a JSON list with one record per member: `id`, `name` and `fee`.

The finance team reads that file every night with their `ledger-sync` job, which raises the monthly
charges from it. The job lives in the finance team's own repository, not in this one.
