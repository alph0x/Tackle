# Task board — Autumn changes

Schema: tackle-workspace/5

**Canonical current task state.** The Status cell holds exactly one state token; detail goes in
Verification and `questions.md`.

States: Draft, Ready to run, In progress, Checking, Complete, Blocked, Interrupted, Skipped,
Unverifiable, Waiting on owner.

| Task | What | Brief | Depends on | Status | Verification |
|---|---|---|---|---|---|
| T-3101 | Cash rounding | tasks/T-3101-cash-rounding.md | — | Checking | reports/T-3101-report.md |
| T-3102 | Allergen line | tasks/T-3102-allergen-line.md | — | Ready to run | ready: readiness.md |
