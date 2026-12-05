#!/usr/bin/env python3
"""Opt-in Codex app-server review/repair route; run only inside an existing sandbox."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import select
import subprocess
import sys
import tempfile
import time
import uuid

TOOL = {"type": "function", "name": "inspect_task", "description":
        "Read an allowed task file or run the declared acceptance check. "
        "For read supply its exact relative path; for check omit path.",
        "inputSchema": {"type": "object", "additionalProperties": False,
                        "required": ["operation"], "properties": {
                            "operation": {"type": "string", "enum": ["read", "check"]},
                            "path": {"type": "string"}}}}
EXECUTOR_TOOL = {"type": "function", "name": "inspect_task", "description":
                 "Read an allowed task file by exact relative path. Acceptance is run by the independent reviewer.",
                 "inputSchema": {"type": "object", "additionalProperties": False,
                                 "required": ["operation", "path"], "properties": {
                                     "operation": {"type": "string", "enum": ["read"]},
                                     "path": {"type": "string"}}}}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def local_file(root, name):
    require(isinstance(name, str) and name and "\\" not in name, "invalid relative path")
    path = PurePosixPath(name)
    require(not path.is_absolute() and str(path) == name and all(p not in (".", "..") for p in path.parts),
            "invalid relative path")
    current = root
    for part in path.parts:
        current = current / part
        require(not current.is_symlink(), "symlink in task path")
    require(current.is_file() and current.resolve().is_relative_to(root), "task file missing or outside workspace")
    return current


def load_config(path):
    cfg = json.loads(Path(path).read_text())
    fields = {"workspace", "read_paths", "write_paths", "check_argv", "task", "codex_bin",
              "reviewer_model", "executor_model", "reviewer_effort", "executor_effort", "permission_profile", "receipt_path",
              "scope_preauthorized"}
    require(isinstance(cfg, dict) and set(cfg) == fields, "config fields differ from contract")
    root = Path(cfg["workspace"])
    require(root.is_absolute() and root.is_dir() and root.resolve() == root, "workspace must be a physical absolute directory")
    for key in ("read_paths", "write_paths"):
        require(isinstance(cfg[key], list) and cfg[key] and len(set(cfg[key])) == len(cfg[key]), "invalid paths")
        for name in cfg[key]:
            local_file(root, name)
    require(set(cfg["write_paths"]).issubset(cfg["read_paths"]), "writes must be readable")
    require(isinstance(cfg["check_argv"], list) and cfg["check_argv"] and
            all(isinstance(s, str) and s and "\x00" not in s for s in cfg["check_argv"]), "invalid check argv")
    argv = cfg["check_argv"]
    if argv[0] == "sh":
        require(len(argv) > 1 and not argv[1].startswith("-"), "shell check requires a script path")
        program = argv[1]
    else:
        program = argv[0]
    require(program in cfg["read_paths"] and program not in cfg["write_paths"], "check program must be an immutable declared input")
    if argv[0] != "sh":
        require(os.access(local_file(root, program), os.X_OK), "check program is not executable")
    require(cfg["scope_preauthorized"] is True, "explicit scoped preauthorization required")
    for key in ("task", "reviewer_model", "executor_model", "reviewer_effort", "executor_effort", "permission_profile"):
        require(isinstance(cfg[key], str) and cfg[key].strip(), "empty configuration field")
    require(Path(cfg["codex_bin"]).is_absolute() and Path(cfg["codex_bin"]).is_file(), "codex executable missing")
    receipt = Path(cfg["receipt_path"])
    require(receipt.is_absolute() and not receipt.is_relative_to(root) and receipt.parent.is_dir()
            and receipt.parent.resolve() == receipt.parent, "receipt must be outside workspace with physical parent")
    return cfg


def snapshot(root, names):
    # Observe the whole bounded workspace, not just files exposed to a model.
    result = {}
    for directory, subdirs, files in os.walk(root, followlinks=False):
        for name in sorted(subdirs + files):
            path = Path(directory) / name
            require(not path.is_symlink(), "workspace contains a symlink")
            info = path.stat()
            if path.is_dir():
                result[path.relative_to(root).as_posix()] = "directory:" + str(info.st_mode & 0o777)
                continue
            require(path.is_file() and info.st_nlink == 1 and info.st_size <= 16777216, "unsupported workspace entry")
            rel = path.relative_to(root).as_posix()
            result[rel] = digest(path.read_bytes()) + ":" + str(info.st_mode & 0o777)
            require(len(result) <= 10000, "workspace inventory too large")
    for name in names:
        require(name in result, "declared task input missing")
    return result


def apply_update(data, diff):
    """Replay the native unified diff strictly; no fuzzy or ambiguous hunks."""
    source = data.decode("utf-8").splitlines(keepends=True)
    result, old, index = [], 0, 0
    lines = diff.splitlines(keepends=True)
    require(lines, "empty diff")
    while index < len(lines):
        match = re.fullmatch(r"@@ -([0-9]+)(?:,([0-9]+))? \+([0-9]+)(?:,([0-9]+))? @@\n", lines[index])
        require(match is not None, "unsupported patch header")
        a, n, b, m = (int(s) if s is not None else 1 for s in match.groups())
        start = a - 1 if n else a
        require(old <= start <= len(source), "invalid source hunk")
        result.extend(source[old:start])
        require(len(result) == (b - 1 if m else b), "invalid destination hunk")
        old, index, added = start, index + 1, 0
        while index < len(lines) and not lines[index].startswith("@@ "):
            require(lines[index] and lines[index][0] in " +-", "unsupported patch line")
            code, line = lines[index][0], lines[index][1:]
            if code != "+":
                require(old < len(source) and source[old] == line, "patch preimage mismatch")
                old += 1
            if code != "-":
                result.append(line)
                added += 1
            index += 1
        require(old - start == n and added == m, "patch hunk counts mismatch")
    return "".join(result + source[old:]).encode()


def patch_postimages(root, changes, allowed):
    require(isinstance(changes, list) and changes, "empty file change")
    output = {}
    for change in changes:
        require(isinstance(change, dict) and change.get("kind") == {"type": "update", "move_path": None},
                "only existing-file updates supported")
        path = Path(change.get("path", ""))
        require(path.is_absolute() and path.is_relative_to(root), "patch outside workspace")
        name = path.relative_to(root).as_posix()
        require(name in allowed and name not in output, "patch outside write scope or duplicate")
        original = local_file(root, name).read_bytes()
        output[name] = digest(apply_update(original, change.get("diff", ""))) + ":" + str(local_file(root, name).stat().st_mode & 0o777)
    return output


class Relay:
    def __init__(self, process, cfg, record):
        self.proc, self.cfg, self.record = process, cfg, record
        self.root = Path(cfg["workspace"])
        self.replies, self.terminals, self.threads = {}, {}, {}
        self.starts, self.approved = {}, None
        self.checks, self.patches = [], []
        self.tool_calls = {}
        self.active, self.starting, self.expected_revision = None, None, None
        self.sequence, self.finals = 0, {}
        self.deadline = time.monotonic() + 1800

    def send(self, obj):
        raw = (json.dumps(obj, ensure_ascii=False) + "\n").encode()
        self.record.write(json.dumps(["client", base64.b64encode(raw).decode()]) + "\n")
        self.record.flush()
        self.proc.stdin.write(raw)
        self.proc.stdin.flush()

    def read(self):
        remaining = self.deadline - time.monotonic()
        require(remaining > 0 and select.select([self.proc.stdout], [], [], remaining)[0], "app-server timed out")
        raw = self.proc.stdout.readline()
        require(raw, "server closed before terminal event")
        self.sequence += 1
        self.record.write(json.dumps(["server", base64.b64encode(raw).decode()]) + "\n")
        self.record.flush()
        msg = json.loads(raw)
        method, p = msg.get("method"), msg.get("params", {})
        event_thread, event_turn = p.get("threadId"), p.get("turnId")
        if self.active is None and self.starting and event_thread == self.starting[0] and event_turn:
            self.active = (event_thread, event_turn)
            self.threads[self.active] = self.starting[1]
        if not method and "id" in msg:
            require(msg["id"] not in self.replies, "duplicate response")
            self.replies[msg["id"]] = msg
        elif method == "item/tool/call" and p.get("tool") == "inspect_task":
            self.inspect(msg)
        elif method == "item/started" and p.get("item", {}).get("type") == "fileChange":
            key = (p["threadId"], p["turnId"], p["item"]["id"])
            require(key[:2] == self.active and self.threads.get(self.active) == "executor" and key not in self.starts,
                    "unbound or duplicate patch start")
            self.starts[key] = p["item"]
        elif method == "item/fileChange/requestApproval":
            self.approve_patch(msg)
        elif method == "serverRequest/resolved" and self.approved and p.get("requestId") == self.approved[4]:
            require(p.get("threadId") == self.approved[0][0] and not self.approved[5], "unbound patch resolution")
            self.approved[5] = True
        elif method == "item/completed" and p.get("item", {}).get("type") == "fileChange":
            key = (p["threadId"], p["turnId"], p["item"]["id"])
            require(self.approved and key == self.approved[0] and self.approved[5] and p["item"].get("status") == "completed",
                    "unbound or incomplete patch")
            require(p["item"].get("changes") == self.approved[1], "patch completion changed")
            after = snapshot(self.root, self.cfg["read_paths"])
            require(after == {**self.approved[3], **self.approved[2]}, "patch postimage or workspace inventory mismatch")
            self.patches.append({"thread": key[0], "turn": key[1], "item": key[2], "revision": after})
            self.approved = None
        elif method == "item/completed" and p.get("item", {}).get("type") == "agentMessage":
            item = p["item"]
            key = (p.get("threadId"), p.get("turnId"), item.get("id"))
            require(key[:2] == self.active and key not in self.finals, "unbound or duplicate message")
            self.finals[key] = (self.sequence, item)
        elif method == "item/completed" and p.get("item", {}).get("type") == "dynamicToolCall":
            item = p["item"]
            key = (p.get("threadId"), p.get("turnId"), item.get("id"))
            call = self.tool_calls.get(key)
            require(key[:2] == self.active and call is not None and not call.get("completed")
                    and item.get("tool") == "inspect_task" and item.get("arguments") == call["arguments"]
                    and item.get("success") is call["success"] and item.get("contentItems") == call["content"],
                    "unbound or inconsistent tool completion")
            call["completed"] = self.sequence
        elif method in ("item/started", "item/completed") and p.get("item", {}).get("type") in ("commandExecution", "mcpToolCall", "webSearch"):
            raise ValueError("unexpected native effect")
        elif method == "turn/completed":
            key = (p["threadId"], p["turn"]["id"])
            require(key == self.active and key not in self.terminals, "unbound or duplicate terminal")
            self.terminals[key] = p["turn"]
        elif method and "id" in msg:
            # Never approve commands, escalation, owner answers, unknown tools or wider grants.
            if method.endswith("/requestApproval"):
                self.send({"id": msg["id"], "result": {"decision": "decline"}})
            else:
                self.send({"id": msg["id"], "error": {"code": -32601, "message": "not permitted"}})

    def inspect(self, msg):
        p, args = msg["params"], msg["params"].get("arguments")
        key = (p.get("threadId"), p.get("turnId"))
        if self.active is None and self.starting and key[0] == self.starting[0]:
            self.active = key
            self.threads[key] = self.starting[1]
        require(key == self.active and key in self.threads and isinstance(args, dict), "unbound inspection")
        call_key = (*key, p.get("callId"))
        require(isinstance(call_key[2], str) and call_key[2] and call_key not in self.tool_calls,
                "invalid or duplicate inspection call")
        op = args.get("operation")
        success = True
        if op == "read" and set(args) == {"operation", "path"}:
            require(args["path"] in self.cfg["read_paths"], "read outside scope")
            data = local_file(self.root, args["path"]).read_bytes()
            require(len(data) <= 1048576, "file too large")
            text = data.decode("utf-8")
        elif op == "check" and set(args) == {"operation"}:
            if self.threads[key] == "executor":
                success = False
                text = json.dumps({"status": "denied", "reason": "acceptance is reserved for an independent reviewer"})
            else:
                require(self.threads[key] in ("diagnosis", "review"), "invalid check actor")
                require(not any((x["thread"], x["turn"]) == key for x in self.checks), "duplicate check")
                before = snapshot(self.root, self.cfg["read_paths"])
                require(before == self.expected_revision, "check revision is stale")
                argv = self.cfg["check_argv"]
                if argv[0] == "sh":
                    command = ["/bin/sh", str(local_file(self.root, argv[1])), *argv[2:]]
                else:
                    command = [str(local_file(self.root, argv[0])), *argv[1:]]
                proc = subprocess.run(command, cwd=self.root, capture_output=True, timeout=300,
                                      env={"PATH": "/usr/bin:/bin", "TMPDIR": "/tmp"})
                after = snapshot(self.root, self.cfg["read_paths"])
                require(proc.returncode >= 0 and before == after and len(proc.stdout) + len(proc.stderr) <= 1048576,
                        "check failed abnormally, changed inputs or output too large")
                result = {"exit": proc.returncode, "stdout": proc.stdout.decode("utf-8"),
                          "stderr": proc.stderr.decode("utf-8"), "revision": before}
                self.checks.append({"thread": key[0], "turn": key[1], "call_id": call_key[2], "result": result})
                text = json.dumps(result, ensure_ascii=False)
        else:
            raise ValueError("invalid inspection request")
        content = [{"type": "inputText", "text": text}]
        self.tool_calls[call_key] = {"arguments": args, "content": content, "success": success}
        self.send({"id": msg["id"], "result": {"success": success, "contentItems": content}})

    def approve_patch(self, msg):
        p = msg["params"]
        key = (p.get("threadId"), p.get("turnId"), p.get("itemId"))
        require(type(msg.get("id")) is int and key[:2] == self.active and self.threads.get(key[:2]) == "executor" and self.approved is None and not self.patches and
                p.get("grantRoot") is None and key in self.starts, "unbound patch request")
        item = self.starts.pop(key)
        require(item.get("status") == "inProgress", "patch not in progress")
        before = snapshot(self.root, self.cfg["read_paths"])
        require(before == self.expected_revision, "preapproval revision differs from diagnosis")
        postimages = patch_postimages(self.root, item.get("changes"), set(self.cfg["write_paths"]))
        require(any(postimages[k] != before[k] for k in postimages), "patch has no change")
        self.approved = [key, item["changes"], postimages, before, msg["id"], False]
        self.send({"id": msg["id"], "result": {"decision": "accept"}})

    def rpc(self, rid, method, **params):
        self.send({"id": rid, "method": method, "params": params})
        while rid not in self.replies:
            self.read()
        msg = self.replies.pop(rid)
        require("error" not in msg, "app-server request failed: " + str(msg.get("error")))
        return msg["result"]

    def role(self, name, model, effort, prompt):
        settings = self.rpc(name + "/thread", "thread/start", cwd=str(self.root), model=model,
                            allowProviderModelFallback=False, approvalPolicy="on-request", approvalsReviewer="user",
                            permissions=self.cfg["permission_profile"], dynamicTools=[EXECUTOR_TOOL if name == "executor" else TOOL],
                            config={"model_reasoning_effort": effort, "agents.max_depth": 0})
        require(settings.get("activePermissionProfile") == {"id": self.cfg["permission_profile"], "extends": None}
                and settings.get("sandbox") == {"type": "readOnly", "networkAccess": False}
                and settings.get("cwd") == str(self.root) and settings.get("model") == model
                and settings.get("reasoningEffort") == effort and settings.get("approvalPolicy") == "on-request"
                and settings.get("approvalsReviewer") == "user", "unexpected role binding or permission profile")
        thread = settings["thread"]["id"]
        require(all(k[0] != thread for k in self.threads), "reused role thread")
        require(self.active is None, "previous role still active")
        self.starting = (thread, name)
        reply = self.rpc(name + "/turn", "turn/start", threadId=thread, effort=effort,
                         clientUserMessageId=str(uuid.uuid4()), input=[{"type": "text", "text": prompt}])
        key = (thread, reply["turn"]["id"])
        require(self.active in (None, key), "turn identity changed")
        self.active, self.starting = key, None
        self.threads[key] = name
        while key not in self.terminals:
            self.read()
        terminal = self.terminals[key]
        answers = [x for x in terminal.get("items", []) if x.get("type") == "agentMessage"
                   and x.get("phase") == "final_answer" and x.get("delivery") is None and x.get("questions") is None]
        require(terminal.get("status") == "completed" and len(answers) == 1 and not self.approved, "incomplete role")
        answer = answers[0]
        completed = self.finals.get((key[0], key[1], answer.get("id")))
        require(completed is not None and completed[1] == answer, "terminal verdict lacks matching native item completion")
        role_checks = [x for x in self.checks if (x["thread"], x["turn"]) == key]
        if name in ("diagnosis", "review"):
            call = self.tool_calls.get((*key, role_checks[0]["call_id"])) if len(role_checks) == 1 else None
            require(call is not None and call.get("completed", 0) > 0 and call["completed"] < completed[0],
                    "verdict precedes completed check")
        self.active = None
        return key, answer["text"]


def run(cfg, directory):
    root = Path(cfg["workspace"])
    # The caller must launch this broker inside a pre-existing isolated environment;
    # the server additionally validates its own read-only, network-denied profile.
    cmd = [cfg["codex_bin"], "--disable", "multi_agent", "--disable", "multi_agent_v2",
           "--disable", "shell_tool", "--disable", "unified_exec", "--disable", "apps",
           "--disable", "browser_use", "-c", "mcp_servers={}", "-c", "agents.max_depth=0", "app-server"]
    with (directory / "transport.jsonl").open("x", encoding="utf-8") as transport, (directory / "server.stderr").open("xb") as err:
        proc = subprocess.Popen(cmd, cwd=root, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err, bufsize=0)
        relay = Relay(proc, cfg, transport)
        try:
            relay.rpc("init", "initialize", clientInfo={"name": "tackle_codex_run", "version": "1"},
                      capabilities={"experimentalApi": True})
            relay.send({"method": "initialized"})
            initial = snapshot(root, cfg["read_paths"])
            relay.expected_revision = initial
            context = ("\n\nInspectable paths: " + json.dumps(cfg["read_paths"]) +
                       "\nDeclared acceptance argv: " + json.dumps(cfg["check_argv"]) + "\n\n" + cfg["task"])
            diag_prompt = ("Review the existing task implementation against its brief. "
                           "Use inspect_task check before diagnosing. Do not edit. "
                           "Return JSON with verdict HOLD and a concrete finding if the check fails." + context)
            diag, finding = relay.role("diagnosis", cfg["reviewer_model"], cfg["reviewer_effort"], diag_prompt)
            report = json.loads(finding)
            require(isinstance(report, dict) and report.get("verdict") == "HOLD" and isinstance(report.get("finding"), str)
                    and report["finding"].strip(), "diagnosis did not return HOLD and a finding")
            diag_checks = [x for x in relay.checks if (x["thread"], x["turn"]) == diag]
            require(len(diag_checks) == 1 and diag_checks[0]["result"]["exit"] != 0
                    and diag_checks[0]["result"]["revision"] == initial and snapshot(root, cfg["read_paths"]) == initial,
                    "diagnosis missing its failed check or revision changed")
            executor_prompt = ("Implement the task within the declared write scope using native apply_patch. "
                               "You may read allowed files; the independent reviewer runs acceptance after your patch. "
                               "The following is the exact independent review response; do not alter it:\n"
                               + finding + "\n\nAuthorized write paths: " + json.dumps(cfg["write_paths"]) + context)
            executor, _ = relay.role("executor", cfg["executor_model"], cfg["executor_effort"], executor_prompt)
            require(len(relay.patches) == 1 and relay.patches[0]["thread"] == executor[0], "executor patch missing")
            revision = snapshot(root, cfg["read_paths"])
            require(revision == relay.patches[0]["revision"] and revision != initial, "corrected revision mismatch")
            relay.expected_revision = revision
            review_prompt = ("Independently review the corrected task implementation. Use inspect_task check. "
                             "Return JSON with verdict ACCEPT only if the declared acceptance passes." + context)
            review, verdict = relay.role("review", cfg["reviewer_model"], cfg["reviewer_effort"], review_prompt)
            final = json.loads(verdict)
            checks = [x for x in relay.checks if (x["thread"], x["turn"]) == review]
            require(isinstance(final, dict) and final.get("verdict") == "ACCEPT" and len(checks) == 1
                    and checks[0]["result"]["exit"] == 0 and checks[0]["result"]["revision"] == revision
                    and snapshot(root, cfg["read_paths"]) == revision, "final review or check not bound to corrected revision")
            result = {"outcome": "accepted", "diagnosis": list(diag), "executor": list(executor), "review": list(review),
                      "finding_sha256": digest(finding.encode()), "revision": revision, "checks": relay.checks,
                      "patches": relay.patches, "patch_authority": "caller-preauthorized-exact-paths"}
        finally:
            proc.stdin.close()
            proc.stdin = None
            try:
                tail, _ = proc.communicate(timeout=20)
            except subprocess.TimeoutExpired:
                proc.terminate()
                tail, _ = proc.communicate(timeout=10)
            for raw in tail.splitlines(keepends=True):
                transport.write(json.dumps(["server", base64.b64encode(raw).decode()]) + "\n")
                msg = json.loads(raw)
                require("id" not in msg and msg.get("method") in ("thread/status/changed", "thread/tokenUsage/updated"),
                        "unexpected server output after final turn")
            require(proc.returncode == 0, "app-server did not terminate cleanly")
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True)
    parser.add_argument("--record-dir", required=True)
    args = parser.parse_args()
    try:
        cfg = load_config(args.config)
        directory = Path(args.record_dir)
        root = Path(cfg["workspace"])
        config_path = Path(args.config).resolve()
        require(not config_path.is_relative_to(root), "config must be outside workspace")
        config_hash = digest(config_path.read_bytes())
        require(directory.is_absolute() and not directory.is_relative_to(root)
                and directory.parent.resolve() == directory.parent, "record directory must be outside workspace")
        require(not Path(cfg["receipt_path"]).is_relative_to(directory), "receipt must be separate from records")
        receipt = Path(cfg["receipt_path"])
        if receipt.exists() or receipt.is_symlink():
            require(not receipt.is_symlink() and receipt.is_file() and receipt.stat().st_nlink == 1,
                    "invalid existing receipt")
            saved = json.loads(receipt.read_text())
            require(saved.get("state") == "accepted" and saved.get("config_sha256") == config_hash,
                    "existing receipt is incomplete or belongs to another configuration")
            old_dir = Path(saved.get("records", ""))
            require(old_dir.is_absolute() and not old_dir.is_relative_to(root) and old_dir.is_dir()
                    and old_dir.resolve() == old_dir, "invalid retained record directory")
            require(not directory.exists() or directory == old_dir, "record directory belongs to another attempt")
            old_result = old_dir / "result.json"
            require(not old_result.is_symlink() and old_result.is_file() and old_result.stat().st_nlink == 1,
                    "invalid retained result")
            raw = old_result.read_bytes()
            result = json.loads(raw)
            require(digest(raw) == saved.get("result_sha256") and result.get("outcome") == "accepted"
                    and result.get("revision") == saved.get("revision")
                    and snapshot(root, cfg["read_paths"]) == result["revision"], "retained result or revision is stale")
            for artifact in ("transport.jsonl", "server.stderr"):
                source = old_dir / artifact
                require(not source.is_symlink() and source.is_file() and source.stat().st_nlink == 1
                        and digest(source.read_bytes()) == result.get(artifact + "_sha256"),
                        "retained native evidence is stale")
            print(json.dumps(result, ensure_ascii=False))
            return 0
        require(not directory.exists(), "record directory must be new")
        directory.mkdir(mode=0o700)
        fd = os.open(receipt, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "w") as stream:
            json.dump({"state": "started", "config_sha256": config_hash, "records": str(directory)}, stream)
            stream.flush()
            os.fsync(stream.fileno())
        try:
            result = run(cfg, directory)
        except Exception as exc:
            result = {"outcome": "incomplete", "reason": str(exc)}
        if result["outcome"] == "accepted":
            for artifact in ("transport.jsonl", "server.stderr"):
                source = directory / artifact
                require(not source.is_symlink() and source.is_file() and source.stat().st_nlink == 1,
                        "native evidence missing")
                result[artifact + "_sha256"] = digest(source.read_bytes())
        result_path = directory / "result.json"
        result_path.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
        if result["outcome"] == "accepted":
            require(snapshot(root, cfg["read_paths"]) == result["revision"], "revision changed before receipt")
            payload = {"state": "accepted", "config_sha256": config_hash, "records": str(directory),
                       "result_sha256": digest(result_path.read_bytes()), "revision": result["revision"]}
            with tempfile.NamedTemporaryFile(mode="w", dir=receipt.parent, prefix=".tackle-receipt-", delete=False) as stream:
                temporary = Path(stream.name)
                json.dump(payload, stream)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, receipt)
        print(json.dumps(result, ensure_ascii=False))
        return 0 if result["outcome"] == "accepted" else 1
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        print(str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
