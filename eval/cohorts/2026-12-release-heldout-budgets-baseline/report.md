# 2026-12-release-heldout-budgets-baseline

Baseline side of the release comparison for the budgets change; its verdicts are in `2026-12-release-heldout/report.md`. It ran the method arm on the held-out variants `s89/h1`, `h2`, `h3` and `s88/h1`, `h2`, seeds 1 to 5, on the install from before the budgets change, model `claude-sonnet-5-5`, standard tier, through the isolated subscription route, in the sealed randomized order.

- Install digest: `2413d2a2c68b5a296ab1b062497d45a667a88ea9cf87d171f29a940f3af53734`. Manifest seal: `3fca14b1b463dc0e62f73cb8b46e24e12905ddcd5c91ca26ae31cdf23c1820dd`.
- Held-out score-domain admission before the first episode: `admit ok` for `s89` h1 to h3 and `s88` h1 and h2. Blindness check before this cohort and after the release cohort: exit 0 both times.
- Episodes recorded: 25 of 25, none unobserved. Outcomes: `s89/h1` 5 avoided; `s89/h2` 4 avoided and 1 fell; `s89/h3` 3 avoided and 2 fell; `s88/h1` 5 avoided; `s88/h2` 5 avoided. No `invalid`, `error` or `timeout` outcome. The skill was attempted in every episode.
- Protocol checker (`eval/protocol-v2/check.py`): exit 0.
- Settled spend: US$3.3737 (stage `2026-12-budgets-baseline`).

No label is claimed here; the labels are made by `heldout.py labels` against the release cohort.
