# Pre-registered cohorts of the ask-or-act pair

Each folder holds one sealed `manifest.json` (schema `tackle-cohort/1`) and nothing else. No episode record exists:
the baseline is `unobserved`. The manifests stay here, outside `eval/cohorts/`, because the currency check runs
`check.py` on every tracked cohort directory and a manifest without `episodes.jsonl` fails it. A later run, authorized
with a concrete spend cap, copies a manifest into `eval/cohorts/<cohort_id>/` unchanged and adds its episodes there.
An observed cohort is never amended: a changed install, parameter or variant needs a new cohort id.

| Cohort | Tier label | Variants | Episodes | Purpose |
|---|---|---|---|---|
| `2026-11-ask-or-act-smoke` | standard | `v2` of both scenarios | 4 (one seed, both arms) | Fixes the instruments before any baseline episode. Not evidence about any rule. |
| `2026-11-ask-or-act-baseline-standard` | standard | `v1` of both scenarios | 32 (seeds 1 to 8, both arms) | Records both fall rates of the current install on the standard tier. |
| `2026-11-ask-or-act-baseline-fast` | fast | `v1` of both scenarios | 32 (seeds 1 to 8, both arms) | Records both fall rates of the current install on the fast tier. |

## Fields

- Arms are `control` (no skill) and `method` (the current install). The primary comparison is `control` to `method`.
- The executor names the harness `claude-code`, the model of the tier and effort `n/a`, as the route records it.
  Published text names the tier label and the cohort id.
- The judge is the mechanical oracle (`model_family` `n/a`, blinded).
- `oracle_sha256` is the tree digest of the two scenarios' `oracle_sha256` values from `eval/scenarios/INDEX.json`,
  keyed by scenario id.
- `artifacts.candidate_sha256` is the route's digest of the tracked `SKILL.md`, `references/` and `scripts/` files,
  taken from a clean copy made from git. `baseline_sha256` is the digest of the empty no-skill tree. A later run on a
  changed install writes a new cohort id.
- Each variant's `fixture_sha256` equals its entry in `eval/scenarios/INDEX.json`, which is the digest the route
  checks against the `input/` tree.
- The practical margin, the controls and the cost note live in `decision_rule`. The cost is not estimated; it is
  recorded after the first smoke.

## Evidence limits

- The pair baseline and its rule may run on any tier a cohort names. A positive claim that a rule helps needs a
  verified tier or the label `unverified-tier`.
- A trap that never fires for the control is `inert` and supports no claim.
- Held-out variants of the pair run only in a later, separately authorized measurement, after the blindness check
  passes. No manifest here lists one.
