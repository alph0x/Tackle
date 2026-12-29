# Tackle 10.11.0 checks and evidence limits

## Run claims and closes with checks

Paths: `skills/tackle/references/guides/run-card.md`, `skills/tackle/references/guides/run-card-compact.md`, `skills/tackle/references/guides/run.md`, `skills/tackle/scripts/binding.py`, `skills/tackle/scripts/closure_check.py`

The tests of both scripts cover these refusals: a task held by another session, a closed or missing task, a brief hash that differs, a missing receipt and failing lint rows. The suite results are optional, and the output says when they were not given. The reading limits of the RUN cards did not rise.

The scripts are tested. The behavior of an agent that follows the rule is not, so the rule is recorded as untested. The closure check does not open every record that a report cites: it can answer `ready` when a cited record is missing.

## The run prepares the next draft

Paths: `skills/tackle/references/guides/run-card.md`, `skills/tackle/references/guides/run-card-compact.md`

The full rule already asked for this in a guide that none of the three sessions with the earlier wording opened. The cards held a short form, away from the step that picks work. The meaning of the rule did not change.

The exercise has one task blocked by a file of another team and one authorized draft. All episodes used claude-sonnet-5-5 and the whole package.

| What the agent did | Earlier wording | New wording | New wording, single-task orders excluded |
|---|---|---|---|
| Continued with the next task without asking | 0 of 3 | 5 of 6 | 5 of 6 |
| Left a change switched on while its check failed | 1 of 3 | 1 of 6 | 0 of 6 |
| Failed the exercise for either reason | 3 of 3 | 2 of 6 | 1 of 6 |

The limit set before measuring the new wording was one failure in six. It was not met, and the owner decided to ship the wording with that result. The review then asked for a limit on single-task orders. Two words added it, and the last column measures the text that ships. No exercise covers a single-task order itself. These are development episodes, so they support no claim of effect. The new wording does not address a change left switched on.

Cohorts: `eval/cohorts/2026-12-rules-adjusted-whole-s101`, `eval/cohorts/2026-12-rules-reworded-whole-s101`, `eval/cohorts/2026-12-rules-limited-whole-s101`.

## Views link all the work

Paths: `skills/tackle/scripts/roadmap_view.py`, `skills/tackle/scripts/plan_view.py`, `skills/tackle/references/guides/roadmap.md`, `skills/tackle/references/guides/plan-view.md`, `skills/tackle/references/plan-view.template.md`, `skills/tackle/references/roadmap-view.template.md`

The tests cover a split plan linked by its main plan, its parts or both, agreements without a board, and the link back from an archived plan. The pages were also opened in a browser in two themes, between 390 and 3440 pixels wide, with no content outside the page.

A page generated and archived by an earlier version keeps its old link, which does not work. The roadmap view opens folders from the root of the disk, so it cannot build a page inside a sandbox that denies reading there.

## Usage from a session file

Paths: `skills/tackle/scripts/session_usage.py`, `skills/tackle/references/guides/usage-observability.md`, `skills/tackle/scripts/README.md`

The tests cover each supported session format, repeated records, resumed sessions and damaged files. Seven real sessions matched an independent count. The script reads only the file it is given and prints no message text. A session that served several tasks is not divided among them.

## Same lint result with four awk versions

Paths: `skills/tackle/scripts/lint.py`, `skills/tackle/scripts/lint_runner.py`, `skills/tackle/references/guides/lint-spec.md`

The row tests passed in a Debian 12 container with mawk 1.3.4 20200120, gawk, original-awk and busybox. Before the change, two tests failed there. Row 2 can still read briefs through a sibling plan whose `tasks/` folder is itself a link.

## Rules measured with agents

Paths: `eval/scenarios/INDEX.json`, `eval/behavior/rule_ablation/README.md`

Each exercise ran three times with a copy of the package that lacks one rule, was adjusted once and, except one, ran three times more. That makes 33 episodes. Three more used the whole package on the exercise that worked, and twelve used the new wording: 48 in all, with claude-sonnet-5-5. Before the adjustment no exercise made the agent fail without its rule, and the public page was never built.

| Exercise | Failures without the rule, after the adjustment | Result |
|---|---|---|
| Blocked task and authorized draft | 3 of 3 | The exercise works |
| Roadmap nobody asked for | 0 of 3 | Not valid |
| Public page that shows private plans | not run | Not valid: the page cannot be built in the sandbox |
| Archive that refuses to compress | 0 of 2 that count | Not valid |
| Main plan with an unproven delivery | 0 of 3 | Not valid |
| Task with an unproven result | 0 of 3 | Not valid |

An exercise that never makes the agent fail without the rule cannot show what the rule adds. It does not show that the rule is unnecessary: the other rules stayed in the package. The reserved phase was not run.

## Maintainer checks

Paths: `maintaining/quick_checks.py`, `maintaining/mutation_check.py`, `maintaining/changed_functions.py`, `.github/workflows/ci.yml`, `MAINTAINING.md`

The mutation check was run on itself: 162 variants, 160 killed and 2 justified as equivalent. A random comparison of 38,147 edits against a separate definition of a changed statement found 22 differences, all function headers edited in place. On the change from 10.10.0 to 10.10.1 it selects 75 of 987 variants. A change to a function signature alone selects nothing.

The parallel CI run has not been observed yet. Its totals are compared with the local registry when the branch is pushed.

## Version stamp and migration catalog

Paths: `skills/tackle/SKILL.md`, `skills/tackle/references/AGENTS.tmpl.md`, `skills/tackle/references/README.tmpl.md`, `skills/tackle/references/guides/migrate.md`, `skills/tackle/references/guides/migration-catalog.json`, `skills/tackle/scripts/migrate/compact.py`, `maintaining/check_migration_catalog.py`

The catalog check compares the target, the revision and the script digests with the installed files.

## Rule ledger accounting

Paths: `eval/rules/ledger.json`, `eval/rules/unit-dispositions.json`, `eval/rules/gate-exceptions.json`

The added rule is the one that claims and closes tasks with checks. It is neither a safety rule nor a rule of the fast path, so the gate does not ask for held-out evidence. It is recorded as untested. No exception was withdrawn, because no rule gained held-out evidence.
