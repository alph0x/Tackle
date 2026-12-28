# Deterministic tests

Tests live under `eval/tests/`, grouped by the guarantee they protect. Test tools,
synthetic fixtures and frozen cohort implementations retain their original paths.
`suite-manifest.json` is the complete discovery registry: its `path` locates tests,
`source` locates live tracked tools, fixtures or owned test inputs, and `category`
explains their purpose. A source may be a repository-relative tracked file or a
directory containing tracked inputs; an explicitly missing or empty source is
rejected. Existing programmatic fixtures may omit it, multiple families may share
one, and it is not a complete dependency graph. The development selector checks
each required rule pattern for tracked matches after that rule's exclusions.
Explicit unmatched ignored patterns retain their no-selection meaning.
Every family also declares its functional `purpose`; [the suite index](tests/README.md)
lists those guarantees. Name suites for behavior, such as `verdicts/no-regression`
or `verdicts/resume-comparison`, without dates, session labels or candidate ordinals.
Sealed evidence keeps its archival identifiers in source metadata.

| Directory | Purpose | Run when |
|---|---|---|
| `tests/product/` | Shipped instructions, templates, lint contracts, installation and migration | Their artifact or consumer changes; final integration |
| `tests/tooling/` | Harnesses, judges, protocol, records, normative auditors and discovery | Their implementation, resources or consumers change; final integration |
| `tests/historical/` | Frozen cohort implementations and retained legacy simulations | Their dependencies change or an explicit audit; final integration |
| `support/` | Shared test mechanics, without a copied product implementation | Any consumer changes; independent extractor regressions retained |

These are deterministic tests of artifacts and tools. Behavioral experiments using
agents, models or Docker have separate hypotheses, inputs and outcomes; scenario
inputs remain in `scenarios/`. A green deterministic result does not establish
agent quality or cost savings.

## Commands

Run from the repository root. Each output directory must be new.

```sh
# Default: every registered family, one at a time.
python3 eval/run_suites.py --output /tmp/tackle-full-results

# The CI command: up to three families at once; results and order are the same, and serial families still run alone.
python3 eval/run_suites.py --jobs 3 --output /tmp/tackle-full-results-jobs

# Explain affected families; no tests execute.
python3 eval/run_suites.py --changed eval/support/lint.py --dry-run --output /tmp/tackle-plan

# Compare each selected family's discovered test count with its registered count in seconds; no test runs
# and the registry is never written. This does not replace the count check after a run, which stays.
python3 eval/run_suites.py --recount --output /tmp/tackle-recount

# Execute the same affected families. Repeat --changed for every changed path.
python3 eval/run_suites.py --changed eval/support/lint.py --output /tmp/tackle-affected

# Final integration always executes the full registry, even with --changed.
python3 eval/run_suites.py --phase integration --output /tmp/tackle-integration
```

The Codex route groups cumulative native usage by session identity, including
parent and worker streams, both at settlement and during incremental cap
monitoring. When another stream is unmeasured, known usage remains a cap and
settlement lower bound while the complete aggregate stays unknown. The functional
regression exercises actual launches with a synthetic CLI as well as partial
lines, duplicates and unknown usage.
Retained session metadata records each cleaned physical rollout's byte range
and digest; downstream consumers validate the complete map before resetting
identity at file boundaries. Historical sessions without a map remain readable.
Multiple anonymous physical files remain an unknown aggregate; a single
anonymous file retains its cumulative latest-snapshot behavior.

Run the regression from the repository root:

```sh
python3 -I -B -m unittest discover -s eval/tests/tooling/behavior/harness -p 'test_native_session_usage.py'
```

Supply both old and new paths for a rename, and the complete set of additions,
modifications and deletions. The runner does not infer an unstaged diff or run a
single method. Changing a registered test selects its whole family and discovery
regressions. Changing a producer selects its known consumers, including historical
cohorts where applicable. Unknown dependencies select the full registry. The map
in `check-selection.json` is conservative; it does not prove minimal selection.

