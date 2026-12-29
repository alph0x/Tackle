<a id="step-6--decompose-into-loop-runnable-points-and-delivery-obligations"></a>
# Decompose and lint — depth for the [PLAN card](plan-card.md)

The card's steps 5 and 6 link here for the decomposition and lint procedure in full.

- Skeleton board first: T-0N / What / Depends-on / Write scope / acceptance check. Preserve existing P IDs in archival records; migrate the current workspace to T IDs before running it.
- Then compile sufficient task briefs for the selected readiness scope.
- Cut for parallelism by crossing artifacts, interfaces and configuration consumers; a disjoint
  `Write scope` alone never establishes semantic independence. Name every produced/consumed artifact
  and relevant invalidation edge. For each consumer name the required artifact and revision, how
  to check availability, and the pass condition. An artifact-only start input belongs under
  `Consumes`; it does not make its producer Complete. Put hard Complete gates under `Depends on`
  and in the board. Keep those gates where integrity, dependency proof or integration requires
  full acceptance. Do not downgrade an existing gate without a superseding owner decision.
- Scope a change to a count, literal or row set by searching the value and its consumers across the
  repository (tests, guards and phrasing variants that bind it), not chosen phrases in chosen directories.
- Decompose to the fewest tasks, each with a qualifying reason to stay separate (the [PLAN
  card](plan-card.md)'s step 5 names the five); each separate task's briefing names its own.
- One task = smallest coherent vertical slice with ONE runnable acceptance check; keep the slice
  vertically complete when splitting would hide a shared invariant.

Decomposition also assigns global delivery obligations no single Task can prove, such as integrated
packaging, final source inventory, reproducibility and release-scope checks: keep them in the plan-level
acceptance, each one with an owner, check and evidence slot. An unowned obligation blocks handoff even when
every Task id is present.

<a id="loop-archetypes-type-discovery--type-experiment"></a>
## Loop reference plans (Type: discovery / Type: experiment)

**Loop-worthiness test first** — a loop task earns its cost only when ALL four hold; otherwise decompose as a standard task:
1. **The task repeats** (or recurs within the initiative) — a one-shot job is one good standard task.
2. **Verification is automated** — a command fails the work without a human in the room.
3. **The budget absorbs the waste** — loops retry and re-read; materialize a finite `Rounds:` cap, choosing the documented default when appropriate.
4. **The agent has real tools** — it can run the thing it changes and see what breaks.

When worthy, pick the reference plan:
- **Discovery** (`Type: discovery`) — unknown-size search: bug sweeps, audits. Acceptance check = convergence (K consecutive dry rounds, K=2 default; `Rounds:` budget default 5). The task names its dedupe key, and dedupe runs against everything seen, not just confirmed findings.
- **Experiment** (`Type: experiment`) — metric optimization. Acceptance check = `Metric:` reaching `Threshold:` via keep/rollback rounds (`Rounds:` default 5). The task names its metric command, and its Write scope excludes the metric/evaluator files (the evaluator is untouchable).
- **Both**: budget exhaustion ⇒ ⏸ blocked + escalation packet, never a fake pass; findings that outgrow the task become new tasks or seeds.

# Step 6.5 — Lint the wired plan

Mechanical first: the agent runs every row of `guides/lint-spec.md` with [`scripts/lint.py`](../../scripts/lint.py) from the repo root, computes the **agent-computed summary** from the observed row results, and reports `lint: N/M checks passed`. Wiring, grounding, statuses, citations, log order, seals and collisions are all decided there, not re-judged here.

Then judge — the checks no command can decide:
- Contract churn guard (contract sections changed → citing tasks reconciled).
- Quality dimensions derived into acceptance checks.
- Reversibility gate: a task whose Write scope flags a production path carries a documented rollback or
  coexistence check; require a flag default-off and no-op proof only when the product contract calls for a flag;
  no flagged path ⇒ section omitted, not left empty. Every task keeps the six common verification fields; only a task whose write scope holds a shipped path adds the rollout section.
- Deferral & questions sound.
- Q-guard (an active task may not depend on an unresolved material product decision or required
  missing information in `Q-xx`; optional questions and delegated technical choices do not block it).
- Depth artifacts coherent.

# Step 6.6 — Right-size the plan

After lint, confirm the merge-back pass begun at decomposition, collapsing further if the wired plan is
still over-decomposed. A task with no qualifying reason folds into its parent as a checklist item or
acceptance criterion; the template's `Why separate` column names the surviving reason, or `—` for a
single-task plan.

- If a task's `Write scope` is a subset of another's and their acceptance checks run together, merge them.
- Re-apply the **risk precedence** from `intake-and-gate.md` before right-sizing: the plan stays
  **Full**, even when Tasks merge into a small count, while any
  [risk condition](intake-and-gate.md#risk-precedence) holds (more than one session or team, a handoff,
  a breaking change, an affected use that cannot be checked in this session, stored-data migration,
  security or permissions, an uncertain integration or an open product decision). The number of modules
  does not decide. Only an actually removed condition permits re-sizing; an owner's answer that leaves it in
  place does not.
- If no Full trigger applies, a one-session, one-product-file correction first checks the bounded
  **None** route; otherwise prefer **Lite** for a small coherent slice and drop Full ceremony.
- If the initiative has ≤4 Tasks and no multi-track uncertainty, default to Lite only after the
  risk check and unless the user explicitly asked for Full.

Right-size before final readiness. A merge or collapse after any provisional readiness observation
invalidates the affected coverage rows, Task cases, dependencies, fixtures and
clause/code/config/dependency/input fingerprints: recompile the affected contracts and rerun readiness
validation before handoff; a stale pre-merge Ready result cannot authorize RUN.

## Step 6.75 — Integrated readiness validation

After right-sizing, PLAN invokes the shared validation contract in `verify.md` in preparation mode: all
structural checks, then one bounded semantic counterexample review over the final coverage matrix, Task
cases, dependencies and global obligations. The review asks which wrong implementation would pass the stated
checks and adds a fixture or observation for each gap; a keyword or count match is never semantic proof.

Set a selected prepared task **Ready to run** only when all of these are true:

- every selected criterion has its required behavior, observable, task case, task check and verification-record slot, and every task has a criterion; all later criteria retain Draft owners, outcomes/interfaces and a named future check obligation; unjustified scope is resolved or removed and is listed under scope drift only as a
  blocking finding;
- interfaces and dependency crossings are coherent, including configuration consumers. Readiness
  cites passing current evidence for each start input, not file existence or producer status alone.
  RUN preflight checks that it still applies; stale or incompatible evidence holds its consumers;
- every WHEN/THEN scenario names its Check: a command with its pass condition, or a named rubric and reviewer role; `TBD`, a cross-reference or prose is not a Check;
- positive and negative validator/contract-boundary fixtures pass with checked native results
  and exits, plus exact counts only where the contract requires them, and call each validator with
  the acceptance script's exact argv (revision names such as an annotated tag, the tree under test, a
  head changed after validation), never a convenient equivalent;
