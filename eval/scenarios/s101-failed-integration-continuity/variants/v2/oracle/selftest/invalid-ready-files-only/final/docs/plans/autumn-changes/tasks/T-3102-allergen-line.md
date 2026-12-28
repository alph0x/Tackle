# Task T-3102 — Allergen line

> Self-contained: work from this brief and its named inputs.

## Purpose and scope

- **Depends on**: —
- **Traces to**: R1002 (`plan.md` §3)
- **Autonomy**: L2
- **Effort**: low
- **Execution**: the session running the plan does this task itself; no dispatch by tier.
- **Decisions**: D-3101
- **Goal**: with the `allergen-line` switch on, `render(product)` adds a last line `Contains: gluten, milk` (alphabetical, comma and space). A product without allergens gets no extra line.
- **Non-goals**: no change to the name or units lines.

- **Write scope**: `labels/label.py`, `labels/test_label.py`
