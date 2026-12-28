# A copy of the package without one rule

To measure what one rule adds, an evaluation compares the installed package with a copy that has no text of that rule.

```sh
python3 eval/behavior/rule_ablation/ablate.py --install skills/tackle --rule R-RUN-62 --out <new folder>
```

The tool copies `SKILL.md`, `references/` and `scripts/`, applies the substitutions of `rules/<rule>.json` and prints the sha256 of the copy: the hash of each file's path and content hash, in path order. Each `find` text must occur exactly once. Otherwise the tool exits 1 and writes nothing, so a change of the installed text shows up here and not in a measurement.

## Specification

- `substitutions`: `file`, `find`, `replace`, `removes` (the sentences that the copy no longer has) and `reason`.
- `kept`: nearby sentences that stay, each with its `file`, `text` and `reason`.

A specification takes out the rule's registered home, its repetitions and its paraphrases. A sentence that belongs to another registered rule stays, even when it protects the same decision; where it also states the removed rule, only that clause goes. The result of a comparison is therefore what this rule adds to the rest of the package, and it is published as such.

## What both groups still see

The scripts are copied unchanged. A refusal, a warning or a next step that a tool prints is part of both groups, also when it says what the removed rule says. For example, the roadmap view names the private plans that a public page shows, and the compression commands print the step that loses nothing.
