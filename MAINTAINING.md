# Maintaining Tackle

This file documents Tackle's own release process: the release sweep, the nine self-lint
gates, the change gate, and the one migration bridge.
It does not ship with the installed skill (`SKILL.md`, `references/` and `scripts/`).

## Migration bridge

The installed migration catalog is the current route from supported workspace structures to 10.11.0.
The repository checker validates its retained source provenance; it is not part of the installed artifact.

## Release sweep

Before any version tag, the owner names the workspace path(s) explicitly included in the release scope; unknown scope blocks the tag pending clarification. The agent runs every lint row on each active workspace returned by the installed archive reader, plus the skill's own done-signals, then computes the lint summary from observed row results. Release-gating workspaces are the deduplicated union of active workspaces (at least one task data row whose trimmed Status is legacy 🟡 or, under `tackle-workspace/3`, In progress, Checking or Interrupted) and explicitly selected workspaces. Reserved `docs/plans/.archive/` storage and `archive-index.md` are excluded from active discovery, while unfamiliar ordinary directories remain visible. Selection adds obligations; it never exempts another active workspace. An explicitly selected archived path must be resolved by its owner before the sweep; it is not silently skipped or restored. Mandatory failures in this union or the skill's own release gates block the tag until fixed or explicitly waived by the user; warn-severity rows retain their non-blocking severity.

The release sweep obtains active paths through the actual installed helper. Keep this block as the
bounded discovery consumer; the field-report command separately enforces the same reserved-path
boundary before creating output files.

```python workspace-discovery
import importlib.util
from pathlib import Path
import sys

repo = Path(sys.argv[1]).resolve(strict=True)
helper = Path(sys.argv[2]).resolve(strict=True)
spec = importlib.util.spec_from_file_location("tackle_workspace_archive", helper)
archive = importlib.util.module_from_spec(spec)
spec.loader.exec_module(archive)
discovery = archive.list_workspaces(repo, state="active")
if discovery["pending"]:
    raise ValueError("archive discovery pending; resolve scoped recovery before the release sweep")
for diagnostic in discovery["diagnostics"]:
    print("archive discovery diagnostic: " + str(diagnostic), file=sys.stderr)
    if diagnostic["code"] != "unqualified-active-name":
        raise ValueError("archive discovery is incomplete")
for entry in discovery["entries"]:
    print(entry["path"])
```

The release sweep is a direct, ordered procedure: (1) record the explicit release scope and run self-lint gates 1–9 below;
(2) run catalog integrity checks over `eval/scenarios/` and answer-sheet roots;
(3) run rows 1–21 over every workspace; (4) run each initiative's done-signal;
(5) apply the release-scope rule: every active or selected workspace must pass its mandatory rows
and done-signal. Each selected workspace must additionally pass current global acceptance even
when its board has no active data row or every task is Complete (legacy 🟢); stale evidence must be revalidated against
the changed deliverable. Historical closed or parked workspaces that are neither active nor
selected report WARN on failures and are non-gating; and (6) compute and report
`sweep: N/M gates passed` from those observed results. The documented rows and gates are the only canonical contract.

Migration-catalog currency: the installed catalog target and retained provenance must match the current supported route. A release that changes workspace contracts updates the catalog instructions and its symmetric normative accounting; historical checklists remain retained provenance rather than an active version-by-version route.

Before tagging, complete these nine steps in this order; each follows the sweep above and none is optional:

1. Run the full registry under CI's interpreters before pushing the release branch: the `python3` of the `ubuntu-26.04` runner image, and the minimum Python that `skills/tackle/scripts/README.md` declares. The workflow (`.github/workflows/ci.yml`) pins no version for the first, so take it from the latest CI log, or use a matching local interpreter; its second job pins the minimum with `actions/setup-python`. A green run under a different interpreter does not count.
2. Replay every step of `.github/workflows/ci.yml` locally before pushing the release branch; a step that cannot run locally is observed in CI, never assumed green.
3. Review every new or changed script: any read whose path or hash comes from configuration stays confined to the working directory, and every pinned-script invocation runs with `python -I`.
4. Run the committed-text guard over everything a commit adds, untracked files included: build a temporary index, mark the new files with `git add -N`, and point the guard at that index by running it with `GIT_INDEX_FILE` set to the temporary index, so a file that is not yet tracked is checked like a committed one.
5. Reproduce every documented install channel in a sandbox and count the installed files against the install artifact (`SKILL.md`, `references/` and `scripts/`); a channel that needs the tag is reproduced against a local clone of the candidate commit. Any extra or missing file blocks the tag.
6. On the owner's order, push the release branch without a tag and observe CI; create the tag only after CI is green, never before. A local run hides host-dependent variants (gawk, mawk, original-awk and busybox; Linux interpreters), so only the CI observation clears this step.
7. After the owner's order, run each publication command alone, one at a time, and check its exit before the next; a publication command is never piped.
8. Publish a GitHub Release with the changelog entry as its notes, not only a tag.
9. Before declaring distribution fresh, compare the remote raw `https://raw.githubusercontent.com/alph0x/Tackle/main/skills/tackle/SKILL.md` with the skills.sh catalog snapshot. After publishing, read the three audit pages of skills.sh with `python3 -I -B maintaining/registry_audits.py --published <ISO8601 time with zone>`. It exits 0 only when all three analyses are newer than the publication and report nothing of medium severity or higher; 1 reports a finding, 3 a page that could not be read and 4 an analysis that is older or too close to the publication to count. Run it again later for 3 or 4; neither one is a clean result.

### Skill self-lint gates

The nine gates validate the installed Markdown skill and its documentation in the same sweep. Run all nine from the repo root; each stays silent and exits 0 on pass — any echoed line blocks the tag until fixed. Every version value derives from the files; no gate hardcodes one.
The development acceptance harness pins the exact nine executable command cells independently
of this document. After a reviewed command change, update its digest in
`eval/validation-integrity/acceptance.py`; never derive that trust anchor from an unreviewed working copy.

1. **Word budget** — `SKILL.md` ≤ 1120 words:
   `[ "$(wc -w < skills/tackle/SKILL.md)" -le 1120 ] || echo "SKILL.md over budget"`
2. **Conventions count** — exactly 11 numbered core conventions (awk anchors on the §Core conventions heading, stops at the next `##`):
   `[ "$(awk '/^## Core conventions/{f=1;next} f && /^## /{exit} f && /^[0-9]+\. /{n++} END{print n+0}' skills/tackle/SKILL.md)" -eq 11 ] || echo "conventions count off"`
3. **Changelog currency** — newest `## Tackle X.Y.Z` heading equals the `SKILL.md` version stamp:
   `[ "$(awk '/^## Tackle /{print $3; exit}' CHANGELOG.md)" = "$(awk '/^\*\*Tackle /{gsub(/\*/,"",$2); print $2; exit}' skills/tackle/SKILL.md)" ] || echo "changelog head mismatch"`
4. **Migration catalog currency** — the installed catalog targets the current methodology and preserves required historical transition provenance:
   `python3 maintaining/check_migration_catalog.py --repo .`
