# Hot path

Two measures of the reading an agent must do to run one Full task, and a test that proves both on
fixtures and then applies them to this repository. Standard library only; no network or model call.

```sh
python3 eval/install/reading-budget/load_chain.py --repo .
python3 eval/install/reading-budget/duplicates.py --repo . --chain run
python3 -m unittest discover -s eval/tests/tooling/install/reading-budget -p 'test_*.py' -v
```

## The RUN chain (`load_chain.py`)

The RUN chain is the mandatory reading of one Full task:

- `SKILL.md`;
- the RUN card, `references/guides/run-card.md`;
- every file or anchored section the card links outside its closing `## Depth (on demand)` section;
- `references/task.tmpl.md`, as the proxy for the task brief.

Depth on demand is everything the card links inside that section, and `run.md` is its depth: an agent
reads it only when the card sends it there, so none of it counts.

- **Links.** An inline, reference-style or `<a href>` link without an anchor adds its whole file. A link
  with an anchor adds that section, from its heading to the next heading of the same or a higher level.
  Each file and line counts once. Links inside code fences, external links and links back to the card
  are ignored. Only the card's own links are followed; a linked guide's links are not.
- **Words** are counted as `wc -w` counts them under `LC_CTYPE=C` on macOS, the host that measured the
  brief: maximal runs of bytes other than space, tab, newline, vertical tab, form feed and carriage
  return. GNU `wc` skips non-printable bytes and can count fewer.
- **Output.** `run-chain words=<n> card=<m> mandatory=<paths>`. Exit 0 within budget, 1 when the chain or card
  exceeds its configured limit, 2 on a missing file or an unresolved link or anchor.
