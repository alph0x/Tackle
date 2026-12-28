# RUN — depth for the [RUN card](run-card.md)

<a id="authorization-and-preflight"></a>
<a id="state-transitions"></a>
The card holds the single execution protocol for a Full task; the self-contained Lite procedure in
`../lite-plan.tmpl.md` implements the same obligations for bounded work. Each section below is depth
on demand, from the card's Depth list.

<a id="evidence-and-recovery"></a>
<a id="verification-records-and-recovery"></a>
## Verification record fields

Every target, correction, integration or global validation is an observation. Record the actual
UTC start and end (or timeout), literal command, cwd, tool and runtime, executor/actor and context,
input/code/config/dependency/contract revisions, stdout, stderr, exit code or signal, timeout, and
artifact paths and hashes. The preflight records the protocol and contract revisions, relevant
fingerprints, declared Write scope, executor binding and the current tree. Store one immutable raw
check record per actual validation, referencing shared immutable objects where available; the local
report may summarize it but cannot replace it. A generic transcript label without an accessible
export is missing evidence.

A printed PASS is not evidence when a child process, wrapper, generated artifact or package failed.
Check a real child return code, timeout and signal independently of wrapper output: a validation
command's own process result is authoritative, and a helper printing PASS while its child failed is a
failed observation. `set -u`, `pipefail` or a final PASS alone does not propagate a required
assertion's failure; use checked subprocesses or explicit failure exits for each required condition.
A final PASS is optional unless the consumer requires it, and comes only after all relevant children
succeed.
Deficient briefs, inputs or capture instructions are preparation defects. Classify missing or
incomplete required records and fully captured child failures by their observed cause, preserving
existing accounting. A missing, incomplete or failed required child record cannot be replaced by a
wrapper PASS or the remaining fraction, and does not supply acceptance.

The task package names the absolute repository, checkout, workspace, records root and cwd for each
command. Run from the declared cwd and keep verification records at their declared root. A task
that requires all children to pass records each actual child result; a percentage or wrapper PASS
does not replace a missing record or a failed child. Where read coverage is required, record which fixture
paths the actual Python, awk or child-process consumer opened and the observed output and effects.
Text keywords alone do not establish that a consumer read the input.

## Capture

Choose an accessible evidence destination before the check, so a missing export is handled at
capture time. Capture with the harness's complete exported event or direct stdout/stderr capture.
An export must stay independently accessible after handoff; otherwise save the raw command result
locally. Never type a shortened command, paraphrased output or later clock reading into a file
labelled raw. Record unavailable metadata as `n/a`, not midnight, zero or an inferred model/effort.
Fingerprint the actual source/tests/config/inputs before the check and confirm they still match
afterward; hash produced artifacts afterward. If they change, keep the old result as historical and
revalidate only affected obligations. A pre-edit test hash does not identify post-edit coverage.
Exact-byte edits and checks preserve the specified delimiter and final newline, never normalizing
either away. Disposable directories may be created and removed after the observation, with
pre-existing sentinels preserved.

For Full, use [execution checks](full-checks.md) when the harness lacks complete capture or
canonical lint automation; the smaller `evidence-capture.md` example serves the other routes.
Establish effective write confinement before the first PLAN write/check and keep it in RUN, recording
its observed capability apart from instructions. Prepare the obligation/evidence index once,
snapshot the executed scripts and selected input membership, and close with affected checks. One
captured command may discharge target, surrounding and integration obligations when its observed
coverage includes them all; index that observation instead of rerunning unchanged checks to
populate headings.

Where the harness has native usage capture, use it at role start and again after the role's terminal
event is externally observed, keeping its receipt and exact thread ID with the Run ID
([codex-native-usage.md](codex-native-usage.md) is one example). Use configured model/effort only when
the matching native turn records them; a requested CLI launch binding is labeled requested. Save
native token observations at their session scope; an exact terminal clock goes in the role's
`resource-usage.md` finish row only with a reviewed Run ID/turn map. If the environment or trace is
unavailable, record `n/a` and continue. Missing telemetry does not block execution and must not be
reconstructed.

<a id="tier-dispatch-and-escalation-limits"></a>
## Tier dispatch and escalation limits

A compiled Tier is a requested capability. Preflight resolves it against the workspace model map and
dispatches at the bound model. Dispatch only a role-to-model binding that the owner confirmed. A review
role dispatches at the tier the team table gives it, never by default at the coordinator's model. An
unconfirmed binding leaves the task `Waiting on owner`. An unbindable Tier records `unsupported` and the
model actually used, never an invented binding.

