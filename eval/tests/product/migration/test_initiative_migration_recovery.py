"""Interrupted compact.py initiative transitions resume, restore or cancel without losing work."""
import errno
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    from test_initiative_migration import COMPACT, InitiativeMigrationFixture
finally:
    sys.path.pop(0)


class InitiativeMigrationRecovery(InitiativeMigrationFixture, unittest.TestCase):
    def test_interrupted_restore(self):
        self.setup_flat()
        original = self.snapshot(self.parent)
        neighbor = self.snapshot(self.neighbor)
        approval = self.prepare_verified()
        self.success(self.phase("adopt", approval))

        wrapper = """
import os
import sys
from pathlib import Path

sys.path.insert(0, sys.argv[1])
import compact

original_move = compact._initiative_move

def interrupted_move(source, destination, *args, **kwargs):
    result = original_move(source, destination, *args, **kwargs)
    if Path(destination).name != ".initiative-transition":
        os._exit(77)
    return result

compact._initiative_move = interrupted_move
raise SystemExit(compact.main([
    "initiative", "restore", "--spec", sys.argv[2], "--approve", sys.argv[3]
]))
"""
        result = subprocess.run(
            [
                sys.executable, "-I", "-B", "-c", wrapper,
                str(COMPACT.parent), str(self.spec_path), approval,
            ],
            cwd=self.root,
            text=True,
            capture_output=True,
            timeout=30,
        )
        self.assertEqual(result.returncode, 77, result.stdout + result.stderr)
        marker = self.plans / ".initiative-transition"
        self.assertTrue(marker.exists())
        self.failure(self.inspect())

        self.success(self.phase("restore", approval))
        self.assertEqual(self.snapshot(self.parent), original)
        self.assertIsNone(self.snapshot(self.child))
        self.assertEqual(self.snapshot(self.neighbor), neighbor)
        self.assertFalse(marker.exists())

    def test_restore_with_links_added_to_neighbor_after_adopt_or_cut(self):
        wrapper = """
import os
import sys
from pathlib import Path

sys.path.insert(0, sys.argv[1])
import compact

original_move = compact._initiative_move

def interrupted_move(source, destination, *args, **kwargs):
    result = original_move(source, destination, *args, **kwargs)
    if Path(destination).name != ".initiative-transition":
        os._exit(77)
    return result

compact._initiative_move = interrupted_move
raise SystemExit(compact.main([
    "initiative", "adopt", "--spec", sys.argv[2], "--approve", sys.argv[3]
]))
"""
        for interrupted in (False, True):
            for link_kind in ("symlink", "hardlink", "plan"):
                with self.subTest(interrupted=interrupted, link_kind=link_kind):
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
                        original = self.snapshot(self.parent)
                        approval = self.prepare_verified()
                        if interrupted:
                            result = subprocess.run(
                                [sys.executable, "-I", "-B", "-c", wrapper,
                                 str(COMPACT.parent), str(self.spec_path), approval],
                                cwd=self.root, text=True, capture_output=True,
                                timeout=30,
                            )
                            self.assertEqual(
                                result.returncode, 77, result.stdout + result.stderr
                            )
                        else:
                            self.success(self.phase("adopt", approval))

                        witness = self.neighbor / "witness.txt"
                        if link_kind == "symlink":
                            link = self.neighbor / "linked.txt"
                            link.symlink_to(witness.name)
                        elif link_kind == "hardlink":
                            import os
                            link = self.neighbor / "linked.txt"
                            os.link(witness, link)
                        else:
                            link = self.plans / "linked-neighbor"
                            link.symlink_to(self.neighbor, target_is_directory=True)

                        self.success(self.phase("restore", approval))
                        self.assertEqual(self.snapshot(self.parent), original)
                        self.assertIsNone(self.snapshot(self.child))
                        self.assertEqual(witness.read_bytes(), b"neighbor witness\n")
                        self.assertTrue(link.is_symlink() if link_kind != "hardlink"
                                        else link.samefile(witness))
                        self.assertFalse((self.plans / ".initiative-transition").exists())

    def test_restore_cancels_unmoved_transition_after_live_write(self):
        self.setup_flat()
        original = self.snapshot(self.parent)
        approval = self.prepare_verified()
        wrapper = """
import os
import sys
from pathlib import Path

sys.path.insert(0, sys.argv[1])
import compact

original_move = compact._initiative_move

def interrupted_move(source, destination, *args, **kwargs):
    result = original_move(source, destination, *args, **kwargs)
    if Path(destination).name == ".initiative-transition":
        os._exit(77)
    return result

compact._initiative_move = interrupted_move
raise SystemExit(compact.main([
    "initiative", "adopt", "--spec", sys.argv[2], "--approve", sys.argv[3]
]))
"""
        result = subprocess.run(
            [sys.executable, "-I", "-B", "-c", wrapper,
             str(COMPACT.parent), str(self.spec_path), approval],
            cwd=self.root, text=True, capture_output=True, timeout=30,
        )
        self.assertEqual(result.returncode, 77, result.stdout + result.stderr)
        marker = self.plans / ".initiative-transition"
        self.assertTrue(marker.exists())
        self.assertEqual(self.snapshot(self.parent), original)
        self.assertIsNone(self.snapshot(self.child))
        usage = self.parent / "usage.log"
        with usage.open("ab") as stream:
            stream.write(b"concurrent live write\n")
        changed = self.snapshot(self.parent)
        self.success(self.phase("restore", approval))
        self.assertEqual(self.snapshot(self.parent), changed)
        self.assertIsNone(self.snapshot(self.child))
        self.assertFalse(marker.exists())

    def test_transition_interruption_matrix(self):
        wrapper = r"""
import os
import sys
from pathlib import Path

sys.path.insert(0, sys.argv[1])
import compact

phase, spec, approval, kind, target = sys.argv[2:]
target = int(target)
count = 0

def cut(event):
    global count
    if event == kind:
        count += 1
        if count == target:
            os._exit(77)

atomic = compact._atomic
move = compact._initiative_move
unlink = Path.unlink

def wrapped_atomic(path, *args, **kwargs):
    result = atomic(path, *args, **kwargs)
    if Path(path).name == "state.json":
        cut("state")
    return result

def wrapped_move(source, destination, *args, **kwargs):
    result = move(source, destination, *args, **kwargs)
    cut("move")
    return result

def wrapped_unlink(path, *args, **kwargs):
    result = unlink(path, *args, **kwargs)
    if Path(path).name in (".initiative-transition", "marker"):
        cut("unlink")
    return result

compact._atomic = wrapped_atomic
compact._initiative_move = wrapped_move
Path.unlink = wrapped_unlink
raise SystemExit(compact.main([
    "initiative", phase, "--spec", spec, "--approve", approval
]))
"""
        for phase in ("adopt", "restore"):
            for kind in ("state", "move", "unlink"):
                cuts = 0
                completed = False
                for target in range(1, 33):
                    with self.subTest(phase=phase, kind=kind, target=target):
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
                            originals = {
                                path: self.snapshot(path)
                                for path in (self.parent, self.child, self.neighbor)
                            }
                            approval = self.prepare_verified()
                            if phase == "restore":
                                self.success(self.phase("adopt", approval))

                            result = subprocess.run(
                                [
                                    sys.executable, "-I", "-B", "-c", wrapper,
                                    str(COMPACT.parent), phase, str(self.spec_path),
                                    approval, kind, str(target),
                                ],
                                cwd=self.root, text=True, capture_output=True,
                                timeout=30,
                            )
                            if result.returncode == 77:
                                cuts += 1
                            else:
                                self.assertEqual(
                                    result.returncode, 0,
                                    result.stdout + result.stderr,
                                )
                                self.assertEqual(
                                    json.loads(result.stdout)["phase"],
                                    "adopted" if phase == "adopt" else "restored",
                                )
                                completed = True

                            self.success(self.phase("restore", approval))
                            self.success(self.phase("restore", approval))
                            for path, original in originals.items():
                                self.assertEqual(self.snapshot(path), original)
                            self.assertFalse(
                                (self.plans / ".initiative-transition").exists()
                            )
                    if completed:
                        break
                self.assertGreater(cuts, 0, (phase, kind))
                self.assertTrue(completed, (phase, kind))

    def test_restore_tolerates_undecodable_neighbor_entries(self):
        import errno
        import os

        for cut in ("barrier", "member"):
            for with_name in (False, True):
                with self.subTest(cut=cut, with_name=with_name):
                    self.setUp()
                    self.setup_flat()
                    original = self.snapshot(self.parent)
                    approval = self.prepare_verified()
                    self.interrupt("adopt", approval, cut)

                    target = b"missing-\xff"
                    link = os.fsencode(self.neighbor / "linked.txt")
                    os.symlink(target, link)
                    extra = None
                    if with_name:
                        candidate = os.fsencode(self.neighbor) + b"/name-\xff"
                        try:
                            with open(candidate, "xb") as stream:
                                stream.write(b"foreign bytes\n")
                        except OSError as error:
                            if error.errno != errno.EILSEQ:
                                raise
                        else:
                            extra = candidate

                    self.success(self.phase("restore", approval))
                    self.assertEqual(self.snapshot(self.parent), original)
                    self.assertIsNone(self.snapshot(self.child))
                    self.assertEqual(os.readlink(link), target)
                    self.assertEqual(
                        (self.neighbor / "witness.txt").read_bytes(),
                        b"neighbor witness\n",
                    )
                    if extra is not None:
                        with open(extra, "rb") as stream:
                            self.assertEqual(stream.read(), b"foreign bytes\n")
                    self.assertFalse((self.plans / ".initiative-transition").exists())

    def test_cancellation_preserves_foreign_changes(self):
        import os

        for case in ("destination", "link", "second-cut"):
            with self.subTest(case=case):
                self.setUp()
                self.setup_flat()
                original = self.snapshot(self.parent)
                neighbor = self.snapshot(self.neighbor)
                approval = self.prepare_verified()
                self.interrupt("adopt", approval, "barrier")
                link = self.parent / "added-link"
                if case == "destination":
                    self.write(self.child / "occupied.txt", b"foreign work\n", 0o600)
                elif case == "link":
                    link.symlink_to("history.md")
                else:
                    self.interrupt("restore", approval, "state")
                    self.write(self.parent / "usage.log", b"later write\n", 0o600)
                parent = self.snapshot(self.parent)
                child = self.snapshot(self.child)

                for _ in range(2):
                    self.success(self.phase("restore", approval))
                    self.assertEqual(self.snapshot(self.parent), parent)
                    self.assertEqual(self.snapshot(self.child), child)
                    self.assertEqual(self.snapshot(self.neighbor), neighbor)
                    self.assertFalse((self.plans / ".initiative-transition").exists())
                if case == "link":
                    self.assertTrue(link.is_symlink())
                    self.assertEqual(os.readlink(link), "history.md")
                    link.unlink()
                    self.assertEqual(self.snapshot(self.parent), original)

    def test_interrupted_adopt_resumes_or_restores(self):
        sequences = (
            ("barrier",),
            ("member",),
            ("barrier", "member"),
            ("member", "member"),
        )
        for cuts in sequences:
            for resume in (False, True):
                with self.subTest(cuts=cuts, resume=resume):
                    self.setUp()
                    self.setup_flat()
                    original = self.snapshot(self.parent)
                    neighbor = self.snapshot(self.neighbor)
                    approval = self.prepare_verified()
                    for cut in cuts:
                        self.interrupt("adopt", approval, cut)
                    if resume:
                        adopted = self.success(self.phase("adopt", approval))
                        self.assertEqual(adopted["phase"], "adopted")
                        self.assertEqual(
                            (self.child / "tasks" / f"T-{1:04d}.md").read_bytes(),
                            b"delivery brief\n",
                        )
                        self.assertFalse(
                            (self.plans / ".initiative-transition").exists()
                        )
                    self.success(self.phase("restore", approval))
                    self.assertEqual(self.snapshot(self.parent), original)
                    self.assertIsNone(self.snapshot(self.child))
                    self.assertEqual(self.snapshot(self.neighbor), neighbor)
                    self.assertFalse((self.plans / ".initiative-transition").exists())

    def engine(self):
        sys.path.insert(0, str(COMPACT.parent))
        try:
            import compact
        finally:
            sys.path.pop(0)
        return compact

    def injected(self, patch, phase, approval):
        script = self.root / "injected.py"
        script.write_text(
            "import os\nimport sys\nfrom pathlib import Path\n"
            "sys.path.insert(0, sys.argv[1])\nimport compact\n"
            "move = compact._initiative_move\n"
            + patch
            + "compact._initiative_move = patched\n"
            "raise SystemExit(compact.main(sys.argv[2:]))\n",
            encoding="utf-8",
        )
        return self.run_cli(
            script, COMPACT.parent, "initiative", phase,
            "--spec", self.spec_path, "--approve", approval,
        )

    def job(self):
        return self.plans / ".initiative-recovery" / self.spec["operation"]

    def test_phases_approvals_and_completed_members_are_checked(self):
        self.setup_flat()
        original = self.snapshot(self.parent)
        self.success(self.phase("prepare"))
        state = json.loads((self.job() / "state.json").read_bytes())
        approval = self.engine()._initiative_approval(state)
        for phase in ("adopt", "restore"):
            with self.subTest(early=phase):
                self.failure(self.phase(phase, approval), "invalid-initiative-phase")
        self.success(self.phase("verify"))
        self.failure(self.phase("adopt", "other"), "initiative-approval-mismatch")
        spec = self.spec
        self.save_spec({**spec, "revision": spec["revision"] + 1})
        self.failure(self.phase("adopt", approval), "initiative-approval-mismatch")
        self.save_spec(spec)
        for _ in range(2):
            self.assertEqual(
                self.success(self.phase("adopt", approval)), {"phase": "adopted"}
            )
        self.assertEqual(self.snapshot(self.job() / "original" / "parent"), original)
        task = self.child / "tasks" / "T-0001.md"
        content = task.read_bytes()
        task.write_bytes(b"later work\n")
        self.failure(self.phase("adopt", approval), "initiative-live-mismatch:child")
        self.failure(
            self.phase("restore", approval),
            "unrecognized or externally modified state: child",
        )
        task.write_bytes(content)
        aside = self.root / "aside"
        self.child.rename(aside)
        self.failure(self.phase("adopt", approval), "initiative-live-mismatch:child")
        aside.rename(self.child)
        for _ in range(2):
            self.assertEqual(
                self.success(self.phase("restore", approval)), {"phase": "restored"}
            )
        self.child.mkdir()
        self.failure(self.phase("restore", approval), "initiative-live-mismatch:child")

    def test_edited_state_is_refused_even_with_a_matching_approval(self):
        for case, reason in (
            ("dropped", "initiative-members-mismatch"),
            ("stranger", "initiative-members-mismatch"),
            ("before-list", "initiative-members-mismatch"),
            ("after-list", "initiative-members-mismatch"),
            ("null", "after digest cannot be None"),
        ):
            with self.subTest(case=case):
                self.setUp()
                self.setup_flat()
                original = self.snapshot(self.parent)
                self.prepare_verified()
                path = self.job() / "state.json"
                state = json.loads(path.read_bytes())
                if case == "dropped":
                    del state["after"]["child"]
                elif case == "stranger":
                    state["before"]["stranger"] = None
                    state["after"]["stranger"] = state["after"]["child"]
                elif case == "before-list":
                    state["before"] = list(state["before"])
                elif case == "after-list":
                    state["after"] = list(state["after"])
                else:
                    state["after"]["child"] = None
                path.write_text(json.dumps(state), encoding="utf-8")
                approval = self.engine()._initiative_approval(state)
                self.failure(self.phase("adopt", approval), reason)
                self.assertEqual(self.snapshot(self.parent), original)

    def test_occupied_backup_location_is_refused(self):
        self.setup_flat()
        approval = self.prepare_verified()
        backup = self.job() / "original" / "parent"
        backup.write_bytes(b"foreign\n")
        self.failure(self.phase("adopt", approval), "expected physical directory")
        self.assertEqual(backup.read_bytes(), b"foreign\n")
        backup.unlink()
        self.success(self.phase("adopt", approval))

    def edit_during(self, phase, approval, step, target):
        patch = (
            f"step, target = {step!r}, {None if target is None else str(target)!r}\n"
            "count = 0\n"
            "def patched(source, destination):\n"
            "    global count\n"
            "    move(source, destination)\n"
            "    if Path(destination).name == '.initiative-transition':\n"
            "        return\n"
            "    count += 1\n"
            "    if count == step:\n"
            "        (Path(target or destination) / 'added.txt').write_bytes(b'x')\n"
        )
        return self.injected(patch, phase, approval)

    def test_foreign_edits_during_adopt_stop_it(self):
        for step, target, reason in (
            (1, "parent", "state changed externally: parent"),
            (1, None, "state changed during move: child"),
            (3, "child", "final state mismatch: child"),
            (1, "neighbor", "initiative-neighbors-changed"),
        ):
            with self.subTest(reason=reason):
                self.setUp()
                self.setup_flat()
                approval = self.prepare_verified()
                path = None if target is None else self.plans / target
                self.failure(
                    self.edit_during("adopt", approval, step, path), reason
                )
                self.assertTrue(((path or self.child) / "added.txt").is_file())

    def test_neighbor_edit_during_restore_only_warns(self):
        self.setup_flat()
        original = self.snapshot(self.parent)
        approval = self.prepare_verified()
        self.success(self.phase("adopt", approval))
        result = self.edit_during("restore", approval, 1, self.neighbor)
        self.assertEqual(self.success(result), {"phase": "restored"})
        self.assertIn("neighbors have changed", result.stderr)
        self.assertEqual(self.snapshot(self.parent), original)

    def replace_with_copy(self, path):
        copy = self.root / "marker-copy"
        copy.write_bytes(path.read_bytes())
        os.replace(copy, path)

    def test_marker_identity_and_shape_are_checked(self):
        mismatch = "initiative-marker-ownership-mismatch"
        for case, reason in (
            ("foreign-live", mismatch),
            ("foreign-staged", mismatch),
            ("missing", "initiative-marker-missing"),
            ("hardlinked", "invalid-initiative-marker"),
            ("content", "initiative-marker-content-mismatch"),
        ):
            with self.subTest(case=case):
                self.setUp()
                self.setup_flat()
                approval = self.prepare_verified()
                self.interrupt("adopt", approval, "barrier")
                marker = self.plans / ".initiative-transition"
                info = marker.lstat()
                state = json.loads((self.job() / "state.json").read_bytes())
                self.assertEqual(
                    state["marker"], {"dev": info.st_dev, "ino": info.st_ino}
                )
                path = marker
                if case == "foreign-live":
                    self.replace_with_copy(path)
                elif case == "foreign-staged":
                    path = self.job() / "marker"
                    marker.rename(path)
                    self.replace_with_copy(path)
                elif case == "missing":
                    marker.unlink()
                elif case == "hardlinked":
                    os.link(marker, self.root / "second-link")
                else:
                    marker.write_bytes(b"other\n")
                self.failure(self.phase("adopt", approval), reason)
                if case.startswith("foreign"):
                    (self.parent / "usage.log").write_bytes(b"later write\n")
                    self.failure(self.phase("restore", approval), reason)
                    self.assertTrue(path.is_file())

    def test_marker_replaced_while_moving_is_refused(self):
        self.setup_flat()
        approval = self.prepare_verified()
        patch = (
            "def patched(source, destination):\n"
            "    move(source, destination)\n"
            "    if Path(destination).name == '.initiative-transition':\n"
            "        copy = Path(source).with_name('marker-copy')\n"
            "        copy.write_bytes(Path(destination).read_bytes())\n"
            "        os.replace(copy, destination)\n"
        )
        self.failure(
            self.injected(patch, "adopt", approval),
            "initiative-marker-ownership-mismatch",
        )
        self.assertIsNone(self.snapshot(self.child))

    def test_cancellation_is_recorded_and_repeatable(self):
        for staged in (False, True):
            with self.subTest(staged_marker=staged):
                self.setUp()
                self.setup_flat()
                approval = self.prepare_verified()
                self.interrupt("adopt", approval, "barrier")
                marker = self.plans / ".initiative-transition"
                if staged:
                    marker.rename(self.job() / "marker")
                (self.parent / "usage.log").write_bytes(b"later write\n")
                self.assertEqual(
                    self.success(self.phase("restore", approval)),
                    {"phase": "cancelled"},
                )
                self.assertFalse(marker.exists())
                self.assertFalse((self.job() / "marker").exists())
                self.failure(
                    self.phase("adopt", approval), "invalid-initiative-phase"
                )
                self.assertEqual(
                    self.success(self.phase("restore", approval)),
                    {"phase": "cancelled"},
                )

    def test_untouched_or_altered_staging_is_not_cancelled(self):
        for altered in (False, True):
            with self.subTest(altered=altered):
                self.setUp()
                self.setup_flat()
                approval = self.prepare_verified()
                self.interrupt("adopt", approval, "barrier")
                if altered:
                    staged = self.job() / "prepared" / "docs" / "plans" / "parent"
                    (staged / "history.md").write_bytes(b"altered\n")
                    (self.parent / "usage.log").write_bytes(b"later write\n")
                    self.failure(
                        self.phase("restore", approval),
                        "unrecognized or externally modified state: parent",
                    )
                else:
                    self.assertEqual(
                        self.success(self.phase("restore", approval)),
                        {"phase": "restored"},
                    )

    def test_cut_after_the_first_original_moved_restores_it(self):
        self.setup_flat()
        self.spec["children"] = {"worker": "feature-child"}
        self.spec["mapping"]["parent:T-0001"] = "worker:T-0001"
        self.spec["contracts"][0]["from"] = "worker:T-0001"
        self.save_spec(self.spec)
        original = self.snapshot(self.parent)
        approval = self.prepare_verified()
        self.interrupt("adopt", approval, "member")
        self.assertFalse(self.parent.exists())
        self.assertEqual(
            self.success(self.phase("restore", approval)), {"phase": "restored"}
        )
        self.assertEqual(self.snapshot(self.parent), original)
        self.assertIsNone(self.snapshot(self.plans / "worker"))

    def test_roadmap_change_blocks_adopt_before_and_after_a_cut(self):
        for interrupted in (False, True):
            with self.subTest(interrupted=interrupted):
                self.setUp()
                self.setup_flat()
                approval = self.prepare_verified()
                marker = self.plans / ".initiative-transition"
                aside = self.root / "marker-aside"
                if interrupted:
                    self.interrupt("adopt", approval, "barrier")
                    marker.rename(aside)
                self.roadmap(
                    "add",
                    expected_revision=self.spec["revision"] + 1,
                    id="feature-later",
                    title="feature-later",
                    kind="feature",
                    estimate={"units": 10},
                    target="1.0.0",
                )
                if interrupted:
                    aside.rename(marker)
                self.failure(
                    self.phase("adopt", approval), "initiative-frontier-changed"
                )
                self.assertIsNone(self.snapshot(self.child))


if __name__ == "__main__":
    unittest.main()
