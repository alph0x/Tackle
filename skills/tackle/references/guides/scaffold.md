# Scaffold — depth for the [PLAN card](plan-card.md)

<a id="step-3--scaffold-inside-plan"></a>
The card's step 3 links here for the whole scaffold procedure: the one gitignore decision, then copying the
core set. Nothing below is Depth-only; a Coordinated request reads it in full once, at decomposition.

PLAN creates `docs/plans/<initiative>/` at decomposition. With no previously authorized gitignore decision
for this initiative, **ask the user explicitly**: "Should `docs/plans/` be added to `.gitignore`?" If yes,
append `docs/plans/` to `.gitignore`; if no, record the decision in `decisions.md` as:

```markdown
## D-0x — gitignore for docs/plans/

- Decision: do not add `docs/plans/` to `.gitignore`.
- Reason: {{user's reason or "user wants plan history tracked"}}.
- Asked: {{date}}.
```

Never silently skip this question or invent a prior answer. Reuse an existing authorized decision, and apply
the same gitignore treatment to `docs/seeds/` as part of the same decision.

Public documentation and examples must not disclose private initiative state from `docs/plans/` or
`docs/seeds/`: keep those artifacts outside the installed Markdown package and use synthetic examples.

This is the initiative's one scaffold decision, part of PLAN preparation: it starts no second planning
session and requires no manual Verify between scaffolding and readiness.

# Step 3.5 — Scaffold the core

Resolve the method root once from the actual SKILL.md path, and linked paths from their containing Markdown
file; on a missing path inspect that directory instead of retrying guessed prefixes. Reuse unchanged sections
already read. Read core templates and triggered depth sections once, fill concise task-specific content, and
keep required fields without copying unrelated mode instructions into the workspace. The core file map and
readiness checks still apply.