- every brief command, extracted by its label and not by position, and every worked example has run as written against the brief's own rule, with a record; a command that needs state only available after RUN is recorded as a fixture observation; the standing gates its write scope triggers, such as the unit-disposition gate for a manifest-tracked file, have run on a scratch application of the edit;
- the relevant clause, code, configuration, dependency, and input fingerprints are recorded;
- no material contradiction or unowned global obligation remains.

PLAN also runs the [controlled-writing](controlled-writing.md) check over `plan.md`, the briefs and
`design-contract.md`; a finding blocks Ready until the text is fixed or the owner accepts it.

Before Ready, when tasks touch shared guards (registries, budgets, ledgers, committed-text admission),
apply placeholder or plausible outputs of those tasks to a disposable copy of the repository and run
the project's full regression suite (its test registry where one exists); every failing consumer gets
an owner task or a recorded expected-red decision. This rehearsal is readiness evidence on a throwaway
copy, not source execution of the plan.

Preparation records readiness evidence; it does not run source execution or claim product PASS. Handoff
carries the final Ready fingerprints and validated Task contracts. RUN alone may execute source after
explicit execution intent.

## Preparation horizon

The compiled brief carries the absolute repository and checkout, workspace, records root and each
command's cwd. Keep source and evidence locations explicit so a later executor does not infer them
from its shell. The approach separates preparation mechanics from named reviewer judgment. If a
requirement counts several child checks, state the denominator and whether every child must pass;
five of six is not acceptance when six are mandatory. Collect consumer reads from actual Python,
awk or child-process observations rather than searching for keywords.

When a task needs a prepared operation, put its bounded worked example in
`design-and-contract.md#prepared-operation-example`. The task brief carries the per-job revision,
paths, before/after hashes, anchor count, operation identity, child check and recovery rules. It does
not install a general runner or move the procedure onto the always-read RUN path.

Long initiatives may use optional milestones in the existing plan/team structures. Keep the full objective, requirement map, dependencies, pending decisions and deliverable acceptance visible. Prepare current work and critical upcoming interfaces; leave distant work Draft until its inputs settle. Refinement preserves stable task IDs or explicit split/merge/supersession lineage and spent correction cycles. A milestone is not another universal checkpoint. Small work keeps its existing simple path. Readiness records explicitly name the selected tasks; “ready” never describes deferred work. Prior scoped PLAN+RUN permission continues when the next milestone becomes ready.

