"""Linked boards: rows 1, 2, 3, 5, 7, 8, 10, 11, 12, 14, 17, 18 and 19 refuse a board path that is a symbolic
link before reading anything. When `docs`, `docs/plans`, the workspace directory or its `task-board.md` is a
link, the row prints nothing on stdout, exactly `linked board refused: <path>` on stderr and exits 2, whatever
the link points at (a file outside the root, a file beside the board, a sealed file or nothing). Every row
keeps its result when no board component is linked, including a repository reached through an aliased path and
an unrelated link elsewhere. Fixtures are built here, at run time, through the shipped extractor.
"""
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT))
from eval.support.lint import ROW_SOURCE, run_lint_row  # noqa: E402

GUARDED = (1, 2, 3, 5, 7, 8, 10, 11, 12, 14, 17, 18, 19)
BOARD = 'Schema: tackle-workspace/5\n\n| Task | What | Brief | Depends on | Status | Verification |\n|---|---|---|---|---|---|\n'


def refusal(path):
    return ('linked board refused: %s\n' % path).encode()


class LinkedBoardCase(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='tackle-board-link-')
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name).resolve()
        self.root = self.base / 'root'
        self.workspace = self.root / 'docs/plans/demo'
        self.workspace.mkdir(parents=True)
        (self.base / 'outside').mkdir()
        (self.base / 'outside/board.md').write_text(BOARD, encoding='utf-8')
        (self.workspace / 'plan.md').write_text('# Plan\n', encoding='utf-8')

    def run_row(self, number, cwd=None):
        return run_lint_row(cwd or self.root, number, slug='demo')

    def assert_refused(self, path, rows=GUARDED):
        for number in rows:
            with self.subTest(row=number):
                result = self.run_row(number)
                self.assertEqual((result.returncode, result.stdout, result.stderr), (2, b'', refusal(path)))

    def link_board(self, target):
        os.symlink(target, self.workspace / 'task-board.md')

    def results(self, cwd=None):
        return {n: (lambda r: (r.returncode, r.stdout, r.stderr))(self.run_row(n, cwd)) for n in range(1, 22)}


class RefusalTests(LinkedBoardCase):
    def test_a_board_linked_outside_the_root_is_refused_by_all_thirteen_rows(self):
        self.link_board(self.base / 'outside/board.md')
        self.assert_refused('docs/plans/demo/task-board.md')

    def test_a_link_beside_the_board_is_refused(self):
        (self.workspace / 'board-v2.md').write_text(BOARD, encoding='utf-8')
        self.link_board('board-v2.md')
        self.assert_refused('docs/plans/demo/task-board.md')

    def test_a_dangling_link_is_refused(self):
        self.link_board('missing-board')
        self.assert_refused('docs/plans/demo/task-board.md')

    def test_a_sealed_target_is_refused_without_a_read_error(self):
        sealed = self.base / 'outside/board.md'
        sealed.chmod(0)
        self.addCleanup(sealed.chmod, 0o644)
        self.link_board(sealed)
        self.assert_refused('docs/plans/demo/task-board.md')

    def test_a_linked_ancestor_is_named_in_order(self):
        for name, build, path in (
                ('workspace', lambda: self.workspace_link(), 'docs/plans/demo'),
                ('plans', lambda: self.plans_link(), 'docs/plans'),
                ('docs', lambda: self.docs_link(), 'docs')):
            with self.subTest(link=name):
                self.setUp()
                (self.workspace / 'task-board.md').write_text(BOARD, encoding='utf-8')
                build()
                self.assert_refused(path)

    def test_the_first_of_two_links_is_named(self):
        self.link_board(self.base / 'outside/board.md')
        self.docs_link()
        self.assert_refused('docs')

    def workspace_link(self):
        real = self.base / 'elsewhere'
        self.workspace.rename(real)
        os.symlink(real, self.workspace)

    def plans_link(self):
        real = self.base / 'elsewhere'
        (self.root / 'docs/plans').rename(real)
        os.symlink(real, self.root / 'docs/plans')

    def docs_link(self):
        real = self.base / 'elsewhere'
        (self.root / 'docs').rename(real)
        os.symlink(real, self.root / 'docs')

    def test_row_8_refuses_the_link_of_another_workspace(self):
        other = self.root / 'docs/plans/other'
        other.mkdir()
        os.symlink(self.base / 'outside/board.md', other / 'task-board.md')
        result = self.run_row(8)
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (2, b'', refusal('docs/plans/other/task-board.md')))
        for number in GUARDED:
            if number != 8:
                with self.subTest(row=number):
                    self.assertNotIn(b'linked board refused', self.run_row(number).stderr)

    def test_row_8_refuses_a_linked_workspace_directory(self):
        real = self.base / 'elsewhere'
        real.mkdir()
        (real / 'task-board.md').write_text(BOARD, encoding='utf-8')
        os.symlink(real, self.root / 'docs/plans/other')
        result = self.run_row(8)
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (2, b'', refusal('docs/plans/other')))

    def test_a_full_run_fails_with_one_refusal_line_per_guarded_row(self):
        self.link_board(self.base / 'outside/board.md')
        result = subprocess.run([sys.executable, '-I', str(ROW_SOURCE), 'demo'], cwd=self.root,
                                capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 1, result.stderr)
        lines = [line for line in result.stderr.splitlines() if line.startswith('linked board refused')]
        self.assertEqual(lines, ['linked board refused: docs/plans/demo/task-board.md'] * len(GUARDED))

    def test_the_public_command_passes_the_refusal_through(self):
        self.link_board(self.base / 'outside/board.md')
        for number in GUARDED:
            with self.subTest(row=number):
                result = subprocess.run([sys.executable, '-I', str(ROW_SOURCE), '--row', str(number), 'demo'],
                                        cwd=self.root, capture_output=True, timeout=30)
                self.assertEqual((result.returncode, result.stdout, result.stderr),
                                 (2, b'', refusal('docs/plans/demo/task-board.md')))


class ValidWorkspaceTests(LinkedBoardCase):
    def regular_board(self):
        (self.workspace / 'task-board.md').write_text(BOARD, encoding='utf-8')

    def assert_no_refusal(self, results):
        for number, (code, stdout, stderr) in results.items():
            with self.subTest(row=number):
                self.assertNotIn(b'linked board refused', stderr)

    def test_an_absent_board_is_not_refused(self):
        self.assert_no_refusal(self.results())

    def test_a_regular_board_gives_the_same_results_through_an_aliased_root(self):
        self.regular_board()
        direct = self.results()
        alias = self.base / 'alias'
        os.symlink(self.root, alias)
        self.assertEqual(self.results(alias), direct)
        self.assert_no_refusal(direct)

    def test_unrelated_links_change_no_result(self):
        self.regular_board()
        plain = self.results()
        (self.base / 'outside/report.md').write_text('report\n', encoding='utf-8')
        os.symlink(self.base / 'outside/report.md', self.workspace / 'report-link.md')
        os.symlink(self.base / 'outside', self.root / 'linked-dir')
        self.assertEqual(self.results(), plain)
