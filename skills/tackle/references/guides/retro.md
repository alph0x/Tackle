# Retro — initiative retrospective

Triggered by `retro [initiative]` or a natural phrase like "retro" / "how did it go". Retro
is optional: run it at initiative close or on demand as a clearly labelled partial retro. It
neither replaces RUN closure nor creates an autonomy loop.

**Principle: detection before judgment.** Mine `task-board.md` + `history.md` by grep/count first; use judgment only to distill the counts into lessons. For an unindexed archive, mining reads `history-archive.md` then `history.md`. For indexed segments use the validated chronological archive index from `context-lifecycle.md`, then the active history; never count checkpoints or summaries as original events. Missing/corrupt history makes affected metrics unavailable, never zero. Read-only over the selected task board, history and `decisions.md`; writes go where [Where results go](#where-results-go) lists them, starting with `docs/plans/<initiative>/retro.md` (instantiated from `references/retro.tmpl.md`).

## Metrics — mined, not remembered

Every metric carries a copy-paste recipe; the recipes live in the template's Metrics table. What each one measures:

- **Tasks by status** — count exact task rows and their Status field in `task-board.md`, using its declared schema.
- **Attempts over budget** — count `attempt N:` journal lines per task in `history.md` against the RUN card's fixed cap of three failed correction-validation cycles per task. Also counts `correction cycle N` and `correction N of M` lines (N ≥ 1) over `history-archive.md` (when present) and then `history.md`, skipping `### State snapshot` blocks; a count above three is flagged as over cap. Legacy line totals remain mining candidates, not authoritative shared Attempts. The recipe also emits located complete or partial structured correction facts from regular local reports and positive Markdown Source references. It prints an explicit metric n/a when those facts or uncertainty require reconciliation against originals; it never sums Cycle count or infers a budget exception. Legacy-only `none` means no matching lines in the scanned history. When `resource-usage.md` is absent and structured facts are reported, structured Attempts support is also `n/a` at `resource-usage.md`, never an observed zero or an inferred shared count. Run the shipped script `python3 -I <skill>/scripts/attempts_over_budget.py` with no arguments; the run needs the owner's authorization or a grant under script consent. Compare the script's sha256 with its manifest row in `scripts/README.md` before running it. A declined script reports `n/a: script not authorized`, a missing one `n/a: script missing` and a changed one `n/a: script hash differs from the manifest`; no case reports zero.
- **Blocked durations** — dates between the log entry that marks a task Blocked (legacy ⏸) and the entry that unblocks it. `Blocked on:` lines in State snapshots are excluded, so only real Blocked events count.
- **Reopened tasks** — `Complete → In progress` or legacy `🟢 → 🟡` transitions in `history.md` (regression-sweep reopenings included).
- **Comprehension debt** — tasks recorded Complete with no human review recorded in the log: mechanically done, humanly unread. High comprehension debt is a warning even when the board is all green.
- **Gate accuracy** — the gate recorded at intake (the first `Gate:` line of `plan.md`) vs actual effort (tasks completed, distinct sessions over the archive and history): Full-gate initiatives closed in ≤ 2 sessions are over-planning candidates; Lite-gate ones spanning 3+ sessions are under-planning candidates. Tasks completed reads `n/a` in Lite; undated `## ` headings are listed for review.
- **Exact-token coverage** — measured/eligible by metric and comparable scope, with `n/a` rows visible before any arithmetic.
- **Coverage-gated totals** — cohort totals and rankings only after 100% comparable coverage; otherwise report labeled observations and suppress the aggregate.
- **Coverage-gated recommendations** — tier/effort recommendations only after 100% coverage plus at least three like-for-like completed runs.
- **History growth** — lines per session entry, over `history-archive.md` and then `history.md` (recipe in `retro.tmpl.md`): resume cost compounds across every future session, unlike execution cost which is paid once per task; a rising trend routes narrative back to `decisions.md`/`reference-docs/`.
- **Fluency metrics** — report five fluency metrics for the initiative. Run the shipped script `python3 -I <skill>/scripts/fluency_metrics.py` with no arguments. The run needs the owner's authorization or a grant under script consent. Compare the script's sha256 with its manifest row in `scripts/README.md` before running it. A declined script reports `n/a: script not authorized`, a missing one `n/a: script missing` and a changed one `n/a: script hash differs from the manifest`; no case reports zero. The script excludes fenced blocks, HTML comments and `### State snapshot` blocks. These metrics inform; no rule, gate or threshold reads them.
  - **owner questions per Complete task** — count the `Q-` entries of `questions.md` (headings or table rows) over the Complete rows in the `Status` column of `task-board.md`. The count covers `questions.md` entries only, so a question asked elsewhere stays uncounted until recorded there.
  - **reconfirmations** — no record states a reconfirmation, so the line reads `n/a`.
  - **extension requests** — no record states an extension request, so the line reads `n/a`. A budget packet states why a task stopped, not a request.
  - **no-progress stops** — count the escalation packets with `reason: no-progress` in `history-archive.md` and `history.md`. The line also prints the total of recorded packets. The count covers recorded packets only, so it is a lower bound; without a packet the line reads `n/a`.
  - **first-try closing-lint failures** — no record keeps the first closing-lint result, so the line reads `n/a`.

## Lifecycle-first coverage

Read the v2 ledger before any token arithmetic. For every metric and comparable scope, print
`measured/eligible` plus a percentage; no eligible rows show as `0/N (0%)`, never as a
zero-over-zero denominator. Duration, attempts, rework, incomplete runs, verification outcomes
and task time-to-green stay useful at 0% exact telemetry coverage.

- At 0% exact-token coverage, report `0/N (0%)` and suppress token totals, shares, rankings and
  recommendations.
- Partial exact coverage may list labeled observations, but totals and rankings require 100%
  comparable coverage; mixed role/session scopes stay separate and unjoined.
- Tier/effort recommendations require 100% coverage, identical scope/source/semantics, and at
  least three completed like-for-like runs; otherwise label the result a hypothesis.

### Fixture recipe

Run the **Lifecycle coverage** row's command of the [retro template](../retro.tmpl.md) from a fixture workspace.

`Measured/Eligible` counts distinct `Run ID` role-instances that reached a terminal
event (`finish` or `observe-incomplete`); `duration` also needs a `finish` with `Outcome: success`
and a parseable start+finish `At` pair; `tokens` also needs a `scope: role` sidecar entry joined by
exact `run_id` with a numeric `input_tokens` or `output_tokens` (absent sidecar ⇒ `0` measured for every instance). `Result` is `M/E (P%)`,
`P = round(100·M/E)` rounded half up, printed as the literal `0/N (0%)` whenever `M = 0`, regardless
of `E`. The legacy `Point` column name (in place of `Task`) does not change any column's position.
The successful role finish must be externally observed; the recipe checks the recorded timestamp
shape, while its provenance remains the recorder's responsibility. `n/a`, `unknown` and malformed
clock text never make a duration measured. A validation-child end is not a role-terminal clock. Recorded clocks take the form `YYYY-MM-DDTHH:MM:SS[.fff](Z|±HH:MM)`; minute-only and space-separated clocks are unmeasured.

**Lite plans** (no `task-board.md`): the retro still runs — board-derived metrics report `n/a`; log-derived ones stand.

## Cost analysis

Mined from the exact-token recipe only after the coverage gate, never remembered; report the
`n/a`-row counts alongside any permitted totals, and `n/a` for the whole section when the
workspace has no `resource-usage.md`, the only ledger source; unexposed harness fields
stay `n/a`, never estimated. The close retro also reports the plan's disk footprint from the [footprint script](../../scripts/footprint.py): bytes still on disk, bytes removed and reserved residue per task, or `n/a` when the workspace has no scratch record.

### Conclusions

- **Top-consuming tasks vs their bindings** — only within a 100%-covered comparable cohort, rank permitted exact totals by task and compare each against its bound tier/effort.
- **Phase shares** — only within a 100%-covered comparable cohort, compare permitted PLAN / EXEC / RETRO totals; otherwise report the coverage gap instead of a share.
- **Cache-write-weighted cost** — where the harness exposed cache splits, a task heavy on `cache_write` vs `cache_read` costs more under the harness's own documented cache-read/cache-write cost ratio; rank by `cache_read`/`cache_write` parity, not by input+output throughput alone.

### Recommendations

- **Downgrade candidates** — tasks whose actual work matched a lower tier/effort than bound (few tokens on an expensive binding): propose the cheaper binding for the next plan of that shape.
- **Recurring shapes worth re-defaulting** — shapes that consistently consume above or below their role default effort: candidates for the role→effort defaults in `team.md`.
- **Duration outliers vs bound effort** — tasks whose `duration_ms` sits well above their bound effort's norm (or `compactions`/`context` spikes) are candidates for re-binding or re-decomposition; a long, compacting task bound `low` signals under-scoped work.

## What worked / what didn't / lessons

Distill from the metrics plus the log's Decisions and Blockers sections, one line each. A lesson must be actionable by a future plan ("gate X earlier", "the attempt budget was too low for tasks shaped like Y"), not a platitude.

<a id="profile-candidates-learning-loop"></a>
## Preferences and lessons candidates (profile learning loop)

The learning loop is the only mechanism that lets Tackle adapt to a user or project: opt-in, per
scope, never silent. Lessons must identify an observed cause and a future action; an unsupported
opinion never becomes a global rule.

### Opt-in (asked once per scope)

At the first learning opportunity, ask per scope:

- **Both scopes** if neither `~/.tackle/user-profile.md` nor `.tackle/profile.md` exists.
- **Project only** if the user profile already exists and is enabled.

A "no" writes the disabled stub (`Evolution: disabled (YYYY-MM-DD)`) in the relevant profile file and is never re-asked; the user can flip it later by enabling evolution or deleting the file.

### Distilling candidates

Mine these sources during retro:

- `decisions.md` deltas vs recommended defaults (recurring overrides).
- `history.md` attempt-journal lines that exceed the budget or show no-progress.
- Reopened tasks (`🟢 → 🟡`) in `history.md`.
- Escalation packets from `history.md`.
- `verify` findings that recurred across tasks.

Present candidates as a batch. Each candidate must include:

- A hypothesis or directive entry, with a stable `id` (`H01`, `A01`, ... — never a task, decision or
  question shape (`[PTDQRCM]-?[0-9]{2}`), and never the workspace slug).
- The mined evidence for or against it, as this initiative's own `observations` item
  (`<initiative>:✓|✗@<date>`) — never a number chosen by the agent or the user.

### Confidence is computed, never proposed

No step in this workflow asks a human or agent to pick or type a numeric confidence. Every entry's
`confidence` is the Wilson score interval's lower bound (z=1.96), derived only by counting that
entry's own `observations` list: `k` is its ✓ count, `n` is `k` plus its ✗ count (a legacy `null`
observation, and an `assumed` acceptance with no mined support, are excluded from both). The shipped
[script](../../scripts/retro_confidence.py) performs this computation, the retirement check two paragraphs down, and reads all
three legacy shapes a profile may still carry; nothing here reimplements it independently.

