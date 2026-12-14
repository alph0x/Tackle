<a id="task-t-0n--title"></a>
# Task T-0N — {{title}}

> **Self-contained briefing.** Implement from this file alone and named inputs; links are optional depth.
> Task governs execution; plan coordinates Tasks.

## Purpose and scope

- **Depends on**: {{none / T-NN — predecessors that must be Complete; name artifact-only prerequisites under Consumes}}.
- **Traces to**: {{spec, ticket, or constitution anchor}}.
- **Detail**: {{full or interface; bare token without trailing punctuation}}
- **Write scope**: {{complete write set as comma-separated repository-relative paths, each enclosed in backticks}}
- **Repository**: {{repository id from the workspace Repositories table; omit this field in a single-repository workspace}}.
- **Autonomy**: {{resolved concrete value; production paths cap at L2}}.
- **Effort**: {{low / medium / high / max; bare token without trailing punctuation}}
- **Tier**: (fast / standard / frontier; omit the whole field when the map cannot propose one)
- **Tier reason**: ("default" for the compiled default; the reason otherwise, for a Tier or Effort
  deviation; omit only when Tier is omitted and Effort is the compiled default)
- **Escalation**: (declared; omit when the task permits no capped retry; the owner still confirms the escalated model)
- **Budget**: {{resolved correction and round budgets, timeout or tool limits, when applicable}}.
- **Role capabilities**: {{background processes, loopback, network, nested agents, input size, file access; or none}}.
- **Corridor**: (repair tasks only: `files=<allowed paths>; invariants=<what must hold>; budget=<N full implement-validate-review-correct cycles>; review=<time reserved for the reviewer's conclusion>; verification=<simplest check that gives sufficient evidence>`; `;` separates the parts and a list inside a part is comma-separated; omit otherwise)
- **Procedure revision**: {{pinned procedure/version; adopt changes only at a task boundary}}.
- **Lineage**: {{ancestor task IDs and unresolved failure/cycle-pool references; none for unrelated new work}}.
- **Inputs**: {{resolved source, config, dependency, and contract revisions/hashes; compiled
  here so the worker needs no plan lookup}}.
- **Goal**: {{one observable, coherent change with a single acceptance check.}}
- **Non-goals**: {{explicit exclusions and preserved behavior}}.
- **Forbidden actions**: {{action classes the executor must not take; each allowed only by the write scope or an explicit owner decision}}.
- **Type**: {{standard, discovery, or experiment; omit when standard}}.
- **Rounds**: {{finite round budget; discovery or experiment only, omit otherwise}}.
- **Metric**: {{measured quantity and its protected evaluator; experiment only, omit otherwise}}.
- **Threshold**: {{value Metric must reach to keep a change; experiment only, omit otherwise}}.
- **Acceptance owner**: {{owner of the required checks/review; existing authorization suffices.
  Request separate approval only for out-of-scope actions; omit when already assigned}}.

## Execution context

{{Absolute repository, checkout, workspace, records and per-command cwd; distinguish differing paths.
Use declared paths, not shell defaults; never relocate records into source.}}

Records root: {{absolute path, outside source}}

Ground the current state with exact citations:

- `{{path/File.ext:NN}} — "{{literal fragment}}"` — {{what it proves}}.
  <!-- Fragment: verbatim from line NN (or NN-MM), ≤60 chars, no double quotes, unique in the file;
       cite a first-line anchor when the rule is defined there. Cite a line inside the brief's own write scope as path@<base>:NN, pinned from the first draft. -->
- {{additional citation or input, if needed}}.

This file includes all worker obligations. `plan.md`, `task-board.md`, `AGENTS.md`, conversation
history and other plan-local files are not prerequisites.

The compiler substitutes concrete autonomy and effort tokens before handoff; an unresolved `inherit` token is invalid worker input.

For a discovery Task, declare a finite `Rounds:` budget and finish only after the stated
consecutive rounds converge with no new findings; deduplicate against everything seen. For an
experiment, declare `Metric:`, `Threshold:` and `Rounds:` plus an attempt journal of proposal, metric
result and keep/rollback decision; keep a change only when the metric improves, and protect the evaluator
from the Task's Write scope. Budget exhaustion blocks the Task with an escalation packet. Findings beyond
scope become a separately authorized Task or seed. A touched shipped path declares its rollback/coexistence
and flag-off or parity check in the optional Rollout section; unflagged Markdown may use a documented
revert without an invented feature flag.

