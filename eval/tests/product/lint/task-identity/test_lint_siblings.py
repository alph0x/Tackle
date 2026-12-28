from pathlib import Path
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT))
from maintaining.install_root import current_root  # noqa: E402
from eval.support.lint import lint_rows, literal_command, write_files, run_lint_row  # noqa: E402
INSTALL = current_root(ROOT)

SOURCE = (INSTALL / "scripts/lint.py").read_bytes()
HEAD = "| Task | What | Brief | Depends on | Status | Verification |\n|---|---|---|---|---|---|\n"
SECTION = ("## Sibling workspaces\n\n| Sibling | Path | Relation |\n|---|---|---|\n"
           "| beta | docs/plans/beta | shares the release |\n")
BOARD = "Schema: tackle-workspace/5\n\n"
AWKS = {}
MARKS = {}


def setUpModule():
    temporary = tempfile.TemporaryDirectory(prefix="tackle-awk-variants-")
    unittest.addModuleCleanup(temporary.cleanup)
    for name, command in (("system", ["awk"]), ("gawk", ["gawk"]), ("mawk", ["mawk"]),
                          ("original-awk", ["original-awk"]), ("busybox", ["busybox", "awk"])):
        path = shutil.which(command[0])
        if not path or subprocess.run([path, *command[1:], "BEGIN{}"], capture_output=True).returncode:
            continue
        wrapper = Path(temporary.name) / name / "awk"
        wrapper.parent.mkdir()
        MARKS[name] = wrapper.parent / "ran"
        wrapper.write_text('#!/bin/sh\n: > %s\nexec %s "$@"\n' % (
            shlex.quote(str(MARKS[name])), " ".join(map(shlex.quote, [path, *command[1:]]))))
        wrapper.chmod(0o755)
        AWKS[name] = str(wrapper.parent) + os.pathsep + os.environ["PATH"]


def undeclared(owner, ref, slug="beta"):
    return "task %s depends on %s [%s], but no sibling named %s is declared\n" % (owner, ref, slug, slug)


def not_on_board(owner, ref, slug="beta"):
    return "task %s depends on %s [%s], which is not on the sibling%s board\n" % (
        owner, ref, slug, chr(39) + "s")


class LintSiblingWorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="tackle-lint-siblings-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.alpha = self.root / "docs/plans/alpha"
        self.beta = self.root / "docs/plans/beta"

    def workspace(self, rows, agents=None, briefs=None):
        """rows: (id, brief, depends). Local briefs default to a heading naming their id."""
        ids = [row[0] for row in rows]
        files = {
            "plan.md": "# Plan\n\n## 5. Task decomposition\n| Task | Responsibility |\n|---|---|\n"
                       + "".join("| %s | Work |\n" % i for i in ids),
            "history.md": "# History\n\n## 2026-09-24 s1\n",
            "resource-usage.md": "Schema: tackle-observability/2\n",
            "task-board.md": BOARD + HEAD + "".join(
                "| %s | Work | %s | %s | Draft | pending |\n" % (i, brief, deps) for i, brief, deps in rows),
        }
        for i, brief, _ in rows:
            if brief.startswith("tasks/"):
                files.setdefault(brief, "# Task %s — Work\n\n- **Depends on**: none\n" % i)
        files.update(briefs or {})
        if agents is not None:
            files["AGENTS.md"] = agents
        write_files(self.alpha, files)

    def board_at(self, folder, ids=("T-0007",), schema=BOARD.strip()):
        rows = "".join("| %s | Work | tasks/%s.md | none | Draft | pending |\n" % (i, i) for i in ids)
        write_files(folder, {"task-board.md": schema + "\n\n" + HEAD + rows})

    def beta_board(self, ids=("T-0007",), schema=BOARD.strip()):
        self.board_at(self.beta, ids, schema)

    def row_two(self):
        """(code, stdout, stderr) of row 2, the same under every installed AWK."""
        results = {}
        for name, path in AWKS.items():
            result = run_lint_row(self.root, 2, slug="alpha", source=SOURCE, script=True,
                                  env=dict(os.environ, PATH=path))
            results[name] = (result.returncode, result.stdout, result.stderr)
        for name, found in results.items():
            with self.subTest(awk=name):
                self.assertEqual(found, results["system"])
        return results["system"]

    def output(self):
        code, stdout, stderr = self.row_two()
        self.assertEqual((code, stderr), (0, b""))
        return stdout.decode("utf-8")

    def test_every_installed_awk_runs_row_two(self):
        self.workspace([("T-0001", "tasks/T-0001.md", "none")])
        for mark in MARKS.values():
            mark.unlink(missing_ok=True)
        self.output()
        for name, mark in MARKS.items():
            with self.subTest(awk=name):
                self.assertTrue(mark.exists())
        print("\nAWK used: " + " ".join(name for name, mark in MARKS.items() if mark.exists()),
              file=sys.stderr, flush=True)

    @unittest.skipIf(os.geteuid() == 0, "root reads any file")
    def test_unreadable_agents_file_is_an_error(self):
        self.workspace([("T-0001", "tasks/T-0001.md", "none")], agents="# Agents\n\n" + SECTION)
        (self.alpha / "AGENTS.md").chmod(0)
        code, stdout, stderr = self.row_two()
        self.assertEqual((code, stdout), (2, b""))
        self.assertIn(b"row2: cannot read docs/plans/alpha/AGENTS.md\n", stderr)

    def test_resolved_sibling_reference_passes(self):
        self.workspace([("T-0001", "tasks/T-0001.md", "none"),
                        ("T-0002", "tasks/T-0002.md", "T-0001, T-0007 [beta]")], agents="# Agents\n\n" + SECTION)
        self.beta_board()
        self.assertEqual(self.output(), "")

    def test_workspace_without_agents_file_is_silent(self):
        self.workspace([("T-0001", "tasks/T-0001.md", "none")])
        result = run_lint_row(self.root, 2, slug="alpha", source=SOURCE, script=True)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, b"", b""))

    def test_commented_template_example_declares_nothing(self):
        template = (INSTALL / "references/AGENTS.tmpl.md").read_text(encoding="utf-8")
        self.assertIn("| Sibling | Path | Relation |", template)
        self.assertIn("| api | docs/plans/api-split | shares the release |", template)
        self.workspace([("T-0002", "tasks/T-0002.md", "T-0007 [api]")], agents=template)
        self.board_at(self.root / "docs/plans/api-split")
        self.assertEqual(self.output(), undeclared("T-0002", "T-0007", "api"))

    def test_undeclared_reference_names_its_owner(self):
        self.workspace([("T-0002", "tasks/T-0002.md", "T-0007 [gamma]")])
        self.assertEqual(self.output(), undeclared("T-0002", "T-0007", "gamma"))

    def test_missing_or_old_sibling_board_prints_once(self):
        for label, schema in (("missing", None), ("schema four", "Schema: tackle-workspace/4")):
            with self.subTest(board=label):
                self.workspace([("T-0002", "tasks/T-0002.md", "T-0007 [beta]"),
                                ("T-0003", "tasks/T-0003.md", "T-0007 [beta]")], agents="# Agents\n\n" + SECTION)
                if schema is not None:
                    self.beta_board(schema=schema)
                self.assertEqual(self.output(),
                                 "sibling beta has no tackle-workspace/5 task-board.md at docs/plans/beta\n")

    def test_missing_sibling_task_is_not_on_board(self):
        self.workspace([("T-0002", "tasks/T-0002.md", "T-0009 [beta]")], agents="# Agents\n\n" + SECTION)
        self.beta_board()
        self.assertEqual(self.output(), not_on_board("T-0002", "T-0009"))

    def test_path_must_be_one_workspace_folder(self):
        for path in ("docs/plans/a/b", "../../x", "docs/plans/beta/"):
            with self.subTest(path=path):
                agents = "# Agents\n\n## Sibling workspaces\n\n| Sibling | Path | Relation |\n|---|---|---|\n| beta | %s | x |\n" % path
                self.workspace([("T-0002", "tasks/T-0002.md", "T-0007 [beta]")], agents=agents)
                self.beta_board()
                self.assertEqual(self.output(), undeclared("T-0002", "T-0007"))

    def test_skipped_sibling_read_stays_in_the_plans_folder(self):
        write_files(self.root / "docs/outside", {"task-board.md": BOARD + HEAD +
                    "| T-0007 | Work | tasks/T-0007.md | none | Skipped | reports/T-0007-report.md |\n"})
        agents = ("# Agents\n\n## Sibling workspaces\n\n| Sibling | Path | Relation |\n|---|---|---|\n"
                  "| beta | docs/plans/../outside | x |\n")
        self.workspace([("T-0002", "tasks/T-0002.md", "T-0007 [beta]")], agents=agents)
        self.assertEqual(self.output(), undeclared("T-0002", "T-0007"))

    def test_sibling_brief_with_matching_heading_passes(self):
        self.workspace([("T-0002", "tasks/T-0002.md", "none"),
                        ("T-0003", "../beta/tasks/T-0003-x.md", "none")], agents="# Agents\n\n" + SECTION)
        write_files(self.beta, {"tasks/T-0003-x.md": "# Task T-0003 — x\n\n- **Depends on**: none\n"})
        self.assertEqual(self.output(), "")

    def test_sibling_brief_heading_must_name_its_task(self):
        self.workspace([("T-0002", "tasks/T-0002.md", "none"),
                        ("T-0003", "../beta/tasks/T-0003-x.md", "none")], agents="# Agents\n\n" + SECTION)
        write_files(self.beta, {"tasks/T-0003-x.md": "# Task T-0004 — x\n\n- **Depends on**: none\n"})
        self.assertEqual(self.output(), "mismatched brief heading: ../beta/tasks/T-0003-x.md\n")

    def test_brief_escape_is_outside_once(self):
        self.workspace([("T-0002", "tasks/T-0002.md", "none"),
                        ("T-0003", "../beta/tasks/../../gamma/x.md", "none")], agents="# Agents\n\n" + SECTION)
        self.assertEqual(self.output(),
                         "brief ../beta/tasks/../../gamma/x.md for task T-0003 is outside the workspace\n")

    def test_brief_elsewhere_is_outside_without_missing_brief(self):
        self.workspace([("T-0002", "tasks/T-0002.md", "none"),
                        ("T-0003", "../gamma/tasks/T-0003-x.md", "none")])
        self.assertEqual(self.output(),
                         "brief ../gamma/tasks/T-0003-x.md for task T-0003 is outside the workspace\n")

    def test_local_references_read_as_before(self):
        self.workspace([("T-0002", "tasks/T-0002.md", "T-0005")])
        self.assertEqual(self.output(), "unresolved: T-0005\n")

    def test_row_two_command_stays_portable_and_pipe_free(self):
        cell = literal_command(2, SOURCE.decode("utf-8"))
        command = lint_rows("alpha", SOURCE)[2]["command"].decode("utf-8")
        self.assertNotIn("|", cell)
        self.assertNotIn("<slug>", cell[cell.index("awk -v"):])
        for pattern in (r"\|", r"gensub\(", r"nextfile", r"delete [A-Za-z_]+[;}]", r"\\[<>]", r"/[^/]*\{[0-9]"):
            with self.subTest(pattern=pattern):
                self.assertIsNone(re.search(pattern, command))

    def test_unclosed_fence_declares_nothing(self):
        self.workspace([("T-0002", "tasks/T-0002.md", "T-0007 [beta]")])
        self.beta_board()
        baseline = self.output()
        self.workspace([("T-0002", "tasks/T-0002.md", "T-0007 [beta]")], agents="# Agents\n\n```\n" + SECTION)
        self.assertEqual(self.output(), baseline)
        self.assertEqual(baseline, undeclared("T-0002", "T-0007"))

    def test_unclosed_section_at_end_of_file_matches_baseline(self):
        self.workspace([("T-0002", "tasks/T-0002.md", "none")])
        baseline = self.output()
        self.workspace([("T-0002", "tasks/T-0002.md", "none")], agents="# Agents\n\n" + SECTION)
        self.assertEqual(self.output(), baseline)

    def test_brief_depends_line_reads_only_local_ids(self):
        agents = "# Agents\n\n" + SECTION + "| api | docs/plans/api | shares the release |\n"
        self.workspace([("T-0002", "tasks/T-0002.md", "none")],
                       agents=agents,
                       briefs={"tasks/T-0002.md": "# Task T-0002 — Work\n\n- **Depends on**: T-0005 [blocked], T-0044 [api]\n"})
        self.board_at(self.root / "docs/plans/api", ("T-0044",))
        self.assertEqual(self.output(), "unresolved: T-0005\n")

    def test_brief_path_shapes_refuse_as_before(self):
        cases = {
            "dot-dot file name": ("../beta/tasks/..",
                                  "brief ../beta/tasks/.. for task T-0003 is outside the workspace\n"),
            "neither tasks nor sibling": ("docs/T-0003.md",
                                          "mixed brief path: docs/T-0003.md\nmissing brief: docs/T-0003.md\n"),
        }
        for label, (brief, expected) in cases.items():
            with self.subTest(case=label):
                self.workspace([("T-0002", "tasks/T-0002.md", "none"),
                                ("T-0003", brief, "none")], agents="# Agents\n\n" + SECTION)
                self.assertEqual(self.output(), expected)

    def test_malformed_bracket_reads_as_local_id(self):
        self.workspace([("T-0002", "tasks/T-0002.md", "T-0099 [Beta]")], agents="# Agents\n\n" + SECTION)
        self.beta_board()
        self.assertEqual(self.output(), "unresolved: T-0099\n")

    def test_declaration_rules(self):
        head = "# Agents\n\n## Sibling workspaces\n\n| Sibling | Path | Relation |\n|---|---|---|\n"
        cases = {
            "no header row": ("# Agents\n\n## Sibling workspaces\n\n| beta | docs/plans/beta | shares |\n", False),
            "comment before section": ("# Agents\n\n<!-- note --> text\n" + SECTION, True),
            "comment on the heading line": ("# Agents\n\n<!-- note -->## Sibling workspaces\n\n"
                                            "| Sibling | Path | Relation |\n|---|---|---|\n"
                                            "| beta | docs/plans/beta | shares |\n", True),
            "backticked path": (head + "| beta | `docs/plans/beta` | shares |\n", True),
            "invalid row then valid row": (head + "| beta | docs/plans/a/b | x |\n| beta | docs/plans/beta | y |\n", True),
            "first valid row wins for a duplicate slug": (head + "| beta | docs/plans/beta | y |\n"
                                                          "| beta | docs/plans/gamma | z |\n", True),
            "rows after the next heading": (head + "\n## Notes\n\n| beta | docs/plans/beta | x |\n", False),
            "second sibling heading ignored": (head + "| gamma | docs/plans/gamma | x |\n\n"
                                               "## Sibling workspaces\n\n"
                                               "| Sibling | Path | Relation |\n|---|---|---|\n"
                                               "| beta | docs/plans/beta | y |\n", False),
        }
        for label, (agents, declared) in cases.items():
            with self.subTest(case=label):
                self.workspace([("T-0002", "tasks/T-0002.md", "T-0007 [beta]")], agents=agents)
                self.beta_board()
                expected = "" if declared else undeclared("T-0002", "T-0007")
                self.assertEqual(self.output(), expected)

    def test_absent_sibling_brief_is_missing(self):
        self.workspace([("T-0002", "tasks/T-0002.md", "none"),
                        ("T-0003", "../beta/tasks/T-0003-x.md", "none")], agents="# Agents\n\n" + SECTION)
        self.assertEqual(self.output(), "missing brief: ../beta/tasks/T-0003-x.md\n")

    def test_repeated_reference_prints_once_per_owner(self):
        self.workspace([("T-0002", "tasks/T-0002.md", "T-0007 [beta], T-0007 [beta]"),
                        ("T-0003", "tasks/T-0003.md", "T-0007 [beta]")], agents="# Agents\n\n" + SECTION)
        self.beta_board(ids=("T-0009",))
        self.assertEqual(self.output(), not_on_board("T-0002", "T-0007") + not_on_board("T-0003", "T-0007"))

    def test_this_repository_agents_file_matches_baseline(self):
        self.workspace([("T-0002", "tasks/T-0002.md", "none")])
        baseline = self.output()
        self.workspace([("T-0002", "tasks/T-0002.md", "none")], agents=(ROOT / "AGENTS.md").read_text(encoding="utf-8"))
        self.assertEqual(self.output(), baseline)

    def assert_refused(self, path):
        self.assertEqual(self.row_two(), (2, b"", ("linked board refused: %s\n" % path).encode()))

    def skipped_board(self, folder):
        write_files(folder, {"task-board.md": BOARD + HEAD +
                    "| T-0007 | Work | tasks/T-0007.md | none | Skipped | reports/T-0007-report.md |\n"})

    def link_folder(self, name="beta"):
        """docs/plans/<name> becomes a link to a plan outside the plans folder, whose T-0007 is Skipped."""
        target = self.root / "elsewhere" / name
        self.skipped_board(target)
        (self.root / "docs/plans").mkdir(parents=True, exist_ok=True)
        os.symlink(target, self.root / "docs/plans" / name)
        return target

    def declared(self, depends="T-0007 [beta]", section=SECTION):
        self.workspace([("T-0002", "tasks/T-0002.md", depends)], agents="# Agents\n\n" + section)

    def test_linked_sibling_board_is_refused(self):
        self.declared()
        self.beta.mkdir(parents=True)
        self.skipped_board(self.root / "elsewhere")
        for label, target in (("valid", self.root / "elsewhere/task-board.md"), ("broken", self.root / "nowhere")):
            with self.subTest(link=label):
                link = self.beta / "task-board.md"
                os.symlink(target, link)
                self.assert_refused("docs/plans/beta/task-board.md")
                link.unlink()

    def test_linked_sibling_folder_is_refused(self):
        self.declared()
        self.link_folder()
        self.assert_refused("docs/plans/beta")

    def test_linked_sibling_nothing_depends_on_is_refused(self):
        self.declared(depends="none")
        self.link_folder()
        self.assert_refused("docs/plans/beta")

    def test_repeated_name_with_one_linked_folder_is_refused(self):
        real, linked = "| beta | docs/plans/beta | x |\n", "| beta | docs/plans/gamma | y |\n"
        head = "## Sibling workspaces\n\n| Sibling | Path | Relation |\n|---|---|---|\n"
        self.beta_board()
        self.link_folder("gamma")
        for label, rows in (("real first", real + linked), ("linked first", linked + real)):
            with self.subTest(order=label):
                self.declared(section=head + rows)
                self.assert_refused("docs/plans/gamma")

    def test_declaration_only_one_program_reads_is_refused(self):
        head = "## Sibling workspaces\n\n| Sibling | Path | Relation |\n|---|---|---|\n"
        row = "| beta | docs/plans/beta | x |\n"
        self.link_folder()
        cases = {
            "no header row": "## Sibling workspaces\n\n" + row,
            "second section": head + "\n## Notes\n\n" + head + row,
            "longer heading": "## Sibling workspaces (old)\n\n" + row,
            "indented table": "## Sibling workspaces\n\n" + "".join(
                "  " + line + "\n" for line in (head.split("\n")[2], "|---|---|---|", row.strip())),
        }
        for label, section in cases.items():
            with self.subTest(shape=label):
                self.declared(section=section)
                self.assert_refused("docs/plans/beta")

    def test_refusal_comes_before_every_other_finding(self):
        self.declared()
        (self.alpha / "history.md").unlink()
        self.link_folder()
        self.assert_refused("docs/plans/beta")

    def test_brief_of_a_linked_sibling_is_not_read(self):
        self.workspace([("T-0002", "tasks/T-0002.md", "none"),
                        ("T-0003", "../beta/tasks/T-0003-x.md", "none")], agents="# Agents\n\n" + SECTION)
        target = self.link_folder()
        write_files(target, {"tasks/T-0003-x.md": "# Task T-0004 — x\n"})
        (target / "tasks/T-0003-x.md").chmod(0)
        self.assert_refused("docs/plans/beta")

    def test_commented_or_fenced_declaration_is_neither_refused_nor_read(self):
        cases = {
            "comment": "<!--\n" + SECTION + "-->\n",
            "comment on one line": "## Sibling workspaces\n\n<!-- | beta | docs/plans/beta | x | -->\n",
            "comment inside the table": SECTION.replace("| beta |", "<!--\n| beta |") + "-->\n",
            "fence": "```\n" + SECTION + "```\n",
            "indented fence": "  ```\n" + SECTION + "  ```\n",
        }
        for linked in (True, False):
            if linked:
                target = self.link_folder()
            else:
                self.beta.unlink()
                self.skipped_board(self.beta)
                target = self.beta
            (target / "task-board.md").chmod(0)
            for label, section in cases.items():
                with self.subTest(declaration=label, linked=linked):
                    self.declared(section=section)
                    self.assertEqual(self.output(), undeclared("T-0002", "T-0007"))
                    self.declared(depends="none", section=section)
                    self.assertEqual(self.output(), "")

    def test_healthy_sibling_keeps_its_findings(self):
        self.declared()
        self.skipped_board(self.beta)
        self.assertEqual(self.output(), "dependency on skipped: T-0002 on T-0007 [beta]\n")

    def test_link_of_an_undeclared_plan_changes_nothing(self):
        self.declared()
        self.skipped_board(self.beta)
        baseline = self.output()
        self.link_folder("gamma")
        self.assertEqual(self.output(), baseline)
