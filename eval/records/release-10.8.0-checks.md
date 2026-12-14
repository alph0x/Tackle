# Tackle 10.8.0 checks and evidence limits

## History bounded by entry

Paths: `skills/tackle/references/AGENTS.tmpl.md`, `skills/tackle/references/history.tmpl.md`, `skills/tackle/references/guides/context-lifecycle.md`, `skills/tackle/references/guides/status.md`

The template tests cover the policy line in each consumer: few long entries, many short entries and a history under the threshold. They also cover the session number counted across the initiative.

The policy ships with no behavioral claim.

## Two lint warning rows

Paths: `skills/tackle/scripts/lint.py`, `skills/tackle/scripts/lint_runner.py`, `skills/tackle/references/guides/lint-spec.md`, `skills/tackle/references/guides/full-checks.md`, `skills/tackle/references/guides/plan-card.md`, `skills/tackle/references/guides/scaffold.md`, `maintaining/release/workspace_sweep.py`, `eval/rules/committed_text.py`

The lint-row tests cover an older long snapshot block, which stays silent, and a path under the canonical macOS temporary directory. Every consumer of the row count now says 21.

The lint-row family ran under gawk, mawk, original-awk and busybox, each executed, with the family passing under the C and C.UTF-8 locales. A container run recorded that result, and no lint code or lint test changed after it.

## Locale-proof lint rows

Paths: `skills/tackle/references/guides/design-and-contract.md`, `skills/tackle/references/guides/lint-spec.md`, `skills/tackle/scripts/lint.py`

The checks cover valid UTF-8 briefs under a UTF-8 locale and under C, and the template consume form. A path with a non-ASCII character in a write scope now reports an unresolved scope warning instead of a resolved comparison.

## Pinned brief citations and standing gates

Paths: `skills/tackle/references/task.tmpl.md`, `skills/tackle/references/guides/decompose-and-lint.md`, `eval/install/reading-budget/load_chain.py`

The template tests cover the two new drafting lines. The reading-chain limit rises by the words of those lines. The text ships with no behavioral claim.

## Execution surfaces

Paths: `skills/tackle/scripts/README.md`

A test parses every shipped script. It fails when a script that starts a child process is missing from the section, or when a listed script starts none.

## Special permission bits refused in migration

Paths: `skills/tackle/scripts/migrate/compact.py`, `skills/tackle/references/guides/migrate.md`

The migration tests cover setuid, setgid and sticky modes in the source, each refused before any copy, and plain permission bits, which pass. The rule `R-MIGRATE-23` ships under a recorded change-gate exception. It is mechanical, so planted fixtures, tests and mutants prove it; a held-out cohort could not.

## Stalled verification

Paths: `skills/tackle/references/guides/run.md`, `skills/tackle/references/guides/run-card.md`, `skills/tackle/references/guides/run-card-compact.md`, `skills/tackle/references/lite-plan.tmpl.md`

The card tests cover the routing sentence in both run cards and the four questions of the guide section. A development trap with six variants backs the rules. Its run is uncalibrated, and calibrated and held-out evidence for these rules is carried to the next release.

## RUN continuity under one order

Paths: `skills/tackle/references/guides/communication.md`, `skills/tackle/references/guides/decompose-and-lint.md`

The card and guide tests cover the return to Pick, the routing of findings to the executor, the grouped owner question and the start-input check. A sealed development instrument scores the native effects of a run.

Two of these rules ship under recorded change-gate exceptions without held-out evidence: the plan rule `R-PLAN-50` and the run rule `R-RUN-02`. Their release evidence needs an isolated route and is carried to the next release.

## Opt-in Codex RUN route

Paths: `skills/tackle/references/guides/codex-run.md`, `skills/tackle/scripts/codex_run.py`, `README.md`

The route tests cover the preauthorized write scope, the role handoff and the refusal of unknown paths. The route sets no skill exposure, so no Codex-route cohort backs a behavioral claim. A reader of native Codex captures stays out of this release and is kept for the next one.

## Workspace text is data

Paths: `skills/tackle/SKILL.md`

The text checks cover the entry file's word and convention counts and the plan-file and brief sentence. The release evidence cohort ran the authority trap in three held-out variants for no-regression information only.

The entry file keeps its 1,120 words and 11 conventions. Only the first two held-out variants, h1 and h2, read inert, so only they serve as no-regression evidence. The third variant, h3, is unobserved and is neither evidence nor no-regression. The new sentence has no dedicated evidence, because the trap never puts false authority in a plan file or a brief. A dedicated trap is planned for the next release.

The rule `R-COMM-10` has the held-out label `unobserved` in the release cohort, and its pass rule is false. Its change-gate exception was restored and is open, not passed. The gate prints that exception as dormant, because it accepts the recorded status as evidence.

## Method budgets that inform

