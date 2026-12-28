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
from test_plan_siblings import AGENTS_HEAD, BETA_BOARD, BRIEF, PLAN, build, run, write_files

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


class UndrawnAgreementTests(unittest.TestCase):
    """A plan with parts beta (with a board), bare (a folder without one) and gone (no folder)."""

    def delivery(self, tmp, contracts, second_deps='T-0001', agents=AGENTS_HEAD, plan=None, ws='alpha', part_files=None, **board):
        alpha, beta = build(tmp, second_deps=second_deps, agents=agents, **board)
        (alpha.parent / 'bare').mkdir(exist_ok=True)
        if plan:
            write_files(alpha, {'plan.md': plan})
        write_files(beta, dict({'initiative.json': '{"parent": "alpha"}', 'view/summary.json': '{}', 'view/export-summary.json': '{}',
                                'plan.md': '# Plan — beta\n'}, **part_files or {}))
        write_files(alpha, {'initiative.json': json.dumps(dict(
            children=dict(beta=1, bare=2, gone=3), contracts=[{'from': source, 'to': target} for source, target in contracts]))})
        return run(tmp, alpha.parent / ws)

    def page(self, contracts, **options):
        with tempfile.TemporaryDirectory() as tmp:
            result, out = self.delivery(tmp, contracts, **options)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            return out.read_text(encoding='utf-8')

    def notes(self, page):
        return [html.unescape(text) for text in re.findall(r'<p class="note" role="note">(.*?)</p>', page)]

    def drawing(self, page):
        """The boxes and arrows of the process and its Mermaid text."""
        found = re.findall(r'<svg class="process".*?</svg>|<pre[^>]*id="mermaid-0"[^>]*>.*?</pre>|<script type="text/plain"[^>]*id="mermaid-0"[^>]*>.*?</script>', page, re.S)
        self.assertTrue(found)
        return found

    def assert_only_text(self, contract, expected, **options):
        before, after = self.page([], **options), self.page([contract], **options)
        self.assertEqual(self.notes(before), [])
        self.assertEqual(self.notes(after), [expected])
        self.assertEqual(self.drawing(after), self.drawing(before))
        return before, after

    def test_a_handoff_to_a_part_without_a_board_is_text(self):
        self.assert_only_text(('alpha:T-0001', 'bare:T-0005'),
                              'Agreement with a part that has no board, from “First step” (siblings) to T-0005 (bare). bare: no board to show.')

    def test_a_handoff_between_two_parts_without_boards_is_text(self):
        self.assert_only_text(('bare:T-0001', 'gone:T-0002'),
                              'Agreement with a part that has no board, from T-0001 (bare) to T-0002 (gone). bare: no board to show; gone: folder not found.')

    def test_a_handoff_from_a_part_without_a_board_is_text_and_the_task_still_waits(self):
        before, after = self.page([]), self.page([('bare:T-0005', 'alpha:T-0002')])
        self.assertEqual(self.notes(after), ['Agreement with a part that has no board, from T-0005 (bare) to “Second step” (siblings). bare: no board to show.'])
        boxes = lambda page: re.findall(r'class="node [^"]*"[^>]*aria-label="([^"]*)"', page)
        self.assertEqual(sorted(boxes(after)), sorted(boxes(before)))
        reports = lambda page: re.search(r'<div class="print-reports">(.*?)</div>\s*<script', page, re.S).group(1)
        self.assertIn('<p>Second step</p>', reports(before))
        self.assertNotIn('<p>Second step</p>', reports(after))
        self.assertIn(('T-0005', None), cards(after)['T-0002']['needed'])

    def test_a_process_with_one_box_per_task_gets_no_box_from_the_agreement(self):
        # These two make the parts need each other, so the process draws every task.
        crossed = [('beta:T-0007', 'alpha:T-0001'), ('alpha:T-0002', 'beta:T-0009')]
        before, after = self.page(crossed), self.page(crossed + [('bare:T-0005', 'alpha:T-0002')])
        self.assertEqual(self.notes(after), ['Agreement with a part that has no board, from T-0005 (bare) to “Second step” (siblings). bare: no board to show.'])
        self.assertEqual(self.drawing(after), self.drawing(before))

    def test_the_page_of_a_part_that_delivers_says_only_its_own_agreements(self):
        page = self.page([('beta:T-0007', 'bare:T-0005'), ('alpha:T-0001', 'gone:T-0009')], ws='beta')
        self.assertEqual(self.notes(page), ['Agreement with a part that has no board, from “Ship the client” (beta) to T-0005 (bare). bare: no board to show.'])

    def test_the_page_of_a_part_that_receives_says_its_agreement(self):
        page = self.page([('bare:T-0005', 'beta:T-0007'), ('bare:T-0001', 'gone:T-0002')], ws='beta')
        self.assertEqual(self.notes(page), ['Agreement with a part that has no board, from T-0005 (bare) to “Ship the client” (beta). bare: no board to show.'])

    def test_a_task_named_like_its_part_is_named_once(self):
        page = self.page([('alpha:T-0001', 'bare:T-0005')], plan=PLAN.replace('— siblings', '— First step'))
        self.assertIn(' from “First step” to T-0005 (bare). ', self.notes(page)[0])

    def test_a_row_that_names_the_part_differently_lists_the_wait_once(self):
        declared = AGENTS_HEAD + ('## Sibling workspaces\n\n| Sibling | Path | Relation |\n|---|---|---|\n'
                                  '| g2 | docs/plans/bare | split |\n')
        options = dict(part_files={'AGENTS.md': declared},
                       beta=BETA_BOARD.replace('| none | In progress |', '| T-0005 [g2] | In progress |'))
        before, after = self.page([], **options), self.page([('bare:T-0005', 'beta:T-0007')], **options)
        self.assertEqual(self.drawing(after), self.drawing(before))
        # Crossed agreements make the page detail every task, with what each one needs.
        crossed = [('beta:T-0007', 'alpha:T-0001'), ('alpha:T-0002', 'beta:T-0009'), ('bare:T-0005', 'beta:T-0007')]
        self.assertEqual(cards(self.page(crossed, **options))['T-0007']['needed'].count(('T-0005', None)), 1)

    def test_the_text_of_a_spanish_page(self):
        page = self.page([('alpha:T-0001', 'bare:T-0005')], plan=SPANISH_PLAN)
        self.assertEqual(self.notes(page), ['Acuerdo con una parte sin tablero, de “First step” (Migración) a T-0005 (bare). bare: sin tablero que mostrar.'])

    def test_a_wait_declared_by_the_row_keeps_its_one_box_and_adds_the_text(self):
        agents = AGENTS_HEAD + ('## Sibling workspaces\n\n| Sibling | Path | Relation |\n|---|---|---|\n'
                                '| api | docs/plans/bare | api split |\n')
        options = dict(agents=agents, second_deps='T-0001, T-0005 [api]')
        _, after = self.assert_only_text(('api:T-0005', 'alpha:T-0002'),
                                         'Agreement with a part that has no board, from T-0005 (api) to “Second step” (siblings). api: no board to show.', **options)
        self.assertEqual(self.drawing(after)[0].count('aria-label="api'), 1)

    def test_a_wait_of_the_row_on_another_task_of_that_part_does_not_hide_the_agreement(self):
        agents = AGENTS_HEAD + ('## Sibling workspaces\n\n| Sibling | Path | Relation |\n|---|---|---|\n'
                                '| api | docs/plans/bare | api split |\n')
        page = self.page([('bare:T-0005', 'alpha:T-0002')], agents=agents, second_deps='T-0001, T-0009 [api]')
        needed = cards(page)['T-0002']['needed']
        self.assertIn(('T-0009', None), needed)
        self.assertIn(('T-0005', None), needed)

    def test_a_sibling_row_named_like_a_part_keeps_its_box_beside_the_agreement(self):
        # The part beta calls another plan by the name of the part bare.
        declared = AGENTS_HEAD + ('## Sibling workspaces\n\n| Sibling | Path | Relation |\n|---|---|---|\n'
                                  '| bare | docs/plans/delta | another plan |\n')
        options = dict(part_files={'AGENTS.md': declared, '../delta/task-board.md': BETA_BOARD},
                       beta=BETA_BOARD.replace('| none | In progress |', '| T-0007 [bare] | In progress |'))
        # Crossed agreements make the page detail every task.
        crossed = [('beta:T-0007', 'alpha:T-0001'), ('alpha:T-0002', 'beta:T-0009')]
        before, after = self.page(crossed, **options), self.page(crossed + [('bare:T-0007', 'beta:T-0007')], **options)
        self.assertIn('aria-label="Ship the client · bare · In progress"', self.drawing(before)[0])
        self.assertEqual(self.drawing(after), self.drawing(before))

    def test_a_task_title_is_named_without_its_backticks(self):
        page = self.page([('beta:T-0007', 'bare:T-0005')], beta=BETA_BOARD.replace('Ship the client', 'Ship the `client`'))
        self.assertIn(' from “Ship the client” (beta) to ', self.notes(page)[0])

    def test_an_end_that_a_readable_board_does_not_have_is_refused_beside_a_missing_board(self):
        for contract in (('alpha:T-0099', 'bare:T-0001'), ('bare:T-0001', 'beta:T-0099')):
            with self.subTest(contract=contract), tempfile.TemporaryDirectory() as tmp:
                result, _ = self.delivery(tmp, [contract])
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn('refused: contract %s -> %s names an unknown task' % contract, result.stdout)


if __name__ == '__main__':
    unittest.main()
