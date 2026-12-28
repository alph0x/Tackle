# AGENTS — workspace `docs/plans/autumn-changes/`

**Methodology: Tackle** (the installed skill; this plan pins no version)

Conventions for anyone who picks up the autumn changes, whatever tool they run in.

## Context in one line

Two changes the wholesale customers asked for: cash rounding on invoices and an allergen line on labels.

## Workspace file map

```
docs/plans/autumn-changes/
├── README.md          <- what this plan is
├── plan.md            <- objective, non-goals, tasks and acceptance
├── task-board.md      <- the one current status per task
├── history.md         <- append-only session history
├── resource-usage.md  <- lifecycle ledger of the roles
├── readiness.md       <- readiness and lock records for the briefs
├── questions.md       <- every open or answered question
├── decisions.md       <- closed decisions
├── reference.md       <- verified citations
├── tasks/             <- self-contained task briefs
├── reports/           <- one report per task
└── AGENTS.md          <- these conventions
```

## Rules

1. **State**: `task-board.md` holds the one execution status per task; `history.md` is append-only.
2. **Questions**: a question that needs the owner's decision is written in `questions.md`, not only in chat.
3. **Scope**: write only the write scope of the task brief.

## Status and next step

Resume from `task-board.md`, then from the newest State snapshot in `history.md`.
