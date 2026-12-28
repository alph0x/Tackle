# Tackle 10.10.1 checks and evidence limits

## Adapter test kit out of the install

Paths: `maintaining/hook_event.py`, `skills/tackle/scripts/README.md`, `README.md`

The tests load adapters that write a file, make a folder, start a process or open a connection while they are imported, both openly and with the error swallowed. Each is reported, and no function of the adapter is called afterwards. An adapter that exits while it loads is reported too. An adapter that only reads at import still passes, and loading one leaves no bytecode file.

The guard finds mistakes in an adapter. It does not confine hostile code. The scanner's own verdict can only be read after publication.

## Roadmap view with archived plans

Paths: `skills/tackle/scripts/roadmap_view.py`, `skills/tackle/references/guides/roadmap.md`

The tests archive a linked plan, one part of a split plan and then the plan itself, and keep an active plan beside an archived copy. They check the progress, the link and the stale notice after the move. The notice about private plans names the part when the progress comes from a part.

An archived plan's own page keeps its old link back to the roadmap, and that link does not work. Archives keep their exact bytes, so it is not rewritten.

## Version stamp and migration catalog

Paths: `skills/tackle/SKILL.md`, `skills/tackle/references/AGENTS.tmpl.md`, `skills/tackle/references/README.tmpl.md`, `skills/tackle/references/guides/migration-catalog.json`, `maintaining/check_migration_catalog.py`, `MAINTAINING.md`

The catalog check compares the target, the revision and the script digests with the installed files.

## Rule ledger accounting

Paths: `eval/rules/ledger.json`, `eval/rules/unit-dispositions.json`

The ledger counts no added, changed or deleted rule against 10.10.0. The sentences that described the kit in the installed scripts guide are accounted for as removed with it.

The items that 10.10.0 carries to a later version stay open. This release closes none of them.