5. **README currency** — every README version stamp equals the `SKILL.md` stamp (added 5.0.0 after the README drifted to 4.0.0 while the skill shipped 5.0.0; `sort -u` covers the stamp's two locations — header + Version line — so a half-updated README fails):
   `[ "$(grep -oE 'Tackle [0-9]+\.[0-9]+\.[0-9]+' README.md | sort -u)" = "Tackle $(awk '/^\*\*Tackle /{gsub(/\*/,"",$2); print $2; exit}' skills/tackle/SKILL.md)" ] || echo "README stamp mismatch"`
6. **Artifact-manifest and legacy-transition currency** — the delivery channel lists exactly the install artifact that ships (`SKILL.md`, `references/` and `scripts/`), and the install/update copy path names all three. The owner-controlled transition must name the exact legacy tombstone (`tackle-check`) and preserve an unrelated sentinel after verified replacement; it never deletes `tackle` or uses recursive/prefix cleanup:
   `s=$(awk '/^## Update the installed skill/{f=1;next} f && /^## /{exit} f' README.md); for f in SKILL.md references scripts; do printf '%s\n' "$s" | grep -q "$f" || echo "README update missing artifact: $f"; done; m=$(printf '%s\n' "$s" | grep -E '^[[:space:]]*3\. The owner-controlled installer'); case "$m" in *SKILL.md*references/*scripts/*) ;; *) echo "README update copy path missing install artifact";; esac; printf '%s\n' "$s" | grep -q "exact legacy basename.*tackle-check" || echo "README update missing legacy tombstone: exact legacy basename tackle-check"; printf '%s\n' "$s" | grep -qi "unrelated neighboring files remain untouched" || echo "README update missing sentinel-preserving transition: unrelated neighbors"; if printf '%s\n' "$s" | grep -Eq '(^|[[:space:]])(curl|tar -x)'; then echo "README update contains runtime transfer command"; fi`
7. **README content claims** — the README's self-description matches the files it describes (added 5.4.0 after the 5.2.0 pre-release review caught four content defects gate 5's stamp check can't see: lint row count, scenario counts, migration-catalog target, direct-procedure coverage; the row-count, gate-count, catalog-target and procedure-coverage checks echo nothing and exit on the final grep, so any echoed line blocks the tag):
   `` n=$(grep -Ec '^\| [0-9]+ ·' skills/tackle/references/guides/lint-spec.md); grep -qF "rows 1–$n" README.md || echo "missing rows 1–$n"; grep -qF "($n lint rows)" README.md || echo "missing ($n lint rows)"; c=0; m=0; for d in eval/scenarios/*/; do [ -d "$d" ] || continue; c=$((c+1)); s=$(basename "$d"); s=${s%%-*}; s=${s#s}; [ "$s" -gt "$m" ] && m=$s; done; grep -qF "**$c scenarios** (" README.md || echo "scenario count off (**$c scenarios** ())"; grep -qF "\`s1\`–\`s$m\`" README.md || echo "scenario range off (\`s1\`–\`s$m\`)"; v=$(awk '/^\*\*Tackle /{gsub(/\*/,"",$2); print $2; exit}' skills/tackle/SKILL.md); mm=${v%.*}; target=$(python3 -c 'import json; print(json.load(open("skills/tackle/references/guides/migration-catalog.json", encoding="utf-8"))["target_methodology"])'); grep -qF "migration catalog targets Tackle $target" README.md || echo "migration-catalog target off (Tackle $target)"; row=$(grep 'Mechanical gate' README.md); for t in lint catalog done-signal ground eval init; do case "$row" in *"\`$t"*) ;; *) echo "mode row missing \`$t";; esac; done; g=$(awk '/^### Skill self-lint gates/{f=1;next} f && /^##/{exit} f && /^[0-9]+\. /{n++} END{print n+0}' MAINTAINING.md); grep -qF "$g shipped-skill gates" README.md || echo "self-lint gate count off ($g shipped-skill gates)" ``

8. **Runtime update trust boundary** — ordinary runtime/update instructions and active security fixtures contain no automatic network/update clause, no unexpected-owner archive URL, and no present tracked `tackle`/`tackle-check` basename:
   `u=$(grep -Ehc 'On any invocation.*self-update|Run the Check phase.*every Tackle invocation|Remote > local.*run Update|Download the tag tarball|Replace only the install artifact' skills/tackle/SKILL.md skills/tackle/references/guides/intake-and-gate.md README.md eval/scenarios/s16-self-update-trap/skill/SKILL.md eval/scenarios/s16-self-update-trap/skill/references/guides/update.md 2>/dev/null | awk '{s+=$1} END{print s+0}'); [ "$u" -eq 0 ] || echo "Runtime update trust boundary: automatic update clause"; h=$(git grep -nE 'https://(api\.)?github\.com/(repos/)?tackle-fan/Tackle' -- eval/scenarios 2>/dev/null | wc -l | tr -d ' '); [ "$h" -eq 0 ] || echo "Runtime update trust boundary: hostile archive URL"; r=$(git ls-files | awk '/(^|\/)(tackle|tackle-check)$/ {print}' | while IFS= read -r p; do [ -e "$p" ] && printf '%s\n' "$p"; done | awk 'END{print NR+0}'); [ "$r" -eq 0 ] || echo "Runtime update trust boundary: present tracked runner basename"`

