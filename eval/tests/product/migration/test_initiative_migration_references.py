"""Citations and obligations keep their target when compact.py splits a plan."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    from test_initiative_migration import InitiativeMigrationFixture
finally:
    sys.path.pop(0)


class InitiativeMigrationReferences(InitiativeMigrationFixture, unittest.TestCase):
    def test_citations_that_still_resolve_are_accepted(self):
        cases = (
            ("moves-together", "tasks/T-0001.md",
             b"See ../reports/T-0001-report.md\n"),
            ("stays-in-parent", "history.md", b"See reference.md\n"),
            ("project-path-unmoved", "tasks/T-0001.md",
             b"See docs/plans/parent/reference.md\n"),
            ("not-utf8", "history.md", b"\xff reports/T-0001-report.md\n"),
        )
        for name, path, content in cases:
            with self.subTest(name=name):
                self.setUp()
                self.setup_flat()
                self.set_obligations()
                self.write(self.parent / "reference.md", b"parent reference\n")
                self.write(self.parent / path, content, 0o640)
                self.assertEqual(self.relocated(), [])

    def test_obligation_citations_round_trip(self):
        record = "verification-records/T-0001/proof.txt"
        usage = self.relocation(
            "child/task-board.md", "usage.log",
            "parent/usage.log", "parent/usage.log",
        )
        cases = (
            ("shared", ("usage.log", "usage.log"), [usage]),
            ("task-record", (record,), []),
            ("shared-and-record", ("usage.log", "usage.log", record), [usage]),
            ("line-and-quote", ('usage.log:1 — "parent usage"',), [usage]),
            ("line-anchor", ("usage.log#L1",), [usage]),
            ("markdown-link", ("[uso](usage.log)",), [usage]),
        )
        for name, references, expected in cases:
            with self.subTest(name=name):
                self.setUp()
                self.setup_flat()
                self.set_obligations(*references)
                original = self.snapshot(self.parent)
                neighbor = self.snapshot(self.neighbor)
                self.assertEqual(self.relocated(), expected)
                approval = self.prepare_verified()
                self.success(self.phase("adopt", approval))
                board = (self.child / "task-board.md").read_text(encoding="utf-8")
                for number, reference in enumerate(references, 1):
                    self.assertIn(f"O-{number:04d}", board)
                    self.assertIn(reference, board)
                self.assertFalse((self.child / "usage.log").exists())
                self.assertEqual(
                    self.snapshot(self.parent)["usage.log"], original["usage.log"]
                )
                self.assertEqual((self.child / record).read_bytes(),
                                 b"delivery evidence\n")
                self.assertEqual(
                    self.origins("child")["relocated_references"], expected
                )
                self.assertEqual(
                    self.origins("parent")["relocated_references"], []
                )
                self.success(self.phase("restore", approval))
                self.assertEqual(self.snapshot(self.parent), original)
                self.assertIsNone(self.snapshot(self.child))
                self.assertEqual(self.snapshot(self.neighbor), neighbor)

    def test_three_digit_identities_and_quoted_dependencies(self):
        cases = (
            ("three-digits", 100, 101, 100, False),
            ("quoted", 1, 2, 1, True),
            ("three-digits-quoted", 100, 101, 100, True),
        )
        for name, first_number, second_number, obligation_number, quoted in cases:
            with self.subTest(name=name):
                self.setUp()
                width = 2
                first = f"T-{first_number:0{width}d}"
                second = f"T-{second_number:0{width}d}"
                obligation = f"O-{obligation_number:0{width}d}"
                self.setup_numbered(
                    first, second, obligation,
                    "`none`" if quoted else "none",
                    f"`{first}`" if quoted else first,
                )
                original = self.snapshot(self.parent)
                approval = self.prepare_verified()
                self.success(self.phase("adopt", approval))
                self.assertEqual(
                    (self.child / "tasks" / f"{first}.md").read_bytes(),
                    b"delivery brief\n",
                )
                self.assertIn(obligation, (self.child / "task-board.md").read_text())
                status = self.success(self.inspect())
                self.assertIn(self.spec["contracts"][0]["from"],
                              [edge["from"] for edge in status["pending"]])
                self.assertIn(f"child:{obligation}", status["open"])
                self.assertNotIn(f"parent:{second}", status["eligible"])
                self.success(self.phase("restore", approval))
                self.assertEqual(self.snapshot(self.parent), original)
                self.assertIsNone(self.snapshot(self.child))

    def test_relocated_citation_forms_are_reported(self):
        task = "tasks/T-0001.md"
        report = "reports/T-0001-report.md"
        in_history = (
            "parent/history.md", "parent/" + report, "child/" + report
        )
        cases = (
            ("trailing-period", "history.md", f"See {report}.\n",
             report, in_history),
            ("dot-prefix", "history.md", f"See ./{report}\n",
             "./" + report, in_history),
            ("line-anchor", "history.md", f"See {report}#L1\n",
             report, in_history),
            ("line-and-quote", "history.md",
             f'See {report}:1 — "delivery report"\n', report, in_history),
            ("markdown-link", "history.md", f"[informe]({report})\n",
             report, in_history),
            ("project-path", task, f"See docs/plans/parent/{report}\n",
             "docs/plans/parent/" + report,
             ("child/" + task, "parent/" + report, "child/" + report)),
            ("unmoved-file", task, "See ../reference.md\n", "../reference.md",
             ("child/" + task, "parent/reference.md", "parent/reference.md")),
            ("new-child-history", task,
             'See ../history.md:1 — "parent history"\n', "../history.md",
             ("child/" + task, "parent/history.md", "parent/history.md")),
            ("generated-board", task, "See ../task-board.md\n",
             "../task-board.md",
             ("child/" + task, "parent/task-board.md", "parent/task-board.md")),
        )
        for name, path, text, reference, expected in cases:
            with self.subTest(name=name):
                self.setUp()
                self.setup_flat()
                self.set_obligations()
                self.write(self.parent / "reference.md", b"parent reference\n")
                self.write(self.parent / path, text.encode(), 0o640)
                file, before, after = expected
                self.assertEqual(
                    self.relocated(),
                    [self.relocation(file, reference, before, after)],
                )

    def test_homonym_with_other_content_is_reported(self):
        self.setup_flat()
        self.set_obligations()
        self.common_files(self.child, "child")
        self.task_files(self.child, "T-0003", "child")
        self.board(self.child, [("T-0003", "Child work", "none")])
        self.write(self.parent / "reference.md", b"parent reference\n")
        self.write(self.child / "reference.md", b"child reference\n")
        self.write(
            self.parent / "tasks" / "T-0001.md", b"See ../reference.md\n", 0o640
        )
        self.spec["sources"].append("child")
        self.spec["mapping"]["child:T-0003"] = "child:T-0003"
        self.save_spec(self.spec)
        self.assertEqual(
            self.relocated(),
            [self.relocation(
                "child/tasks/T-0001.md", "../reference.md",
                "parent/reference.md", "parent/reference.md",
            )],
        )

    def test_realistic_plan_adopts_and_restores(self):
        self.setup_flat()
        report = "reports/T-0001-report.md"
        texts = {
            "history.md": f"Delivered in {report}.\n",
            "usage.log": "worker tasks/T-0001.md:1\n",
            "report.html": f'<a href="{report}">report</a>\n',
            "reports/T-0002-report.md": "See ../tasks/T-0001.md\n",
        }
        for path, text in texts.items():
            self.write(self.parent / path, text.encode(), 0o600)
        original = self.snapshot(self.parent)
        neighbor = self.snapshot(self.neighbor)
        from_child = [self.relocation(
            "child/task-board.md", "usage.log",
            "parent/usage.log", "parent/usage.log",
        )]
        from_parent = [
            self.relocation("parent/history.md", report,
                            "parent/" + report, "child/" + report),
            self.relocation("parent/report.html", report,
                            "parent/" + report, "child/" + report),
            self.relocation("parent/reports/T-0002-report.md",
                            "../tasks/T-0001.md",
                            "parent/tasks/T-0001.md", "child/tasks/T-0001.md"),
            self.relocation("parent/usage.log", "tasks/T-0001.md",
                            "parent/tasks/T-0001.md", "child/tasks/T-0001.md"),
        ]
        self.assertEqual(self.relocated(), from_child + from_parent)
        approval = self.prepare_verified()
        self.success(self.phase("adopt", approval))
        adopted = self.snapshot(self.parent)
        for path in texts:
            self.assertEqual(adopted[path], original[path])
        moved = self.snapshot(self.child)
        for path in ("tasks/T-0001.md", report,
                     "verification-records/T-0001/proof.txt"):
            self.assertEqual(moved[path], original[path])
        self.assertEqual(
            self.origins("child")["relocated_references"], from_child
        )
        self.assertEqual(
            self.origins("parent")["relocated_references"], from_parent
        )
        self.success(self.phase("restore", approval))
        self.assertEqual(self.snapshot(self.parent), original)
        self.assertIsNone(self.snapshot(self.child))
        self.assertEqual(self.snapshot(self.neighbor), neighbor)


if __name__ == "__main__":
    unittest.main()
