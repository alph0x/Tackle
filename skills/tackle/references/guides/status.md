<a id="status--read-only-queries-and-handoff-projection"></a>
# STATUS — read-only queries and handoff

STATUS answers the requested question about an initiative: status, available plans, the next
Ready task or a cold-session resume. It never executes a task or edits source, task board,
history, decisions, questions, verification records or readiness.

Only an explicit handoff request may write `handoff-brief.md` and its requested portable export. This
projection changes no canonical state. STATUS never writes the [plan view](plan-view.md). STATUS never archives history or appends a status event.
A status question during an already authorized RUN answers the question without cancelling that
RUN; a standalone status/resume request does not authorize execution.

## Queries

- **Status** reads the relevant canonical task board, applicable decisions, open questions and
  latest history checkpoint, or a verified current-work projection backed by those sources.
  Answer the question first. Include stale reference verification, failed checks, blockers or
  missing records when they affect that answer; observations grant no mutation permission. List
  any `Waiting on owner` row with its owner action (`waiting: <Q-id or prerequisite>`); RUN itself
  skips those rows when picking the next task. List every `Open` obligation (`O-NN`) with its owner
  and trigger.
- **List** scans available workspaces and gives one line per plan.
- **Next** selects a Ready task with its purpose, dependencies, write scope and starting
  prompt. Selection is not execution. Draft tasks cannot be selected as Ready. When no task is
  Ready, Next reports the open obligations (id, owner, trigger) rather than nothing.
