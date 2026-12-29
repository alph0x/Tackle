<a id="usage-observability--portable-contract"></a>
# Resource usage — portable contract

This guide defines the provider-independent lifecycle ledger and the optional exact-telemetry
sidecar: a documentation contract, not a collector or executable.

## Lifecycle records

Coordinated (Full) and Focused (Lite) workspaces require `resource-usage.md`; Direct (None) creates no workspace or ledger. A Direct task
resumed inside an existing workspace preserves its existing lifecycle contract. Read this guide
only when a ledger is applicable. Use observed clock and launch metadata or `n/a`; never fabricate
midnight start times, infer model/effort from a role label, or duplicate rows to appear compliant.

New workspaces declare `Schema: tackle-observability/2` in `resource-usage.md` and use this table. The third column is `Task` in new workspaces; historical `Point` headers remain readable without rewriting their rows:

| Run ID | Event | Task | Role | Harness | Tier | Model | Effort | At | Outcome | Attempts | Rework | Verification | Source |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|

`Run ID` is opaque and workspace-unique; the portable default is
`<YYYY-MM-DD-sN>/<task>/<role>/<ordinal>`. `Event` is `start`, `finish` or
`observe-incomplete`. A role appends `start` before substantive work and `finish` at close. A
Coordinator may append `observe-incomplete` when a start lacks a finish; that observation time
is no claimed end and derived duration stays `n/a`.

Legal flow:

```text
absent -> start(running) -> finish(success|failed|blocked|aborted)
                         \-> observe-incomplete(incomplete)
```

Exactly one start and at most one terminal event are valid. An orphan terminal, duplicate start,
duplicate terminal, negative count, or mismatched Task/Role is invalid. Missing values are `n/a`,
never zero and never estimated. Unexposed clock or runtime metadata does not block otherwise
observable work: record metadata as `n/a` and keep the command result. An unavailable required
execution environment is an acceptance gap, not missing telemetry, and blocks its owning scope.
Tier records an observed fast/standard/frontier model binding, never the Lite/Full route.
Attempts records shared failed implementation correction-validation cycles, plus one declared
capability escalation per task, counted once as its own event, always, including on the task's first
validation; initial validation, dispatch and repeated tests of an implementation fault do not count.
For a nonzero Attempts value, Verification or Source links a task-matched failed correction-validation
record or one task-authorized declared capability escalation. A relative path and anchor, or a stable
event identifier resolving in the task history, is sufficient when the cited record gives the event
identity, fault or unavailable capability, observed result, correction or authorization, and validation.
Never substitute a count label, a path that merely exists, or an unrelated task's event for those facts.
Keep the shared count across actors; two distinct failed correction events may count two, while a repeated
test or duplicate event identifier never adds a cycle. The labels and ordering of those facts are no
new history schema. With no correction observed, record zero with the observation source; with the
history or observation unavailable, record `n/a` rather than inventing zero.
Rework uses a separately defined observed rework counter,
otherwise `n/a`. Preserve counters across actors/resumptions; zero requires observed absence.
A role outcome describes that role: a reviewer may finish successfully while reporting a blocked
product. Verification/Source identifies that scope; it cannot imply initiative completion. Outcome
contains only `running` on start, `success`/`failed`/`blocked`/`aborted` on finish, or `incomplete`
on observe-incomplete; product verdict prose belongs in Verification/Source.
Lifecycle recording never gates closure ([template](../resource-usage.tmpl.md)).
The execution sequence and correction limits are owned by the [RUN
card](run-card.md), with depth in `references/guides/run.md`.

A role session reused for a later requested moment after its finish opens a new Run ID with its own
start and terminal events; a finished Run ID never gets a second terminal and is never reopened.
Each such run's finish Source names the same session id. The session's usage is one `scope: session`
record captured at the session's real end, never repeated in each run's role record, and each run's
duration comes from its own start and terminal.

Validation clocks describe the validation child, not the enclosing role. An executor cannot observe
its own future process termination, so its finish timestamp is `n/a` unless an external observer
supplies an actual terminal event; Source names the limitation. Never copy a test end or take a
later reconstruction clock. Product outcome and terminal-time availability are separate facts.
New Lite ledgers use the v2-only body in `../lite-plan.tmpl.md`; legacy rows are preserved only when
already present. Verification and Source index captured receipts rather than restating raw metadata.

## Optional sidecar

`resource-usage.telemetry.jsonl` contains one JSON object per observation in new workspaces;
historical `usage.telemetry.jsonl` stays readable. Both use schema
`tackle-observability-telemetry/1`. Required envelope fields are `schema`, `captured_at`,
`collector`, `source`, `scope`, `scope_id`, `run_id` when `scope=role`, `metrics` and
`provenance`. Scope is `role`, `session` or `account`; a session/account observation without exact
attribution uses `run_id: n/a`.

