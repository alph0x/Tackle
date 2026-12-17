# reference-docs — owner-supplied copies

> **Optional (any gate, but usual at Full).** Create `reference-docs/` only when the owner
> supplies copies of material the plan depends on that lives OUTSIDE this repo — a sibling repo's
> source, specifications, diagrams, a prior initiative's rules or resolved Q&A. The point: the
> workspace stays **self-contained even if the source branch moves or the sibling repo is
> unavailable**, so a cold agent (or one on a different machine) can still resolve every task.

**Provenance**: {{source the owner named}}, branch `{{branch}}`, supplied **{{YYYY-MM-DD}}**.
These are **READ-ONLY** — never edit them here. If the source evolved and it matters, ask the
owner for a fresh copy and note it in `../history.md`. Live paths (prefer them when both exist) are in
`../reference.md`.

## Copy header (staleness tracking, lint row 15)

Every copy under `reference-docs/` carries a first-line header:

```
captured: YYYY-MM-DD
```

the date the owner supplied the copy. Lint row 15 (`references/guides/lint-spec.md`) flags any file whose `captured:` date is older than the staleness window — default **14 days**, workspace-overridable via `Reference staleness window: N` in the workspace `AGENTS.md` (warn severity). Files without the header are skipped by the check. **Fix path:** ask the owner for a fresh copy and update `captured:` (the file stays READ-ONLY otherwise — never edit content in place).

## Index (what's here → who uses it)

| Folder / file | Contents | Used by |
|---|---|---|
| `{{source-copies/...}}` | {{the proven contract shapes / domain types the design derives from}} | {{T-0x · spec §y}} |
| `{{diagrams/}}` | {{visual references — sequence/flow/wireframe}} | {{T-0x · spec §y}} |
| `{{guardrails/}}` | {{rules/lint adopted from a prior review}} | {{AGENTS rules · all tasks}} |
| `{{docs/}}` | {{curated external/vendor knowledge, error catalogs, resolved external Q&A}} | {{T-0x}} |

## Reading hints

- {{Start with X for the full picture, then Y before touching T-0n.}}
- {{Which diagram pairs with which spec section / task.}}
