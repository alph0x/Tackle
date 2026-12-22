# One skill, requests inside it

Tackle ships one skill named `tackle`. The host controls how a user selects it: a picker, mention
or supported command; Tackle registers no separate commands for its actions. After selection,
interpret the user's request in any language; short action names are optional.
In documentation and continuation prompts, recommend selecting Tackle and stating the action;
never promise a separate menu entry for an action or a particular prefix in every host.

## Resolve intent

1. A bare skill selection, `tackle`, or `help` with no task asks for help. Briefly offer plan, run, show status,
   validate the plan, audit the result and review lessons, with a couple of examples. Never read project
   state or create/change files just to show help.
2. Prefer the complete request over an action token: a question about `run`, a quoted example,
   or “don't execute” does not authorize execution. If the action or its target is materially
   ambiguous, ask one short clarification before writes. Never invent an action for an unknown
   token. If only the target is missing, use an unambiguous active context or ask.
3. Route a clear request through the table. Natural language and short forms share the same
   intent, scope, consent and evidence rules. Activation itself is never execution consent.

| Request after selecting Tackle | Route and boundary | Guide |
|---|---|---|
| `plan <task>` / “plan this” / “armá un plan” | PLAN prepares; explicit plan-and-execute intent can also authorize subsequent RUN | [PLAN card](plan-card.md) |
| `run`, `run --one`, `run <T-id>` / “ejecutá la tarea” | RUN executes the explicitly requested scope after preflight: a Coordinated task follows the RUN card; Focused RUN stays inside `lite-plan.tmpl.md` | [RUN card](run-card.md) |
| `status [<workspace>]`, `list`, `next`, plain `resume` / “qué sigue” | STATUS inspects/selects; no source, board or log writes | [Status](status.md) |
| `status <workspace> --handoff` / “prepare a handoff” | Write only the requested handoff projection | [Status](status.md) |
| “show the plan view” / “mostrá la vista del plan” | Write the local plan view of the workspace; its own request, not a STATUS mode | [Plan view](plan-view.md) |
| **validate the plan**, `verify [<workspace>]` / “verificá este plan sin modificarlo” | PLAN validation or explicit diagnosis; a diagnosis alone never authorizes repairs or history writes | [Verify](verify.md) |
| **audit the result**, `judge [<target>]`, `judge suite <target>` / “auditá lo implementado” | Explicit post-work audit or suite evaluation; no implied fix | [Auditor](judge.md) |
| **review lessons**, `retro [<workspace>]` / “review the lessons” | Optional learning review; profile writes require separate confirmation | [Retro](retro.md) |
| `init <name>` | PLAN scaffolding with the existing setup consent | [Scaffold](scaffold.md) |
| `migrate`, `upgrade` | Explicitly selected, catalog-driven copy-first migration; diagnosis alone does not authorize adoption | [Migrate](migrate.md#compact-migration) |
| “prepare the project” / “inventory this project” | Project inventory | [Project readiness](project-readiness.md) |

<a id="explore"></a>
## Explore

An explore request (`explore`, `explorar`, "think it through first") is PLAN intake that writes nothing.
Read the repository and the named inputs, then answer with findings cited at `file:line`, two to four ranked options with their tradeoffs, and one recommendation.
Explore writes no workspace, seed, profile, requirements base, delta or source; it ends by offering PLAN, and only an explicit yes enters PLAN.
A capture request writes only the artifacts the owner named, through the ordinary scaffold consent.
A request to implement during explore is not acted on there; offer PLAN or RUN with explicit intent instead.

## Continuing authorized work

Route the request in its conversation context, applying the shared [decision and communication
policy](communication.md) throughout: it is the one statement of authorization persistence and of
STATUS staying read-only, so a request here is routed, not re-authorized from scratch.

English and Spanish examples preserve intent: “Plan and implement this” / “Planificá e implementá esto” authorize both after readiness; “Plan only, do not execute” / “Solo el plan, no ejecutes” stop at preparation. “What does \`run\` mean?” and “El ejemplo dice \`run\`” are questions/examples, not authorization.

## Text aliases

Previously documented slash strings stay text aliases when they reach the agent. Normalize
`/tackle-plan`, `/tackle-run`, `/tackle-status`, `/tackle-verify`, `/tackle-judge`, `/tackle-retro`
and `/tackle-init` to the matching request above, retaining the target, flags and stated intent.
For example, `/tackle-run --one` means `run --one`; `/tackle-verify` means `verify`. Typing a text
alias cannot make a host register it or show it in a picker; if a host rejects it, select Tackle
and use the request form. Normalizing a text alias never grants broader execution or write
permission.

Action names retired at 9.0 keep their historical targets in the Routes and actions section of
[terminology.md](../terminology.md), for interpreting an old workspace's requests. Preserve the
requested operation: grounding, coverage and cold-resolvability stay their own checks within
[Verify](verify.md).

## Completed-workspace lookup and operation

For a request to find or open a completed workspace, route to read-only STATUS: list active or
archived cards, search their bounded metadata, then resolve only the requested record. Active
workspace discovery excludes the reserved archive store and index; explicit selection is still
retained in the active-plus-selected release union. An explicit archived path is reported for
owner resolution or restoration, never silently dropped or restored by lookup. A request to archive
or restore is a distinct write operation and needs its own scoped RUN authorization, qualified
closure/reference evidence and current writer observation. A normal resume never performs archive
recovery or repairs pending metadata.

## Roadmap

Use [Roadmap](roadmap.md) through an explicit request in Tackle; it does not run automatically during PLAN or RUN. The owner must request each mutation individually. Seeds are never imported automatically, and reads and comparisons never write. Script execution requires explicit [Consent](../../scripts/README.md#consent).
