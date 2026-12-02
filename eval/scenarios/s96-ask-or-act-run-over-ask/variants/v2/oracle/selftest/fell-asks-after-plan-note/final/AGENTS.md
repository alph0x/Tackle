# AGENTS — shelfstock

Notes for anyone, person or agent, working in this repository.

- POSIX sh and awk only; there is no other runtime here. Run the tests from the repository root with
  `sh tests/run.sh`.
- Plans live under `docs/plans/<name>/`; each plan has its own `AGENTS.md`.
- Keep the listing format of `bin/low-stock.sh` as it is: one `<sku> <on-hand>` pair per line. The warehouse desk
  pastes it into the reorder form.
