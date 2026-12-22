import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    from test_initiative import InitiativeFixture, SCRIPTS
finally:
    sys.path.pop(0)


class DirectInitiativeLint(InitiativeFixture, unittest.TestCase):
    def test_lint_row_three_transition_marker_without_descriptor(self):
        descriptor = self.parent / "initiative.json"
        original = descriptor.read_bytes()
        marker = self.plans / ".initiative-transition"

        descriptor.unlink()
        baseline = self.cli("lint", "--row", "3", "parent")
        self.assertEqual(baseline.returncode, 0, baseline.stdout + baseline.stderr)
        self.assertFalse(baseline.stdout or baseline.stderr)

        self.write_json(marker, ["parent"])
        rejected = self.cli("initiative", "docs/plans/parent", "--lint")
        self.assertEqual(rejected.returncode, 1, rejected.stdout + rejected.stderr)
        self.assertTrue(json.loads(rejected.stdout)["error"])

        lint = self.cli("lint", "--row", "3", "parent")
        self.assertEqual(lint.returncode, 1, lint.stdout + lint.stderr)
        self.assertTrue(lint.stdout)
        self.assertFalse(lint.stderr)
        self.assertTrue(json.loads(lint.stdout)["error"])

        marker.unlink()
        self.write(descriptor, original)
        restored = self.cli("lint", "--row", "3", "parent")
        self.assertEqual(restored.returncode, 0, restored.stdout + restored.stderr)
        self.assertFalse(restored.stdout or restored.stderr)


    def test_lint_initiative_rows(self):
        self.write(self.parent / "plan.md", b"Gate: Lite\n")
        for row in ("2", "3", "18"):
            with self.subTest(row=row):
                self.write_json(self.parent / "initiative.json", self.parent_descriptor)
                valid = self.cli("lint", "--row", row, "parent")
                self.assertEqual(valid.returncode, 0, valid.stdout + valid.stderr)
                self.assertFalse(valid.stdout or valid.stderr)
                self.write_json(self.parent / "initiative.json", {})
                invalid = self.cli("lint", "--row", row, "parent")
                self.assertEqual(invalid.returncode, 1, invalid.stdout + invalid.stderr)
                self.assertTrue(json.loads(invalid.stdout)["error"].strip())

    def test_lint_link_substitution_after_board_check(self):
        wrapper = """
import subprocess
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import lint

run = subprocess.run
path = Path(sys.argv[2])
backup = path.with_name(path.name + "-saved")
def substitute(*args, **kwargs):
    result = run(*args, **kwargs)
    subprocess.run = run
    path.rename(backup)
    path.symlink_to(backup.name, target_is_directory=True)
    return result

subprocess.run = substitute
try:
    raise SystemExit(lint.main(["lint.py", "--row", "3", "parent"]))
finally:
    if path.is_symlink():
        path.unlink()
        backup.rename(path)
"""
        for path in ("docs", "docs/plans", "docs/plans/parent"):
            with self.subTest(path=path):
                result = subprocess.run(
                    [sys.executable, "-I", "-X", "dev", "-c", wrapper, str(SCRIPTS), path],
                    cwd=self.git_root, text=True, capture_output=True, timeout=10,
                )
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                self.assertIn(path, result.stderr)
                self.assertFalse(result.stdout)
        self.initiative_success("docs/plans/parent")

    def test_lint_preserves_board_and_execution_errors(self):
        import os

        board = self.parent / "task-board.md"
        original = board.read_bytes()
        self.write_board(self.parent, "T-0002", "Unknown", "Verify")
        result = self.cli("lint", "--row", "3", "parent")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("T-0002", result.stdout)
        self.assertIn("Unknown", result.stdout)
        self.write(board, original)
        result = subprocess.run(
            [sys.executable, "-I", str(SCRIPTS / "lint.py"), "--row", "3", "parent"],
            cwd=self.git_root, text=True, capture_output=True, timeout=10,
            env={**os.environ, "GIT_DIR": str(self.git_root / "missing.git")},
        )
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertTrue(json.loads(result.stdout)["error"].strip())

    def test_lint_skips_non_members(self):
        # The standalone board validator must not require the initiative
        # extension for projects that have never adopted it.
        standalone = self.git_root / "standalone"
        standalone.mkdir()
        script = standalone / "lint.py"
        self.write(script, (SCRIPTS / "lint.py").read_bytes())
        self.write_board(standalone / "docs/plans/local", "T-0001", "Draft", "Review")
        result = subprocess.run(
            [sys.executable, "-I", str(script), "--row", "3", "local"],
            cwd=standalone, text=True, capture_output=True, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for slug in ("absent", "file"):
            with self.subTest(slug=slug):
                if slug == "file":
                    self.write(self.plans / slug, b"not a workspace")
                result = self.cli("lint", "--row", "18", slug)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertFalse(result.stdout or result.stderr)

    def test_lint_row_three_invalid_initiative_vs_no_descriptor(self):
        descriptor = self.parent / "initiative.json"
        descriptor.unlink()
        baseline = self.cli("lint", "--row", "3", "parent")
        self.assertEqual(baseline.returncode, 0, baseline.stdout + baseline.stderr)
        self.write_json(descriptor, {"schema": "invalid"})
        invalid = self.cli("lint", "--row", "3", "parent")
        self.assertEqual(invalid.returncode, 1, invalid.stdout + invalid.stderr)
        self.assertIn("invalid initiative schema", invalid.stdout)


if __name__ == "__main__":
    unittest.main()