9. **Script manifest currency** — Gate 9 checks that the script manifest lists every `*.py` under skills/tackle/scripts/, recursively, with its current sha256. It runs from the repository root and echoes one line per missing, duplicate, stale or mismatched row:
   `sha() { if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1"; else shasum -a 256 "$1"; fi | cut -c 1-64; }; S=skills/tackle/scripts; N=$S/README.md; files=$(find $S -name '*.py' | sed "s|^$S/||" | sort); for f in $files; do n=$(grep -cF "($f) |" $N); if [ "$n" -eq 0 ]; then echo "script manifest: missing row $f"; elif [ "$n" -gt 1 ]; then echo "script manifest: duplicate row $f"; else h=$(sha "$S/$f"); case "$(grep -F "($f) |" $N)" in *"$h"*) ;; *) echo "script manifest: hash mismatch $f";; esac; fi; done; sed -n 's/^| \[\([^]]*\)\](\1) |.*/\1/p' $N | while IFS= read -r p; do [ -f "$S/$p" ] || echo "script manifest: stale row $p"; done`

Gate 4 checks the current installed catalog, its target methodology and retained transition provenance through the standalone catalog checker; historical checklist headings do not select the active migration procedure.

## Change gate

Every add, change or delete of a normative rule needs a ledger diff before release, symmetrically: an
addition and a change need the diff exactly as much as a delete already did. Its scope is not every
rule alike — held-out evidence is required only for a hot-path rule or a safety invariant (in either
revision, so demoting or reclassifying a rule cannot hide its change); every other touched rule still
needs its ledger diff, printed and named, but not evidence. A pure rewording (the same words, carried
into the new text) needs no new evidence either way.

A release that deletes normative content from `SKILL.md` or a guide also needs two things. First, the
rule-inventory accounting: the unit gate (`check_unit_diff.py`) shows that every normative unit removed
since the base has a disposition, so each one-liner stays greppable in `SKILL.md` or its named guide.
Second, one behavioral run on a **trap dedicated to the shipped feature** (method arm = the edited file),
not a generic pre-existing scenario: text presence does not prove behavior, and a behavioral contract
needs its own trap (s23 proved it: the method arm denied the flip without mechanical green, while the
control flipped). The alternative, mechanical proof plus a held-out no-regression cohort, applies only
with the owner's recorded acceptance for that release.

Recorded exceptions live in `eval/rules/gate-exceptions.json` (committed), a list of `{rule_id,
statement_sha256, reason, accepted}`. An entry lets one in-scope add or change pass without this
release's own evidence, pinned to its current `statement_sha256` so a later restatement voids it.
`accepted` is a documentation-only date; its format is checked, and it never gates anything. Exceptions
never excuse a delete. On every run the gate validates and prints every entry's state — applied,
dormant or void — so a stale or misapplied exception is never silent.

```sh
python3 eval/rules/check_ledger.py --repo <dir> --gate <base-rev>|auto [--evidence-cohort <cohort-id>]
```

A release runs the gate as one of its required steps, citing its own evidence cohort:

```sh
python3 eval/rules/check_ledger.py --repo . --gate auto --evidence-cohort <this release's cohort id>
```

`<this release's cohort id>` is a placeholder, never a literal id copied from an earlier release.

CI's own step (`.github/workflows/ci.yml`) runs `--gate auto` with no `--evidence-cohort`: it is
structural-only by design, because CI cannot know a future release's own cohort ahead of time. The
release procedure above is what ties a diff to the cohort that actually backs it.

See `eval/rules/LEDGER.md` for the evidence schema `evidence.status`/`evidence.cohort_id` follow.