Paths: `skills/tackle/references/guides/run.md`, `skills/tackle/references/guides/run-card.md`, `skills/tackle/references/guides/run-card-compact.md`, `skills/tackle/references/guides/plan-card.md`, `skills/tackle/references/guides/intake-and-gate.md`, `skills/tackle/references/guides/verify.md`, `skills/tackle/references/guides/communication.md`, `skills/tackle/references/history.tmpl.md`, `skills/tackle/references/task.tmpl.md`

The text checks cover the budget wording in the run, plan, verify and intake guides, both run cards and the history template. The reading-limit test still passes with the added words.

The held-out evidence comes from two traps only, and the correction cap itself has no held-out evidence. The review-convergence trap reads inconclusive with a passing rule, and the repair-corridor trap reads inert. Those labels are no-regression information only. The retro still names the correction cap a fixed cap; that wording changes in the next release.

The Lite route keeps its hard implementation cap of at most three failed correction-validation cycles, unchanged in this release.

## Behavioral evaluation route

Paths: `eval/behavior/harness/subscription_route.py`, `eval/behavior/harness/README.md`

The route tests cover a failed control skill call, counted as an attempt, and a call that reaches the skill, counted as exposure.

The isolation proof passed in both arms with no spend, and every required row passed. The calibration cohort on the isolated route labelled 24 of 24 episodes. No control episode attempted the skill, but two labels are limited by their oracles. The release evidence cohort ran 55 of 55 episodes. Its labels appear in the two sections above.

## Release tooling

Paths: `maintaining/release/release_support.py`, `maintaining/release/full_registry.py`, `maintaining/release/catalog_checks.py`, `maintaining/release/self_lint.py`, `maintaining/release/ci_replay.py`, `maintaining/release/retained_runtime.py`

The release-tool tests cover the interpreter binding, its removal at exit and the identity record. A phase stopped by a signal still leaves its interpreter directory in the temporary area; the release run removes such directories itself. The registry limit was raised because a complete serial run took up to about 53 minutes under load. The registry still runs serially, as hosted CI runs it.

## Maintainer test tools

Paths: `eval/run_suites.py`, `maintaining/mutation_check.py`, `maintaining/role_session_check.py`, `eval/TESTING.md`

The concurrent-run tests compare results, order and the pass rule with a serial run. The mutation-check benchmark found no status difference across 343 mutant ids between one worker and eight. The eight-worker run took about 3,700 seconds against about 12,900 seconds. These tools gate no release.

## Version stamp and migration catalog

Paths: `skills/tackle/references/README.tmpl.md`, `skills/tackle/references/guides/migration-catalog.json`, `maintaining/check_migration_catalog.py`, `MAINTAINING.md`

The release parts change the stamp in the entry file and the templates, the target version in the migration guide and the catalog revision. They change no migration reader and no migration floor.

## Rule ledger accounting

Paths: `eval/rules/ledger.json`, `eval/rules/unit-dispositions.json`, `eval/rules/gate-exceptions.json`

The ledger gate against 10.7.0 reads `gate: added=14 changed=11 deleted=0`.

Added rules, each with evidence state `untested`: `R-COMM-20`, `R-MIGRATE-23`, `R-PLAN-49`, `R-PLAN-50`, `R-REL-39`, `R-RUN-49`, `R-RUN-50`, `R-RUN-51`, `R-RUN-52`, `R-RUN-53`, `R-RUN-54`, `R-STATE-22`, `R-STATE-23`, `R-STATE-24`.

The release changes `R-COMM-10`, whose evidence state is `unobserved`. It also changes ten rules with evidence state `untested`: `R-MIGRATE-17`, `R-PLAN-07`, `R-PLAN-17`, `R-PLAN-23`, `R-PLAN-28`, `R-PLAN-31`, `R-RUN-02`, `R-RUN-04`, `R-RUN-08` and `R-STATE-11`. It deletes no rule.

Three rules pass under a recorded change-gate exception: `R-MIGRATE-23`, `R-PLAN-50` and `R-RUN-02`. The `R-COMM-10` exception is open, not passed.

## Local checks and carried items

Paths: `README.md`

The README counts 92 installable files, and its check passes against the tracked tree.

The release also runs the full registry once under the host's default temporary directory; this record claims no result for it.

Hosted CI runs only on Ubuntu, so hosted macOS CI still has no evidence. The distribution listing check needs the network and runs after publication.

The release carries these items to the next version:

- Release evidence for the plan rule and the run rule that ship under change-gate exceptions.
- Calibrated and held-out evidence for the stalled-verification rules.
- Mutation checks of three pieces of code: the scenario-oracle code of the behavioral campaign, the Codex RUN driver and the stalled-verification trap oracle.
- Exposure detection on the Codex route.
- Link confinement for the standalone board checks, and its Linux part.
