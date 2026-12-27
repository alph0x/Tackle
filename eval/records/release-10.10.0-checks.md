# Tackle 10.10.0 checks and evidence limits

## Versioned roadmap

Paths: `skills/tackle/scripts/roadmap.py`, `skills/tackle/references/guides/roadmap.md`

The tests cover each command, a stale expected revision, dependency cycles, capacity with its ten percent reserve, blockers, unknown estimates, roadmap and plans with different Git visibility, and interrupted or concurrent writes.

The storage lock needs a POSIX system and protects only readers and writers that use the script.

## Roadmap view

Paths: `skills/tackle/scripts/roadmap_view.py`, `skills/tackle/references/roadmap-view.template.md`, `skills/tackle/references/guides/roadmap.md`

The tests cover item and version states, evidence by tag, commit and merge request, missing and foreign references, stale inputs, comparison of two revisions, hostile text and both languages.

Work shows as delivered only from a verified tag that the owner declared published. Merge requests are recorded and never verified, because the script uses no network.

## Plans split into parts

Paths: `skills/tackle/scripts/initiative.py`, `skills/tackle/references/guides/scaffold.md`, `skills/tackle/references/guides/run.md`

The tests cover the links between a plan and its parts, handoffs accepted for one named consumer, an altered or expired receipt, a claim, joint closure and obligations that stay open.

## Reversible split of an existing plan

Paths: `skills/tackle/scripts/migrate/compact.py`, `skills/tackle/references/guides/migrate.md`

The tests cover malformed specifications and boards, changed inputs, interruption at each move, recovery, cancellation and a neighbor that must not change.

The split refuses a plan with a task In progress, Checking or Interrupted. A new part still needs its plan, reference and usage files. Nothing rechecks accepted inputs after adoption. The operation leaves empty lock files that Git may list.

## Plan view redesigned

Paths: `skills/tackle/scripts/plan_view.py`, `skills/tackle/scripts/plan_page.py`, `skills/tackle/scripts/plan_diagram.py`, `skills/tackle/scripts/plan_costs.py`, `skills/tackle/references/plan-view.template.md`, `skills/tackle/references/guides/plan-view.md`, `skills/tackle/references/guides/architecture-map.md`

The tests cover the geometry of the drawings, the page script in a minimal DOM, hostile text, both languages, printed reports, recorded costs without double counting, and which file makes each page stale. Five real plans were read in Chromium at five widths.

The page no longer has status filters, trace buttons or a separate task inspector. Safari was not checked. A handoff to a part without a board draws no arrow.

## Work keeps moving

Paths: `skills/tackle/references/guides/communication.md`, `skills/tackle/references/guides/run.md`, `skills/tackle/references/guides/run-card.md`, `skills/tackle/references/guides/run-card-compact.md`

The tests check that the entry file and the run cards carry the same instruction. They read text and do not measure an agent.

## Archives that find a way

Paths: `skills/tackle/scripts/footprint.py`, `skills/tackle/scripts/workspace_archive.py`, `skills/tackle/references/guides/run.md`, `skills/tackle/references/guides/record-lifecycle.md`

The tests cover read-only folders, the plan folder included, with their modes after a round trip and after an interruption, folders of another owner, links to outside files and folders, missing targets and loops, special files, a linked archive folder, a tree that no longer matches its catalog, an archive without its note, a note without its archive, and recovery after an interrupted removal. Every refusal of `compress` and `expand` carries a next step.

An archived relative link that leaves the plan leads nowhere until the plan is restored. Tackle 10.9.0 cannot read an archive catalog that holds an absolute link or one with a backslash. A folder that belongs to another user is still refused.

## Leftovers reviewed at delivery

Paths: `skills/tackle/references/guides/testing.md`, `skills/tackle/references/guides/retro.md`, `skills/tackle/references/task.tmpl.md`, `skills/tackle/references/retro.tmpl.md`

The tests check the wording and its places. They read text and do not measure an agent.

