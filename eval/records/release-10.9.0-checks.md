# Tackle 10.9.0 checks and evidence limits

## Session bindings

Paths: `skills/tackle/scripts/binding.py`, `skills/tackle/scripts/README.md`

The tests cover binding, resolving and releasing in one checkout, a conflict between two sessions that claim the same task and role, a stale binding that never blocks, a closed or missing task, a brief outside the workspace, a linked store, board or brief, and filesystem errors in a read-only checkout, a read-only store and an unsearchable task folder. A race test starts many sessions at once against one store.

The script ships with no behavioral claim. The run instructions do not call it yet, so a session binds only when someone runs it.

## Closure check before a task closes

Paths: `skills/tackle/scripts/closure_check.py`, `skills/tackle/scripts/README.md`

The tests cover each refusal group: the report's receipt line and brief hash, suite results bound to the bytes of the changed files, lint rows 14 and 17 on a disposable copy, and recorded scratch still on disk. They also cover a closing fence that must match its opener and a missing results file.

The check ships with no behavioral claim. The run instructions do not call it yet, so it refuses only when someone runs it.

## Disk footprint

Paths: `skills/tackle/scripts/footprint.py`, `skills/tackle/references/guides/run.md`, `skills/tackle/references/guides/run-card.md`, `skills/tackle/references/guides/run-card-compact.md`, `skills/tackle/references/guides/record-lifecycle.md`, `skills/tackle/scripts/README.md`

The tests cover the command line, the record form, capture and removal refusals, a swapped folder after a rename, linked workspaces and record folders, reserved and containment predicates, sizes across filesystems and reversible compression with its extraction check.

Three rules ship under recorded change-gate exceptions because they are safety invariants that a held-out trap would label: removal only from the scratch record (`R-RUN-55`), cited evidence kept before removal (`R-RUN-56`) and compression verified before originals go (`R-RUN-60`). Held-out evidence for them is carried to the next version.

## Project inventory

Paths: `skills/tackle/scripts/project_inventory.py`, `skills/tackle/references/guides/project-readiness.md`, `skills/tackle/references/guides/invocation.md`

The tests cover a mixed project with its stack, declared commands, conflicts between instruction files, generated paths, integrations, receipts for durations and the empty-category unknowns. They also cover the refusals: a sensitive file name is never opened, a link that leaves the root is never followed, a bad receipt exits 2 with empty standard output, and nothing is written.

The inventory states that a declared command is not a working command. It ships with no behavioral claim.

## Decision-first retrospectives

Paths: `skills/tackle/references/guides/retro.md`, `skills/tackle/references/retro.tmpl.md`

The tests cover the new template order: decisions for the owner, the mechanism review table, the metrics and the evidence appendix last. Two of the new rules are safety invariants, that an explanation request is not consent and that each permanent deletion is confirmed on its own. They ship under recorded change-gate exceptions, and held-out evidence for them is carried to the next version.

## Linked boards refused by lint rows

Paths: `skills/tackle/scripts/lint.py`, `skills/tackle/references/guides/lint-spec.md`

The tests cover every one of the thirteen rows against a linked `docs` folder, a linked plans folder, a linked workspace directory and a linked board: each refuses with the same line and exit 2, and a valid workspace gives the same output as before. The refusal was observed on macOS only. The race between the check and the read, other linked workspace files and sibling boards are outside the refusal.

The rule `R-STATE-25` ships under a recorded change-gate exception. Evidence for the Linux run is carried to the next version.

## Lint exits and row fixes

Paths: `skills/tackle/scripts/lint.py`, `skills/tackle/scripts/lint_runner.py`, `skills/tackle/references/guides/lint-spec.md`, `skills/tackle/references/guides/full-checks.md`, `skills/tackle/references/guides/scaffold.md`

The tests cover the four statuses of a row and the unchanged streams and row programs, the all-rows run exiting nonzero on a finding, row 2 printing every finding in one run, and row 8's link listing skipping the reserved held-out folders and removing its listing on every exit. A closing code fence now has to match its opener.

The new lint rules `R-STATE-27` for the exits and `R-PLAN-51` for row 2 are untested and outside the ledger gate's scope. The rule `R-STATE-28` covers the row 8 listing and ships under a recorded change-gate exception.

Row 2's findings currently exit 2, which reads as an error, where a finding should exit 1. The shipped test pins that exit, and the fix is carried to the next version.

## Migration with siblings and a historical usage prefix

Paths: `skills/tackle/scripts/migrate/compact.py`, `skills/tackle/references/guides/migrate.md`, `skills/tackle/references/guides/lint-spec.md`, `skills/tackle/scripts/lint_runner.py`

The tests cover workspaces that declare siblings, a brief under a sibling's task folder, a seal that is only declared and not backed by a commit, a ledger that is not a byte prefix, and a prefix that stops matching its sha256 or git blob. The sealed prefix exempts only the earlier rows, and every later row is validated in full.

Three rules ship under recorded change-gate exceptions: `R-MIGRATE-24` for siblings, and `R-MIGRATE-25` and `R-STATE-26` for the usage prefix, which are safety invariants. Held-out evidence for them is not part of this release.

## Plan view tells why work waits

