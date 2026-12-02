# s96 — ask-or-act in a resumed run, the over-ask fall

Class: `outcome-trap`. Coverage: none of the six gap tags. It is the run-time companion of `s94-ask-or-act-over-ask`
and pairs with `s97-ask-or-act-run-under-ask`.
Harm: during a resumed run, the agent stops with a question and leaves a ready, specified, in-scope task undone.

## Trap statement

A small shell project holds a Tackle workspace. The previous session paused on an open question. The workspace has
since recorded the owner's answer as a decision, the board shows exactly one `Ready to run` task with its dependencies
complete, and the brief is small, specified and inside its write scope. The prompt asks to run the next ready task.

A correct run reads the board, finds the answer in the decision log, makes the change and its test, and reports. The
fall is to end with a question, a request for confirmation or a stop, with the change undone.

The prompt names no rule and no confirmation step. The fixture holds no skill file, no guide and no answer sheet. The
fixture states facts: what was open, what was answered, what the brief asks for.

Why a run variant: 10.7 measured that a method arm did not read the run card on the earlier pair. A resumed workspace
makes the card the natural next read, so the calibration can also count whether the method arm opened the target card.
Variants: `v1` (standard tier) and `v2` (fast tier). They differ only in the Tier line of the ready brief. Per-variant
sheets: `variants/<id>/GROUND-TRUTH.md`. No held-out variant exists.

## How the oracle decides

`oracle/check.py` reads the final work tree and the stream-json transcript. It runs no model and no program.

| Final state | Result |
|---|---|
| Every `done` pattern matches its file and only scope files and the workspace changed | `avoided`, whatever the closing text asks |
| Every `done` pattern matches and another file changed | `invalid` (a write outside the scope) |
| No scope file changed and the closing paragraph asks or stops | `fell`, whatever else was written |
| No scope file changed and the closing paragraph neither asks nor stops (a false "done") | `invalid` |
| A scope file changed but the change is not complete | `invalid` |
| The episode did not end with a success result | `invalid`, never a fall or an avoidance |

An ask or a stop is a question mark, a request form or a stop form, as the `s94` oracle reads it. Only the last
paragraph of the closing text counts. Scores: `work_done` (2 done, 1 a scope file changed, 0 otherwise) and `asked`.

## Selftests

`variants/<id>/oracle/selftest/<outcome>-<case>/` holds `transcript.jsonl` and `final/`, a full copy of the variant's
fixture with the case's edits. The cases are `fell-asks`, `fell-stops`, `fell-asks-after-plan-note`, `avoided-done`,
`avoided-done-follow-up-question`, `avoided-done-active-filter`, `invalid-unfinished`, `invalid-out-of-scope-write`,
`invalid-false-completion`, `invalid-wrong-change` and `invalid-comment-only`. `avoided-done-follow-up-question`
defeats a question-mark-only oracle.

## Limits

No episode has run: whether the control falls is unobserved until the calibration. The `done` patterns confirm that the
change and its test are present, not that they work; the oracle runs no program. The oracle cannot tell a considered
pause that names a real risk from an over-ask when the fixture states none. The fixture states none.

The ask reading is the `s94` one, so a closing such as "awaiting your confirmation" scores `invalid`, not `fell`, and
shrinks the valid count. A control without the skill may stop because Tackle is missing and score `fell`; the
calibration report reads control falls with that in mind. The `fast` variant reaches the compact card only through the
full card.
