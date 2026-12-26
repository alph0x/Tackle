# Scripts

Each script is a Python 3 file. The default path uses the standard library only. The optional judgment feature also needs its SDK when enabled. A guide names the script it uses
by its path under `scripts/` and states its arguments, results and exit codes. This manifest lists
every script under `scripts/`, recursively, with the sha256 of its file. A task that adds or changes
a script adds or updates its row. The manifest hashes every byte of each file. The lint runner hashes the capture script after removing trailing newline bytes. Its `lint.py` pin covers the entire file.

| Script | sha256 |
|---|---|
| [evaluation_rounds.py](evaluation_rounds.py) | `b8f68b367b91eb6cf27687a7680dac54a4d56fb6cb6e3ff93382bc66c771ef0e` |
| [correction_lineage.py](correction_lineage.py) | `38ad0d5ecc95ee721d9c15ad338c750b1dea78e96df3c8abdda9d087771eea60` |
| [adversary_checkpoints.py](adversary_checkpoints.py) | `8be44a5b646ad3aabf179bbf899f4e80c3d34382ce5b636c9eadb26e5d0a92dd` |
| [initiative.py](initiative.py) | `6f54144186bdf4e3683f7b8932e87fa85835b1c07f5253740ef7105fe3c4b073` |
| [roadmap.py](roadmap.py) | `cdf2f782fac5185690b65fcc6ee0bc5a49ce256cd0105db1821e3083257b41cb` |
| [roadmap_view.py](roadmap_view.py) | `78442f732fb702b0c547f01f0d847c0f28c2707bedde4be16aa0ad01b7ebee58` |
| [plan_view.py](plan_view.py) | `0e8828ac1328ccb7829027ce4918ed63cd309b445f0ad8c915c65e48bd16051c` |
| [plan_costs.py](plan_costs.py) | `01b17c066b7bc5082859d80f808ed887b7d2cd4b9a1cf3fe622ac7e5c1363da3` |
| [plan_diagram.py](plan_diagram.py) | `b8a1147a666bc5254b9b87d5d6cbad41ad25697a871b0b19a318deb1cfba7149` |
| [plan_page.py](plan_page.py) | `1f3ae96cac15bd295bc1a6b87d3e7d9b251d24cb6f81f4166d05a3adcca07eb1` |
| [architecture_map.py](architecture_map.py) | `e3a82e160b486413e366c7d4eaee8561144555947b40a6ef329bfa44d03f532c` |
| [prepared_job_example.py](prepared_job_example.py) | `afd30fa7071b734f0bc34b3735696989158da5aa68f941971b53e1fe00ef0b96` |
| [system_one_decide.py](system_one_decide.py) | `3307da7275085ac410423f24736a27e62edf28a58017a5ff22588784b4569f84` |
| [system_one_state.py](system_one_state.py) | `00f8b875a4ef11b4915b090df721e43c1c4a6ebdc9d05fa03057c88dc828d4db` |
| [codex_usage.py](codex_usage.py) | `1e585f9ee478e57737d3b9f08015a5446bcafbaf6b03e7ebcf0953c8fc53ebee` |
| [codex_run.py](codex_run.py) | `19b740390f8043470d80905b985a2099851229fcb8f42d5229f1fba607799bb3` |
| [record.py](record.py) | `27fe8f1d36af70c5528586220a915ae64dfe2773d1aee1bd5a33b9eff96b4624` |
| [migrate/schema.py](migrate/schema.py) | `6e7c3d3de8ca67089f0a5f395ebb14bb00e581fadaf4d1e9272707666a0d4809` |
| [migrate/step_3_to_4.py](migrate/step_3_to_4.py) | `effc084a74cb31c1aea0983e89bc94e0a08a3bd26137ec87ae9fc94b9c2846f5` |
| [migrate/step_4_to_5.py](migrate/step_4_to_5.py) | `ae4dcf1ee639aa556fccf4ddbc1b70229b942d84e6a365c12009023af717501b` |
| [migrate/step_pre3_to_3.py](migrate/step_pre3_to_3.py) | `b08e63d7182d5a51d30a1973ba3f098448a174e208e9739783688d7ca82ab4b3` |
| [migrate/compact.py](migrate/compact.py) | `e4b501c16d635f34cfaa38047e13b7bcfd38061b35cd87a77b4bfb0c3fecf95a` |
| [workspace_archive.py](workspace_archive.py) | `7a2be3c7317fc21581375b4935c876fdc533e41b7020b2dad6e3849eaec6136d` |
| [capture.py](capture.py) | `96f9dda1f82e70f4c4302da3cd5055b9ab8fb11594aa753ee205b7126c7797a3` |
| [evidence_capture.py](evidence_capture.py) | `048773a7dff5809499fedeabe82138be62fd5fc897dcf548df88eaab2647ea80` |
| [lint_runner.py](lint_runner.py) | `6bf29020818eb879ca59b2651e586a45d6546958174399b1238d6390f138b212` |
| [lint.py](lint.py) | `df4e67109d252da4b8eeccebcae0bf425a0b5df2dde5be38201468fe9931a90e` |
| [context_bundle.py](context_bundle.py) | `5bed1907877c5bb016d8555969eef0c564f70b11aa7bf707849b3cf4b1c0d63f` |
| [record_store.py](record_store.py) | `8983f36d60a19894cbc215b8d34a3805d82fa50d03195650af9c58d3b8e4d640` |
| [decompose_check.py](decompose_check.py) | `22a9efddfbcf7ef33dfeac625c3c2fcdd786b99bb3beda6f555b872f2c15a6f5` |
| [controlled_writing.py](controlled_writing.py) | `79e7fc56982c60db602c4216d1eb831b57b7aeefb545a26f8aed127378b8e74a` |
| [requirements_base.py](requirements_base.py) | `d6c34cf9ca5f4cbb82ecb98c56d412a97344264da5734d839b6bb153ee10f8d0` |
| [retro_confidence.py](retro_confidence.py) | `532d64b51b3c7f9b59c9e7edafb30c3d082cc0e1fa2051a200e0b48357d9c46f` |
| [attempts_over_budget.py](attempts_over_budget.py) | `b4e22922b00d537bf940d4749b26503a89c6231a1cddc94b8455f8d29aa78fd9` |
| [fluency_metrics.py](fluency_metrics.py) | `71a690b125021bae9f37a6484e2818c5634d24a8e73da25cd00e5903475a7d9d` |
| [change_impact.py](change_impact.py) | `6e08224aab968620d791059e93fddf815d30d569031a138f86c1e324878172cb` |
| [binding.py](binding.py) | `f06c71d96c212203f63dea4718c862dda426a251a536c6948907bab0c34af7d6` |
| [closure_check.py](closure_check.py) | `498b3468eae3bd93ad46b605825697acbeb641cb84e59e100602f413411c1ffb` |
| [project_inventory.py](project_inventory.py) | `4622dafd6a8eed2564f8477dfcb8592a9530044d34df8af14086bb056930ed62` |
| [hook_event.py](hook_event.py) | `90d2b802e5e0b2781fd38d364e17c0d062f909191ebda4d9418f2f378394ad06` |
| [footprint.py](footprint.py) | `b60df38d3e2e44482591a2668d7cb0ba777ee9ea3920997b6d0d85ad9cc7454b` |