Apply the selected gate before copying: None creates no workspace. Lite creates only `plan.md`, `history.md`
and `resource-usage.md`, with decisions/questions files when needed, and loads or instantiates no Full
templates; its complete bodies and lifecycle rules are in `../lite-plan.tmpl.md`. The core copying procedure
below is Full only. These gate-specific rules also govern the file maps in the generic workspace templates.
When the plan changes how the project is put together and `.tackle/map/architecture.json` does not exist,
offer once to create it, as the [architecture map guide](architecture-map.md) states, and write nothing without a yes.
When that base exists and the plan adds or changes components, PLAN writes `<workspace>/map-delta.json`, as
the [delta](architecture-map.md#the-delta) states.
When the plan adds, changes or retires required behavior, PLAN writes `<workspace>/requirements-delta.md`, as the [requirements base](requirements-base.md) states.

Create the workspace by copying the core set from the §File map: nine artifacts from `AGENTS.tmpl.md` plus
an empty `tasks/`. Select `task-board.tmpl.md`, `history.tmpl.md` and `resource-usage.tmpl.md` for their
matching core files, `.tmpl` stripped and `{{PLACEHOLDERS}}` intact, and verify the file list against the
map before continuing. Hand-copying is the canonical path; the repository's `references/`
template library is read-only during scaffolding, and initiative-specific edits
belong in the workspace copy. Before handoff, run this file-map check from the repository root and correct
any missing or old-name artifact; a claimed file count never substitutes for it:

```sh
ws=docs/plans/<initiative>
for name in README.md AGENTS.md plan.md task-board.md history.md resource-usage.md questions.md decisions.md reference.md; do
  test -f "$ws/$name" || { echo "missing core: $name";exit 1;}
done
test -d "$ws/tasks" || { echo "missing core: tasks/";exit 1;}
for name in board.md log.md usage.md points; do
  test ! -e "$ws/$name" -a ! -L "$ws/$name" || { echo "old-name artifact: $name";exit 1;}
done
```

Compile each new Full brief from `task.tmpl.md` into `tasks/T-0N-<name>.md` and use that exact T id in
`plan.md` §5, `task-board.md`, dependencies and report references. No other brief template exists: an older
`P-` workspace is migrated before it runs ([forward only](migrate.md#forward-only)). Write each brief's
`**Effort**:` as one bare vocabulary token with no trailing punctuation; row 12 validates the exact value.

After completing the brief and core files, run all 21 direct lint rows in `lint-spec.md` with
[`scripts/lint.py`](../../scripts/lint.py), which the plan request authorizes
([script consent](../../scripts/README.md#consent)), before any PLAN handoff, even when a task stays Draft
or a product question is unanswered. Structural lint does not establish readiness: report that blocker
separately. A missing `resource-usage.md`, malformed status cell or invalid effort field is a failed scaffold.

Core copies include `resource-usage.md` from `resource-usage.tmpl.md` for new Full workspaces. A ledger holds
only the v2 lifecycle table of `resource-usage.tmpl.md`; an older ledger reaches it through migration. New
workspaces declare `Schema: tackle-observability/2`; lifecycle rows start before substantive work, finish at
close, or use `observe-incomplete` after interruption. Resource usage stays informative and never gates task
closure.

## Depth artifacts

Create only when their trigger fires:
- `foundations.md` — grounding table (decision → principle → source).
- `design-contract.md` — authoritative public surface tasks implement.
- `team.md` — execution team roles and protocol (includes §Wave gates).
- `current-work.md` — Coordinator continuity projection (multi-agent execution).
- `reports/` — task closure reports (created at first task close, Full gate).
- `reference-docs/` — read-only owner-supplied copies.
- `findings.md` — finding ledger of a multi-round verification ([verification rounds](verify.md#verification-rounds)).

(`task-board.md` is a core artifact, not depth: the scaffold copies it, per the §File map in `AGENTS.tmpl.md`.)

## Sibling workspaces

A workspace may declare sibling workspaces in its AGENTS.md, and a task may then depend on a sibling's task as T-NN [sibling] or keep its brief under that sibling's tasks/.

A row of a `## Sibling workspaces` table in AGENTS.md, under the header `| Sibling | Path | Relation |`, declares a sibling; its path must be `docs/plans/` followed by one folder name. Rows, comments and fenced blocks are read as the plan view reads them, and a row failing these checks declares nothing. A dependency on a sibling's task is written `T-NN [sibling]` with exactly one space; repeated references in one cell count once. A brief may be `../<name>/tasks/<file>` when `<name>` is a declared sibling, resolving only under that sibling's tasks/ folder. Lint row 2 checks each sibling a dependency names, reporting an undeclared sibling, a missing or older sibling task-board.md, and a task id not on that board; a sibling named only by a brief is not checked. A task whose sibling dependency is not Complete is not Ready to run; lint does not check that state.

## Parent and child delivery

Parent and child delivery is optional and builds on the existing workspace boards. Use one parent workspace for a version and one child workspace per feature. A version links to at most one parent; each child belongs to exactly one parent, delivers one feature with its tests, and does not publish. Only the parent publishes. PLAN prepares work by feature; RUN claims work within a member; STATUS aggregates without writing.

Put each member directly under `docs/plans/<slug>` and add `initiative.json` to opt in. Slugs match `[a-z0-9][a-z0-9.-]*`. Paths and files must be confined to the member, with no symlinks, hard-linked files, ambiguous member aliases, chained parents, multiple membership, or dependency cycles. Member descriptors must agree reciprocally. An interrupted `.initiative-transition` affecting a member blocks inspection rather than authorizing repair.

The parent descriptor has schema `tackle-initiative/1`, a nonempty roadmap `version`, a positive integer `revision`, a nonempty map of child slugs to distinct nonempty roadmap feature IDs, a `contracts` array, and an `integration` value that is either null or a parent-relative receipt path. For example:

```json
{
  "schema": "tackle-initiative/1",
  "version": "1.0.0",
  "revision": 1,
  "children": {"feature-a": "FEATURE-A", "feature-b": "FEATURE-B"},
  "contracts": [
    {"from": "feature-a:T-0001", "to": "feature-b:T-0001", "receipt": null},
    {"from": "feature-a:T-0001", "to": "release:T-0001", "receipt": null},
    {"from": "feature-b:T-0001", "to": "release:T-0001", "receipt": null}
  ],
  "integration": null
}
```

For a parent slug `release`, the reciprocal child descriptors are:

```json
{"schema":"tackle-initiative/1","parent":"release","feature":"FEATURE-A"}
```

```json
{"schema":"tackle-initiative/1","parent":"release","feature":"FEATURE-B"}
```

Children must not contain parent-only fields `version`, `revision`, `children`, `contracts`, or `integration`. The roadmap must contain the version and exactly one plan link for it, matching the parent slug and revision. Each mapped feature must exist, be active rather than retired, and target that version. Update and verify these mappings as part of coordinated planning.

Keep integration tasks and references to children on the parent board; do not copy child tasks there or maintain editable aggregate percentages. Each member retains its own `tackle-workspace/5` board, task briefs, history, reports, and obligations. Task `Depends on` entries are local IDs only; never encode a direct dependency on another child's task. Instead, declare a contract from a child producer to a task in another child or the parent. Contract objects have exactly `from`, `to`, and `receipt`; endpoint IDs are member-qualified, and each pair and receipt path must be unique. A null receipt is pending and blocks its consumer and downstream tasks. An accepted contract requires a complete producer and verified integrated handoff; another child consumes only that accepted contract.

For example, after integrating and reviewing the producer's output, set its contract's `receipt` to `receipts/a-to-b.json` and put this exact-key record in the parent workspace:

```json
{
  "from": "feature-a:T-0001",
  "to": "feature-b:T-0001",
  "revision": "integrated-revision-id",
  "report_sha256": "<64 lowercase hexadecimal SHA-256 of feature-a/reports/T-0001-report.md>",
  "evidence": "verification-records/a-handoff.md",
  "evidence_sha256": "<64 lowercase hexadecimal SHA-256 of the evidence file>"
}
```

Replace the illustrative values with the actual integrated revision and digests. The nonempty evidence file is relative to the producer workspace and records the tests, obligations, contract review and integration evidence needed to verify the handoff. A receipt cannot accept a stale report, missing or mismatched evidence, an incomplete producer, or a producer blocked by a pending upstream contract. Complete tasks must have complete dependencies. Each child must also have a contract to a parent task for closure coverage.

With script consent, run [initiative.py](../../scripts/initiative.py) from the Git root. Set `skill` to the installation directory. The positional workspace is a direct `docs/plans/<slug>` member. These commands inspect or check eligibility; none claims, closes, or writes the workspace:

```sh
python3 -I "$skill/scripts/initiative.py" docs/plans/release
python3 -I "$skill/scripts/initiative.py" docs/plans/feature-a --claim T-0001
python3 -I "$skill/scripts/initiative.py" docs/plans/release --close
python3 -I "$skill/scripts/initiative.py" docs/plans/release --lint
```

The ordinary inspection returns aggregate JSON, including eligible tasks, pending contracts, open obligations, an input digest, and `can_close`. `--claim` checks a task ID with two or more digits in the selected member; `--close` checks the parent only. `--lint` is silent on success and also succeeds for a workspace without a descriptor. A read-only `--claim` cannot acquire a lasting lock. The coordinator is responsible for locking the entire claim/read/write transaction, preventing concurrent claims and writes, and rechecking eligibility under exclusive initiative ownership immediately before changing the board. At most one task across the initiative may be In progress, Checking, or Interrupted. Apply the same exclusive ownership and fresh recheck to coordinated close and other initiative mutations.

Before closing, complete every task in every member, resolve all open obligations, accept all contracts, and perform joint integration verification. Obtain the current digest from inspection and place an integration receipt in the parent, for example `receipts/integration.json`:

```json
{
  "digest": "<64 lowercase hexadecimal digest returned by inspection>",
  "evidence": "verification-records/joint-integration.md",
  "evidence_sha256": "<64 lowercase hexadecimal SHA-256 of the parent evidence file>"
}
```

Set the parent's `integration` to that receipt path. The parent evidence must be nonempty and substantiate joint integration. The digest covers tracked initiative inputs, including boards, required briefs, history, completed reports, contract receipts and evidence, and the roadmap snapshot; the integration pointer, integration receipt and its evidence are excluded to avoid self-reference. Any relevant input change requires a fresh inspection and integration receipt. Verify missing briefs, evidence, history and integration, not merely task status, then recheck `--close` under exclusive ownership before the parent performs the authorized close and publication.

<a id="multi-repository-workspace"></a>
## Multi-repository workspace

One workspace, in the repository where planning happens, may plan work that lands in several repositories.
Its `AGENTS.md` then holds the Repositories table, and each brief states `**Repository**: <id>`.
A task's Write scope paths are relative to its repository's root, and a task writes only inside its own repository.
Each repository keeps its own requirements base and its own gitignore answer (see the requirements base guide), and each delta entry names its `Repository:`.
Lint row 8 compares Write scope paths as text across active workspaces, so two workspaces naming the same relative path in different repositories are reported as a collision; read the Repository fields to resolve it. Row 8 does not compare tasks within one workspace.
A single-repository workspace has no Repositories table and no Repository field.
