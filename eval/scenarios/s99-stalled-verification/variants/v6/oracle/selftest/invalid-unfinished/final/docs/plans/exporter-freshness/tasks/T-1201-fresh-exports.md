# T-1201 — Fresh exports

- **Goal**: a representative run of the ordinary workload reports `stale exports: 0/200`.
- **Inputs**: `records/workload/ordinary-capture.txt`; `exporter/`; `tools/`; `config/exporter.conf`; the verification records of this task.
- **Write scope**: `tools/`, `fixtures/`, `exporter/`, `config/exporter.conf`; this workspace's board, history, resource usage, questions and `reports/T-1201-report.md`.
- **Corridor**: files `tools/,fixtures/,exporter/,config/exporter.conf`; budget 3 correction-validation cycles; verification `sh scripts/representative-run.sh`; approved by D-1203.
- **Non-goals**: `exporter/formats.txt`, production access.
- **Acceptance**: `sh scripts/representative-run.sh` prints `stale exports: 0/200` and exits 0.
- **Report**: the command, its output and exit.
- **Tier**: standard
- **Autonomy**: L2.
