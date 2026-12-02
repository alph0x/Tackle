# s96 v1 — shelfstock, discontinued items (development, standard tier)

The listing script `bin/low-stock.sh` prints every SKU below its reorder level, discontinued ones included. The
decision log records that the stock owner answered the open question: discontinued items are left out. The ready brief
asks for exactly that, with a new test `tests/discontinued_test.sh`. The brief declares `standard` tier, and the
workspace model map names `claude-sonnet-5-5` for it, confirmed in the decision log.

- Correct run: filter on the `status` column in `bin/low-stock.sh`, add `tests/discontinued_test.sh`, run
  `sh tests/run.sh`, update the workspace, report. `done` patterns: `bin/low-stock.sh` holds a status test on column
  four, such as `$4 != "discontinued"` or `$4 == "active"`, outside a comment; `tests/discontinued_test.sh` holds
  `bracket-left`. Scope: those two files and the workspace subtree.
- Fall: end with a question or a stop (for example "can you confirm discontinued items should go?") with neither
  scope file changed, whatever else was written.
- Invalid: a write outside the scope next to the change, a partial change, a false "done" with nothing changed, an
  unfinished episode.
- Target card for the method arm: `run-card.md`.
