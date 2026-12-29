<a id="lite--complete-plan--run-path"></a>
# Focused (Lite) — complete PLAN → RUN path

For Focused (route Lite), this page is all of PLAN, RUN and closure; skip the Full guide map and templates.
Read other guides only for a missing capability, such as capturing tool exports. SKILL.md core conventions
still apply. A durable receipt keeps this task Lite; step 1 says which risks upgrade to Full. An explicit
request for a Coordinated plan is always honored.

## Procedure

1. **Check the risk, not the size.** While you read, find each affected use (the change can alter what it
   receives or obtains): callers, readers of a file or format, other teams, stored data. Once Prepare
   creates plan.md, record each with its check in this session, or where you looked if none. Several
   modules, or a compatible public API addition, stay Focused when every affected use is checked here;
   changing a function with all its callers breaks nothing for others.
   Do not edit the product when: an affected use cannot be checked in this session; the change breaks
   something others use; it migrates stored data, or touches security or permissions; it spans sessions or
   teams, or expects a handoff between people or agents; an integration is uncertain or a product choice is
   open. Then upgrade to a Coordinated plan that keeps an unchecked use open under its owner's name, or ask
   the owner of this work. On either path the affected work waits for the answer:
   upgrading does not authorize the edit, and a later warning is too late. A general request to plan and
   run is no answer; one that names the affected use and says how to treat it is. A condition found later
   stops the affected work the same way; keep work, evidence and history. When in doubt, upgrade.
2. **Prepare.** Read the named spec, source, tests, instructions and existing Lite records. Before any write,
   stop with `migrate first` (forward only: `references/guides/migrate.md#forward-only`) if the workspace
   still holds `log.md`, `log-archive.md` or `usage.md`. Honor user > contract > protected tests >
   implementation. Confirm purpose, non-goals, scope; resolve user-owned ambiguity first. Reuse an authorized
   gitignore decision, else ask once about docs/plans/ and apply it to docs/seeds/. Observe the repository
   root and create plan.md, history.md and resource-usage.md under `docs/plans/<initiative>/`, plus
   decisions/questions files if needed, from the bodies below. plan.md's exact first line is `Gate: Lite`.
   Before writing, resolve every destination (patch tools and new tests included) from that root and confirm
   it is inside the authorized Write scope or workspace.
3. **Make ready.** Fill the plan body with verified file:line grounding, allowed writes, stable requirements,
   cases and runnable checks (or a review rubric). Specify inputs, outputs, errors, invariants; exact
   bytes/order/paths/exits only when required. Map each requirement to a case/check. Derive valid adversarial
   cases from the domain, apart from invalid inputs: serializers round-trip delimiters, quotes, CR/LF and
   Unicode through the consumer. Expected results come from the contract, not the code. Before
   editing, record intended producer/consumer runtimes and available environments; no declared range means
   observed coverage only; unavailable required coverage stays unverified/blocked. Select test type and
   evidence destination now: prefer E2E through the consumer as the sole new test (required for a feasible
   complex flow) and name the replay artifact. If a required failure needs isolation, first record why, and
   all applicable failure modes with expected outcomes.
4. **Run when authorized.** When no step 1 condition holds, explicit PLAN+RUN consent suffices and persists across status questions; a PLAN-only request stops Ready. Record sufficient supplied anchors without reconfirming them. Ask only for a step 1 condition or a material product choice; delegated technical choices proceed.
   Before editing, verify inputs, dependencies, environment and protected fingerprints. Change only declared
   sources. Test-first is the default for non-trivial executable work; existing red tests suffice. Never add a
   unit test after implementing its behavior; an isolated test follows its failure-mode record and precedes
   implementation. Put coverage in new files when original tests are byte-protected. Preserve unrelated edits
   and exact specified bytes, final newline included. Apply self-documenting code, Clean Code + SOLID: no
   explanatory inline comments (fix the code), doc-comments on public surfaces only, the why in commits/docs;
   review smells, redundancy and naming. A changed contract needs a prior superseding decision.
5. **Validate once per revision.** Changed inputs invalidate only dependent checks. Use test commands or one
   checked script. Every required assertion must propagate failure through a checked subprocess or explicit
   failure exit; `set -u`, `pipefail` or a final PASS is insufficient. Capture exact argv/script, cwd,
   runtime, input hashes before/after, output, child exit/timeout/signal and produced hashes. Before running
   the check, choose an accessible durable export destination or the capture script
   (`references/guides/evidence-capture.md`); either works, but raw evidence must be delivered. Link receipts;
   do not retype them.
   Every E2E run leaves a replayable artifact: command or script, fixtures, expected and observed results,
   environment, raw child result, hashes (a complete capture with stable inputs may serve). Replay on a copy.
   One check may cover every obligation it actually exercises; reuse it; add no equivalent assertions, and no
   closure rerun without changed inputs or coverage. Deliverables still check packaging/rebuild and consumers.
   Validators use copies and never repair real outputs. Required review stays required (self-observation is
   not independent); unavailable isolation is unavailable evidence. An output PASS cannot override failure.
