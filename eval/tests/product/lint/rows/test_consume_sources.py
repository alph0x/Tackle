"""Row 18 reads a consumed name's source in the template's form and leaves a closed brief's consume lines alone.

A source is ``exists`` or ``at`` followed by an anchored citation, with optional trailing text that starts with
a semicolon or a dash. A line that matches no form is ``malformed consume`` in an open brief and silent in a
closed one. Each case runs under every awk variant with ``LC_ALL=C``. Reuses test_lint_rows.py's fixtures
and row runner.
"""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import test_lint_rows as base

WORKSPACE = 'docs/plans/demo'
DASH = '—'
CITATION = '`plan.md:1 %s "Plan"`' % DASH
PINNED = '`plan.md@abc1234:1`'


def task(number):
    return 'T-%02d' % number


def sub_item(name, tail):
    return '  - `%s` %s' % (name, tail)


class ConsumeSourceTests(unittest.TestCase):
    def workspace(self):
        temporary = tempfile.TemporaryDirectory(prefix='tackle-consume-')
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name) / 'root'
        root.mkdir()
        base.materialize(root, 'pass-full')
        return root

    def consume(self, root, number, items):
        path = root / WORKSPACE / 'tasks' / ('%s.md' % task(number))
        text = path.read_text(encoding='utf-8')
        self.assertEqual(text.count('- **Consumes**: none'), 1)
        path.write_text(text.replace('- **Consumes**: none', '- **Consumes**:\n' + '\n'.join(items)), encoding='utf-8')

    def observe(self, root, **keys):
        """Row 18 under every variant: yield (subtest keys, stdout, stderr, exit, verdict)."""
        for awk_name, awk in base.awk_variants():
            with mock.patch.dict(os.environ, {'LC_ALL': 'C'}):
                verdict, child = base.run_row(18, root, awk)
            yield dict(awk=awk_name, **keys), child.stdout, child.stderr, child.returncode, verdict

    def silent(self, items, **keys):
        root = self.workspace()
        self.consume(root, 2, items)
        for subtest, stdout, stderr, code, verdict in self.observe(root, **keys):
            with self.subTest(**subtest):
                self.assertEqual((stdout, stderr, code, verdict), (b'', b'', 0, 'PASS'))

    def malformed(self, items, expected, number=2, **keys):
        root = self.workspace()
        self.consume(root, number, items)
        for subtest, stdout, stderr, code, verdict in self.observe(root, **keys):
            with self.subTest(**subtest):
                self.assertEqual((stdout, stderr, code, verdict), (expected.encode(), b'', 0, 'FAIL'))

    def test_the_template_at_form_is_a_citation_source(self):
        self.silent([sub_item('a.json', 'at %s; required revision, start check and pass condition' % CITATION)],
                    shape='template')
        self.silent([sub_item('a.json', 'at %s %s "Plan" %s sha256 as in Inputs.' % (PINNED, DASH, DASH))],
                    shape='pinned')

    def test_exists_accepts_the_same_trailing_text(self):
        self.silent([sub_item('a.json', 'exists %s; checked at claim' % CITATION)], shape='trailing')
        self.silent([sub_item('a.json', 'exists %s' % CITATION)], shape='bare')

    def test_near_misses_stay_malformed(self):
        wanted = 'malformed consume: a.json in %s\n' % task(2)
        shapes = {
            'no-citation': 'at somewhere',
            'junk-after': 'at %sjunk' % CITATION,
            'span-without-fragment': 'at `plan.md:1`',
            'unquoted-fragment': 'at `plan.md:1` %s Plan' % DASH,
            'unpinned-split': 'at `plan.md:1` %s "Plan"' % DASH,
            'keyword': 'atx %s' % CITATION,
            'text-after': 'at %s and more' % CITATION,
            'dash-after-name': '%s unchanged mappings' % DASH,
            'of': 'of the copy',
            'bare-dash': DASH,
        }
        for shape, tail in shapes.items():
            self.malformed([sub_item('a.json', tail)], wanted, shape=shape)

    def test_a_closed_brief_gets_no_malformed_consume(self):
        items = [sub_item('a.json', '%s unchanged mappings' % DASH), sub_item('b.json', 'of the copy')]
        root = self.workspace()
        self.consume(root, 1, items)
        for subtest, stdout, stderr, code, verdict in self.observe(root, brief='closed'):
            with self.subTest(**subtest):
                self.assertEqual((stdout, stderr, code, verdict), (b'', b'', 0, 'PASS'))
        self.malformed(items, 'malformed consume: a.json in %s\nmalformed consume: b.json in %s\n' % (task(2), task(2)),
                       brief='open')

    def test_a_comment_mark_inside_an_at_fragment_opens_no_comment(self):
        self.malformed([sub_item('a.json', 'at %s %s "x <!-- y"' % (PINNED, DASH)),
                        sub_item('b.json', '%s unchanged mappings' % DASH)],
                       'malformed consume: b.json in %s\n' % task(2))


if __name__ == '__main__':
    unittest.main()
