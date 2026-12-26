"""A plan view lists its declared sibling plans and links to their views; a plan without siblings shows nothing new.

The shipped script builds a local workspace beside a declared sibling under one temporary repository root. The
oracles read the page it writes: the index entry (name, Relation cell, progress from the sibling's board, a link
to the sibling's plan-view.html or a missing-view note), the box and the card links to the sibling's task, the escaping of a hostile Relation cell, the printed reports, the print rule that shows link targets as text, Spanish labels, the input
digests, and a workspace without siblings. Whether a browser follows the links, and how the PDF looks, is not
observed here.
"""
import html
import json
import re
import tempfile
import unittest

from plan_view_dom import cards, outside
from test_plan_siblings import AGENTS_HEAD, build, run, write_files

SPANISH_PLAN = ('# Plan — Migración\n\nEl plan describe los pasos de la migración. Cada tarea tiene una verificación. '
                'La configuración queda lista después de la revisión.\n\n'
                '| Criterion | Required behavior |\n|---|---|\n| `R0001` | uno |\n')
VIEW = '<!doctype html>\n<title>beta</title>\n'


def built(tmp, with_view=True, **options):
    """Build alpha beside beta; beta has a plan view unless asked otherwise. Return the page text."""
    alpha, beta_dir = build(tmp, **options)
    if with_view:
        write_files(beta_dir, {'plan-view.html': VIEW})
    result, out = run(tmp, alpha)
    assert result.returncode == 0, result.stdout + result.stderr
    return out.read_text(encoding='utf-8')


def related(page, label='Related plans'):
    """The entries of the index under the label: [(link or None, text)]; no label, no entries."""
    found = re.search(r'<p class="rail-label">%s</p><ul>(.*?)</ul>' % label, page, re.S)
    return [(dict(re.findall(r'(href)="([^"]*)"', body)).get('href'), html.unescape(' '.join(re.sub(r'<[^>]+>', ' ', body).split())))
            for body in re.findall(r'<li[^>]*>(.*?)</li>', found.group(1) if found else '', re.S)]


def inputs(page):
    found = re.search(r'<meta name="tackle-input-digest" content="([^"]*)">', page)
    return json.loads(html.unescape(found.group(1)))['inputs']


class SiblingBlockTests(unittest.TestCase):
    def test_the_index_lists_the_sibling_with_its_relation_progress_and_a_link_to_its_view(self):
        with tempfile.TemporaryDirectory() as tmp:
            page = built(tmp)
        self.assertEqual(related(page), [('../beta/plan-view.html', 'beta api split 1 of 3 tasks done')], 'one Complete row over three task rows on the sibling board')

    def test_siblings_keep_their_declaration_order(self):
        declared = ('## Sibling workspaces\n\n| Sibling | Path | Relation |\n|---|---|---|\n'
                    '| web | docs/plans/gamma | the web client |\n| api | docs/plans/beta | api split |\n')
        with tempfile.TemporaryDirectory() as tmp:
            page = built(tmp, agents=AGENTS_HEAD + declared)
        self.assertEqual([text.split()[0] for _, text in related(page)], ['gamma', 'beta'])

    def test_a_hostile_relation_cell_is_escaped(self):
        declared = ('## Sibling workspaces\n\n| Sibling | Path | Relation |\n|---|---|---|\n'
                    '| api | docs/plans/beta | <script>alert("x")</script> & \'q\' <img src=x onerror=y> |\n')
        with tempfile.TemporaryDirectory() as tmp:
            page = built(tmp, agents=AGENTS_HEAD + declared)
        self.assertNotIn('<script>alert', page)
        self.assertNotIn('<img src=x', page)
        self.assertIn('<script>alert("x")</script> & \'q\' <img src=x onerror=y>', related(page)[0][1])

    def test_a_sibling_without_a_view_gets_a_note_and_no_link(self):
        with tempfile.TemporaryDirectory() as tmp:
            page = built(tmp, with_view=False)
        self.assertEqual(related(page), [(None, 'beta api split No view yet 1 of 3 tasks done')])
        self.assertNotIn('../beta/', page, 'no broken link to a view that does not exist')
        self.assertEqual(outside(page), ['Ship the client · api · In progress'])
        self.assertIn(('Ship the client', None), cards(page)['T-0002']['needed'])

    def test_a_printed_report_names_no_sibling_and_no_link_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            page = built(tmp)
        reports = re.search(r'<div class="print-reports">(.*?)</div>\s*<script', page, re.S).group(1)
        self.assertNotIn('beta', reports)
        self.assertNotIn('href=', reports)

    def test_the_box_and_the_card_link_to_the_task_in_the_sibling_view(self):
        with tempfile.TemporaryDirectory() as tmp:
            page = built(tmp)
        target = '../beta/plan-view.html#task-T-0007'
        self.assertIn('<a class="node k-outside" href="%s" aria-label="Ship the client · api · In progress">' % target, page)
        self.assertEqual(cards(page)['T-0002']['needed'], [('First step', '#task-T-0001'), ('Ship the client', target)])

    def test_spanish_labels(self):
        with tempfile.TemporaryDirectory() as tmp:
            alpha, beta_dir = build(tmp)
            write_files(alpha, {'plan.md': SPANISH_PLAN})
            result, out = run(tmp, alpha)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            page = out.read_text(encoding='utf-8')
            self.assertIn('<html lang="es"', page)
            self.assertEqual(related(page, 'Planes relacionados'), [(None, 'beta api split Sin vista todavía 1 de 3 tareas hechas')])

    def test_the_sibling_board_and_its_view_presence_are_page_inputs(self):
        declared = ('## Sibling workspaces\n\n| Sibling | Path | Relation |\n|---|---|---|\n'
                    '| api | docs/plans/beta | api split |\n')
        with tempfile.TemporaryDirectory() as tmp:
            alpha, beta_dir = build(tmp, second_deps='T-0001', agents=AGENTS_HEAD + declared)
            result, out = run(tmp, alpha)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            record = inputs(out.read_text(encoding='utf-8'))
            self.assertIn('api:task-board.md', record, 'a declared sibling with no dependency still feeds the progress')
            self.assertEqual(record['api:plan-view.html'], 'absent')
            write_files(beta_dir, {'plan-view.html': VIEW})
            stale, _ = run(tmp, alpha, options=('--check',), output=out)
            self.assertEqual(stale.returncode, 1)
            self.assertIn('view stale: api:plan-view.html', stale.stdout)

    def test_a_workspace_without_siblings_shows_no_entry_and_records_no_sibling_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            page = built(tmp, second_deps='T-0001', agents=AGENTS_HEAD)
        self.assertEqual((related(page), outside(page)), ([], []))
        self.assertNotIn('Related plans', page)
        self.assertEqual([key for key in inputs(page) if key.startswith('api:')], [])


if __name__ == '__main__':
    unittest.main()