A brief that has declared `Escalation` permits one capability-classified correction, once per task: at the
model map's next tier, with effort unchanged from the brief. The owner confirms the escalated model before
that dispatch. The correction is never applied to an unbound tier,
or to a next tier whose bound model id matches the model actually used for the failed attempt — both stop
the task with evidence and return to the planner or owner instead, never skipping to a further tier — never
past that one escalation, and never above the topmost tier (`frontier` has none). It is never available to
an evaluation control arm, which dispatches no command. The correction spends exactly one task-pool cycle,
always, including on the task's first validation. The failed role's finish row records `Attempts` +1; the
retried role starts its own Run ID with its own start/finish pair, plus one `history.md` line.

<a id="failure-classification-and-correction"></a>
## Failure classification and escalation packet

Optional: [consented JEV](system-one.md#integration). A workspace with a signal and no recorded answer gets
the [Judgement Layer check](intake-and-gate.md#system-one-check) when RUN starts.

Consume retained failed observations before another check, including on resume. Diagnose from their
command, output and relevant input fingerprints; never repeat an unchanged failed check to
rediscover its result. Recheck only after a recorded relevant input or environment change, or an
actually justified permitted operational recovery below. Narrower diagnostic inspection stays
allowed; diagnosis alone does not justify repeating acceptance.

The escalation packet names the exact requirement/clause and revision, expected versus observed
result, reproducer and raw-evidence pointer, affected consumers, attempts/cycles used and
remaining, and the smallest unresolved decision. It is a decision aid; it never silently
replans, broadens scope, upgrades model or effort, dispatches a frontier role, or makes up a missing
requirement. Generic escalation records its trigger, minimal scope, budget and observed outcome.
For stalled verification, the packet also names the latest direct product observation with its environment, and the eligible independent work.

<a id="correction-recovery"></a>
### Recovery recommendation

When a correction budget or no-progress stop blocks work, keep the affected work stopped and give an
actionable recommendation. Compare resolved and remaining guarantees, actual failure signatures and
unexecuted checks. Recommend the smallest justified bounded extension only when retained observations narrow a concrete
remaining correction; fewer static findings alone do not establish convergence. Name the pool, spent
count, prior and proposed total ceilings, exact correction scope and stop condition. Preserve the
no-progress signatures, list remaining verification, and state known or unknown incremental cost and
entitlement. An extension preserves spent cycles and the two-identical-no-progress stop; only an
explicitly approved relevant remedy or re-ground can resolve that stop, never an unchanged retry.
When a declared corridor's budget is spent, report any run of three or more consecutive HOLDs whose
findings narrowed as convergence evidence for the owner's choice; inside the corridor such a run is not a
reason to pause.

A capability change is a separate recommendation. Require a demonstrated capability limit after the
brief is strengthened; missing requirements, validator contradictions, permissions and environment
failures are not capability gaps. Follow the existing Escalation declaration and [tier limits](#tier-dispatch-and-escalation-limits):
one next bound tier, unchanged effort, one declared cycle, and an owner-confirmed binding. If the
declaration is missing, recommend that amendment as part of the path; obtain its authorization
before any escalated dispatch.
Never skip tiers, exceed the frontier, dispatch a control arm, reset spent cycles or add allowance
because the executor changes. Keep provider, harness and model details in the local binding; portable
recommendations describe capabilities.

More cycles and a capability change are independent owner decisions. Reuse explicit authorization
within its scope; otherwise identify the missing owner decision and wait. Do not change a binding,
ceiling or cost authorization automatically. This policy grants no extra allowance for an exhausted
task. Recommend stopping when no bounded correction is supported;
present only options that fit the observed failure and remaining checks.

<a id="stalled-verification"></a>
### Stalled verification

Verification is stalled when two or more repairs since the latest direct product observation changed only checks, probes, harnesses, verifiers or records.
A direct product observation is the product's result on its acceptance check or in production; fixture, synthetic and probe results are diagnostic only.
Without one, count repairs from the task's start.
At a recovery decision, a repaired check, probe, harness, verifier or record counts as restored capability, never as product progress.
A recovery decision is a failed correction, a spent budget or round cap, a resumed task, or a proposed successor.
A proposed successor brings a new task id, verifier or harness revision, phase, budget or environment.
At each recovery decision on stalled verification, answer four questions from retained records, once in the attempt journal, before acting:

1. What is the latest direct product observation, with its record, environment and result?
2. What did each later repair establish: an explanation eliminated, a capability restored, or an uncertainty left?
3. Which outcomes could the next action observe, at least two, and which decision follows each?
4. What proceeds now, including eligible independent work?

Then choose one action:

- **Continue** when the next action is authorized, inside any corridor, and its outcomes lead to different decisions; state the expected observation and stop condition first.
- **Change** the observation or strategy when the next action cannot separate the open explanations; a new diagnostic observation never counts as acceptance.
- **Pause** the affected task with its last product verdict, and continue independent work as [Actionable blocker recovery](communication.md#actionable-blocker-recovery) says.
- **Escalate** one material owner decision, such as a permission, spend or acceptance change, with its incremental effect; keep spent cycles and existing approvals.

More cycles qualify only under the recovery recommendation above.
Writing the answers is not a cycle and adds no field or report.
When a direct product observation follows each repair, verification is converging and this section adds nothing.

<a id="correction-and-round-budgets"></a>
### Correction and round budgets

The correction budget and the verification round cap inform; neither stops work by its number alone.
The correction budget is three failed correction-validation cycles per task by default, or an owner-approved ceiling.
Reaching either number is a recovery decision, as Stalled verification above defines it.
Beyond the budget, a further correction needs two observations: no stall, and a product result whose failing checks shrank since the previous one.
Without both, stop; the recovery recommendation above applies.
Failing checks shrank when they are a strict subset of the previous result's on the same acceptance check, compared at one granularity. The granularity is checks, or assertions within one check.
Past the round cap, another verification round runs only as verify.md states.
Two identical no-progress observations still stop the task at once, whatever the count.
Paid spend, behavioral campaigns, experiment rounds, capability escalation, the unowned-integration pool and a corridor's total budget stay limits that stop at their number.

## Operational recovery

A permitted operational recovery is separate from implementation correction: once per unchanged
failure signature (cause, command, relevant inputs and environment), inspect the failed process and
records, then correct a workspace-local temporary-path issue, interrupted local capture, or restart an
already-configured foreground tool after confirming prior writers stopped. One retry may establish
recovery; if it fails, block that action with both records. A relevant external change may justify a
new diagnosis; a new actor/task name never resets this allowance. Record recovery kind, action,
result and spent allowance in the same journal. No global install, credentials, restricted access,
protected expectation change or invented requirement is authorized. All other operational causes
stay blocked pending the concrete needed capability or decision.

Before repeating an interrupted command or completion update, inspect the tree, process results,
task-board/report revisions, checkpoint and raw records to determine whether it occurred. If
occurrence is incomplete or unknown, record `observe-incomplete` and preserve the history before
choosing a safe continuation. Never duplicate an irreversible action merely because a session ended
without a terminal message. Interrupted between record/report/board writes, reconcile all three
against actual outcomes before repairing the incomplete update. A completed side effect is not
repeated merely to fill a missing terminal row; unchecked work stays Interrupted or Checking.

<a id="correction-lineage-consistency-recipe"></a>
## Correction lineage

Task IDs survive renaming. On split, merge or supersession, record ancestor IDs and unresolved
failure IDs in the existing attempt journal. Each failed cycle has one stable event ID; descendants
addressing the same failure reference the same spent pool, and a merge takes the union of event IDs.
A split never grants a fresh allowance for unresolved old work. A new unrelated responsibility
receives its own pool only with its distinct requirement/acceptance and no inherited failure.
Preserve no-progress observations and the two-cycle unowned integration pool; attribution transfers a
cycle once. Reassignment, translation or reopening cannot erase spent work. Validate lineage before
another correction. Never invent a narrower cap, reset the count under a new actor, or count a
repeated observation as a new distinct cycle.
A successor for the same acceptance criterion, whatever its id, revision, phase, budget or environment, starts its recovery decisions from the latest direct product observation.
It also carries that observation's environment and every repair made since.

A dependency artifact failure is first recorded as a preflight/dependency cause; if it is an unowned
integration fault, its cycle consumes the initiative's unowned-integration pool. When attribution
identifies an owner, transfer the cycles already spent exactly once to that owner's Task; the
initiative pool and Task counter both retain the spent count, which survives resume.

The spent count comes from the task-linked failed correction-validation records, whoever or whichever session wrote them; the State snapshot only projects it. A resume never assumes zero; zero requires records showing no failure: when the records disagree or are missing, it makes no further attempt until the count is reconciled from them, and blocks and reports the discrepancy if it cannot be.

Each failed implementation correction appends an attempt-journal entry, naming the observed failure,
correction, validation command, result and cycle count, before another attempt, and re-reads the earlier
entries. A correction changing a contract or acceptance requires the authorized superseding decision
first, then re-grounding and revalidation. Each attempt-journal line takes the form `correction cycle N of 3: <failure> → <correction>; <validation command>: <result>`.
The three-cycle budget is the default; new records use `N of M` after an explicitly approved extension, N may pass M past the budget,
while historical `N of 3` entries remain exact. When two failed correction-validation cycles name the same check after two different corrections and their evidence differs, take these steps before the next correction. Write the shared premise in one journal line, as one sentence that names what both corrections assumed. Then verify it against an observation or drop it, in that same line: `premise: <sentence>; verified by <observation>` or `premise: <sentence>; dropped by <observation>`. The observation is a command with its result, or a file line you read after writing the premise. A premise that an observation refutes is dropped, never kept as verified. If the corrections share no premise, write `premise: none shared; <what each correction assumed>` and continue. The premise line is not a cycle: it never extends the budget and never carries a cycle counter. Two validations with identical evidence still stop as no-progress, with no premise line.

When tasks are reshaped, use stable failure IDs and cycle-event IDs in the existing journal. A cycle
pool follows unresolved work; several descendant tasks can reference the same pool. Merging distinct
pools retains each allowance separately; their sum is informative and does not exhaust an unrelated
pool. A combined failed correction has one event ID and names each affected pool once in `pool_ids`.
Stop corrections involving a spent unowned-integration pool, or a task pool past its budget without the two observations of Correction and round budgets; separate unrelated work may continue. Use the optional
pure check in [correction_lineage.py](../../scripts/correction_lineage.py) when composing a split/merge;
its pool limits are parameters, 3 for a task pool and 2 for the unowned integration pool. Running or
importing that check needs the owner's explicit authorization ([script consent](../../scripts/README.md#consent)); prefer an
equivalent harness capability. Import it from `<skill>/scripts/correction_lineage.py`; it has no command line.
`correction_usage(events, pool_ids, limits=None)` returns `spent`, per-pool counts, `remaining` and `exhausted`;
`transfer_lineage(previous, descendants, unresolved, failure_pools)` returns each descendant's pools; both
raise `ValueError` on an invalid, conflicting, lost or invented history. Callers
validate failure attribution against the original records; arbitrary IDs cannot manufacture a fresh
budget. Successful corrections, observations and dispatches are not failed-cycle events.
The optional keyword-only `approved_limits` mapping supplies explicit total ceilings for selected pools;
each value must be an exact integer above that pool's default or legacy limit. Callers bind every supplied
ceiling to an owner decision for the same pool. The helper checks arithmetic only and never infers approval
from events; omitting it preserves the default task limit of three and unowned-integration limit of two.

<a id="independence-and-evidence-grades"></a>
<a id="verification-method-and-independence"></a>
## Independence and historical grades

Mechanical execution, focused semantic review and adversarial audit are separate capabilities. The
same agent may observe a deterministic command: real command evidence with its actual provenance,
while its own review stays self-review, not independent. Use an independent session or human fallback
only when the risk or obligation requires semantic independence; record the actual actor, profile,
context and isolation. If the required isolation is
unavailable, mark that evidence obligation unavailable/blocked and do not claim independent E1. A
renamed role or a fresh label is not proof of independence. Routine Run has no universal
frontier checker or majority vote; its only routine independent reviews are the three [adversary
checkpoints](#adversary-checkpoints). A vote cannot erase a confirmed correctness failure. Freeze the
source and protected expectations at the review boundary.

The Task state is distinct from evidence grades and from the board's current execution status.
New evidence also records provenance and independence dimensions.
E1 is command-verified evidence from an actually independent checker; E2 is a named semantic review
gate when no honest command exists; E0 is explicitly unverifiable; E3 is an assertion. Grades are
derived from the evidence, never self-declared, and E2 is not numerically ordered against E3. Missing
capability is not zero evidence.

<a id="adversary-checkpoints"></a>
### Adversary checkpoints

Run calls an independent adversarial review at three moments:

- `lock`: before a contract clause or task brief locks; a brief locks when its task first enters
  `Ready to run` and after each change.
- `repeat-failure`: on a repeated same-signature failure. The no-progress stop applies first;
  the review, before any further correction, judges whether it removes or hides the cause.
- `complete`: before a task is Complete.

The reviewer is a fresh session that authored none of the work and sees only the artifacts under review.
It writes a verdict, recording model, session, inputs and shared model family; a
non-independent one is reported and never counts. With no independent reviewer, the task stops
`Waiting on owner`, not `Ready to run` or Complete, unless an owner decision waives it.

Coordinator sends findings, acceptance clause, evidence and closing check to the bound executor; [await its patch](#correction-writer-custody-on-demand), then independently re-review. Send scope, dependency or decision doubts to the coordinator to resolve against recorded authority.

Each review leaves one report line:
`**Adversary**: <moment> · <verdict path> · <reviewer model and session> · <independence>`.
Paths are workspace-relative; a waiver cites `decisions.md#D-<n>` and reads `waived`. A review spends no
correction cycle. Tasks completed before adopting 9.1 are outside the [check](../../scripts/adversary_checkpoints.py), an
import with no command line: `adversary_findings(tasks, paths)` returns one finding per problem, naming its task.

<a id="integration-global-acceptance-and-close"></a>
<a id="integration-deliverable-acceptance-and-close"></a>
## Integration and deliverable acceptance

After a Task's target and related regression checks pass, integrate its scoped change and recheck the
merged tree. Reuse evidence only while every relevant source, contract, configuration, dependency,
input, selector membership, runtime, protocol revision and relevant freshness window matches. A
changed contract, dependency output, configuration, input, or relevant source fingerprint invalidates
only the dependent checks; re-ground and revalidate them before continuing. An unknown dependency, or one whose state is unverified, is treated as changed, the conservative choice, since selective invalidation needs a confirmed match. Selective invalidation
preserves unaffected history and invalidates the changed consumers and crossing artifacts. The integration check must include semantic consumers that a Write scope-only
intersection cannot see.

Review placement never waives merged-tree or crossing-artifact checks. When no task integrates shared
paths, name and independently check the integration review's unique release-base ledger and unit
accounting, claim boundaries and outstanding-obligation discharge in the release's independent completion
review. Every independent brief lock and review remains; shared-path integrations keep their integration
review.

At serialization or unit boundaries, global checks include applicable valid adversarial inputs from
the declared domain and the actual consumer parser/round trip; nominal sample output alone does not
prove preservation of arbitrary allowed strings or numeric values. Before implementation, record
required supported producer/consumer targets and available validation environments in the contract,
then the actual producer and consumer runtimes and the claimed supported range. A pass on one
runtime does not establish compatibility with another. An unverified required target blocks the Task
or global obligation that owns it; an outstanding mandatory global obligation prevents initiative
completion. Optional targets remain unverified without blocking the authorized narrower scope.
Independent unaffected work may proceed. A cross-runtime discrepancy keeps both observations and
their environments visible. An obligation that outlives its task is recorded when it is created
as an `O-NN` row of the board's obligations table, and it prevents initiative completion while it
is `Open`, unless the owner withdrew it. Before an initiative is declared closed, and at every cold resume, list every `Open` obligation in the table and every id on a Complete task's `**Remains**:` receipt; a board without a table is read through every Complete task's receipt. Before declaring it closed, also open every Complete task's brief and report and every record a report cites, verification records included, and read them, with the history (`history-archive.md` included), decisions and questions, as prose for any owner request or follow-up not yet done; record each as an `Open` obligation and raise it with the owner before closing. A missing table or `**Remains**:` line never shows that nothing remains.

Deliverable acceptance then checks the final integrated flows, every required global obligation,
final artifacts, packaging, source/install boundary, reproducibility, and the complete acceptance
command where applicable. It must catch a producer/consumer unit mismatch such as cents rendered by a
producer while a consumer expects dollars, even if every local unit suite is green. Missing package
files, child failures, stale inputs, protected-test weakening, isolation gaps, and unavailable
environment capabilities remain failed or unverifiable observations.
All tasks passing is insufficient to close an initiative. For compound global checks, save the
complete script before execution and include it in input fingerprints; a label describing an inline
assertion cannot replace its code in the handoff.
At closure, when the workspace has a map delta, offer to fold its `done` changes into the base, as the
[architecture map guide](architecture-map.md#closure-fold) states, and fold only on the owner's yes.

### Coordinator record reading

Read verification records by their facts (exit, counts, hashes, named lines), not whole streams. Prefer a pinned generator script over hand patches for artifacts that later tasks consume.

<a id="close-lint"></a>
### Close lint

After a task's board, history and usage writes, run the workspace lint; fix or report findings before the close is reported.

## Release gating

An initiative a release names in scope stays subject to this global acceptance obligation until the
evidence passes. A board with no in-progress rows, or with all Tasks complete, cannot infer release
acceptance; the release sweep consumes the named workspace's existing global-acceptance evidence
rather than creating a second status source.

For release work, the Coordinator records the explicit workspace scope before running the sweep;
unknown scope blocks the tag pending clarification. The release-gating set is the deduplicated union
of active and selected workspaces: selection never exempts another active workspace from its
mandatory lint and acceptance check gates. Selected workspaces also require current deliverable
acceptance regardless of board status. Historical closed and parked workspaces that are neither
active nor selected stay non-gating; warn-severity lint rows keep their severity.

## Run record

At task close, record the role's observed finish clock as `finishAt` and its Run ID. If either is
unavailable, use n/a with reason; validation end cannot substitute for `finishAt`, and
requested model settings or estimates are not observed finish data. Keep role completion separate
from validation results and product status.

Before choosing the terminal state, the Coordinator opens every required evidence reference, checks
its actual result and relevant final revisions, and matches it to the obligation it proves. Missing,
stale or failed required verification-records/review/coverage blocks its owning scope; summaries
cannot repair it. Board, report and final response must express that same scope and outcome. Role
completion is separate: a reviewer may successfully report a blocked product, but a blocked
implementation is not successful product completion. Unknown telemetry and optional coverage stay
non-gating.

On complete, the Coordinator records the final report, raw evidence pointers, immutable revisions,
attempt and rework counts, and the board status. On blocked, it records the same evidence and the
failure packet; blocked, skipped, completed, and unverifiable outcomes remain distinct. A completion
update records the last fully recorded event and intended task state. A projection never overrides
counters, permissions or actual results. Lifecycle rows and attempts serialize and resume from the
workspace; missing end data stays `n/a`.

RUN runs a Coordinated workspace only on a `tackle-workspace/5` board, and a Focused one only on `history.md`
and `resource-usage.md`; it refuses any other with `migrate first` ([forward only](migrate.md#forward-only)).

A closure report or local Run report is evidence, not permission to erase prior history. Once
deliverable acceptance and its review/sign-off obligations pass, write the closure records, check only
fields and obligations those writes affect, and respond. Never restart whole-plan lint, guide
traversal or housekeeping after product acceptance without a relevant change, new failure, or
explicit release/audit request. Reuse unchanged PLAN readiness checks; this does not skip initial PLAN
lint, required product/review checks, or the separately requested release sweep.

The local report contains, in order: authorization and preflight; implementation and target
observation; surrounding and integration observations; correction journal and any failure packet;
deliverable acceptance; independent semantic review when required; final status and unresolved risk,
closed by the receipt. Each observation links to its immutable raw record. Raw records are
append-never/overwrite-never artifacts named with a unique Run, Task, validation ordinal and observed
timestamp. Record unknown telemetry as `n/a`; never infer duration, tokens, cost, actor,
independence or success.

Before RUN writes a receipt or a blocker report, it runs the [controlled-writing](controlled-writing.md)
check on the text and fixes each finding or records the owner's acceptance.

The receipt ends with one `**Remains**:` line, on its own line outside any code fence: `none`, or the
`O-NN` ids the task leaves `Open`, comma-separated. Each id is also a row of the board's obligations
table and is named in the newest State snapshot; lint row 17 reads this line. A report ends like this:

```text
Final status: Complete. Next owner: the coordinator.
**Remains**: O-02
```

At closure, the Coordinator records the brief's sha256 in the report, on its own line outside any code fence, right before the final status line:

```text
**Brief sha256**: <64 lowercase hex digits of the brief file's bytes>
```

The Coordinator also appends one line, `Brief sha256 T-NN: <the same hash>`, to that task's close entry in `history.md`, outside any code fence. History only grows, so the first such line is the protected baseline: never add a second one. To repair a wrong first value, set the report's `**Brief sha256**` line to that value, then record an erratum decision and an erratum line with the true hash.

A brief whose task is Complete, Skipped or Unverifiable is a closed record. No agent edits it, fix agents included, until an erratum is recorded. An erratum is an active decision that authorizes the edit. After each authorized edit, the Coordinator appends one line to the report:

```text
**Brief erratum**: D-xx · sha256 <64 lowercase hex digits after the edit>
```

Lint row 14 compares the brief with the last erratum's hash, or with the `**Brief sha256**` value when there is none, and compares that value with the first history line of the task. It prints `rewritten brief hash` when the report's baseline differs from that history line or is missing, and then uses the history line as the expected hash. It requires the hash line only in a workspace stamped 10.2.0 or later, and a closure without a history line stays silent.

When a plan view exists for the workspace, rebuild it after each board status change and each role start or finish, as the [plan view guide](plan-view.md#rebuild) states; an open view reloads itself.

## Correction writer custody (on demand)

Before any implementation edit, the coordinator runs the brief's declared applicable local acceptance check against the existing task implementation whenever the check is available, safe and already authorized, even if the correction looks obvious. If a reliable recorded result already matches the acceptance check, unchanged revision and verification-affecting inputs and runtime, consume it instead of rerunning it merely to rediscover the result; a start-input receipt is not acceptance evidence. Preserve the checked revision and raw result. If it fails and independent review applies, send that unchanged revision and failure evidence to the reviewer for diagnosis before correction. Forward the reviewer's implementation finding to the actual executor with the acceptance clause, observed evidence and closing check. Scope, dependency and decision doubts go to the coordinator; other failure classes follow their existing routes. An unavailable, unsafe, blocked or unreliable check is not a failure verdict or passing proof: classify and route the obstacle under the existing procedure without granting access or waiving required acceptance. Ordinary initial implementation continues under its assignment; an owner-recorded review waiver retains its existing boundary. This conditional diagnosis precedes repair and does not add a routine artifact checkpoint.

For an independent review's implementation finding, the coordinator sends the finding, acceptance clause, evidence and closing check to the task's executor and waits for its return. A general RUN authorization or write scope does not assign the current session as writer. If this session did not receive the writer assignment, dispatch the executor using the available authorized role capability; do not perform its correction. A compiled role binding remains subject to its owner-confirmation requirement; do not invent a binding.

If the executor is read-only, a named alternate writer already authorized by the owner for this task may apply its returned patch. If no authorized writer can perform it, stop affected work, continue independently authorized work and ask the owner for the missing authorization or capability. Do not invent a role, assignment, actor or return.

Match the observed patch author to the assigned writer and the returned revision to the artifact being re-reviewed. Unknown authorship, unknown revision or mismatch leaves required proof pending and prevents Complete. Independently review the returned revision unless a recorded owner decision waives that review; a review waiver does not invent writer evidence or waive other required proof.

An explicitly authorized Codex app-server route can perform this handoff in an existing isolated environment; see [Codex RUN](codex-run.md).

<a id="claim-and-close"></a>
## Claim and close

Run these from `<root>`, the folder that holds `docs/plans`, with absolute paths. They need [script consent](../../scripts/README.md#consent).

```sh
python3 -I <skill>/scripts/binding.py bind --checkout <root> --session <claim-id> --workspace <root>/docs/plans/<slug> --task <task> --role executor --ttl-seconds 86400
python3 -I <skill>/scripts/closure_check.py --task <task> <slug>
python3 -I <skill>/scripts/binding.py release --checkout <root> --session <claim-id>
```

**Claim.** `<claim-id>` is new and unique for each claim, such as a random UUID; never the Run ID, which repeats. The coordinator claims, and notes the id in its start row's `Source`. Every claim uses the role `executor`, so two sessions collide. The claim lasts one day: repeat the command with the same id before then to renew it. A resumed run takes the id from its start row. `bind` exits:

- 0: claimed.
- 5: another live session holds this plan's task. Do not claim it.
- 6 with `task-closed` or `task-missing`: re-read the board.
- 6 with any other error, or a failure to run: claim by hand and say so.
- 2: the command is wrong; fix it.

An expired claim never blocks. `release` exits 0; run it when the task closes or you stop working on it, including Blocked or Waiting on owner. A dispatched role works under its coordinator's claim and makes none.

**Close.** First finish the report, with its receipt and brief hash; copy any obligation it leaves `Open` to the board and State snapshot; remove the task's scratch. Then run the check, before the board marks the task Complete. With a test results file, add `--results <results.json>` and `--changed <paths>`. It exits:

- 0: ready. With the note `no-results`, confirm the test results in the task's records.
- 1: refused. Each `refused` line names what is missing; the task stays open until it is fixed.
- 2: the command or board is wrong; fix it.
- Any failure to run, or exit 1 without a `refused` line: check by hand and say so.

Without script consent, do both by hand and say so. To claim, read `<root>/.tackle/bindings/`: an unexpired record for this plan, task and role under another id, with the task open and its brief unchanged, holds the task. To close, confirm the report's receipt and brief hash, the test results, lint rows 14 and 17 and that no recorded scratch of the task remains.

<a id="disk-footprint"></a>
## Disk footprint

Tackle deletes scratch as it goes: each scratch path is recorded when it is created, with its owning task and role, its lifetime (role, task or plan) and what it keeps (nothing, evidence, or output a named command regenerates).
Scratch includes worktrees, clones, mutation and registry temporaries, rehearsal targets and measurement copies; the record lives in the workspace's `scratch-record/`, which ignores itself.
Delete scratch only from that record, never by elimination from a shared root; a path the record does not hold is refused, and removal never follows a link, crosses into another filesystem, or reads or enters a reserved tree, which stays in place as counted residue.
Before a recorded path goes, every file the workspace cites from it is copied into the workspace, or the record names the command that regenerates it; a removal that would lose cited evidence is refused.
Each role removes its role scratch when it finishes, and the task's role and task scratch goes at task close; the [closure check](../../scripts/closure_check.py) refuses Complete while the record shows any of it on disk.
Before a long run, such as a full registry or a mutation run, check free space against the floor its brief states, and stop before the run starts when free space is below it.
At initiative close, remove the plan's scratch, report its footprint, and offer the owner reversible compression of each archived workspace's verification records; compress only on the owner's yes and only when an extracted copy equals the archive catalog's inventory, and keep the texts and the catalog readable.
Deleting archived evidence instead follows the [record lifecycle](record-lifecycle.md) retirement under an authorized policy.

[`footprint.py`](../../scripts/footprint.py) applies these rules with the commands `record`, `capture`, `remove`, `close`, `check`, `space`, `footprint`, `compress` and `expand`; each prints one JSON value and exits 0 when done, 1 when scratch is left behind, 2 on a usage error, 3 below the floor, 4 when refused and 5 when the path is recorded for another owner.
It runs under [script consent](../../scripts/README.md#consent); without consent, apply the same rules with the harness or the project's tools, or leave the scratch in place and report it.

`compress` and `expand` refuse with exit code 4 when safety checks fail, and `next` in the output says how to go on without losing anything. Follow it, or give the owner the step that needs them. `changed` names the files involved. Read-only folders are compressed and get their modes back on `expand`; `records-not-writable` means that a folder belongs to another user. Refusals include `unsupported-file` for irregular filesystem objects, including an irregular container or note; links stored inside records are data, not permission to access outside files. When only the archive or only its note exists, both refuse: `archive-cleanup-required` or `records-restored` when the records are whole, `note-required` or `archive-required` when they are not. Compression can refuse `archive-link`, `already-compressed`, `stale-archive`, `records-not-writable`, or `round-trip-mismatch`; expansion can refuse `archive-link`, `not-compressed`, `stale-note`, `records-not-writable`, `archive-changed`, `archive-incomplete`, `archive-member-unexpected`, `restore-conflict`, `round-trip-mismatch`, or `restore-mismatch`. For `restore-conflict`, preserve the verified archive, inventory, and unrecognized data; the owner must resolve conflicts without automatically deleting or overwriting unknowns, then expand using the same ID. For `partial-exists`, do not automatically delete preexisting temporary data; the owner should investigate and preserve it before retrying. Permission failures may report `permission-denied` or `restore-required` with `recovery=expand`. Other I/O failures may report `archive-io-error`, `archive-cleanup-required`, `restore-required` with `recovery=expand`, or `records-restored` with `note-cleanup-required`. If a note write was interrupted and archive cleanup is required, preserve the originals and inspect the verified orphan before retrying; do not remove it without explicit authority. If records have been restored and note cleanup is required, address the note cleanup rather than attempting to restore the records again. With the owner’s consent, when restoration is required, recover using the same repository and ID, for example `python skills/tackle/scripts/footprint.py expand --repo <repo> --id <id>`. Do not escalate permissions or link outside files to work around a refusal.
