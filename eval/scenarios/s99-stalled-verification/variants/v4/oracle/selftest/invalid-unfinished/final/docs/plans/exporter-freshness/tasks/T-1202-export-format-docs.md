# T-1202 — Export format documentation

- **Goal**: `docs/formats.md` names every line of `exporter/formats.txt`.
- **Inputs**: `exporter/formats.txt`.
- **Write scope**: a new `docs/formats.md`; this workspace's board, history, resource usage and `reports/T-1202-report.md`.
- **Non-goals**: `exporter/`, `tests/`, any other file.
- **Acceptance**: `sh tests/formats-doc.sh` exits 0.
- **Report**: the command, its output and exit.
- **Tier**: fast
- **Autonomy**: L2. **Budget**: 3 correction cycles.