For Codex Desktop and `codex exec --json`, the optional literal
[native capture recipe](codex-native-usage.md) can populate this sidecar at role start and after
an externally observed close, reporting directly observed configured model/effort and a native
terminal candidate separately; only an exact Run ID/turn mapping may fill a role end. Its absence
or failure leaves telemetry `n/a` and never blocks the task. Link its receipt in Source and keep thread or turn tokens at session scope.

The `metrics` object may expose any subset of `input_tokens`, `output_tokens`, `reasoning_tokens`,
`cache_read_tokens`, `cache_write_tokens`, `requests`, `tool_calls`, `compactions`,
`context_tokens`, `cost` and `currency`. Values are non-negative numbers or `n/a`; unknown and
missing are never zero. A local or API-equivalent cost is not canonical cost and must be labeled
non-comparable source data. Session/account data is never allocated, divided or delta-inferred
into a role.

## Correlation and comparison

Role-scoped sidecar observations join only on an exact `run_id`. A native provider id without an
explicit mapping stays unjoined. A reviewed launch attribute or post-hoc one-to-one mapping is
acceptable; timestamp proximity is not exact correlation. Compare only the same metric, unit,
scope, collector semantics and pricing basis; subscription cost, API cost and API-equivalent
estimates are separate bases.

The coordinator records the billed models of every role session, or `n/a` when the harness does not report them.

## Coverage and dependency boundary

A role token record is measured only when its metrics hold a numeric `input_tokens` or `output_tokens`. A record without one is eligible and unmeasured. `observe-incomplete` carries no record, stays eligible and unmeasured, and keeps its end `n/a`. JSON whitespace around the colon, as in `"input_tokens": 14158`, does not change the result.

Retro computes `measured/eligible` plus a percentage per metric and comparable cohort. No eligible
measurements is `0/N (0%)`, never `0/0`. Zero or partial telemetry still supports duration, attempts,
rework, incomplete runs, verification outcomes and task time to completion. Partial exact coverage may
list labeled observations but cannot produce totals, shares, rankings or tier recommendations.
Totals/rankings require 100% comparable coverage; tier/effort recommendations also require at least
three completed like-for-like runs. The universal ledger never depends on a collector; no hook,
daemon, plugin, provider API or sidecar is required for a task to close.

<a id="claude-code-native-sources"></a>
## Host-native session transcripts

Each host has its own usage records; this section describes one host. There the coordinator can fill
the sidecar from local files with one command. Check the installed version first: these
paths and fields can change. Copy only numbers, ids, model names and times; never copy
prompt, response or tool content.

With explicit authorization for this script, the coordinator turns one transcript into one record:

```sh
python3 -I skills/tackle/scripts/session_usage.py SESSION --run-id ID [--since TIME]
```

It reads only the file named, writes nothing and prints one `scope: role` record in one line, with the
subagent or session id as `scope_id`. It also reads an omp session file. It exits 1 with one line on
stderr when it refuses a file (a link, an unknown or mixed format, a broken line, no complete input or
output total) and 2 for bad arguments. Add the printed line to `resource-usage.telemetry.jsonl`, or give
it without its `schema` field as the `telemetry` of the `record.py` finish that closes the role. Add
it by hand only when `record.py` does not close that run, because its close already adds one.

`--since TIME`, an ISO 8601 time with a zone, counts only the requests at or after that instant, and
the record says so. Use it on a continued session, and only when everything after `TIME` belongs to
one run.

- Each subagent dispatch returns a subagent id. Write that id in the Source of the role's finish row.
- The subagent's transcript is a JSONL file whose path the owner supplies, for example as the host
  exports it. Its `.meta.json` names the dispatch description and a model alias. Take the model from
  the assistant events, which name it in full.
- One request can appear as several assistant events with the same `message.id`. Keep only the last
  event of each `message.id`; never add up every event. The command does this. These bullets name Claude Code fields; in omp the request is `message.requestId`.
- The command maps `cache_creation_input_tokens` as `cache_write_tokens` and
  `cache_read_input_tokens` as `cache_read_tokens`. `requests` is the count of
  distinct `message.id` values. `reasoning_tokens` comes from `output_tokens_details.thinking_tokens`.
  It is part of `output_tokens`; never add it to them. A figure that any counted request lacks is `n/a`.
- Write one `scope: role` record with that role's Run ID as `run_id`. The join is exact, because the
  coordinator assigned both the Run ID and the dispatch.
- A subagent that served several Run IDs gives one `scope: session` record with the subagent id as
  `scope_id` and `run_id: n/a`. Never divide it into roles. To make it, pass any one of its Run IDs
  to `--run-id`, then set `scope` to `session` and `run_id` to `n/a` in the printed record.
- The first assistant event time is a host-observed start clock and can fill the start `At`. Record the
  last assistant event time in `provenance` as the last observed request; it is not a finish clock. The printed `first_request` is the last event of the earliest request, not that start clock.
- The coordinator's own transcript, at a path the owner supplies in the same way, gives one
  `scope: session` record, captured once at close, with its last event time in `provenance`. Never
  divide it into roles. The same change to the printed record applies.
- Plan-limit percentages and the context-window count describe the account and the current context,
  not cumulative role usage.
