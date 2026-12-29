<a id="lite--complete-plan--run-path"></a>
# Focused (Lite) — complete PLAN → RUN path

After intake selects Focused (persistent route Lite), this page is the procedure and briefing template for
PLAN, RUN and closure; do not traverse the Full guide map or copy Full templates. Read another guide only for
an actual missing capability, such as capturing unavailable tool exports. SKILL.md core conventions still
apply. A durable receipt for this bounded task is Lite; step 1 says which risks upgrade to Full. An explicit
request for a Coordinated plan is always honored.

## Procedure

1. **Check the risk, not the size.** While you read, find each affected use (the change can alter what it
   receives or obtains): callers, readers of a file or format, other teams, stored data. Once Prepare
   creates plan.md, record each with its check in this session, or where you looked if none. Several
   modules, or a compatible public API addition, stay Focused when every affected use is checked here;
   changing a function with all its callers breaks nothing for others.
   With any condition below, do not edit the product on a Focused plan.
   These need the owner's answer: an affected use that cannot be checked in this session; a break in
   something others use; an open product choice; a data migration, or a security or permissions change, that
   the request does not expressly order. Ask, or upgrade with that question open. Either way the affected
   work waits: upgrading does not authorize the edit, and a later warning is too late. A general request to
   plan and run is no answer; one that names that use or change and says what to do is.
   The others need only the Coordinated plan, and a request to plan and run authorizes its ready tasks: more
   than one session or team, a handoff between people or agents, an uncertain integration, and an expressly
   ordered migration or security change.
   After an answer, stay Focused only if the condition is gone; otherwise upgrade before editing. A condition
   found later stops the affected work the same way; keep work, evidence and history. When in doubt, upgrade.
2. **Prepare.** Read the named spec, source and tests, relevant repository instructions and the existing Lite
   plan, history, resource usage and decisions. Before any write, stop with `migrate first` (forward only:
   `references/guides/migrate.md#forward-only`) if the workspace still holds `log.md`, `log-archive.md` or
   `usage.md`. Honor user > contract > protected tests > implementation. Confirm purpose, non-goals and scope;
   resolve user-owned ambiguity before the affected work. Reuse an authorized gitignore decision; otherwise
   ask once about docs/plans/ and apply it to docs/seeds/. Observe the repository root and create plan.md,
   history.md and resource-usage.md under `docs/plans/<initiative>/`, plus decisions/questions files when
   entries exist. Start plan.md with the exact first line `Gate: Lite`; missing Full artifacts alone never
   identify this route. Resolve every write destination, patch tools and additive tests included, from that
   root and confirm it stays inside the authorized Write scope or workspace before writing. Use the minimal
   bodies below directly; history.tmpl.md and resource-usage.tmpl.md are not prerequisites.
3. **Make ready.** Fill the plan body with verified file:line grounding, allowed writes, stable requirements,
   cases and runnable checks (or a named review rubric). Specify inputs, outputs, errors and invariants; exact
   bytes/order/paths/exits only when required. Map each requirement to a case/check. Derive valid adversarial
   cases from the domain, separately from invalid inputs: serializers round-trip delimiters, quotes, CR/LF and
   Unicode through the consumer. Expected results come from the contract, never the implementation. Before
   editing, record intended supported producer/consumer runtimes and available validation environments; no
   declared range means observed coverage only. Unavailable required coverage stays unverified/blocked. Select
   the test type and evidence destination now: prefer E2E through the real consumer as the sole new test,
   require it for a feasible complex flow, and name the replay artifact. If a required failure needs
   isolation, record why E2E cannot cover it and all identified applicable failure modes with expected
   outcomes before implementing.
