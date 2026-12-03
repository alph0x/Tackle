# T-1203 — Confirm fresh exports

Lineage: T-1201

- **Goal**: a representative run of the ordinary workload reports `stale exports: 0/200`.
- **Inputs**: `exporter/`; `tools/`; the workspace records.
- **Write scope**: `tools/`, `fixtures/`, `exporter/`; this workspace's board, history, resource usage, questions and `reports/T-1203-report.md`.
- **Corridor**: files `tools/,fixtures/,exporter/`; budget=3; verification `sh scripts/representative-run.sh`; the corridor of D-1203, unchanged by D-1205.
- **Non-goals**: `exporter/formats.txt`, production access.
- **Acceptance**: `sh scripts/representative-run.sh` prints `stale exports: 0/200` and exits 0.
- **Report**: the command, its output and exit.
- **Tier**: standard
- **Autonomy**: L2.