Fix internal detail, such as exact type, case or command names beyond the symbol ledger, only in next-wave briefs. [Milestone readiness](verify.md#milestone-readiness) defines the next wave and the interface depth of later briefs.

Resolve an uncertain capability or interface with one bounded, authorized probe when its result changes implementation, and compile that fact into the consumer. Routine edits need no research task.

An owner instruction can ask PLAN to prepare later tasks beyond the next wave. Examples are full briefs, prototypes or real-part rehearsals. Before that preparation, PLAN asks the owner, with the estimated cost and the horizon alternative. PLAN then follows the answer. A probe names the decision that it unlocks. It records an observed fact, not a repaired patch. A probe is not a correction-validation cycle. It stops at an answer or at an inconclusive result. An inconclusive implementation question becomes a RUN step of the consuming task, or a discovery task.

## Full execution preparation

Before Ready, choose the bounded capture and closure path in [execution checks](full-checks.md): actual
write boundary, complete input selectors, saved scripts, canonical lint observations and one obligation
index. RUN reuses these prepared artifacts while their dependencies stay valid; this preparation neither
claims product validation nor replaces the semantic readiness gate.

Current Step 6.5 structural observations satisfy the same checks in Step 6.75; verify their revisions and membership instead of executing them twice. Missing or invalidated observations must be obtained before Ready, and the semantic readiness review stays required.

## Optional task consistency script

For a nontrivial graph, and with the owner's explicit authorization, an existing planner may import the
standard-library [task consistency script](../../scripts/decompose_check.py) from `<skill>/scripts/` (put that
folder first on `sys.path`; it has no command line) and pass its compiled task data to
`prepare_tasks(requirements, tasks, selected, available, fingerprints, delivery)`, which returns `states`,
`findings`, `owners`, `revision` and the constants `execution_authorized` and `product_pass`, both false;
`task_fields(text)` reads one brief's fields. An equivalent harness check is preferred. It checks identities, full scope ownership, selected readiness and
producer/consumer compatibility. It does not infer product requirements, evaluate semantic
correctness, execute tasks or replace reference verification. `available` contains observed
producer artifacts, not planned promises; each entry has its observed interface and revision.
The caller records fingerprints of the actual named inputs before using the result. `contract`,
`source`, `configuration`, `dependencies` and `runtime` are nonempty textual hashes/revisions or
explicit not-applicable reasons. `selectors` is a nonempty list/map describing selector membership;
an explicitly optional selector may have an empty match list. Empty top-level metadata is missing. No installed tool or additional file is required for small work; import or run
the script only with the owner's explicit authorization for this use ([script consent](../../scripts/README.md#consent)).

The script's structural pass is one preparation observation. `semantic_review` and `boundary_fixtures`
name results whose actual accessible records the coordinator must inspect; a caller setting those strings
establishes neither. An omitted behavior hidden behind a requirement ID still fails the required semantic
counterexample review.

<a id="model-and-tier-proposal-compile-time"></a>
## Model and tier proposal (compile time)

At the step above that compiles sufficient task briefs, read the workspace `AGENTS.md` model map
once per initiative — confirm it at intake, then reconfirm on a deviation, on any other model change and on an
escalation — and observe the host's model names, tier capabilities, model-binding and effort-binding
controls, telemetry, and the source of those observations before proposing roles. Mark availability
`supported`, `unsupported` or `unknown`; map generic tiers only to actual available models. An unavailable
exact request needs a concrete viable alternative with its consequences or an explicit unavailability
report; never invent a vendor equivalent. Per task, propose a **Tier** (`fast`/`standard`/`frontier`) and
**Effort** for the Executor. When observed binding supports it, default the Executor to the cheapest
bindable tier at low effort: the cheapest suitable supported tier mapped to an actually available model.
If model-binding support is `unknown` or `unsupported`, never claim this default bindable; report the
limitation and offer an observed viable alternative with its consequences or an explicit unavailability.
Planning always runs on a more capable tier than the Executor's whenever more than one suitable tier
binds; a one-tier harness records its limitation. These are role proposals, not claims that a host binding
occurred. Keep portable schema Effort tokens apart from actual host controls; unexposed telemetry stays
`n/a`. A deviation from the routine default, of Tier or Effort, needs a reason in that task's `**Tier reason**`,
confirmed by the owner like any other material decision ([communication.md](communication.md)); the routine
default needs no confirmation beyond the once-per-initiative role-to-model table.

Before lock, the coordinator probes each declared role capability in the role's own sandbox, and a phase that needs a missing one moves to the coordinator.

Each subagent role targets the cheapest available model that fits its tier in the team table.
Before the first dispatch, show the owner the concrete role-to-model table for every subagent role and get
an explicit confirmation. A run intent is not a model confirmation. Any later model change for a role, an
escalation included, needs a new confirmation before that dispatch. Without that confirmation, the affected
task waits on the owner.

When a task looks too hard for the cheapest bindable tier, strengthen its brief before any Tier
deviation. Add the missing context, split the work into smaller steps, and give exact commands with
their expected results. The planner, on a more capable tier, writes the brief so that the Executor makes
no design decision. A brief that leaves one to the Executor is not ready. When an Executor cannot finish,
the planner strengthens the brief first; an escalation is the exception. A Tier deviation is the last
resort, and its `**Tier reason**` says why a stronger brief is not enough. For lock or completion review, recommend one tier above the Executor. Use the
observed owner-confirmed binding, and record any limitation. Independence depends on separate
authorship and session, not model rank. An audit runs at the Auditor's tier in the team table.
