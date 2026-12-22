# RUN card

RUN starts only after explicit execution intent, including a scoped PLAN+RUN request. [Record and reuse the active RUN order](communication.md#decide-whether-input-is-needed). For `fast`, use `run-card-compact.md`, a shorter form of this card.

1. **Read.** Read `task-board.md`; record sha256; stop with `migrate first` before any write unless it
   declares `Schema: tackle-workspace/5` ([forward only](migrate.md#forward-only)). Active RUN: checkpoints never pause work. On results/resume, act now; stop only affected actions. None eligible? Prepare authorized Drafts.
2. **Pick.** Named task: fast path. Otherwise choose first `Ready to run` board row with
   Complete dependencies and write scope intersects no In progress, Checking, Interrupted or
   `Waiting on owner` row. Record task-local stops; Pick within scope. If none, stop picking, not active RUN.
   Ask or act: proceed on sufficient intent, and ask the owner only for what you may not decide or provide;
   the [table](communication.md#decide-whether-input-is-needed) explains each case. The
   `Waiting on owner` row of [State transitions](#state-transitions) lists those triggers.
3. **Claim.** Re-read board; reconcile changed hashes without overwrite. This run’s Checking: preflight; independent verdict before edits absent recorded owner waiver. Otherwise set In progress; append
   the start row with Run ID. Skip another run's claim without retry.
4. **Preflight.** Check the pinned procedure, which never changes silently; the brief, decision and
   contract revisions; the hard dependencies and verified start inputs; environment; write scope; and compiled Tier’s owner-confirmed [model-map binding](run.md#tier-dispatch-and-escalation-limits); an
   unconfirmed binding leaves the task `Waiting on owner`. Check its `ready:` citation. Stale inputs return to Draft or Blocked.
   If the task requires write confinement, apply [the boundary check](full-checks.md#establish-the-boundary-first) before its first task-scope write; a failed launcher does not replace executor/channel evaluation.
   In a multi-repository workspace, also check that the task's repository path exists and is a git repository, and record its revision; a missing repository blocks only its tasks.
5. **Intent, then work.** Write the INTENT line before any mutation, then work only inside the write
   scope. Protected expectations change only by a prior superseding decision; preserve protected tests byte-for-byte; use new files for coverage. Existing task implementation? Before edits use matching result; otherwise run safe, authorized brief acceptance, even if obvious. Failure: preserve revision pending independent diagnosis or recorded waiver. Before correcting findings, verify this session’s writer assignment; otherwise dispatch.
6. **Check.** Run PLAN-selected task and regression checks (`testing.md`), then affected integration checks on the merged tree, with raw records.
   Before running or importing a script to make a record, get the owner's explicit authorization.
   Without it, use a harness capability or the project's tools, or report the record unavailable.
   A task is Complete only after they pass.
   Every required assertion propagates failure. Use contract expectations and equivalents independently of candidate output; preserve real inputs and outputs.
7. **Correct within budget.**
   - Classify each failure: implementation; missing or ambiguous requirement; incomplete output;
     required edge case; dependency or integration; contradictory spec; validator; environment;
     capability; or undetermined.
   - Send reviewer’s implementation finding, acceptance clause, evidence, closing check to executor; verify authorship before independent re-review.
   - A capability failure declared in the brief is corrected only once, one tier up, after the owner confirms the model ([limits](run.md#tier-dispatch-and-escalation-limits)).
   - **Task pool.**
     - Three failed correction-validation cycles per task are the default budget, or an owner-approved ceiling. Past it, correct only while verification is not stalled and each new direct product observation narrows the failing checks.
     - Count cycles in one pool, shared across the executor, reviewer, checker, interruptions, resumptions and sessions.
     - The first validation of an implementation fault is not a cycle.
     - A successful correction resets no counter.
   - **Unowned integration.** One pool of two cycles per initiative, shared by all unowned integration
     faults.
   - Ask or act: with sufficient intent, act; ask only for what you may not decide or provide, as the
     [table](communication.md#decide-whether-input-is-needed) shows. Owner triggers sit in the
     `Waiting on owner` row of [State transitions](#state-transitions).
   - **Corridor.**
     - A declared `**Corridor**:` budget is the task pool across all roles.
     - Correct and revalidate an in-corridor defect without asking.
     - Ask only when work widens effects or risk (other files, public code, permissions, publication, acceptance, total budget, larger verification).
     - A review without a verdict in its reserved time stays `incomplete`, never PASS or HOLD.
   - **No progress.**
     - Two identical no-progress observations stop the task immediately, even with fewer than three cycles spent.
     - Identical means the same signature: command, failure class, failing assertion and normalized output, with timestamps, paths and durations removed.
     - A repaired check, probe, harness or record restores capability, not product progress; at recovery decisions, see run.md Stalled verification.
   - **Premise.** After two failed cycles on one check under different corrections, write their shared premise in one journal line. Verify or drop it before the next correction; the line is not a cycle.
   - **Other causes:**
     - Produce an escalation packet.
     - The task becomes Blocked, or `Waiting on owner` when the owner must act.
8. **Close.**
   - Require a separate [independent verdict](run.md#adversary-checkpoints) accepting the final revision before Complete absent a recorded owner waiver.
   - Coordinator chooses next action; pending required proof cannot support Complete.
   - End the report with a receipt covering completion, `**Remains**:`, and next-step ownership.
   - Set a Complete task's `map-delta.json` changes to `done` before any view rebuild.
   - [Update the board](run.md#close-lint) with hash-before-write.
   - Append one history line.
   - Append the usage row.
   - Rebuild an existing plan view.
   - Return to Pick within the authorized scope.
   - When no task remains, deliverable acceptance precedes initiative completion.
   - Before closing the initiative:
     - Read every Complete task's brief, report and cited records as prose.
     - An unmet owner request is an `Open` obligation raised with the owner.
     - For map or requirements delta, also offer the owner its fold (`architecture-map.md` or `requirements-base.md`, Closure fold).
   - Capture the role's observed finish clock as `finishAt`; include Run ID, or `n/a` with reason for unavailable fields.
   - Never substitute validation end.
   - At role finish, coordinator records finish/usage rows, exact harness-exposed tokens per Run ID. Otherwise it holds empty metrics and provenance `n/a: <reason>`.
   - An executor cannot observe its own tokens.
   - Remove role and task scratch only from its scratch record, never by elimination from a shared root; see run.md Disk footprint.
   - **Self-check before the report says done:**
     - Task checks passed.
     - Task, unowned and no-progress pools stay within their limits.
     - A receipt closes the report.
     - `map-delta.json` changes read `done`.
     - Board, history line and usage row are written.
     - Existing plan view rebuilt.
     - `finishAt` recorded for each role.
     - Recorded role and task scratch is removed.

## State transitions

Entry state: previous. Blank: no charge; no transition resets spent
cycles.

| From | To | Trigger | Budget effect |
|---|---|---|---|
| Draft | Ready to run | Current readiness passes | |
| Ready to run | In progress | Claimed | |
| In progress | Checking | Checks start | |
| Checking | In progress | Implementation fault | One cycle; none for the first validation |
| Checking | In progress | Declared capability escalation (once per task) | One cycle, always |
| Checking | Complete | Every mandatory task obligation passed | |
| Ready to run, In progress | Draft | Stale input | |
| In progress, Checking | Blocked | Budget stop, no progress, failed dependency or another stop | |
| In progress, Checking | Interrupted | Stopped before a terminal record | |
| Interrupted | Entry state | `observe-incomplete` reconciled before any effect repeats | |
| Checking | Unverifiable | Required check cannot run | None; affected work blocked |
| Unverifiable | Checking | Capability available | |
| Blocked | Draft, In progress | Recorded decision or fix removes the cause; Draft if the brief changed | |
| Draft, Ready to run, In progress, Checking | Waiting on owner | Needs the owner's product decision, authorization, spending approval, credential or prerequisite the agent may not provide | None; an unchanged wait is no new no-progress observation |
| Waiting on owner | Entry state | Owner acts | |
| Draft, Ready to run, Blocked, Unverifiable, Waiting on owner | Skipped | Owner withdraws the work; never a completion | |
| Skipped | Draft | Owner reinstates the work | |
| Complete | In progress | Authorized reopening | Keeps spent cycles |


## Depth (on demand)

[Record fields](run.md#verification-record-fields), [capture](run.md#capture),
[failure/recovery packet](run.md#failure-classification-and-escalation-packet), [recovery](run.md#operational-recovery),
[lineage](run.md#correction-lineage) and [script](../../scripts/correction_lineage.py),
[independence](run.md#independence-and-historical-grades), [correction](run.md#correction-writer-custody-on-demand),
[acceptance](run.md#integration-and-deliverable-acceptance), [release gating](run.md#release-gating),
[run record](run.md#run-record), [testing](testing.md), [limits](run.md#tier-dispatch-and-escalation-limits),
[waiting-on-owner citation](status.md#queries), [resume](status.md#cold-resume-read-order).

[Disk footprint](run.md#disk-footprint).
