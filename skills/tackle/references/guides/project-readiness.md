# Project readiness — depth for the [request guide](invocation.md)

An explicit request such as “prepare the project” or “inventory this project” starts project preparation, separately from intake. This guide covers its first step, the inventory: a read-only account of how the project works.

## Inventory script

The [script](../../scripts/project_inventory.py) is `scripts/project_inventory.py`. Running it follows the [script consent](../../scripts/README.md#consent) rule.

```text
python3 -I scripts/project_inventory.py --root <dir> [--receipt <results.json>]...
```

| Argument | Meaning |
|---|---|
| `--root <dir>` | The project directory to inventory. |
| `--receipt <results.json>` | A result file of `eval/run_suites.py`, which carries `suites[].path`, `start`, `end` and `exit`. It may be repeated. |

| Exit | Result |
|---|---|
| Exit 0 | Prints exactly one JSON object with `schema` `tackle-project-inventory/1`. |
| Exit 2 | The root is missing or not a directory, or a receipt is unreadable or not a suite-registry result. Stdout stays empty, one diagnostic goes to stderr, and no partial output is printed. |

A file that is readable but holds unknown input, such as invalid JSON, becomes an `unknowns` entry and exit 0.

## What the inventory holds

The output is sorted and deterministic. Each list is always present:

| Field | Entries |
|---|---|
| `stack` | `{ecosystem, evidence}` for each manifest at the root, such as `node` for `package.json` and `python` for `pyproject.toml`. |
| `commands` | `{kind, command, source, observed}` for each declared command: `package.json` scripts, Makefile recipes and single-line `run:` steps of `.github/workflows/*.yml`. `kind` is `test`, `lint`, `build` or `other`. `source` is `<path>:<line>` of the line that holds the command text. `observed` is `false`, because a declared command is not a working command. |
| `instructions` | `{path, status}` for `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, the Copilot instructions and the Cursor and Windsurf rule files. `status` is `present`; presence is not evidence that anything read the file. |
| `conflicts` | `{kind, commands, sources}`. One entry per kind when two distinct instruction files name different commands, written in backticks on a line that mentions that kind. A symlink alias or two files that name the same command are no conflict. |
| `generated` | `{path, evidence}` for `.gitattributes` paths marked `linguist-generated`, and for well-known output directories that exist and are listed in `.gitignore`. |
| `integrations` | `{kind, name, source}`. `kind` is `ci`, `mcp`, `hooks` or `harness`; the name is the workflow path, the MCP server name, the hook event name or the harness. |
| `durations` | `{name, seconds, exit, source}`, only from a supplied receipt. `seconds` is `end − start`. |
| `unknowns` | `{category, reason}` for every category that could not be established, including `stack`, `commands`, `instructions` and `durations` when empty, and `databases`, `external-apis` and `issue-tracker`, which the script never inspects. |
| `skipped` | `{path, reason}` for a file that was not used. A sensitive name (`.env*`, keys, names with `secret` or `credential`, `.netrc`, `.npmrc`, `.pypirc`) has a reason that starts with `sensitive`. A symlink that resolves outside the root has a reason that names the `symlink`. An oversized or unreadable file gives its reason. |

## What the script does not do

- It runs no discovered command, and no MCP server or hook command.
- It opens no network socket, probes no service and reads no credential file.
- It opens no sensitive file and follows no symlink that leaves the root.
- It writes nothing under the root, the home directory, the temporary directory or the working directory.