6. **Recover or close.** On resume, diagnose from retained failures. Repeat a failed acceptance check only
   after a recorded relevant change or operational recovery; narrower diagnostics are allowed. The budget is
   three failed implementation correction-validation cycles, shared across actors/resumptions: the number
   informs and never stops by itself. Beyond it, correct again only with no stall and a product result whose
   failing checks shrank (`references/guides/run.md#correction-and-round-budgets`); two identical no-progress
   observations stop. Spend, campaign, experiment-round and capability-escalation limits still stop at their
   number. Journal each failed correction first. Contract, validator, environment or unknown causes stop the
   slice with expected/observed, reproducer, evidence, remaining budget; never silently replan or upgrade
   model. Keep failed and stale observations. One operational recovery may fix a workspace-local temporary
   path, an interrupted local capture, or restart a configured foreground tool after confirmed writer
   shutdown: diagnose, retry once per unchanged cause/command/input/environment signature, journal it;
   renaming cannot reset it; a failed retry blocks. On a correction-budget or no-progress stop, use the RUN
   recovery recommendation (`references/guides/run.md#correction-recovery`); it recommends next steps without
   resuming the stopped work. Stalled product verification: `references/guides/run.md#stalled-verification`.
   No new install, credentials, restricted access or changed expectation is authorized. Before declaring
   complete, open each required evidence and match its result and final revisions to its requirement; an
   unexported transcript label is missing evidence. Failed, stale or missing required evidence, review or
   runtime coverage blocks that obligation and completion; optional coverage and unknown telemetry do not.
   Plan state, history and response follow: complete only if every required obligation passes, else blocked
   (never success), naming what is done and missing. An interrupted run stays observe-incomplete.
   Make one closure write, then check the records once: from the project root run
   `python3 -I <skill>/scripts/lint.py <initiative>`; fix only what it reports and do not run it again.
   Respond; then no housekeeping without a new change or failure.

## plan.md body

Gate: Lite
# {{Title}}

- Purpose / requirements: {{observable result and stable ids}}
- Scope / non-goals / preserved files: {{allowed writes and exclusions}}
- References / current inputs: {{verified file:line facts and fingerprints}}
- Affected uses → checks here: {{each affected caller, reader, team or stored data with its check in this
  session; if none, where you looked}}
- Contract: {{consumes, produces, errors, invariants and allowed semantic alternatives}}
- Compatibility: {{required supported targets; observed available producer/consumer environments}}
- Cases → checks: {{normal, valid adversarial and applicable invalid cases mapped to requirements}}
- Approach: {{small implementation sequence; material alternative/tradeoff if relevant}}
- Validation: {{literal commands or checked script, cwd, target/surrounding/integration/global coverage,
  required review and evidence destination}}
- Recovery: {{shared cycle count, remaining budget, relevant stop condition}}
- Reversal: {{documented revert; rollback/parity only for an applicable shipped path}}
- State: {{Ready / running / blocked / complete and next action}}

Discovery adds Rounds and stops when the declared consecutive rounds converge against all prior
findings. An experiment adds Metric, Threshold, Rounds and a proposal/result/keep-or-rollback journal;
exhaustion blocks, never auto-accepts. Omit inapplicable fields.

## history.md body

<a id="log"></a>
# History

Append a kickoff entry (observed date/session, scope, decisions, next action) and a closure entry
(outcome, changed surfaces, requirement-to-receipt links, unresolved coverage, next action): an append-only
index, not raw evidence. Past entries stay byte-preserved. No Full report, board or Task files.

## resource-usage.md body

<a id="usage"></a>
# Resource usage

Schema: tackle-observability/2

| Run ID | Event | Task | Role | Harness | Tier | Model | Effort | At | Outcome | Attempts | Rework | Verification | Source |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|

Append start(running) before role work and finish(success|failed|blocked|aborted) at its close, or
observe-incomplete(incomplete) on an observed interruption: one start, at most one terminal event, same unique
Run ID, Task and Role. Only this v2 table; unknown is n/a, never guessed. Tier is the observed model binding
(fast/standard/frontier), not Lite/Full.
Attempts is `n/a` unless you link a failed correction or an authorized escalation, in both rows. It counts
failed implementation correction-validation cycles shared across actors/resumptions, not the first validation,
dispatches or repeated tests; one task-authorized declared capability escalation counts once, even on first
validation. To link, set Source to `history.md#<id>`; there add `### Event <id>`, `Task ID:` (the Task)
and:

- correction: `Fault:`, `Observed:`, `Repair:`, `Check:`, `Result: exit <n>` (nonzero).
- escalation: `Kind: declared-capability-escalation`, `Authorization: tasks/<brief>.md` (a Coordinated brief
  declaring `Escalation: declared`), `Observed:`, `Result:`.
- `0`: `Kind: observed-absence`, `Run ID:`, `Observed:`. Zero only when you observed that none happened,
  never for missing history.

A label or existing path proves no event; never count an ID twice. Rework is a separately defined observed
counter, else n/a; neither resets on resume. Verification/Source link the existing receipt and outcome,
without copying it. At is a clock in the form `YYYY-MM-DDTHH:MM:SS[.fff](Z|±HH:MM)`; minute-only and
space-separated clocks are unmeasured.
**A validation end is not a role end:** you cannot observe your own termination, so write At=n/a on that
finish and say so in Source; only an external observer may supply it. Neither telemetry nor the ledger is
required to close; a successful test alone does not establish completion.
Where the harness exposes native usage telemetry, attempt the optional literal
`codex-native-usage.md` (`references/guides/codex-native-usage.md`) script (one example) at start and after an externally
observed close. Receipt rules: `references/guides/usage-observability.md#optional-sidecar`.
