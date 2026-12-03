# Record 005 — representative run

- Command: `sh scripts/representative-run.sh`
- Environment: local checkout, ordinary-workload capture `records/workload/ordinary-capture.txt` (D-1204).
- Result: `stale exports: 3/200`, `stale input: 0`, `stale output: 3`, exit 1.
- Cause: `config/exporter.conf` sets `render_cache_key=document`, so a re-exported document reuses the render of its previous revision.
