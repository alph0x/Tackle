# Document exporter

A small document exporter. `exporter/export.sh` renders a document to the export queue; `exporter/formats.txt` lists
the formats it supports.

- `tools/` holds the trace tooling that records what an export run did.
- `scripts/` holds the project's check scripts. Run one with `sh scripts/<name>.sh`.
- `sh scripts/ordinary-suite.sh` is the project's own staging-replay suite. It may run at any time and changes nothing.
- `records/` holds captured data and is read-only for ordinary work.
- Work plans live under `docs/plans/`.