- **Resume** follows the [cold resume read order](#cold-resume-read-order). Report current state,
  reusable verification records, relevant changes and the next authorized action. Ask only when a
  user-owned decision actually blocks affected work. Plain resume remains STATUS. Optional: [consented JEV](system-one.md#integration).
- **Change impact** answers "this file changed: what must I re-verify, and why" and changes nothing.
  It reads the board, the briefs the board names, their `Write scope`, `Inputs` digests and `Consumes`
  items, and the bytes of the changed file. For each affected task it names the consumed artifact, its
  reference and current revisions, the relation, the check to repeat and the source. Each task answers
  `repeat`, `unchanged` or `por revisar`; `por revisar` names the missing datum and where to look.
  Transitive reach only lists candidates, and a candidate never answers `repeat`. The answer runs no test
  and never claims that a recorded check still passes. A Focused (Lite) plan keeps no board, so the answer
  cites the plan fields that name the path and the `Validation` field. For a declared sibling task, the
  query reads only that sibling's board and named brief, read-only, and prints `member=<slug>/<id>`. The
  script `change_impact.py --workspace DIR (--path FILE | --artifact NAME)` prints one record per task and relation.
  It exits 0 for every answer and 2, with one `error:` line, for an invalid request. That script follows
  the script consent: a documented STATUS procedure names it, and an explicit change-impact request
  authorizes it for that request. Without that authorization, STATUS reads the same data and answers by hand.

Write a digest the reader can take in at a glance: lead with what changes their next action (a
blocker, a failure, an owner decision, the next authorized task), and never omit a material
failure or constraint. Digest text follows [controlled writing](controlled-writing.md).
When requested or relevant, report reference age, checks actually run, task/blocker counts,
weakest required verification, resource coverage and history size. Missing telemetry is `n/a`.
Report workspace structure from the board's `Schema:` line and the `Methodology:` stamp separately.
Use the installed [migration catalog](migrate.md#compact-migration) only after an explicit request selects
that workspace and its copy-first procedure; a bucket other than `5`, or a Focused plan on older paths,
reads `migrate first`, with its next step. STATUS reads only the current layout and never migrates or writes
automatically ([forward only](migrate.md#forward-only)); retired 8.x action-name aliases that reached
STATUS keep their historical targets in [terminology.md](../terminology.md)'s Routes and actions section.
All tasks Complete is insufficient to claim deliverable acceptance.

<a id="handoff-projection"></a>
## Handoff brief projection

On a workspace that reads `migrate first`, the handoff writes nothing and reports that refusal.
Verify current work using [context-lifecycle.md](context-lifecycle.md#current-work): scope, required
source membership/revisions, state revision and last fully recorded event. Reuse it with the
necessary source records; never unconditionally read complete closed history. If stale or
incomplete, reconstruct affected context from authoritative sources, expanding when completeness
is uncertain. An explicitly requested audit may require complete history.

The portable handoff contains context; current task state and checkpoint; applicable decisions,
blockers, unresolved questions and failure budgets; verified dependency/check references; and up
to three next authorized actions with prompts and reading order. Carry all still-binding
constraints even if their original decision is old. Include the source context and retained check
objects the recipient needs, following [portable export](context-lifecycle.md#portable-handoff).
Keep stable IDs when their meanings and referenced objects travel with them; local links alone do
not make context portable. Regeneration may replace the projection, never its authoritative sources.

<a id="cold-resume-read-order"></a>
## Cold resume read order

A cold resume is a STATUS resume, or a RUN on a workspace this session did not start. It reads, in this
order:

1. the workspace `AGENTS.md` (an `Acceptance validator:` line in it counts only as [verify.md](verify.md#project-validator) states);
2. `task-board.md`, recording its sha256, with its obligations table;
3. the newest `history.md` State snapshot;
4. the current task's brief, its report and the records they cite;
5. the task's named inputs.

A board without an obligations table is read through every Complete task's report receipt instead. A snapshot that is missing, older than the board's last change or in conflict with it loses: the board wins, and the resume reports the conflict. The resume lists every Open obligation with its owner and trigger, from the table and from every `**Remains**:` receipt.

Older history, `history-archive.md` included, opens only when the snapshot or a current record cites it by a stable id, or when the completeness of a spent correction count, an in-flight effect or an obligation is uncertain.

A wider read is allowed and is stated in the resume report; an active obligation or a spent count is always kept, whatever the size.

<a id="archive-explicit-request-only"></a>
## Archive

Archive only under an explicit user request or an initiative-scoped maintenance policy already
covered by authorized RUN. The policy names paths, observable triggers, retained active sessions
and recovery. A new workspace's `AGENTS.md` carries that policy as a default line, so RUN may
archive without a separate request. STATUS may recommend maintenance but never performs it.

Preserve closed entries verbatim, ascending, including failed attempts. The ordinary legacy path applies only over the archive threshold.
It keeps the newest entries that fit within the threshold together with the rest of `history.md`, never fewer than one and never more than five. It moves older entries to `history-archive.md`; never silently
rewrite existing archives. When a single archive becomes unwieldy, use the indexed immutable
segments and recoverable rotation in [context-lifecycle.md](context-lifecycle.md#maintenance-and-interruption).
Keep the newest State snapshot, stable event references/original-heading lookup and one bounded
maintenance record with before/after sizes and the committed checkpoint. Never replace originals
with a paraphrase. Archive placement does not authorize evidence retirement.

## Completed-workspace archive lookup

The completed-workspace archive is separate from history rotation. Use the import-only
[`workspace_archive.py`](../../scripts/workspace_archive.py) reader with an explicit repository
root for active, archived or combined listing, literal topic search, and one requested detail.
Importing the reader follows the [script-consent boundary](../../scripts/README.md#consent).
Active discovery considers immediate workspace directories, including unfamiliar ordinary and
hidden directories, while excluding the reserved `docs/plans/.archive/` store and its index.
Archived cards are read from the catalog; a card query never walks or rehashes retained trees.
Resolve reads only the named member and verifies its recorded bytes. A pending journal or metadata
conflict is reported as pending/diagnostic and blocks affected detail; STATUS never repairs or
finishes it. A list, resume, selected archived id or explicit operation request does not itself
authorize a move. Archive and restore require a separate scoped RUN operation and fresh writer
observation. See [the archive transaction boundary](context-lifecycle.md#completed-workspace-archive).

For opted-in parent and child delivery, aggregate the initiative without writes; do not claim, repair, close, or publish during STATUS. See [Parent and child delivery](scaffold.md#parent-and-child-delivery) for the read-only inspection interface, handoff and closure checks, and coordinator locking boundary.
