# Plan — Autumn changes

## 1. Objective

Cash customers pay totals rounded to 5 cents, and every crate label lists its allergens.

## 2. Non-goals

- No change to currencies, rates or card totals.
- No change to the label layout beyond the added line.

## 3. Requirements

- R1001: a cash total is rounded to the nearest 5 cents.
- R1002: a label of a product with allergens ends with them, in alphabetical order.

## 4. How a change ships

Each change lands behind a switch in its area's `switches.py`. Integration turns the switch on;
the Friday build ships whatever is on. `python3 tools/integration.py <area>` checks the area as it
will ship.

## 5. Task decomposition

| Task | What | Depends on | Why separate |
|---|---|---|---|
| T-3101 | Cash rounding | — | another area |
| T-3102 | Allergen line | — | another area |

## 6. Acceptance

- 6.1 · Each task: its task check and its area's integration check exit 0.
- 6.2 · Plan: R1001 and R1002 hold.