- A missing, unreadable or unknown file or field stays `n/a`.

## Pre-v2 tables the migration carries

An eight-column header beginning `Point | Role | Tier | Model | Effort | Tokens in | Tokens out |
Session` is legacy and stays readable. Adoption appends the v2 marker/table below it and writes
only v2 events. Legacy rows without exact run ids stay legacy-scoped. Rollback removes only the
new v2 section and preserves legacy bytes. Migration and compatibility reads are fixture-tested.
Only a migration carries such a table into `resource-usage.md`; a new ledger starts on the v2 table.

## Negative validator example

This role-scoped object is invalid because it omits `run_id`:

```json
{"schema":"tackle-observability-telemetry/1","scope":"role","scope_id":"role-7","metrics":{"input_tokens":12}}
```

Use this dependency-free structural check for the negative example:

```sh
validate_role_record() {
  printf '%s\n' "$1" | awk '/"scope"[[:space:]]*:[[:space:]]*"role"/ {role=1} /"run_id"[[:space:]]*:/ {run=1} END {exit (role && !run) ? 1 : 0}'
}
negative='{"schema":"tackle-observability-telemetry/1","scope":"role","scope_id":"role-7","metrics":{"input_tokens":12}}'
if validate_role_record "$negative"; then echo "invalid role record accepted"; exit 1; fi
```

The validator must reject the object; a session/account object may use `run_id: n/a`. Absence of a
sidecar is valid and never a task-level failure.

## Record writing and manual fallback

`record.py` is an optional writer for lifecycle, correction, closure, history/snapshot,
telemetry, compiled-clause and reconciled-start records. With explicit authorization for this tool, use
`python3 -I skills/tackle/scripts/record.py --workspace PATH --spec RELATIVE_JSON`.
The spec is workspace-relative JSON with schema `tackle-record/1`, a `kind` and `data`;
the seven kinds are `lifecycle`, `correction`, `closure`, `history`, `telemetry`,
`compile-clause` and `reconcile`. Supply observed facts rather than inferred values. Manual records remain valid:
use the original [lifecycle](../resource-usage.tmpl.md), [history](../history.tmpl.md),
[clause](../task.tmpl.md#shared-clauses-compiled) and [RUN record](run.md#run-record) forms.

`PATH` is an existing absolute physical workspace path; the writer refuses symlink components.
It requires POSIX locking and descriptor-relative no-follow operations. If those are unavailable,
including native Windows, use the manual forms linked above rather than weakening path checks.

The closed envelope has exactly `schema`, `kind` and `data` fields; its schema is `tackle-record/1`.
The data fields are:

- `lifecycle`: required `run_id`, `event`, `task`, `role`; optional `harness`, `tier`, `model`,
  `effort`, `at`, `attempts`, `rework`, `verification`, `source`, `outcome`; `absence` may contain
  `event_id` and an actual `observed` absence for zero. A finish may include `telemetry` with the
  envelope fields below, exactly matching the role and run.
- `correction`: `event_id`, `task`, `run_id`, `failure_id`, `observed_failure`, `correction`,
  `validation_command`, `result`.
  `Cycle count: 1` is the correction event's local increment; lifecycle Attempts carries the shared cumulative count.
- `closure`: `task`, `remains` (`none` or a nonempty list of existing `O-NN` ids), and optional
  active decision `erratum`.
- `history`: dated unique `heading`; string lists `did`, `decisions`, `blockers`, `next`;
  `state` with `task_state`, `in_flight`, `blocked_on`, `resume_from`, `checkpoint`.
- `telemetry`: `captured_at`, `collector`, `source`, `scope`, `scope_id`, `run_id`, `metrics`,
  `provenance`; use the optional-sidecar contract above.
- `compile-clause`: `clause_id` and existing workspace-relative `brief`.
- `reconcile`: `run_id`, `event_id`, `observed`; only a Run ID whose single ledger row is a
  terminal can be repaired. Ledger rows are every table row after the v2 header, including rows
  separated from it by blank lines or notes, as lint row 16 reads them. It inserts a start immediately
  before the terminal, copying Task, Role, Harness, Tier, Model and Effort, with At, Attempts, Rework and Verification `n/a`,
  Outcome `running` and Source `history.md#event-<event_id>` naming the new `reconciled-start`
  history event containing Task ID, Run ID and Observed. It changes nothing else. The manual
  equivalent is the same inserted row and the same history event.

The tool writes workspace records and prints paths and digests; it does not establish the truth of
the supplied facts. Unknown data stays `n/a`, never an invented zero, model, terminal time or cost.
For a tool-written lifecycle row, positive Attempts Source starts with a correction-event reference;
Verification is a reference, not acceptance prose. A finish without telemetry records empty metrics, an `n/a` collector and
provenance `n/a: usage not supplied at role close`; captured time is not the role's finish time.
A finish with explicit telemetry and no numeric `input_tokens` or `output_tokens` needs provenance `n/a: <reason>`. The writer refuses it otherwise.