For a development change to `eval/suite-manifest.json`, an explicit pinned
baseline can qualify a delta limited to test-file membership and expected native
counts in existing families. Supply both `--manifest-baseline` (an absolute JSON
path) and `--manifest-baseline-sha256` (the lowercase SHA-256 of those exact
bytes). The runner reads the bytes once, verifies the digest and structure, and
records the baseline path and digest with the selection. For example:

```sh
python3 eval/run_suites.py \
  --changed eval/suite-manifest.json \
  --changed eval/tests/tooling/maintaining/suite-integrity/test_manifest_impact.py \
  --manifest-baseline /absolute/path/previous-suite-manifest.json \
  --manifest-baseline-sha256 <64-lowercase-hex> \
  --output /tmp/tackle-manifest-impact
```

The runner still validates every current registered test file before selection.
For a qualified delta it selects changed-count/file families, discovery
regressions and the reviewed manifest readers. File order alone is immaterial.
Family membership, source/category/purpose, unknown fields or other top-level
changes keep the selection full. A missing baseline, unknown changed path, other
global input, default run, integration or release also keeps full selection.
The baseline never narrows unrelated global paths, and a green result does not
authorize automatic evidence reuse.

Discovery validates **all** registered files before filtering execution. Missing,
unregistered or duplicate files reject a partial run too. Native count mismatches,
skips and child failures remain failures. Results retain commands, raw streams,
hashes, reasons, selected families and registered counts. `passed: true` with
`complete: false` approves only the selected families. A dry-run or empty affected
set records `passed: null` and zero executed tests.

Run affected families during a change. Run the full registry once on the final
integrated tree; rerun an affected check after its inputs change. Integration and
release phases always select every family. Release also retains all existing
requirements in [MAINTAINING.md](../MAINTAINING.md); selection adds no exemptions.
CI remains full on push and pull request.

Before a full run, `maintaining/quick_checks.py` checks the clean commit with the checks that take seconds;
[MAINTAINING.md](../MAINTAINING.md) gives the command. It does not replace the full registry.

## Maintaining coverage

Before adding a test, identify its guarantee, concrete failure, consumer and valid
alternative. Inspect existing cases and shared helpers. Expand or parameterize an
existing matrix when it can observe the new failure; create another method when
it protects a distinct guarantee. Avoid assertions that merely repeat the
implementation, and give tests names that match their actual oracle.

Trace the function, shipped script or artifact that each assertion actually
observes. A test-local implementation is a simulation, even when its output
resembles the product. Keep retained legacy simulations under `historical/`;
current migration tests execute the shipped scripts. A text-presence check
protects wording or structure, not an agent's obedience to it. An in-memory
checkpoint check does not demonstrate disk rollback.

For a weak oracle, use a concrete fault witness and a valid alternative within
its declared scope. Reuse the assertion used on the real consumer so a planted
defect must fail it; merely confirming that a deliberately broken helper produced
bad output is insufficient. Do not turn this into an exhaustive mutation quota.
Record what was reviewed statically, what was executed and what remains unproved.

When reviewing affected tests for consolidation or removal, apply the [redundancy review](../skills/tackle/references/guides/testing.md#redundancy-review) and record the evidence and disposition for each candidate.

When consolidating, preserve the input cases, fixtures, failure discrimination,
positive alternatives and consumers. Identical bodies alone do not establish
redundancy: historical cohorts exercise different sealed implementations. Their
tests remain separate; decision code, prices and synthetic fixtures stay intact.
The shared lint helper imports the shipped lint script, while independent extractor
checks and differences in command delimiters and AWK variants remain covered.

Register every new/moved test file and update native counts. Review cross-family
edges in `check-selection.json` when adding a consumer or changing a loader; a
known producer must not silently omit a consumer. Use full execution when an edge
is uncertain. A registry/family change rejects a stale selective map. Keep plan
provenance out of distributed documentation and installation artifacts.
