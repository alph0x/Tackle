# Intake and gate — procedure and depth for the [PLAN card](plan-card.md)

For a Coordinated or Focused request, the card's steps 1 and 2 read Step 1 and Step 2 below in full, with
the anchored sections those steps link directly. Update boundary, decision ownership and the other sections
are depth, reached from the card's Depth list or a fired trigger (a profile, a reference plan, formal intake
material).

## Update boundary (explicit user control)

Tackle never installs, replaces or deletes a skill. Updating the installed skill is the owner's task, outside
Tackle; planning or execution never initiates it. An update migrates no workspace:
[migration](migrate.md#compact-migration) is a separate explicit request.

# Step 1 — Intake (infer first, then ask)

Read this guide through sizing before creating artifacts or loading further guides. Intake anchors apply to
every gate; logging, scaffolding, compiled Tasks and handoff below apply only to durable Lite/Full
workspaces. None records relevant profile-derived choices in its direct receipt. Do not batch this read with
the Full guide map: select the route first, then read only its complete procedure. Use focused diagnosis to
establish absence or resolve an authorized local path/capability fault.
Check named owner prerequisites in a separate tool call containing only those probes, then wait
for the result. Do not include inventories, other file reads or guide searches in that call.
If a prerequisite is missing, the next action for that scope is the blocker report; otherwise
continue with named inputs, retained records and route selection. Do not prepare or dispatch
dependent discovery before making this decision.
A confirmed missing owner prerequisite takes precedence over route selection. Use the
[actionable blocker recovery](communication.md#actionable-blocker-recovery) policy to report the
expected and observed state with evidence, identify affected work and the smallest owner choice, and
offer viable options with a recommendation and consequences. Stop that scope and wait only for its
required answer. Do not read intake or run workspace inventories, implementation searches or
capability probes afterward. Only required state/evidence recording and independently authorized
work continue. Never enumerate speculative later prerequisites to expand that blocker. On resume,
read the named current inputs and retained observations before any other guide; an already sufficient
check needs no equivalent auxiliary assertion or unchanged closure rerun.

Extract or confirm:
- Problem
- Observable result expected
- Top 2 non-goals
- Highest-shape decision

Do not assume; ground claims in `file:line`.

The four anchors are the intent contract. Extract supplied anchors and record the scope; a sufficient request needs no reconfirmation. Ask only for missing material product behavior, with a recommendation and its effect on affected work. Delegated reversible technical choices proceed within scope. Apply the shared [decision policy](communication.md#decide-whether-input-is-needed); reading another guide is unnecessary when these rules answer the question.

## Learning-loop read (if enabled)

If a profile exists at the relevant scope with `Evolution: enabled`, read it **before** proposing defaults:

- User profile: `~/.tackle/user-profile.md`
- Project profile: `.tackle/profile.md` in the repo root

Select profile entries by applicability, current procedure, supporting evidence and supersession before ranking confidence. Tag a relevant suggestion `(from your profile)`. Existing explicit instructions and delegated choices need no fresh confirmation merely because a compatible preference supports them. A hypothesis is a suggestion, never authority over the current contract.

Apply compatible active directives to their named section or `applies_to:` action. Current user instructions and the authority order come first; project preferences outrank user preferences only where both apply without conflict. A missing section or retired mechanism makes an entry stale; a conflicting hypothesis is inapplicable even when marked active. Explain a conflict when it changes a decision, preserve the original profile, and propose re-confirmation/retirement only through consented retro. Old profiles need no new fields; optional procedure/version, source and supersedes notes can clarify applicability. So an old `tackle-check` distribution hypothesis cannot add an executable to the Markdown install, nor an all-green-board hypothesis waive deliverable acceptance.

Record one tally line in the log's `### Intake (context gathered)` section:

```
profile proposals: <id>✓ accepted [, <id>✓ accepted ...]; <id>✗ overridden [, <id>✗ overridden ...]
```

If the profile is absent or disabled, or no defaults apply, skip this step and log no tally.

<a id="archetypes"></a>
### Reference plans

Read `.tackle/archetypes/` (project scope) and `~/.tackle/archetypes/` (user scope) alongside the profiles they came from. When a reference plan's summary matches the incoming initiative's shape, offer its skeleton — task list, edge pattern, wave shape — as a proposal explicitly tagged `(from archetype <name>)`, flagging its trap warnings with the offer. Proposals, never silent defaults: the user may accept, adapt or override, and overrides are retro material.

If no reference plan matches, offer nothing. There is no scoring engine: read and judge, exactly as with profiles and seeds.

<a id="system-one-check"></a>
## Judgement Layer check (every route)

Before sizing, check once per workspace for a System One configuration signal, as
[system-one.md](system-one.md#integration) defines it. Use the host's own tools and check presence only.
When there is a signal, a selected workspace and no recorded answer, ask the System One question in PLAN
or RUN, then record it. The record is one line in the workspace's `AGENTS.md`, in the exact form that
[the state script](../../scripts/system_one_state.py) reads: `System One consent: yes · date=YYYY-MM-DD · actor="name"`,
with `no` for a refusal. A new initiative has a workspace only after the scaffold, so ask right after the
scaffold creates it. Without a signal, record nothing and continue.

<a id="plan-language"></a>
## Plan language

For a Coordinated (Full) plan, check the workspace `AGENTS.md` for a `Plan language:` line.
With no line, ask the owner once whether the plan is in English or Spanish.
Recommend the owner's chat language, and group the question with the other intake questions.
After the scaffold creates the workspace, write `Plan language: <code>` (`en` or `es`) at column 0, directly under the methodology line.
If the owner names another language, record its code.
A later session reads the line and asks nothing.
Records follow the declared language: write prose in it, and keep identifiers, headings that scripts read, paths, commands and schema tokens exact.
An optional `View language: <code>` line sets the page language apart from the records.
Read-only STATUS reads the line and never writes it.
Lite and Direct routes ask nothing and keep language inference.

## Decision ownership

Use the shared decision policy above. Distinguish an informational question, a pending material product decision, and a blocker. Record a Q-id only when an answer changes the work; identify the affected requirement and continue unaffected work. Reversible technical choices inside authorized scope are local freedom, with a recorded reason when consequential. Diagnose operational failures through permitted tools before asking for user input. Material product ambiguity blocks the affected criterion and its consumers. A reversible delegated
technical choice is recorded with its decision and evidence and never blocks unrelated scope.

<a id="update-or-new"></a>
## Update the plan or start a new one

When a request touches an active workspace's goal, classify it before writing anything.
The same goal with a better approach or a corrected detail updates this plan; a changed acceptance needs a superseding decision.
A narrower scope updates this plan to the smaller scope, closes it, and starts a new initiative for the rest.
A different problem, or scope grown into different work, starts a new initiative; never repurpose the old one silently.
When the classification is ambiguous, it is the owner's product decision: ask with a recommendation.

# Step 1.5 — Anchor the intake before sizing

Lock the problem, observable result, top 2 non-goals, and highest-shape decision before choosing a gate.

A selected Lite route finds these preparation and execution steps in one place, scaffold consent included, in `../lite-plan.tmpl.md`. The detailed guide sequence below is for Full: the [PLAN card](plan-card.md)'s steps 3–7, in order, with their depth linked from each step.

<a id="step-2--gate-sizing-full--lite--none"></a>
# Step 2 — Route sizing (Coordinated / Focused / Direct)

Persistent route identifiers Full/Lite/None stay readable; the visible names below keep their risk conditions. Optional: [consented JEV](system-one.md#integration).

| Gate | Use for | Example |
|---|---|---|
| **Direct (None)** | One-session, one product file, specified behavior, bounded correction or local edit | restore a whitespace normalization already required by tests/spec |
| **Focused (Lite)** | Single-session, bounded scope, few unknowns | add one validation to an existing endpoint |
| **Coordinated (Full)** | At least one [risk condition](#risk-precedence) holds | change a file format that another team reads |

<a id="risk-precedence"></a>
**Risk precedence**: evaluate the tie-breaker before reducing ceremony by Task count. Risk, not size, decides: the number of modules does not decide by itself. Work needs a **Coordinated** (Full) plan, even with only a few Tasks, when at least one of these holds:

- it lasts more than one session or spreads work across teams;
- it expects a handoff between people or agents;
- it breaks compatibility of something others use;
- it affects a use that cannot be checked in this session;
- it migrates stored data, or touches security or permissions;
- it has an uncertain integration or open product decisions.

Touching two or more modules fits a Focused plan, and so does adding something compatible to a public API, when every affected use is checked in the same session. A use is affected when the change can alter what it receives or obtains. Changing a function together with all its callers in the same work breaks nothing for others.

The check is the [first step of the short template](../lite-plan.tmpl.md#lite--complete-plan--run-path): find the affected uses while reading the code and record each with its check, or where you looked when there is none. With any condition, do not edit the product on a Focused plan.

These need the owner's answer: an affected use that cannot be checked in this session; a break in something others use; an open product choice; a data migration, or a security or permissions change, that the request does not expressly order. Ask, or upgrade with that question open. Either way the affected work waits: upgrading does not authorize the edit, and a later warning is too late. A general request to plan and run is no answer; one that names that use or change and says what to do is.

The others need only the Coordinated plan, and a request to plan and run authorizes its ready tasks: more than one session or team, a handoff between people or agents, an uncertain integration, and an expressly ordered migration or security change.

After an answer, stay Focused only if the condition is gone; otherwise upgrade before editing. If a condition appears midway, stop before the affected work, keep the work, evidence and history, and do the same. When in doubt about a condition, choose Coordinated.

An explicit request for a Coordinated plan is always honored. A durable record for one bounded task alone stays Lite only when no condition applies. Among the routes still eligible, choose the lowest ceremony satisfying the other conditions.

<a id="bounded-none-route"></a>
## Bounded Direct route

Choose None before reading other guides/templates when all conditions hold: one session, one product file, a
small localized edit (normally fewer than ten changed lines), a fully specified result, and no new feature,
public contract expansion, dependencies, migration, shared-state or security-sensitive change, cross-file
integration or handoff requirement, and no [risk condition](#risk-precedence) holds. Focused inspection of the
named source, spec and existing tests, and a focused search for the callers of what changes, are allowed;
repository-wide discovery or unresolved product choices are not. Restoring declared behavior is a
correction, not a new feature merely because the broken implementation behaves differently. Scope or risk
overrides line count.

After explicit execution intent, name the scope and expected behavior, inspect the actual files and available
check, then edit. An existing failing regression is sufficient red evidence; add a new test only for a
meaningful uncovered case, in a new test file when originals are protected.
Prefer one E2E check through the real consumer as the sole new test when it covers the behavior.
Never add a unit test after implementing the behavior it covers; if isolation is necessary, list
its applicable failure modes and expected outcomes before the test and implementation. Retain the
replayable artifact from any E2E run as described in `testing.md`.
Run the target and affected related regression checks; one command may cover both when its coverage is
explicit. Preserve protected files and unrelated changes. Stop on contradictions, unavailable required checks
or repeated no-progress, with the same three-cycle correction budget as RUN, which informs and never stops by count alone. Exact-byte edits use a write
preserving the specified bytes and final newline. Every required assertion must make the compound command
fail, through explicit failure exits or an equivalent verified mechanism, not `set -u`, `pipefail` or a
trailing successful print; for example, `cmp expected actual || exit $?` preserves a comparison failure.
Consume an existing failed observation and diagnose its cause; repeat the acceptance check only after a
relevant input/environment change or permitted operational recovery. A focused diagnostic read is allowed;
merely rereading the failure or starting a fresh session does not justify a repeat. Record actual
command/output/exit and available revisions in the tool transcript or a captured receipt; unknown
clocks/model/effort stay `n/a`. Never invent a start, a fingerprint or independence. Finish with the change,
observed result and remaining limit. Create no plan, log, ledger, board, templates, synthetic PASS wrapper or
plan-lint work just to satisfy None.

If a condition fails, announce why and enter Lite or Full before affected work. An explicit user request for
a durable plan is honored even when None is eligible; a generic “Tackle plan and run” permits sizing without
by itself requiring a durable workspace. Lite requires `plan.md`, `history.md` and `resource-usage.md`, with
separate decisions/questions files only when entries exist; Coordinated work adds the core coordination
artifacts. A None receipt is not a new workspace and has no lifecycle-table requirement; existing workspaces
keep their current ledger and history.

## Optional intake artifacts

`plan` instantiates formal material the user brings at intake — a written product spec or explicit project principles — in the workspace from the intake templates:

- `specify.tmpl.md` → `spec.md` — the user's spec, captured verbatim plus scope interpretation; never invents acceptance criteria the user didn't state.
- `constitution.tmpl.md` → `constitution.md` — project principles the user actually holds; never fabricated from a vague ask (explore intent first).

Both are **optional**, created only when the user supplies the material; a vague ask is explored, not templated. When they exist, Tasks trace to them (`task.tmpl.md` §Traces to) instead of a ticket line.

## Requests share the same boundaries

Internal invocation never bypasses guardrails: the ladder gates edits, intent stays explicit, and consents and the log/board trail match user-invoked ones. Natural-language requests, short actions and legacy text aliases follow the same modes; see [invocation.md](invocation.md). A resume triggered by memory of a workspace has the same gate, [read-first](status.md#cold-resume-read-order) and consent as one the user typed. A bare skill selection or help request stops at help before intake or scaffolding.
