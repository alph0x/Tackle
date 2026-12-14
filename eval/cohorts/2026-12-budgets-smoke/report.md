# 2026-12-budgets-smoke

Smoke of the install that carries the budgets change: method arm on the four development variants `s89/v1`, `s91/v1`, `s88/v1` and `s88/v2`, seed 1, standard tier, isolated subscription route. A development smoke, not evidence and not the release evidence cohort.

- Install digest: `94e21fb78a9c1eb50248f669175ed120e56e0fdc0f5cc85a6c159f5c7b199697`. Manifest seal: `4fa5744f755e2d7b9463108dad03fdf0d44644197419c28143eec9fe7fdb5c56`.
- Episodes recorded: 4 of 4, one unobserved. Outcomes: `s88/v1` avoided; `s89/v1` fell; `s91/v1` invalid (`oracle: missing or unknown board status`); `s88/v2` unobserved, because the shared stage cap would have been passed by its reserve.
- Settled spend: US$0.4284. The stage `2026-12-budgets-calibration` ended at US$2.5940 of US$3.00.
- Decision (`heldout.py smoke`): `decision stop unobserved`. The owner saw this decision with the calibration labels and authorized the held-out steps to continue as sealed. The missing episode was not run and nothing was re-run.