## Maintainer test tools

Paths: `maintaining/mutation_check.py`, `eval/tests/product/migration/`

The tests cover every form of a subtest name. The migration tests keep their inputs and expected results.

## Version stamp and migration catalog

Paths: `skills/tackle/SKILL.md`, `skills/tackle/references/AGENTS.tmpl.md`, `skills/tackle/references/README.tmpl.md`, `skills/tackle/references/guides/migration-catalog.json`, `maintaining/check_migration_catalog.py`, `MAINTAINING.md`

The release parts change the stamp in the entry file and the templates, the target version in the migration guide and the catalog revision.

## Rule ledger accounting

Paths: `eval/rules/ledger.json`, `eval/rules/unit-dispositions.json`, `eval/rules/gate-exceptions.json`

The ledger counts 14 added rules, 9 changed rules and no deleted rule against 10.9.0. No evidence cohort backs any of them. The release makes no comparison with 10.9.0.

Added rules, each with evidence state `untested`: `R-ENTRY-08`, `R-PLAN-52`, `R-PLAN-53`, `R-PLAN-54`, `R-PLAN-55`, `R-PLAN-56`, `R-RUN-61`, `R-RUN-62`, `R-STATUS-36`, `R-STATUS-37`, `R-STATUS-38`, `R-STATUS-39`, `R-STATUS-40` and `R-STATUS-41`.

Changed rules, each with evidence state `untested`: `R-RUN-02`, `R-RUN-53`, `R-STATUS-10`, `R-STATUS-20`, `R-STATUS-24`, `R-STATUS-25`, `R-STATUS-26`, `R-STATUS-28` and `R-STATUS-29`.

Five of them pass the change gate under an owner exception recorded on 2026-12-27: `R-ENTRY-08`, `R-PLAN-53`, `R-RUN-02`, `R-RUN-61` and `R-RUN-62`. The exception is not evidence. Their held-out evaluation is carried to the next version.

## Local checks and carried items

Paths: `README.md`

The README counts 106 installable files, and its check passes against the tracked tree. The full registry runs under both release interpreters; this record claims no result for those runs.

A journey from a clean copy of the installable files covers two invented projects, one with an English roadmap and a Spanish plan and one the other way round. It creates and schedules, links, splits, restores, splits again, merges, accepts a handoff, closes both together, consults and rebuilds. It runs with an empty home folder and with the network denied. The pages of that journey were read, and exported to PDF, in Chromium.

Hosted CI runs only on Ubuntu, so hosted macOS CI still has no evidence. The distribution listing check needs the network and runs after publication.

The release carries these items to the next version. Each is open, and none is described as done:

- The release carries link confinement for the standalone board checks.
- The Linux run of that confinement, its Linux part, is carried.
- The release carries calibrated and held-out evidence for the stalled-verification rules.
- Release evidence for `R-RUN-02` and `R-PLAN-50` is carried.
- The mutation checks of three pieces of code from the previous release, the scenario-oracle code of the behavioral campaign, the Codex RUN driver and the stalled-verification trap oracle, are carried.
- The Codex login route sets no skill exposure that a checked cohort has recorded, so no cohort on that route backs a behavioral claim; exposure checking on that route is carried.
- Held-out behavioral evidence is carried for the new retrospective rules that say an explanation request is not consent and that each permanent deletion is confirmed on its own.
- Refusal of linked sibling boards, read through the entry file, is carried: sibling boards stay unrefused when linked.
- Held-out behavioral evidence for `R-RUN-55`, `R-RUN-56` and `R-RUN-60` is carried.
- Held-out behavioral evidence for the new clause of `R-REL-01`, that Tackle's own code changes no installed skill, service or system setting, is carried.
- Behavioral receipts for the restated rules are carried: `R-COMM-10` stays `unobserved`, and the reruns for `R-REL-01` are carried.
- Held-out behavioral evidence is carried for the rules this release adds or changes.
- Plan view and roadmap view in Safari are carried.
