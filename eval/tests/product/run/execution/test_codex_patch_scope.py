"""Verify the exact existing-file update the Codex writer can have approved."""
import hashlib
import os
from pathlib import Path
import runpy
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[5]
DRIVER = runpy.run_path(str(ROOT / "skills/tackle/scripts/codex_run.py"))


class PatchScopeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve() / "task"
        self.root.mkdir()
        (self.root / "before.txt").write_bytes(b"first\nold\nthird\n")
        (self.root / "keep.txt").write_bytes(b"unchanged\n")
        self.diff = "@@ -2 +2 @@\n-old\n+new\n"

    def change(self, name="before.txt", **kwargs):
        return dict({"path": str(self.root / name),
                     "kind": {"type": "update", "move_path": None}, "diff": self.diff}, **kwargs)

    def test_prediction_keeps_original_until_native_writer_runs(self):
        result = DRIVER["patch_postimages"](self.root, [self.change()], {"before.txt"})
        expected = hashlib.sha256(b"first\nnew\nthird\n").hexdigest()
        mode = (self.root / "before.txt").stat().st_mode & 0o777
        self.assertEqual(result, {"before.txt": f"{expected}:{mode}"})
        self.assertEqual((self.root / "before.txt").read_bytes(), b"first\nold\nthird\n")
        self.assertEqual((self.root / "keep.txt").read_bytes(), b"unchanged\n")

    def test_replay_handles_context_and_disjoint_insertions_and_deletions(self):
        replay = DRIVER["apply_update"]
        self.assertEqual(replay(b"", "@@ -0,0 +1,1 @@\n+new\n"), b"new\n")
        self.assertEqual(replay(b"a\n", "@@ -1 +0,0 @@\n-a\n"), b"")
        self.assertEqual(replay(b"a\nb\nc\nd\n", "@@ -1,2 +1,2 @@\n a\n-b\n+B\n"
                                "@@ -4 +4,2 @@\n d\n+end\n"), b"a\nB\nc\nd\nend\n")

    def test_replay_rejects_ambiguous_or_inapplicable_diffs(self):
        for diff in ("", "garbage\n", self.diff + self.diff,
                     "@@ -4 +4 @@\n-old\n+new\n", "@@ -1 +2 @@\n-first\n+new\n",
                     "@@ -2,2 +2 @@\n-old\n+new\n", "@@ -2 +2,2 @@\n-old\n+new\n",
                     "@@ -2 +2 @@\n-wrong\n+new\n", "@@ -2 +2 @@\n!unexpected\n"):
            with self.subTest(diff=diff), self.assertRaises(ValueError):
                DRIVER["apply_update"]((self.root / "before.txt").read_bytes(), diff)

    def test_rejects_wider_authority_and_mixed_batches(self):
        for batch in ([], [self.change(), self.change()], [self.change("keep.txt")],
                      [self.change(path="before.txt")], [self.change(path=str(self.root.parent / "before.txt"))],
                      [self.change(), self.change("keep.txt")],
                      [self.change(kind={"type": "delete"})], [self.change(kind={"type": "add"})],
                      [self.change(kind={"type": "update", "move_path": str(self.root / "other")})]):
            with self.subTest(batch=batch), self.assertRaises(ValueError):
                DRIVER["patch_postimages"](self.root, batch, {"before.txt"})

    def test_paths_are_regular_unaliased_entries(self):
        (self.root / "dir").mkdir()
        (self.root / "dir/file").write_text("ok")
        (self.root / "link").symlink_to(self.root / "dir", target_is_directory=True)
        self.assertEqual(DRIVER["local_file"](self.root, "dir/file"), self.root / "dir/file")
        for path in ("", ".", "..", "../task/before.txt", "./before.txt", "dir//file",
                     "dir/", str(self.root / "dir/file"), "link/file", "dir", "absent", "a\\b"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                DRIVER["local_file"](self.root, path)
        with self.assertRaises(ValueError):
            DRIVER["snapshot"](self.root, ["before.txt"])
        (self.root / "link").unlink()
        os.link(self.root / "before.txt", self.root.parent / "external-alias")
        with self.assertRaises(ValueError):
            DRIVER["snapshot"](self.root, ["before.txt"])

    def test_revision_includes_untargeted_content_and_permissions(self):
        snap = lambda: DRIVER["snapshot"](self.root, ["before.txt"])
        original = snap()
        keep = self.root / "keep.txt"
        keep.write_bytes(b"other\n")
        self.assertNotEqual(snap(), original)
        keep.write_bytes(b"unchanged\n")
        self.assertEqual(snap(), original)
        baseline = keep.stat().st_mode
        keep.chmod(baseline ^ 0o100)
        self.assertNotEqual(snap(), original)
        with self.assertRaises(ValueError):
            DRIVER["snapshot"](self.root, ["missing"])


if __name__ == "__main__":
    unittest.main()
