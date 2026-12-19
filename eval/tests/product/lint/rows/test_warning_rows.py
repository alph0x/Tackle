"""Rows 20 and 21 warn, never fail: an over-budget newest State snapshot and a session temporary path.

Row 20 counts the non-blank lines of the newest `### State snapshot` block of history.md. Row 21 flags a
history.md or reports line, outside fences and comments, that cites a path under /tmp/ or /private/tmp/.
Each case runs under every awk variant the host offers and compares stdout byte for byte. Reuses
test_lint_rows.py's fixtures and row runner.
"""
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import test_lint_rows as base

SCRIPT = base.INSTALL / 'scripts/lint.py'
LOCALE = {'LC_ALL': 'en_US.UTF-8', 'LANG': 'en_US.UTF-8'}
FENCE = '`' * 3
KEYED = ['Phase: building', 'Next: review', 'Owner: nobody', 'Gate: Full', 'Wave: one', 'Open: none']


def bullets(count):
    return ['- event number %d' % number for number in range(1, count + 1)]


def over(line, count):
    return 'snapshot block over budget: history.md:%d (%d lines > 12)\n' % (line, count)


def tmp_line(name, line):
    return 'session tmp path: %s:%d\n' % (name, line)


class WarningRowTests(unittest.TestCase):
    def workspace(self, fixture='pass-full', fixture_base=None):
        temporary = tempfile.TemporaryDirectory(prefix='tackle-warning-rows-')
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name) / 'root'
        root.mkdir()
        base.materialize(root, fixture, fixture_base)
        return root

    def history(self, root, lines):
        """Append lines to history.md; return the 1-based number of the first appended line."""
        path = root / 'docs/plans/demo/history.md'
        text = path.read_bytes()
        if not text.endswith(b'\n'):
            text += b'\n'
        first = text.count(b'\n') + 1
        path.write_bytes(text + '\n'.join(lines).encode('utf-8') + b'\n')
        return first

    def report(self, root, name, lines):
        path = root / 'docs/plans/demo/reports' / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(b'\n'.join(line if isinstance(line, bytes) else line.encode('utf-8') for line in lines) + b'\n')

    def observe(self, number, root, expected, env=None, awk_matrix=True):
        """Run the row under each awk variant; require the same stdout, empty stderr and a WARN or PASS verdict."""
        for awk_name, awk in (base.awk_variants() if awk_matrix else base.awk_variants()[:1]):
            with self.subTest(awk=awk_name, row=number), mock.patch.dict(os.environ, env or {}):
                verdict, child = base.run_row(number, root, awk)
                self.assertEqual(child.stderr, b'')
                self.assertEqual(child.returncode, 0)
                self.assertEqual(child.stdout.decode('latin-1'), expected)
                self.assertEqual(verdict, 'WARN' if expected else 'PASS')

    def snapshot_case(self, lines, expected_count, heading='### State snapshot (demo)'):
        root = self.workspace()
        first = self.history(root, ['', heading, *lines]) + 1
        self.observe(20, root, over(first, expected_count) if expected_count else '')

    def test_short_snapshot_is_silent(self):
        self.snapshot_case(KEYED, 0)

    def test_long_snapshot_warns_with_its_line_count(self):
        self.snapshot_case(KEYED + bullets(13), 19)

    def test_the_budget_counts_non_blank_lines_and_breaks_at_thirteen(self):
        for count, expected in ((12, 0), (13, 13)):
            body = []
            for line in bullets(count):
                body += [line, '']
            with self.subTest(count=count):
                self.snapshot_case(body, expected)

    def test_only_the_newest_snapshot_counts(self):
        root = self.workspace()
        self.history(root, ['', '### State snapshot (old)', *bullets(13), '', '### State snapshot (new)', *KEYED])
        self.observe(20, root, '')

    def test_a_negative_row_that_counts_every_snapshot_fails_the_older_snapshot_case(self):
        source = base.ROW_SOURCE.read_bytes()
        mutant = source.replace(b'cnt=0;', b'', 1)
        self.assertNotEqual(mutant, source)
        root = self.workspace()
        self.history(root, ['', '### State snapshot (old)', *bullets(13), '', '### State snapshot (new)', *KEYED])
        child = base.run_lint_row(root, 20, slug=base.SLUG, source=mutant)
        self.assertIn(b'snapshot block over budget', child.stdout)

    def test_fenced_and_commented_headings_do_not_restart_the_block(self):
        root = self.workspace()
        first = self.history(root, ['', '### State snapshot (real)', *bullets(8), FENCE, '### State snapshot (x)', FENCE,
                                    '<!--', '### State snapshot (y)', '-->']) + 1
        self.observe(20, root, over(first, 14))

    def test_the_block_ends_at_a_second_or_third_level_heading(self):
        for heading in ('## 2026-01-02 · session 3 · x', '### Notes'):
            with self.subTest(heading=heading):
                root = self.workspace()
                self.history(root, ['', '### State snapshot (demo)', *KEYED, '', heading, *bullets(15)])
                self.observe(20, root, '')

    def test_no_history_or_no_snapshot_is_silent(self):
        root = self.workspace()
        self.observe(20, root, '')
        (root / 'docs/plans/demo/history.md').unlink()
        self.observe(20, root, '')

    def test_a_report_citing_a_session_tmp_path_warns(self):
        root = self.workspace()
        name = '{}-{:04d}-report.md'.format('T', 1)
        self.report(root, name, ['Evidence', 'See `/private/tmp/run-1/out.txt` for the output.'])
        self.observe(21, root, tmp_line('reports/' + name, 2))

    def test_history_prints_before_reports(self):
        root = self.workspace()
        first = self.history(root, ['/tmp/a.txt'])
        self.report(root, '{}-{:04d}-report.md'.format('T', 1), ['/tmp/b.txt'])
        self.observe(21, root, tmp_line('history.md', first) + tmp_line('reports/{}-{:04d}-report.md'.format('T', 1), 1))

    def test_every_delimiter_that_begins_a_path_qualifies(self):
        quote, double = chr(39), chr(34)
        lines = [quote + '/tmp/a' + quote, double + '/tmp/b' + double, '(/tmp/c)', 'out=/tmp/d', '\t/tmp/e', 'x /tmp/f']
        root = self.workspace()
        self.report(root, 'delimiters.md', lines)
        self.observe(21, root, ''.join(tmp_line('reports/delimiters.md', n) for n in range(1, 7)))

    def test_a_later_occurrence_on_the_line_can_qualify(self):
        root = self.workspace()
        self.report(root, 'mixed.md', ['foo/tmp/a and /tmp/b'])
        self.observe(21, root, tmp_line('reports/mixed.md', 1))

    def test_two_qualifying_paths_print_one_line(self):
        root = self.workspace()
        self.report(root, 'double.md', ['`/tmp/a` and `/private/tmp/b`'])
        self.observe(21, root, tmp_line('reports/double.md', 1))

    def test_fenced_and_commented_paths_are_silent(self):
        root = self.workspace()
        self.report(root, 'quiet.md', [FENCE, '/tmp/x', FENCE, '<!--', '`/tmp/y`', '-->', 'one line <!-- `/tmp/z` -->'])
        self.observe(21, root, '')

    def test_a_comment_hides_fence_lines_and_a_fence_hides_comment_marks(self):
        root = self.workspace()
        self.report(root, 'nested.md', ['<!--', FENCE, '-->', '`/tmp/x`', FENCE, '<!--', '`/tmp/y`', FENCE])
        self.observe(21, root, tmp_line('reports/nested.md', 4))

    def test_persistent_temporary_directories_are_silent(self):
        root = self.workspace()
        self.report(root, 'persistent.md', ['`/private/var/tmp/x` and `/var/tmp/y`', 'at /var/folders/ab/T/y'])
        self.observe(21, root, '')

    def test_words_that_are_not_paths_are_silent(self):
        root = self.workspace()
        self.report(root, 'words.md', ['stored in tmp/ folder', 'see foo/tmp/bar', 'and ../tmp/x'])
        self.observe(21, root, '')

    def test_verification_records_are_not_scanned(self):
        root = self.workspace()
        note = root / 'docs/plans/demo/verification-records/{}-{:02d}/note.md'.format('T', 1)
        note.parent.mkdir(parents=True)
        note.write_text('`/tmp/x`\n')
        self.observe(21, root, '')

    def test_reports_print_in_byte_order_in_any_locale(self):
        root = self.workspace()
        capital = '{}-{:02d}-report.md'.format('T', 1)
        self.report(root, capital, ['`/tmp/x`'])
        self.report(root, 'a.md', ['`/tmp/x`'])
        expected = tmp_line('reports/' + capital, 1) + tmp_line('reports/a.md', 1)
        self.observe(21, root, expected)
        self.observe(21, root, expected, env=LOCALE)

    def test_a_warning_alone_exits_three_and_leaves_the_row_not_silent(self):
        clean = self.run_all(self.workspace())
        self.assertEqual(clean.stdout.decode().splitlines()[-1], 'lint: 21/21 rows silent')
        for number, mutate in ((20, lambda root: self.history(root, ['', '### State snapshot (demo)', *KEYED, *bullets(13)])),
                               (21, lambda root: self.report(root, 'tmp.md', ['`/tmp/x.txt`']))):
            with self.subTest(row=number):
                root = self.workspace()
                mutate(root)
                ran = self.run_all(root)
                self.assertEqual((ran.returncode, ran.stderr), (3, b''))
                text = ran.stdout.decode()
                self.assertRegex(text, r'row %d\n(snapshot block|session tmp path)' % number)
                self.assertTrue(text.endswith('lint: row %d WARN\nlint: 20/21 rows silent\n' % number), text)

    def run_all(self, root):
        return subprocess.run([sys.executable, '-I', '-B', str(SCRIPT), base.SLUG], cwd=root, capture_output=True, timeout=120)

    def test_lite_and_older_schema_workspaces_get_the_same_warnings(self):
        for fixture, fixture_base in (('pass-lite', None), ('pass-full', None), ('pass-full-5', None), ('refuse-4', 'pass-full')):
            root = self.workspace(fixture, fixture_base)
            first = self.history(root, ['', '### State snapshot (demo)', *KEYED, *bullets(13)]) + 1
            self.report(root, 'tmp.md', ['`/tmp/x.txt`'])
            with self.subTest(fixture=fixture):
                self.observe(20, root, over(first, 19))
                self.observe(21, root, tmp_line('reports/tmp.md', 1))
                for number in (20, 21):
                    self.assertNotIn(b'migrate first', base.run_row(number, root, None)[1].stdout)

    def test_non_utf8_bytes_and_locales_do_not_change_the_output(self):
        root = self.workspace()
        path = root / 'docs/plans/demo/history.md'
        text = path.read_bytes()
        text += b'\n' if not text.endswith(b'\n') else b''
        first = text.count(b'\n') + 1
        lines = [b'/tmp/h \xff', b'', b'### State snapshot (demo)', *[line.encode() for line in KEYED], b'- bad \xff byte'] + [
            line.encode() for line in bullets(7)]
        path.write_bytes(text + b'\n'.join(lines) + b'\n')
        self.report(root, 'bytes.md', [b'see `/tmp/r` \xff'])
        row21 = tmp_line('history.md', first) + tmp_line('reports/bytes.md', 1)
        for env in ({}, {'LC_ALL': 'C'}, LOCALE):
            with self.subTest(env=sorted(env)):
                self.observe(20, root, over(first + 2, 14), env=env)
                self.observe(21, root, row21, env=env)


if __name__ == '__main__':
    unittest.main()
