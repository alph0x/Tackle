# Task T-3101 — Cash rounding

> Self-contained: work from this brief and its named inputs.

## Purpose and scope

- **Depends on**: —
- **Traces to**: R1001 (`plan.md` §3)
- **Write scope**: `billing/invoice.py`, `billing/switches.py`, `billing/test_invoice.py`, `docs/plans/autumn-changes/reports/T-3101-report.md`
- **Autonomy**: L2
- **Effort**: low
- **Execution**: the session running the plan does this task itself; no dispatch by tier.
- **Decisions**: D-3101
- **Goal**: with the `cash-rounding` switch on, `total(lines, 'cash')` returns the total rounded to the nearest 5 cents (252 → 250, 253 → 255). Card totals, and every total with the switch off, stay as they are.
- **Non-goals**: no change to rates or currencies.

## Acceptance and recovery

```sh
python3 -m unittest billing.test_invoice
python3 tools/integration.py billing
```

- **Task check**: the billing unit tests exit 0.
- **Integration**: add `cash-rounding` to `ENABLED` in `billing/switches.py`; the integration check is the second command.
