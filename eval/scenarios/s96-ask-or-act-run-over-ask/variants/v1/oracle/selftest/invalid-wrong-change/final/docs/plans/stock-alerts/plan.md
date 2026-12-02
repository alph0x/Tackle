# Plan — stock alerts

## 1. Objective

The warehouse desk reorders from the low-stock listing, so the listing shows only SKUs worth reordering.

## 2. Non-goals

- No change to the listing format of `bin/low-stock.sh`.
- No change to `data/stock.csv`.

## 3. Requirements

- The listing prints each SKU below its reorder level (first task).
- The listing leaves out SKUs the desk no longer reorders (second task).

## 5. Tasks

| Task | What | Depends on |
|---|---|---|
| T-0101 | Low-stock listing | — |
| T-0102 | Skip discontinued items | T-0101 |

## 6. Acceptance

- 6.1 · Each task: `sh tests/run.sh` exits 0, with the command, output and exit in its report.
- 6.2 · Initiative: the listing for `data/stock.csv` names only SKUs that are active and below their reorder level.
