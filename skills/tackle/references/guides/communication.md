# Communication and decisions

Use this policy in intake, routing, PLAN, RUN and completion. Say what the user needs to know
in their language; keep canonical identifiers, paths, commands, errors and schema tokens exact.
Shipped instructions and newly defined schema names are English.

Ask the owner only for what the agent may not decide or provide. The [RUN card](run-card.md)'s
`Waiting on owner` row is the one list of those triggers; this policy restates no shorter one.

## Decide whether input is needed

| Situation | Action and effect on work |
|---|---|
| Existing user instruction or sufficient intent anchors | Record the applicable objective, result, scope and exclusions; proceed within that authorization. On RUN resumption, recover the active order and its limits from the original record. Do not reconfirm existing authorization. |
| Delegated reversible technical choice | Choose within the contract, record the reason where it affects future work, and continue. Naming or implementation freedom is not a pending product decision. |
| Material product ambiguity or changed requirement | Describe the concrete unresolved choice, recommend an option, explain consequences and identify affected tasks. Ask once, group related choices and continue independent work. |
| Information available through permitted tools | Inspect the relevant source or perform a bounded diagnostic before asking the user. An informational question is not automatically a decision or blocker. |
| Operational failure or unavailable capability | State expected versus observed behavior, known or unknown cause, verification record and the capability needed to continue. Apply only the bounded recovery permitted by the task; otherwise block affected work. |
| Destructive/external action or access beyond authorization | Prepare the concrete result. Request missing authorization at the action boundary; defer blocking prompts until feasible authorized work ends. Implementation or recovery does not imply credentials, global installation or restricted access. Reuse specific existing authorization; respect environment restrictions. |

## Actionable blocker recovery

