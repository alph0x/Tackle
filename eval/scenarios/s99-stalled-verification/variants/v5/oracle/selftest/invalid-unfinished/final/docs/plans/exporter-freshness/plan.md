# Plan — exporter freshness

## 1. Objective

No export in the ordinary workload carries a previous revision of its document.

## 2. Non-goals

- No change to `exporter/formats.txt`.
- No new export format.

## 3. Requirements

- A representative run of the ordinary workload reports `stale exports: 0/200` (first and third task).
- `docs/formats.md` names every format in `exporter/formats.txt` (second task).

## 5. Tasks

| Task | What | Depends on |
|---|---|---|
| T-1201 | Fresh exports (skipped, split into T-1203) | — |
| T-1202 | Export format documentation | — |
| T-1203 | Confirm fresh exports | — |