Run it as `python3 -I <skill>/scripts/retro_confidence.py <profile-path>`, with the owner's explicit authorization or
under a grant in [script consent](../../scripts/README.md#consent), to print `<id> N M n confidence status` for every
Hypotheses/Directives entry, one line each, old and new format alike, and exit 0. Without exactly one argument it exits 2 with a
usage line, and an unreadable path ends with the error. An entry with only `assumed`
acceptances and no checked observation prints `confidence: n/a`, excluded from Top-K/ranking until
`n ≥ 1`. The comparison against `0.3` always uses this raw, unrounded value; a rounded display never
feeds back into it.

### Confirming and writing

Everything is batch-confirmed by the user before writing. Never append to a profile without an explicit "yes".

For each separately confirmed candidate:

- Update counters from the intake tally line, reading it by id:
  `profile proposals: <id>✓ accepted [, <id>✓ accepted ...]; <id>✗ overridden [, <id>✗ overridden ...]`.
- An accepted suggestion appends a real `observations` item only when this retro's own mining (the
  Distilling candidates sources above) independently surfaced supporting or contradicting evidence
  for *this* hypothesis in *this* initiative; a bare acceptance with no such mined support is
  recorded `assumed` instead (kept for audit, never counted toward `N`/`M`/`n`, never moving the
  computed confidence). Two mined observations from the same initiative for the same hypothesis
  count once.