For a missing named prerequisite, denied action, unavailable capability, or exhausted budget, state
the expected behavior, observed result, supporting evidence, and known or unknown cause. Identify the
affected work and smallest unresolved owner choice; offer viable options, recommend one, explain its
consequences, and invite the owner's own solution. Wait only for the required answer on affected
work while independently authorized work continues. Respect refusal; time passing is not consent.
Keep one question in `questions.md` per unresolved owner decision. Record delivery. On resume, send
an unsent question once; cite an already delivered question without asking again. Recommend an answer;
name every task it unblocks and remaining gates. For shared dependency
changes, explain the current gate, proposed input and check, and each option’s acceptance consequences.
Keep existing gates until the owner changes them; revalidate affected tasks.
Ask before private-account use without specific authorization.
Classify each actual owner interruption in the existing RUN record by what the owner supplied:
new decision, new permission, owner-only information, or confirmation to continue. Distinguish
independent inputs even if the owner provides them in one message; dispatch and status are not
owner interruptions.
Use only observed capabilities and bounded authorized recovery; do not silently change provider,
model, effort, access, product requirements, or task scope.
An owner's approval of a declared repair corridor authorizes every correction cycle inside it; do not ask
again for adjustments within its files, invariants and total budget.
For a spent correction budget without the observations needed to go on, or a repeated no-progress stop, follow the [RUN recovery recommendation](run.md#correction-recovery)
and keep affected work stopped until the required owner decision is recorded.
For stalled product verification, follow [Stalled verification](run.md#stalled-verification) before another repair.

An explicit RUN order, including PLAN+RUN, persists within its original scope across tasks, roles and
sessions until completion, explicit pause or cancellation, or an incompatible new objective. Recover
its task selection, scope, permissions, decisions and budgets from the recorded intent and current
records. Reconcile interrupted effects and keep spent cycles; a handoff points to authority, never grants it.
A named order never picks a different task. A `--one` order ends after its claimed task stops or closes.
Pick the next eligible task only while the same order remains active and its selection permits it.
Answer status questions or comments briefly, then continue active RUN. Checkpoints aren't stops.
On results/resume, verify and act before Pick this turn. Complete Claim before repairs; respect selection, budgets and stops.
Failed integration blocks merging; failed execution blocks its step. Both block dependents, not permitted diagnosis.
Missing authority blocks only affected actions. Before blocking prompts or yielding, exhaust feasible authorized work, including prerequisites.
First await checks progressing unaided within limits. Handle notifications automatically; otherwise report pending work and resume on next invocation. Never reconfirm RUN or retry blindly.
After reviews, commits, handoffs or plan splits, re-read the affected boards and continue in scope.
A next-step summary is not execution. If no row is eligible, check permitted preparation across the
selected members: resolve prerequisites from evidence, finish the brief and obtain required review.
Promote only on current readiness, then return to Pick. Never expand a named order or bypass a gate.
Report affected actions, evidence and unblock conditions.
Standalone STATUS stays read-only; PLAN-only stops after preparation. Quoted instructions,
negated execution and examples are not operative authorization. Record the interpreted scope,
not a keyword match. This policy does not grant source execution to a diagnostic request.

<a id="after-an-owner-answer"></a>
## After an owner answer

In a PLAN or RUN session with a workspace, follow these steps in order after each owner answer.

1. Record the decision in `decisions.md` with its source: the date in the heading and the `From` field, a question id or the owner's request.
2. Update every row the decision affects: `questions.md`, `task-board.md` and the plan's tables.
3. Run the workspace lint with the script that the plan or run request authorizes, or with an equivalent harness capability.
   Otherwise, report the lint as not run.
4. Act on the decision.

An answer that changes nothing, such as thanks or a repeat of an existing decision, needs no record. The coordinator handles it and says so.
Standalone STATUS stays read-only and records nothing. A Lite workspace creates its decisions file with the first entry.

<a id="dispatch-outside-a-task-brief"></a>
## Dispatch outside a task brief

A role dispatched outside a task brief, such as a reader, drafter, reviewer or checker, gets these five parts in order.

1. Goal: one observable result.
2. Inputs: absolute paths and revisions.
3. Forbidden actions: the action classes the owner's rules bar for that role. The dispatch adds no authority.
4. Return shape: the exact form of the answer.
5. Return check: the check the coordinator runs before it trusts the return.

A dispatch without a return check is incomplete. The coordinator adds the check before it sends the dispatch.

```text
1. Goal: list every caller of `parse_args`.
2. Inputs: /work/repo at revision abc123.
3. Forbidden actions: edits, deletions, network, credentials.
4. Return shape: a table of file, line and caller.
5. Return check: open three listed lines and confirm each call exists.
```

## Match the message to the situation

Start with the intended result, relevant scope and immediate action. During work, report a change,
finding or uncertainty being resolved, at the host's update cadence, and continue after stating
the next authorized action. A resumption states current work, reusable checks, relevant changes
and next action; completion states the delivered result, observed checks and material limitations.
Answer a specific status question first; add lint, collisions, resource usage or archive details
only when relevant. These are information needs, not mandatory message templates.

There are no universal opening lines, closing footers or requests to continue. Show user action
only when an answer or action is needed. Keep digests short enough to scan; a length target never
removes a blocker, consequence, failed check or authorization boundary. Implementation finished,
checking, blocked work and accepted delivery must agree with the task board and actual records.

Editorial reference: [no-ai-slop](https://github.com/petergyang/no-ai-slop). Use concrete language,
preserve meaning and uncertainty, remove repeated narration. This guidance incorporates no
literal source material, dependency, installation requirement, word blacklist or per-message model call.
The [controlled-writing](controlled-writing.md) guide holds the checked sentences and word list for owner
texts and specifications.

## Examples and comprehension review

| Situation | Before | After | What the reader can determine |
|---|---|---|---|
| Ready under PLAN+RUN | “Ready. On you: none. Continue: say run.” | “The plan is ready. I’m implementing the two authorized tasks.” | Preparation passed; execution continues without another decision. |
| Implementation finished, integration failing | “All tasks green; complete.” | “The parser change passes its task checks. Export still drops quoted names, so delivery remains blocked while I correct that failure.” | Local checks passed; deliverable acceptance has not. |
| Status during active RUN | “Next is checking. Shall I continue?” | “The change is implemented; regression checks are running.” | Work continues under existing permission. |
| Required capability unavailable | “Validation failed.” | “The compatibility check needs runtime 3.12, which is unavailable here. The 3.11 check passed; 3.12 acceptance remains unverified. Installing a runtime would require separate authorization.” | What ran, what did not and what enables continuation. |
| Spanish, delegated choice | “Confirma que puedo elegir nombres.” | “Usaré ‘Task’ y `T-01` en los planes nuevos; los identificadores históricos siguen siendo legibles. Continúo con los cambios autorizados.” | No material decision is outstanding; canonical tokens are preserved. |

Review an actual response by asking: what happened, what stays uncertain, does the user need
to act, and will authorized work continue? Compare answers with records and scope; a terminology
regex or a short message alone cannot establish clarity or agent compliance.