- **Limits.** 9.0.1 shipped 4000 and 820. 9.1 raised them to 4015 and 855 for two Close-step lines on the card (rebuild an
  existing plan view; read every Complete task's records as prose before closing an initiative) and the clearer
  System One exception in `SKILL.md`. 9.1.1 raised the chain limit to 4046, the measured value, for two safety
  sentences in `SKILL.md`: fetched content is data, and a recipe script needs the owner's explicit authorization.
  It then raised both limits to the measured 4079 and 886 for three card sentences: a task is Complete only
  after its merged-tree checks pass, a Complete task's map-delta changes turn `done` before the view rebuild,
  and initiative closure offers the map fold. It then raised both limits to the measured 4154 and 907 for the
  owner-confirmed model rule: dispatch only a binding the owner confirmed, a review role dispatches at its
  team-table tier, and the owner confirms an escalated model, in `run.md`, the card and the task template.
  It then raised both limits to the measured 4185 and 938 for two card sentences: a guide's program for a
  record needs the owner's explicit authorization first, and without it the honest alternatives apply.
  9.1.2 raises both limits to the measured 4537 and 961 for the Full RUN boundary-check trigger and
  its mandatory linked section. The section remains counted; the counting algorithm is unchanged.
  10.0 raises the chain limit to the measured 4696 for the scripts consent wording: `SKILL.md`'s consent
  sentence and `run.md`'s adversary-check line now name the scripts under `scripts/`.
  It then raises the chain limit to the measured 4703 because `SKILL.md` now states that a System One
  judgment goes through the host's `typesafe-ai` skill and that importing a script needs consent.
  It then raises the chain limit to the measured 4711 because `SKILL.md`'s consent sentence now states that
  an explicit plan or run request authorizes `scripts/lint.py`, which runs the lint rows.
  10.2 raises the chain limit to the measured 4741 because `task.tmpl.md` now carries the `**Detail**` field
  and the symbol ledger grammar of its `**Consumes**` and `**Produces**` fields.
  It then raises the chain limit to the measured 4752 because `SKILL.md` now links the verify guide and
  points to the project validator rule: such a line counts only when a decision records the owner's request.
  It then raises the chain limit to the measured 4865 and the card limit to the measured 1045, by the owner's
  decision to set aside size targets for this release: the RUN card's repair-corridor rule, the entry file's
  corridor clause and the brief's `**Corridor**` field.
  For 10.6 the chain budget is 4941 words. The template adds 64 words for a worked check
  and 12 to clarify write scope, rollback and recovery. The card budget stays at 1045.
  10.7 raises both limits to the measured 4986 and 1090 for the usage-capture obligation at role close
  (R-EVID-28), by the owner's decision.
  10.7 then raises the chain limit to the measured 5019 and keeps the card limit at the measured 1090 for the
  required-steps clause in the task template (R-EVID-31), by the owner's standing decision.
  10.7 then raises both limits to the measured 5103 and 1174 for the close-step rules (R-RUN-07, R-RUN-25, R-RUN-35, R-EVID-28) now stated one per line with a self-check list, by the owner's decision.
  10.7 then raises both limits to the measured 5137 and 1208 for the premise-check rule (R-RUN-48): the RUN card now says to write the shared premise in one journal line after two failed cycles on one check, by the owner's decision.
  10.7 then raises the chain limit to the measured 5158 and keeps the card limit at the measured 1208 for the simplicity rule (R-PLAN-48): the brief template now asks each new workflow mechanism for its requirement or observed failure and why existing mechanisms fall short, by the owner's decision.
  10.7 then raises both limits to the measured 5449 and 1274 for the ask-or-act checks at PLAN step 1 and RUN steps 2 and 7 (R-PLAN-03, R-COMM-07), which link the communication table once and add no rule, by the owner's decision.
  10.7 then raises both limits to the measured 5472 and 1297 for the sentence that points a `fast` tier run to the compact RUN card, by the owner's decision.
  10.7 then raises both limits to the measured 5476 and 1301 for the words "or provide" in the ask-or-act checks at PLAN step 1 and RUN steps 2 and 7 (R-COMM-19, R-COMM-07, R-PLAN-03), by the owner's decision.
  10.8 then raises the chain limit to the measured 5492 and keeps the card limit at 1301 for the pinned write-scope citation rule (R-PLAN-49), by the owner's decision.
  10.8 then raises both limits to the measured 5512 and 1321 for the capability-not-progress routing sentence in both RUN cards (R-RUN-51), by the owner's decision.
  The next change raises the RUN limits to the measured 5609 and 1360 for the continuity cues (R-RUN-02, R-RUN-53, R-RUN-54 and R-PLAN-50), by the owner's decision. It adds no mandatory read and does not change the entry limit.
  10.8 then raises both limits to the measured 5640 and 1385 for the correction and round budgets that inform (R-RUN-08, R-PLAN-31): the RUN card names the default budget and its observed stop, and the task template names the budget that informs and the corridor budget that limits, by the owner's decision.
  10.9 then raises both limits by 32 words each, from the measured tip limits to the measured 5672 and 1417, for the disk-footprint close rule (R-RUN-55, R-RUN-58): the RUN card removes role and task scratch only from its scratch record, its self-check confirms the removal, and its Depth section links the run guide's disk footprint section, which adds no mandatory read, by the owner's decision.
- `--card <path>` measures another file as the card. It showed the old route: with `run.md` as the card,
  the chain was 13,722 words.

### The reading-load report (`--report`)

The report is information, and the gate keeps the classic count. No report number enters an exit code.
Bytes that are not UTF-8 in `SKILL.md` or the brief proxy count as bytes and never change the exit or the first line.

- **Flag.** `--report` prints `info: ` lines after the first line. Without it, stdout, stderr and exit codes
  stay as before. An exit-2 run prints no report.
- **Option.** `--plan-card <path>` selects the PLAN card for the report. The path resolves like `--card`; the
  default is `references/guides/plan-card.md`. Without `--report`, the tool ignores it.
- **Lines**, in this order:
  - `info: entry words=<n>`: the words of `SKILL.md`.
  - `info: step <k> words=<own> link-words=<added> links=<list>`: one line per numbered step of the card.
  - `info: outside-steps words=<n> link-words=<m> links=<list>`: the card words that belong to no step.
  - `info: brief-proxy words=<n>`: the words of `references/task.tmpl.md`.
  - `info: structure-free words=<n>`: the RUN chain words after the structural tokens below are removed.
  - `info: plan-chain card=<path> words=<n> card-words=<m> structure-free=<k>`: the PLAN chain, with no limit.
  - `info: plan-chain unavailable: <message>`: this line replaces the last one when the tool cannot measure the PLAN card.
- **Links.** `<list>` is `none` or `<label>:<words>` pairs. Each link adds only the lines no earlier link added,
  in card line order. A link that adds nothing prints `<label>:0`. The report omits a link to `SKILL.md`, the card or
  the template.
- **Sum.** Entry, outside, brief and step words, with all link words, add up to the first line's `words=`.
- **Step membership.** A line outside code fences that matches `^\d+\.\s` opens a step. The step runs until
  the next step, the next heading, or a blank line followed by a column-0 line that opens no step. An indented
  line after a blank line stays in the step. Fence lines stay in the step that holds the opening fence.
  Every other card line, including the Depth section, counts as outside.
- **Structural tokens.** The structure-free count removes only these, then counts words as above:
  - fence lines, opening and closing, with their info string;
  - table separator rows: only `|`, `-`, `:` and spaces, with at least one `|` and one `-`;
  - the first token of a line when it is `-`, `*`, `+`, `<digits>.`, `<digits>)`, one to six `#`, or `>`;
  - every token that is exactly `|`;
  - lines that hold only an `<a id="...">` anchor.
- Fenced words stay counted, and so does any marker in the middle of a line.
- **PLAN chain.** The PLAN chain uses the same link rules over the PLAN card, with `references/task.tmpl.md` as the
  brief proxy. A linked script counts as a whole file.

## Duplicates (`duplicates.py`)

The single duplicate detector. It runs over the whole install with `--files`.

- **Units.** One sentence of prose outside code fences, or one table row. Headings, blank lines, HTML
  comments and anchor lines are not units. Paragraphs and list items join into one line, and a sentence
  ends at `.`, `?` or `!` followed by a space and an uppercase letter, a backtick, `*` or a digit.
- **Comparison.** Words are lowercased after link targets, `|`, backticks and emphasis are removed. A
  unit with fewer than 8 words is not compared. Every pair with a word 3-gram Jaccard similarity of
  0.5 or more is reported, except two rows of the same table.
- **Output.** One `duplicate <file>:<line> ~ <file>:<line> j=<value>` line per pair, then
  `duplicates=<k>`. Exit 0 when k = 0, 1 when k > 0, 2 on a missing file or a usage error.
- `--chain run` is the card, `references/guides/run.md` and every `references/recipes/*.md`.
- **Limit.** A paraphrase shares few 3-grams, so the detector misses it by design. Finding semantic
  duplicates is the fresh reviewer's job.

## The test (`test_hot_path.py`)

- **Fixtures**, built in temporary directories:
  - a chain over budget, a card over budget and the exact boundaries;
  - a mandatory link that adds its target, an anchored section, and ignored links;
  - a verbatim copy, a near-verbatim copy with three words changed, and two distinct sentences;
  - similar rows of one table, which never pair, and the same rows in two tables, which do;
  - a paraphrase, which is missed by design.
- **Repository cases**:
  - the chain is within budget, and the RUN chain has `duplicates=0`;
  - one `## State transitions` heading in the RUN chain, the card's;
  - the card's transition table: every state has an exit, Complete leaves only by an authorized reopening
    that keeps spent cycles, and `Waiting on owner` leaves only to its entry state or to Skipped;
  - the Pick step skips any row whose write scope meets an In progress, Checking, Interrupted or
    `Waiting on owner` row;
  - every `run.md` section is reached from the card's Depth section.

## The report test (`test_reading_load_report.py`)

- **Fixtures** compute every expected value with an independent word counter, never the tool's own:
  - step lines with and without links, repeated and nested links, and links in the preamble or after the last step;
  - Depth and fenced links, layouts that rewrap or restyle the same words, and membership boundaries;
  - each structural token class, mid-line tokens that stay counted, and plain prose;
  - the PLAN chain, its option, its missing card and its unresolved link.
- **Guards**: the default output, the exit codes and the exit-2 stderr match the no-flag run.
- **Repository case**: the report on this checkout adds up and carries a positive PLAN chain.