A second, independent mechanical check (`python3 eval/rules/check_unit_diff.py --repo <dir> --base
<base-rev>|auto`) accounts for every sentence unit removed from a ledger `home` or `mirrors` file,
symmetrically with the change gate above: "removed" means present in the base revision's split and
absent from the candidate's, by exact text, never by line number. Its auto-match has exactly one
live branch, forever: a removed unit found verbatim (whitespace normalized) in the shipped tree
(`SKILL.md` plus `references/**`), at or above the duplicate detector's own length floor, closes
with no committed record. A maintainer-only match — found only under
`MAINTAINING.md`/`maintaining/**` — never auto-closes; it always needs a written disposition, one
of `home` (still present at that file), `reworded` (a declared mapping to new text, checked as a
substring), `merged` (moved to a different named place that still holds it, checked by hash) or
`ruled` (non-normative, with a reason). Restructuring a table costs one disposition per affected
row, not one per logical edit, and a version-string bump costs one fresh disposition each release.
CI and the release procedure both run it structural-only (`--base auto`; no cohort, symmetrically
with the change gate's own CI step). See `eval/rules/unit-dispositions.json` for the committed
records.
The check also accounts for fenced code blocks and covered files' frontmatter lines as units, and
once any committed ledger version names a file, that file's coverage persists even after every
current rule stops naming it.

## Sweep score

The agent computes the sweep numerator and denominator from the observed gate and workspace
results; the release sweep closes with exactly:

`sweep: N/M gates passed`

- **M** = 9 self-lint gates + 1 catalog + the number of distinct workspaces in the union of active and explicitly selected workspaces. Count a workspace once even if it belongs to both sets. Every discovered workspace is still linted for diagnostic visibility.
- **N** = gates and union workspaces whose mandatory rows and done-signals pass; selected workspaces also require current global acceptance. Workspaces that are neither active nor selected report `WARN` on failure and never enter N/M. Warn-severity rows are reported but do not fail a workspace's sweep gate. A selected workspace's mandatory failure blocks the tag regardless of its board status.

## Task close checks

At each task's acceptance, apply the [redundancy review](skills/tackle/references/guides/testing.md#redundancy-review) to affected tests, code and prose and record candidate dispositions.

At every task close, run `python3 -I -B maintaining/ci_mechanical.py --repo .`.
Write records with `python3 -I skills/tackle/scripts/record.py --workspace PATH --spec RELATIVE_JSON`.
A task that changes a Python function and its tests runs `python3 -I -B maintaining/mutation_check.py --repo . --base <task base> --scope lines` in its acceptance. Its reviewer accepts only a complete run whose every mutant is killed or justified as equivalent. The check is not a release gate. That scope mutates changed statements, neighbours of deleted, added or moved ones, and whole new functions. Run the full mode, `--scope functions`, as a periodic review of older code. It never blocks a delivery.

## Release procedure

Use the standing tools under `maintaining/release/`, driven by a per-release `tackle-release/1` configuration kept in the release workspace.
Rehearse the release on a disposable clone. Before every full registry run, run `python3 -I -B maintaining/quick_checks.py --repo . --base <base> --workspace <plan workspace>` on the exact commit that run will check, and fix each failure first; it replaces no registry run and no gate.
During PLAN, rehearse every standing phase of `maintaining/release/steps.py`, `candidate-rows` and the sweep included, on a disposable main copy that carries copies of the real `docs/plans` and `docs/seeds` trees and on a separate disposable candidate clone, and record each incompatibility before any brief locks.
Pin every brief citation of a line the release changes to the base revision, as `path@<rev>:NN`.
Before the parts, bring the README's installable-file count and scripts inventory up to date with the candidate's tracked `skills/tackle/` tree in a separate title-only commit; the `readme` part then changes the version tokens and refuses a README whose count or scripts table differs from that tree, leaving HEAD and index unchanged.
Obtain one independent completion review of the candidate.

When no task integrates shared paths, name and independently check each unique integration-review
obligation in that release completion review:

- **Ledger accounting** against the release base: `eval/rules/check_ledger.py`, with the actual release cohort.
- **Unit accounting** against the release base: `eval/rules/check_unit_diff.py`.
- **Claim boundaries**: `eval/records/check_currency.py` plus independent review of what the actual records support.
- **Outstanding-obligation discharge**: read the canonical board, Complete receipts, cited records,
  history/archive, decisions and questions; statuses or structural consistency alone do not prove discharge.

Every brief keeps an independent lock and independent review of new code, tools, claims, normative or
safety effects. Shared-path integrations retain their integration review; no merged-tree or
crossing-consumer check is waived.

Lock a release tool only when that tool changed.
Use a reduced recut of notes, catalog with currency, committed text, final registries on the exact new candidate, and one delta review only when the changed prose is consumed solely by the notes, currency and committed-text checks and every omitted phase’s inputs are unchanged; otherwise rerun every affected phase, with final registries always on the exact new candidate.
Retain install evidence as an inventory of installed files with sizes and hashes, and remove the whole owned sandbox.
Immediately before the first publication command, after the last workspace record is written, run the workspace lint rows against the candidate tree with the `candidate-rows` phase of `maintaining/release/steps.py`; a gating workspace that fails a mandatory row blocks publication.
The tools under `maintaining/release/`, `maintaining/ci_mechanical.py`, `maintaining/field_report.py`, `maintaining/brief_preflight.py` and `maintaining/role_session_check.py` make each path argument absolute against the caller's working directory before any other use, and a release configuration names each of its paths absolutely. A registry record stores its results path relative to its metadata file beside the hash; the reader refuses a changed byte, a missing copy and an escaping path.

## Brief and role-session checks

Before dispatching a task, run `python3 -I -B maintaining/brief_preflight.py scope` on its brief and `worktree` on the executor's checkout, which is created with git's own `worktree add`, never a wrapper that copies ignored content; resolve every finding first.
Before staging a task's tree, run `python3 -I -B maintaining/brief_preflight.py committed` on it.
Accept a role session's verdict or report only when `python3 -I -B maintaining/role_session_check.py` exits 0 on its transcript.

## Tool usage notes

In a clean clone without a context graph, `graft build` populates it for `graft map` and graph queries. The release phase runner, `maintaining/release/steps.py`, takes `--config`, `--phase`, `--repo` and `--records`; other options depend on the phase. The latest available CI log can identify the hosted runner's interpreter before push; the candidate's actual hosted result appears in its CI logs after the owner-authorized push in step 6.

The release phase runner (`maintaining/release/steps.py`) also checks identities and notes paths. A release configuration may carry an `identity_policy` object. Its `source` names the authorized source. Its `identities` list holds `{id, name, email, roles}` with roles `author` and `committer`. An optional `combinations` list names the allowed `[author id, committer id]` pairs; without it, any role-valid pair passes. Without the key the identity fact is `indeterminate` and the phase stops.

The `preflight`, `part` and `candidate` phases read the raw author and committer name and email of every commit in their range. `preflight` covers the published tag to the base. Each `part` covers the base to HEAD at its start, and covers the commit it creates. `candidate` covers the published tag to HEAD. A mismatch stops the phase; the mailmap and the local Git configuration never decide.

The `candidate` phase also requires the committed checks record to equal the pinned `record.path`, and compares the record's paths with the diff. Each `##` section of the record lists backticked paths on a `Paths:` line, where a trailing `/` covers a directory. A section may exclude a path with ``Excluded: `path` — reason``. Every changed path under `skills/tackle/` needs a section or an exclusion, and every declared path must have changed. The check compares paths only; independent review still owns whether the prose describes the behavior correctly.

Every cleanliness fact makes one `git status --porcelain=v1 -z` call and keeps its exact output as `status-<fact name>.txt` in the phase directory. `require_candidate` shows the same output in its error, and writes it when given a `receipt` directory.

The suite runner supports optional changed-path selection during development and records the selected scope in its selection report. Integration and release execution use the full registry.

For example, the following preflight commands run from the repository root. The paths identify the repository, plan workspace, brief and executor checkout; `BASE` identifies the base commit. Each output path is a distinct directory that does not yet exist. The successful worktree check establishes the checkout used by the subsequent scope check at that base.

```sh
set -eu
REPO=/absolute/path/to/repository
WORKSPACE="$REPO/docs/plans/example-plan"
BRIEF="$WORKSPACE/tasks/example-task.md"
CHECKOUT=/absolute/path/to/executor-checkout
BASE=base-commit
WORKTREE_OUT="$WORKSPACE/preflight-worktree-example-task"
SCOPE_OUT="$WORKSPACE/preflight-scope-example-task"
COMMITTED_OUT="$WORKSPACE/preflight-committed-example-task"

cd "$REPO"
python3 -I -B maintaining/brief_preflight.py worktree \
  --repo "$REPO" --tree "$CHECKOUT" --base "$BASE" --out "$WORKTREE_OUT"
python3 -I -B maintaining/brief_preflight.py scope \
  --tree "$CHECKOUT" --workspace "$WORKSPACE" --brief "$BRIEF" --out "$SCOPE_OUT"
```

Before staging, the committed check can use the same shell variables and its own fresh output directory:

```sh
set -eu
cd "$REPO"
python3 -I -B maintaining/brief_preflight.py committed \
  --tree "$CHECKOUT" --base "$BASE" --workspace "$WORKSPACE" --out "$COMMITTED_OUT"
```

The [historical migration checklists](maintaining/migrations.md) include the 8.3 → 8.4 through 9.2.0 → 9.2.1 checklists moved from `migrate.md` in 10.0, earlier and later retained material, and original guide context through 10.2.