## Contract and cases

### Shared clauses (compiled)

Record each selected clause's id, revision and hash at compile time. Inline only applicable clauses;
never copy a whole guide or edit a compiled clause independently.

- **{{clause id}} · {{revision}} · sha256 `{{hash of the exact clause bytes}}`**: {{the
  canonical clause, copied byte-for-byte from its authoritative contract}}.

The compiler hashes the exact UTF-8 clause bytes, records the source path and hash
beside the Task, and checks the digest before execution. A clause's bytes run from its
`## <id> · <title>` heading through the line before the next `## ` heading or `<a id=` line, each
line ending in one newline; the seal check in `guides/verify.md` step 8 recomputes them. The compiler
supersedes and regenerates a changed authoritative clause; a worker never repairs a hash or clause locally.
The shared contract should cover observable purpose and stable requirement ids, grounded inputs and write
limits, interfaces/errors/invariants/dependencies, normal and boundary cases, mandatory constraints and local
freedoms, target/related regression checks, and drift/blocking behavior. Exact bytes, order, paths, stdio
and exits apply only when specified; otherwise valid semantic equivalents are accepted.

### Interface and invariants

- **Consumes**: {{none, or one indented sub-item per consumed name, each with its source}}
  - `{{name}}` from {{T-NN or T-NN [sibling]}}
  - `{{name}}` at `{{path.ext:NN}} — "{{fragment}}"`; {{required revision, start check and pass condition}}
- **Produces**: {{none, or one indented sub-item per produced name}}
  - `{{name}}` — {{its semantic or exact contract}}
- **Errors**: {{recoverable, terminal, and unknown-input behavior}}.
- **Invariants**: {{properties a test can observe; include mutation/effect boundaries}}.
- **Dependencies**: {{why each input gates start or needs full acceptance; label ordering-only edges}}.

### Case matrix

| Case | Input | Expected observable result | Check |
|---|---|---|---|
| {{normal}} | {{...}} | {{...}} | {{test/artifact}} |
| {{boundary}} | {{...}} | {{...}} | {{test/artifact}} |
| {{invalid}} | {{...}} | {{diagnostic/exit/error}} | {{negative fixture}} |

A case may also be a scenario: `#### Scenario: <name>`, then `- WHEN`, `- THEN` and `- Check:` lines; `- GIVEN` and `- AND` are optional. The Check names a command with its pass condition, or `review: <rubric> by <reviewer role>`. A scenario without a Check is not ready. `TBD`, a cross-reference or prose is not a Check.

State exact output requirements apart from valid semantic alternatives. Include at least one valid
alternative where formatting is irrelevant, and a negative case exposing an implementation
that satisfies only a keyword or count check.

Distinguish adversarial but valid domain values from invalid inputs. At format/unit boundaries, derive
cases from the consumer: escaping/round trips for strings, signs/precision for numbers. Nominal examples do
not exhaust the declared domain. Expected values come
from the contract, before reading candidate output.

## Approach

1. {{grounded step and conditional alternative; for each new workflow mechanism, the requirement or observed failure behind it and a verifiable reason that existing mechanisms fall short}}.
2. {{integration step; preserve protected inputs and expectations}}.
3. Use the check selected in PLAN over the complete case matrix. Prefer E2E through the real
   consumer as the sole new test; a feasible complex flow requires it. Record its failing red
   phase before implementing and its replayable artifact after green. Never add a unit test after
   implementing the behavior it covers. Before any necessary isolated test or implementation,
   list the applicable failure modes and expected outcomes and write the test first. A test count
   alone is not evidence of useful coverage.

### Intent gate

Before any behavior-changing edit, record one literal line in the report:

```text
INTENT: current code does <X>; acceptance check expects <Y>; <source> says <Z>.
```

If current behavior, the acceptance check and the authoritative source disagree, record the contradiction
with expected/observed behavior, reproducer, affected consumers, attempts and the smallest unresolved
decision. Resolve it under explicit user statement > spec/README/docstring > tests > current code; never
silently rewrite protected expectations.

