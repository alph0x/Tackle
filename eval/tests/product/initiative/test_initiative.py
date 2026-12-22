import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
SCRIPTS = ROOT / "skills" / "tackle" / "scripts"


class InitiativeFixture:
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.git_root = Path(self.temp.name).resolve()
        result = subprocess.run(
            ["git", "init", "-q"],
            cwd=self.git_root,
            text=True,
            capture_output=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

        self.plans = self.git_root / "docs" / "plans"
        self.parent = self.plans / "parent"
        self.child = self.plans / "child"

        self.roadmap("create", expected_revision=0, id="roadmap")
        self.roadmap(
            "version",
            expected_revision=1,
            version="1.0.0",
            kind="major",
        )
        self.roadmap(
            "add",
            expected_revision=2,
            id="feature-child",
            title="Función hija",
            kind="feature",
            estimate={"units": 10},
            target="1.0.0",
        )
        self.roadmap(
            "link",
            expected_revision=3,
            plan_id="parent",
            version="1.0.0",
            revision=3,
            linked=True,
        )

        child_report = b"Child task report.\n"
        child_proof = b"Child verification evidence.\n"
        self.write(self.child / "reports" / "T-0001-report.md", child_report)
        self.write(
            self.child / "verification-records" / "child-proof.txt",
            child_proof,
        )
        self.write(self.child / "tasks" / "T-0001.md", b"Child task brief.\n")
        self.write(self.parent / "tasks" / "T-0002.md", b"Parent task brief.\n")
        self.write(self.child / "history.md", b"Child history.\n")
        self.write(self.parent / "history.md", b"Parent history.\n")
        self.write_board(
            self.child, "T-0001", "Complete", "reports/T-0001-report.md"
        )
        self.write_board(self.parent, "T-0002", "Ready to run", "Verify work")

        self.parent_descriptor = {
            "schema": "tackle-initiative/1",
            "version": "1.0.0",
            "revision": 3,
            "children": {"child": "feature-child"},
            "contracts": [
                {
                    "from": "child:T-0001",
                    "to": "parent:T-0002",
                    "receipt": "receipts/child-to-parent.json",
                }
            ],
            "integration": None,
        }
        self.write_json(self.parent / "initiative.json", self.parent_descriptor)
        self.write_json(
            self.child / "initiative.json",
            {
                "schema": "tackle-initiative/1",
                "parent": "parent",
                "feature": "feature-child",
            },
        )
        self.write_json(
            self.parent / "receipts" / "child-to-parent.json",
            {
                "from": "child:T-0001",
                "to": "parent:T-0002",
                "revision": "integrated-child-revision",
                "report_sha256": hashlib.sha256(child_report).hexdigest(),
                "evidence": "verification-records/child-proof.txt",
                "evidence_sha256": hashlib.sha256(child_proof).hexdigest(),
            },
        )

    def write(self, path, data):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def write_json(self, path, value):
        self.write(path, (json.dumps(value) + "\n").encode("utf-8"))

    def write_board(self, workspace, task, status, verification):
        board = (
            "Schema: tackle-workspace/5\n\n"
            "| Task | What | Brief | Depends on | Status | Verification |\n"
            "|---|---|---|---|---|---|\n"
            f"| {task} | Work | tasks/{task}.md | none | "
            f"{status} | {verification} |\n"
        )
        self.write(workspace / "task-board.md", board.encode("utf-8"))

    def cli(self, script, *args, request=None):
        return subprocess.run(
            [sys.executable, "-I", str(SCRIPTS / f"{script}.py"), *args],
            cwd=self.git_root,
            timeout=10 if script == "initiative" else None,
            input=None if request is None else json.dumps(request),
            text=True,
            capture_output=True,
        )

    def roadmap(self, action, **fields):
        result = self.cli(
            "roadmap",
            action,
            request={"reason": "Test fixture", **fields},
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def initiative_success(self, workspace, *args):
        result = self.cli("initiative", workspace, *args)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return json.loads(result.stdout)


class InitiativeTests(InitiativeFixture, unittest.TestCase):
    def test_claim_and_close(self):
        claimed = self.initiative_success(
            "docs/plans/parent", "--claim", "T-0002"
        )
        self.assertIn("parent:T-0002", claimed["eligible"])
        self.assertEqual(claimed["tasks"]["child:T-0001"], "Complete")
        self.assertEqual(claimed["tasks"]["parent:T-0002"], "Ready to run")
        self.assertFalse(claimed["can_close"])

        self.write(
            self.parent / "reports" / "T-0002-report.md",
            b"Parent task report.\n",
        )
        self.write_board(
            self.parent, "T-0002", "Complete", "reports/T-0002-report.md"
        )
        completed = self.initiative_success("docs/plans/parent")
        self.assertFalse(completed["can_close"])
        # Produce the receipt independently, before the integration proof exists.
        def canonical_hash(value):
            wire = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
            return hashlib.sha256(wire.encode("ascii")).hexdigest()

        inputs = {
            path.relative_to(self.plans).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            for member in (self.parent, self.child)
            for path in member.rglob("*") if path.is_file()
        }
        descriptor = self.parent_descriptor.copy()
        del descriptor["integration"]
        inputs["parent/initiative.json"] = canonical_hash(descriptor)
        inputs["roadmap-snapshot.json"] = canonical_hash(self.roadmap("show"))
        digest = canonical_hash(inputs)
        self.assertEqual(completed["digest"], digest)

        integration_proof = b"Integration verification evidence.\n"
        self.write(
            self.parent / "verification-records" / "integration-proof.txt",
            integration_proof,
        )
        self.write_json(
            self.parent / "receipts" / "integration.json",
            {
                "digest": digest,
                "evidence": "verification-records/integration-proof.txt",
                "evidence_sha256": hashlib.sha256(integration_proof).hexdigest(),
            },
        )
        self.parent_descriptor["integration"] = "receipts/integration.json"
        self.write_json(self.parent / "initiative.json", self.parent_descriptor)

        closed = self.initiative_success("docs/plans/parent", "--close")
        self.assertTrue(closed["can_close"])
        self.assertEqual(closed["digest"], digest)

        child_close = self.cli("initiative", "docs/plans/child", "--close")
        self.assertEqual(child_close.returncode, 1, child_close.stdout + child_close.stderr)
        self.assertEqual(
            json.loads(child_close.stdout)["error"],
            "only the parent can close the initiative",
        )


    def assert_initiative_error(self, workspace, expected, *args):
        result = self.cli("initiative", workspace, *args)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn(expected, json.loads(result.stdout)["error"])

    def test_pending_receipt_blocks_claim_and_close(self):
        self.parent_descriptor["contracts"][0]["receipt"] = None
        self.write_json(self.parent / "initiative.json", self.parent_descriptor)
        status = self.initiative_success("docs/plans/parent")
        self.assertEqual(
            status["pending"], [{"from": "child:T-0001", "to": "parent:T-0002"}]
        )
        self.assertNotIn("parent:T-0002", status["eligible"])
        self.assertFalse(status["can_close"])
        self.assert_initiative_error(
            "docs/plans/parent", "task is not eligible", "--claim", "T-0002"
        )
        self.assert_initiative_error(
            "docs/plans/parent", "initiative cannot be closed", "--close"
        )

        self.parent_descriptor["contracts"][0]["receipt"] = (
            "receipts/child-to-parent.json"
        )
        self.write_json(self.parent / "initiative.json", self.parent_descriptor)
        self.assertIn(
            "parent:T-0002",
            self.initiative_success("docs/plans/parent", "--claim", "T-0002")[
                "eligible"
            ],
        )

    def test_receipt_integrity_and_endpoints(self):
        receipt_path = self.parent / "receipts" / "child-to-parent.json"
        original = json.loads(receipt_path.read_text())
        proof_path = self.child / "verification-records" / "child-proof.txt"
        original_proof = proof_path.read_bytes()
        report_path = self.child / "reports" / "T-0001-report.md"
        original_report = report_path.read_bytes()

        for case in ("evidence", "report", "crossed"):
            with self.subTest(case=case):
                record = dict(original)
                if case == "evidence":
                    self.write(proof_path, b"Altered evidence.\n")
                    expected = "invalid evidence"
                elif case == "report":
                    self.write(report_path, b"Altered report.\n")
                    expected = "stale producer report"
                else:
                    record["from"], record["to"] = record["to"], record["from"]
                    self.write_json(receipt_path, record)
                    expected = "foreign receipt"
                self.assert_initiative_error("docs/plans/parent", expected)
                self.write(proof_path, original_proof)
                self.write(report_path, original_report)
                self.write_json(receipt_path, original)
                self.assertIn(
                    "parent:T-0002",
                    self.initiative_success("docs/plans/parent")["eligible"],
                )

    def test_required_files_and_symlink_board(self):
        for relative in ("tasks/T-0001.md", "history.md"):
            with self.subTest(missing=relative):
                path = self.child / relative
                data = path.read_bytes()
                path.unlink()
                self.assert_initiative_error(
                    "docs/plans/parent", "missing file: child/" + relative
                )
                self.write(path, data)
                self.initiative_success("docs/plans/parent")

        board = self.child / "task-board.md"
        data = board.read_bytes()
        target = self.child / "board-copy.md"
        self.write(target, data)
        board.unlink()
        board.symlink_to(target)
        self.assert_initiative_error("docs/plans/parent", "symbolic link in path", "--lint")
        board.unlink()
        self.write(board, data)
        result = self.cli("initiative", "docs/plans/parent", "--lint")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

        target = self.plans.with_name("real-plans")
        self.plans.rename(target)
        self.plans.symlink_to(target, target_is_directory=True)
        result = self.cli("initiative", "docs/plans/parent", "--lint")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertTrue(json.loads(result.stdout)["error"].strip())
        self.plans.unlink()
        target.rename(self.plans)
        result = self.cli("initiative", "docs/plans/parent", "--lint")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_invalid_descriptor_returns_structured_error(self):
        path = self.parent / "initiative.json"
        original = path.read_bytes()
        for invalid in (b'{', b'{"revision":NaN}', b'[]', b'{"":1,"":2}'):
            with self.subTest(descriptor=invalid):
                self.write(path, invalid)
                result = self.cli("initiative", "docs/plans/parent", "--lint")
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                error = json.loads(result.stdout)["error"]
                self.assertIsInstance(error, str)
                self.assertTrue(error.strip())
        self.write(path, original)
        self.initiative_success("docs/plans/parent")

    def test_history_symlink_and_regular_file(self):
        history = self.child / "history.md"
        data = history.read_bytes()
        baseline = self.initiative_success("docs/plans/parent")

        target = self.child / "history-copy.md"
        self.write(target, data)
        history.unlink()
        history.symlink_to(target)

        self.assert_parent_rejected()

        history.unlink()
        self.write(history, data)
        restored = self.initiative_success("docs/plans/parent")
        self.assertEqual(restored["digest"], baseline["digest"])
        self.assertEqual(restored["eligible"], baseline["eligible"])

    def test_replacement_between_stat_and_open(self):
        import shutil

        wrapper = """
import os
import sys
sys.path.insert(0, sys.argv[1])
import initiative

child = os.stat("docs/plans/child")
name = sys.argv[2]
original_open = os.open

def open_with_swap(path, flags, mode=0o777, *, dir_fd=None):
    if path == name and dir_fd is not None and os.path.samestat(os.fstat(dir_fd), child):
        os.open = original_open
        if name == "tasks":
            os.rename(name, "original-tasks", src_dir_fd=dir_fd, dst_dir_fd=dir_fd)
        os.replace(name + ".replacement", name, src_dir_fd=dir_fd, dst_dir_fd=dir_fd)
    return original_open(path, flags, mode, dir_fd=dir_fd)

os.open = open_with_swap
raise SystemExit(initiative.main(["docs/plans/parent"]))
"""
        for name in ("history.md", "tasks"):
            with self.subTest(name=name):
                target = self.child / name
                replacement = target.with_name(name + ".replacement")
                if target.is_dir():
                    shutil.copytree(target, replacement)
                else:
                    self.write(replacement, target.read_bytes())
                expected = replacement.stat()
                self.assertNotEqual(target.stat().st_ino, expected.st_ino)
                self.initiative_success("docs/plans/parent")
                result = subprocess.run(
                    [sys.executable, "-I", "-c", wrapper, str(SCRIPTS), name],
                    cwd=self.git_root, text=True, capture_output=True, timeout=10,
                )
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                error = json.loads(result.stdout)["error"]
                self.assertIsInstance(error, str)
                self.assertTrue(error.strip())
                self.assertEqual(target.stat().st_ino, expected.st_ino)
                self.assertFalse(replacement.exists())
                self.initiative_success("docs/plans/parent")

    def test_table_escapes_code_spans_and_terminal_boundaries(self):
        board = self.parent / "task-board.md"
        original = board.read_bytes()
        baseline = self.initiative_success("docs/plans/parent")

        for description in (b"\\|", b"`left|right`", b"``left|right``"):
            with self.subTest(description=description):
                self.write(board, original.replace(b"| Work |", b"| " + description + b" |"))
                status = self.initiative_success(
                    "docs/plans/parent"
                )
                self.assertEqual(status["eligible"], baseline["eligible"])
                self.assertEqual(status["tasks"], baseline["tasks"])

        compact = original.replace(b"| Work |", b"|\\||").replace(
            b"Verify work |", b"\\`"
        )
        self.write(board, compact)
        self.initiative_success("docs/plans/parent", "--claim", "T-0002")

        self.write(board, original + b"\n| note \\\n")
        status = self.initiative_success("docs/plans/parent")
        self.assertEqual(status["eligible"], baseline["eligible"])

        self.write(board, original + b"\n| note `unfinished``")
        self.assert_parent_rejected()


    def assert_parent_rejected(self):
        result = self.cli("initiative", "docs/plans/parent")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        error = json.loads(result.stdout)["error"]
        self.assertIsInstance(error, str)
        self.assertTrue(error.strip())

    def test_board_header_separator_and_empty_matrix(self):
        board = self.parent / "task-board.md"
        original = board.read_bytes()
        header = b"| Task | What | Brief | Depends on | Status | Verification |\n"
        separator = b"|---|---|---|---|---|---|\n"
        row = original.split(separator, 1)[1]
        self.write_json(self.parent / "initiative.json", dict(self.parent_descriptor, contracts=[]))
        invalid = {
            "prefixed malformed header": b"| Task | Incorrect |\n" + original,
            "schema missing": original.split(b"\n", 1)[1],
            "task header": original.replace(b"| Task | What |", b"| Task | Description |"),
            "obligation header": original + (
                b"\n| Obligation | What | Owner | Trigger | State | Check | Reference |\n"
            ),
            "separator width": original.replace(separator, b"|---|---|---|---|---|\n"),
            "separator syntax": original.replace(separator, b"|---|---|--|---|---|---|\n"),
            "missing separator": b"Schema: tackle-workspace/5\n" + header,
            "empty task table": b"Schema: tackle-workspace/5\n" + header + separator,
            "missing task table": b"Schema: tackle-workspace/5\n\nNotes about work.\n",
            "duplicate table": original + b"\n" + header + separator + row,
        }
        for label, content in invalid.items():
            with self.subTest(case=label):
                self.write(board, content)
                self.assert_parent_rejected()

        self.write(board, original + b"\n| Obligation | What | Owner | Trigger | State | Discharge check | Reference |\n|---|---|---|---|---|---|---|\n")
        self.initiative_success("docs/plans/parent")
        self.write(board, b"| Notes | Details |\n" + original)
        self.initiative_success("docs/plans/parent")
        self.write(board, original.replace(separator, b"|:---|---:|:---:|---|---|---|\n"))
        self.initiative_success("docs/plans/parent", "--claim", "T-0002")

    def test_board_dependency_validation_matrix(self):
        board = self.parent / "task-board.md"
        original = board.read_bytes()
        self.write(self.parent / "tasks" / "T-0003.md", b"Dependency brief.\n")
        self.write(self.parent / "reports" / "T-0003-report.md", b"Dependency report.\n")
        extra = (
            b"| T-0003 | Prerequisite | tasks/T-0003.md | none | "
            b"Complete | reports/T-0003-report.md |\n"
        )

        for deps in (b"T-0003,T-0003", b"T-0003,invalid", b"T-0099", b"T-0003,"):
            with self.subTest(dependencies=deps):
                content = original.replace(
                    b"| none | Ready to run", b"| " + deps + b" | Ready to run"
                ) + extra
                self.write(board, content)
                self.assert_parent_rejected()

        self.write(
            board,
            original.replace(
                b"| none | Ready to run", b"| T-0003 | Ready to run"
            ) + extra,
        )
        status = self.initiative_success("docs/plans/parent", "--claim", "T-0002")
        self.assertEqual(status["tasks"], {
            "child:T-0001": "Complete",
            "parent:T-0002": "Ready to run",
            "parent:T-0003": "Complete",
        })
        self.assertEqual(status["eligible"], ["parent:T-0002"])
        self.assertEqual(status["pending"], [])

    def test_board_consumed_markdown_and_obligations(self):
        board = self.parent / "task-board.md"
        original = board.read_bytes()
        marked = original.replace(
            b"| T-0002 | Work | tasks/T-0002.md | none | Ready to run | Verify work |",
            b"| `T-0002` | `Work` | `tasks/T-0002.md` | `none` | "
            b"`Ready to run` | `Verify work` |",
        )
        obligation_header = (
            b"\n| Obligation | What | Owner | Trigger | State | Discharge check | Reference |\n"
            b"|---|---|---|---|---|---|---|\n"
        )
        for owner in ("initiative", "owner", "T-0002"):
            with self.subTest(owner=owner):
                obligation = (
                    f"| `O-01` | Review | `{owner}` | Completion | `Open` | "
                    "Review done | record |\n"
                ).encode()
                self.write(board, marked + obligation_header + obligation)
                status = self.initiative_success("docs/plans/parent", "--claim", "T-0002")
                self.assertEqual(status["tasks"], {
                    "child:T-0001": "Complete",
                    "parent:T-0002": "Ready to run",
                })
                self.assertEqual(status["eligible"], ["parent:T-0002"])
                self.assertEqual(status["open"], ["parent:O-01"])

        for obligation in (
            b"| O-01 | Review | stranger | Completion | Open | Review done | record |\n",
            b"| O-01 | Review | owner | Completion | Unknown | Review done | record |\n",
            b"| O-01 | Review | owner | Completion | Open | | record |\n",
            b"| O-01 | Review | owner | Completion | Open | Review done | record |\n"
            b"| O-01 | Review | initiative | Completion | Open | Review done | record |\n",
        ):
            with self.subTest(obligation=obligation):
                self.write(board, marked + obligation_header + obligation)
                self.assert_parent_rejected()

        self.write(
            board,
            marked + obligation_header
            + b"| O-01 | Review | owner | Completion | Withdrawn | Review done | record |\n",
        )
        status = self.initiative_success("docs/plans/parent")
        self.assertEqual(status["open"], [])
        self.assertEqual(status["eligible"], ["parent:T-0002"])

    def test_board_comments_and_fences_matrix(self):
        board = self.parent / "task-board.md"
        original = board.read_bytes()
        hidden = (
            b"| Task | Incorrect |\n"
            b"| T-0099 | orphan |\n"
        )
        self.write(board, original.replace(b"Schema:", b"<!---->Schema:"))
        self.initiative_success("docs/plans/parent", "--claim", "T-0002")
        valid_prefixes = (
            b"```invalid`info\n",
            b"<!-- hidden\n" + hidden + b"-->",
            b"<!-- hidden -->\n",
            b"```markdown\n" + hidden + b"```\n",
            b"~~~~markdown\n" + hidden + b"~~~\n" + hidden + b"~~~~\n",
            b"```markdown\n" + hidden + b"~~~\n" + hidden + b"```\n",
            b"```markdown\n" + hidden + b"``` not a closer\n" + hidden + b"```\n",
            b"~~~contains`tick\n" + hidden + b"~~~\n",
        )
        schema = b"Schema: tackle-workspace/5\n"
        for prefix in valid_prefixes:
            with self.subTest(prefix=prefix):
                self.write(board, schema + prefix + b"\n" + original[len(schema):])
                self.initiative_success("docs/plans/parent", "--claim", "T-0002")

        for suffix in (
            b"\n<!-- unfinished\n",
            b"\n```markdown\nunfinished\n",
            b"\n```invalid`info\n| Task | Incorrect |\n",
        ):
            with self.subTest(suffix=suffix):
                self.write(board, original + suffix)
                self.assert_parent_rejected()


    def test_board_nonclaimable_states(self):
        for state in ("Draft", "Checking", "Blocked", "Interrupted", "Skipped",
                      "Unverifiable", "Waiting on owner"):
            with self.subTest(state=state):
                self.write_board(self.parent, "T-0002", state, "Verify work")
                status = self.initiative_success("docs/plans/parent")
                self.assertEqual(status["tasks"]["parent:T-0002"], state)
                self.assertNotIn("parent:T-0002", status["eligible"])
                self.assertFalse(status["can_close"])

    def test_contract_rejects_invalid_shapes_endpoints_and_directions(self):
        descriptor_path = self.parent / "initiative.json"
        original = self.parent_descriptor["contracts"][0]
        cases = (
            {"from": original["from"], "to": original["to"]},
            {**original, "extra": "value"},
            None,
            {**original, "from": None},
            {**original, "from": original["from"].replace("0001", "1")},
            {**original, "to": "parent:T-0002 "},
            {**original, "from": "child:T-9999"},
            {**original, "to": "parent:T-9999"},
            {"from": "parent:T-0002", "to": "child:T-0001", "receipt": None},
            {"from": "child:T-0001", "to": "child:T-0001", "receipt": None},
        )
        for contract in cases:
            with self.subTest(contract=contract):
                self.parent_descriptor["contracts"] = [contract]
                self.write_json(descriptor_path, self.parent_descriptor)
                self.assert_parent_rejected()
        self.parent_descriptor["contracts"] = [original]
        self.write_json(descriptor_path, self.parent_descriptor)
        self.initiative_success("docs/plans/parent")

    def test_contract_rejects_invalid_receipt_and_evidence_paths(self):
        descriptor_path = self.parent / "initiative.json"
        receipt_path = self.parent / "receipts" / "child-to-parent.json"
        original_receipt = json.loads(receipt_path.read_text())
        contract = self.parent_descriptor["contracts"][0]
        original_path = contract["receipt"]

        for alias in ("other/receipt.json", "receipts/bad name.json"):
            self.write_json(self.parent / alias, original_receipt)
        for path in (
            "receipts",
            "other/receipt.json",
            "receipts/./receipt.json",
            "receipts/../receipt.json",
            "receipts/bad name.json",
        ):
            with self.subTest(receipt=path):
                contract["receipt"] = path
                self.write_json(descriptor_path, self.parent_descriptor)
                self.assert_parent_rejected()
        contract["receipt"] = original_path
        self.write_json(descriptor_path, self.parent_descriptor)

        proof = (self.child / original_receipt["evidence"]).read_bytes()
        for alias in ("other/proof.txt", "verification-records/bad name.txt"):
            self.write(self.child / alias, proof)
        for path in (
            "verification-records",
            "other/proof.txt",
            "verification-records/./proof.txt",
            "verification-records/../proof.txt",
            "verification-records/bad name.txt",
        ):
            with self.subTest(evidence=path):
                record = {**original_receipt, "evidence": path}
                self.write_json(receipt_path, record)
                self.assert_parent_rejected()
        self.write_json(receipt_path, original_receipt)
        self.initiative_success("docs/plans/parent")

    def test_contract_receipt_fields_and_digest_validation(self):
        receipt_path = self.parent / "receipts" / "child-to-parent.json"
        original = json.loads(receipt_path.read_text())
        cases = (
            {key: value for key, value in original.items() if key != "evidence"},
            {**original, "extra": "value"},
            {**original, "revision": " \t "},
            {**original, "report_sha256": None},
            {**original, "report_sha256": "g" * 64},
            {**original, "report_sha256": "a" * 63},
            {**original, "evidence_sha256": "A" * 64},
            {**original, "evidence_sha256": "0" * 65},
        )
        for record in cases:
            with self.subTest(record=record):
                self.write_json(receipt_path, record)
                self.assert_parent_rejected()
        self.write_json(receipt_path, original)
        self.initiative_success("docs/plans/parent")

    def test_contract_nested_receipt_and_evidence_paths_are_valid(self):
        receipt_path = self.parent / "receipts" / "nested" / "receipt-1.json"
        proof_path = self.child / "verification-records" / "nested" / "proof_1.txt"
        proof = b"Nested evidence.\n"
        self.write(proof_path, proof)
        original = json.loads(
            (self.parent / "receipts" / "child-to-parent.json").read_text()
        )
        record = {
            **original,
            "revision": " revision with spaces ",
            "evidence": "verification-records/nested/proof_1.txt",
            "evidence_sha256": hashlib.sha256(proof).hexdigest(),
        }
        self.write_json(receipt_path, record)
        self.parent_descriptor["contracts"][0]["receipt"] = (
            "receipts/nested/receipt-1.json"
        )
        self.write_json(self.parent / "initiative.json", self.parent_descriptor)
        status = self.initiative_success("docs/plans/parent", "--claim", "T-0002")
        self.assertEqual(status["pending"], [])
        self.assertIn("parent:T-0002", status["eligible"])

    def test_contract_duplicate_pair_and_receipt_are_rejected(self):
        descriptor_path = self.parent / "initiative.json"
        original = self.parent_descriptor["contracts"][0]
        self.parent_descriptor["contracts"] = [original, dict(original)]
        self.write_json(descriptor_path, self.parent_descriptor)
        self.assert_parent_rejected()

        self.write(self.parent / "tasks" / "T-0003.md", b"Another task.\n")
        board_path = self.parent / "task-board.md"
        self.write(
            board_path,
            board_path.read_bytes()
            + b"| T-0003 | Work | tasks/T-0003.md | none | Ready to run | Verify |\n",
        )
        self.parent_descriptor["contracts"] = [
            original,
            {
                "from": "child:T-0001",
                "to": "parent:T-0003",
                "receipt": original["receipt"],
            },
        ]
        self.write_json(descriptor_path, self.parent_descriptor)
        self.assert_parent_rejected()

        self.parent_descriptor["contracts"][1]["receipt"] = None
        self.write_json(descriptor_path, self.parent_descriptor)
        status = self.initiative_success("docs/plans/parent")
        self.assertEqual(
            status["pending"], [{"from": "child:T-0001", "to": "parent:T-0003"}]
        )
        self.assertIn("parent:T-0002", status["eligible"])
        self.assertNotIn("parent:T-0003", status["eligible"])


    def test_transition_races(self):
        wrapper = """
import os
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import initiative

mode = sys.argv[2]
marker = Path.cwd() / "docs/plans/.initiative-transition"
descriptor = marker.parent / "solo/initiative.json"
original = Path.lstat

def observe(path):
    try:
        info = original(path)
    except FileNotFoundError:
        if path == descriptor and mode != "swap":
            (descriptor if mode == "descriptor" else marker).write_text("[]")
        raise
    if mode == "swap" and path == marker and not getattr(observe, "swapped", False):
        observe.swapped = True
        replacement = marker.with_suffix(".new")
        replacement.write_bytes(marker.read_bytes())
        os.replace(replacement, marker)
    return info

Path.lstat = observe
raise SystemExit(initiative.main(["docs/plans/solo", "--lint"]))
"""
        solo = self.plans / "solo"
        solo.mkdir()
        marker = self.plans / ".initiative-transition"
        for mode in ("descriptor", "marker", "swap"):
            with self.subTest(mode=mode):
                if mode == "swap":
                    self.write_json(marker, [])
                result = subprocess.run(
                    [sys.executable, "-I", "-c", wrapper, str(SCRIPTS), mode],
                    cwd=self.git_root, text=True, capture_output=True, timeout=10,
                )
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertTrue(json.loads(result.stdout)["error"].strip())
                (solo / "initiative.json").unlink(missing_ok=True)
                marker.unlink(missing_ok=True)
                self.assertEqual(self.cli("initiative", "docs/plans/solo", "--lint").returncode, 0)

    def test_transition_marker_validation_matrix(self):
        import os

        marker = self.plans / ".initiative-transition"
        for value in ({}, "parent", [""], [1], ["other", "other"]):
            with self.subTest(marker=value):
                self.write_json(marker, value)
                self.assert_parent_rejected()

        self.write(marker, b"{")
        self.assert_parent_rejected()
        marker.unlink()

        target = self.plans / "marker-copy"
        self.write_json(target, [])
        os.link(target, marker)
        self.assert_parent_rejected()
        marker.unlink()
        marker.symlink_to(target)
        self.assert_parent_rejected()
        marker.unlink()

        self.write_json(marker, [])
        self.initiative_success("docs/plans/parent")
        self.write_json(marker, ["parent"])
        self.assert_parent_rejected()
        self.write_json(marker, ["unrelated"])
        self.initiative_success("docs/plans/parent")

    def test_invalid_descriptor_precedes_repository_failure(self):
        import os

        # Only the inspected process loses Git. Invalid input must still be
        # reported as a content finding, not an infrastructure failure.
        path = self.parent / "initiative.json"
        for integration, expected, revision in (("", 1, 3), (None, 1, 0), (None, 2, 3)):
            with self.subTest(integration=integration, revision=revision):
                self.write_json(path, {**self.parent_descriptor, "integration": integration, "revision": revision})
                result = subprocess.run(
                    [sys.executable, "-I", str(SCRIPTS / "initiative.py"), "docs/plans/parent"],
                    env={**os.environ, "GIT_DIR": str(self.git_root / "missing.git")},
                    cwd=self.git_root, text=True, capture_output=True, timeout=10,
                )
                self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
                self.assertTrue(json.loads(result.stdout)["error"].strip())

    def test_descriptor_member_validation_matrix(self):
        path = self.parent / "initiative.json"
        cases = (
            ("version", ""),
            ("version", 1),
            ("revision", True),
            ("revision", 0),
            ("revision", -1),
            ("revision", "3"),
            ("revision", 3.0),
            ("version", ["1.0.0"]),
            ("children", {"child": ["feature-child"]}),
            ("integration", ""),
            ("integration", 1),
            ("children", {"Bad_slug": "feature-child"}),
            ("children", {"child": ""}),
            ("children", {"child": 1}),
        )
        for field, value in cases:
            with self.subTest(field=field, value=value):
                self.write_json(path, {**self.parent_descriptor, field: value})
                self.assert_parent_rejected()

        descriptor = dict(self.parent_descriptor)
        del descriptor["integration"]
        self.write_json(path, descriptor)
        self.assert_parent_rejected()
        self.write_json(path, self.parent_descriptor)
        self.initiative_success("docs/plans/parent")

        child_path = self.child / "initiative.json"
        original = json.loads(child_path.read_text())
        for field, value in (
            ("parent", "Bad_slug"),
            ("parent", "child"),
            ("version", "1.0.0"),
            ("children", {}),
        ):
            with self.subTest(child_field=field):
                self.write_json(child_path, {**original, field: value})
                self.assert_parent_rejected()
        self.write_json(child_path, original)
        self.initiative_success("docs/plans/child")
        invalid = self.plans / "Bad_slug"
        self.child.rename(invalid)
        self.write_json(path, {**self.parent_descriptor,
                               "children": {"Bad_slug": "feature-child"}, "contracts": []})
        self.assert_parent_rejected()
        invalid.rename(self.child)
        self.roadmap("add", expected_revision=4, id="future", title="Later", kind="feature")
        self.write_json(path, {**self.parent_descriptor, "children": {"child": "future"}})
        self.write_json(child_path, {**original, "feature": "future"})
        self.assert_parent_rejected()
        self.write_json(path, self.parent_descriptor)
        self.write_json(child_path, original)
        self.initiative_success("docs/plans/parent")

    def test_multiple_active_or_interrupted_tasks(self):
        board = self.child / "task-board.md"
        original = board.read_bytes()
        self.write(self.child / "tasks" / "T-0003.md", b"First additional task.\n")
        self.write(self.child / "tasks" / "T-0004.md", b"Second additional task.\n")
        states = ("In progress", "Checking", "Interrupted")
        for first in states:
            for second in states:
                with self.subTest(first=first, second=second):
                    rows = (
                        f"| T-0003 | Work | tasks/T-0003.md | none | {first} | Verify |\n"
                        f"| T-0004 | Work | tasks/T-0004.md | none | {second} | Verify |\n"
                    ).encode()
                    self.write(board, original + rows)
                    self.assert_parent_rejected()

        for state in states:
            with self.subTest(single=state):
                row = (
                    f"| T-0003 | Work | tasks/T-0003.md | none | {state} | Verify |\n"
                ).encode()
                self.write(board, original + row)
                status = self.initiative_success("docs/plans/parent")
                self.assertEqual(status["tasks"]["child:T-0003"], state)
                self.assert_initiative_error("docs/plans/parent", "active", "--claim", "T-0002")

    def test_workspace_path_and_member_type_validation(self):
        for workspace in (
            "other/plans/parent",
            "docs/plans/parent/nested",
            str(self.git_root / "other" / "parent"),
        ):
            with self.subTest(workspace=workspace):
                result = self.cli("initiative", workspace)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                error = json.loads(result.stdout)["error"]
                self.assertIsInstance(error, str)
                self.assertTrue(error.strip())

        alias = self.plans / "alias"
        alias.symlink_to(self.parent, target_is_directory=True)
        result = self.cli("initiative", "docs/plans/alias")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        error = json.loads(result.stdout)["error"]
        self.assertIsInstance(error, str)
        self.assertTrue(error.strip())
        alias.unlink()
        self.initiative_success(str(self.parent))
        for outside in (str(self.git_root / "docs"), "docs/plans/.."):
            result = self.cli("initiative", outside, "--lint")
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertTrue(json.loads(result.stdout)["error"].strip())

    def test_changes_during_member_read(self):
        wrapper = """
import os
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import initiative

change = sys.argv[2]
original = initiative.evaluate
def evaluate(*args):
    result = original(*args)
    if change == "git":
        os.environ["GIT_DIR"] = str(Path.cwd() / "missing.git")
    elif change == "entry":
        (initiative.roadmap.ROOT / "read failed: invalid").touch()
    elif change == "snapshot":
        path = initiative.roadmap.ROOT / "4.json"
        path.write_bytes(path.read_bytes().replace("Función hija".encode(), b"Updated"))
    else:
        (args[0].root / ".initiative-transition").write_text('["unrelated"]')
    return result

initiative.evaluate = evaluate
raise SystemExit(initiative.main(["docs/plans/parent"]))
"""
        for change, expected in (("git", 2), ("entry", 1), ("marker", 1), ("snapshot", 1)):
            with self.subTest(change=change):
                result = subprocess.run(
                    [sys.executable, "-I", "-c", wrapper, str(SCRIPTS), change],
                    cwd=self.git_root, text=True, capture_output=True, timeout=10,
                )
                self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
                self.assertTrue(json.loads(result.stdout)["error"].strip())
                if change == "entry":
                    entry = self.git_root / "docs/roadmap/read failed: invalid"
                    entry.unlink()
                self.initiative_success("docs/plans/parent")

    def test_identity_outputs_match_from_parent_and_child(self):
        for workspace in ("docs/plans/parent", "docs/plans/child"):
            with self.subTest(workspace=workspace):
                status = self.initiative_success(workspace)
                self.assertEqual(status["parent"], "parent")
                self.assertEqual(status["version"], "1.0.0")
                self.assertEqual(status["revision"], 3)
                self.assertEqual(status["children"], {"child": "feature-child"})

    def test_receipt_with_one_foreign_endpoint_is_rejected(self):
        path = self.parent / "receipts" / "child-to-parent.json"
        original = json.loads(path.read_text())
        for field, value in (
            ("from", "child:T-9999"),
            ("to", "parent:T-9999"),
        ):
            with self.subTest(field=field):
                self.write_json(path, {**original, field: value})
                self.assert_parent_rejected()
        self.write_json(path, original)
        self.initiative_success("docs/plans/parent", "--claim", "T-0002")

    def test_complete_consumer_dependency_and_pending_matrix(self):
        self.write(self.parent / "reports" / "T-0002-report.md", b"Report.\n")
        self.write_board(
            self.parent, "T-0002", "Complete", "reports/T-0002-report.md"
        )
        self.write(self.parent / "tasks" / "T-0003.md", b"Prerequisite.\n")
        self.write(self.parent / "reports" / "T-0003-report.md", b"Report.\n")
        board = self.parent / "task-board.md"
        base = board.read_bytes().replace(
            b"| none | Complete", b"| T-0003 | Complete"
        )
        for prerequisite, accepted in (("Draft", False), ("Complete", True)):
            with self.subTest(prerequisite=prerequisite):
                verification = (
                    "reports/T-0003-report.md" if prerequisite == "Complete"
                    else "Verify"
                )
                row = (
                    f"| T-0003 | Work | tasks/T-0003.md | none | "
                    f"{prerequisite} | {verification} |\n"
                ).encode()
                self.write(board, base + row)
                if accepted:
                    self.initiative_success("docs/plans/parent")
                else:
                    self.assert_parent_rejected()

        self.write_board(self.parent, "T-0002", "Checking", "Verify")
        self.initiative_success("docs/plans/parent")
        self.write(board, board.read_bytes().replace(b"| none |", b"| T-0003 |")
                   + b"| T-0003 | Work | tasks/T-0003.md | none | Draft | Verify |\n")
        self.assert_parent_rejected()
        self.write_board(self.child, "T-0001", "Draft", "Verify")
        self.write_board(self.parent, "T-0002", "Ready to run", "Verify")
        self.assert_parent_rejected()
        self.write_board(
            self.parent, "T-0002", "Complete", "reports/T-0002-report.md"
        )
        self.parent_descriptor["contracts"][0]["receipt"] = None
        self.write_json(self.parent / "initiative.json", self.parent_descriptor)
        status = self.initiative_success("docs/plans/parent")
        self.assertEqual(
            status["pending"], [{"from": "child:T-0001", "to": "parent:T-0002"}]
        )
        self.assertFalse(status["can_close"])

    def test_stale_integration_receipt_after_tracked_change(self):
        proof = b"Integration evidence.\n"
        self.write(self.parent / "verification-records" / "integration.txt", proof)
        status = self.initiative_success("docs/plans/parent")
        receipt = {
            "digest": status["digest"],
            "evidence": "verification-records/integration.txt",
            "evidence_sha256": hashlib.sha256(proof).hexdigest(),
        }
        receipt_path = self.parent / "receipts" / "integration.json"
        self.write_json(receipt_path, receipt)
        self.parent_descriptor["integration"] = "receipts/child-to-parent.json"
        self.write_json(self.parent / "initiative.json", self.parent_descriptor)
        self.assert_parent_rejected()
        self.parent_descriptor["integration"] = "receipts/integration.json"
        self.write_json(self.parent / "initiative.json", self.parent_descriptor)
        self.initiative_success("docs/plans/parent")

        history = self.child / "history.md"
        original = history.read_bytes()
        self.write(history, original + b"Updated history.\n")
        self.assert_parent_rejected()
        self.write(history, original)
        self.initiative_success("docs/plans/parent")

    def test_cli_additional_member_descriptor_rejections(self):
        parent_path = self.parent / "initiative.json"
        child_path = self.child / "initiative.json"
        child = json.loads(child_path.read_text())

        for field, value in (
            ("contracts", {}),
            ("children", {"parent": "feature-child"}),
            ("children", {"child": "feature-child", "second": "feature-child"}),
            ("version", "unknown-version"),
            ("children", {"child": "unknown-feature"}),
        ):
            with self.subTest(field=field, value=value):
                descriptor = {**self.parent_descriptor, field: value}
                self.write_json(parent_path, descriptor)
                if value == {"child": "unknown-feature"}:
                    self.write_json(child_path, {**child, "feature": "unknown-feature"})
                self.assert_parent_rejected()
                self.write_json(child_path, child)

        self.write_json(parent_path, self.parent_descriptor)
        for field, value in (("revision", 3), ("contracts", []), ("integration", None)):
            with self.subTest(child_field=field):
                self.write_json(child_path, {**child, field: value})
                self.assert_parent_rejected()
        self.write_json(child_path, child)
        self.initiative_success("docs/plans/child")

    def test_cli_parent_chain_and_unlisted_child(self):
        parent_path = self.parent / "initiative.json"
        self.write_json(parent_path, {**self.parent_descriptor, "parent": "other"})
        result = self.cli("initiative", "docs/plans/child")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertTrue(json.loads(result.stdout)["error"].strip())

        self.write_json(parent_path, self.parent_descriptor)
        other = self.plans / "other"
        self.write_json(
            other / "initiative.json",
            {"schema": "tackle-initiative/1", "parent": "parent", "feature": "other"},
        )
        result = self.cli("initiative", "docs/plans/other")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertTrue(json.loads(result.stdout)["error"].strip())
        self.initiative_success("docs/plans/child")

    def test_cli_usage_and_descriptor_absence(self):
        for args in (
            ("docs/plans/parent", "--claim", "T-0001".replace("0001", "1")),
            ("docs/plans/parent", "--claim", "T-0002", "--close"),
            ("docs/plans/parent", "--unknown"),
        ):
            with self.subTest(args=args):
                result = self.cli("initiative", *args)
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                self.assertTrue(json.loads(result.stdout)["error"].strip())

        standalone = self.plans / "standalone"
        standalone.mkdir()
        result = self.cli("initiative", "docs/plans/standalone")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertTrue(json.loads(result.stdout)["error"].strip())
        result = self.cli("initiative", "docs/plans/standalone", "--lint")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.initiative_success("docs/plans/parent", "--claim", "T-0002")


    def test_cli_member_identity_errors(self):
        child_path = self.child / "initiative.json"
        original = child_path.read_bytes()
        for parent in ("child", "Bad_slug"):
            with self.subTest(parent=parent):
                self.write_json(child_path, {**json.loads(original), "parent": parent})
                result = self.cli("initiative", "docs/plans/child")
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertTrue(json.loads(result.stdout)["error"].strip())
        self.write(child_path, original)
        self.write_json(self.parent / "initiative.json", {**self.parent_descriptor, "schema": "wrong"})
        result = self.cli("initiative", "docs/plans/child")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertTrue(json.loads(result.stdout)["error"].strip())
        self.write_json(self.parent / "initiative.json", self.parent_descriptor)
        self.initiative_success("docs/plans/child")

    def test_cli_missing_member_and_invalid_slug(self):
        for name in ("missing", "Bad_slug"):
            with self.subTest(name=name):
                if name == "Bad_slug":
                    self.write_json(self.plans / name / "initiative.json", {})
                result = self.cli("initiative", "docs/plans/" + name)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertTrue(json.loads(result.stdout)["error"].strip())

    def test_cli_revision_boundary(self):
        # A restored snapshot can already contain a version at revision one.
        root = self.git_root / "docs" / "roadmap"
        snapshot = json.loads((root / "4.json").read_text())
        snapshot.update(revision=1, previous_revision=None)
        snapshot["plan_links"][0]["revision"] = 1
        for number in (4, 3, 2):
            (root / f"{number}.json").unlink()
        self.write_json(root / "1.json", snapshot)
        self.write_json(self.parent / "initiative.json", {**self.parent_descriptor, "revision": 1})
        status = self.initiative_success("docs/plans/child")
        self.assertEqual(status["revision"], 1)

    def test_cli_alias_and_storage_error(self):
        import os

        self.write(self.plans / "a", b"alias")
        os.link(self.plans / "a", self.plans / "b")
        self.write_json(self.parent / "initiative.json", {
            **self.parent_descriptor, "children": {"a": "first", "b": "second"},
        })
        self.assert_parent_rejected()
        for alias in ("a", "b"):
            (self.plans / alias).unlink()
        self.write_json(self.parent / "initiative.json", self.parent_descriptor)
        bad_entry = self.git_root / "docs" / "roadmap" / "read failed: invalid"
        self.write(bad_entry, b"unexpected")
        self.assert_parent_rejected()
        bad_entry.unlink()
        self.initiative_success("docs/plans/parent")

    def test_local_cycle_and_identity_validation(self):
        board = self.parent / "task-board.md"
        original = board.read_bytes()
        self.write(
            board,
            original.replace(b"| none | Ready to run", b"| T-0002 | Ready to run"),
        )
        self.assert_initiative_error("docs/plans/parent", "dependency cycle")
        self.write(board, original)
        self.initiative_success("docs/plans/parent")

        child_descriptor = {
            "schema": "tackle-initiative/1",
            "parent": "parent",
            "feature": "feature-child",
        }
        for field, value in (("parent", "other"), ("feature", "other")):
            with self.subTest(field=field):
                altered = dict(child_descriptor)
                altered[field] = value
                self.write_json(self.child / "initiative.json", altered)
                self.assert_initiative_error(
                    "docs/plans/parent", "child descriptor does not match parent"
                )
        self.write_json(self.child / "initiative.json", child_descriptor)
        self.initiative_success("docs/plans/child")

        self.parent_descriptor["children"] = {}
        self.write_json(self.parent / "initiative.json", self.parent_descriptor)
        self.assert_initiative_error("docs/plans/parent", "invalid children map")

    def test_second_real_roadmap_parent_link_is_rejected(self):
        self.initiative_success("docs/plans/parent")
        self.roadmap(
            "link",
            expected_revision=4,
            plan_id="other-parent",
            version="1.0.0",
            revision=3,
            linked=True,
        )
        self.assert_initiative_error(
            "docs/plans/parent", "roadmap plan link does not match initiative"
        )

    def test_unfinished_and_open_obligations_prevent_close(self):
        status = self.initiative_success("docs/plans/parent")
        self.assertFalse(status["can_close"])
        self.assert_initiative_error(
            "docs/plans/parent", "initiative cannot be closed", "--close"
        )

        self.write(self.parent / "reports" / "T-0002-report.md", b"Report.\n")
        self.write_board(
            self.parent, "T-0002", "Complete", "reports/T-0002-report.md"
        )
        board = self.parent / "task-board.md"
        base = board.read_bytes()
        obligation = (
            b"\n| Obligation | What | Owner | Trigger | State | Discharge check | Reference |\n"
            b"|---|---|---|---|---|---|---|\n"
            b"| O-01 | Review | T-0002 | Completion | Open | Review done | record |\n"
        )
        self.write(board, base + obligation)
        status = self.initiative_success("docs/plans/parent")
        self.assertEqual(status["open"], ["parent:O-01"])
        proof = b"Integration proof.\n"
        self.write(self.parent / "verification-records" / "integration.txt", proof)
        self.write_json(
            self.parent / "receipts" / "integration.json",
            {
                "digest": status["digest"],
                "evidence": "verification-records/integration.txt",
                "evidence_sha256": hashlib.sha256(proof).hexdigest(),
            },
        )
        self.parent_descriptor["integration"] = "receipts/integration.json"
        self.write_json(self.parent / "initiative.json", self.parent_descriptor)
        self.assert_initiative_error(
            "docs/plans/parent", "initiative cannot be closed", "--close"
        )

        self.write(board, base + obligation.replace(b"| Open |", b"| Discharged |"))
        self.parent_descriptor["integration"] = None
        self.write_json(self.parent / "initiative.json", self.parent_descriptor)
        status = self.initiative_success("docs/plans/parent")
        self.assertEqual(status["open"], [])
        self.write_json(
            self.parent / "receipts" / "integration.json",
            {
                "digest": status["digest"],
                "evidence": "verification-records/integration.txt",
                "evidence_sha256": hashlib.sha256(proof).hexdigest(),
            },
        )
        self.parent_descriptor["integration"] = "receipts/integration.json"
        self.write_json(self.parent / "initiative.json", self.parent_descriptor)
        self.assertTrue(
            self.initiative_success("docs/plans/parent", "--close")["can_close"]
        )

    def test_active_writer_and_transition_marker(self):
        board = self.child / "task-board.md"
        original = board.read_bytes()
        self.write(self.child / "tasks" / "T-0003.md", b"Other work")
        self.write(board, original + b"| T-0003 | Other | tasks/T-0003.md | none | In progress | RUN-1 |\n")
        self.assert_initiative_error(
            "docs/plans/parent", "initiative already has active or interrupted work", "--claim", "T-0002"
        )
        self.write(board, original)
        self.initiative_success("docs/plans/parent", "--claim", "T-0002")

        marker = self.plans / ".initiative-transition"
        self.write_json(marker, ["child"])
        for member in ("parent", "child"):
            with self.subTest(member=member):
                self.assert_initiative_error(
                    "docs/plans/" + member, "initiative migration is interrupted"
                )
        self.write_json(marker, ["unrelated"])
        self.initiative_success("docs/plans/parent")
        standalone = self.plans / "standalone"
        standalone.mkdir()
        result = self.cli("initiative", "docs/plans/standalone", "--lint")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_child_to_child_edge_uses_qualified_consumer(self):
        self.roadmap(
            "add",
            expected_revision=4,
            id="feature-second",
            title="Second feature",
            kind="feature",
            estimate={"units": 10},
            target="1.0.0",
        )
        second = self.plans / "second"
        self.write_json(
            second / "initiative.json",
            {
                "schema": "tackle-initiative/1",
                "parent": "parent",
                "feature": "feature-second",
            },
        )
        self.write(second / "tasks" / "T-0002.md", b"Second task brief.\n")
        self.write(second / "history.md", b"Second history.\n")
        self.write_board(second, "T-0002", "Ready to run", "Verify work")
        self.parent_descriptor["children"]["second"] = "feature-second"
        self.parent_descriptor["contracts"].append(
            {"from": "child:T-0001", "to": "second:T-0002", "receipt": None}
        )
        self.write_json(self.parent / "initiative.json", self.parent_descriptor)

        status = self.initiative_success("docs/plans/parent")
        self.assertIn("parent:T-0002", status["eligible"])
        self.assertNotIn("second:T-0002", status["eligible"])
        self.initiative_success("docs/plans/parent", "--claim", "T-0002")
        self.assert_initiative_error(
            "docs/plans/second", "task is not eligible", "--claim", "T-0002"
        )

        receipt = json.loads(
            (self.parent / "receipts" / "child-to-parent.json").read_text()
        )
        receipt["to"] = "second:T-0002"
        self.write_json(self.parent / "receipts" / "child-to-second.json", receipt)
        self.parent_descriptor["contracts"][1]["receipt"] = (
            "receipts/child-to-second.json"
        )
        self.write_json(self.parent / "initiative.json", self.parent_descriptor)
        status = self.initiative_success("docs/plans/second", "--claim", "T-0002")
        self.assertIn("parent:T-0002", status["eligible"])
        self.assertIn("second:T-0002", status["eligible"])
        self.assertFalse(status["can_close"])

        # A downstream receipt cannot bypass a missing upstream handoff.
        self.parent_descriptor["contracts"][1] = {
            "from": "second:T-0002", "to": "child:T-0001", "receipt": None,
        }
        self.write_json(self.parent / "initiative.json", self.parent_descriptor)
        self.assert_parent_rejected()


    def test_orphan_rows_are_rejected(self):
        board = self.parent / "task-board.md"
        original = board.read_bytes()
        rows = (
            b"| T-0099 | Orphan | tasks/T-0099.md | none | Ready to run | Verify |\n",
            b"| O-99 | Review | T-0002 | Completion | Open | Review done | record |\n",
        )
        for row in rows:
            for separator in (b"\n", b"\n<!-- separator -->\n"):
                with self.subTest(row=row, separator=separator):
                    self.write(board, original + separator + row)
                    result = self.cli("initiative", "docs/plans/parent", "--lint")
                    self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                    self.assertTrue(json.loads(result.stdout)["error"])
        self.write(board, original)
        self.initiative_success("docs/plans/parent")

    def test_altered_obligation_header_is_rejected(self):
        board = self.parent / "task-board.md"
        original = board.read_bytes()
        self.write(
            board,
            original
            + b"\n| Obligation | What | Owner | Trigger | State | Discharge | Reference |\n"
            + b"|---|---|---|---|---|---|---|\n"
            + b"| O-01 | Review | T-0002 | Completion | Open | Review done | record |\n",
        )
        result = self.cli("initiative", "docs/plans/parent", "--lint")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertTrue(json.loads(result.stdout)["error"])

    def test_active_consumer_without_receipt_is_rejected(self):
        self.parent_descriptor["contracts"][0]["receipt"] = None
        self.write_json(self.parent / "initiative.json", self.parent_descriptor)
        self.write(self.parent / "reports" / "T-0002-report.md", b"Report.\n")
        for status, verification in (
            ("In progress", "RUN-1"),
            ("Checking", "RUN-1"),
        ):
            with self.subTest(status=status):
                self.write_board(self.parent, "T-0002", status, verification)
                result = self.cli("initiative", "docs/plans/parent")
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertTrue(json.loads(result.stdout)["error"])

    def test_claim_task_digit_boundaries(self):
        for number in (9, 100):
            with self.subTest(number=number):
                task = f'T-{number:02d}'
                self.write(self.parent / "tasks" / f"{task}.md", b"Task brief.\n")
                self.write_board(self.parent, task, "Ready to run", "Verify work")
                self.parent_descriptor["contracts"][0]["to"] = f"parent:{task}"
                self.write_json(self.parent / "initiative.json", self.parent_descriptor)
                receipt_path = self.parent / "receipts" / "child-to-parent.json"
                receipt = json.loads(receipt_path.read_text())
                receipt["to"] = f"parent:{task}"
                self.write_json(receipt_path, receipt)
                status = self.initiative_success("docs/plans/parent", "--claim", task)
                self.assertIn(f"parent:{task}", status["eligible"])

    def test_file_changed_mid_evaluation_is_rejected(self):
        wrapper = """
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import initiative

original = initiative.Bundle.read
changed = False

def read(bundle, member, rel, tracked=True):
    global changed
    data = original(bundle, member, rel, tracked=tracked)
    if not changed and member == "child" and rel == "history.md":
        changed = True
        path = bundle.root / member / rel
        path.write_bytes(data + b"Changed during evaluation.\\n")
    return data

initiative.Bundle.read = read
raise SystemExit(initiative.main(["docs/plans/parent"]))
"""
        result = subprocess.run(
            [sys.executable, "-I", "-c", wrapper, str(SCRIPTS)],
            cwd=self.git_root,
            text=True,
            capture_output=True,
        )
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("changed", json.loads(result.stdout)["error"])
        self.assertTrue(
            (self.child / "history.md").read_bytes().endswith(
                b"Changed during evaluation.\n"
            )
        )


if __name__ == "__main__":
    unittest.main()