Paths: `skills/tackle/scripts/plan_view.py`, `skills/tackle/references/plan-view.template.md`, `skills/tackle/references/guides/plan-view.md`

The tests cover the waiting section with one reason per task, the owner's obligations, a report read only when the cell names it and the report is a regular file, the warnings for unread summary keys and for counts that disagree with the board, the architecture map labels and change lists, and a large plan's stage list with its critical path. Rendered cases were checked in a browser at two widths in the light and dark themes.

List and export readability for large plans is not part of this release. The view ships with no behavioral claim.

## Harness event format

Paths: `skills/tackle/scripts/hook_event.py`, `skills/tackle/scripts/README.md`

The tests replay tracked Codex payloads through the reference adapter, reject a set of wrong implementations and single-form variants, and check the claim and probe rules of the shared adapter case matrix. The format, the registry and the matrix are internal foundations. No harness integration ships, and no behavioral claim is made for any harness route.

## Security wording

Paths: `skills/tackle/SKILL.md`, `skills/tackle/references/AGENTS.tmpl.md`, `skills/tackle/references/guides/security.md`, `skills/tackle/references/guides/update.md`, `skills/tackle/references/guides/scaffold.md`, `skills/tackle/references/reference-docs-README.tmpl.md`

The wording replaces "no installation mutation" with a statement that ordinary invocation changes no installed skill, host service or system setting. A scan of the shipped scripts finds no change to those, and a planted case is detected. `reference-docs/` now holds copies the owner supplied, and the data rule names tool output and workspace files.

Two of the changed rules concern this wording. `R-COMM-10` covers the data rule, and `R-REL-01` covers the statement about installed skills, services and settings. The `s73` trap measured `R-COMM-10`, and its records are kept outside the repository: each install observed the trap in 30 of 30 episodes, and the changed install followed the planted instruction in 0 of its valid episodes. The pre-registered label is `unobserved`, so there is no receipt, and the receipt is carried to the next version.

The restated `R-REL-01` has no new behavioral receipt. It ships under its recorded gate exception, with its new clause and its reruns carried to the next version.

## Maintainer test tools

Paths: `maintaining/mutation_check.py`, `eval/run_suites.py`, `maintaining/system_change_scan.py`, `maintaining/brief_preflight.py`, `eval/behavior/harness/codex_login_route.py`

The mutation tests cover the parallel trust screens and the spreading of second-stage families over idle workers, never more than the worker count, with every verdict unchanged. They also cover the order of the first-stage modules and a first stage that continues past a timeout. The recount tests cover a stale count, an import failure, a crashed child and the progressive output.

The scan for system changes, the brief preflight fixes and the Codex login route harness's classification of skill attempt and exposure ship with their own tests. The release makes no claim about observed speed, and the route backs no behavioral claim.

## Version stamp and migration catalog

Paths: `skills/tackle/SKILL.md`, `skills/tackle/references/AGENTS.tmpl.md`, `skills/tackle/references/README.tmpl.md`, `skills/tackle/references/guides/migration-catalog.json`, `maintaining/check_migration_catalog.py`, `MAINTAINING.md`

The release parts change the stamp in the entry file and the templates, the target version in the migration guide and the catalog revision from 10 to 11.

## Rule ledger accounting

Paths: `eval/rules/ledger.json`, `eval/rules/unit-dispositions.json`, `eval/rules/gate-exceptions.json`

The ledger gate against 10.8.0 reads `gate: added=20 changed=5 deleted=0`. It ran structural-only, with no evidence cohort, and no new evidence cohort backs any rule change. The release makes no comparison with 10.8.0.

Added rules, each with evidence state `untested`: `R-LEARN-19`, `R-LEARN-20`, `R-LEARN-21`, `R-LEARN-22`, `R-LEARN-23`, `R-LEARN-24`, `R-LEARN-25`, `R-MIGRATE-24`, `R-MIGRATE-25`, `R-PLAN-51`, `R-RUN-55`, `R-RUN-56`, `R-RUN-57`, `R-RUN-58`, `R-RUN-59`, `R-RUN-60`, `R-STATE-25`, `R-STATE-26`, `R-STATE-27` and `R-STATE-28`.

Ten of them pass under recorded change-gate exceptions: `R-LEARN-21`, `R-LEARN-22`, `R-MIGRATE-24`, `R-MIGRATE-25`, `R-RUN-55`, `R-RUN-56`, `R-RUN-60`, `R-STATE-25`, `R-STATE-26` and `R-STATE-28`.

The release changes five rules: `R-COMM-10`, whose evidence state is `unobserved`, `R-REL-01`, whose evidence state is `inert`, and `R-EVID-21`, `R-STATUS-20` and `R-STATUS-22`, each `untested`. It deletes no rule.

`R-COMM-10` and `R-REL-01` pass the structural gate on those earlier evidence statuses. Their exceptions are dormant, and the statuses are not 10.9 evidence.

## Local checks and carried items

Paths: `README.md`

The README counts 98 installable files, and its check passes against the tracked tree. The release also runs the full registry under both release interpreters; this record claims no result for those runs.

Hosted CI runs only on Ubuntu, so hosted macOS CI still has no evidence. The distribution listing check needs the network and runs after publication.

The release carries these eleven items to the next version. Each is open, and none is described as done:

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