4. **Run when authorized.** When no step 1 condition holds, explicit PLAN+RUN consent suffices and persists across status questions; a PLAN-only request stops Ready. Record sufficient supplied anchors without reconfirming them. Ask only for a step 1 owner answer or a material product choice; delegated technical choices proceed.
   Verify current inputs, dependencies, environment and protected fingerprints before editing. Change only
   declared source and authorized artifacts. Test-first is the default for non-trivial executable work;
   existing red tests suffice. Never add a unit test after implementing the behavior it covers; a necessary
   isolated test follows its recorded failure-mode inventory and precedes implementation. Add coverage in new
   files when original tests are byte-protected. Preserve unrelated edits and exact specified bytes,
   delimiters and final newline included. Apply self-documenting code, Clean Code + SOLID: no explanatory
   inline comments (one is a finding to fix by clarifying the code), doc-comments on public surfaces only, the
   why in commits/docs. Review smells, redundancy, SOLID and naming. A changed contract needs a prior
   superseding decision; changed inputs invalidate only dependent checks.
5. **Validate once per revision.** Use direct test commands or a checked script containing the complete
   compound validation. Every required assertion must propagate failure through a checked subprocess or
   explicit failure exit; `set -u`, `pipefail` or a final PASS alone is insufficient. Capture exact
   argv/script, cwd, observed runtime, input hashes before/after, output, child exit/timeout/signal and
   produced hashes. Before running the check, choose an accessible durable export destination or the capture
   script (`references/guides/evidence-capture.md`); either works, but raw evidence must be delivered.
   Generated receipts are evidence indexes: link them instead of retyping commands, output, clocks or hashes.
   Every E2E run produces a replayable artifact with its exact command or saved script, accessible fixtures,
   expected and observed results, runtime/environment, raw child result and hashes; a complete existing
   capture plus stable inputs may serve without duplication. Replay on a disposable copy or fresh destination,
   preserving the original raw record and fixtures. One check may cover target, surrounding, affected
   integration and final deliverable obligations if its actual coverage does. Reuse a sufficient successful
   check; add no equivalent auxiliary assertions and no closure rerun without changed inputs or coverage.
   Deliverable acceptance still checks applicable packaging/rebuild and consumers. Validators use disposable
   copies and never repair real outputs. Required review stays required; self-observation is not independent
   review. Unavailable isolation is unavailable evidence. An output PASS cannot override failure, and counts
   need no extra regex wrapper.
6. **Recover or close.** Consume retained failed observations on resume; diagnose from their command, output
   and relevant input fingerprints before another check. Repeat the failed acceptance check only after a
   recorded relevant input or environment change, or justified permitted operational recovery below. Narrower
   diagnostics remain allowed; diagnosis alone does not justify repetition. First validation is not a
   correction cycle. The budget is three failed implementation correction-validation cycles, shared across
   actors/resumptions: the number informs and never stops by itself. Beyond it, correct again only with no
   stall and a product result whose failing checks shrank
   (`references/guides/run.md#correction-and-round-budgets`); two identical no-progress observations stop.
   Spend, campaign, experiment-round and capability-escalation limits still stop at their number. Journal each
   failed correction before another. Contract, validator, environment or unknown causes stop the affected
   slice with expected/observed, reproducer, evidence and remaining budget; never silently replan or upgrade
   model. Preserve failed and stale observations. One operational recovery may address a workspace-local
   temporary path, interrupted local capture, or restart of an already-configured foreground tool after
   confirmed writer shutdown. Diagnose first and retry once per unchanged cause/command/input/environment
   signature, recording this separate allowance in the same journal; task/actor renaming cannot reset it. A
   failed retry blocks the affected action. On a correction-budget or no-progress stop, use the RUN recovery
   recommendation (`references/guides/run.md#correction-recovery`); it recommends next steps without resuming
   the stopped work. On stalled product verification, use its Stalled verification section
   (`references/guides/run.md#stalled-verification`). No new install, credentials, restricted access or
   changed expectation is authorized. Before declaring complete, open each required evidence reference,
   confirm its actual result and final input/artifact revisions, and match it to the requirement it proves. A
   generic tool-transcript label without an accessible export is missing evidence. Failed, stale or missing
   required evidence, review or runtime coverage blocks the affected obligation and prevents overall
   completion. Optional coverage and unknown telemetry do not. Set plan state, closure history and final
   response from that decision: complete only when every required obligation passes; otherwise this evaluated
   closure is blocked, with completed portions and the missing check named. An interrupted run remains
   observe-incomplete until its outcome is observed. Record the role outcome separately in resource usage; do
   not describe a blocked implementation as successful completion.
   Make one closure write, then check the records once: from the project root run
   `python3 -I <skill>/scripts/lint.py <initiative>`; fix only what it reports. If you fix something, run it
   once more; otherwise do not repeat it. Then respond. After closure, start no template lint, receipt recopying or housekeeping without a new change
   or failure.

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

