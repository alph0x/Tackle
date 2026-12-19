"""Lint row 2 prints every finding in one run, and a single finding keeps its text and its exit.

Built on the `pass-full` fixture of test_lint_rows.py; task ids are built at run time."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import test_lint_rows as base

SCRIPT = base.INSTALL / 'scripts/lint.py'
SLUG = base.SLUG


def task(number):
    return 'T' + '-%02d' % number


class Row2Tests(unittest.TestCase):
    def workspace(self):
        temporary = tempfile.TemporaryDirectory(prefix='tackle-row2-')
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name) / 'root'
        root.mkdir()
        base.materialize(root, 'pass-full')
        return root, root / 'docs/plans' / SLUG

    def row2(self, root):
        child = subprocess.run([sys.executable, '-I', str(SCRIPT), '--row', '2', SLUG], cwd=root,
                               capture_output=True, timeout=120)
        return child.returncode, child.stdout.decode(), child.stderr.decode()

    def test_row_2_prints_every_finding_class_in_one_run(self):
        root, ws = self.workspace()
        (ws / 'evidence').mkdir()
        (ws / 'log.md').write_text('# old log\n')
        (ws / 'tasks' / (task(2) + '.md')).unlink()
        code, out, err = self.row2(root)
        lines = out.splitlines()
        prefix = 'mixed workspace paths: docs/plans/%s/' % SLUG
        self.assertIn(prefix + 'log.md', lines)
        self.assertIn(prefix + 'evidence', lines)
        self.assertIn('missing brief: tasks/%s.md' % task(2), lines)
        self.assertEqual(len(lines), 3, lines)
        self.assertEqual((code, err), (2, ''))

    def test_row_2_keeps_the_output_and_exit_of_a_single_finding(self):
        brief = 'tasks/%s.md' % task(2)
        cases = (('evidence', lambda ws: (ws / 'evidence').mkdir(),
                  (2, 'mixed workspace paths: docs/plans/%s/evidence\n' % SLUG)),
                 ('brief', lambda ws: (ws / brief).unlink(), (1, 'missing brief: %s\n' % brief)),
                 ('history', lambda ws: (ws / 'history.md').unlink(), (2, 'missing: docs/plans/%s/history.md\n' % SLUG)))
        for name, plant, expected in cases:
            root, ws = self.workspace()
            plant(ws)
            code, out, err = self.row2(root)
            self.assertEqual((code, out, err), expected + ('',), name)


if __name__ == '__main__':
    unittest.main()
