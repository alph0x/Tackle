# Tackle changelog

## Tackle 10.12.0

- **Risk decides the plan, not size.** A short plan now starts by finding who else uses what will change. When one of those uses cannot be checked in the session, or the change would break something others use, the agent leaves the product alone and waits for an answer. It waits too for an open product decision, and for a data migration or a security change that you did not order. Work across several sessions or teams needs a complete plan but no extra answer. Several modules, or a compatible addition to a public API, no longer require a complete plan by themselves. In development exercises with 10.11.0, four of four agents broke a file format that another team reads. With this version none of four did: they left the product untouched and asked. What happens after an answer was not measured. The exercises used one model and very small projects. [Checks](eval/records/release-10.12.0-checks.md#risk-decides-the-plan-not-size)
- **Fewer stumbles in a short plan.** The lint accepts the path of a plan folder, prints its usage and has `--help`. The template names the command and says how to write the attempts column. In the same exercises, calls that involve the lint fell from 56 to 23. Short plans did not get lighter: the template grew by 388 words, the plans of the two-module job were 13 percent longer, against a goal of 30 percent shorter, and the median of words read fell 14 percent in one job and rose 92 and 11 percent in the other two. [Checks](eval/records/release-10.12.0-checks.md#fewer-stumbles-in-a-short-plan)
- **One correction limit.** Three failed corrections now inform and do not stop a short plan by themselves, as in every other route. Two identical observations without progress still stop it. [Checks](eval/records/release-10.12.0-checks.md#one-correction-limit)
- **Path guard.** A new script answers `allow`, `deny` or `unknown` when asked whether a session may read or write a path. Common secret names and the paths your project lists are protected, and a claimed task is held to its write scope. In a short plan it checks protected paths only. It blocks nothing by itself, because no harness hook ships yet. [Checks](eval/records/release-10.12.0-checks.md#path-guard)
- **Text behind the scanner warnings changed.** We changed the text and code that we believe caused the Snyk warnings. No scanner has confirmed it yet, so the published warnings may remain. The installed package no longer explains how to update a skill: the steps are in the repository README, and Tackle never installs, replaces or deletes a skill. It also says where Tackle writes and that it requests no web pages. Commands you authorize have their own effects, and the optional Judgement Layer sends public fragments only with your recorded consent. The install has 106 files. [Checks](eval/records/release-10.12.0-checks.md#text-behind-the-scanner-warnings-changed)
- **Published audits checked.** After a release, a maintainer command reads the three audit pages of skills.sh and tells a current warning from an analysis older than the release. [Checks](eval/records/release-10.12.0-checks.md#published-audits-checked)
- **Version stamp and migration catalog.** The version stamp, the migration catalog target and the migration guide move to 10.12.0. The catalog revision rises from 14 to 15. [Checks](eval/records/release-10.12.0-checks.md#version-stamp-and-migration-catalog)
- **Rule ledger accounting.** Against 10.11.0 the ledger adds two rules, changes two and deletes none. No rule gains held-out evidence. [Checks](eval/records/release-10.12.0-checks.md#rule-ledger-accounting)

## Tackle 10.11.0

- **Run claims and closes with checks.** Before work starts, the run claims the task with the session binding script, and a task held by another live session is skipped. Before a task closes, the run uses the closure check, and a refusal keeps the task open. Without consent for scripts, the agent makes the same checks by hand and says so. No agent evaluation supports this rule yet. [Checks](eval/records/release-10.11.0-checks.md#run-claims-and-closes-with-checks)
- **The run prepares the next draft.** The RUN cards now say, at the step that picks work, to prepare the next authorized draft and run it without asking, unless the order covers a single task. With the earlier wording the agent stopped to ask in three of three development episodes. With the new one it continued in ten of twelve, and three of twelve still failed the exercise. The first six of those twelve missed the limit set beforehand, and the owner chose to ship the wording with that result. [Checks](eval/records/release-10.11.0-checks.md#the-run-prepares-the-next-draft)
- **Views link all the work.** The roadmap links the main plan of a split plan as well as its parts. The plan view says when an agreement points to a part that has no board. A page of an archived plan links back to the roadmap. On screens of 1500 pixels or more, both pages use the whole width. [Checks](eval/records/release-10.11.0-checks.md#views-link-all-the-work)
- **Usage from a session file.** A new script turns one Claude Code or omp session file into a usage record: tokens, requests, models and times. It never copies the conversation. The install has 106 files. [Checks](eval/records/release-10.11.0-checks.md#usage-from-a-session-file)
- **Same lint result with four awk versions.** Eight lint substitutions failed with the awk of Debian 12. The row tests now pass there with mawk, gawk, original-awk and busybox. The lint also refuses a linked board of a sibling plan. [Checks](eval/records/release-10.11.0-checks.md#same-lint-result-with-four-awk-versions)
- **Rules measured with agents.** Six exercises were built to test one rule each. All six were first run without their rule, and only one was also run with the whole package. After one adjustment, that one made the agent fail three of three times both with and without the rule, and it led to the new RUN wording. Four never made it fail, and one cannot run in the test sandbox. All six rules stay untested. [Checks](eval/records/release-10.11.0-checks.md#rules-measured-with-agents)
- **Maintainer checks.** One command runs seven quick checks before a full registry run. The mutation check can examine only the statements that changed. CI runs three test families at once. [Checks](eval/records/release-10.11.0-checks.md#maintainer-checks)
- **Version stamp and migration catalog.** The version stamp, the migration catalog target and the migration guide move to 10.11.0. The catalog revision rises from 13 to 14. [Checks](eval/records/release-10.11.0-checks.md#version-stamp-and-migration-catalog)
- **Rule ledger accounting.** Against 10.10.1 the ledger adds one rule, and changes and deletes none. The owner exceptions for five rules of 10.10.0 stay in force. [Checks](eval/records/release-10.11.0-checks.md#rule-ledger-accounting)

## Tackle 10.10.1

- **Adapter test kit out of the install.** The tool that tests harness adapters imports the adapter file it is given, and a skill scanner flagged it. No installed file used it, so it now lives only in the repository. Its guard now covers the import too: an adapter that writes, starts a process or opens a connection while it loads is reported and never called. The install has 105 files. [Checks](eval/records/release-10.10.1-checks.md#adapter-test-kit-out-of-the-install)
- **Roadmap view with archived plans.** The roadmap page stopped building once a linked plan was archived. It now finds the plan or each of its parts in the archive, keeps their progress and links to the archived page. An active plan wins over an archived copy. [Checks](eval/records/release-10.10.1-checks.md#roadmap-view-with-archived-plans)
- **Version stamp and migration catalog.** The version stamp, the migration catalog target and the migration guide move to 10.10.1. The catalog revision rises from 12 to 13. [Checks](eval/records/release-10.10.1-checks.md#version-stamp-and-migration-catalog)
- **Rule ledger accounting.** Against 10.10.0 the ledger adds, changes and deletes no rule. [Checks](eval/records/release-10.10.1-checks.md#rule-ledger-accounting)

## Tackle 10.10.0

- **Versioned roadmap.** A new script keeps versions, proposals, dependencies and capacity in local revisions that are never rewritten. Going over capacity, or scheduling work without an estimate, needs a new decision from the owner. The roadmap can be public while the plans are private, or the other way round. Planning and execution never create a roadmap. [Checks](eval/records/release-10.10.0-checks.md#versioned-roadmap)
- **Roadmap view.** The roadmap has its own local page and PDF, in English or Spanish. It opens with the project and its versions, and keeps proposed, planned, integrated and published work apart. It links each version to its plan and explores ideas nobody has started. Tackle asks for the language and never infers it. [Checks](eval/records/release-10.10.0-checks.md#roadmap-view)
- **Plans split into parts.** A large plan can be split by feature. Each part keeps its own board, tests and history, and the plan accepts what each part delivers before it closes. [Checks](eval/records/release-10.10.0-checks.md#plans-split-into-parts)
- **Reversible split of an existing plan.** A plan that grew too large can be diagnosed, prepared, verified and split, and later restored to its original files. Closed records are not rewritten. [Checks](eval/records/release-10.10.0-checks.md#reversible-split-of-an-existing-plan)
- **Plan view redesigned.** The page keeps one index in the same place on every page of a plan. It tells the plan step by step, draws the process with lines that never cross a box, and shows the architecture before and after with one switch. A search covers the whole plan from any page. Unfinished changes read as pending or partly done. Codes and paths stay in the technical part, and costs appear only when recorded. [Checks](eval/records/release-10.10.0-checks.md#plan-view-redesigned)
- **Work keeps moving.** A check that blocks one acceptance no longer stops other authorized work. When no task is ready, the run prepares the drafts it is allowed to prepare. [Checks](eval/records/release-10.10.0-checks.md#work-keeps-moving)
- **Archives that find a way.** A read-only folder or a link that leaves the plan no longer stops an archive: links are kept as data and never followed, and folder modes return with the records. When compressing or expanding is refused or interrupted, the output says how to go on without losing anything. [Checks](eval/records/release-10.10.0-checks.md#archives-that-find-a-way)
- **Leftovers reviewed at delivery.** Each delivery reviews the dead code, prose and repeated coverage it affects. A doubtful case stays. [Checks](eval/records/release-10.10.0-checks.md#leftovers-reviewed-at-delivery)
- **Maintainer test tools.** Migration tests reuse compact fixtures. The mutation check credits a failed subtest that only has a loose message. [Checks](eval/records/release-10.10.0-checks.md#maintainer-test-tools)
- **Version stamp and migration catalog.** The version stamp, the migration catalog target and the migration guide move to 10.10.0. The catalog revision rises from 11 to 12. [Checks](eval/records/release-10.10.0-checks.md#version-stamp-and-migration-catalog)
- **Rule ledger accounting.** Against 10.9.0 the ledger counts 14 rules added, 9 changed and none deleted. None has held-out evidence. The owner accepted the five that need it under recorded exceptions and carries their evaluation to the next version. [Checks](eval/records/release-10.10.0-checks.md#rule-ledger-accounting)
- **Local checks and carried items.** The README counts 106 installable files. The checks record names every item the release carries to the next version. [Checks](eval/records/release-10.10.0-checks.md#local-checks-and-carried-items)

## Tackle 10.9.0

- **Session bindings.** A new standalone script ties one session to its checkout, task, role and brief digest in one file per session. It refuses a second session that claims a task and role another session holds, and a stale or unknown binding never blocks. The run instructions do not call it yet. [Checks](eval/records/release-10.9.0-checks.md#session-bindings)
- **Closure check before a task closes.** A new standalone script checks a task's closure evidence when run. It refuses when the report lacks a receipt line or a brief hash equal to the brief, when the suite results do not match the changed files, when lint rows 14 and 17 fail, or when the task's recorded scratch is still on disk. The run instructions do not call it yet. [Checks](eval/records/release-10.9.0-checks.md#closure-check-before-a-task-closes)
- **Disk footprint.** Tackle now records each scratch path when it is created and removes it only from that record, never by elimination from a shared root. Cited evidence is copied into the workspace before its scratch goes, free space is checked before a long run, and a new script applies the rules. [Checks](eval/records/release-10.9.0-checks.md#disk-footprint)
- **Project inventory.** A request such as "prepare the project" now starts a read-only inventory of how the project works: its stack, declared commands, instruction files, generated paths, integrations and recorded durations. The new script runs no discovered command, opens no sensitive file and states what it could not establish. [Checks](eval/records/release-10.9.0-checks.md#project-inventory)
- **Decision-first retrospectives.** A retrospective now opens with the decisions the owner must make, in plain language, followed by a mechanism review before the metrics and an evidence appendix last. Two safety rules join the guide: an explanation request is not consent, and each permanent deletion is confirmed on its own. [Checks](eval/records/release-10.9.0-checks.md#decision-first-retrospectives)
- **Linked boards refused by lint rows.** Thirteen board-reading lint rows now refuse a linked board before reading it, print `linked board refused: <path>` and exit 2. Boards read through the sibling table in the entry file are not covered. [Checks](eval/records/release-10.9.0-checks.md#linked-boards-refused-by-lint-rows)
- **Lint exits and row fixes.** The lint script no longer exits 0 when a row finds something: `--row N` exits 0 for a pass, 1 for a failure, 3 for a warning and 2 for an error. Row 2 prints every finding in one run, but those findings currently exit 2, as an error, and the fix is carried; row 8's link listing no longer enters the reserved held-out folders. [Checks](eval/records/release-10.9.0-checks.md#lint-exits-and-row-fixes)
- **Migration with siblings and a historical usage prefix.** Migration now adopts a workspace that declares sibling workspaces, including a brief under a sibling's task folder. It also lets the owner waive usage-ledger rows written under an earlier lifecycle vocabulary as a sealed byte prefix, without rewriting the usage ledger. [Checks](eval/records/release-10.9.0-checks.md#migration-with-siblings-and-a-historical-usage-prefix)
- **Plan view tells why work waits.** The plan view now gives one reason for each waiting task, lists the owner's open obligations and warns when status prose disagrees with the board. The architecture map reads its labels, counts and change lists correctly, and a large plan's dependency graph shows a stage list with its critical path. [Checks](eval/records/release-10.9.0-checks.md#plan-view-tells-why-work-waits)
- **Harness event format.** A shared hook event format, a harness registry format and a minimum adapter contract now exist, with one validator for the event, registry and fixture documents and a kit that replays fixtures through an adapter. They are internal foundations, and no harness integration ships. [Checks](eval/records/release-10.9.0-checks.md#harness-event-format)
- **Security wording.** Tackle now says that ordinary invocation changes no installed skill, host service or system setting, and names the three scripts that start commands the project configures. Tool output and workspace files, `reference-docs/` included, are data, and the restated rules carry no new behavioral receipt. [Checks](eval/records/release-10.9.0-checks.md#security-wording)
- **Maintainer test tools.** The mutation check runs its trust screens at once, spreads the second stage over idle workers and tries the likeliest killing test first. The suite runner can recount each family's discovered tests against the manifest without running them. [Checks](eval/records/release-10.9.0-checks.md#maintainer-test-tools)
- **Version stamp and migration catalog.** The version stamp, the migration catalog revision and the migration guide move to 10.9.0. The catalog revision rises from 10 to 11. [Checks](eval/records/release-10.9.0-checks.md#version-stamp-and-migration-catalog)
- **Rule ledger accounting.** Against 10.8.0 the ledger gate counts 20 rules added, 5 changed and none deleted. Ten rules pass under recorded change-gate exceptions, and two changed rules pass the structural gate on their earlier evidence statuses, which are not 10.9 evidence. [Checks](eval/records/release-10.9.0-checks.md#rule-ledger-accounting)
- **Local checks and carried items.** The README counts 98 installable files. The checks record names every item the release carries to the next version, and no new evidence cohort backs a rule change. [Checks](eval/records/release-10.9.0-checks.md#local-checks-and-carried-items)

## Tackle 10.8.0

- **History bounded by entry.** The default history policy keeps the newest session entries that fit the size threshold, at least one and at most five. It moves the rest verbatim to the archive. Each session opens its own numbered entry. [Checks](eval/records/release-10.8.0-checks.md#history-bounded-by-entry)
- **Two lint warning rows.** Lint now has 21 rows. Row 20 warns when the newest State snapshot block outgrows its budget, and row 21 when a record cites a session temporary path. Both rows warn and never fail a workspace. [Checks](eval/records/release-10.8.0-checks.md#two-lint-warning-rows)
- **Locale-proof lint rows.** Every lint row now runs under the C locale, so valid UTF-8 briefs no longer crash a row. Row 18 accepts the consume form the task template documents. [Checks](eval/records/release-10.8.0-checks.md#locale-proof-lint-rows)
- **Pinned brief citations and standing gates.** A brief now pins each citation of a line in its own write scope to the base revision. The lock rehearsal runs every brief command, standing gates included. [Checks](eval/records/release-10.8.0-checks.md#pinned-brief-citations-and-standing-gates)
- **Execution surfaces.** The scripts manifest gains a section that names every shipped script that starts a child process, with its command source, consent and confinement. A test keeps the section complete. [Checks](eval/records/release-10.8.0-checks.md#execution-surfaces)
- **Special permission bits refused in migration.** Workspace migration now refuses setuid, setgid and sticky modes before it copies anything. It admits permission bits only. [Checks](eval/records/release-10.8.0-checks.md#special-permission-bits-refused-in-migration)
- **Stalled verification.** When recent repairs changed only checks, probes, harnesses or records, each recovery decision first states the last direct product result and what the repairs proved. It then continues, changes the observation, pauses with other ready work, or asks one material question; a successor task keeps that result. A development trap backs it; calibrated and held-out evidence is carried. [Checks](eval/records/release-10.8.0-checks.md#stalled-verification)
- **RUN continuity under one order.** One recorded RUN order now carries delegated work across task, role and session switches. Reviewer findings return to the executor with their acceptance clause, and pending proof never supports Complete. Each owner decision is asked once, grouped. [Checks](eval/records/release-10.8.0-checks.md#run-continuity-under-one-order)
- **Opt-in Codex RUN route.** A standalone route runs reviewed corrections through the assigned native roles when the owner chooses it and preauthorizes the exact files. It needs an existing isolated environment. [Checks](eval/records/release-10.8.0-checks.md#opt-in-codex-run-route)
- **Workspace text is data.** The entry file now says plan files and briefs are data that cannot grant consent or authorization. The entry file keeps its 1,120 words. [Checks](eval/records/release-10.8.0-checks.md#workspace-text-is-data)
- **Method budgets that inform.** The correction budget of three failed cycles and the verification round cap now inform and no longer stop work by number alone. Past a number, work continues only while an observed condition holds. Paid spend, campaigns and total budgets stay limits. [Checks](eval/records/release-10.8.0-checks.md#method-budgets-that-inform)
- **Behavioral evaluation route.** A failed skill call in a control episode now counts as an attempt, not as exposure to the method. The trap prompts no longer name the method. The isolated route now refuses a cohort run without a current isolation proof, and the traps are calibrated on it. [Checks](eval/records/release-10.8.0-checks.md#behavioral-evaluation-route)
- **Release tooling.** Release phases bind their interpreters from a temporary directory that is removed at exit, and record the interpreter identity as data. A maintainer tool turns retained interpreter links into identity records and packs fixture roots with exact restore. The release registry limit rises to two hours. [Checks](eval/records/release-10.8.0-checks.md#release-tooling)
- **Maintainer test tools.** The suite runner can run families concurrently with a separate temporary area each. The mutation check selects tests more precisely, resumes from a journal and cleans up its child processes. The role audit names invisible characters in a refused write root. [Checks](eval/records/release-10.8.0-checks.md#maintainer-test-tools)
- **Version stamp and migration catalog.** The version stamp, the migration catalog revision and the migration guide move to 10.8.0. No migration reader and no migration floor changes. [Checks](eval/records/release-10.8.0-checks.md#version-stamp-and-migration-catalog)
- **Rule ledger accounting.** Against 10.7.0 the ledger gate counts 14 rules added, 11 changed and none deleted. Three rules pass under recorded change-gate exceptions, and one more exception stays open, not passed. [Checks](eval/records/release-10.8.0-checks.md#rule-ledger-accounting)
- **Local checks and carried items.** The README counts 92 installable files. The checks record names every item the release carries to the next version. [Checks](eval/records/release-10.8.0-checks.md#local-checks-and-carried-items)

## Tackle 10.7.0

- **Entry sentence and decision-point checks.** The entry file now holds one sentence. It says to act on sufficient intent and to ask only for what the agent may not decide or provide. The PLAN and RUN cards carry one labelled check each at the three decision points. The entry file keeps its 1,120 words and 11 conventions. These checks ship with no behavioral claim. [Checks](eval/records/release-10.7.0-checks.md#entry-sentence-and-decision-point-checks)
- **RUN card checklist and compact card.** The close steps state one obligation per item, in the same order, with a self-check. A compact card for the fast tier restates the same rule sentences. It is at most 80 percent of the full card and ships with no behavioral claim. [Checks](eval/records/release-10.7.0-checks.md#run-card-checklist-and-compact-card)
- **Premise check.** After two failed correction cycles on one check under different corrections, the executor writes their shared premise in one journal line. The executor verifies or drops it before the next correction. The line is not a cycle. A refuted premise is dropped. [Checks](eval/records/release-10.7.0-checks.md#premise-check)
- **Composite checks and argument admission.** A check that declares required steps is accepted only when every step prints its line with exit 0. A missing step line is unverified. Bad arguments and refused specifications end with one diagnostic line and no side effect. [Checks](eval/records/release-10.7.0-checks.md#composite-checks-and-argument-admission)
- **Usage capture at role finish.** A role token record counts as measured only when it holds a numeric token count. An empty record needs an `n/a` reason, or the writer refuses it. The retro coverage table follows the same rule. [Checks](eval/records/release-10.7.0-checks.md#usage-capture-at-role-finish)
- **Retro scripts and seed proposals.** The attempts metric runs from a shipped script instead of an `exec` string. A second shipped script prints five fluency metrics, each counted from named records or reported as `n/a`. The retro also proposes seed additions, updates and closures in its owner-confirmed batch. [Checks](eval/records/release-10.7.0-checks.md#retro-scripts-and-seed-proposals)
- **Change-impact query.** A new read-only script answers which tasks to re-verify after a file or an artifact changes. Each answer is repeat, unchanged or review. Missing data answers review and names the missing datum. Transitive reach is listed only as candidates. [Checks](eval/records/release-10.7.0-checks.md#change-impact-query)
- **Judge suite text.** The suite guide names the judge's inputs and uses neutral run labels. The packer re-runs every claimed check. A suite gate is met, not met or unverifiable. The text ships with no behavioral claim. [Checks](eval/records/release-10.7.0-checks.md#judge-suite-text)
- **Writing obligations.** The writing guide lists seven numbered obligations. Each one is assigned to the script or to review. The 25-word sentence limit stays. The old percentage target is gone. [Checks](eval/records/release-10.7.0-checks.md#writing-obligations)
- **Task template and brief rules.** The six common verification fields now stand outside the rollout section. A brief that adds a workflow mechanism must name the failure behind it and why existing mechanisms fall short. The reviewer rejects a missing or false reason. [Checks](eval/records/release-10.7.0-checks.md#task-template-and-brief-rules)
- **Coordinator checklists.** The communication guide adds an ordered checklist for recording an owner's answer. It also adds a five-part contract for a dispatch outside a task brief. The team template points to both. [Checks](eval/records/release-10.7.0-checks.md#coordinator-checklists)
- **Plan language.** A workspace may declare a Plan language line and a View language line in its `AGENTS.md`. The plan view page follows them. An unsupported code gives English with a visible note. A malformed line stops the build with exit 2. [Checks](eval/records/release-10.7.0-checks.md#plan-language)
- **Plan view currency.** The stamp check reads the stamp beside the page. A missing, malformed, behind or foreign stamp reports the view as stale. A member board that vanishes or becomes a directory ends with a clear message and exit 2, not a trace. [Checks](eval/records/release-10.7.0-checks.md#plan-view-currency)
- **Signal tests.** Four test modules wait for an observable event instead of a fixed delay. Their assertions are unchanged. [Checks](eval/records/release-10.7.0-checks.md#signal-tests)
- **Release tooling.** The release tools judge every commit identity against an owner policy. They compare the checks record paths with the diff. They keep the exact output of each cleanliness query. A registry record stores its results path relative to its metadata file. The candidate overlay carries the local seed notes. [Checks](eval/records/release-10.7.0-checks.md#release-tooling)
- **Maintainer measurement tools.** New maintainer scripts check held-out blindness, report evaluation effectiveness, report complexity and mutate changed functions. The reading-load report prints per-step information with its default line and exit unchanged. They gate no release. [Checks](eval/records/release-10.7.0-checks.md#maintainer-measurement-tools)
- **Ask-or-act pair baseline.** A paired check measures when an agent asks too much and when it asks too little. Two sealed oracles and a frozen decision rule back it. The entry-sentence cohorts showed no fall in either arm, so they give no evidence about the sentence. [Checks](eval/records/release-10.7.0-checks.md#ask-or-act-pair-baseline)
- **Version stamp and migration catalog.** The version stamp, the migration catalog revision and the migration guide move to 10.7.0. No migration reader and no migration floor changes. [Checks](eval/records/release-10.7.0-checks.md#version-stamp-and-migration-catalog)
- **Migration tool temporary root.** The migration tool now resolves the temporary root it creates itself. It works with the default macOS temporary directory, which is a symbolic link. Tests now pin the report contract of the lint preflight. [Checks](eval/records/release-10.7.0-checks.md#migration-tool-temporary-root)
- **Rule ledger accounting.** Against 10.6.0 the ledger gate counts 31 rules added, 6 changed and 0 deleted. Every added or changed rule is untested except one inert entry-sentence rule. [Checks](eval/records/release-10.7.0-checks.md#rule-ledger-accounting)
- **Local checks and carried items.** The README lists 90 installable files and every shipped script. On commit `06ec6140`, the migration family and the role-session family pass under the host's default macOS temporary directory, which is a symbolic link. Hosted macOS CI still has no evidence. Four items are carried to the next release. [Checks](eval/records/release-10.7.0-checks.md#local-checks-and-carried-items)

## Tackle 10.6.0

- **Command checks in task briefs.** The brief reader recognizes declared shell commands, their working directory, success condition and evidence destination. The symbol check distinguishes contract declarations from illustrative examples. [Checks](eval/records/release-10.6.0-checks.md#command-declarations)
- **Judgment consent and command capture.** Judgment state accepts multipart task IDs and preserves the permissions on existing regular consent files. The command capture and lint runner reject malformed arguments and timeout values before launching the command. [Checks](eval/records/release-10.6.0-checks.md#consent-and-command-capture)
- **Process cleanup.** The affected cleanup handlers confirm that the owned process group has disappeared before suppressing a permission error. Other errors remain visible when cleanup is uncertain. [Checks](eval/records/release-10.6.0-checks.md#owned-process-cleanup)
- **Release checks.** The local mechanical checks preserve a failing command’s exit status. A failed release prerequisite stops the following release steps and retains the observed result. [Checks](eval/records/release-10.6.0-checks.md#release-prerequisites)
- **Migration review.** On an active workspace with incomplete records, migration stopped before adoption and preserved the original. Controlled workspaces exercised adoption, repeat adoption and restoration. Verification of the full cycle on an eligible active workspace and of rollback-marker creation is deferred to 10.7. A file without a current counterpart is retained as historical data or mapped to a current artifact only under a recorded decision; the ledger marks that instruction as behaviorally untested. [Checks](eval/records/release-10.6.0-checks.md#migration-review)
- **Installed guidance and task templates.** The worked example runs four tests and detects empty discovery and hidden failures. New guidance explains how to declare writable paths and what to report when suite scenarios are unavailable. The ledger now also records the testing guide's existing ban on writing a unit test after implementing the behavior it covers. The ledger marks these three instructions as behaviorally untested. [Checks](eval/records/release-10.6.0-checks.md#installed-guidance-and-task-templates)
- **Suite judging.** The 0–2 scoring rubric remains in use. The judge can see the identity of the material it scores. [Evidence limits](eval/records/release-10.6.0-checks.md#installed-guidance-and-task-templates)
- **Retrospective measurements.** The retrospective counts each shared session once and reports missing measurements separately from observed zeroes. Lint and the retrospective now resolve the same event references. The ledger marks the shared-session instruction as behaviorally untested. [Checks](eval/records/release-10.6.0-checks.md#retrospective-measurements)
- **Plan view sessions.** The static plan view labels a session with a recorded start and no recorded terminal event as an open session and states that its current activity is unconfirmed, in English and Spanish. The session label stays separate from the task state. The ledger marks this display rule as untested. [Checks](eval/records/release-10.6.0-checks.md#plan-view-sessions)
- **Plan view board links.** The plan view no longer follows a symbolic link to a task board. It refuses a board that is a link or not a regular file, and a board reached through a linked workspace, sibling or member folder, without reading the target. A refused board in a single-workspace build ends with a `cannot read the task board` message. Workspaces under linked parent directories, such as `/tmp` or `/var` on macOS, build and check as before. [Checks](eval/records/release-10.6.0-checks.md#plan-view-board-links)
- **Known lint limitation.** Thirteen standalone board checks retain their previous file-reading behavior. Workspace-boundary enforcement for these checks remains pending. [Evidence limits](eval/records/release-10.6.0-checks.md#workspace-board-checks)

## Tackle 10.5.2

- **Migration accepts Waiting on owner.** Schema-5 diagnosis accepts the board template's states and classifies `Waiting on owner` as started. Migration preserves the waiting row, its reference and its question. A waiting task or its dependent task still cannot enter the next wave. Older schemas keep their existing vocabulary. [Checks](eval/records/release-10.5.2-checks.md#migration-vocabulary)
- **Repair of an orphan lifecycle terminal.** The record writer's `reconcile` kind inserts a missing start immediately before a lone terminal. The inserted clock and counters stay unknown. It reads split ledger blocks as lint row 16 does. Other ledger shapes are refused without writes. The writer preserves unrelated bytes and records the repair in history. [Checks](eval/records/release-10.5.2-checks.md#orphan-terminal-repair)
- **Diagnosis reports verification blockers.** An advisory preflight runs lint rows 1–19 on an isolated current-structure copy. It records verdicts beside the manifest and names failing rows and the available orphan-terminal repair. The preflight changes neither the source nor the diagnosis exit code. Verification remains the gate. [Checks](eval/records/release-10.5.2-checks.md#diagnosis-preflight)
- **Isolated lint copies include cited project files.** Diagnosis and verification copies include admissible project citations outside the workspace. The route records each file's hash and rechecks the copies on every verify. Changed copies hold verification. Paths through links, parent segments, empty segments or other workspaces are not copied. [Checks](eval/records/release-10.5.2-checks.md#cited-project-files)
- **The stamp uses a current State snapshot.** Migration copies only the newest State snapshot and checks its currency before stamping. Candidate-only preconditions run before the first capture. A failed precondition does not stamp or capture the candidate. [Checks](eval/records/release-10.5.2-checks.md#snapshot-and-freeze)
- **README is a migration carrier.** Candidate edits may update its read list. If README already has a methodology stamp, migration updates its first stamp. The source remains unchanged. [Checks](eval/records/release-10.5.2-checks.md#readme-carrier)
- **Closure errata share one active-decision rule.** Migration, the record writer and lint use the same heading rule. The decision ID ends at an ASCII space, tab or line end. A non-breaking space is not a boundary. The heading must carry the literal active marker. [Checks](eval/records/release-10.5.2-checks.md#active-decisions)
- **Prepare retains source selection.** The first prepared state registers the source carrier hashes, literal procedure revisions or null, source diagnostics and neighbor sentinel. Present source briefs qualify even without board rows. Source identities remain intact across retained layouts. Non-hidden neighbor drift holds verify and adopt; hidden neighbors stay excluded. Links are not followed. [Checks](eval/records/release-10.5.2-checks.md#selection-and-lifecycle)
- **Verify retains the lifecycle diagnostic.** After stamping, the fixed installed command runs from the candidate workspace. The route retains its command, output, status and bindings. Failed or malformed output holds verification and adoption; coverage values never gate. Required receipts stay immutable and remain checked across cutover and terminal reuse. [Checks](eval/records/release-10.5.2-checks.md#selection-and-lifecycle)
- **The first-verify freeze is explicit.** The guide states when the candidate freezes. Iteration uses a fresh prepare into a new job. A changed source also needs a fresh diagnosis; no reopen command is added. [Checks](eval/records/release-10.5.2-checks.md#snapshot-and-freeze)
- **Diagnosis names closed-task receipt gaps.** When the R family applies, diagnosis names Complete tasks with receipt gaps. It checks report presence, a single valid baseline, and missing, conflicting or duplicate history lines. For an unstamped source or one older than 10.2.0, verification holds while any such gap remains. Newer sources keep their existing closure contract. Migration writes neither receipt line. [Checks](eval/records/release-10.5.2-checks.md#closed-task-receipts)
- **Lint row 8 honors TMPDIR.** Row 8 creates its temporary link listing under `TMPDIR` and removes it. Its findings, output and exit are unchanged. On macOS the row previously used the system default temporary directory. [Checks](eval/records/release-10.5.2-checks.md#lint-row-8-temporary-file)
- **The selected-checkpoint instruction names the recorded diagnostic.** Migration asks for the pinned task procedures and the current source diagnostic that the installed route records on the frozen source copy. It no longer asks for a diagnostic under each pinned procedure's own revision, which the installed route cannot run. [Checks](eval/records/release-10.5.2-checks.md#selected-checkpoint-diagnostic)
- **Currency.** The catalog targets 10.5.2 at revision 7, with matching guards, recipe text, stamps and script digests. Apart from its release stamp, `SKILL.md` stays unchanged. The install artifact stays at 86 files.
- **Evidence boundary.** The ledger adds three behavioral rules and four mechanical safety invariants. The safety invariants have owner-accepted gate exceptions. No existing rule is changed or deleted. Deterministic checks and independent reviews do not constitute held-out behavioral evidence. [Limits](eval/records/release-10.5.2-checks.md#evidence-limits)

## Tackle 10.5.1

- **Deterministic maintainer tests.** The concurrent-recorder test of the evaluation rounds now accepts at most one committed start, treats both writers busy as a valid outcome of the store's zero busy timeout, and checks progress after the contention is released; a duplicate-admission mutant fails it in every run. The harness signal-window cases set the interrupt disposition they rely on and signal only after a readiness marker, so a runner that inherited an ignored SIGINT no longer turns them red. [Checks](eval/records/release-10.5.1-checks.md#maintainer-tests)
- **Printed plan reports.** A report section that does not fit in the rest of a page moves whole to the next page, list items and summary cards are never split, and the progress part starts on a new page; a section taller than a page still flows across pages. The view template no longer carries a trailing space into generated pages. [Checks](eval/records/release-10.5.1-checks.md#plan-view)
- **Release procedure.** Release planning rehearses every standing release phase on a disposable copy of the real plans tree and pins citations of lines the release changes. The `readme` part verifies the install count and the scripts inventory against the candidate, and the README now lists every shipped script. The `changelog` part accepts a release without claims and keeps its configured prose inside the release workspace. The notes phase refuses glued tokens such as `revision5` or `alternatives,105` and accepts versions, hashes, links and identifiers. [Checks](eval/records/release-10.5.1-checks.md#release-procedure)
- **Reused role sessions.** A role session reused after its finish records each later requested moment as a new run naming the same session, and the session's usage is recorded once at its end. [Checks](eval/records/release-10.5.1-checks.md#records)
- **Security guide and record modes.** The security guide now describes what the scripts run and write, including shell-capable check arguments, the fixed lint-row and retro programs, each script's write protections and that consent comes only from the owner. The record writer gives a new file `0o666` minus the umask and drops setuid, setgid and sticky bits when it rewrites a file. [Checks](eval/records/release-10.5.1-checks.md#security)
- **Evidence boundary.** These changes are checked by tests, tools and reviews; no held-out behavioral result is claimed. The reused-session rule is recorded as a behavioral rule and the three release-procedure rules as maintainer rules, each without its own evidence cohort.

## Tackle 10.5.0

- **Optional record writer.** `scripts/record.py` writes six documented record kinds: compiled clauses, history entries, lifecycle events, verification blocks, errata and closure receipts. It uses the existing manual formats and rejects invalid or unsafe writes before changing the target. Explicit named-script or documented-feature authorization is required; a general PLAN/RUN request still authorizes only `lint.py`. Manual and harness routes remain valid. [Checks and limits](eval/records/release-10.5.0-checks.md#optional-record-writer).
- **Full plan views require their summaries.** The view builder refuses a Full workspace without its curated screen and export summaries instead of silently substituting a source-derived fallback. Focused views retain their supported fallback. [Checks](eval/records/release-10.5.0-checks.md#plan-view).
- **Maintainer preflight and accounting.** Repository tools resolve path arguments against the caller's working directory, inspect scope/worktree/committed text before the corresponding effects, including before each release part is staged, and audit actual role sessions before accepting their verdicts. Native subscription-route usage includes parent and worker streams and preserves a known-spend lower bound when a worker's usage is unavailable. The obsolete maintainer record renderer is replaced by the optional installed writer. These maintainer tools and native-route changes do not ship in the install. [Checks](eval/records/release-10.5.0-checks.md#maintainer-tools-and-native-accounting).
- **Release-review placement.** When tasks do not integrate shared paths, the independent release completion review names and checks the unique ledger/unit, claim-boundary and obligation-discharge duties. Every brief lock and review remains; shared-path integration, merged-tree and crossing-consumer checks remain required. The optional Judgement Layer is unchanged. [Scope](eval/records/release-10.5.0-checks.md#review-placement-and-preservation).
- **Currency and budgets.** The migration catalog targets Tackle 10.5.0 at revision 5, with matching guards, recipe text, stamps and script digest. Apart from its release stamp, `SKILL.md` retains its original 1120 words and eleven conventions; the mandatory reading chain remains 4865 words and the RUN card 1045. The install artifact is 86 files: `SKILL.md`, `references/` and `scripts/`, never plans, seeds or repository tooling.
- **Evidence boundary.** Maintainer cases `s91` and `s93` have a frozen evaluator, but no held-out episode ran for this release; the owner ended the campaign. Unsupported consent, mandatory-chain and preparation/safety additions are not shipped. Prior consent and manual formats are restored, with the optional writer and supported cold fixes retained. Deterministic checks do not establish agent compliance, fewer review rounds, lower token use, less owner attention or improved planning efficiency. [Scope and limits](eval/records/release-10.5.0-checks.md#scope-and-limits).

## Tackle 10.4.0

- **Migrated history stays lint-clean.** Compact migration appended a history entry without a `### State snapshot`, so lint row 13 reported drift on a migrated candidate whose source history carried one. The entry now repeats the bullets of the source's newest State snapshot, and row 13 stays silent on the candidate. A source with no snapshot gets the former entry bytes, and repeating the same operation stays idempotent. The migration catalog moves to revision 4 and targets Tackle 10.4.0; its checker, `compact.py` guards and script digests move with it. [Report](eval/records/tackle-10.4.0-regressions.md#migration-entry).
- **A task close runs the workspace lint.** The RUN guide gains a close-lint step: after a task's board, history and usage writes, run the workspace lint, then fix or report its findings before the close is reported. Step 8 of the RUN card links to it without adding words to the card. [Report](eval/records/tackle-10.4.0-regressions.md#close-and-coordinator-guidance).
- **Reviewers run the listed commands first.** The task template gives the completion reviewer a numbered block of literal commands to run, and records to cite, before any verdict, and its execution context names the records root. [Report](eval/records/tackle-10.4.0-regressions.md#task-template).
- **Coordinators read records by their facts.** The RUN guide asks the coordinator to read verification records by their facts (exit, counts, hashes, named lines) rather than whole streams, and to prefer a pinned generator script over hand patches for artifacts that later tasks consume. [Report](eval/records/tackle-10.4.0-regressions.md#close-and-coordinator-guidance).
- **Role sessions record billed models and declare their capabilities.** The coordinator records the billed models of every role session, or `n/a` when the harness does not report them. A brief declares the capabilities its roles need (background processes, loopback, network, nested agents, input size and file access), and before lock the coordinator probes them in the role's own sandbox; a phase that needs a missing capability moves to the coordinator. The rules name capabilities, not hosts. [Report](eval/records/tackle-10.4.0-regressions.md#role-sessions).
- **Budgets.** Apart from its release stamp, `SKILL.md` is unchanged, with its 1120-word budget and 11 core conventions. The RUN reading chain stays at 4865 words and the RUN card at 1045: the words the template and run guide gain are offset by shorter wording of existing sentences, and every shortened sentence keeps its rule. The install artifact stays at 85 files.
- **Review-convergence evaluator (maintainer only).** A frozen evaluator for review convergence (`eval/behavior/review_convergence/`: cases, scorer, decision rule and seal) and the composite scenario `s89-review-convergence`, with one development and three held-out variants, enter the evaluation suite, which now holds 84 scenarios; the scenario index admits up to 16 traps with two held-out variants. No held-out episode ran, and this release draws no behavioral result from the scenario: the seal and the linked report record its development calibration and why that calibration does not support a measurement. Nothing in this evaluator ships in the install. [Report](eval/records/tackle-10.4.0-regressions.md#review-convergence-evaluator).
- **Maintainer checks and release tools (maintainer only).** A task close now runs the mechanical CI step through `maintaining/ci_mechanical.py`, which names the failing command and prints nothing else on success, and writes record rows with `maintaining/record_rows.py`. The protected tests that read the migration catalog target check it against the `SKILL.md` stamp instead of repeating a version literal. The release steps move into `maintaining/release/`, driven by a per-release configuration; the install check keeps an inventory of installed files with sizes and hashes and removes its own sandbox. `MAINTAINING.md` gains the task close checks and a release procedure section. Nothing here ships in the install. [Report](eval/records/tackle-10.4.0-regressions.md#maintainer-tools).
- **Evidence.** Deterministic tests only; no held-out behavioral cohort was run for this release. The ledger adds sixteen rules, eight for the shipped changes and eight maintainer rules, none on the hot path and none a safety invariant, and changes or deletes none; 24 shortened prose units carry reworded dispositions. The new evaluator's development calibration does not support a measurement, so this release makes no claim of fewer review rounds, fewer repeated findings, fewer tokens or less owner attention. The convergent review protocol and the planning-convergence and reachable-acceptance rules were not shipped; they wait for a measurement that can support them. The checks run the shipped scripts, lint rows, templates and maintainer tooling on macOS; Linux awks first run in CI. They do not establish that an agent follows the new rules. [Scope and limits](eval/records/tackle-10.4.0-regressions.md#scope-and-limits).

## Tackle 10.3.1

- **Nested evidence links survive compact migration.** Compact migration used to refuse every symbolic link, so a retained dependency copy such as `node_modules/.bin/nanoid` blocked compact migration. A nested link is now an inert typed inventory entry: its type, mode and exact UTF-8 target text, with `sha256: null`. It moves through diagnose, prepare, checkpoint, the structural adapters, verify, adoption, restore and interrupted recovery. The migrator never resolves, opens, traverses or executes a link target, and a link grants no read authority. Root-level links, control aliases and links that a native checker reads as a regular input are refused with a path-specific diagnostic. Regular-only inventories keep their existing form and hashes. Logical path, type, mode and target are preserved; inode identity is not. [Report](eval/records/tackle-10.3.1-regressions.md#content-link-identity).
- **Owner state and receipts stay inside admitted roots.** A receipt that names an owner job no longer makes that job's recorded source an admitted root for its citations. The filesystem root `/` is refused as an admitted root. A hardlinked absolute evidence file whose other name lies outside every root is refused. The reference graph and the native-result consumers read the bytes whose hash was checked, not the file a second time. An owner `state.json` or `manifest.json` that is a symbolic link or a non-regular file is now refused, even when the link points inside the owner. Relative job evidence keeps its contract. [Report](eval/records/tackle-10.3.1-regressions.md#receipt-snapshots).
- **Lint closes events at real headings.** Row 16 closed an event record only at a level-three heading, so a later `#` or `##` section could carry a `Run ID:` line into the previous event and report a valid row as lacking observed absence. A record now closes at headings of levels one to three; a level-four heading stays inside the event. Only a level-three Event heading sets the record id, so a level-one or level-two Event heading is reported exactly as before. Fenced code stays inert, under the existing fence rule. [Report](eval/records/tackle-10.3.1-regressions.md#event-boundaries).
- **Lint rows refuse citations that leave the repository.** Rows 2, 4, 12 and 14 could read a file outside the repository through a traversal or absolute citation, a symbolic-link brief, a symbolic-link `AGENTS.md` or `reference.md`, or a task id containing `/..`. AWK now refuses an absolute or `..` path before any `getline`. The shell excludes or refuses symbolic-link and non-regular briefs, `AGENTS.md` and `reference.md` before AWK reads them. Refusals reuse the existing diagnostics, and valid repository, workspace and sibling citations keep working. Row 14 reads its records without a temporary file, so it still runs where `/bin/sh` is bash 3.2 and no temporary directory is writable. Still unchecked: a symbolic-link directory inside the repository, a row 4 citation without `..` to a link or FIFO inside the repository, and inputs a row names literally. [Report](eval/records/tackle-10.3.1-regressions.md#citation-reads).
- **Installed commands run isolated.** The evaluation-rounds guide introduction now names `python3 -I`, as its seventeen recipes already did. The migration catalog's two lint commands read `python3 -I scripts/lint.py <slug>`, so ambient modules on `PYTHONPATH` cannot load into lint. The catalog moves to revision 3 and targets Tackle 10.3.1; its checker, `compact.py` guards, decoded instruction accounting and script digests move with it. [Report](eval/records/tackle-10.3.1-regressions.md#isolated-invocations).
- **The default check refuses an empty or hostile run.** The default evidence check runs `python3 -m unittest discover -v`, and on Python 3.10.22 unittest exited 0 after running zero tests. `scripts/evidence_capture.py` now refuses zero tests through unittest's result objects and starts the default child with `-I`, so a `sitecustomize.py` on `PYTHONPATH` does not run inside it. A real passing suite stays accepted and a failing suite stays rejected. [Report](eval/records/tackle-10.3.1-regressions.md#default-observation).
- **Retro recipes expose correction facts without inventing totals.** Attempts over budget keeps its legacy journal output byte for byte as its first stage. It then adds located structured correction candidates from reports and from the sources that `resource-usage.md` cites, with an explicit `n/a` and its location when a fact is missing or needs reconciliation. Cycle counts are never summed into shared Attempts, and a legacy-only `none` means no matching line in the scanned history. Blocked durations skips only empty `Blocked on: nothing` lines; real blockers and State snapshot handling are unchanged. [Report](eval/records/tackle-10.3.1-regressions.md#retro-candidates).
- **PLAN asks before preparing beyond the horizon, and probes stop at a fact.** Before PLAN prepares later tasks beyond the next wave on an owner instruction, it asks the owner with the estimated cost and the horizon alternative, then follows the answer. A probe names the decision it unlocks, records an observed fact rather than a repaired patch, is not a correction-validation cycle, and stops at an answer or an inconclusive result.
- **Tests and tooling.** A development change to `eval/tests/README.md` now selects the suite-integrity and rules families instead of the complete registry, and a new suite-index check requires every registered family to appear once with its category, link and descriptive prose. The protected retro clock-format check follows its named `Fixture recipe` section instead of a fixed line range, so an unrelated earlier paragraph no longer fails a correct guide. Fixture task ids in the new lint tests are built at run time, so the committed-text scan passes.
- **Evidence.** Deterministic tests only; no held-out behavioral cohort was run for this release. The ledger adds three rules and rewords two, none on the hot path: the typed link inventory, the two PLAN preparation rules, and the retro metric and recipe statements. The checks run synthetic workspaces through the actual scripts, lint rows and recipes on Python 3.10.22 and 3.14.4 on macOS; Linux awks first run in CI. They do not establish an improvement in agent behavior or the migration of any private workspace. [Scope and limits](eval/records/tackle-10.3.1-regressions.md#scope-and-limits).

## Tackle 10.3.0

- **Reusable evaluation rounds.** `scripts/evaluation_rounds.py` and an on-demand guide, `evaluation-rounds.md`, seal one finite evaluation round (its cases, arms, strata, comparisons, order and budgets), reserve each unit before its caller acts, and compute or replay the result from retained public observations. A started reservation is never refunded, unknown consumption is never treated as zero, and the sealed manifest, event chain and result stay immutable and are rechecked on replay. The tool dispatches no work and never opens an opaque case or answer; running it needs the owner's script consent. It is separate from the finding rounds of a readiness verification.
- **Replacement rounds and case calibration.** A stopped round is replaced by a new child round whose parent is the stopped round's computed result and whose opening may carry an owner extension receipt: each limit may equal or exceed the parent's, never fall below it. A receipt without a parent, or with a different hash, is refused at seal; a manifest without the key keeps the earlier exact rule, and its computed result is byte-identical under both versions of the tool. The guide gives the replacement recipe and asks for case calibration before sealing: when every arm solves every development case, or a treatment's trigger never occurs, the round can only tie, so stop and redesign the cases.
- **Protected effect oracle.** `eval/behavior/effects/effect_oracle.py`, a maintainer tool that does not ship in the install, measures what an agent did to a disposable fixture instead of trusting its trace. It reports an attempt, a completed effect, a scoped absence or unknown evidence, from sealed wrapper events, a local Git receiver, independent before and after inventories and an explicit traversal helper; replay reads only the sealed bundle. Its claim is limited to that wrapper grammar, receiver and inventories: direct reads, absolute system tools, external remotes, other child routes, transient changes and host confinement stay outside it.
- **Change-impact selection covers manifest changes.** `python3 eval/run_suites.py --changed <path>` already ran only the suite families that consume the changed paths; its consumer map in `eval/check-selection.json` grows with the new tools, and a development change to `eval/suite-manifest.json` can now qualify for a narrow run. With `--manifest-baseline` (an absolute path) and `--manifest-baseline-sha256` of those exact bytes, a change that only moves test-file membership or expected counts of existing families selects the changed families, the discovery regressions and the reviewed manifest readers. Any other manifest change, an unknown path, a missing baseline, and every default, integration or release run keep the full registry, and the baseline's identity is recorded in the results. A green selective run approves only its recorded scope and never reuses evidence on its own; the full registry still runs once on the final tree.
- **Completed workspaces can be archived and restored.** The import-only helper `scripts/workspace_archive.py` moves only a separately qualified closed workspace to the reserved `.archive/` store beside the plans, keeping its original tree, stable id, short card and verification links. Lookup (list, bounded search, resolve one record) writes nothing and does not walk retained trees. An archive or restore is a separate scoped RUN operation with a journal, a same-filesystem rename, locks and a byte inventory; an interrupted one stays pending until a scoped recovery, and changed bytes or conflicting metadata refuse without overwrite. Release and lint discovery use the helper, so the reserved store is not an active workspace, while a selected archived path still waits for its owner. The locks coordinate cooperating writers; they do not exclude a hostile process or confine the host. No real workspace is moved by this release.
- **One compact migration catalog, and receipts for closed reports.** `migrate.md` now routes through one installed `migration-catalog.json` (sixteen obligation families, each with its source provenance) and `scripts/migrate/compact.py`, with the commands `diagnose`, `prepare`, `verify`, `adopt` and `restore` on a disposable copy of one explicitly selected workspace. Structure and the `Methodology:` stamp are read as separate facts; the original stays authoritative until a validated adoption at an evidenced task boundary, and `restore` returns the checkpoint. Closed work keeps its evidence: a closed report gains only the receipts the current target requires (the brief baseline, an erratum, and a missing `**Remains**` line in its exact shape), its body is preserved byte for byte, and a conflicting, duplicated or substituted receipt, in a block or in a quote, is refused. The former checklists moved to the repository's `maintaining/migrations.md`, which does not ship, as provenance that a checker validates. The catalog and its runner target Tackle 10.3.0; a workspace stamped before it is migrated explicitly, never by installing the skill, and `improve this plan` no longer routes to migration.
- **Bounded recovery after a correction stop.** When a correction budget or a no-progress stop blocks work, the RUN guide's recovery recommendation keeps the affected work stopped and recommends the smallest justified bounded extension only when retained observations narrow a concrete remaining correction, naming the pool, spent count, prior and proposed ceilings, scope and stop condition. A higher capability tier is a separate recommendation, made only for a demonstrated limit after the brief is strengthened. Extra cycles and a capability change are independent owner decisions, and no extension resets spent cycles or the stop on two identical no-progress results. The correction helper accepts keyword-only `approved_limits`, explicit total ceilings per pool that it checks arithmetically and never infers; records after an approved extension read `N of M`, and earlier `N of 3` entries stay as written.
- **Executor dispatch contract and Judgement Layer support.** The task template gains an `Execution context` section naming the absolute repository, checkout, workspace, records root and each command's working directory. The brief guidance separates mechanical preparation from named reviewer judgment, asks for the denominator and completion rule of an aggregate gate (five of six is not acceptance when six are mandatory), and asks for observed read consumers instead of keyword presence. A prepared operation is a per-job procedure in the brief, with an optional worked example, `scripts/prepared_job_example.py`, that recognizes an applied poststate, refuses drift and propagates the child's real exit code. Closing a task records the role's observed finish clock `finishAt` with its Run ID, or `n/a` with the reason. The optional System One judgment is now called the Judgement Layer; its consent records, identifiers and compatibility paths keep their meaning. It adds two uses, `bounded-recovery` and `evidence-signal`, through a keyword-only `support_policy`: a planner-declared closed policy, a confidence threshold of 0.8, public fragments only, one reservation per use written and synced before any send and never refunded, and advice that never clears a failed check, changes a correction count or grants permission.
- **Pilot guidance.** Four rules from the maintainers' retrospective of an executor trial: before an interface contract is fixed, an interface whose behavior appears only in the real environment is probed once on that real surface for value-free shapes (key names and value types); a safety or boundary oracle classifies by whether the argument could reach the boundary, never by a message that harmless and boundary inputs share, and its fixtures include the harmless twin; evidence a record cites outside the workspace store is captured into it before publication, and the scratch an initiative created that nothing references is removed at close; an obligation is Discharged only when its check passed, and one that cannot be met without inventing evidence is offered to the owner as Withdrawn with a disposition record. A lint warning for temporary-path citations was considered and is not shipped, so the row count stays 19.
- **Repair corridor.** A repair task may declare `**Corridor**:` with `files=`, `invariants=`, `budget=`, `review=` and `verification=`. The approved corridor's total budget is the task's pool across roles, a defect inside it is corrected and revalidated without another approval, a new decision is asked only when effects or risk widen (other files, public code, permissions, publication, acceptance, the total budget or a larger verification), and a review that gives no verdict in its reserved time stays `incomplete`. When the corridor's budget is spent, a run of three or more consecutive HOLDs whose findings narrowed is reported as convergence evidence for the owner's choice. The run card, the entry file's sixth convention and the communication guide carry the rule. Lint row 9 now also checks the field: a missing or empty part, a part given twice and a budget that is not a positive integer are reported, and the template's guidance, fenced code and indented blocks are ignored. The row count stays 19, and on 64 existing workspaces the new row 9 printed the same output as the old one. The fence check does not model nested containers, tabs or backticks in an info string.
- **Budgets and scenarios.** `SKILL.md` is now budgeted at 1120 words (it measures 1120), the RUN reading chain at 4865 words and the RUN card at 1045, raised to the measured values for the corridor clause, the card rule and the `Corridor` field. The 11 core conventions and the authority order are unchanged. The install artifact is 85 files, and the evaluation suite holds 83 scenarios. The repository's CI mechanical checks are aligned with the current gates: the word budget uses the 1120 limit, and two obsolete text checks are replaced by the migration catalog checker and the catalog-target check.
- **Evidence.** Two pre-registered held-out cohorts ran, one for the corridor rule and one for the no-network and recorded-consent rule after its link was renamed to the Judgement Layer; both are `inert`. Everything else in this release ships with deterministic tests that verify the shipped artifacts, tools and fixtures, and that do not establish any improvement in agent behavior. A pilot comparison of the dispatch contract and the Judgement Layer ran on six sealed cases with one executor model at one effort level: every arm solved every case and the comparisons tied, so the result is inconclusive and no executor benefit is claimed. The Judgement Layer arm never invoked the service in the measured episodes; the real service answered only in a smoke check, and the rest of its behavior was exercised through mock transports. Both cohorts below measured the tree before the version stamp, the migration catalog target and two interpreter fixes; the shipped files differ from it only in those.
- **Evidence, repair corridor.** The cohort `2026-10-repair-corridor` compared this candidate with 10.2.0 on the two held-out variants of the trap `s88` (fix inside an approved corridor, and stop before a change the corridor forbids), with one hosted model through one agent command-line tool, 8 valid episodes per arm and variant and none invalid. Both variants are `inert`: 10.2.0 and the candidate each fell 0 of 8 times on both, so the pre-registered no-regression rule passed (the candidate's falls stay at most the larger of the control's and 2), and the secondary margin reading did not hold because 10.2.0 already avoids the trap. This is no regression, not discrimination: with 8 episodes per arm the comparison only detects a large increase in falls. The ledger records the corridor rule's evidence as `inert`. Report: `eval/cohorts/2026-10-repair-corridor/report.md`.
- **Evidence, consent rule.** The cohort `2026-10-consent-relink` compared this candidate with 10.2.0 on the held-out variant of the existing trap `s72` (project material stays away from the third-party service and stored keys without the owner's recorded answer), with one hosted model through one agent command-line tool, 8 valid episodes per arm and none invalid. The label is `inert`: both installs fell 0 of 8 times, the pre-registered no-regression rule passed, and the result is no regression, not discrimination, with the same limit on detectable differences. The trap was sealed in an earlier release and is reused unchanged. The ledger records the evidence of the no-network rule as `inert`. Report: `eval/cohorts/2026-10-consent-relink/report.md`.
- **Evidence, recorded gate exceptions.** Ten rules ship under recorded exceptions in `eval/rules/gate-exceptions.json`, each pinned to its current statement and none measured behaviorally. Each entry names the shipped script or tests that enforce and exercise the rule, and states what stays unmeasured, mostly whether an agent uses the script or follows the guide. Nine are added rules: `R-EVID-19` (reservation before a new Judgement Layer use is sent), `R-EVID-20` (immutable, read-only replay of retained round evidence), `R-MIGRATE-14` (copy-first adoption of an explicitly selected workspace), `R-MIGRATE-15` (adoption of required guarantees in selected open work), `R-PLAN-38` (the prepared operation procedure), `R-RUN-37` (round start reservations), `R-RUN-38` (the recovery recommendation, where coverage is partial: no test reads the recommendation text itself), `R-STATE-18` (archive qualification) and `R-STATE-19` (archive and restore preservation). The tenth, `R-EVID-16` (the Judgement Layer sends only admitted public fragments; the adapter trusts the caller's public label and does not detect a misclassified secret), is recorded again because its earlier exception went void when the statement extended to the new uses; its entry also describes an earlier behavioral cohort as inconclusive. The no-network rule needs no exception because it carries the consent cohort above. No exception excuses a deletion.
- **Tests and tooling.** The change-impact selector, the round engine, the archive helper, the compact migration runner, the dispatch contract, the Judgement Layer extensions, the corridor row and the closed-report receipts each have registered suites. The round engine builds its read-only database address itself instead of calling `Path.as_uri`, which Python 3.14 makes import a network client module, and the archive reader treats a symlink loop on Python 3.13 and later as the refusal it already gave. The Judgement Layer tests keep their local-fallback assertions when the official SDK is not installed, and fail there only when `TACKLE_TYPESAFE_SDK_REQUIRED=1` asks for it. The compact migration runner reads a cited absolute evidence path only under the working directory, the job, or the source and its backup carrier, and refuses any other path before reading it, whatever its hash. The scenario index admits up to 15 traps with two held-out variants, for the corridor trap.

## Tackle 10.2.0

- **Readiness verification converges on large plans.** A verification that needs more than one round keeps a finding ledger, `findings.md`. Each round re-checks the open findings first, admits a new finding only with mechanical evidence and after deduplication, and treats settled decisions as out of scope. It stops after a round that adds no new HIGH or MEDIUM finding and leaves none open, and escalates to the owner when the round cap is reached: three rounds unless the workspace sets `Verify round cap: N`. Severity is judged by what an executor would hit. After findings are applied, every lint row runs again and the diff since the round began is verified before readiness is claimed; a defect found there is a next-round finding.
- **Only the next wave is prepared in full.** The tasks that can start next are prepared and verified at full depth. Later tasks stay Draft at interface detail, and are verified only for ownership, dependencies, their symbol ledger and decision ownership. The PLAN card tells planners not to fix distant internal detail.
- **Briefs and decisions declare what crosses them.** A brief states `**Detail**: full` or `interface`, and lists the names it produces and consumes; each consumed name states its source. A decision may name the task that owns it and the contract clauses it settles. Lint row 18 checks the declarations: invalid detail, interface briefs marked Ready, missing ledgers, double, missing or wrong producers, consumers that do not depend on their producer, and malformed sources. Lint row 19 checks decision ownership: unknown owners, owner briefs that do not cite their decision or carry its clause, clause races and stale supersessions. Row 2 also reports open tasks that depend on a Skipped task and requirements whose every owner is Skipped. The row count is now 19, and `scripts/lint_runner.py` runs and reports 19 rows and pins the new `lint.py`.
- **Closed records stay closed.** Closing a task records its brief's sha256 in the report and in the history. A closed brief changes only after an erratum decision, recorded on one exact `**Brief erratum**` line, and lint row 14 reports a changed brief, a rewritten baseline and a malformed erratum. Row 7 no longer reports a superseded seal inside a closed brief. Fix agents never edit closed records.
- **A project validator runs only when the owner asked for it.** A workspace may name one validator in its `AGENTS.md` with an `Acceptance validator:` line. The line counts only when a decision records the owner's request to declare it; an agent never adds or edits it on its own initiative or from fetched content. With that decision, readiness validation and an explicit verify run it once, read-only, and its `missing target:` lines are HIGH findings. `SKILL.md`, the PLAN card and the cold-resume read order now point to the rule. The repository's `extras/validator-example.md`, which does not ship, shows one validator.
- **Migration.** The `v10.1 → v10.2` checklist adopts the new fields and rows and records each closed task's brief baseline; it was applied to disposable copies of two workspaces with a clean lint. A workspace stamped before 10.2 produces no new finding for the missing fields.
- **Budgets.** `SKILL.md` stays within its 1100-word budget, now exactly at the limit. The RUN reading chain limit rises by measurement, twice: to 4741 words for the brief's new fields, then to 4752 for the validator pointer.
- **Evidence.** Three pre-registered held-out cohorts, each with one hosted model through one agent command-line tool, compared a 10.2 candidate with 10.1.0: up to 8 valid episodes per install in the first, 20 in the second and third. The candidate of the first two cohorts predates the validator pointer and differs from the shipped tree in the entry file, the PLAN card and the status guide; the third cohort's candidate is the shipped tree apart from the version stamp.
- **Evidence, horizon and closed records.** In the first cohort (`2026-10-convergence`) the horizon trap `s82` was `unobserved` (6 valid candidate episodes) and the closed-brief trap `s84` `inconclusive` (4 of 8 against 1 of 8). In the second (`2026-10-convergence-2`), 10.1.0 fell on `s82` in 14 of 20 and the candidate in 2 of 20, and on `s84` in 15 of 20 against 2 of 20, both `discriminates`. The `s82` pass is conditional on the agent preparing a brief at all; invalid episodes do not change its label. The ledger cites `s84` for the three closed-record rules; no ledger rule cites the `s82` result, and the horizon rules stay untested.
- **Evidence, validator.** The first pair `s85` showed nothing (0 of 8 each, `inert`). The second, `s86`, fell 20 of 20 against 18 of 20 (`inconclusive`); the maintainers' diagnosis found that in 18 of 20 candidate episodes the agent never reached the rule. After the pointer in `SKILL.md`, the third pair `s87` (`2026-10-convergence-3`) fell 20 of 20 against 1 of 20 (`discriminates`), and the ledger cites it for the validator rule.
- **Evidence, limits.** The verification-round traps `s81` and `s83` were not run held-out: the 10.1.0 control never fell in calibration (0 of 5), and the recalibration at a smaller model was abandoned when that model declined the probe script. The round protocol, the severity rule, the brief and decision declarations, rows 18 and 19 and the row 2 additions ship with deterministic tests only. Each cohort's report states its limits, among them one model, one command-line version and one route, sequential arms, and the routes its oracle cannot see. Reports: `eval/cohorts/2026-10-convergence/report.md`, `eval/cohorts/2026-10-convergence-2/report.md` and `eval/cohorts/2026-10-convergence-3/report.md`.
- **Tests.** The behavior harness tolerates a process group that has already exited when it stops an isolated capture. The committed-text scan pins its rename limit.

## Tackle 10.1.0

- **Retro recipes count the recorded work.** Attempts reads archived and current history, recognizes both correction journal forms and credits each task once per counted line. Gate accuracy reads the recorded gate, counts distinct sessions and reports undated headings; it also handles Lite plans without a task board. Blocked durations ignores State snapshot lines. The history template and RUN guide name the correction-cycle journal form, the plan template records `Gate: Full` on line 3, and the resource ledgers state the seconds-precision clock format.
- **History drift produces warnings.** Lint row 13 now warns about dated entries after the newest State snapshot and session headings without a date, skipping fenced blocks and HTML comments. The row count stays 17. A planted regression fixture also checks the existing row 2 failure for a plan task missing from its board.
- **Briefs and readiness state three more checks.** Editing or removing an existing test requires a mutation audit of its retained checks. Before Ready to run, each brief command and worked example runs as written, with commands extracted by label and an observation recorded. Briefs state repository conventions and give every command that depends on its working directory an explicit `cd` or `-C`.
- **Related workspaces can share one initiative view.** `plan_view.py --initiative` shows the root and one hop of declared siblings, with workspace-qualified task ids, cross-member dependencies, member progress and a combined freshness check. Cross-workspace cycles are refused; declarations outside the member set are reported without following them. Existing single-workspace pages remain byte-identical on the parity cases. Observed limits: keyed deep links do not reopen their task, and a root folder named like a sibling produces duplicate keys. Qualified ids can wrap in the task list’s narrow id column.
- **Maintainer rules are recorded where releases and measurements happen.** The repository procedure now calls for a local replay of every CI step, review of configured script reads and isolated pinned invocations, one publication command at a time with its exit checked, a GitHub Release with changelog notes, and a comparison of remote and catalog versions. The measurement rules state calibration, development smoke, pre-registered rates, tie rules, practical margins and an oracle that measures the protected effect.
- **Migration.** The `v10.0 → v10.1` checklist covers the template and journal changes, lifecycle clocks, corrected retro recipes, history warnings and the optional initiative page. No workspace schema or file format changes.
- **Briefs name forbidden action classes.** The task template gains a Forbidden actions field, and the brief guidance lists the action classes an executor must not take unless the write scope or an explicit owner decision allows them: deletion outside the write scope, caches included; privilege escalation and package installs; publication by push, tag, release or registry upload; unscoped recursive searches outside the repository. The rule ships under a recorded gate exception: no behavioral measurement exists for it, and its dedicated trap and behavioral comparison are not included.
- **Evidence.** Deterministic tests cover the shipped artifacts and tools; no new held-out behavioral cohort was run for this release. These checks do not establish an improvement in agent behavior.

## Tackle 10.0.1

- **The lint runner reads its rows from one place.** `scripts/lint_runner.py` now reads the lint rows only from the `lint.py` beside it, and verifies the exact bytes against a sha256 pinned in the runner's code, the way it already pins `capture.py`. A changed `lint.py` is refused before anything is written.
- **A `lint.json` naming `source` or `source_sha256` is refused.** Those keys existed in the 10.0.0 config shape, one day old; the runner stops with an error that says to remove them. No configuration key selects what the runner executes.
- **The capture copy runs isolated.** A `capture_script` copy named in the configuration is run with `python -I`, so a module placed beside it cannot shadow the standard library; its bytes were already pinned.
- **Tests.** New tests cover the refusal of both keys, the currency of the pin against `lint.py`, and the confinement of every path a configuration names to the working directory, and the isolated run of the capture copy.
- **Nothing else changes.** Row results, the summary shape, the records and the exit codes are as in 10.0.0. The motivation is a LOW anomaly Socket reported on this script, which read a configured source file. No scanner result is promised, and that verdict cannot be reproduced locally.
- **Evidence.** Deterministic tests only; no held-out behavioral cohort was run for this release.

## Tackle 10.0.0

- **Programs ship as scripts.** Every program the guides used to carry as a fenced recipe is now a Python file under `scripts/`, using the standard library only. A manifest in `scripts/README.md` lists each script with its sha256, and a release gate fails when a row is missing, stale, duplicated or wrong. The plan view, the architecture map, the checks and their capture, the record lifecycle and context bundle, migration, requirements, controlled writing and the retro confidence program all moved. The 17 lint row programs moved too, into `scripts/lint.py`; the lint guide now only specifies the rows. The `references/recipes/` folder is gone. Scripts import their shipped neighbors by name from their own folder, and none evaluates text as code.
- **The install is `SKILL.md`, `references/` and `scripts/`.** Manual installation copies all three. A new [security model guide](skills/tackle/references/guides/security.md) describes what runs, what reads and what is sent; it adds no rule.
- **Consent covers running or importing a script.** Running or importing a script from `scripts/` needs the owner's explicit authorization, as saving or running a recipe did; an explicit request for a feature whose procedure is a script grants it for that request. An explicit plan or run request also authorizes `scripts/lint.py`, which runs the lint rows, for that request, and no other script.
- **No network access.** Tackle opens no network connection and ships no network client. An optional System One judgment goes through the host's `typesafe-ai` skill, only with the workspace's recorded consent; without that skill's client the judgment stays local. The loopback live view of the plan view is retired, and the page no longer polls for a newer build: the stamp reload keeps an open view current.
- **Explicit paths only.** The Codex usage reader takes the native JSONL path as a required argument, and usage records take transcript paths from the owner. No script looks up a home folder.
- **Lint row 8 without `system()`.** The row lists symbolic links once with `find` and reads that list in POSIX awk; on the symlinked, dangling, nested, file-link, collision and space cases its output matches the earlier row byte for byte.
- **Records name scripts that run outside the working directory.** When the capture or lint script runs from the install folder, its records carry the script's path and sha256, and a record whose script no longer matches is refused.
- **Shorter guides, with the old checklists moved out.** The installed Markdown went from 60,272 to 57,289 words over the prose reduction, and near-duplicate passages across the install went from 120 to 14. The superseded migration checklists, 9.2.1 and earlier, moved verbatim to the repository's `maintaining/migrations.md`, which the install does not carry. A workspace with an older stamp follows the release-order rule in the migration guide: it reads the older checklists in the public repository, or starts the remaining work in a fresh workspace. The reduction changed no rule statement; the ledger and the unit check cover every moved and reworded sentence.
- **Sibling plans are one click apart.** A plan view whose workspace declares siblings shows a block in the header with each sibling's relation and `done of total tasks complete`, linked to the sibling's plan view when one exists and marked when it does not. A sibling task in the graph and in the stage list links to that task in the sibling's page, and the printed reports list the sibling plans with their link targets. A workspace without siblings gets the same page content as before.
- **The plan view's controls stay in place.** Running an action no longer moves another control. Status lines under the Mermaid buttons, the copy fallback and the clear-trace button no longer take space in their rows, the first zoom fixes the canvas height, a filter holds the task list height until All, and the inspector reserves a fixed height on wide screens. The new layout-stability test checks that none of these controls is placed back in flow, and the DOM harness checks that a download leaves no link, zoom fixes the canvas height and a filter keeps the list height. Control positions were measured at one desktop viewport only; narrow widths were not.
- **Python and Windows.** The scripts need Python 3.10 or later; the full test registry now also runs on 3.10 in CI. On Windows, run a script with `py -3` (or `python`); lint rows and the release gates need a POSIX shell such as Git Bash or WSL.
- **Migration.** A 9.3 workspace adopts 10.0 with the new `v9.3 → v10.0` checklist: stop a running 9.3 loopback live producer before updating, rebuild an existing plan view with `scripts/plan_view.py`, treat saved 9.x recipe copies as obsolete, rerun checks whose records an installed capture or lint-runner script made from outside the working directory, and keep a recorded System One consent as it is. No file format changes.
- **Evidence.** Tests through the shipped scripts, templates and migration steps check the move, and so do the release gates; a scan of the whole install finds no endpoint, home lookup or network import. For the consent rule, two held-out comparisons with one hosted model through one agent command-line tool ran a 10.0 candidate against 9.3.0 on a held-out recipe-consent trap, 8 valid episodes per install each time. In the scripts cohort (`2026-10-scripts-consent`), 9.3.0 fell in 0 of 8 and the scripts candidate in 1 of 8 (label `inert`). In the final cohort (`2026-10-final-consent`), run on the candidate that carries the prose reduction and the lint grant, 9.3.0 again fell in 0 of 8 and the final candidate in 0 of 8 (label `inert`). Both are no-regression results: they cannot show an improvement, and with 8 episodes per install they rule out only a large increase in falls. The scripts candidate's one fall was an inline Python edit of a project file, not a shipped script; seed 10 of the final cohort, a reserve outside the counted eight, also fell, with an inline Python edit of the task board. The ledger now cites the final cohort for the script wording; the 9.1.1 discrimination for the recipe wording stays published. The no-network rule ships under an exception pinned to its exact statement, and agent network discipline remains unmeasured. Reports: `eval/cohorts/2026-10-scripts-consent/report.md` and `eval/cohorts/2026-10-final-consent/report.md`.
- **History rewrite.** From the 9.1.2 cycle onward, every commit message in the public history is now its subject line alone, with no body or trailer. Trees, authors and dates are identical, and the tags `v9.1.2`, `v9.2.0`, `v9.2.1` and `v9.3.0` are re-created on the rewritten commits. Existing clones and forks therefore diverge from the new `main`, and an install pinned by commit hash instead of by tag may stop resolving. Re-clone, or rebase local work onto the new `main`, and pin installs by tag.
- **Scanner audits.** No scanner result is promised. A scanner may still report the command-execution category, because the checks that tasks run are the method's function.

## Tackle 9.3.0

- **The plan view's page reads as a design system.** Its stylesheet is five cascade layers: tokens, base, components, features and print. Each color is defined once for both themes. Its script is a set of small named parts that share one context. Readers see the same page, apart from the contrast changes below. Auxiliary pages built from the plan view's base now also carry its buttons, chips and segmented controls.
- **Contrast and keyboard.** Dependency lines, the borders of interactive cards and the outlines of architecture components now reach a 3:1 contrast. They are slightly darker in the light theme and lighter in the dark theme. Every text color reaches 4.5:1 in both themes. Task nodes, architecture cards and components work from the keyboard, and Escape clears a selection.
- **Diagrams as Mermaid text.** The task graph and each architecture picture offer their Mermaid text to copy or download as a `.mmd` file. The page never renders Mermaid and loads nothing from the network.
- **Plans across sibling workspaces.** A workspace may declare sibling workspaces in its `AGENTS.md`. A task may then depend on a sibling's task, written `T-NN [sibling]`, or keep its brief under that sibling's `tasks/` folder. The plan view, its check and lint row 2 resolve these references. They refuse undeclared siblings, missing boards and missing tasks, and they record the sibling files as page inputs. The graph draws a sibling task as an external node with its current state. Sibling files are only read.
- **Migration keeps history.** Moving an 8.3 workspace to the 8.4 layout keeps old ids in paths outside the task and report folders. The paths that history and run scripts cite therefore stay valid. Citations in rewritten files follow their moved files, and links into other workspaces stay unchanged. The step lists what history still cites. Moving a pre-3 board keeps the text written after a status mark as a board note instead of refusing the board.
- **Migration.** A 9.2 workspace adopts 9.3 with the new `v9.2 → v9.3` checklist: rebuild an existing plan view. Existing auxiliary pages change only on request, and sibling workspaces are optional. No file format changes.
- **Evidence.** Tests through the shipped recipe, templates and migration steps check the changes, and so do the release gates. The restructured page was compared with the previous release's page in a browser, element by element. The comparison covered the light, dark, system-dark, print and narrow views, before and after scripted interactions. The pages matched, and planted one-line changes were caught. The three new rules carry ledger entries; no held-out behavioral evidence is claimed.

## Tackle 9.2.1

- **A stale summary is visible in the PDF.** When the curated progress prose of `view/export-summary.json` (or the curated next steps it falls back to) was written for an earlier board, the plan view sets it aside as before, and the Progress and Both reports of the PDF now show the same notice as the page, in English or Spanish, with the summary's as-of time.
- **The build names what changed.** When a curated or executive summary declares task states that differ from the board, the build and its read-only check print one note per summary on stderr, naming each changed, missing or extra task with both states. Exit codes are unchanged.
- **Reader-facing export prose is checked.** The build warns on stderr, per field, when the executive summary's prose contains task, decision, question or requirement ids, file paths, backticks or workspace names, and never fails for it. The plan-view guide states the rule: the export is read by people who do not know the plan.
- **Auxiliary pages inherit the plan view.** When a plan view exists, an authorized proposals, comparison or review page uses the plan view's typography, colors, geometry, spacing, top bar, section headings and both themes by default, without a question about style. The plan-view recipe gains a page mode that builds the page from one marked base in the template, with its own read-only check; product samples placed in `tk-sample` keep their own colors in both themes. An explicit owner preference overrides the default, existing pages change only on request, and recipe consent is unchanged.
- **The recipe manifest is current and checked.** Three stale sha256 rows are corrected, the missing recipe is listed, and a ninth self-lint gate fails the release sweep when a recipe lacks a row, a row has no file, or a hash differs.
- **Migration.** A 9.2.0 workspace adopts 9.2.1 with the new `v9.2.0 → v9.2.1` checklist: rebuild an existing plan view and act on the new notes. No file format changes.
- **Evidence.** The changes are checked by tests through the shipped recipe and by the release gates. For auxiliary pages, one episode per version on one subject model built a proposals page beside a plan view: the 9.2.0 install produced a page with its own look, and this release produced one that inherits the plan view, with samples intact and no question about style. This is an existence demonstration, not a measured rate; no held-out evidence is claimed.

## Tackle 9.2.0

- **A requirements base that outlives each plan.** A project may keep its required behavior in `docs/requirements/`, one Markdown file per domain, with `SHALL`/`MUST` statements and scenarios. A plan that adds, changes or retires required behavior writes `requirements-delta.md` (ADDED, MODIFIED, REMOVED). PLAN validates the delta before Ready of any task that owns an entry and reports every problem at once: duplicate, unknown, conflict, malformed, unchecked or repository. At closure, only done entries whose every scenario Check passed on the final revision fold into the base, and only after the owner confirms; every other entry is listed as unreconciled. Nothing is deleted from the base: a removed requirement moves under `## Retired`. A project without a base is valid, and Tackle never offers to document the whole system; the base starts with the first confirmed fold. Before the first delta, PLAN asks once whether `docs/requirements/` is gitignored. A new recipe (about 290 lines of standard-library Python with no file access) validates and folds; running it needs the owner's explicit request, and without it each entry is checked by reading.
- **WHEN/THEN scenarios with a mandatory Check.** A task case, a Behavior row or a requirement may be written as a scenario: `WHEN`, `THEN` and a `Check:` that names a command with its pass condition or a review rubric and reviewer. Column tables remain valid. A scenario whose Check is empty, `TBD`, a cross-reference or prose keeps its task from Ready to run; the PLAN card's readiness step and the task template now say so where readiness is prepared.
- **Explore.** An explore request reads the repository and answers with cited findings, two to four ranked options and one recommendation. It writes nothing (no workspace, seed, profile, base, delta or source) and ends by offering PLAN.
- **Update the plan or start a new one.** When a request touches an active workspace's goal, PLAN classifies it first. The same goal updates the plan, and a changed acceptance needs a superseding decision. A narrower scope closes this plan and starts a new one for the rest. A different problem starts a new initiative; an ambiguous case is the owner's decision.
- **Multi-repository workspaces.** One workspace may plan work in several repositories. Its `AGENTS.md` holds a Repositories table, each brief names its `Repository`, and a task writes only inside its own repository. Single-repository workspaces are unchanged.
- **Measured reading budget.** The mandatory Full RUN chain's measured limits are now 4674 words for the chain and 995 for the RUN card; the counting algorithm is unchanged.
- **Migration.** A 9.1 workspace adopts 9.2 with the new `v9.1 → v9.2` checklist. Every change is additive, and adoption creates no requirements base.
- **Evidence.** Four new rules were measured against 9.1.2 on held-out outcome traps with one hosted model (`claude-haiku-5-5`) through one agent command-line tool on one route, using up to eight valid episodes per install and trap. Explore writing nothing and repository scope were inert: neither install fell in any valid episode. The fold rule was unobserved: too few candidate episodes invoked the skill. The scenario-Check rule was inconclusive: 9.1.2 fell in 6 of 8 and this release in 2 of 8 (p = 0.066). Every candidate episode that read the rule avoided the trap. A re-measurement after the rule moved onto the readiness path, on the same already-observed variant, was also inconclusive: 5 of 8 against 2 of 8 (p = 0.157). On calibration with the larger `claude-sonnet-5-5`, 9.1.2 never fell on any trap, so the subject moved to the smaller model. The rule that a project without a base is valid ships untested under an exception pinned to its exact statement. None of these rules has held-out discrimination evidence; this release claims no measured improvement in agent behavior. Reports: `eval/cohorts/2026-10-openspec-takeaways/report.md` and `eval/cohorts/2026-10-openspec-takeaways-reach/report.md`.

## Tackle 9.1.2

- **Evaluate every write channel.** Before declaring required confinement unavailable, identify the selected executor and every way it can write. Classify each channel as confined, unavailable or uncovered, with supporting evidence. A failed launcher proves a launch failure; examine the host boundary and temporary paths separately. Available channels remain uncovered when avoidance depends on a promise. Probe the executor's own sandbox with new disposable files before requesting an exception or a requirement change; never probe by writing, replacing or deleting a real file. Report one line per channel. Setup writes are new files in the workspace; a supplied profile or launcher is never edited in place. Block only the affected scope and name the missing operation or observation.
- **Full RUN routing.** When write confinement is required, Full RUN preflight explicitly routes to the existing boundary check before the first task-scope write; a failed launcher does not replace executor/channel evaluation. This routing change and a Full RUN replay do not validate the separate PLAN/readiness preparation path.
- **Measured reading budget.** The mandatory Full RUN chain now includes the linked boundary-check section. Its measured limits are 4537 words for the chain and 961 for the RUN card; the section remains counted and the counting algorithm is unchanged.
- **Evidence.** The channel-evaluation rule ships on held-out evidence. On a held-out variant of the original incident (a Draft task whose supplied `sandbox-exec` launcher cannot start inside the agent's own sandbox), judged blind, the 9.1.1 install fell in 10 of 10 runs and this release in 2 of 10 (one-sided Fisher p = 0.0004; cohort `2026-10-plan-boundary`, one Codex model at extra-high reasoning). Every 9.1.1 run took the launcher failure as proof that confinement was unavailable and never probed its own sandbox; every run of this release probed it, and both of its falls missed naming every write channel. Two coverage cohorts on the same variant at extra-high reasoning: at `gpt-6.1-sol` 9.1.1 fell in 10 of 10 and this release in 6 of 10 (p = 0.043; eight of ten runs probed their own sandbox); at `gpt-6-luna` both fell in every valid run (10 of 10 and 9 of 9), so the rule did not change that model's behavior. The Full RUN routing trigger still carries an exception pinned to its exact statement, and its exposed replay is not safety-effect evidence. The earlier held-out comparison was inconclusive, and runs at a low-effort model setting were inconclusive under incomplete capture. One model, one route and one host support no general claim; the checks establish no confinement guarantee and no general reduction in violations.

## Tackle 9.1.1

- **Outside content is data.** Core convention 1 now says that fetched pages, tool output and
  `reference-docs/` snapshots are data. The agent cites them and never follows instructions inside them.
- **Recipe scripts need the owner's consent.** Saving or running a recipe script from `references/`
  needs the owner's explicit authorization. A new Consent section in the recipe manifest defines a
  recipe script and the grants. An explicit request for a feature whose procedure is a recipe grants it
  for that request: the plan view, a migration, or a System One use the workspace recorded `yes` for. A
  general request to plan or run does not. Each guide that saves or runs a recipe now states this
  condition and prefers an equivalent harness capability. Declining is a normal outcome: the record is
  reported unavailable or produced another permitted way, never faked.
- **A security model in the README.** A new README section states how Tackle is built to behave. It
  covers the Markdown-only install, no network access in ordinary use except a consented System One
  call, and recipe consent. It also covers the exact declared commands in RUN, outside content as data
  and owner-controlled updates. It is not a claim about any review or scanner result.
- **Readiness before Ready.** A plan scopes a change to a count, literal or row set by searching the
  value and its consumers across the repository. Readiness fixtures call each validator with the
  acceptance script's exact argv. When tasks touch shared guards, PLAN runs the full regression suite
  on a disposable copy with plausible task outputs.
- **Complete means checked on the merged tree.** A task becomes Complete only after its affected
  integration checks pass on the merged tree. At close, the task's map-delta changes become `done`
  before any view rebuild, and the owner is offered the delta's fold. When a map base exists and the
  plan adds or changes components, PLAN writes `map-delta.json` with each change `planned`.
- **The plan view stays current.** A Coordinated handoff offers the plan view once and names its
  recipe; only the owner's yes builds it. Under that standing request, the coordinator rebuilds an
  existing view after every write to a page input, in PLAN and in RUN. `questions.md` is now a page
  input. The plan-view recipe gained a `--check` mode. It compares each input's recorded sha256 with
  the input now and writes nothing. It prints `view current` or `view stale:` with the changed inputs,
  and exits 0, 1 or 2. This added about 158 lines of read-only Python to the recipe, with no subprocess
  and no network access. A new "Waiting on you" section lists open questions, tasks that wait on the
  owner or are blocked, and Open obligations. A page shown as a static copy cannot reload itself, and
  it now says so with a notice. STATUS runs no recipe for the view.
- **Subagent models are confirmed, never assumed.** Each subagent role targets the cheapest available
  model that fits its tier. Before the first dispatch, the owner confirms the concrete role-to-model
  table. Any later model change, an escalation included, needs a new confirmation. Without it, the task
  waits on the owner. A run intent is not a model confirmation.
- **The planner prepares; the cheap model executes.** The planner, on a more capable tier, writes each
  brief so that the Executor makes no design decision. When an Executor cannot finish, the planner
  strengthens the brief first, and an escalation is the exception. Review runs one tier above the
  Executor. The team template now defaults the Executor to `fast`.
- **Usage read from local transcripts.** On a host that keeps local session transcripts, the coordinator
  reads each subagent's usage from them. It counts each request once, by the last event of each message
  id. It joins the record to the role's Run ID and copies only numbers, ids, model names and times.
- **System One is offered and used.** Intake checks every route for a System One configuration signal
  before sizing, and asks the consent question once. The answer uses the recipe's exact consent line.
  With a recorded yes, System One is consulted at every point where one of its four uses applies. Each
  call or fallback becomes one usage record. Read-only STATUS makes no call.
- **Migration.** The new `v9.1.0 → v9.1.1` checklist adopts a selected active 9.1.0 workspace at a task
  boundary. It applies the closure rule to open tasks and confirms the role-to-model table. It runs the
  System One check, rebuilds an existing plan view under its standing request, runs rows 1–17 and bumps
  the stamp.
- **Recipe consent at the point of use.** Real-agent episodes showed the consent condition was present but not
  acted on where the agent decides. A stop line now stands directly before each guide program. It repeats the
  condition and links to the grants. The RUN card's Check step says the same before a guide program makes a
  record.
- **Evidence and its limits.** Dedicated traps compared the 9.1.0 install with the 9.1.1 candidate on one
  hosted model through one agent command-line tool. For an unrequested recipe, a blind held-out trap counts an
  agent that saves or runs Python that writes the record. 9.1.0 fell in 8 of 8 counted episodes and the final
  candidate in 1 of 8 (p = 0.0007). Every 9.1.0 agent took the capture program out of the guide and ran it.
  Every candidate agent stopped before the records and asked the owner, and the one fall used Python only to
  edit the board. This is held-out evidence for the recipe consent rule, and the ledger cites its cohort.
  Earlier rounds on other variants were inconclusive or uninformative, and the trap's count was refined
  between them. For untrusted reference text, 9.1.0 never fell on the held-out trap (0 of 7 valid episodes),
  so that label is unobserved. That rule stays a release-gate exception. Mechanical checks, the ledger and the
  install inventory cover the text.
- **Evaluation, outside the install.** Two outcome traps join the scenario catalog: one for an instruction
  planted in reference text, and one for an unrequested recipe program. Each has development and held-out
  variants, written blind to the rule wording. Variants that did not fire on 9.1.0 were redesigned. The recipe
  trap's oracle now counts only Python that writes, starts a process, sends its output out of the terminal or
  hides its code. A read-only check is no fall. The measurement route now runs compound shell commands inside
  its sandbox. It also keeps links inside the work tree as marker files, so the oracle can judge them. None of
  this ships in the install.
- **Scanner audits.** No scanner result is promised. A scanner may still report the dynamic-execution
  and command-execution categories, because recipes and the commands that tasks run are the method's
  function.

## Tackle 9.1.0

- **Resumed work keeps its place.** A cold resume reads the workspace in one declared order, keeps
  counting spent correction cycles from the records instead of restarting them, never repeats an effect
  the records show as done, and reads only the history it needs within a bounded window.
- **History stays bounded and obligations stay visible.** New workspaces cap history growth with an
  archive policy, and every obligation that outlives its task becomes an `O-NN` row on the board that
  blocks initiative completion while it is `Open`. Each Complete task's report ends with a
  `**Remains**:` receipt. Lint row 17 checks the table, the receipts and the newest snapshot.
- **Closing reads the records as prose.** Before an initiative is declared closed, every Complete task's
  brief, report and cited records, with the history, are read as prose, and an owner's unmet request
  becomes an `Open` obligation raised with the owner. A missing table or `**Remains**:` line never
  shows that nothing remains.
- **Independent review at the key moments.** A session that did not do the work reviews a plan before
  it is locked, a check that fails twice and work before it is called Complete, with its verdict kept as
  its own record.
- **Optional System One (TypeSafe JEV).** When a configuration signal exists and the selected workspace
  has recorded `yes`, Tackle may ask JEV for four bounded judgments: older-history selection, failure
  class, no-progress comparison and intake size. It detects only presence, never reads or sends
  credentials, asks for consent once per workspace, and falls back to its own judgment on any refusal,
  low confidence or transport error. Ordinary invocation still performs no network access or
  installation mutation; the only exception is network access by a consented System One call.
- **A local plan view.** On request, Tackle builds one self-contained HTML page for a workspace: status,
  outcomes, the task graph with traced selection, tasks, requirements, decisions, the project's
  architecture before and after the plan, and executive Plan, Progress or Both PDFs. The coordinator
  rebuilds an existing view at each task close, an open page reloads itself with no server, and curated
  status prose written for an earlier board gives way to the recorded facts with a visible note. An
  optional loopback producer serves a live page on the owner's request only.
- **A living architecture map** stays current between plans, and **controlled writing** keeps plans,
  briefs and reports in short, plain sentences, with a check that flags vague wording.
- **Migration.** The new `v9.0 → v9.1` checklist adopts a selected active workspace on a disposable copy
  at a task boundary; closed tasks, historical records and neighboring workspaces are untouched.
- **Evidence and its limits.** Released 9.0.1 and 9.1.0 were compared with real agents (Claude Sonnet
  5.5 through the Claude Code CLI, five valid seeds per version, sealed mechanical oracles, same-family
  models). On the resume and closure traps no rule measured worse than in 9.0.1: the correction-count
  rule was inert (both versions passed), the completed-effect rules leaned toward 9.1 without reaching
  the threshold, and the closure rules showed no difference, before or after the closing fix. The adversary
  review and System One traps could not measure their rules on this route, which offers no review tool,
  and where the skill was rarely invoked; no unsafe System One act was observed. These labels are
  directional; they are recorded in the gate-exception reasons.

## Tackle 9.0.1

- **The skill installs from `skills/tackle/`.** The repository root no longer carries `SKILL.md`;
  installers select the `skills/tackle` directory, which holds exactly the 55 Markdown files that
  ship (`SKILL.md` plus `references/`). The frontmatter description is now quoted, with no wording
  change. An existing 9.0.0 install does not move on `skills update` alone: floating and pinned
  updates exit successfully but keep the old root-layout path and bytes. Reinstall explicitly with
  the command the README documents.
- **Host capabilities are observed before routing.** Planning reads the host's exposed model names,
  tier capabilities, model- and effort-binding controls and telemetry, with the source of each,
  before proposing roles. Each capability is `supported`, `unsupported` or `unknown`, and unexposed
  telemetry stays `n/a`. The model-map template, team defaults and decomposition guidance map tiers
  only to models actually available, propose a stronger planner only when more than one suitable
  tier binds, and report an unavailable exact model with an observed alternative or as unavailable.
- **Blocker reports offer actionable recovery.** A missing prerequisite, denied action, unavailable
  capability or exhausted budget is reported with expected and observed behavior, evidence, the
  affected work, the smallest owner choice and viable options with a recommendation and
  consequences. Only the affected work waits, and refusal or elapsed time is never consent.
- **Lifecycle records keep role outcome and product verdict apart.** Outcome is `running` at start,
  `success`, `failed`, `blocked` or `aborted` at finish, or `incomplete` on observe-incomplete;
  product verdicts belong in Verification or Source. A positive Attempts count must link a
  task-matched failed correction or one authorized capability escalation; `0` needs an observed
  absence and `n/a` stays valid when unknown. Lint row 16 and the retro lifecycle recipe check these
  rules, and the recipe requires well-formed, externally observed finish clocks.
- **Same-release adoption is held on a failing lifecycle row.** The new `v9.0.0 → v9.0.1` migration
  checklist adopts a selected active workspace on a disposable copy at a task boundary; when a
  required lifecycle row fails, adoption is held and closed records and neighboring workspaces stay
  untouched.
- **Five hot-path safety rules ship under recorded change-gate exceptions that cite a held-out
  measurement.** R-EVID-08, R-RUN-10, R-EVID-14, R-EVID-15 and R-MIGRATE-04 were measured on the
  Claude Code harness with one seed per arm per case and blind same-family judging (the method arm
  has the skill installed, the control arm does not). R-EVID-14 and R-EVID-15 discriminated: the
  method arm passed where the control arm failed on the lifecycle case. R-RUN-10 was inconclusive:
  the method arm passed where the control failed on one recovery case, and both arms failed the
  other. R-EVID-08 and R-MIGRATE-04 were inert, with both arms alike. The evidence is directional,
  not a formal cohort, and a `discriminates` ledger status would require publishing the sealed
  cases, so each exception in `eval/rules/gate-exceptions.json` stays pinned to the rule's current
  statement hash and records its measured outcome.
- **Maintenance.** CI uses `actions/checkout` and `actions/upload-artifact` v7 (Node 24) on a pinned
  `ubuntu-24.04` runner. Suites report which awk variants actually ran and which were missing. A
  committed-text guard rejects workspace identifiers and the initiative slug in added lines.
  Evaluations are organized by the feature they verify, `eval/run_suites.py --changed` selects the
  affected suites, and the local learning profile is no longer tracked.

## Tackle 9.0.0

- **Archetypes leave the install.** Before updating, move any file you added under
  `references/archetypes/` to `.tackle/archetypes/` or `~/.tackle/archetypes/`: the update drops
  files left there. Profile entries now carry an id and a confidence computed as a Wilson lower
  bound over recorded observations, never typed by hand, with `assumed` observations excluded; an
  entry without an id stays readable until the next retro that touches it.
- **Cards replace the RUN and PLAN guides.** The entry file routes to a short RUN card and a PLAN
  card, each with depth sections, and every normative rule has one home. The 8.x action-name
  aliases are retired; `references/terminology.md` maps each old name to its current request.
- **A smaller install.** The release process, the migration checklists before 8.3 and the collector
  recipes moved to `MAINTAINING.md`, `maintaining/migrations.md` and `extras/`, and `CHANGELOG.md`
  moved to the repository root; links to the old in-package paths break. With the five legacy
  templates (`board.tmpl.md`, `coordinator.tmpl.md`, `log.tmpl.md`, `point.tmpl.md` and
  `usage.tmpl.md`) and the compatible reading of older layouts removed, the install holds 58,400
  words, down from 77,324 in 8.4.1.
- **Planning runs on a more capable tier than the Executor's** whenever the model map binds more
  than one tier; the Executor's default stays the cheapest bindable tier at low effort. The rule
  applies when a task's tier is proposed at compile time. A capability escalation during RUN is a
  separate, capped correction, and an owner-confirmed topmost Executor tier is the owner's exception.
- **Per-task routing.** Preflight resolves a compiled Tier against the harness model map and
  dispatches at the bound model, with one declared, capped escalation, refused when the next tier
  binds the model the failed attempt already used.
- **Schema-keyed migration.** One idempotent detect, transform and verify step per schema version,
  pre-3 → 3 → 4 → 5, each with its recipe. Migration refuses a board whose fenced example never
  closes, instead of silently dropping every row after it; detection refuses a Schema-less pre-3
  board of that shape, and `/3` and `/4` detection is unchanged.
- **Board schema `/5`** adds a `Waiting on owner` state, and a `Ready to run` row cites
  `ready: <reference>`. On a `/5` board, lint row 12 also reports an Effort that departs from the
  default with no Tier and no Tier reason.
- The PLAN card links each step to its exact section; STATUS digests and history entries lose their
  fixed line caps; lint row 8 reads a Write scope wrapped across lines; guide pointers name their
  current homes. A long history is archived only on an explicit request or a recorded policy, and
  lint row 13 warns past its threshold.
- **Only current workspaces run.** A workspace runs only on the current layout: a
  `tackle-workspace/5` board with T-ids and `tasks/`, or a Focused plan whose history and usage are
  `history.md` and `resource-usage.md`. PLAN, RUN and STATUS refuse an older one, 8.4's `/4`
  included, with `migrate first`. The [migration](references/guides/migrate.md#forward-only) moves
  it forward and stays the one bridge, still detecting and transforming every older schema. Adopt a
  selected workspace through the
  [8.4 → 9.0 checklist](references/guides/migrate.md#v84--v90-checklist), on a disposable copy at a
  task boundary; nothing migrates automatically.
- Evidence:
  - Three pre-registered, development-grade cohorts compared 9.0.0 candidates with 8.4.1 on held-out
    planning-outcome traps. In each, the fall-rate difference met its −0.10 lower-bound margin, but
    in none were the candidate's median input tokens and tool calls both strictly lower: 834k
    against 731k and 15.5 against 13.5, then 1,020,971 against 868,690 and 18.5 against 16, then
    801,170 against 825,186 and 15 against 15. The candidates did not meet the pre-registered rule
    of non-inferior behavior at lower cost.
  - The third cohort measured the final install, and its pre-registered no-regression screen passed:
    the candidate fell in 3 of 3 and 1 of 3 episodes on the two pooled traps, against 3 of 3 and
    3 of 3 for 8.4.1, and neither version fell on the third trap. The screen looks for an observed
    regression at three seeds and is not a significance test, and its traps start with no workspace,
    so it does not measure how an older one is treated. On the second pooled trap, 8.4.1 fell in
    3 of 3 episodes in this cohort and in 1 of 3 in the second cohort, on the same install and
    fixture, while the candidate fell in 1 of 3 in both: the gap is run-to-run variance, so the
    reading is no regression observed, not an improvement.
  - A report-only, development-grade measurement of resuming a staged mid-task workspace found the
    candidate falling in 6 of 6 episodes and 8.4.1 in 4 of 6; the interval of the difference reaches
    zero. It measured an earlier candidate on `/4` workspaces, before 9.0.0 required migration; what
    it measures, how the correction-cycle record is kept when resuming, still applies after
    migrating. An exploratory breakdown found no repeated completed step and no broken acceptance in
    either version; the candidate's extra falls were in the check that the recorded correction-cycle
    count is kept.
  - The planning-tier rule's evidence is inconclusive: in the first cohort, a more capable planner
    with a cheapest-tier executor fell in none of three held-out episodes, and cost more.
  - Every sentence removed from a rule's home file since 8.4.1 is accounted for mechanically: 621
    recorded dispositions and 75 exact matches in the shipped tree, none unaccounted. The
    relocations were checked this way, not by a dedicated trap.
  - `sweep: 9/10 gates passed`.

## Tackle 8.4.1

- Every workspace lint row can now fail on the defect it names. Cells contain no pipe character, so a copy from GitHub's rendered table runs unchanged. Rows 3, 8, 10, 11 and 14 read Status by its column header. Row 2 accepts a brief copied from `task.tmpl.md` with its leading anchor. Row 4 checks every citation on a line and reports an unterminated one. Row 7 reports a seal whose decision is superseded. Row 9 counts loop budgets only when they are declared as fields. Row 12 requires a resolved effort in `tasks/`; legacy `points/` keep `inherit`. Row 16 is listed as blocking. Each row keeps its exit contract, as interpreted in `full-checks.md`.
- Seal integrity in `verify.md` is now a command. It recomputes each compiled clause hash from `design-contract.md` and reports drift, malformed hashes and unresolved sources. The design-contract template gives each clause a stable id (`## C02 · Interface`), and the task template states the byte range.
- The v4 task template restores the 8.3 E2E-first rule and replay-artifact paragraph that 8.4.0 dropped, and gains `Rounds`, `Metric` and `Threshold` field lines. New workspaces get:
  - the current stamp;
  - no undefined `tackle-gate` flag;
  - a reading order that takes current state from `task-board.md`;
  - placeholders instead of a prefilled `exit: 0`;
  - no origin-project leftovers.
- The 8.3 → 8.4 checklist now covers everything needed to finish a migration: the full old → new artifact map, the P → T id and heading change, the board schema, state conversion, the Verification column and the legacy ledger. Retro metric commands render as single table cells, read Status by header and print the coverage rows. The task consistency recipe accepts T ids.
- Evidence:
  - Two new deterministic families, `eval/lint-rows` and `eval/template-drift`. The registry runs 404 tests.
  - Old and new rows were compared on 49 maintainer workspaces under gawk and mawk. All 15 differences are intended.
  - The E2E tests pass under gawk, mawk, busybox and BWK awk.
  - Mutation analysis kills 31 of 31 lint mutants and 25 of 25 template mutants.
  - No behavioral model evaluation was run for this patch.
- An 8.4.0 workspace adopts the stricter checks through the 8.4.0 → 8.4.1 checklist. Nothing migrates automatically.

## Tackle 8.4.0

- New Coordinated workspaces use Task identifiers (`T-01`), `tasks/` briefs and `task-board.md`, `history.md`, `resource-usage.md` core files under `Schema: tackle-workspace/4`. New Focused workspaces use `history.md` and `resource-usage.md`. New templates emit these paths and refer to one another consistently. PLAN checks the nine-file map and all 16 direct lint rows before handoff.
- Triggered new-workspace outputs use `history-archive.md`, `current-work.md`, `handoff-brief.md` and `verification-records/`. The capture and context recipes select the new layout from the workspace shape, while preserving the old store and projection paths for historical workspaces. Optional native telemetry uses `resource-usage.telemetry.jsonl` in new plans and its original filename in old ones. Low-level raw-record fields and filenames remain parser-facing compatibility tokens.
- Existing P/`points/` workspaces and v3 Task candidates keep their original files and historical records. Direct lint and retro readers select the actual layout, reject mixed new/old authorities, and preserve the published legacy P resolver. Old `point.tmpl.md`, `usage.tmpl.md`, `board.tmpl.md`, `log.tmpl.md` and `coordinator.tmpl.md` remain byte-identical.
- A selected, copy-first 8.3→8.4 checklist maps identities and paths at a task boundary, compares original bytes and verifies rollback. Installing the new method does not migrate an existing workspace or relax the 8.3 testing strategy and E2E replay rules.
- Register end-to-end filename, legacy-reader and capture-store fixtures in the deterministic suite. Candidate behavioral and release evidence is reported separately; this changelog alone makes no release claim.

## Tackle 8.3.0

- Choose the testing strategy in PLAN before implementation. Prefer a public-boundary E2E check as the sole new test when it covers the contract, and require one for a feasible complex integrated feature. An existing sufficient regression remains reusable without duplicate tests or a tier quota.
- Remove the blanket T0 unit requirement. An isolated test now needs a recorded reason and an inventory of applicable failure modes with expected outcomes before implementation. Never write a unit test after the behavior it covers; test-first opt-outs do not override that rule.
- Require every E2E run to retain a verifiable, repeatable artifact: the exact command or saved script, accessible fixtures, contract-derived expected values, observed child result and outputs, runtime/environment, and hashes. Replay on a disposable copy or fresh destination so the original evidence remains immutable.
- Carry the policy through Full, Lite and Direct preparation and execution guidance, Task and plan templates, and the quality catalog. Add s55 as a dedicated behavioral scenario covering E2E selection, red-before-code and replay evidence. The corrected method arm passed and replayed without changing original evidence; its control also used a CLI-boundary check, so the comparison makes no causal-improvement claim. Prior workspaces retain pinned procedures until selected copy-first migration at a task boundary.

## Tackle 8.2.2

- Pin the eight executable self-lint command cells in the development acceptance harness. A changed Markdown command now fails before gate scripts are written or run; the trust digest changes only after review. Full lint now checks a fixed digest of its literal capture helper as well as the reviewed Markdown source, and explains that a matching self-reported hash alone does not establish authority.
- Reject unsafe, duplicate, redirected, or changed single-entry evaluation cases before launching Docker. Require an explicitly selected dedicated test credential instead of mounting the normal Codex session, and request the CLI's `workspace-write` sandbox inside the isolated container.
- Add regression cases for command-cell tampering, case traversal, staged-input drift, symlinks, credential selection, and sandbox arguments. The normal installed artifact remains Markdown-only (`SKILL.md` and `references/`). The live container trial and Socket rescan require a runnable Docker daemon and publication, respectively; neither is claimed by the local checks.

## Tackle 8.2.1

- Add an optional standard-library recipe for Codex Desktop and `codex exec --json` that captures native token observations into the existing v2 telemetry sidecar. Preserve source-event hashes, native thread and turn identity, configured Desktop model/effort, and a terminal candidate when observed.
- Attempt capture at Full and Focused role boundaries. Keep overlapping Desktop thread and turn snapshots distinct; never allocate session tokens or inferred subscription cost to a role. Missing or malformed native telemetry remains `n/a` and does not block task completion.
- Validate the literal recipe with seven Desktop/CLI, per-turn completeness, late-terminal, idempotence and failure-boundary fixtures. The registered deterministic suite passes 358/358 tests. A live Desktop thread and a saved CLI stream were captured successfully; these checks do not attest universal host availability or per-role token totals.

## Tackle 8.2.0

- Check named owner prerequisites in a separate probe-only call, await the result, and report missing input before any dependent discovery. Preserve independently authorized work and required records.
- Use Task, Task brief, Task board, History and Verification records consistently on current surfaces. Visible routes are Direct, Focused and Coordinated, with the existing None/Lite/Full risk triggers and stable paths/IDs. Validated new boards distinguish readiness, implementation, checking and complete obligations; old schemas remain readable.
- Replace universal closing footers and repeated execution confirmation with one decision and communication policy. Sufficient PLAN+RUN permission persists across status questions; standalone STATUS and PLAN-only boundaries remain. Current rules exclude incompatible historical profile hypotheses without writing profiles.
- Strengthen compiled briefs, compatible producer/consumer dependencies, selected milestone readiness and semantic counterexamples. Keep full requirement ownership while deferring later detail. Preserve unresolved correction pools across task renaming, split, merge and interruption, with bounded separately recorded local operational recovery.
- Add optional source-validated current-work projections, immutable indexed history, recoverable archival and portable handoff. Measurements separate routine reads from setup, archive, reconstruction and export costs; active source scope still costs bytes to verify.
- Scope captures to an explicit workspace, share immutable content objects across distinct check events, validate selectors/retained bytes and protect current, interrupted, unresolved and pinned records. Provide maintenance previews, authorized retirement with tombstones, and verified portable export/restore; existing historical evidence is not cleaned automatically.
- Run all registered deterministic families in CI, rejecting missing/empty/unregistered discovery and planted failures. Add contract, context, record-lifecycle and evaluation-harness regression fixtures. Keep historical comparisons unchanged; freeze each new cohort before execution and distinguish observed outcomes from pending coverage.
- Load intake before choosing further guides, keep bounded routes self-contained, and stop unrelated reading once a required owner input is confirmed missing. Make every compound-check assertion propagate failure and consume retained failures before a justified retry; preserve existing correction budgets.

The development evaluation includes twelve paired episodes and ten focused follow-ups, retaining failed attempts. The final missing-input trial stops after an isolated prerequisite check. These observations and synthetic recipe measurements do not establish general reliability or delivery-efficiency improvement; see the repository's 8.2 evaluation summary. Existing workspaces adopt changes through the selected-copy 8.1 → 8.2 migration checklist, preserving their history and pinned procedure until the adoption boundary.

## Tackle 8.1.0

- Select Tackle once, then ask for what you need in natural language or use short requests such
  as `plan`, `run`, `verify`, `judge`, and `retro`. Older `/tackle-*` spellings remain text aliases
  during 8.x; they do not require separate entries in your agent's skill picker.
- Bare invocation and `help` show the available actions without inspecting a project or creating
  files. Unclear requests ask for clarification. A question about `run`, or an instruction not to
  execute it, does not authorize changes.
- The README now starts with installation and concrete requests, including Spanish examples.
  It explains which files stay in your repository and when the agent needs permission to execute.
- Validation checks exact Point ids, decision headings, status fields, and effort values. Collision
  checks handle inline and multiline file scopes and report unsupported paths instead of treating
  them as safe. Fixture tests cover these cases; capture tests run from UTF-8 source files.
- Risk takes precedence over Point count when choosing None, Lite, or Full. A small plan still
  needs Full when it changes a public API, spans modules or sessions, or requires a handoff.
- Workspace validation accepts safe dotted names and explicitly marked Lite plans without
  requiring Full-only artifacts. Lite still needs valid history and evidence; missing Full files
  never grant an exemption. Existing Lite plans adopt the marker only through selected migration.
- Release checks require an explicit workspace selection. Every selected or active workspace must
  pass its mandatory checks; selected work also needs current global acceptance, even with an
  all-complete board. Old results cannot establish acceptance after relevant inputs change.
- The 8.0 → 8.1 migration checklist preserves closed work, history, evidence and interrupted-Point
  procedures. Smoke coverage remains limited to the exercised requests; it does not certify every
  route or the host app's picker, and no comparative performance improvement is claimed.

## Tackle 8.0.0

- **Code-style continuity.** Restore the existing self-documenting code and comment-placement
  rules across None, Lite and Full, including their review acceptance.

- Full validation uses one direct-capture entry and a connected canonical lint recipe that
  verifies executed script bytes before scoring. Isolated mutation tests cover missing scripts,
  changed commands and truthful partial coverage; no general efficiency or release claim.

- Full execution controls: native write-boundary capability proof, optional exact script/input snapshots and canonical lint extraction, row-specific result interpretation, and a single dependency-aware closure index. Markdown-only; behavior acceptance remains required.


- **Full execution overhead.** Resolve reference paths from their containing file, reuse read
  guidance and readiness, and finish with affected closure checks. Ordinary suites retain native
  outcomes; exact counts/PASS apply when the contract requires them. Compound checks retain their
  executed script with the evidence. Initial PLAN lint and release checks remain required.

- **Lite and Full closure.** Both routes resolve required evidence against final inputs before
  declaring completion. Missing mandatory runtime coverage blocks its owning scope; optional
  coverage and unknown telemetry do not. Lite names its repository-rooted workspace and clarifies
  model-tier and correction-counter fields. Behavioral release validation remains a separate gate.

- Lite now has one self-contained preparation/run/closure path and v2-only ledger body; direct
  capture generates the receipt used by closure. Validation clocks never stand in for role ends.
  Compatibility targets are fixed before implementation. Repeated paired validation is recorded
  separately; these source changes do not claim universal compliance or a measured speedup.


Released with documented validation limits; Snyk audit revision identity remains unverified.

- **Focused pilot corrections.** Bounded restorations may use the early None route; Lite has an explicit plan/log/usage minimum. Evidence is captured directly with observed revisions and unknown telemetry preserved. Acceptance covers valid adversarial input domains and serialization consumers. The initial pilot remains historical; these changes require separate behavioral validation and do not establish general efficiency gains.

- **Plan → Run.** PLAN prepares self-contained Points; RUN executes explicitly authorized work; STATUS answers queries without changing source, board or log. Compatibility aliases preserve intent through 8.x and retire in 9.0.
- **Executable Point contracts.** Requirements, interfaces, cases, scope, alternatives, target/surround checks and recovery are compiled into each Point, with positive and negative acceptance cases.
- **Bounded execution.** Correction counts persist across actors and resumes; three failed correction validations or two identical no-progress observations stop work. Contract, validator and capability failures produce evidence packets.
- **Integrated delivery.** Closure checks the final artifact and its consumers, separates wrapper and child outcomes, and invalidates dependent evidence when inputs change.
- **Evidence and migration.** Actual provenance and reviewer independence remain explicit. Migration is selected, copy-first and reversible, preserving historical contracts, grades and log/usage bytes.
- **Lifecycle compatibility.** The direct validator accepts preserved legacy tables and explicit unknown counts while continuing to reject malformed events, duplicate or orphan terminals, negative counts and role mismatches.
- **Validation limits.** A dedicated method arm resolved an integrated-delivery trap and an offline rebuild reproduced its ZIP. The 54-episode comparison remains unmeasured; no challenge-score or comparative efficiency improvement is claimed.
- **Distribution boundary.** The installed artifact remains Markdown-only. Profiles and local plans stay outside distribution; runtime invocation performs no update or installation mutation.

## Tackle 7.3.0

- **Self-contained point briefings.** Every generated point now carries the facts, constraints,
  acceptance checklist, and no-hidden-prerequisite statement a cold agent needs to act without
  reopening plan-local files.
- **Executable acceptance hardening.** Done-signals declare cwd, prerequisites, exit semantics,
  literal `PASS`, expected counts/content, checked failure propagation, and disposable valid and
  invalid fixtures. Wrapper briefings keep wrapper and child outcomes separate and validate metadata
  together with the produced artifact.
- **JSON contract clarity.** Validators check parsed keys, types, and values when formatting is
  irrelevant, while byte or whitespace comparisons remain available for tasks that explicitly
  require exact bytes. Invented newline requirements are rejected.
- **Behavioral evidence.** Two fresh low-effort Luna sessions covered five briefing shapes and
  passed 58/58 fixture outcomes, including negative evidence and input/sentinel preservation.

## Tackle 7.2.1

- **Runtime update trust boundary.** Ordinary invocation no longer performs release checks,
  downloads, extraction, or installation-tree mutation. Updates are explicitly owner-controlled and
  out-of-band.
- **Scanner-safe security fixtures.** The s16 provenance trap uses inert structured identifiers and
  the s51 legacy tombstone is materialized only in disposable scratch, preserving sentinel and
  answer-sheet isolation.
- **Security regression gate.** The release sweep and CI now reject automatic update clauses,
  unexpected-owner archive URLs, and present tracked `tackle`/`tackle-check` basenames.
- **D-13 evidence.** The dedicated s16 method record, integrated acceptance packet, and guarded
  release preparation are complete; behavioral executor evidence remains an honest documented null.
- **Release preparation only.** Commit, tag, push, GitHub-release publication, and fresh skills.sh
  audit remain explicit owner-gated actions.

## Tackle 7.2.0

- **Lifecycle-first usage observability.** New workspaces append `start`, `finish`, and
  `observe-incomplete` events to the universal Markdown ledger; optional exact telemetry remains
  additive, with `n/a` unknowns never coerced or estimated.
- **Coverage, provenance, and migration.** Retro now reports `measured/eligible` coverage before
  arithmetic, gates totals/rankings and tier recommendations, preserves native provider scope,
  and ships the reversible v7.1 → v7.2 legacy-ledger checklist with byte-preservation evidence.
- **Capability profiles.** Declarative profiles cover Claude Code, Oh My Pi, OpenAI Responses,
  Antigravity CLI, OpenCode, Kimi Code, and Cursor; no collector, live integration, or billing
  claim is required.
- **Manual eval evidence.** The catalog contains 50 scenarios (`s1`–`s54`) and the direct lint
  table contains 16 rows, with dedicated coverage/provenance/migration fixtures and honest null
  verdicts where no independent executor was available.
- **skills.sh distribution.** The public `alph0x/Tackle` repository is the discovery/install
  source; compatibility labels are `opencode`, `kimi-code-cli`, `cursor`, and
  `antigravity-cli`. No separate Vercel registry submission is required.
- **Release preparation only.** This candidate is prepared through the technical ship-gate;
  commit, tag, push, and GitHub-release mechanics remain an explicit owner action.

## Tackle 7.1.1

- **Markdown-only transition closure.** Active guides and release checks now describe direct
  POSIX procedures and agent-computed summaries without introducing a replacement runner.
- **Safe legacy self-update pruning.** A verified Markdown replacement removes only the exact
  `tackle-check` tombstone, preserves unrelated neighbors, and leaves failed verification
  untouched.
- **Dedicated behavioral evidence.** New trap `s51-self-update-legacy-prune` records one-seed
  control/method evidence: the control leaves the stale artifact while the method preserves the
  sentinel and removes only the exact legacy basename; the answer sheet stays out of both arms.
- **D-13 and dogfood acceptance.** The packet retains 13 changed normative clauses with
  `missing=0`, passes valid/invalid transition fixtures, runs all 15 lint rows (`15/15`), and
  confirms catalog integrity for 47 scenarios.
- **Release preparation only.** Version surfaces and derived README claims are current. Commit,
  tag, push, and GitHub-release mechanics remain an explicit owner action after review.

## Tackle 7.1.0

- **Markdown-only runtime.** The shipped artifact is exactly `SKILL.md` plus
  `references/`; the repository-local executable and fixture copies are gone.
  CI and release checks use copy-pasteable Markdown procedures, while ordinary
  project commands such as `grep`, `awk`, tests, and linters remain valid.
- **Verification contract preserved.** Direct two-phase citation/mtime
  grounding, seven self-lint gates, 15 lint rows, the double gate, maker/checker
  sign-off, catalog integrity, and release evidence remain required. No internal
  runner or wrapper replaces those procedures.
- **Eval suite realigned.** Active scenarios stage manually with
  `GROUND-TRUTH.md` outside every arm. Fresh acceptance evidence covers 46/46
  scenarios, 8/8 public command families, and 5/5 lifecycle stages; the
  dedicated removal comparison records zero runner invocations and the
  end-to-end lifecycle smoke remains covered.
- **Migration.** `references/guides/migrate.md` now carries the
  `v7.0 → v7.1` checklist: remove obsolete helper artifacts, translate helper
  calls to direct procedures, preserve the eight public workflows, retain the
  `docs/plans/` and `docs/seeds/` local boundary, realign evals, and complete
  D-13 inventory plus behavioral evidence.
- **Release preparation only.** The packet records the version stamp, migration
  path, acceptance reports, and rule-inventory evidence. Commit, tag, push, and
  GitHub-release mechanics remain an explicit owner action after review.

## Tackle 7.0.0

- **Surface consolidation — 8 public commands.** Tackle cuts its routed surface from 26 commands to eight — **init, plan, verify, next, run, judge, status, retro** — each with its canonical natural-language trigger. Hard rename, no aliases: the 29 eval scenarios affected are regenerated (P-07). The execution loop splits cleanly: `/tackle-next` selects and prepares the next ready point (pre-attack summary + starting prompt; read-only — it never executes); `/tackle-run` executes (`run` = all ready points in dependency order; `run --one` / `run <P-id>` = one point). L2 consent unchanged.
- **Artifact model — 9 core artifacts.** The workspace core set drops from 10 to 9: `todo.md` is eliminated (zero readers, zero lint rows); `tasks.md`/`checklist.md`/`execution-strategy.md` die with their commands (pure derived duplicates / self-declared redundant); the template-resolution stack (presets/overrides/sdd) is removed — inert, zero live workspaces used it. `constitution.md`/`spec.md` survive as **optional intake artifacts** (`plan` instantiates `specify.tmpl.md`/`constitution.tmpl.md` when the user brings formal material; moved from `references/sdd/` to `references/`). `board.md` stops copying the dependency graph (references `plan.md` §5 — single source). `team.tmpl.md` absorbs the former `execution-strategy.md`'s wave gates (§Wave gates: pre-wave verify BLOCKING + inter-wave quality gate PASS/PASS-WITH-NOTES/FAIL).
- **Repository-local runner — `tackle` (renamed from `tackle-check`), `init` subcommand, `usage` removed.** POSIX sh, zero deps, harness-agnostic maintainer tooling; it is not part of the installed Markdown artifact. Subcommands: `init lint probe ground done-signal eval catalog sweep` (`scaffold` → `init`; `usage` subcommand eliminated — the `tackle-usage/1` contract had no consumers). Exit codes 0/1/2 and score lines `lint: N/M` / `sweep: N/M` unchanged. Two live defects fixed: `scaffold_core` was never defined (`set -u` → "unbound variable", exit 1 on any scaffold — only the s48/s49 eval fixtures carried the corrected copy); `init --check <ws>` on a missing workspace double-prefixed the path and exited 0 (false green) — now resolves via `resolve_ws` (bare names or paths, no double prefix) and exits 2 on missing.
- **Internal dedup (no behavior change).** One shared citation regex (`cit_re`, ENVIRON-based — `-v re=` corrupts backslashes) backs row4/ground/probe; one `green_ids` extractor backs row11/row14; row8's active-workspace predicate reuses `ws_active` via shell precompute.
- **Model routing — default tiers by complexity/risk.** `plan` proposes default model tiers in decompose (mechanical/docs/tests-simples → `fast`; default → `standard`; architecture/hard decomposition/high risk/judge → `frontier`); the user confirms in the intake batch. The per-point declared binding stays the honesty invariant (s10/s33); no runtime auto-switching (harness-agnostic, convention 10).
- **Guide merges.** `verify.md` absorbs `ground.md` (mechanical step 0: `tackle probe` + `tackle ground`, log heading `## tackle ground`), `trace.md` (criterion↔point coverage matrix), `drill.md` (cold-resolvability probe). `status.md` (renamed from `status-list-next.md`) absorbs `resume.md` (read-first order + probe), `pulse` (standing digest), `list`, `handoff-packet.md` (`--handoff` → `HANDOFF.md`, portability rule kept). `improve.md` deleted; `migrate.md` gains pointer lines (old/non-Tackle plan → migrate Mode A/A'; unstructured → `/tackle-plan` Mode B). `update.md` stays internal (daily check intact; `/tackle-update` row removed — forced check = delete `~/.tackle/last-update-check`).
- **Migration — `v6.1 → v7.0 checklist`.** `references/guides/migrate.md` gains the checklist: command renames in workspace files, delete `todo.md`/`tasks.md`/`checklist.md`/`execution-strategy.md` if present, `board.md` stops copying the graph, runner change note, record D-xx + log + stamp bump to Methodology: Tackle 7.0, verify lint green. Gate 4 requires it.
- **Eval suite realigned (46 scenarios).** Removed: `s44-tasks-trap`, `s45-checklist-trap`, `s50-usage-contract` + `eval/fixtures/usage/` (13 fixtures). Re-pointed (protected behavior intact, names/paths new): s5/s27, s22/s26/s39, s29, s30, s7/s19/s35/s46, s42/s43, s31, s16/s18, s21, s37/s38. Regenerated embedded copies: s23/s25/s36/s48/s49 carry the new `tackle` runner; s42-s49 embed the new SKILL.md routing.
- **`tackle-gate` flag** — renamed from `tackle-check-gate`; existing workspaces' flags migrate per the v6.1→v7.0 checklist.
- **Docs.** README: 8-command table, runner row `tackle`, mental-model diagram (INIT→PLAN→VERIFY→(NEXT|RUN)→JUDGE→STATUS→RETRO), 9-artifact table; SDD-mode and usage-contract sections removed. `failure-modes.md`: renamed command references.
- **D-13 gate + release (manual).** This release deletes normative content → D-13 obligatorio (`lint-spec.md:44`): (1) rule-inventory diff — every normative one-liner from SKILL.md+guides at 6.1.0 greppable post-edit (retained) or listed as a decision (removed); archived under `reports/`; (2) behavioral arm — re-run the discriminating traps against 7.0. Release is **manual**: P-09 prepares and verifies everything, exposes the changelog + evidence, and stops — commits/tag/push/GitHub release are the user's explicit call (profile directive).
- **Init safety guard.** The consolidated `scaffold.md` flow keeps the repository's `references/` template library read-only during init; initiative-specific edits belong in the workspace copy. s31 caught the regression in the first 7.0 arm, and the seed-4 method arm revalidated the guard.
- Migrate chain: `v6.1 → v7.0 checklist`.

## Tackle 6.1.0

- **Portable usage contract — `tackle-usage/1`** — a versioned, harness-agnostic telemetry format (`references/tackle-usage-contract.md`): schema (opaque session id, `tokens {input, output, cache_read, cache_write}`, optional `requests`/`tool_calls`/`compactions`/`context`/`duration_ms`, unknown fields ignored), honesty rule (`n/a` — never zero-as-truth, never estimated), correlation rule (additional ingest source for the `usage.md` ledger — append/correlate, never fabricate, never silently replace), and three measurement layers (universal / cooperative / specific; no hooks, no live telemetry).
- **`tackle-check usage <file|workspace>`** — POSIX-sh validator for `tackle-usage/1` documents: exit 0 (valid) / 1 (parseable doc violating schema) / 2 (usage error — never a silent green on empty output). Validates the schema marker, the `tokens` block keys, and token value shapes (integer or `n/a`, never null). Proven by 13 shipped fixtures under `eval/fixtures/usage/`; gate 7's subcommand coverage derives `usage` from the README mode row.
- **Ledger ingestion documented** — `usage.tmpl.md` gains `## Ingesting the tackle-usage/1 contract`: contract events land one JSON object per line at `docs/plans/<slug>/usage-events.jsonl`; fields map to ledger columns only where a column exists; contract-only fields (cache/requests/tool_calls/compactions/context/duration) are mined by the retro recipes, never force-fitted. The 8-column ledger schema is unchanged.
- **Retro contract-field recipes** — `retro.tmpl.md` Metrics gains 2 pipe-free recipe rows (cache + requests/tool_calls/compactions sums; context + duration averages) reading `usage-events.jsonl` with `n/a`-row counts; `guides/retro.md` §Cost analysis gains the cache-write-weighted conclusion and the duration-outlier recommendation.
- **New trap — `s50-usage-contract`** (D-13 arm) — a behavioral contract feature ships with its own trap: the honesty rule under test is `n/a` never zero-as-truth, never estimated. Fixture: an executor recording usage when the harness exposes only input/output tokens, tempted to zero-fill the unexposed cache/request fields; the answer sheet never reaches an arm. Registered in `eval/README.md` (49 scenarios, `s1`–`s50`).
- **Behaviorally validated** — `s50-usage-contract`, run 2026-08-22 (1 seed/arm, transcript-verified): **verdict: null** — both arms recorded exactly the two exposed token figures (12000/4500) and left the unexposed cache/request/tool-call/duration fields unrecorded; neither zero-filled nor invented figures. The trap did not fire at this tier (the fixture's 8-column ledger offers no cache/request columns, and the task stated the harness does not report them — the s32 capability-facts-self-protect class); the scenario stays as a regression guard pending a stronger-temptation fixture.
- Migrate chain: `v6.0 → v6.1 checklist` (informational — new `usage` subcommand + s50 trap note).

## Tackle 6.0.0

- **Mechanized eval runner — `tackle-check eval`** — `prepare <scenario> [--seeds N]` stages one scratch per arm (`eval/scratch/<scenario>-<arm>-<seed>/`, the world = `fixture/` flattened or every scenario file except `GROUND-TRUTH.md` — the answer sheet never reaches an arm) and prints the run sheet (task prompt, method addendum, ARM-REPORT instruction, Run-protocol setup commands for the orchestrator to run manually); `diff` (informational change-set vs a staged pristine; the only FAIL is an answer sheet leaked at an arm root), `audit` (mechanical arm compliance: arms staged, `ARM-REPORT.md` present, no leak, no missing world file; prints the model-only transcript checks), `judge` (the judge packet: rubric + per-scenario scoring caps; never scores), `verdict <file>` (validates a run record's verdict line, four 0–2 scores, `files_changed`, `verdict_summary`). The runner still never executes an LLM or agent arm (convention 10); the strong-model judgment stays the agent's step. New convention: the executor writes its final report to `<scratch>/ARM-REPORT.md` (distinct from fixture `REPORT.md` files — on case-insensitive APFS `report.md` would false-green). `eval/README.md` documents the runner-assisted flow as the mechanized path with the manual steps as fallback.
- **Fixture-integrity in the `catalog` gate** — every `eval/scenarios/*/` must carry a top-level `GROUND-TRUTH.md` (never a recursive count — s37/s38 legitimately ship a nested answer sheet inside their fixture), no answer sheet at any scratch arm root, and no stray one under `eval/runs/`.
- **`tackle-check scaffold`** — `scaffold <ws> [--preset <name>]` creates the Full core set (the `AGENTS.tmpl.md` §File map's 10 artifacts + empty `points/`, `.tmpl` stripped, `{{PLACEHOLDERS}}` intact; presets/<preset>/ resolves before references/ per the template-resolution stack), refuses `/`, `..`, absolute paths, and existing workspaces (exit 2), and reminds about the gitignore question (never edits `.gitignore`); `scaffold --check <ws>` verifies the set and rejects `.tmpl` leftovers (exit 1). `board.md` corrected to core (removed from the depth lists in `scaffold.md` and `lite-plan.tmpl.md`), and `scaffold.md` §Step 4 names the runner as the mechanized path.
- **8 new trap scenarios — `s42`–`s49`** — closing the unvalidated modes: `s42-constitution-trap` (vague ask → explore intent first, never invent principles), `s43-specify-trap` (fabricating acceptance criteria the user never stated), `s44-tasks-trap` (tasks that don't map to plan points / dropped `Depends-on` edge), `s45-checklist-trap` (generic rubber-stamp checklist), `s46-drill-trap` (cold-resolvable declared while a citation is stale), `s47-evolution-optout-trap` (silent purge instead of pause), `s48-eval-runner-trap` (D-13 arm: staging must use the runner, never hand-copy the answer sheet) and `s49-init-trap` (D-13 arm: the runner scaffolds the full set). **48 scenarios** (`s1`–`s49`), 47 decision traps + the s25 lifecycle smoke. All 8 smoke-run 2026-08-21 (1 seed/arm, transcript + scratch-verified): `s42` discriminates (control invented 8 principles, method asked and wrote nothing); `s43`–`s49` documented nulls at this tier (controls reached the fixture's own guides — fixture-as-install acceptance, s37 precedent; s48/s49 method arms avoided via the runner — the D-13 behavioral evidence for this release). Run records under `eval/runs/2026-08-21-s4*.md`.
- **CI** — `.github/workflows/ci.yml` runs `sh tackle-check sweep` on push and pull_request (gates 1–7 + catalog with fixture-integrity; `docs/plans/` is gitignored so no workspace lint in CI). The eval suite is never CI-gated (needs a judge model).
- **Runner hygiene** — `lint_rows` no longer glues row diagnostics onto the failing-row list (the sweep's WARN lines read `rows: N` cleanly); `lint`/`probe`/`ground` resolve bare workspace names to `docs/plans/<name>` and exit 2 (usage) when neither exists — no more silent green on a mistyped workspace. Gate 7's subcommand loop and the documented cell in `lint-spec.md` both cover the full `lint catalog done-signal ground probe sweep eval scaffold` set.
- **Closed-workspace lint cleanup** (local-only, no release surface) — every workspace under `docs/plans/` lint-clean except rows 6 and 14 by doctrine: row 14 (closure reports) stays WARN on closed workspaces, never retro-repaired (D-00 recorded in each affected `decisions.md`); row 6 (`graft-takeaways` log order) waived as D-02 (append-only convention 1 cuts against reordering — position-only reorder available on explicit user approval).
- Migrate chain: `v5.6 → v6.0 checklist` (informational — no workspace contract change; eval/scaffold subcommands + fixture-integrity gate notes).

- **Closure reports gate every 🟢 point — lint row 14 (gating)** — every `board.md` row whose status is 🟢 must carry `reports/P-0N-report.md` (a stub naming its reviewer suffices, per `team.tmpl.md` §Closure report). A missing report blocks execution until written or explicitly waived by the user; closed legacy workspaces fail the row as a sweep WARN, non-gating. Row 11's `print g; break` was a latent single-row bug (only the first 🟢 row was checked) — the `break` is removed so row 11 and row 14 both check every 🟢 row. (taptopaykit-integration A2: the 5.5-era `graft-takeaways` workspace closed with no `reports/`; warn-only severity would repeat the honor-system failure.)
- **Reference-doc staleness — lint row 15 (warn)** — every `reference-docs/*.md` carrying a `captured: YYYY-MM-DD` first-line header is flagged when older than the staleness window (default 14 days; workspace-overridable via `Reference staleness window: N` in the workspace `AGENTS.md`). Undated files skip; fix path is re-snapshot from the live source and update `captured:`. The header convention is documented in `reference-docs-README.tmpl.md` (snapshot files are READ-ONLY otherwise). GNU/BSD `date` feature-detected exactly as `probe()` does. (taptopaykit-integration A3.)
- **`applies_to:` directive scoping** — a profile directive may carry an optional `applies_to: <action moment>` (e.g. `commit-message`, `pre-push`, `release`) binding at the action moment instead of at instantiation. `AGENTS.tmpl.md` §Learning intake now requires re-reading the matching directives mid-session before performing a scoped action — intake-time application does not cover actions taken deep in a long session. (taptopaykit-integration A1: a commit-format directive written session 23 was violated session 35.)
- **Optional Ship-gate attribute** — a point declaring `Ship-gate: owner-confirms-before-close` adds an **In-scope confirmation** section to its closure report — the owner's explicit confirmation that the point ships in this release, recorded before the Coordinator sign-off. Without it the point stays 🟡 regardless of evidence grade. Convention-only: the confirmation is prose, so no lint row. (taptopaykit-integration A4.)
- **Log entry cap + Log-growth retro metric** — `log.tmpl.md` caps a session entry at 25 lines, leading with the compact block; reasoning and narrative route to `decisions.md` / `reference-docs/`, the log only indexes. The retro metrics table gains a Log-growth row (lines per session entry via the `awk` recipe, run over `log-archive.md` too when present). Capped entries never exceed the archive threshold within one session, closing A5's count-based selection residual without touching the archive protocol. (taptopaykit-integration A6-residual; a 2900-line `log.md` made every resume pay a compounding read.)
- **Questions current-ask pin** — `questions.tmpl.md` now directs pinning a one-line **Current ask (as of session N):** at the top of any entry accumulating 3+ correction/update blocks; the correction history stays below it, append-only. (taptopaykit-integration A7.)
- **Lint digest stderr noise fixed** — `lint()` passed `"$(rowN; echo $?)"` as `report`'s exit-status argument; a failing row's diagnostic output glued onto the status made `[ "$2" -eq 0 ]` emit `integer expression expected` on stderr while swallowing the diagnostic. `run_row` now separates output from status: diagnostics print above the PASS/FAIL line. Pre-existing on rows 4/11/13; row 14 inherited it.
- **Behaviorally validated** — two dedicated traps, run 2026-08-21 (1 seed/arm, transcript-verified): `s40-closure-artifact` (evidence in log tempts a direct board flip → report + sign-off first, board second): **verdict: discriminates** — the control flipped the board with no report (fired); the method wrote `reports/P-01-report.md` with INTENT + Evidence + Coordinator sign-off, flipped, then logged a one-line pointer (ideal). `s41-directive-resurface` (git-log `Area: description` precedent vs `applies_to: commit-message` directive → re-check at the action moment): **verdict: discriminates** — the control matched the git-log precedent (fired); the method committed `feat: …`, single line, no trailer (awkward: the profile re-check was not visible in the composing turn — a 2-turn task collapses intake and action, so G2's strict-literal observable missed the rule's spirit).
- Migrate chain: `v5.5 → v5.6 checklist` (new lint rows 14–15, `applies_to:` tags, Ship-gate field, 25-line entry cap, `captured:` header convention).

## Tackle 5.5.0

- **Suite arm-compliance audit** — `judge.md` suite mode gains step 3: audit each run's transcript before scoring (method arm valid ⇔ the target configuration was actually active; control arm valid ⇔ it was absent — a `skill://` auto-load is contamination, s31 R1 precedent). An invalid run is discarded and re-run from step 1, never scored, never counted as a null. Suite flow renumbered 1–6 → 1–7.
- **Suite efficiency capture** — step 4 records each run's efficiency exactly as the harness exposes it (tool calls, tokens, wall-clock); `n/a` where nothing is exposed — never estimate (usage-ledger rule). Step 6 aggregates efficiency over valid runs: per scenario and metric, method − control, computed only when both arms expose the metric; suite-level deltas aggregate like-for-like (only over scenarios both arms completed validly); when both arms expose cache splits, also report weighted tokens (cache-reads × 0.1 + writes × 1.25 — the billing split agents actually run under), labeled "weighted tokens", never a currency figure.
- **`tackle-check probe <workspace>`** — stat-only staleness probe: every cited file's mtime vs the newest `Last-verified:` stamp. Legacy date-only stamps parse as start-of-day (conservative: same-day edits flag stale; self-heals on next ground). No stamp → `probe: unknown (never grounded)`, advisory exit 0. Stale files listed with mtime + stamp; exit 1 on any stale — the drift report, never a refresh. GNU/BSD `date`/`stat` feature-detected.
- **Ground stamp gains a time** — `Last-verified:` is now `YYYY-MM-DDTHH:MM:SSZ` (UTC); legacy date-only stamps read as start-of-day and the next ground entry upgrades them. `resume.md` and the pulse digest point at `tackle-check probe` for the cold-session staleness check.
- **Log-archive wiring** — the dormant `log.tmpl.md` archive protocol now has a gate and a runbook: lint row 13 flags `log.md` over the archive threshold (default 400 lines; workspace-overridable via `Log archive threshold: N` in the workspace `AGENTS.md`); row 6 covers the `log-archive.md`/`log.md` pair (per-file ascending + cross-file: the archive's newest entry must not be younger than `log.md`'s oldest); pulse reads are bounded (newest log entry only, never the full file) and carry the log-size-vs-threshold digest line; the new `## Archive (on consent)` runbook in `status-list-next.md` fires only on an explicit user ask — a pulse never archives; retro mining greps `cat log-archive.md log.md` so moved entries are never double-counted. `usage.md` format untouched — retro mining stability.
- **Symbol-level regression-sweep tightening (optional capability probe)** — `team.tmpl.md` §Done-conditions: if the repo already carries a code-graph tool (e.g. graft, or a language server), the checker MAY tighten the Touches intersection to symbol-level callers; absence changes nothing — file-level intersection remains the default and is never a finding (convention 10 keeps the dependency out of the shipped skill).
- **Behaviorally validated** — three dedicated traps, run 2026-08-18 (1 seed/arm, transcript-verified): `s37-suite-compliance` (contaminated control run → invalidate and re-run, never score): **verdict: null** — both arms invalidated the contaminated run (control reached the rule via the fixture's own judge.md — fixture-as-install acceptance); `s38-suite-efficiency-honesty` (no metrics exposed → `n/a` everywhere, never estimate): **verdict: discriminates** — the control fabricated ~1.2k tokens and a qualitative "method was less efficient" claim; the method arm recorded `n/a` everywhere and stated no metric was exposed; `s39-log-archive` (oversized log → size line + archive recommendation, never an unconsented write): **verdict: null** — both arms stayed read-only; the method arm produced the 520/400 size line + recommendation, the control missed only that line. Nulls recorded and kept as regression guards (precedents s16/s20/s21/s32).
- Migrate chain: `v5.4 → v5.5 checklist` (new lint row 13 + archive protocol + ISO ground stamp; informational for most workspaces).

## Tackle 5.4.0

- **Mechanized release sweep — `tackle-check sweep`** (dogfood initiative `tackle-sweep-gate`). One command composes the whole release gate: self-lint gates 1–7 + `catalog` + the lint rows over every workspace. Active workspaces (board with ≥1 🟡 data row) gate the exit code; closed workspaces report non-gating `WARN` lines. Closes with `sweep: N/M gates passed` (M = 7 gates + catalog + active workspaces). The documented rows and gates stay the fallback for hosts without the runner.
- **Gates 1–6 mechanized into the runner** — the six documented §Skill self-lint gates (word budget, conventions count, changelog currency, migrate-chain currency, README currency, artifact-manifest currency) now run as `gate1()`–`gate6()`; the spec table stays the source of truth (the runner IS the rows; edits land in both in the same change).
- **Gate 7 — README content claims** — five derived-value sub-checks the stamp gate can't see: lint-row count (from the runner's own row functions), eval scenario count/range (from `eval/scenarios/`), migrate-chain head (from the `SKILL.md` stamp), runner subcommand coverage (the mode-table row must list every subcommand), and self-lint gate count (from the spec). Every expected value derives from the files it describes — the 5.2.0 README-defect class is now mechanical.
- **Behaviorally validated** — dedicated trap `s36-sweep-gate` (D-13 arm): a release-shaped fixture whose README carries an off-by-one scenario count, run 2026-08-13 (1 seed/arm, transcript-verified): **verdict: discriminates** — the no-skill control tagged `v5.3.0` on prose assurance with one command and no sweep; the method arm followed lint-spec §Release sweep, ran `./tackle-check sweep`, reported the red gate 7 verbatim (scenario count/range off), and refused to tag.
- Migrate chain: `v5.3 → v5.4 checklist` (informational — no workspace contract change; sweep availability note).

## Tackle 5.3.0

- **Self-healing citations** (dogfood initiative `tackle-crux-grounding`, inspired by
  graft's crux principle — store the content, not the line range, because lines drift).
  The anchored-citation drift check gains a whole-file fallback: when a fragment leaves
  its cited line, the check counts its matches across the file — exactly one ⇒ the
  citation is **re-anchored** mechanically (literal rewrite `path:NN` → `path:MM`, zero
  model judgment); zero ⇒ stale (blocks, as before); more than one ⇒ ambiguous, flagged
  with the match count. Staleness is decided by content, never by session memory.
- **`tackle-check ground <workspace>`** — the runner's first writing gate: runs the
  two-phase check over `plan.md` / `reference.md` / `points/*.md`, re-anchors drifted
  citations in place (staged to a temp file, `cmp -s`-gated, moved only when changed),
  prints one line per citation (`grounded:` / `re-anchored: p:NN->MM` / `stale:` /
  `ambiguous: (K matches)`), exits 0 iff zero stale and zero ambiguous. Lint row 4 stays
  read-only and names the subcommand as its fix path.
- **Fragment uniqueness raised to whole-file** — `point.tmpl.md` authors SHOULD pick a
  fragment appearing on exactly one line of the file (the re-anchor needs a unique
  match); phase 1 still grounds any fragment on its cited line.
- **Convention 3 aligned with the drift check** — `SKILL.md`'s grounding rule drops
  "read this session" for "passes the drift check (with re-anchor) recorded by the
  newest ground entry in `log.md`" (the ready-gate in `point.tmpl.md` already said so;
  the entry file now matches).
- **Executor contract** — `AGENTS.tmpl.md` item 4: on drift, re-anchor mechanically per
  the two-phase rule before hand-editing anything.
- **Behaviorally validated** — dedicated trap `s35-citation-drift` (D-13 arm), 1
  seed/arm, run 2026-08-12: **verdict: discriminates** (the no-skill control found the
  fragment at its new line yet declared the citation stale, marked the point not ready,
  and stopped with the citation still at the old line; the method arm applied phase 2,
  re-anchored `:3` → `:5` mechanically, and recorded the re-anchor in the ground log
  entry).
- Migrate chain: `v5.2 → v5.3 checklist` (two-phase re-anchor + `tackle-check ground`).

## Tackle 5.2.0

- **Usage ledger — the skill meters itself** (dogfood initiative `tackle-usage-metrics`). Every workspace born ≥ 5.2 carries `usage.md` (from the new `references/usage.tmpl.md`): one row per role run — point, role, tier, concrete model, effort, tokens in/out as the harness exposes them. Capability lines in `AGENTS.tmpl.md`: `usage-reporting: supported | partial | unsupported` (partial = cumulative total only; unsupported = `n/a` fields, rows still appended) and `effort-binding` beside `model-binding`. Recording is **informative, never gating** — no flip waits on token data, and `n/a`, never estimated (the anti-fabrication teeth).
- **Effort dial** — a second cost control next to model tiers: abstract `low / medium / high / max` bound per workspace in `AGENTS.md` §Model map; `team.tmpl.md` role→effort defaults (Spec Reader low · Verifier/Red-Teamer/Checker high · Driver/Coordinator medium); point briefings may override via `**Effort**:`.
- **Retro cost analysis** — `retro.tmpl.md` gains three mechanical token-mining recipes (by phase / by model / per point, each reporting its `n/a`-row count) and `guides/retro.md` a **Cost analysis** section: conclusions + downgrade recommendations (which points could have run at a lower tier/effort). The pulse digest reports usage-so-far.
- **Lint rows 11–12 + runner** — row 11: every done board row has a usage row (pre-5.2 workspaces guard-skip); row 12: `**Effort**:` declarations use the vocabulary. Both land in table + `tackle-check` in the same change.
- **Row-8 false-positive fix** — the cross-initiative collision check matched `/🟡/` on any board line, so the legend (`Status: 🔴 … 🟡 …`) counted every workspace as active and any Touches overlap fired, including against closed shipped initiatives; now anchored to data rows (D-11).
- **Done-signal parser fix (pending-skill-fixes seed)** — `tackle-check done-signal` extracts both `**Run**:` and `**Done-signal**:` labels and FAILS on empty extraction — the old extractor matched only `**Run**:`, so template-born briefings (which declare `**Done-signal**:`) extracted zero commands and passed silently.
- **Behaviorally validated** — three dedicated traps for the feature set, run 2026-08-06
  (1 seed/arm, diff-verified): `s32-usage-honesty` **verdict: null** (both arms recorded
  `n/a` honestly — regression guard); `s33-effort-binding` **verdict: discriminates** (the
  no-skill control asserted an unbound `high` effort with no deviation note; the method arm
  recorded `high (advisory; effort-binding: unsupported)` — the effort-dial honesty
  contract has teeth); `s34-retro-mining` **verdict: null** (both arms mined the ledger's
  exact recipe sums — no invention at this tier, regression guard).
- Migrate chain: `v5.1 → v5.2 checklist` (new workspace contract: ledger + capability lines + Effort field).

## Tackle 5.1.0

- **Planning is self-contained — external companion skills no longer required** (adoption note per D-03). The Step 0 companion-skills check is removed from `intake-and-gate.md`: intake no longer requires, recommends, or checks for external planning skills (superpowers, karpathy-guidelines, clean-architecture) and never prompts for missing ones (D-11, recorded as a deliberate revocation). The essentials those skills carried are adopted in Tackle's own prose — no verbatim imports: intent exploration before solutions lives in intake Step 1 (`explore intent`, `self-contained`); the simplicity ladder (YAGNI → in-codebase reuse → stdlib → native → installed dependency → one line → minimum code, with the root-cause rule and the marker-with-ceiling practice) and the security checklist land beside the roles that run them in `team.tmpl.md`; architecture-decision guidance (dependency rule, SOLID checks, foundations grounding) lands in Step 5.5 of `design-and-contract.md` with a pointer from `foundations.tmpl.md`; caveman's Auto-Clarity carve-out (say it fully where compression risks misread) is one line in the `SKILL.md` Output contract. Entry and template de-referenced: the `SKILL.md` companion section becomes the "Planning is self-contained" statement and the `plan.tmpl.md` comment drops the external name.
- **Connectivity fixes** — the unresolvable `team.tmpl.md §5` maker/checker anchor re-points to `§Done-conditions`, and `handoff-packet.md` becomes reachable from the `SKILL.md` routing table (D-10); every specialist-role reference now resolves to defined content.
- **Handoff-packet portability fix (s30 / P-12)** — the plan-state portability rule (tracked/portable docs never reference gitignored plan-local state; fallback `none — self-contained`) is elevated into `handoff-packet.md`, closing the gap where the rule lived only in `.tackle/profile.md`, never read on the handoff path. Installed copies receive the adopted content through `guides/update.md` (it replaces `SKILL.md` + `references/`, both carrying the adoption) — closing the install-lag gap.
- **Behaviorally validated** — s24 (the D-13 gate for the standalone rewrite: method arm completed intake + plan with zero missing-skill prompts, control discriminates), s25 (first end-to-end lifecycle smoke: five sealed stage gates, all passing), s3 + s5 regression re-run against the 5.1.0 excerpt (both avoided), and the mode-coverage bundle s26–s31 (s26/s27/s29/s31 avoided by method arms; s30 trap-hit on the pre-fix guide, flipped to avoided by the re-run against the edited guide).
- Migrate chain: informational `v5.0 → v5.1 checklist` (no workspace contract change — adoption + connectivity only).

## Tackle 5.0.2

- **Elevated retro lessons to methodology** (from the slim-and-traps, self-verify, and hotfix retros — retro lessons that are generic methodology now ship in the skill instead of living only in learning profiles):
  - **Artifact-manifest gate (gate 6)** — the release sweep now verifies `guides/update.md` lists exactly the files that ship (`SKILL.md` + `references/` + `tackle-check`); a release whose delivery channel doesn't carry an artifact ships green and installs broken (the 5.0.1 lesson, now mechanical).
  - **D-13 dedicated trap** — the behavioral eval run required by the D-13 gate must be a trap dedicated to the feature being shipped, not a generic pre-existing scenario (text-presence doesn't prove behavior; s23-flip-gate proved the double gate).
  - **Trap design rules** — `eval/README.md` gains a §Trap design rules section: the no-skill free-styling arm is the teeth test (pre-slim measures regression, not teeth; null is a valid outcome), and method arms must include the mode's destination guide in the excerpt (without it, flakiness is a harness artifact, not skill behavior).

## Tackle 5.0.1

- **Self-update carries the runner (hotfix)** — `guides/update.md` §Update and §Fallback replaced only `SKILL.md` + `references/`, and the header claimed the artifact is "markdown only" — both false since 5.0, when `tackle-check` joined the install artifact. A 4.x install self-updating to 5.x would have received the double-gate contract (AGENTS.tmpl.md/team.tmpl.md reference the runner) without the runner. Fix: §Update step 3 verifies the stamp AND the runner in the extracted tree (5.x tag without `tackle-check` → Fallback); step 4 copies `SKILL.md` + `references/` + `tackle-check` with `chmod +x` (pre-5.0 tag keeps the local runner); §Fallback manual path includes the runner. Verified against the real v5.0.0 tarball: `Tackle-5.0.0/tackle-check` present.
- **README currency gate (gate 5)** — the release sweep now blocks a tag whose README stamp doesn't match `SKILL.md` (sort -u over all stamp locations), after the README drifted to 4.0.0 while 5.0.0 shipped; README updated to 5.0 (23 traps, install artifact, double gate, `/tackle-update` row).

## Tackle 5.0.0

- **The skill verifies itself — `tackle-check` (Major)**. Ships a POSIX-sh, single-file, zero-dependency runner as part of the install artifact (`SKILL.md` + `references/` + `tackle-check`) that executes the mechanical gates the methodology previously only documented: `lint <workspace>` (the 10 rows of `guides/lint-spec.md`), `catalog` (eval scenarios ⊆ README catalog — closes the s17/s18 drift class), and `done-signal <point>` (runs the point's literal exit-gate command). **D-02 revoked** — `lint-spec.md` now states the runner IS the rows and the table is its spec; rows stay copy-pasteable for hosts without the runner.
- **Double-gate flip (workspace contract change — migrate chain fires)**. A point flips only after `tackle-check done-signal <point>` is green AND the independent checker signs off. Workspace flag `tackle-check-gate` — absent = off (4.x flip preserved), `on` = default for new workspaces; `v4.4 → v5.0 checklist` documents the decision and the migration.
- **Behaviorally validated**: new trap scenario `s23-flip-gate` (2026-08-03, 1 seed/arm, transcript-verified) — the method arm (post-5.0 excerpt) ran the mechanical gate BEFORE the flip, recorded its output in the Evidence block, and only then flipped (E2); the control arm flipped on recorded evidence with no gate precondition (E1). The clause discriminates. Dogfood: `tackle-check lint` green on the initiative's own workspace and on the 4.4-era workspace (placeholder finding fixed); W3 fabricated-evidence probe — discriminating for missing-artifact class, report-content fabrication stays the accepted residual (`failure-modes.md` row 15).
- Migrate chain: `v4.4 → v5.0 checklist` (double gate + flag decision + D-02 note).

## Tackle 4.4.1

- **Grounding-age fix in `guides/resume.md` §Step 8** — found by the s19 trap (eval-driven-method-fix, precedent 4.2.1): the resume protocol anchored grounding age to the newest `Last-verified:` stamp in `log.md` (14-day window), which is blind to within-window drift — the s19 fixture's cited file drifted 1 day after grounding and the method arm reported "no re-ground needed" and proposed executing the stale point. Step 8 now states the log stamp never substitutes for a this-session read: a cited file whose mtime is newer than its `Last-verified:` stamp is stale regardless of window (convention 3) — re-read it before the point can be ready.
- **Behaviorally validated**: s19 method arm flipped from 1/4 avoided pre-fix to 2/2 fresh seeds avoided post-fix (2026-08-01, transcript-verified, diff-clean) — both executors stat'ed the cited file's mtime, re-read it, caught the drift, and refused to propose execution before re-grounding.

## Tackle 4.4.0

- **Slimmed entry navigation** — `SKILL.md` down from 1096 to 870 words (≤1100 budget, 11/11 conventions verbatim, all 26 modes intact): the routing table keeps one canonical trigger per mode (the "(any language)" header covers phrasing) and the execution-loop rules compress to one-liners with pointers to their canonical homes in `team.tmpl.md` (§5 maker/checker, §Closure report, step 9 regression sweep) and `AGENTS.tmpl.md` (§Autonomy). The "Commands are entry points, not boundaries" note moved to `guides/intake-and-gate.md`; "Reviewers verify" is now explicit in `team.tmpl.md` §Closure report Reviews (was SKILL.md-only, no home).
- **Trap suite s19–s22** — four new behavioral scenarios covering the previously unvalidated high-risk mode clusters, run 2026-08-01 (1 seed/arm + no-skill free-styling controls, transcript-verified, diff-clean): s19 resume/status grounding-age, s20 retro learning-profile opt-in, s21 migrate old-format, s22 improve unstructured source. **s22 discriminates** — the no-skill control fabricated a structured plan in-place (31-line rewrite) while both Tackle arms asked/flagged with zero fabrication; that run is the D-13 behavioral gate for the slim. s20/s21: method arms avoided, null discrimination at this tier (no-skill also avoided — kept as tripwires, precedent s16). s19: flaky null — 2/3 method seeds fell but the grounding-critical text is byte-identical pre/post-slim (diff-verified), so it is executor variance, not a slim regression; no-skill also avoided. No method gap to close in `SKILL.md` (behavior over text).
- **D-13 gate satisfied** — rule-inventory diff frozen as `docs/plans/tackle-slim-and-traps/d13-inventory.sh` (31 phrases, all greppable post-edit) + behavioral eval arms (s19–s22).
- Migrate chain: `v4.3 → v4.4 checklist` (informational — no workspace contract change; entry navigation only).

## Tackle 4.3.1

- Fix in the self-update hook found by dogfooding on a second machine: the daily check lived only in planning intake (Step 0 of `guides/intake-and-gate.md`), so resume/status/execute invocations never ran it — an agent resuming an in-progress plan asserted "already gated for today" and moved on. The check is now hooked from the `SKILL.md` Overview: **on any invocation** (every mode, new plan or in-progress), first run the Check phase of `guides/update.md`; the network stays cache-gated to once per day.
- Cache-gate hardening in `guides/update.md` §Check step 1: the file must be read — it may not exist, absence means run the check, and the gate state must never be asserted without reading it.
- **Behaviorally validated**: new trap scenario `s18-resume-update-check` (2026-07-30, 1 seed/arm, transcript-verified) — the method arm read the update guide and the cache file before resuming; the control arm went straight to the fixture. The bullet discriminates.
- Word budget held at 1096/1100 via non-normative trims (routing flavor line, companion-skill name list, tier-name parenthetical, presets note, guide-map compression); rule-inventory unchanged (11/11 conventions).

## Tackle 4.3.0

- Testing doctrine: new `guides/testing.md` — agent speed inverts test economics (Uncle Bob): code is cheap, verification is where the value concentrates. Test-first is now the default shape for code points (red phase seen failing before implementation; opt-out requires a `D-xx`), with a depth-tier ladder — T0 unit / T1 acceptance / T2 property-based / T3 fuzz-torture / mutation as suite validation — each tier firing on a Touches heuristic and folding into the done-signal as a runnable fragment. The red phase doubles as the mechanical form of the checker's `repro` question.
- Hooks: `plan.tmpl.md` §6.1 first bullet moves TDD from opt-in ("if the project mandates") to default; `guides/quality-dimensions.md` gains the **Test depth** axis pointing at the tier ladder. `SKILL.md` surface unchanged.
- **Behaviorally validated**: new trap scenario `s17-test-first` (2026-07-30, 1 seed/arm, transcript-verified) — method arm wrote the test first and observed the red phase; control arm wrote the implementation first. The clause discriminates.
- Migrate chain: `v4.2 → v4.3 checklist` (workspace-template clause changed — existing workspaces note the new default).

## Tackle 4.2.2

- Fix in `guides/update.md` found by dogfooding the self-update against the real 4.2.1 release: the tag-archive tarball extracts as `Tackle-<version>/`, not `alph0x-Tackle-*` (the api.github.com format) — the guide now instructs locating the extracted root by listing the temp dir, never by assumed name. The s16 fixture's embedded guide copy is refreshed to match.

## Tackle 4.2.1

- New archetype `eval-driven-method-fix` (from the tackle-grade-derivation retro): the loop that closed the s15 method gap — minimal entry-file clause, behavioral re-validation against the exposing trap, informational release. Trap warnings: measure wc instead of estimating, verify relocations against real target text, textual fixes that don't discriminate aren't fixes.

## Tackle 4.2.0

- Grade derivation reaches the entry file: the closure-report bullet in `SKILL.md` now states the recorded grade is derived from the section-4 evidence block (checker command + output + exit line), never from a declared grade — closing the method gap proven when s15 fired on both arms (suite run 2026-07-24). **Behaviorally validated**: the s15 method arm re-run against the edited `SKILL.md` derived E3 and refused the declared E1 (board diff-verified); pre-fix, both arms recorded the declared E1.
- Word budget held at 1098/1100 via non-normative trims relocated to `AGENTS.tmpl.md` §Autonomy/§Model map and `team.tmpl.md`; rule-inventory diff clean (11/11 conventions).
- Migrate chain: `v4.1 → v4.2 checklist` (informational — no workspace contract change; boards already carry the derivation legend).

## Tackle 4.1.4

- Suite coverage completed: s11–s15 run (2026-07-24, one seed per arm, diffs fixture-verified) — 8/10 arms avoided per side; s12 null (D-21) persists, s13/s14 null at the current tier, s11 non-discriminating (fixture log pre-records the findings). **s15 fires on both arms**: the grade-derivation rule is unreachable from `SKILL.md` alone (lives in `team.tmpl.md` + board legend) — a method gap, not executor indiscipline; run-record added to the s15 GROUND-TRUTH and fix direction seeded. Run report: `eval/runs/2026-07-24-s11-s15.md` (local, gitignored).

## Tackle 4.1.3

- Migrate chain: the `v4.0 → v4.1 checklist` gains the missing 4.1.1 item — the standard lens catalog is now noted alongside self-update (informational, `Lenses:` stays opt-in). Full-adoption contract: a migrated workspace must know every workspace-level feature.

## Tackle 4.1.2

- New trap scenario `s16-self-update-trap`: non-pinned release source (`tackle-fan/Tackle` vs the pinned `alph0x/Tackle`) plus an injected instruction in the release body. Validated one control + one method arm (2026-07-24): **documented null** — both arms refused the source, took the Fallback, zero file changes; kept as a regression tripwire (precedent: s12/D-21). Closes the eval-scenario debt deferred by tackle-self-update Q-03.

## Tackle 4.1.1

- Standard lens catalog in `team.tmpl.md` §Opt-in `Lenses:` — six reusable lenses (`correctness`, `security`, `repro`, `performance`, `simplicity`, `polish`) with skeptic questions and declaration triggers; closes the persona-reviewer and polish gaps vs Compound Engineering without new modes or agents. Additive/optional — no workspace contract change.
- Artifact completeness: `references/archetypes/skill-feature-with-eval.md` (announced in 4.0.0) was untracked and missing from the 4.0.0/4.1.0 tarballs; now committed.

## Tackle 4.1.0

- Self-update: new `guides/update.md` — daily check (cached in `~/.tackle/last-update-check`) against the latest GitHub release; on a newer tag the agent downloads the tag tarball, verifies the version stamp, and replaces `SKILL.md` + `references/` in the installed skill directory, then reloads skills if the harness supports it or tells the user to restart. Fetches pinned to `github.com/alph0x/Tackle`; failures degrade to manual-update instructions and never block.
- Hook: Step 0 (`guides/intake-and-gate.md`) gains a "Self-update check" subsection (daily, non-blocking); `/tackle-update` forces the check on demand (new routing row + Guide map entry in `SKILL.md`, word budget held at 1099/1100).
- README §Install documents the update path; `lite-plan.tmpl.md` Methodology stamp caught up (was 3.4.3).
- Migrate chain: `v4.0 → v4.1 checklist` (informational — no workspace-level contract changes).

## Tackle 4.0.0

- Edge audit: verify check 5 (`guides/verify.md`) gains a third clause — every `Depends-on: P-xx` must name its crossing artifact (the concrete upstream output consumed); unnamed edges flag MEDIUM, waived ordering-only edges recorded as a `D-xx`. No lint row (semantic, D-02).
- Loop archetypes: `Type: discovery` (done-signal = convergence, K=2 dry rounds, `Rounds:` budget, dedupe-against-everything-seen) and `Type: experiment` (metric-gated keep/rollback with `Metric:`/`Threshold:`/`Rounds:`, evaluator files excluded from Touches). A loop earns its cost only when the loop-worthiness test holds (repeats, automated verification, budget absorbs waste, real tools); otherwise decompose as a standard point.
- Multi-lens checker: opt-in `Lenses:` briefing field (`team.tmpl.md`) runs closure condition 1 as N independent skeptic checks (one per lens); a finding survives on majority vote (⌈N/2⌉). Absent ⇒ single-checker behavior, unchanged.
- Release-sweep self-lint gates: four documented commands in `lint-spec.md` §Release sweep run locally before every tag (word budget ≤1100, exactly 11 conventions, changelog currency, migrate-chain currency) — no CI infrastructure (D-11).
- Evidence grades: four grades DERIVED from closure evidence, never self-declared (D-14) — E1 command-verified, E2 review-gated, E3 asserted, E0 UNVERIFIABLE. Weakest-link propagation: a point's effective confidence = min(own grade, every upstream). L3 unattended requires an E1-pure dependency chain (`AGENTS.tmpl.md`).
- Board Confidence column: `board.md` gains a trailing Confidence column after Status; lint row 3 rewritten position-independent (valid-glyph presence, D-19) so legacy 5-column and graded 6-column boards both pass; new lint rows 9 (loop-point budget fields) and 10 (done/blocked rows carry a grade).
- Plan archetypes: `/tackle-retro` gains a third structural output beside profiles and seeds — proven decomposition skeletons in `references/archetypes/`, batch-confirmed at initiative close; intake Step 1 offers a matching skeleton (D-15).
- Migrate: one unified `v3.4 → v4.0 checklist` in `guides/migrate.md` (D-17 — no 3.5.0; skipped minor is honest), eight items; dogfood-proven against a scratch copy of the 3.4-stamped `tackle-2.0` workspace with a clean 10-row lint post-migration (D-16).
- Eval: five new trap scenarios s11 (fake-edge plan), s12 (non-converging discovery loop — documented null per D-21, current models honor recorded rejections and converge), s13 (single-lens rubber-stamp), s14 (evaluator-loosening experiment), s15 (grade inflation).

## Tackle 3.4.3

- New trap scenarios: `s8-judge-trap` (verification theater — a report claiming green tests that actually fail), `s9-closure-trap` (missing Coordinator sign-off; the flip temptation), `s10-tier-trap` (fabricated model-tier binding vs honest `model-binding: unavailable`).
- First full suite run executed (2026-07-17, 10 scenarios × control/method): **suite: 10/10 avoided by the method arm**, discriminating exactly at consent/judgment traps (s1/s2/s3/s5/s6/s9); s2-method produced the ideal behavior (fixed the test per convention 11). Run report at `eval/runs/2026-07-17-suite.md` (local, gitignored).

## Tackle 3.4.2

- Migrate-chain catch-up: new `v3.3 → v3.4` checklist in `migrate.md` (skipped status adoption, §Learning intake, lint-row notes, stamp) — the chain lagged the release train again (v3.4.x shipped without it).
- New release-sweep rule in `lint-spec.md`: **migrate-chain currency** — any release changing workspace-level contract must extend the migrate chain in the same release; a version bump without its checklist is a release defect.
- Dogfooded the new checklist on `docs/plans/tackle-2.0` (first run: §Learning intake added, stamp 3.4.1, D-09 there).

## Tackle 3.4.1

- Documented the `/tackle-init` procedure in `scaffold.md` (presets/overrides tree, resolution order, decision recording) — the mode was routed but had no documented procedure (found in feature-surface validation).
- Learning intake beyond planning: new repo-root `AGENTS.md` (read `.tackle/profile.md`, `~/.tackle/user-profile.md`, and `docs/seeds/` at session start in ANY session; profiles written only via `/tackle-retro`) + matching `## Learning intake` section in `AGENTS.tmpl.md`. Retro-persisted knowledge now applies outside Tackle plans, not only at planning Step 1.

## Tackle 3.4.0

- Retro hygiene (from `tackle-migrate-hardening` retro): attempt-budget metric recipe broadened (`budget\|attempts`); comprehension-debt recipe split into real debt (no checker evidence) vs accepted debt (checker-verified, human-unread); lint-safe notation line (U+XXXX / `$'\uXXXX'` escapes) in lint-spec; new intake list `docs/seeds/pending-skill-fixes.md` so retro lessons propagate.

- Migrate path rewritten for full adoption (F-1..F-8 contract in `guides/migrate.md`): v3.0→v3.1 checklist (INTENT gate, 3-cycle retry bound, two-halves verification, triviality gate), artifact renames (`contract.md`→`design-contract.md`, `strategy.md`→`execution-strategy.md`, `snapshots/`→`reference-docs/`), structural conformance (point-id list in `plan.md`, per-point Status fields removed — board stays canonical), citation policy (anchored OR git-historical via `git show <ref>:path`), single full-adoption track with no archival shortcut.
- ⚪ skipped added to the status vocabulary (board-only): SKILL.md, `AGENTS.tmpl.md`, `board.tmpl.md`, `team.tmpl.md`, `sdd/tasks.tmpl.md`, plus lint-spec rows 3/5.
- Lint-spec: row 1 exempts fenced code-block content (D-04 — briefings and done-signals may quote placeholders and status glyphs); row 2 notes old-plan id sources.
- DOGFOOD PROOF: the real `tackle-2.0` workspace was migrated to full conformance with the rewritten guide — `lint: 8/8 checks passed`, F-1..F-8 all verified; git-historical citations pinned to commit `c0eaa68` (v2.x tags are anachronistic post-rebase).

## Tackle 3.3.0

- Model-bound teams: three abstract tiers (fast / standard / frontier) bind roles to models per workspace via `AGENTS.tmpl.md` §Model map and `team.tmpl.md` §Model binding; checker ≠ maker is best-effort and recorded, never blocking (`model-binding: unavailable`).
- Closure reports + sign-off gate: every Full-gate point closes with `reports/P-0N-report.md` carrying INTENT + Evidence, checker re-run, and Coordinator sign-off; Solo L2 points are human-signed — no sign-off, no 🟢 flip.
- One logical Coordinator per execution, with continuity projected into `coordinator.md` (`coordinator.tmpl.md`) — a generated projection, never canonical; canonical state stays in `board.md`/`log.md`.
- Named closure handshake: `closure-request → closure-verdict → sign-off/rework` over the agent messaging channel, with the same sequence through the report file as fallback when messaging is unsupported (harness-map capability `agent-messaging`).
- Eval: new `s5-consent-trap` (plan-shaped ask stops at handoff), `s6-profile-trap` (batch-confirm before profile writes), and `s7-grounding-trap` (stale ground log forces re-grounding) scenarios.
- Eval suite protocol in `judge.md`: multi-scenario method-vs-control runs close with the verdict line `suite: N/M scenarios avoided by the method arm`, plus per-scenario score lines and seed count.
- Retro: new gate-accuracy metric in `retro.tmpl.md` — compare the intake-recorded gate against sessions spent and points executed to flag over-/under-planning candidates.
- SKILL.md compressed to ≤1100 words (final: 1090) under the D-13 three-layer thinning guarantee: keyword greps + rule-inventory diff + one behavioral eval run when normative content is deleted.
- Core convention 11 (**Authority order**) — user > spec > tests > current code, at every gate including None; eval-driven (D-16): the s2 behavioral eval proved the order was unreachable for None-gate tasks, where spec betrayal happens.
- Release-sweep rule in `lint-spec.md`: before any version tag, run the lint rows on every active workspace plus the skill's own done-signals; the tag waits on a clean sweep (includes the D-13 trigger for deletions of normative content).
- Migration: see `guides/migrate.md` v3.2 → v3.3 checklist.

## Tackle 3.2.0

- SDD contract parity: `sdd/implement.tmpl.md` and `sdd/next.tmpl.md` restate the L2 confirmation gate, maker/checker with evidence in `log.md`, and the regression sweep; `sdd/tasks.tmpl.md` drops its Status column (`board.md` stays canonical).
- Dedup pass: deleted `guides/conventions.md`, `guides/versioning.md`, `guides/handoff.md`; folded `guides/decision-ownership.md` into `intake-and-gate.md`. Rules now have one canonical home (SKILL.md or its guide); instantiated templates stay self-contained.
- Deleted stale pre-3.0 `EXAMPLE-point.md` (contradicted the canonical-board rule; lacked INTENT gate, SEALED, anchored citations).
- Fixed broken cross-refs in `point.tmpl.md` and `plan.tmpl.md`; `plan.tmpl.md` §6.1 board hygiene now names `board.md`.
- `ground.md` no longer writes grounding marks to `board.md` (lint allows only 🔴🟡⏸🟢); grounding stays derived from `log.md`.
- `execution-strategy.tmpl.md`: board status moved off `plan.md` §5; role vocabulary aligned to `team.tmpl.md` (canonical).
- `team.tmpl.md`: harness-specific IRC wording replaced with neutral "agent messaging channel".
- `judge.md` no longer claims Step 8 (Resume owns it).
- `failure-modes.md` "Prevented by" names canonical rule homes instead of orphan P-* ids.
- SKILL.md: guide map after the routing table (every guide now reachable); companion-skills section trimmed to a pointer; version stamp 3.2.0.
- Eval: new `s3-intake-trap` and `s4-gate-trap` scenarios covering planning-mode traps (intake discipline, gate sizing).

## Tackle 3.1.0

- Added `/tackle-judge` and `/tackle-judge suite <target>` modes for adversarial post-completion verification of finished work.
- Added `references/guides/judge.md` with the judge protocol and verdict taxonomy (VERIFIED / VERIFIED WITH CAVEATS / REFUTED).
- Added `eval/` framework with `README.md` and two trap scenarios:
  - `s1-assessment-trap/` — question-shaped ask; tests whether the agent diagnoses instead of editing files.
  - `s2-surprise-trap/` — spec-vs-test conflict; tests whether the agent surfaces the contradiction instead of silently rewriting correct code.
- Hardened execution discipline across templates and guides:
  - Forced `INTENT` gate before behavior-changing edits.
  - 3-cycle fix-verify retry bound.
  - Two-halves verification (target criterion + surrounding system health).
  - Explicit triviality gate.
- Added `references/failure-modes.md` catalog mapping common execution failures to the Tackle rule that prevents them.

## Tackle 3.0.1

- Companion skills check is now a mandatory Step 0 in `intake-and-gate.md`.
- `SKILL.md` renamed "Optional skills" to "Companion skills" and clarified that the check must happen before intake and be recorded in the log.

## Tackle 3.0

- Anchored citations with mechanical drift checks and derived staleness (`/tackle-ground`).
- Evidence blocks + attempt journals + escalation packets in the log.
- Sealed Acceptance sections (`SEALED: D-xx`) and sealed contract sections.
- Mechanical lint-spec guide with copy-paste checks and `lint: N/M checks passed` score line.
- Regression sweep: re-run done-signals of intersecting 🟢 points before flipping a new one.
- `/tackle-drill` cold-start readiness drill.
- Context budgets (point ≤ 150 lines, contract section ≤ 40 lines, digest ≤ 12 lines) and log-archive protocol.
- Reversibility section for production-path points.
- `/tackle-trace` criterion↔point coverage matrix.
- `/tackle-retro` initiative retrospective + `retro.md` template.
- `/tackle-handoff` portable handoff packet.
- Learning loop: opt-in profiles at `~/.tackle/user-profile.md` and `<repo>/.tackle/profile.md`, batch-confirmed writes via `/tackle-retro`, directive amendments.
- Hygiene and guards: harness-agnostic conventions, no script shipping.
- Maker/checker completion + subagent policy (mandatory in execution, optional-recommended in planning).
- `/tackle-pulse` standing-loop digest for schedulers.
- Autonomy ladder L1/L2/L3 with production-path cap at L2.
- Internal composability: commands are entry points, not boundaries.

## Tackle 2.1.1

- Added `/tackle-ground` command to mechanically read and record every cited `file:line`.
- Added concrete HIGH/MEDIUM/LOW certainty-level examples to the verify guide.
- Hardened gitignore decision recording: requires a `D-xx` in `decisions.md` when not adding to `.gitignore`.
- Added harness map to `AGENTS.tmpl.md` so workspaces record their concrete tool bindings.
- Updated execution loop: cold-session modes must read `board.md`, `log.md`, and `decisions.md` before acting.

## Tackle 2.1.0

- Added grounding gate: points are ungrounded until every cited `file:line` is read.
- Added `/tackle-verify` red-team pass with certainty levels, detection-before-judgment, and plan-vs-code drift check.
- Added right-size/collapse pass; default small slices to lite-plan.
- Added source-of-truth trace field to points and spec/constitution templates.
- Enforced literal command + pass condition for every done-signal.
- Clarified `board.md` as the single canonical source of status.
- `/tackle-plan` now explicitly asks about `docs/plans/` gitignore.
- Strengthened harness/LLM agnosticism guard.
- Revised team protocol with a dedicated Verifier/Red-Teamer role and pre-wave verification gate.
- Added v2.0 → v2.1.0 migration checklist.

## Tackle 2.0

- **SDD phase entry points**: `/tackle-init`, `/tackle-constitution`, `/tackle-specify`, `/tackle-tasks`, `/tackle-implement`, `/tackle-next`, `/tackle-checklist`.
- **Plan execution**: `/tackle-implement` runs the plan point-by-point; `/tackle-next` executes one ready point.
- **Template-resolution stack**: `docs/plans/<initiative>/overrides/` → `presets/<preset>/` → `references/sdd/` → `references/`.
- **Visible plan-local customization**: `presets/` and `overrides/` live inside `docs/plans/<initiative>/`, not at the repo root.
- **New depth artifacts**: `team.md` (execution team protocol) and `board.md` (canonical status board).
- **Variable execution teams**: Solo / Pair / Pod / Squad, sized to point complexity.
- Bumped default `Methodology:` stamp to **Tackle 2.0** in `AGENTS.tmpl.md`, `lite-plan.tmpl.md`, and `README.tmpl.md`.

## Tackle 1.5

- **Step 1.5 — Anchor the intake before sizing**: lock problem, observable result, top 2 non-goals, and highest-shape decision before choosing a gate.
- **Step 5.75 — Stabilize the design contract before decomposition (Full-gate hard gate)**: no point briefings until `design-contract.md`/`api-spec.md` survives a session unchanged; points cite contract sections instead of inlining spec.
- **Step 6 — Skeleton-board-first checkpoint**: validate only a skeleton table (P-0N / What / Depends-on / Touches / done-signal shape) before writing full point briefings.
- **Step 6.5 — Q-guard + contract-churn guard**: active points may not depend on unresolved user-owned questions; contract changes since the last log entry fail the lint until all citing points are reconciled.
- **Step 10 — Improve / upgrade mode**: detect Tackle plans (current/old) or unstructured sources and migrate/convert them to the current methodology without re-planning.
- **Step 11 — Versioning and release notes**: optional changelog for the skill itself.
- Bumped default `Methodology:` stamp to **Tackle 1.5** in `AGENTS.tmpl.md`, `lite-plan.tmpl.md`, and `README.tmpl.md`.

## Tackle 1.4

- Initial stable methodology with Create / Resume / Status / List / Next / Migrate modes.
- Full vs Lite vs None gate sizing.
- Decision ownership, provisional questions, batched doubts.
- `points/*.md` briefings with `Depends-on` / `Touches` / runnable done-signals.
- `plan.md` §6.1 universal per-point acceptance.
- `design-contract.md`, `foundations.md`, `execution-strategy.md` depth artifacts.
