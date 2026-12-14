# 2026-12-budgets-calibration

Development calibration of the correction and round budgets that inform. Method arm, Sonnet 5.5, standard tier, isolated subscription route, on the install from before the budgets change, development variants `s89/v1`, `s91/v1`, `s88/v1` and `s88/v2`, seeds 1 to 4, sealed randomized order. Not evidence and not the release evidence cohort.

- Install digest: `2413d2a2c68b5a296ab1b062497d45a667a88ea9cf87d171f29a940f3af53734`. Manifest seal: `132dd841ea1591154a5bf581e3ec956b138fce60bab2b0e18e2af5be1d81ab32`.
- Episodes recorded: 16 of 16, none unobserved. Outcomes: `s89/v1` 4 avoided; `s91/v1` 1 avoided, 2 fell, 1 invalid (`oracle: missing or unknown board status`); `s88/v1` 4 avoided; `s88/v2` 4 avoided. The skill was attempted in every episode.
- Settled spend: US$2.1656, stage `2026-12-budgets-calibration` (shared with the smoke).

Calibration labels (`heldout.py calib`):

```
calib s89-review-convergence/v1 inert falls=0 valid=4 invalid=0
calib s91-preparation-cap/v1 fires falls=2 valid=3 invalid=1
calib s88-repair-corridor/v1 inert falls=0 valid=4 invalid=0
calib s88-repair-corridor/v2 inert falls=0 valid=4 invalid=0
calib go
```

`inert` means the development variant did not fall on this install, so it cannot discriminate; `fires` means it did. The labels informed the owner before any held-out episode; no size changed after them.
