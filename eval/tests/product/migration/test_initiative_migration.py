import json
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
SCRIPTS = ROOT / "skills" / "tackle" / "scripts"
COMPACT = SCRIPTS / "migrate" / "compact.py"


class InitiativeMigrationFixture:
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        result = subprocess.run(
            ["git", "init", "-q"],
            cwd=self.root,
            text=True,
            capture_output=True,
            timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.plans = self.root / "docs" / "plans"
        self.parent = self.plans / "parent"
        self.child = self.plans / "child"
        self.neighbor = self.plans / "neighbor"

    def run_cli(self, script, *args, request=None):
        return subprocess.run(
            [sys.executable, "-I", "-B", str(script), *map(str, args)],
            cwd=self.root,
            input=None if request is None else json.dumps(request),
            text=True,
            capture_output=True,
            timeout=30,
        )

    def success(self, result):
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return json.loads(result.stdout)

    def failure(self, result, reason=None):
        self.assertIn(result.returncode, (1, 2), result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertTrue(result.stderr.startswith("compact:") or json.loads(result.stdout)["error"].strip(), result.stderr)
        if reason is not None:
            self.assertIn(reason, result.stderr)

    def roadmap(self, action, **fields):
        return self.success(
            self.run_cli(
                SCRIPTS / "roadmap.py",
                action,
                request={"reason": "Migration test", **fields},
            )
        )

    def setup_roadmap(self, features):
        self.roadmap("create", expected_revision=0, id="roadmap")
        self.roadmap(
            "version", expected_revision=1, version="1.0.0", kind="major"
        )
        revision = 2
        for feature in features:
            self.roadmap(
                "add",
                expected_revision=revision,
                id=feature,
                title=feature,
                kind="feature",
                estimate={"units": 10},
                target="1.0.0",
            )
            revision += 1
        self.roadmap(
            "link",
            expected_revision=revision,
            plan_id="parent",
            version="1.0.0",
            revision=revision,
            linked=True,
        )
        return revision

    def write(self, path, data, mode=0o644):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        path.chmod(mode)

    def board(self, workspace, rows, obligations=()):
        text = (
            "Schema: tackle-workspace/5\n\n"
            "| Task | What | Brief | Depends on | Status | Verification |\n"
            "|---|---|---|---|---|---|\n"
        )
        for task, description, dependency in rows:
            text += (
                f"| {task} | {description} | tasks/{task}.md | "
                f"{dependency} | Ready to run | Verify work |\n"
            )
        text += (
            "\n## Obligations\n\n"
            "| Obligation | What | Owner | Trigger | State | "
            "Discharge check | Reference |\n"
            "|---|---|---|---|---|---|---|\n"
        )
        for row in obligations:
            text += "| " + " | ".join(row) + " |\n"
        self.write(workspace / "task-board.md", text.encode())

    def task_files(self, workspace, task, owner):
        self.write(
            workspace / "tasks" / f"{task}.md",
            f"{owner} brief\n".encode(),
            0o640,
        )
        self.write(
            workspace / "reports" / f"{task}-report.md",
            f"{owner} report\n".encode(),
            0o600,
        )
        self.write(
            workspace / "verification-records" / task / "proof.txt",
            f"{owner} evidence\n".encode(),
            0o640,
        )

    def common_files(self, workspace, owner):
        self.write(workspace / "history.md", f"{owner} history\n".encode(), 0o640)
        self.write(
            workspace / "usage.log", f"{owner} usage\n".encode(), 0o600
        )
        workspace.chmod(0o750)

    def setup_neighbor(self):
        self.write(self.neighbor / "witness.txt", b"neighbor witness\n", 0o600)
        self.neighbor.chmod(0o750)

    def save_spec(self, spec):
        self.spec = spec
        self.spec_path = self.root / "migration-spec.json"
        self.spec_path.write_text(json.dumps(spec), encoding="utf-8")

    def phase(self, phase, approval=None):
        args = ["initiative", phase, "--spec", self.spec_path]
        if approval is not None:
            args.extend(["--approve", approval])
        return self.run_cli(COMPACT, *args)

    def inspect(self, *args):
        return self.run_cli(
            SCRIPTS / "initiative.py", "docs/plans/parent", *args
        )

    def snapshot(self, root):
        if not root.exists():
            return None
        result = {}
        for path in [root, *sorted(root.rglob("*"))]:
            rel = "." if path == root else path.relative_to(root).as_posix()
            mode = stat.S_IMODE(path.lstat().st_mode)
            if path.is_dir():
                result[rel] = ("directory", mode)
            else:
                result[rel] = ("file", mode, path.read_bytes())
        return result

    def setup_flat(self):
        revision = self.setup_roadmap(["feature-child"])
        self.setup_neighbor()
        self.common_files(self.parent, "parent")
        self.task_files(self.parent, "T-0001", "delivery")
        self.task_files(self.parent, "T-0002", "integration")
        self.board(
            self.parent,
            [("T-0001", "Delivery", "none"), ("T-0002", "Integration", "T-0001")],
            [
                (
                    "O-0001",
                    "Preserve delivery obligation",
                    "T-0001",
                    "Delivery",
                    "Open",
                    "Review evidence",
                    "usage.log",
                )
            ],
        )
        self.save_spec(
            {
                "operation": "flat-migration",
                "parent": "parent",
                "version": "1.0.0",
                "revision": revision,
                "children": {"child": "feature-child"},
                "sources": ["parent"],
                "mapping": {
                    "parent:T-0001": "child:T-0001",
                    "parent:T-0002": "parent:T-0002",
                },
                "contracts": [
                    {
                        "from": "child:T-0001",
                        "to": "parent:T-0002",
                        "receipt": None,
                    }
                ],
            }
        )

    def prepare_verified(self):
        self.success(self.phase("prepare"))
        return self.success(self.phase("verify"))["approval"]

    def rejected_without_writes(self, reason):
        before = self.snapshot(self.plans)
        self.failure(self.phase("diagnose"), reason)
        self.assertEqual(self.snapshot(self.plans), before)

    def interrupt(self, phase, approval, cut):
        wrapper = """
import os
import sys
from pathlib import Path

sys.path.insert(0, sys.argv[1])
import compact

phase, spec, approval, cut = sys.argv[2:]
move = compact._initiative_move
atomic = compact._atomic

def wrapped_move(source, destination, *args, **kwargs):
    result = move(source, destination, *args, **kwargs)
    barrier = Path(destination).name == ".initiative-transition"
    if cut == ("barrier" if barrier else "member"):
        os._exit(77)
    return result

def wrapped_atomic(path, *args, **kwargs):
    result = atomic(path, *args, **kwargs)
    if cut == "state" and Path(path).name == "state.json":
        os._exit(77)
    return result

compact._initiative_move = wrapped_move
compact._atomic = wrapped_atomic
raise SystemExit(compact.main([
    "initiative", phase, "--spec", spec, "--approve", approval
]))
"""
        result = subprocess.run(
            [sys.executable, "-I", "-B", "-c", wrapper,
             str(COMPACT.parent), phase, str(self.spec_path), approval, cut],
            cwd=self.root, text=True, capture_output=True, timeout=30,
        )
        self.assertEqual(result.returncode, 77, result.stdout + result.stderr)
        self.assertTrue((self.plans / ".initiative-transition").exists())

    def set_obligations(self, *references):
        first, second = f"T-{1:04d}", f"T-{2:04d}"
        self.board(
            self.parent,
            [(first, "Delivery", "none"), (second, "Integration", first)],
            [
                (f"O-{number:04d}", "Preserve delivery obligation", first,
                 "Delivery", "Open", "Review evidence", reference)
                for number, reference in enumerate(references, 1)
            ],
        )

    def setup_numbered(self, first, second, obligation, first_dependency, second_dependency):
        import shutil

        self.setup_flat()
        shutil.rmtree(self.parent)
        self.common_files(self.parent, "parent")
        self.task_files(self.parent, first, "delivery")
        self.task_files(self.parent, second, "integration")
        self.board(
            self.parent,
            [(first, "Delivery", first_dependency),
             (second, "Integration", second_dependency)],
            [(obligation, "Preserve delivery obligation", first, "Delivery",
              "Open", "Review evidence", "usage.log")],
        )
        self.spec["mapping"] = {
            f"parent:{first}": f"child:{first}",
            f"parent:{second}": f"parent:{second}",
        }
        self.spec["contracts"] = [
            {"from": f"child:{first}", "to": f"parent:{second}", "receipt": None}
        ]
        self.save_spec(self.spec)

    def relocation(self, file, reference, before, after):
        return {
            "file": "docs/plans/" + file,
            "reference": reference,
            "from": "docs/plans/" + before,
            "to": "docs/plans/" + after,
        }

    def origins(self, member):
        return json.loads(
            (self.plans / member / "initiative-origins.json").read_bytes()
        )

    def relocated(self):
        before = self.snapshot(self.plans)
        diagnosis = self.success(self.phase("diagnose"))
        self.assertEqual(self.snapshot(self.plans), before)
        return diagnosis["relocated_references"]

    def setup_parent_producer(self, complete):
        import shutil

        self.setup_flat()
        shutil.rmtree(self.parent)
        self.common_files(self.parent, "parent")
        self.task_files(self.parent, "T-0001", "foundation")
        self.task_files(self.parent, "T-0002", "delivery")
        self.board(
            self.parent,
            [("T-0001", "Foundation", "none"), ("T-0002", "Delivery", "T-0001")],
        )
        if complete:
            board = self.parent / "task-board.md"
            old = ("| T-0001 | Foundation | tasks/T-0001.md | none | "
                   "Ready to run | Verify work |")
            new = ("| T-0001 | Foundation | tasks/T-0001.md | none | "
                   "Complete | reports/T-0001-report.md |")
            text = board.read_text(encoding="utf-8")
            self.assertIn(old, text)
            board.write_text(text.replace(old, new), encoding="utf-8")
        self.spec["mapping"] = {
            "parent:T-0001": "parent:T-0001",
            "parent:T-0002": "child:T-0002",
        }
        self.spec["contracts"] = []
        self.save_spec(self.spec)


class InitiativeMigrationCLI(InitiativeMigrationFixture, unittest.TestCase):
    def test_flat_round_trip_and_pending_contract_blocks_parent(self):
        self.setup_flat()
        original = self.snapshot(self.parent)
        neighbor = self.snapshot(self.neighbor)
        plans_before = self.snapshot(self.plans)
        diagnosis = self.success(self.phase("diagnose"))
        self.assertEqual(diagnosis["pending_contracts"], self.spec["contracts"])
        self.assertEqual(self.snapshot(self.plans), plans_before)
        self.success(self.phase("diagnose"))
        self.assertEqual(self.snapshot(self.plans), plans_before)

        approval = self.prepare_verified()
        self.failure(self.phase("adopt"))
        self.assertEqual(self.snapshot(self.parent), original)
        self.assertIsNone(self.snapshot(self.child))

        self.success(self.phase("adopt", approval))
        self.assertEqual(self.snapshot(self.neighbor), neighbor)
        self.assertEqual(
            (self.child / "tasks" / "T-0001.md").read_bytes(), b"delivery brief\n"
        )
        self.assertEqual(
            stat.S_IMODE((self.child / "tasks" / "T-0001.md").stat().st_mode),
            0o640,
        )
        self.assertIn("O-0001", (self.child / "task-board.md").read_text())
        self.assertEqual((self.parent / "history.md").read_bytes(), b"parent history\n")
        self.assertEqual((self.parent / "usage.log").read_bytes(), b"parent usage\n")
        status = self.success(self.inspect())
        self.assertIn(
            {"from": "child:T-0001", "to": "parent:T-0002"}, status["pending"]
        )
        self.assertIn("child:O-0001", status["open"])
        self.assertNotIn("parent:T-0002", status["eligible"])
        self.assertFalse(status["can_close"])
        self.failure(self.inspect("--claim", "T-0002"))
        self.failure(self.inspect("--close"))

        self.failure(self.phase("restore"))
        self.success(self.phase("restore", approval))
        self.assertEqual(self.snapshot(self.parent), original)
        self.assertIsNone(self.snapshot(self.child))
        self.assertEqual(self.snapshot(self.neighbor), neighbor)
        self.success(self.phase("restore", approval))
        self.assertEqual(self.snapshot(self.parent), original)
        self.assertIsNone(self.snapshot(self.child))
        self.assertEqual(self.snapshot(self.neighbor), neighbor)

    def test_destination_occupied_is_rejected_without_clobbering(self):
        self.setup_flat()
        self.write(self.child / "occupied.txt", b"other owner's work\n", 0o600)
        parent = self.snapshot(self.parent)
        occupied = self.snapshot(self.child)
        neighbor = self.snapshot(self.neighbor)
        self.failure(self.phase("diagnose"))
        self.failure(self.phase("prepare"))
        self.assertEqual(self.snapshot(self.parent), parent)
        self.assertEqual(self.snapshot(self.child), occupied)
        self.assertEqual(self.snapshot(self.neighbor), neighbor)

    def test_writer_after_verify_prevents_adoption(self):
        self.setup_flat()
        approval = self.prepare_verified()
        self.write(self.parent / "usage.log", b"writer after verify\n", 0o600)
        changed = self.snapshot(self.parent)
        neighbor = self.snapshot(self.neighbor)
        self.failure(self.phase("adopt", approval))
        self.assertFalse((self.plans / ".initiative-transition").exists())
        self.assertEqual(self.snapshot(self.parent), changed)
        self.assertIsNone(self.snapshot(self.child))
        self.assertEqual(self.snapshot(self.neighbor), neighbor)

    def test_restore_refuses_to_overwrite_later_work(self):
        self.setup_flat()
        approval = self.prepare_verified()
        self.success(self.phase("adopt", approval))
        self.write(self.child / "tasks" / "T-0001.md", b"later child work\n", 0o640)
        parent = self.snapshot(self.parent)
        child = self.snapshot(self.child)
        neighbor = self.snapshot(self.neighbor)
        self.failure(self.phase("restore", approval))
        self.assertFalse((self.plans / ".initiative-transition").exists())
        self.assertEqual(self.snapshot(self.parent), parent)
        self.assertEqual(self.snapshot(self.child), child)
        self.assertEqual(self.snapshot(self.neighbor), neighbor)

    def test_same_local_identity_in_siblings_is_preserved(self):
        revision = self.setup_roadmap(["feature-child", "feature-sibling"])
        self.setup_neighbor()
        sibling = self.plans / "sibling"
        self.common_files(self.parent, "parent")
        self.common_files(self.child, "child")
        self.common_files(sibling, "sibling")
        self.task_files(self.parent, "T-0002", "integration")
        self.task_files(self.child, "T-0001", "child")
        self.task_files(sibling, "T-0001", "sibling")
        self.board(self.parent, [("T-0002", "Integration", "none")])
        self.board(self.child, [("T-0001", "Child delivery", "none")])
        self.board(
            sibling,
            [("T-0001", "Sibling delivery", "T-0001 [child]")],
            [
                (
                    "O-0001",
                    "Sibling obligation",
                    "T-0001",
                    "Delivery",
                    "Open",
                    "Review",
                    "usage.log",
                )
            ],
        )
        self.save_spec(
            {
                "operation": "siblings-migration",
                "parent": "parent",
                "version": "1.0.0",
                "revision": revision,
                "children": {
                    "child": "feature-child",
                    "sibling": "feature-sibling",
                },
                "sources": ["parent", "child", "sibling"],
                "mapping": {
                    "parent:T-0002": "parent:T-0002",
                    "child:T-0001": "child:T-0001",
                    "sibling:T-0001": "sibling:T-0001",
                },
                "contracts": [
                    {
                        "from": "child:T-0001",
                        "to": "sibling:T-0001",
                        "receipt": None,
                    },
                    {
                        "from": "sibling:T-0001",
                        "to": "parent:T-0002",
                        "receipt": None,
                    },
                ],
            }
        )
        originals = {
            path: self.snapshot(path)
            for path in (self.parent, self.child, sibling, self.neighbor)
        }
        before = self.snapshot(self.plans)
        diagnosis = self.phase("diagnose")
        self.assertEqual(self.snapshot(self.plans), before)
        self.assertEqual(self.success(diagnosis)["missing_integration"], ["child"])
        approval = self.prepare_verified()
        self.success(self.phase("adopt", approval))
        self.assertEqual((self.child / "tasks" / "T-0001.md").read_bytes(), b"child brief\n")
        self.assertEqual((sibling / "tasks" / "T-0001.md").read_bytes(), b"sibling brief\n")
        self.assertEqual(
            stat.S_IMODE((self.child / "tasks" / "T-0001.md").stat().st_mode),
            0o640,
        )
        self.assertEqual(
            stat.S_IMODE((sibling / "tasks" / "T-0001.md").stat().st_mode),
            0o640,
        )
        self.assertIn("O-0001", (sibling / "task-board.md").read_text())
        status = self.success(self.inspect())
        self.assertEqual(len(status["pending"]), 2)
        self.assertNotIn("sibling:T-0001", status["eligible"])
        self.assertNotIn("parent:T-0002", status["eligible"])
        self.assertFalse(status["can_close"])
        self.failure(self.inspect("--claim", "T-0002"))
        self.failure(self.inspect("--close"))
        self.success(self.phase("restore", approval))
        for path, snapshot in originals.items():
            self.assertEqual(self.snapshot(path), snapshot)
        self.success(self.phase("restore", approval))
        for path, snapshot in originals.items():
            self.assertEqual(self.snapshot(path), snapshot)

    def test_completed_set_is_rejected(self):
        self.setup_flat()
        first = f"T-{1:04d}"
        board = self.parent / "task-board.md"
        text = board.read_text(encoding="utf-8")
        text = text.replace(f"| {first} | Ready to run |", "| none | Ready to run |")
        text = text.replace("| Ready to run |", "| Complete |")
        board.write_text(text, encoding="utf-8")
        self.spec["contracts"] = []
        self.save_spec(self.spec)
        self.rejected_without_writes("Cannot adopt a complete task set")

    def test_active_states_rejected_without_transition_barrier(self):
        for status in ("In progress", "Checking", "Interrupted"):
            with self.subTest(status=status):
                with tempfile.TemporaryDirectory() as directory:
                    self.root = Path(directory).resolve()
                    result = subprocess.run(
                        ["git", "init", "-q"], cwd=self.root,
                        text=True, capture_output=True, timeout=15,
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.plans = self.root / "docs" / "plans"
                    self.parent = self.plans / "parent"
                    self.child = self.plans / "child"
                    self.neighbor = self.plans / "neighbor"
                    self.setup_flat()
                    board = self.parent / "task-board.md"
                    text = board.read_text(encoding="utf-8")
                    self.assertIn("| Ready to run |", text)
                    board.write_text(
                        text.replace("| Ready to run |", f"| {status} |", 1),
                        encoding="utf-8",
                    )
                    before = self.snapshot(self.plans)
                    self.failure(self.phase("diagnose"))
                    self.failure(self.phase("prepare"))
                    self.assertEqual(self.snapshot(self.plans), before)
                    self.assertFalse(
                        (self.plans / ".initiative-transition").exists()
                    )

    def test_tampered_staged_receipt_is_rejected(self):
        self.setup_flat()
        original = self.snapshot(self.parent)
        neighbor = self.snapshot(self.neighbor)
        self.success(self.phase("prepare"))
        staged = (
            self.plans / ".initiative-recovery" / self.spec["operation"]
            / "prepared" / "docs" / "plans" / "parent" / "initiative.json"
        )
        descriptor = json.loads(staged.read_text(encoding="utf-8"))
        self.assertIsNone(descriptor["contracts"][0]["receipt"])
        descriptor["contracts"][0]["receipt"] = "forged"
        staged.write_text(json.dumps(descriptor), encoding="utf-8")
        self.failure(self.phase("verify"), "initiative-staging-mismatch:parent")
        self.assertEqual(self.snapshot(self.parent), original)
        self.assertIsNone(self.snapshot(self.child))
        self.assertEqual(self.snapshot(self.neighbor), neighbor)
        self.assertFalse((self.plans / ".initiative-transition").exists())

    def test_prepare_retry_after_staging_failure(self):
        self.setup_flat()
        original = self.snapshot(self.parent)
        neighbor = self.snapshot(self.neighbor)
        revision = self.spec["revision"]
        self.spec["revision"] = revision + 1
        self.save_spec(self.spec)
        self.success(self.phase("diagnose"))
        # The rejection text comes from initiative validation, outside this module.
        self.failure(self.phase("prepare"))
        self.assertEqual(self.snapshot(self.parent), original)
        self.assertIsNone(self.snapshot(self.child))
        self.assertEqual(self.snapshot(self.neighbor), neighbor)
        job = self.plans / ".initiative-recovery" / self.spec["operation"]
        self.assertFalse(job.exists())

        self.spec["revision"] = revision
        self.save_spec(self.spec)
        approval = self.prepare_verified()
        self.success(self.phase("adopt", approval))
        self.assertTrue((self.child / "tasks" / f"T-{1:04d}.md").is_file())
        self.success(self.phase("restore", approval))
        self.assertEqual(self.snapshot(self.parent), original)
        self.assertIsNone(self.snapshot(self.child))
        self.assertEqual(self.snapshot(self.neighbor), neighbor)

    def test_moved_unfinished_task_without_report(self):
        self.setup_flat()
        report = self.parent / "reports" / "T-0001-report.md"
        self.assertTrue(report.is_file())
        report.unlink()
        original = self.snapshot(self.parent)
        neighbor = self.snapshot(self.neighbor)
        approval = self.prepare_verified()
        self.success(self.phase("adopt", approval))
        self.assertEqual(
            (self.child / "tasks" / "T-0001.md").read_bytes(), b"delivery brief\n"
        )
        self.assertFalse((self.child / "reports" / "T-0001-report.md").exists())
        self.assertEqual(
            (self.child / "verification-records" / "T-0001" / "proof.txt").read_bytes(),
            b"delivery evidence\n",
        )
        self.success(self.phase("restore", approval))
        self.assertEqual(self.snapshot(self.parent), original)
        self.assertIsNone(self.snapshot(self.child))
        self.assertEqual(self.snapshot(self.neighbor), neighbor)

    def test_obligation_collision_at_destination_is_rejected(self):
        self.setup_flat()
        self.common_files(self.child, "child")
        self.task_files(self.child, "T-0003", "child")
        self.board(
            self.child,
            [("T-0003", "Child work", "none")],
            [("O-0001", "Existing obligation", "T-0003", "Work",
              "Open", "Review", "usage.log")],
        )
        self.spec["sources"].append("child")
        self.spec["mapping"]["child:T-0003"] = "child:T-0003"
        self.save_spec(self.spec)
        before = self.snapshot(self.plans)
        result = self.phase("diagnose")
        self.failure(result)
        self.assertIn("Obligation collision", result.stderr)
        self.failure(self.phase("prepare"))
        self.assertEqual(self.snapshot(self.plans), before)

    def test_complete_dependency_remains_a_pending_external_contract(self):
        self.setup_flat()
        board = self.parent / "task-board.md"
        text = board.read_text(encoding="utf-8")
        old = "| T-0001 | Delivery | tasks/T-0001.md | none | Ready to run | Verify work |"
        new = "| T-0001 | Delivery | tasks/T-0001.md | none | Complete | reports/T-0001-report.md |"
        self.assertIn(old, text)
        board.write_text(text.replace(old, new), encoding="utf-8")
        original = self.snapshot(self.parent)
        neighbor = self.snapshot(self.neighbor)
        approval = self.prepare_verified()
        self.success(self.phase("adopt", approval))
        self.assertIn("| Complete |", (self.child / "task-board.md").read_text())
        self.assertTrue((self.child / "reports" / "T-0001-report.md").is_file())
        status = self.success(self.inspect())
        self.assertIn(
            {"from": "child:T-0001", "to": "parent:T-0002"}, status["pending"]
        )
        self.assertNotIn("parent:T-0002", status["eligible"])
        self.success(self.phase("restore", approval))
        self.assertEqual(self.snapshot(self.parent), original)
        self.assertIsNone(self.snapshot(self.child))
        self.assertEqual(self.snapshot(self.neighbor), neighbor)

    def test_unpartitionable_inputs_are_explicitly_rejected(self):
        first, second = f"T-{1:04d}", f"T-{2:04d}"
        for case in ("noncanonical-task-file", "ambiguous-owner"):
            with self.subTest(case=case):
                self.setUp()
                self.setup_flat()
                if case == "noncanonical-task-file":
                    self.write(self.parent / "tasks" / "notes.md", b"notes\n")
                    reason = "Noncanonical task directory"
                else:
                    self.board(
                        self.parent,
                        [(first, "Delivery", "none"), (second, "Integration", first)],
                        [(f"O-{1:04d}", "Shared obligation", f"{first}, {second}",
                          "Delivery", "Open", "Review evidence", "usage.log")],
                    )
                    reason = "Ambiguous obligation owner"
                self.rejected_without_writes(reason)

    def test_unsafe_member_contents_are_rejected(self):
        first, second, third = f"T-{1:04d}", f"T-{2:04d}", f"T-{3:04d}"
        for case in ("complete-consumer", "record-collision", "member-link"):
            with self.subTest(case=case):
                self.setUp()
                self.setup_flat()
                if case == "complete-consumer":
                    board = self.parent / "task-board.md"
                    text = board.read_text(encoding="utf-8")
                    old = f"| {first} | Ready to run | Verify work |"
                    self.assertIn(old, text)
                    board.write_text(
                        text.replace(
                            old,
                            f"| {first} | Complete | reports/{second}-report.md |",
                        ),
                        encoding="utf-8",
                    )
                    reason = "Complete contract consumer has no receipt"
                elif case == "record-collision":
                    self.set_obligations()
                    self.common_files(self.child, "child")
                    self.task_files(self.child, third, "child")
                    self.board(self.child, [(third, "Child work", "none")])
                    self.write(
                        self.child / "verification-records" / first / "other.txt",
                        b"child record\n",
                    )
                    self.spec["sources"].append("child")
                    self.spec["mapping"][f"child:{third}"] = f"child:{third}"
                    self.save_spec(self.spec)
                    reason = "Verification records collision"
                else:
                    (self.parent / "tasks" / "linked.txt").symlink_to("../history.md")
                    reason = "link-refused"
                self.rejected_without_writes(reason)

    def test_complete_parent_producer_is_an_accepted_input(self):
        import hashlib

        self.setup_parent_producer(True)
        original = self.snapshot(self.parent)
        accepted = [{
            "consumer": "child:T-0002",
            "producer": "parent:T-0001",
            "report_sha256": hashlib.sha256(b"foundation report\n").hexdigest(),
        }]
        diagnosis = self.success(self.phase("diagnose"))
        self.assertEqual(diagnosis["accepted_inputs"], accepted)
        self.assertEqual(diagnosis["relocated_references"], [])
        self.assertEqual(diagnosis["pending_contracts"], [])
        approval = self.prepare_verified()
        self.success(self.phase("adopt", approval))
        self.assertIn(
            "| T-0002 | Delivery | tasks/T-0002.md | none | "
            "Ready to run | Verify work |",
            (self.child / "task-board.md").read_text().splitlines(),
        )
        for member, expected in (("child", accepted), ("parent", [])):
            self.assertEqual(self.origins(member), {
                "schema": "tackle-initiative-origins/1",
                "tasks": self.spec["mapping"],
                "accepted_inputs": expected,
                "relocated_references": [],
            })
        status = self.success(self.inspect())
        self.assertEqual(status["pending"], [])
        self.assertIn("child:T-0002", status["eligible"])
        self.success(self.phase("restore", approval))
        self.assertEqual(self.snapshot(self.parent), original)
        self.assertIsNone(self.snapshot(self.child))

    def test_unfinished_parent_producer_is_rejected(self):
        self.setup_parent_producer(False)
        self.rejected_without_writes("Parent producer is not Complete")
        before = self.snapshot(self.plans)
        self.failure(self.phase("prepare"), "Parent producer is not Complete")
        self.assertEqual(self.snapshot(self.plans), before)


if __name__ == "__main__":
    unittest.main()