## Acceptance and recovery <!-- SEALED: {{D-xx}} -->

The acceptance check is one copy-pasteable command from the declared cwd, covering the contract cases and
propagating every required failure. An ordinary test suite uses its native result and exit, never wrapped
to manufacture a count or PASS. Exact counts, content and literal PASS are required only by the
consumer contract; emit PASS only after all required checks. Validate any new validator and
contract boundary on disposable positive and negative fixtures: valid semantic alternatives are accepted;
invalid verification records or results and faulty implementations on valid domain inputs are rejected.
Unspecified out-of-domain inputs need no invented rejection. Use the specified result/exit. Validators read
evidence and never repair product outputs. Wrappers record wrapper exit, child exit, timeout, signal and
stdout independently; wrapper success cannot hide a child failure. Before running a compound check, save its
complete script and hash it with its inputs so its evidence retains the executed logic, not a prose label. A compound check declares `required_steps` in its capture specification and prints one `TACKLE-STEP <id> exit <n>` line per step. A nonzero step fails the check, and a missing step line leaves it `unverified`. For E2E, retain a replay artifact containing this command/script, accessible fixtures, expected
and observed results, runtime, environment, raw child result, and input/output hashes. Its replay uses a
disposable copy or fresh destination without overwriting the original raw record.

Once this heading is sealed at Ready, a protected acceptance edit requires a prior superseding `D-yy`
decision; update the marker to `SEALED: D-yy supersedes D-xx`, regenerate compiled clauses and rerun the
affected checks before proceeding.

```sh
{{direct command or checked script; prerequisites, contract cases and native pass condition}}
```

Illustrative rendered example (data, not an additional task check):

```text
Starting directory: /absolute/path/to/starting-directory
Checkout and command cwd: /absolute/path/to/checkout
Records root: /absolute/path/to/records
Fresh record: /absolute/path/to/records/native-unittest-001
Command: python3 -B -m unittest discover -s tests -p 'test_*.py'
Expected: native exit 0; four tests discovered and passed, with no skips.
Use the existing capture facility to retain complete stdout, complete stderr and exit in the fresh record.
```

Reviewer runs first; the verdict cites each record printed:

1. `{{acceptance record facts command}}`
2. `{{coverage and mutation last-line command}}`

- **Task check**: {{the Task-specific observable and expected result}}.
- **Related regression check**: {{affected suite/build/lint and protected-source check}}.
- **Quality axes**: {{only axes fired by Write scope; each is a runnable fragment or review gate}}.
- **Verification ownership**: {{report writer for raw commands/artifacts; independent reviewer for
  semantic verdict; coordinator for board/sign-off where used}}.
- **Review**: apply the Task's risk-appropriate semantic rubric independently from mechanical execution.
  With no honest executable check, use a REVIEW gate
  with the artifact, completed rubric, named reviewer, observed verdict and unresolved findings. Never
  substitute file existence, keywords or counts. If required review capability or isolation is unavailable,
  mark that evidence obligation blocked rather than assigning a grade.
- **Recovery**: follow the declared correction budget, which informs, and the corridor's total budget, which limits. Stop when verification
  stalls, stops narrowing or repeats a no-progress observation, and report as the Intent gate requires. Recovery (`references/guides/run.md#correction-recovery`).

### Rollout and reversibility (only for a shipped path)

{{Flag shipped paths here. Name the revert procedure, enablement default, coexistence, and the check proving disabled behavior unchanged.
Omit this section when the Write scope has no shipped path.}}

### Definition of ready

- [ ] Citations are grounded and still match their cited lines.
- [ ] Every requirement maps to a case, artifact, check or specific review observation; semantic review
      rejects omitted requirements even when ids remain.
- [ ] Dependencies and interfaces name crossing artifacts and relevant invalidation.
- [ ] The command runs with an explicit native pass condition exercised on applicable fixtures; product
      execution need not pass before implementation. Applicable validator and contract-boundary
      positive/negative fixtures pass, including any required count/content rule.
- [ ] Unresolved material product decisions or required missing information defer the affected Task;
      optional questions and delegated technical choices do not block readiness.
- [ ] Protected source, sealed sections and unrelated work are preserved.