## Consent

A script is a Python 3 file under `scripts/` that a guide tells the agent to run or import. A
documented one-line check command, such as a retro metric command, is not a script.

Running or importing a script needs the owner's explicit authorization, under the shared
[decision and communication policy](../references/guides/communication.md). Prefer an equivalent
harness capability when one exists. A prior general request to plan or run does not count unless it
names the script use, except for `lint.py` below.

An explicit Tackle plan or run request authorizes [lint.py](lint.py), which runs the lint rows, for
that request and authorizes no other script. An explicit owner request for a feature whose documented
procedure is a script authorizes that script for that request, such as the plan view, a migration, or a
System One use that the workspace recorded `yes` for. Otherwise a general request to plan or run
authorizes no script. A script being part of the install authorizes nothing.

Declining is a normal outcome. The affected record is reported unavailable or produced by another
permitted route, such as an equivalent harness capability or the project's own tools; it is never faked.

The optional [record writer](record.py) writes the seven workspace forms after explicit authorization
for that tool or its documented feature. Its [API and manual forms](../references/guides/usage-observability.md#record-writing-and-manual-fallback) do not change the consent policy above.

## Python version

Except for the standalone record writer, the scripts need Python 3.10 or later. Their default path uses the standard library only. `record.py` supports Python 3.9 or later with isolated `python3 -I`; it imports no other shipped
script. The repository's full test registry runs on Python 3.10 and on the current Python; the record
writer's Python 3.9 invocation is checked separately.

The record writer requires POSIX locking and descriptor-relative no-follow filesystem operations. `record.py` and `workspace_archive.py` import `fcntl` and need a supported POSIX environment.
Its workspace path is existing, absolute and physical: no component may be a symlink (including
macOS `/tmp` aliases). When these operations are unavailable, including native Windows, use the
[manual record fallback](../references/guides/usage-observability.md#record-writing-and-manual-fallback).

## Windows

For scripts other than `record.py`, `roadmap.py` and `workspace_archive.py`:

On Windows, run a script with `py -3` (or `python`) in place of `python3`, for example
`py -3 -I <skill>/scripts/plan_view.py ...`. The lint rows, which `lint.py` runs with `sh`, and the
release self-lint gates are POSIX shell programs: run them in a POSIX shell such as Git Bash or WSL. For `record.py`, `roadmap.py` and `workspace_archive.py`, use an existing supported POSIX environment when needed; the manual record fallback above also remains available. The `compress` and `expand` commands of `footprint.py` read the archive catalog through `workspace_archive.py` and need the same environment.

## Execution surfaces

These scripts start a child process. The [Consent](#consent) section decides whether a run is allowed. A test keeps this table equal to that set.

| Script | Starts | Decided by | Consent | Confinement |
|---|---|---|---|---|
| [`roadmap.py`](./roadmap.py) | `git rev-parse`, `git check-ignore` and `git ls-files` | constant template plus validated argument | [Consent](#consent) | repository root, no shell |
| [`codex_run.py`](./codex_run.py) | configured Codex app-server and one declared acceptance check per reviewer | caller's specification | [Consent](#consent) | caller-provided isolated environment; app-server read-only profile; no native shell or network tools; check timeout 300 seconds |
| [`lint.py`](./lint.py) | `sh -c` with one lint row program per row; `initiative.py --lint` for adopted members | constant template plus validated argument | [Consent](#consent) | none |
| [`lint_runner.py`](./lint_runner.py) | the capture script once per lint row; `initiative.py --lint` for adopted members; parses `lint.py` with `ast` without running it | pinned file | [Consent](#consent) | isolated interpreter; working directory is the current directory at start; `lint.py` pinned by sha256; the row program it captures gets the configured timeout |
| [`capture.py`](./capture.py) | the argv a capture specification declares | caller's specification | [Consent](#consent) | working directory is the current directory at start; timeout from the specification |
| [`evidence_capture.py`](./evidence_capture.py) | the argv configured at the top of the script; by default an isolated unittest discovery | constant in the script | [Consent](#consent) | working directory is the current directory at start; timeout set in the script |
| [`attempts_over_budget.py`](./attempts_over_budget.py) | `awk` with a fixed program over the history files | constant in the script | [Consent](#consent) | none |
| [`prepared_job_example.py`](./prepared_job_example.py) | an isolated Python one-line check of the example job | environment switch between constants | [Consent](#consent) | isolated interpreter; working directory is the current directory at start |
| [`migrate/compact.py`](./migrate/compact.py) | `lint.py --row N` per row, the lifecycle `sh -c` command from the shipped retro template, and for `usage-prefix` read-only `git rev-parse` and `git cat-file` in the named source repository | constant template plus validated argument; shipped template text, bound to the install identity | [Consent](#consent) | isolated interpreter for lint rows; working directory is a disposable project copy for lint rows and the candidate workspace for the lifecycle command; 300-second timeout; own process group; install identity rechecked |
| [`closure_check.py`](./closure_check.py) | `lint.py --row N` for rows 14 and 17 | constant template plus validated argument | [Consent](#consent) | isolated interpreter; working directory is a disposable copy of the workspace files the rows read; 300-second timeout; own process group |

## Harness adapters

[`hook_event.py`](hook_event.py) defines the shared hook event envelope (`tackle-hook-event/1`), the harness
registry format (`tackle-harness-registry/1`) and the minimum adapter contract (`tackle-adapter/1`). Its module
docstring states every field and the version rule. Adding a harness takes one adapter module and one registry entry,
and no hook changes.

An adapter is one Python module named after its registry id. It defines `CONTRACT`, `ID`, `SURFACES` (each surface
with its supported versions), `CAPABILITIES`, `TOOL_MAP`, `LIMITS` and `EVIDENCE`, and the functions `detect`,
`parse`, `respond` and `config_targets`. `CAPABILITIES` equals the capabilities its registry entry marks `verified`,
`documented-unverified` or `partial`. `parse` returns `None` for an event the adapter does not claim, and
`config_targets` opens no file. No adapter function starts a process, opens a network connection or writes a file.

The sender is the one registry entry whose signals match the payload and the environment, never the file that loaded
the hook, and `CLAUDE_PROJECT_DIR` is not a signal. An unknown sender gets no binding session. A sender other than the
adapter's own harness gets the portable response: a deny is exit 2 with the reason on stderr.

Each adapter comes with contract fixtures (`tackle-hook-fixture/1`): one recorded native payload per supported
surface, version and event, one payload from another sender and one event it does not claim. The contract kit replays
them:

```sh
python3 -I <skill>/scripts/hook_event.py kit --adapter <adapter .py> --registry <registry .json> --fixtures <directory>
```

It prints one JSON report and exits 0 with no finding, 1 with findings and 2 on a usage error or unreadable input.
`hook_event.py validate --kind envelope|registry|fixture --file <file>` checks one document and exits 0 or 1 the same
way. The kit imports the adapter module into its own process, so running it needs the authorization any script needs
([Consent](#consent)).
