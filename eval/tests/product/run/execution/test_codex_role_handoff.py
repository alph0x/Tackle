"""Codex role handoff must bind checks, patch custody and the single-use receipt."""
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[5]
SPEC = importlib.util.spec_from_file_location("tackle_codex_run", ROOT / "skills/tackle/scripts/codex_run.py")
route = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(route)


class Process:
    def __init__(self, events=b""):
        self.stdin = io.BytesIO()
        self.stdout = io.BytesIO(events)


class HandoffTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name).resolve()
        self.root = self.base / "work"
        self.root.mkdir()
        (self.root / "item.txt").write_text("old\n")
        (self.root / "check.sh").write_text("exit 0\n")
        self.cfg = {"workspace": str(self.root), "read_paths": ["item.txt", "check.sh"],
                    "write_paths": ["item.txt"], "check_argv": ["sh", "check.sh"], "task": "Do the task.",
                    "codex_bin": "/bin/sh", "reviewer_model": "reviewer", "executor_model": "executor",
                    "reviewer_effort": "high", "executor_effort": "high", "permission_profile": "scoped-run",
                    "receipt_path": str(self.base / "receipt.json"), "scope_preauthorized": True}
        self.before = route.snapshot(self.root, self.cfg["read_paths"])
        self.relay = route.Relay(Process(), self.cfg, io.StringIO())
        self.relay.active = ("executor", "turn")
        self.relay.threads[self.relay.active] = "executor"
        self.relay.expected_revision = self.before

    def patch_request(self):
        item = {"status": "inProgress", "changes": [{"path": str(self.root / "item.txt"),
                 "kind": {"type": "update", "move_path": None}, "diff": "@@ -1 +1 @@\n-old\n+new\n"}]}
        key = ("executor", "turn", "patch")
        self.relay.starts[key] = item
        return {"id": 7, "params": {"threadId": key[0], "turnId": key[1], "itemId": key[2], "grantRoot": None}}, item

    def test_wrong_or_retired_actor_cannot_request_patch(self):
        msg, _ = self.patch_request()
        self.relay.active = None
        with self.assertRaisesRegex(ValueError, "unbound patch"):
            self.relay.approve_patch(msg)
        self.assertEqual(self.relay.proc.stdin.getvalue(), b"")

    def test_patch_must_start_from_diagnosed_revision(self):
        msg, _ = self.patch_request()
        (self.root / "item.txt").write_text("other\n")
        with self.assertRaisesRegex(ValueError, "differs from diagnosis"):
            self.relay.approve_patch(msg)
        self.assertEqual(self.relay.proc.stdin.getvalue(), b"")

    def test_unexpected_sibling_invalidates_approved_patch_completion(self):
        msg, item = self.patch_request()
        self.relay.approve_patch(msg)
        self.relay.approved[5] = True
        (self.root / "item.txt").write_text("new\n")
        (self.root / "unapproved.txt").write_text("surprise\n")
        event = {"method": "item/completed", "params": {"threadId": "executor", "turnId": "turn",
                 "item": {**item, "id": "patch", "type": "fileChange", "status": "completed"}}}
        self.relay.proc.stdout = io.BytesIO((json.dumps(event) + "\n").encode())
        with mock.patch.object(route.select, "select", return_value=([self.relay.proc.stdout], [], [])):
            with self.assertRaisesRegex(ValueError, "inventory mismatch"):
                self.relay.read()

    def test_check_belongs_to_live_review_and_cannot_repeat(self):
        self.relay.active = ("reviewer", "turn")
        self.relay.threads[self.relay.active] = "review"
        msg = {"id": 1, "params": {"threadId": "reviewer", "turnId": "turn", "callId": "check", "arguments": {"operation": "check"}}}
        self.relay.inspect(msg)
        self.assertEqual(self.relay.checks[0]["result"]["exit"], 0)
        msg["params"]["callId"] = "second-check"
        with self.assertRaisesRegex(ValueError, "duplicate check"):
            self.relay.inspect(msg)
        self.relay.active = None
        with self.assertRaisesRegex(ValueError, "unbound inspection"):
            self.relay.inspect(msg)

    def test_executor_check_is_denied_without_interrupting_or_running_checker(self):
        self.relay.patches.append({"thread": "executor", "turn": "turn", "item": "patch"})
        msg = {"id": 11, "params": {"threadId": "executor", "turnId": "turn", "callId": "attempt",
                                      "arguments": {"operation": "check"}}}
        with mock.patch.object(route.subprocess, "run") as run:
            self.relay.inspect(msg)
        run.assert_not_called()
        self.assertEqual(self.relay.checks, [])
        self.assertEqual(len(self.relay.patches), 1)
        reply = json.loads(self.relay.proc.stdin.getvalue())
        self.assertFalse(reply["result"]["success"])
        self.assertEqual(json.loads(reply["result"]["contentItems"][0]["text"])["status"], "denied")
        event = {"method": "item/completed", "params": {"threadId": "executor", "turnId": "turn", "item": {
            "id": "attempt", "type": "dynamicToolCall", "tool": "inspect_task", "arguments": {"operation": "check"},
            "success": False, "contentItems": reply["result"]["contentItems"]}}}
        self.relay.proc.stdout = io.BytesIO((json.dumps(event) + "\n").encode())
        with mock.patch.object(route.select, "select", return_value=([self.relay.proc.stdout], [], [])):
            self.relay.read()
        self.assertEqual(self.relay.active, ("executor", "turn"))
        self.assertTrue(self.relay.tool_calls[("executor", "turn", "attempt")]["completed"])

    def test_executor_is_offered_only_read_tool(self):
        self.assertEqual(route.EXECUTOR_TOOL["inputSchema"]["properties"]["operation"]["enum"], ["read"])
        self.assertEqual(route.TOOL["inputSchema"]["properties"]["operation"]["enum"], ["read", "check"])
        self.relay.active, self.relay.threads = None, {}
        settings = {"activePermissionProfile": {"id": "scoped-run", "extends": None},
                    "sandbox": {"type": "readOnly", "networkAccess": False}, "cwd": str(self.root),
                    "model": "executor", "reasoningEffort": "high", "approvalPolicy": "on-request",
                    "approvalsReviewer": "user", "thread": {"id": "executor"}}
        verdict = {"id": "final", "type": "agentMessage", "phase": "final_answer", "text": "Finished."}
        self.relay.rpc = mock.Mock(side_effect=[settings, {"turn": {"id": "turn"}}])
        def terminal():
            self.relay.finals[("executor", "turn", "final")] = (1, verdict)
            self.relay.terminals[("executor", "turn")] = {"id": "turn", "status": "completed", "items": [verdict]}
        self.relay.read = terminal
        self.relay.role("executor", "executor", "high", "work")
        self.assertEqual(self.relay.rpc.call_args_list[0].kwargs["dynamicTools"], [route.EXECUTOR_TOOL])

    def test_denied_executor_check_still_routes_patch_to_fresh_review(self):
        directory = self.base / "records"
        directory.mkdir()
        proc = Process()
        proc.returncode = 0
        proc.communicate = mock.Mock(return_value=(b"", b""))
        roles = []
        def role(relay, name, model, effort, prompt):
            roles.append(name)
            key = (name, "turn")
            relay.active = key
            relay.threads[key] = name
            if name == "diagnosis":
                relay.checks.append({"thread": name, "turn": "turn", "result": {"exit": 1, "revision": self.before}})
                return key, '{"verdict":"HOLD","finding":"Fix the implementation."}'
            if name == "executor":
                (self.root / "item.txt").write_text("new\n")
                revision = route.snapshot(self.root, self.cfg["read_paths"])
                relay.patches.append({"thread": name, "turn": "turn", "item": "patch", "revision": revision})
                msg = {"id": 1, "params": {"threadId": name, "turnId": "turn", "callId": "attempt",
                                             "arguments": {"operation": "check"}}}
                relay.inspect(msg)
                return key, "Finished."
            revision = route.snapshot(self.root, self.cfg["read_paths"])
            relay.checks.append({"thread": name, "turn": "turn", "result": {"exit": 0, "revision": revision}})
            return key, '{"verdict":"ACCEPT"}'
        with mock.patch.object(route.subprocess, "Popen", return_value=proc), \
             mock.patch.object(route.Relay, "rpc", return_value={}), \
             mock.patch.object(route.Relay, "role", role):
            result = route.run(self.cfg, directory)
        self.assertEqual(result["outcome"], "accepted")
        self.assertEqual(roles, ["diagnosis", "executor", "review"])
        self.assertEqual([x["thread"] for x in result["checks"]], ["diagnosis", "review"])

    def test_verdict_must_be_same_native_item_and_follow_the_check(self):
        self.relay.active = None
        self.relay.threads = {}
        settings = {"activePermissionProfile": {"id": "scoped-run", "extends": None},
                    "sandbox": {"type": "readOnly", "networkAccess": False}, "cwd": str(self.root),
                    "model": "reviewer", "reasoningEffort": "high", "approvalPolicy": "on-request",
                    "approvalsReviewer": "user", "thread": {"id": "reviewer"}}
        verdict = {"id": "final", "type": "agentMessage", "phase": "final_answer", "text": '{"verdict":"ACCEPT"}'}
        self.relay.rpc = mock.Mock(side_effect=[settings, {"turn": {"id": "turn"}}])
        def terminal():
            self.relay.checks.append({"thread": "reviewer", "turn": "turn", "call_id": "check"})
            self.relay.tool_calls[("reviewer", "turn", "check")] = {"completed": 4}
            self.relay.finals[("reviewer", "turn", "other")] = (5, verdict)
            self.relay.terminals[("reviewer", "turn")] = {"id": "turn", "status": "completed", "items": [verdict]}
        self.relay.read = terminal
        with self.assertRaisesRegex(ValueError, "native item completion"):
            self.relay.role("review", "reviewer", "high", "review")
        self.relay.active = None
        self.relay.threads = {}
        self.relay.checks = []
        self.relay.finals = {}
        self.relay.terminals = {}
        self.relay.rpc = mock.Mock(side_effect=[settings, {"turn": {"id": "turn"}}])
        def early_verdict():
            self.relay.checks.append({"thread": "reviewer", "turn": "turn", "call_id": "check"})
            self.relay.tool_calls[("reviewer", "turn", "check")] = {"completed": 4}
            self.relay.finals[("reviewer", "turn", "final")] = (3, verdict)
            self.relay.terminals[("reviewer", "turn")] = {"id": "turn", "status": "completed", "items": [verdict]}
        self.relay.read = early_verdict
        with self.assertRaisesRegex(ValueError, "verdict precedes completed check"):
            self.relay.role("review", "reviewer", "high", "review")

    def test_receipt_reuses_only_unchanged_accepted_result(self):
        config = self.base / "config.json"
        config.write_text(json.dumps(self.cfg))
        def accepted(cfg, directory):
            (directory / "transport.jsonl").write_text("native\n")
            (directory / "server.stderr").write_text("")
            return {"outcome": "accepted", "revision": self.before}
        with mock.patch.object(route, "run", side_effect=accepted) as run:
            with mock.patch.object(route.sys, "argv", ["route", "--config", str(config), "--record-dir", str(self.base / "first")]):
                self.assertEqual(route.main(), 0)
            with mock.patch.object(route.sys, "argv", ["route", "--config", str(config), "--record-dir", str(self.base / "second")]):
                self.assertEqual(route.main(), 0)
            self.assertFalse((self.base / "second").exists())
            (self.root / "item.txt").write_text("changed\n")
            with mock.patch.object(route.sys, "argv", ["route", "--config", str(config), "--record-dir", str(self.base / "second")]):
                self.assertEqual(route.main(), 2)
            self.assertEqual(run.call_count, 1)

    def test_incomplete_receipt_refuses_retry_before_dispatch(self):
        config = self.base / "config.json"
        config.write_text(json.dumps(self.cfg))
        with mock.patch.object(route, "run", side_effect=ValueError("interrupted")) as run:
            with mock.patch.object(route.sys, "argv", ["route", "--config", str(config), "--record-dir", str(self.base / "first")]):
                self.assertEqual(route.main(), 1)
            with mock.patch.object(route.sys, "argv", ["route", "--config", str(config), "--record-dir", str(self.base / "second")]):
                self.assertEqual(route.main(), 2)
            self.assertEqual(run.call_count, 1)

    def test_config_rejects_unapproved_scope_and_mutable_check(self):
        config = self.base / "config.json"
        self.cfg["scope_preauthorized"] = False
        config.write_text(json.dumps(self.cfg))
        with self.assertRaisesRegex(ValueError, "preauthorization"):
            route.load_config(config)
        self.cfg["scope_preauthorized"] = True
        self.cfg["write_paths"].append("check.sh")
        config.write_text(json.dumps(self.cfg))
        with self.assertRaisesRegex(ValueError, "immutable"):
            route.load_config(config)

    def test_shell_check_rejects_inline_code_and_direct_check_must_be_executable(self):
        config = self.base / "config.json"
        for argv in (["sh"], ["sh", "-c", "exit 0"], ["check.sh"]):
            self.cfg["check_argv"] = argv
            config.write_text(json.dumps(self.cfg))
            with self.subTest(argv=argv), self.assertRaises(ValueError):
                route.load_config(config)

    def test_inventory_rejects_hard_link(self):
        os.link(self.root / "item.txt", self.root / "alias.txt")
        with self.assertRaisesRegex(ValueError, "unsupported workspace entry"):
            route.snapshot(self.root, self.cfg["read_paths"])


if __name__ == "__main__":
    unittest.main()
