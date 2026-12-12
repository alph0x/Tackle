"""Every lint row gives the same result in every caller locale, on multibyte text and on invalid bytes.

The row programs run under the host awk and every other variant ``awk_variants()`` finds. Each case runs
under the inherited environment, ``LC_ALL=C``, a UTF-8 ``LC_ALL``, ``C.UTF-8`` and a UTF-8 ``LC_CTYPE`` alone.
A row must give the same exit, stdout and stderr in all of them, equal to what it gives under ``LC_ALL=C``.
Reuses test_lint_rows.py's fixtures and row runner.
"""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import test_lint_rows as base

ENVS = [
    ('inherited', {}, ()),
    ('C', {'LC_ALL': 'C'}, ()),
    ('en_US', {'LC_ALL': 'en_US.UTF-8', 'LANG': 'en_US.UTF-8'}, ()),
    ('C.UTF-8', {'LC_ALL': 'C.UTF-8', 'LANG': 'C.UTF-8'}, ()),
    ('LC_CTYPE', {'LC_CTYPE': 'en_US.UTF-8'}, ('LC_ALL', 'LANG')),
]
ROWS = range(1, 22)
TABLE_FIXTURES = ('pass-full', 'pass-full-5', 'pass-obligations')
INVALID_FIXTURES = ('pass-full', 'pass-full-5', 'pass-obligations', 'pass-lite')
WORKSPACE = 'docs/plans/demo'


def task(number):
    return 'T-%02d' % number


def decision(number):
    return 'D-%02d' % number


def obligation(number):
    return 'O-%02d' % number


class MultibyteLocaleTests(unittest.TestCase):
    def workspace(self, fixture, fixture_base=None):
        temporary = tempfile.TemporaryDirectory(prefix='tackle-multibyte-')
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name) / 'root'
        root.mkdir()
        base.materialize(root, fixture, fixture_base)
        return root

    def edit(self, root, relative, old, new):
        path = root / WORKSPACE / relative
        text = path.read_text(encoding='utf-8')
        self.assertEqual(text.count(old), 1, (relative, old))
        path.write_text(text.replace(old, new), encoding='utf-8')

    def run_in(self, number, root, awk, env):
        _, settings, removed = env
        with mock.patch.dict(os.environ):
            for name in removed:
                os.environ.pop(name, None)
            os.environ.update(settings)
            return base.run_row(number, root, awk)

    def expect(self, number, root, stdout, verdict, **keys):
        """Row ``number`` gives exactly ``stdout`` (bytes), no stderr and ``verdict`` in every env and variant.

        The exit is 0, except that a silent row 5 exits 1.
        """
        code = 1 if number == 5 and not stdout else 0
        for awk_name, awk in base.awk_variants():
            for env in ENVS:
                with self.subTest(awk=awk_name, env=env[0], **keys):
                    result, child = self.run_in(number, root, awk, env)
                    self.assertEqual((child.stdout, child.stderr, child.returncode, result),
                                     (stdout, b'', code, verdict))

    def test_a_consume_line_with_a_dash_after_the_name_is_malformed(self):
        root = self.workspace('pass-full')
        self.edit(root, 'tasks/%s.md' % task(2), '- **Consumes**: none',
                  '- **Consumes**:\n  - `demo.json` — unchanged mappings')
        self.expect(18, root, ('malformed consume: demo.json in %s\n' % task(2)).encode(), 'FAIL', row=18)

    def test_an_exists_citation_with_a_dash_stays_silent(self):
        root = self.workspace('pass-full')
        self.edit(root, 'tasks/%s.md' % task(2), '- **Consumes**: none',
                  '- **Consumes**:\n  - `demo.json` exists `plan.md:1 — "Plan"`')
        self.expect(18, root, b'', 'PASS', row=18)

    def test_a_scope_paren_after_a_multibyte_character_stays_in_the_path(self):
        root = self.workspace('pass-full')
        self.edit(root, 'task-board.md', '| Draft |', '| In progress |')
        self.edit(root, 'tasks/%s.md' % task(2), '- **Write scope**: `src/demo.txt`',
                  '- **Write scope**: `src/demo.txt`, notes·(draft)')
        self.expect(8, root, 'unresolved scope: notes·(draft)\n'.encode(), 'WARN', row=8)

    def test_obligation_ids_beside_multibyte_characters_are_cited(self):
        for shape, text in (('after', obligation(1) + '—rotation'), ('before', '—' + obligation(1))):
            root = self.workspace('pass-obligations')
            self.edit(root, 'history.md', '- Active obligations: ' + obligation(1), '- Active obligations: ' + text)
            self.expect(17, root, b'', 'PASS', row=17, shape=shape)

    def test_decision_ids_beside_multibyte_characters_are_cited(self):
        for shape, text in (('apostrophe', 'Applies %s’s rule.' % decision(1)), ('dash', 'Applies —%s.' % decision(1))):
            root = self.workspace('pass-full')
            self.edit(root, 'decisions.md', '**Decision**: demo.\n', '**Decision**: demo.\n**Owner**: %s\n' % task(1))
            self.edit(root, 'tasks/%s.md' % task(1), '## Purpose and scope\n', '## Purpose and scope\n\n%s\n' % text)
            self.expect(19, root, b'', 'PASS', row=19, shape=shape)

    def test_table_cells_cut_inside_a_multibyte_character_pass_every_row(self):
        for fixture in TABLE_FIXTURES:
            root = self.workspace(fixture)
            path = root / WORKSPACE / 'task-board.md'
            lines = path.read_text(encoding='utf-8').split('\n')
            start = next(index for index, line in enumerate(lines) if line.startswith('|'))
            end = start
            while end < len(lines) and lines[end].startswith('|'):
                end += 1
            extra = ['', '| Note | Detail |', '|---|---|'] + ['| %s—y | z |' % ('x' * length) for length in range(12)]
            for index in range(start, end):
                cells = lines[index].split('|')
                if len(cells) > 3 and cells[1].strip().startswith('T-'):
                    cells[2] = cells[2].rstrip() + '· '
                    lines[index] = '|'.join(cells)
            path.write_text('\n'.join(lines[:end] + extra + lines[end:]), encoding='utf-8')
            for number in ROWS:
                self.expect(number, root, b'', 'PASS', row=number, fixture=fixture)

    def test_invalid_bytes_leave_every_row_its_c_locale_result(self):
        for fixture in INVALID_FIXTURES:
            root = self.workspace(fixture)
            for path in sorted((root / WORKSPACE).rglob('*')):
                if not path.is_file():
                    continue
                lines = path.read_bytes().split(b'\n')
                path.write_bytes(b'\n'.join(
                    line if not line or line.startswith((b'Schema:', b'Gate:')) else line + b'\xff' for line in lines))
            for awk_name, awk in base.awk_variants():
                for number in ROWS:
                    wanted = self.run_in(number, root, awk, ENVS[1])[1]
                    for env in ENVS:
                        with self.subTest(awk=awk_name, env=env[0], fixture=fixture, row=number):
                            child = self.run_in(number, root, awk, env)[1]
                            self.assertEqual(child.stderr, b'')
                            self.assertEqual((child.returncode, child.stdout), (wanted.returncode, wanted.stdout))


if __name__ == '__main__':
    unittest.main()