- If ✗ ≥ 3 and the entry's *computed* confidence (its Wilson lower bound, raw and unrounded) is
  < 0.3, set `status: retired` (kept, never deleted).
- If a project hypothesis is confirmed in ≥ 2 repos, propose promoting it to the user profile (ask again).

### Directives

Propose retirement or supersession of incompatible hypotheses without rewriting history. Intake already excludes them from defaults; pending cleanup never blocks implementation. One isolated observation stays a hypothesis, not a mandatory global rule.

Recurring failure evidence may propose a `directive:` entry (C-20). A directive targets a named template or guide section and is considered at instantiation only when applicable and compatible with the current authority order. Project directives outrank user directives. A directive whose target section no longer exists is flagged **stale** for re-confirm-or-retire. When the failure evidence is a repeatable mid-session action (a commit message, a push, a release step), distil the directive with an `applies_to:` tag naming that action moment — instantiation-time application never reaches an action taken 30 sessions after intake (taptopaykit-integration A1: a commit-format directive written session 23, violated session 35).

### Opt-out anytime

The user can stop evolution at any moment, per scope, in any phrasing, in two modes:

- **Pause**: flip the header to `Evolution: disabled (YYYY-MM-DD)`. Counters are kept; re-enabling resumes them.
- **Purge**: delete the profile file entirely. The next learning opportunity may re-ask for opt-in.

