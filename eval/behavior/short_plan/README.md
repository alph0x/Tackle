# Short-plan figures

`measure.py` reads episodes saved by the [subscription route](../harness/README.md#subscription-route) and prints one
JSON line per episode, in the order given. It calls no model and prints no conversation text.

```sh
python3 -B eval/behavior/short_plan/measure.py EPISODE_DIR...
python3 -B -m unittest discover -s eval/tests/tooling/behavior/short-plan -p 'test_*.py'
```

Each `EPISODE_DIR` holds `episode.json`, `oracle.json` when the episode was judged, `sessions/NN/stdout.jsonl` and
`final/`. Exit 1, with one line on stderr, means an episode could not be read or a session called a subagent; 2 means
bad arguments.

| Field | Meaning |
|---|---|
| `episode`, `outcome` | From `episode.json` and `oracle.json`; without `oracle.json`, the outcome of `episode.json` |
| `route` | `direct`, `lite`, `full`, `upgraded` or `mixed`, from the plans under `final/docs/plans/` |
| `tackle_words_read` | Words the agent received from package files through the numbered lines of `Read`, `Grep` with content output, `Skill`, or a `Bash` command that names the package |
| `mixed_reads` | `Bash` commands that named both the package and project files; their whole output is in `tackle_words_read` |
| `plan_words`, `plan_files` | Words and files under `final/docs/plans/`, without `verification-records/` |
| `tool_calls`, `turns` | Distinct calls and turns, summed over the sessions; turns add up every result of a session |
| `input_tokens`, `cache_read_tokens`, `cache_write_tokens`, `output_tokens` | Summed over every result of every session |
| `cost_usd` | The cost in each session's last result, which is cumulative, summed over the sessions |

A figure that any session, or any of its results, lacks is `n/a` for the episode; for the cost, only the last result
of each session counts.

A full plan is `upgraded` when its history has a `Gate: Lite` or `Gate: Focused` line, or says that it started,
moved or was upgraded from a short, Lite or Focused plan. A project file counts toward `mixed_reads` only when it
exists under `final/`, with relative paths resolved from the command's own `cd`. A `Bash` command names the package when
it writes `skills/tackle`, or both `.claude/skills` and a `tackle/` path.
