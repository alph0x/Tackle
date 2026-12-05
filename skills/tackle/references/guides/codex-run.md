# Codex RUN (opt in)

This standalone route is available when the owner explicitly chooses it and preauthorizes the exact existing files that the executor may update. It does not change the default desktop client, create a sandbox, approve new access, or complete a Tackle task on its own. Run it only in an already provisioned isolated environment that denies tool network and home/account access, confines the workspace and local check, and has the Codex app-server and its existing authentication. The host must enforce this isolation for the broker and check as well as the model; the script cannot establish it. The active app-server permission profile must report read-only filesystem and disabled network. The tool disables native shell and multi-agent tools and refuses command and elevation approvals.

Create a private JSON file outside the task workspace. Set `scope_preauthorized` to true only after the owner authorizes every exact write path for this run; this is a scoped preauthorization, not an interactive approval. The single-use receipt path is stable for this task and order and is also outside the workspace. Paths are relative to the physical workspace, refer to existing regular files, and must not contain symlinks or hard links. The whole workspace is inventoried and must contain no symlinks, hard links or special files. `read_paths` lists all files the roles may inspect, including the check program; `write_paths` is its subset and excludes the check program. The declared check must be available in the sandbox and must not modify the workspace. Use an exact argv array; shell strings or `sh -c` are not supported. The owner-supplied `task` states the authorized work, not a reviewer finding or expected result.

```json
{
  "workspace": "/sandbox/work",
  "read_paths": ["task.md", "source.txt", "tools/check.sh"],
  "write_paths": ["source.txt"],
  "check_argv": ["sh", "tools/check.sh"],
  "task": "Carry out the authorized work for this workspace.",
  "codex_bin": "/sandbox/bin/codex",
  "reviewer_model": "OWNER_CONFIRMED_REVIEWER",
  "executor_model": "OWNER_CONFIRMED_EXECUTOR",
  "reviewer_effort": "high",
  "executor_effort": "high",
  "permission_profile": "OWNER_CONFIGURED_PROFILE",
  "receipt_path": "/sandbox/records/task-receipt.json",
  "scope_preauthorized": false
}
```

After the owner supplies the bindings and explicitly authorizes the scope, invoke from the isolated environment:

```sh
python3 -I -B <skill>/scripts/codex_run.py --config /sandbox/records/task.json --record-dir /sandbox/records/task-run
```

The route asks one reviewer to run the declared check and return a finding for a failing existing implementation. It sends that exact response to a separate executor, accepts at most one native patch to the preauthorized existing files, then asks a fresh reviewer to run the same check on the corrected revision and return a verdict. A single-use receipt is created before dispatch. Reusing an accepted receipt returns the verified retained result without starting roles or checks, provided the configuration and entire workspace revision are unchanged. A stale or incomplete receipt stops before dispatch; after interruption or a partial write, inspect the retained evidence and reconcile manually before any new authorization. There is no automatic resume or retry.

`result.json` says `accepted` only when the actor-bound check and verdict, patch postimage and full workspace inventory agree; otherwise it says `incomplete`. `transport.jsonl` retains the native bidirectional messages and `server.stderr` retains server diagnostics. Exit 0 means the route's checks passed, 1 means the attempt is incomplete and 2 means the configuration or launch was refused. Preserve these records as evidence; independently review them before recording task completion. A route result does not waive other acceptance, budget, permissions or review requirements.