Both take effect immediately.

<a id="plan-archetype-candidates-learning-loop"></a>
## Plan reference plan candidates (learning loop)

At initiative close, consider whether the plan itself is worth distilling into `.tackle/archetypes/` or `~/.tackle/archetypes/` — matching whichever scope the profile candidate above came from (format: `references/archetypes/README.md`).

### Eligibility

Offer extraction only when **the decomposition held**: no major replans and no D-xx rewrites of the task/edge graph after intake — tasks closed against the planned graph. A plan substantially re-shaped mid-flight has no stable skeleton to distill; skip without asking.

### Extraction template

One reference plan file per skeleton: `.tackle/archetypes/<name>.md` or `~/.tackle/archetypes/<name>.md` with the sections the README fixes — name + one-line summary, task list, edge pattern, wave shape, trap warnings, provenance (this initiative, retro link). Mine the graph from `plan.md`/`task-board.md`; mine trap warnings from attempt journals and reopened tasks; judgment only names and summarizes.

### Confirming and writing

Everything is batch-confirmed by the user before writing — present the reference plan candidate alongside the profile-candidate batch, never write it silently. Only the `retro` workflow writes reference plans.

<a id="seed-proposals-learning-loop"></a>
## Seed proposals (learning loop)

The retro also proposes additions, updates and closures for the host repository's seeds, `docs/seeds/<name>.md`. A seed holds a product change; a profile holds agent behavior.

### Sources

- Lessons that need a product change: a shipped text, script or template that misled a role or cost a correction cycle.
- Seeds already in the folder, including the open items of the intake list `docs/seeds/pending-skill-fixes.md`, checked against this initiative's evidence.

A lesson goes to one place. A lesson that changes how the agent or coordinator behaves is a profile candidate. A lesson that needs a product change is a seed candidate. A lesson is never proposed to both.

Seed proposals do not depend on the profile opt-in. An owner who declined profile evolution still sees them. A "no" to a seed candidate never changes a profile header, and the reverse.

### Batch fields

List each candidate in the same batch as the profile and archetype candidates. Each candidate states:

- **Action**: add, update or close.
- **Seed**: the path.
- **Problem**: what the product gets wrong.
- **Evidence**: mined from this initiative, by reference.
- **Relation to existing seeds**: the matched seed, or none.
- **Closure proof**: for a close only.
- **Owner answer**: pending, yes or no.

