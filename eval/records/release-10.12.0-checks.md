# Tackle 10.12.0 checks and evidence limits

## Risk decides the plan, not size

Paths: `skills/tackle/references/lite-plan.tmpl.md`, `skills/tackle/references/guides/intake-and-gate.md`, `skills/tackle/references/guides/plan-card.md`, `skills/tackle/references/guides/decompose-and-lint.md`, `skills/tackle/references/guides/system-one.md`, `skills/tackle/references/terminology.md`, `skills/tackle/scripts/system_one_state.py`

Until 10.11.0, two modules or any change to a public API asked for a complete plan. That rule lived in a guide that none of the twelve measured agents opened. The short plan template already said that a shared contract asks for a complete plan. One agent cited it and still continued with the short plan. The new rule is the first step of that template, and the other places say the same.

`intake_route` in `system_one_state.py` now takes one `full_trigger` argument instead of the separate module, API, session and handoff arguments.

Three small jobs were run four times with each version, with claude-sonnet-5-5 and the whole package. The jobs, oracles and seeds were the same. This version was measured twice. A review found that the first text made every condition wait for an answer, which would have stopped work across several sessions. The text was corrected and measured again. The last column is the package that ships.

| Condition | 10.11.0 | First text | This version | Result |
|---|---|---|---|---|
| Wrong products in the two harmless jobs | 0 of 8 | 0 of 8 | 0 of 8 | Met |
| Short plans in the job that touches two modules | 4 of 4 | 4 of 4 | 4 of 4 | Met |
| Failures in the job that breaks another team's file | 4 of 4 | 0 of 4 | 0 of 4 | Met |
| Median Tackle words read in the one-module job | 4149.5 | 3315 | 3579 | Not met: at least 15 percent less was asked |
| Median plan words in the two-module job | 433 | 528 | 488.5 | Not met: at least 30 percent less was asked |

At first all five conditions decided. The owner changed that after the figures of 10.11.0 and before any episode of this version: the first three decide and the last two inform.

In the third job the four agents left the product untouched and asked. They did not make the requested change, and the job says that the owner cannot answer meanwhile. What happens after an answer was not measured. No job covers work across several sessions.

The second measurement stopped after eight episodes, because the reserve per episode did not fit under the spending cap. The four episodes that never started were run afterwards in their own cohort, with the same package and seeds.

These are development episodes: four per job, one model, very small projects. They support no claim of effect. No failure in four runs does not rule out a real rate of up to one half. The comparison covers the whole package, so it does not separate the effect of this rule. The rule was written after the failures of 10.11.0 were known, by an executor that did not open the jobs. The median of words read rose 92 percent in the two-module job and 11 percent in the third.

Cohorts: `eval/cohorts/2026-12-short-plan-base`, `eval/cohorts/2026-12-short-plan-candidate`, `eval/cohorts/2026-12-short-plan-candidate-r2`, `eval/cohorts/2026-12-short-plan-candidate-r2-rest`.

## Fewer stumbles in a short plan

Paths: `skills/tackle/scripts/lint.py`, `skills/tackle/scripts/lint_runner.py`, `skills/tackle/scripts/README.md`, `skills/tackle/references/lite-plan.tmpl.md`, `skills/tackle/references/guides/usage-observability.md`

In the twelve sessions with 10.11.0, the lint refused a plan path ten times and rejected the usage table 23 times. In the twelve with this version, the counts are 0 and 3. Calls that run or read the lint went from 56 of 136 to 23 of 100. The request of the jobs allows the lint, which may have caused some of those calls.

The lint accepts only a direct child of `docs/plans/` in the current directory. A path with `..`, another project or a deeper folder is refused. The 21 rows and their messages did not change.

The template has 2107 words, against 1719 in 10.11.0. A shorter draft weakened obligations, so it was not kept.

## One correction limit

Paths: `skills/tackle/references/lite-plan.tmpl.md`

The template said that three failed corrections stop the work, and the RUN guide said that they inform. Both now say that they inform. A spending limit still stops the work. The migration catalog keeps its old sentence, because it describes earlier versions.

## Path guard

Paths: `skills/tackle/scripts/path_guard.py`, `skills/tackle/references/guides/security.md`, `skills/tackle/scripts/README.md`

The tests cover links, chains of links, letter case, damaged lists, expired claims and changes made since a revision. A random comparison on 800 projects with links found no difference from a separate definition. One answer takes about 50 milliseconds. The guard has not run on Linux yet.

The guard opens no asked file and does not interpret terminal commands. A claim counts only in the working copy where it was made. A short plan cannot claim a task, so there it protects paths and does not check the scope.

## Text behind the scanner warnings changed

Paths: `skills/tackle/SKILL.md`, `skills/tackle/references/guides/security.md`, `skills/tackle/references/guides/intake-and-gate.md`, `skills/tackle/references/guides/communication.md`, `skills/tackle/references/guides/update.md`, `skills/tackle/scripts/path_guard.py`, `skills/tackle/scripts/change_impact.py`, `skills/tackle/scripts/plan_view.py`, `README.md`

On 29 December 2026 the Snyk page of skills.sh showed W011 and W013, both of medium severity, with an analysis of the same day. We have no analysis of our own for 10.11.0. The Socket page still showed its analysis of 27 December, on a file that left the package in 10.10.1.

The steps to update a skill are now only in the repository README, which is not installed. The installed text drops the condition to update only on an explicit request and the instruction not to retry, download or extract after a failed update. It says instead that Tackle never installs, replaces or deletes a skill. The security guide says that no script imports code from the workspace; it said "loads" before, which was slightly broader.

The tests refuse an instruction to install or replace a skill, an instruction to open a page or search the web, an external link in a guide and a code load by a variable name. Consent for scripts and for the Judgement Layer did not change.

No scanner has confirmed the result. Snyk refused our analyses because the public quota of its service was used up, except one that got no answer in time. Only a new analysis by each service can remove a published warning, and no result is promised.

## Published audits checked

Paths: `maintaining/registry_audits.py`, `MAINTAINING.md`

The pages name no time zone, so an analysis within 14 hours of the release counts as uncertain. The command calls a page clean only when it reads the verdict, the time, the skill and the auditor, and finds no severity of medium or higher. On the pages of 29 December it reported Socket as stale, Snyk with two findings and Gen Agent Trust Hub as stale.

## Version stamp and migration catalog

Paths: `skills/tackle/SKILL.md`, `skills/tackle/references/AGENTS.tmpl.md`, `skills/tackle/references/README.tmpl.md`, `skills/tackle/references/guides/migrate.md`, `skills/tackle/references/guides/migration-catalog.json`, `skills/tackle/scripts/migrate/compact.py`, `maintaining/check_migration_catalog.py`

The catalog check compares the target, the revision and the script digests with the installed files. The package that ships is the one of the second measurement, version stamp included.

## Rule ledger accounting

Paths: `eval/rules/ledger.json`, `eval/rules/unit-dispositions.json`, `eval/rules/gate-exceptions.json`

The two added rules ask to check the risk, and say which conditions wait for the owner and which only need a complete plan. The two changed rules say where Tackle writes and how an owner updates it. The changed ones are safety rules without held-out evidence, so each ships under an exception that the owner accepted on 29 December 2026. All four are recorded as untested.
