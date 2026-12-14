# History — {{TITLE}}

**Append-only** history, oldest first (newest at the bottom). A session is one coordinator run from its start to its stop. A resume after the coordinator stopped is a new session.
Each session opens one terse entry, `## YYYY-MM-DD · session N · <title>`, where N counts sessions across the whole initiative and never repeats. The entry has **Did / Decisions / Blockers / Next**.
The **newest** entry ends with a **State snapshot**, sufficient to resume without re-reading history, as its last block. Never rewrite old
entries. Each entry carries what a later session needs to resume, preserving material constraints and record references, and leads with the compact block — tasks touched, decisions by D-id, status deltas, verification commands + pass/fail. Reasoning and narrative route to `decisions.md` / `reference-docs/`; the history indexes them, it never re-narrates.
Never log secrets. **The task board `task-board.md` is canonical current state; this file preserves original history.**

**Archive policy** — the legacy ~400-line warning is workspace-overridable in `AGENTS.md`
(`Log archive threshold: N`, lint row 13). An explicit archive request or a recorded policy within authorized
RUN may archive. Over the archive threshold, keep the newest entries that fit within the threshold, never fewer than one and never more than five.
Count the rest of `history.md` with them. Move older entries **verbatim** to `history-archive.md`, or to indexed immutable segments when growth warrants. STATUS never archives. Preserve original order, headings, event
references, failed attempts and budgets; never edit moved entries. Retain the newest State snapshot and record
before/after sizes once. Follow recoverable maintenance (`references/guides/context-lifecycle.md#maintenance-and-interruption`);
archival never permits retiring verification data. Measure read, rewrite and retained bytes separately.
A session entry longer than the entry budget (120 lines, or `History entry budget: N` in `AGENTS.md`) is a lint row 13 warning: keep the entry to its compact block and route narrative to `decisions.md`.

**Verification entries** — every "acceptance check passed/failed" claim carries:

This block is a summary/index, never raw capture: link the exact captured command and complete
stdout/stderr/process result, never reconstructed from prose. One observation serves all covered checks.
Timestamps and model/effort come from actual observations or are `n/a`. Coordinated work uses this template;
Focused work uses its self-contained plan/history/resource-usage procedure; Direct work keeps a check summary
without instantiating it.

````
**Verification record** — `the literal command`
```
trimmed stdout/stderr (≤ 10 lines, keep counts and exit line)
```
cwd: `{{absolute cwd}}` · runtime: `{{tool/runtime or n/a}}`
start: `{{UTC timestamp or n/a}}` · end: `{{UTC timestamp or n/a}}`
exit: `{{exit code}}` · timeout: `{{true/false}}` · signal: `{{signal or n/a}}`
revisions: input/code/config/dependency/contract `{{fingerprints or n/a}}`
raw: `{{immutable raw check record path}}`
````

No verification block ⇒ the claim is an assertion, and the task may not become Complete. Keep one immutable
raw check record per validation; unknown telemetry stays `n/a`. `references/guides/run.md` covers correction
counters, interrupted runs, integration evidence and deliverable acceptance.

---

## {{YYYY-MM-DD}} · session 1 · plan kickoff

### Intake (context gathered)
- Requirement: {{the ask in the user's words / ticket}}
- Docs read: {{links, files}}
- Scope hints / decision owners: {{...}}
- Codebase: {{repo path}}

### Did
- {{...}}

### Decisions
- {{D-0x: one-liner — full entry recorded in `decisions.md`}}

### Blockers / open questions
- {{see `questions.md`: Q-0x, ...}}
<!-- Failed attempts: one journal line per attempt, each with its verification block:
correction cycle N of 3: <failure> → <correction>; <validation command>: <result>
New records after an approved extension use the approved total ceiling (`correction cycle N of M`);
historical entries retain their original `N of 3` wording.
Past the budget without the two observations of `run.md` Correction and round budgets, or on no-progress (two consecutive attempts with identical evidence
output), the task becomes Blocked and the entry carries the escalation packet:
### Escalation — T-NN
- Attempts: N (budget M) · reason: budget | no-progress
- Attempt journal: the per-attempt lines above (with verification blocks, last attempt at minimum)
- Hypothesis: the current best explanation of the failure
- Unblocking question: the smallest question that would unblock → Q-xx (user-owned if applicable)
-->


### Next
- {{...}}

<a id="state-snapshot-keep-current-in-the-newest-entry-only"></a>
### State snapshot (record current state when appending; never edit an older snapshot)
- Task state: {{Ready / In progress / Checking / Complete, with supporting references}}
- In flight: {{active task T-0x, where it stands}}
- Blocked on: {{Q-0x / external}}
- Resume from: {{the one concrete next action}}

- Checkpoint: {{authoritative state revision; last fully recorded event and hash; source membership}}
- Active obligations: {{every `Open` `O-NN` id of the board's obligations table, comma-separated on this one line (`none` when there is none), then applicable old decisions, blockers, failure lineage and spent cycles}}

A resume after a stop opens a new session entry; `### Continuation` only continues the same run (after compaction or a retry). Write changed
events once, with stable references; never append the full plan, task board, repeated reasoning or duplicate
command transcripts. Current-work projections are rebuilt separately.