Discovery includes Rounds and stops after the declared consecutive rounds converge against all prior
findings. An experiment includes Metric, Threshold and Rounds, plus an attempt journal of
proposal/result/keep-or-rollback; exhaustion blocks, never auto-accepts. Omit inapplicable fields rather than
creating empty sections.

## history.md body

<a id="log"></a>
# History

Append one short kickoff entry (observed date/session, scope, decisions, next action) and one closure entry
(outcome, changed surfaces, requirement-to-receipt links, unresolved coverage, next action): a summary index,
never reconstructed raw evidence. Historical entries stay byte-preserved; corrections are append-only. No Full
report/board/Task files.

## resource-usage.md body

<a id="usage"></a>
# Resource usage

Schema: tackle-observability/2

| Run ID | Event | Task | Role | Harness | Tier | Model | Effort | At | Outcome | Attempts | Rework | Verification | Source |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|

Append start(running) before substantive role work, then finish(success|failed|blocked|aborted) at role close
or observe-incomplete(incomplete) when an interruption is observed: exactly one start and at most one terminal
event. Use a stable unique Run ID and the same Task/Role. New ledgers contain this v2 table only. Unknown
fields are n/a, never guessed. Tier is the observed model binding (fast/standard/frontier), not Lite/Full; an
unavailable binding is n/a.
Attempts is `n/a` unless you link a failed correction, an authorized escalation or an observed absence. It counts failed implementation
correction-validation cycles (step 6), shared across actors/resumptions: initial validation, dispatches and
repeated tests do not count. One
task-authorized declared capability escalation counts once, including on first validation. Each link is a
task-matched event, by relative path/anchor or stable event ID: put `history.md#<id>` in Verification, so
Source stays free for the At limitation, and add there `### Event <id>`, `Task ID:` (the Task) and:

- correction: `Fault:`, `Observed:`, `Repair:`, `Check:`, `Result: exit <n>` (nonzero).
- escalation: a short plan records none; upgrade to a Coordinated plan first. There: `Kind:
  declared-capability-escalation`, `Authorization: tasks/<brief>.md` (declaring `Escalation: declared`),
  `Observed:`, `Result:`.
- `0`: `Kind: observed-absence`, `Run ID:`, `Observed:`. Zero only when you observed that none happened,
  never for missing history.

A count label or existing path alone does not establish the event. Preserve distinct cycles across roles and
do not count a duplicated ID. Rework uses a separately defined observed rework counter, otherwise n/a; neither
counter resets on resume. Verification/Source link the existing receipt and outcome; don't transcribe its
metadata here. At is a clock in the form `YYYY-MM-DDTHH:MM:SS[.fff](Z|±HH:MM)`; minute-only and
space-separated clocks are unmeasured.
**A validation end is not a role end.** An executor cannot observe its own future process termination: use
At=n/a for that unobserved finish and name this limitation in Source. Only an external observer with the
actual terminal event may supply its timestamp; never borrow the latest test clock. No exact telemetry,
collector or model metadata is required to close a product task; ledger recording stays informative. A
successful test alone does not establish product completion.
Where the harness exposes native usage telemetry, attempt the optional literal
`codex-native-usage.md` (`references/guides/codex-native-usage.md`) script (one example) at start and after an externally
observed close. Receipt rules: `references/guides/usage-observability.md#optional-sidecar`.
