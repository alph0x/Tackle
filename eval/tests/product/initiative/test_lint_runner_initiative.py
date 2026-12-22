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


class CapturedInitiativeLint(InitiativeFixture, unittest.TestCase):
    def test_batch_initiative_results_and_evidence(self):
        config = {
            "slug": "parent", "rows": [2, 3, 18], "destination": "lint-evidence",
            "timeout_seconds": 10,
            "selectors": [{"glob": "docs/plans/parent/task-board.md", "required": True}],
        }
        self.write_json(self.git_root / "lint.json", config)
        self.write(self.parent / "plan.md", b"Gate: Lite\n")
        descriptor = self.parent / "initiative.json"
        marker = self.plans / ".initiative-transition"
        for state, verdict in (("valid", "PASS"), ("invalid", "FAIL"),
                               ("standalone", "PASS"), ("interrupted", "FAIL")):
            with self.subTest(state=state):
                if state == "invalid":
                    self.write_json(descriptor, {})
                elif state == "standalone":
                    descriptor.unlink()
                elif state == "interrupted":
                    self.write_json(marker, ["parent"])
                result = self.cli("lint_runner", "lint.json")
                self.assertEqual(result.returncode, 0 if verdict == "PASS" else 1,
                                 result.stdout + result.stderr)
                summary_path = Path(result.stdout.strip())
                summary = json.loads(summary_path.read_text())
                self.assertEqual(summary["passed"], 3 if verdict == "PASS" else 0)
                self.assertFalse(summary["complete"])
                for number in config["rows"]:
                    row = summary["rows"][str(number)]
                    self.assertEqual(row["verdict"], verdict)
                    self.assertEqual(row["capture_exit"], 0)
                    self.assertTrue((self.git_root / row["observation"] / "result.json").is_file())
                    output = summary_path.with_name(f"initiative-{number:02d}.stdout")
                    errors = summary_path.with_name(f"initiative-{number:02d}.stderr")
                    if state == "standalone":
                        self.assertFalse(output.exists() or errors.exists())
                    else:
                        self.assertEqual(errors.read_bytes(), b"")
                        if verdict == "FAIL":
                            self.assertTrue(json.loads(output.read_text())["error"].strip())
                        else:
                            self.assertEqual(output.read_bytes(), b"")

    def test_batch_preserves_execution_errors_and_rechecks_links(self):
        # Switch inputs only after the real board command has been captured.
        wrapper = """
import os
from pathlib import Path
import subprocess
import sys
sys.path.insert(0, sys.argv[1])
import lint_runner
run = subprocess.run
mode = sys.argv[2]
member = Path("docs/plans/parent")
backup = member.with_name("parent-backup")
def change(*args, **kwargs):
    result = run(*args, **kwargs)
    subprocess.run = run
    if mode == "git":
        os.environ["GIT_DIR"] = str(Path.cwd() / "missing.git")
    elif mode == "link":
        member.rename(backup)
        member.symlink_to("absent", target_is_directory=True)
    elif mode == "evidence":
        spec = Path(args[0][-1])
        (spec.parent / "initiative-03.stdout").mkdir()
    return result
subprocess.run = change
try:
    raise SystemExit(lint_runner.main(["lint_runner.py", "lint.json"]))
finally:
    if member.is_symlink():
        member.unlink()
        backup.rename(member)
"""
        self.write_json(self.git_root / "lint.json", {
            "slug": "parent", "rows": [3], "destination": "lint-evidence",
            "timeout_seconds": 10,
            "selectors": [{"glob": "docs/plans/parent/task-board.md", "required": True}],
        })
        for mode, expected in (("git", "ERROR"), ("link", "FAIL"), ("evidence", "ERROR")):
            with self.subTest(mode=mode):
                result = subprocess.run(
                    [sys.executable, "-I", "-c", wrapper, str(SCRIPTS), mode],
                    cwd=self.git_root, text=True, capture_output=True, timeout=15,
                )
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                summary = json.loads(Path(result.stdout.strip()).read_text())
                self.assertEqual(summary["rows"]["3"]["verdict"], expected)
                self.assertEqual(summary["rows"]["3"]["capture_exit"], 0)
                self.assertEqual(summary["passed"], 0)
        self.initiative_success("docs/plans/parent")

    def test_batch_does_not_overwrite_the_board_finding(self):
        self.write_board(self.parent, "T-0002", "Unknown", "Verify")
        self.write_json(self.git_root / "lint.json", {
            "slug": "parent", "rows": [3], "destination": "lint-evidence",
            "timeout_seconds": 10,
            "selectors": [{"glob": "docs/plans/parent/task-board.md", "required": True}],
        })
        result = self.cli("lint_runner", "lint.json")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        path = Path(result.stdout.strip())
        row = json.loads(path.read_text())["rows"]["3"]
        self.assertEqual(row["verdict"], "FAIL")
        self.assertFalse(path.with_name("initiative-03.stdout").exists())


if __name__ == "__main__":
    unittest.main()