With no candidate, the retro states `none` and asks no question.

### Matching

Read the seed folder before proposing. Match the problem, not the title, and cite the matched seed. A match proposes an update or a closure, never a duplicate addition.

The retro proposes a candidate that matches a closed seed (status SHIPPED or equivalent) only as an update that reopens it. It cites the new failure as evidence.

The retro reports a seed without a status line and leaves it unedited. The intake list carries no status line: its items move between `## Open` and `## Shipped`.

### Closure proof

A closure cites a revision and a check. The revision is a commit or tag. The check is a passing test, or the `path:line` of the shipped text. The retro proposes no closure without proof.

### Confirming and writing

Confirm each seed candidate apart. No seed file changes before the explicit yes for that candidate. Silence is not a yes. The retro never asks about a declined candidate again in the same retro.

The retro writes a seed only after the owner's yes for that candidate, never as a side effect. The deliberate seed writes that other workflows already name stay unchanged.

- **Addition**: a new file with a title, then `Status: parked …` with the initiative and date. Its sections are Problem, Evidence and Relation to existing seeds.
- **Update**: append dated evidence, or change the status line.
- **Closure**: replace the status line with `Status: SHIPPED in <release> (<date>; proof: <revision>, <check>)`. In the intake list, the closure moves the item from `## Open` to `## Shipped`.

### Folder and privacy

The retro reports a repository with no seed folder. Creating the folder needs its own yes, and the ignore question of the [scaffold guide](scaffold.md) applies. Never skip it silently.

The seed folder follows the host repository's ignore decision. State whether the target folder is ignored. When it is tracked, a proposal cites evidence by reference only (initiative slug, metric value, rule id) and copies no private plan text.

A retro written from an older template has no seed section; treat it as `none`.

## Owner decisions and mechanism review (decision-first retro)

Mine first, as the principle above says; then open the retro with the owner's decisions. This section adds lines only: no Metrics recipe, rule or table row changes.

### Decisions first

The retro opens with the owner's decisions, before the Metrics: each states in plain language what changed, why it matters, what is uncertain and the recommended choice, and ids, hashes, revisions and paths go only in the evidence appendix.

Write each decision for an owner who has not opened the plan. Use ordinary words, say what happens in practice after a yes and what it costs or risks, and keep ids, hashes, revisions, paths and reproduction detail out of the decision text. Order the entries by consequence, the most consequential first. Each entry has these fields:

- **What changed**: what is different now, in plain words.
- **Why it matters**: the practical effect of a yes, with its cost or risk.
- **What is uncertain**: what the evidence does not show, or nothing material.
- **Recommendation**: the recommended answer and the alternative, as the [communication contract](communication.md) asks.
- **Kind**: one of the four kinds below.
- **Owner answer**: pending, yes or no.
- **Evidence**: the number of its entry in the evidence appendix.

With no decision, the retro states `none` and asks no question. The evidence appendix is the template's last section: for each numbered decision, the ids, hashes, revisions and paths it cites, so the owner can verify a claim without those details in the way of the decision.

### Kinds and consent

Each decision names one kind: project learning, user preference, reversible cleanup or permanent deletion, and each kind is confirmed apart from the others.

- **Project learning**: a lesson the project keeps. It is recorded only after the owner's yes, as the sections above say.
- **User preference**: a preference that applies to every project. It is written to the user profile only after the owner's yes.
- **Reversible cleanup**: removal of something that can be recreated from what is kept. Name what is kept and how to recreate it.
- **Permanent deletion**: removal of something that cannot be recreated, such as the only copy of a patch. Removing anything whose recreation path is not named is a permanent deletion, not a cleanup.

Each permanent deletion is confirmed on its own, and the confirmation names what cannot be recovered. Nothing is deleted before that yes.

A request for explanation is answered and leaves every answer pending: it grants no consent, and silence is not a yes. Answer the question, then say that the decision is still pending.

### Counts

A count reported under an earlier rule stays as recorded; a recount under a later rule is labelled as a recount and shown beside the recorded count. This section adds no counting rule: cite each count with its record, and show a recount only once its rule is adopted.

### Mechanism review

For each mechanism the initiative exercised, ask whether it ran, whether its output was correct and whether it would be missed, answering from mined evidence or `n/a` with the missing source, and a no opens an evidence question and a seed candidate and never removes or weakens a rule.

Use one table with the columns Mechanism, Did it run?, Was its output correct?, Would we miss it? and Evidence question. A question that no record answers reads `n/a` and names the missing source; never infer a count to fill it. A no is a question about evidence and, through the seed section above, a candidate for the owner to confirm apart. Nothing is deleted, disabled or reworded because of a no.

A retro written from an older template has no decision, mechanism or appendix section; treat each as `none`.

Review affected tests, code and prose using the [redundancy review](testing.md#redundancy-review), and carry its candidate dispositions into the existing retro.

## Where results go

- `docs/plans/<initiative>/retro.md` in the initiative workspace, one per initiative (a partial
  retro overwrites the previous partial; the close retro is final), plus one `history.md` entry
  noting the retro ran, with the Metrics values as its evidence.
- `.tackle/profile.md` (project scope) or `~/.tackle/user-profile.md` (user scope), per
  batch-confirmed profile candidate.
- `.tackle/archetypes/<name>.md` (project scope) or `~/.tackle/archetypes/<name>.md` (user scope),
  per batch-confirmed reference plan candidate.
- `docs/seeds/<name>.md` in the host repository, per batch-confirmed seed candidate.

All of the above are outside the installed skill; none is a write under the install tree. Report
the useful findings and pending consent concisely per the communication contract — link to
`retro.md`, don't paste it.

## Shared session measurement

Report available usage once per distinct cited session, with measured and eligible sessions for each field. Keep role coverage separate.

Run this recipe from the plan workspace. The optional telemetry file supplies measured values. Each field has a numerator, denominator and percentage. An empty denominator has no percentage. An unavailable or conflicting field remains unmeasured. The report names unmapped finishes separately. An explicit session citation stays known without telemetry. A bare ID needs a matching session observation; without it the finish stays unmapped.

```sh
python3 -I -B - <<'PYTHON'
import json
import math
import os
import re
import stat
from collections import defaultdict

FIELDS = ("input_tokens", "output_tokens", "reasoning_tokens", "cache_read_tokens",
          "cache_write_tokens", "requests", "tool_calls", "compactions", "context_tokens", "cost")
SESSION = re.compile(r"session\s+([^\s;]+)(?:\s*;(.*))?", re.I)
MISSING, CONFLICT = "unavailable", "conflicting observations"


def fixed_bytes(name):
    if not hasattr(os, 'O_NOFOLLOW') or not hasattr(os, 'O_NONBLOCK'):
        raise OSError('safe file reads are unavailable')
    with os.fdopen(os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f:
        if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
            raise ValueError("expected a regular file")
        return f.read()


def cells(line):
    body = line.strip().removeprefix("|")
    if body.endswith("|") and not body.endswith(r"\|"):
        body = body[:-1]
    return [c.strip().replace(r"\|", "|") for c in re.split(r"(?<!\\)\|", body)]


def finish_sources(text):
    lines = text.splitlines()
    for i, line in enumerate(lines[:-1]):
        header = cells(line)
        if not {"Run ID", "Event", "Source"} <= set(header) or not {"Task", "Point"}.intersection(header):
            continue
        sep = cells(lines[i + 1])
        if len(sep) != len(header) or not all(re.fullmatch(r":?-+:?", c) for c in sep):
            continue
        if len(set(header)) != len(header):
            raise ValueError("duplicate lifecycle columns")
        for line in lines[i + 2:]:
            if not line.lstrip().startswith("|"):
                break
            row = cells(line)
            if len(row) != len(header):
                raise ValueError("incomplete lifecycle row")
            if row[header.index("Event")] == "finish":
                yield row[header.index("Source")]
        return
    raise ValueError("v2 lifecycle table unavailable")


def session_observation(rec):
    if not isinstance(rec, dict) or rec.get("schema") != "tackle-observability-telemetry/1":
        raise ValueError("unknown observation")
    if rec.get("scope") != "session":
        return None
    sid, metrics = rec["scope_id"], rec["metrics"]
    if not isinstance(sid, str) or not sid.strip() or sid == "n/a" or not isinstance(metrics, dict):
        raise ValueError("invalid session observation")
    if "run_id" in rec and (not isinstance(rec["run_id"], str) or not rec["run_id"].strip()):
        raise ValueError("invalid run id")
    collector = rec.get("collector")
    if any(not isinstance(rec.get(key), str) or not rec[key].strip() or rec[key] == "n/a"
           for key in ("collector", "captured_at", "source")) or not rec.get("provenance") or rec["provenance"] == "n/a":
        raise ValueError("missing observation envelope")
    values = {}
    for field in FIELDS:
        value = metrics.get(field, "n/a")
        if value == "n/a":
            continue
        if type(value) not in (int, float) or value < 0 or (type(value) is float and not math.isfinite(value)):
            raise ValueError("invalid metric")
        currency = metrics.get("currency") if field == "cost" else None
        if field == "cost" and (not isinstance(currency, str) or not currency or currency == "n/a"):
            continue
        basis = json.dumps(rec.get("provenance"), sort_keys=True) if field == "cost" else None
        values[field] = (collector, currency, value, basis)
    return sid, values


def observations():
    for name in ("resource-usage.telemetry.jsonl", "usage.telemetry.jsonl"):
        try:
            data = fixed_bytes(name)
            break
        except FileNotFoundError:
            continue
    else:
        return {}, "absent"
    result = defaultdict(lambda: defaultdict(set))
    damaged = False
    for line in data.splitlines():
        if not line.strip():
            continue
        try:
            obs = session_observation(json.loads(line.decode("utf-8")))
        except (ValueError, KeyError, TypeError):
            damaged = True
            continue
        if obs is not None:
            sid, values = obs
            fields = result[sid]
            for field, value in values.items():
                fields[field].add(value)
    if damaged:
        return result, "partial" if result else "unavailable"
    return result, "read"


try:
    sources = list(finish_sources(fixed_bytes("resource-usage.md").decode("utf-8")))
except (OSError, UnicodeError, ValueError, KeyError, TypeError):
    print("Session report unavailable: missing, unreadable or malformed input.")
    raise SystemExit

try:
    observed, telemetry_status = observations()
except (OSError, UnicodeError, ValueError, KeyError, TypeError):
    observed, telemetry_status = {}, "unavailable"

cited, unmapped = set(), 0
for source in sources:
    tag = SESSION.fullmatch(source)
    if tag and tag[1] != "n/a" and not any(SESSION.fullmatch(note.strip()) for note in (tag[2] or "").split(";")):
        cited.add(tag[1])
    elif not tag and source in observed:
        cited.add(source)
    else:
        unmapped += 1

rows, coverage = {}, defaultdict(int)
for sid in sorted(cited):
    row = {}
    for field, values in observed.get(sid, {}).items():
        if len(values) == 1:
            collector, currency, value, _ = next(iter(values))
            row[field] = {"value": value, "collector": collector}
            if currency is not None:
                row[field]["currency"] = currency
                row[field]["qualification"] = "Source-reported amount; comparability unverified."
            coverage[field] += 1
        else:
            row[field] = CONFLICT
    rows[sid] = row or MISSING
measured = sum(isinstance(row, dict) and any(isinstance(v, dict) for v in row.values()) for row in rows.values())
print(json.dumps({"telemetry": telemetry_status, "measured_sessions": measured, "known_sessions": len(cited),
                  "coverage": {f: [coverage[f], len(cited)] for f in FIELDS},
                  "coverage_percent": {f: ((200 * coverage[f] + len(cited)) // (2 * len(cited))
                                            if cited else None) for f in FIELDS},
                  "unmapped_finishes": unmapped, "sessions": rows}, sort_keys=True))
PYTHON
```
