"""Navigation, reports, titles, paths and freshness of the plan view, through the real command. All data is synthetic."""
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from plan_view_dom import cards

ROOT = Path(__file__).resolve().parents[4]
SCRIPT = ROOT / 'skills' / 'tackle' / 'scripts' / 'plan_view.py'
TEMPLATE = ROOT / 'skills' / 'tackle' / 'references' / 'plan-view.template.md'
# Joined here, so that no home folder is written in the suite.
HOMES = '/' + 'Users'
REPORT = 'reports/T-0001-report.md'


def index(page):
    """The index of the page: [(link or None, name, is this page)]."""
    rail = re.search(r'<nav class="rail".*?</nav>', page, re.S).group(0)
    return [((re.search(r' href="([^"]*)"', body) or [None, None])[1], re.search(r'<b>(.*?)</b>', body).group(1), bool(current))
            for current, body in re.findall(r'<li( class="current")?>(.*?)</li>', rail, re.S)]


def section(page, ident):
    return re.search(r'<section class="sec[^"]*" id="%s">.*?(?=<section class="sec|<nav class="pager|<footer)' % ident, page, re.S).group(0)


def part_box(page):
    """(link, name and state, share done) of each part of the process, from its box and its bar."""
    return [(link or None, name, round(float(done) / float(whole) * 100)) for link, name, whole, done in re.findall(
        r'<(?:a|g) class="node [^"]*"(?: href="([^"]*)")?(?: role="img")? aria-label="([^"]*)"><rect class="box"[^>]*/><rect class="bar-all"[^>]*width="([^"]*)"[^>]*/><rect class="bar-done"[^>]*width="([^"]*)"', page)]


class Reports(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        (self.root / '.git').mkdir()
        self.ws = self.workspace('demo', 'BroadcastKit SDK', [('T-0001', 'Complete', REPORT), ('T-0002', 'Ready to run', 'n/a')])
        self.write(self.ws, REPORT, '# Report\n\n## Result\n\nThe synthetic result works from %s/someone/out.log today.\n' % HOMES)
        self.write(self.ws, 'questions.md', '## Q-0001 · Choose a path · 🔴 open\n\nRecommendation: Take the short path\n')

    def workspace(self, name, title, tasks):
        ws = self.root / 'docs' / 'plans' / name
        for folder in ('briefs', 'view', 'reports'):
            (ws / folder).mkdir(parents=True)
        self.write(ws, 'view/summary.json', '{}')
        self.write(ws, 'view/export-summary.json', '{}')
        self.write(ws, 'plan.md', '# Plan — %s\n\nThe goal of this plan is to show the work that is recorded for the team.\n' % title)
        board = ('# Board\n\nSchema: tackle-workspace/5\n\n| Task | What | Brief | Depends on | Status | Verification |\n'
                 '|---|---|---|---|---|---|\n')
        for ident, status, check in tasks:
            board += '| %s | Synthetic %s | briefs/%s.md | - | %s | %s |\n' % (ident, ident, ident, status, check)
            self.write(ws, 'briefs/%s.md' % ident, '# %s\n' % ident)
        self.write(ws, 'task-board.md', board)
        return ws

    def write(self, ws, name, text):
        (ws / name).write_text(text, encoding='utf-8')

    def link_child(self):
        child = self.workspace('child-one', 'Synthetic child', [('T-0001', 'Ready to run', 'n/a')])
        self.write(self.ws, 'initiative.json', json.dumps(dict(children={'child-one': 'F-0001'})))
        self.write(child, 'initiative.json', json.dumps(dict(parent='demo', feature='F-0001')))
        return child

    def run_view(self, ws, *flags):
        return subprocess.run([sys.executable, '-B', str(SCRIPT), '--template', str(TEMPLATE), *flags, str(ws),
                               str(ws / 'plan-view.html')], capture_output=True, text=True)

    def build(self, ws, *flags):
        done = self.run_view(ws, *flags)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return (ws / 'plan-view.html').read_text(encoding='utf-8')

    def test_every_page_of_a_plan_has_the_same_index_and_both_ways_are_open(self):
        child = self.link_child()
        first = self.build(self.ws)
        self.assertEqual(index(first), [('#top', 'Overview', True), (None, 'Synthetic child', False)])
        child_page = self.build(child)
        self.assertEqual(index(child_page), [('../demo/plan-view.html', 'Overview', False), ('#top', 'Synthetic child', True)])
        self.assertIn('<div class="path"><a href="../demo/plan-view.html">BroadcastKit SDK</a><span class="slash" aria-hidden="true">/</span><b aria-current="page">Synthetic child</b></div>', child_page)
        self.assertIn('<a class="minimap" href="../demo/plan-view.html#graph">', child_page)
        self.assertEqual(index(self.build(self.ws)), [('#top', 'Overview', True), ('../child-one/plan-view.html', 'Synthetic child', False)])
        self.assertRegex(child_page, r'<p class="rail-plan">.*?<span>1 of 3 tasks done</span></p>')
        for page in (first, child_page):
            self.assertNotRegex(re.sub(r'<script.*?</script>|<style.*?</style>', '', page, flags=re.S), r'(?i)\b(parent|child|sibling) plans?\b')

    def test_a_link_from_a_part_reaches_the_task_whose_number_the_part_repeats(self):
        child = self.link_child()
        self.contract('child-one:T-0001', 'demo:T-0002')
        self.write(child, 'accepted-inputs.json', json.dumps([dict(task='demo:T-0001')]))
        self.build(self.ws)
        self.assertIn('href="../demo/plan-view.html#task-T-0001"', self.build(child))
        page = self.build(self.ws)
        self.assertEqual(re.findall(r'<article [^>]*id="task-([^"]*)"(?: data-alias="([^"]*)")?', page), [
            ('demo:T-0001', 'T-0001'), ('child-one:T-0001', ''), ('T-0002', 'demo:T-0002')])

    def test_invalid_initiative_file(self):
        for text in ('{', '[]', '{"children": ["child-one"]}', '{"parent": "../demo"}', '{"parent": 3}'):
            with self.subTest(text=text):
                self.write(self.ws, 'initiative.json', text)
                done = self.run_view(self.ws)
                self.assertEqual(done.returncode, 1)
                self.assertIn('refused: initiative.json is invalid', done.stdout)
                self.assertFalse((self.ws / 'plan-view.html').exists())

    def test_reports_titles_and_paths(self):
        page = self.build(self.ws)
        start = page.index('id="print-report-plan"')
        middle = page.index('id="print-report-progress"')
        end = page.index('id="print-report-both"')
        plan, progress, both = page[start:middle], page[middle:end], page[end:]
        for name, section, journeys in (('plan', plan, 0), ('progress', progress, 1), ('both', both, 1)):
            with self.subTest(case=name):
                self.assertIn('Take the short path', section)
                self.assertEqual(section.count('<h2>Journey</h2>'), journeys)
        self.assertNotIn(REPORT, page[start:])
        self.assertNotIn('T-0001 ·', page[start:])
        self.assertIn(REPORT, page[page.index('class="technical-fold"'):start])
        self.assertNotIn(HOMES + '/someone', page)
        self.assertIn('.hero,.report-head{--title-word:12}', page)

    def test_roadmap_button_is_on_screen_only(self):
        roadmap = self.root / 'docs' / 'roadmap-view'
        roadmap.mkdir()
        (roadmap / 'index.html').write_text('<div data-release="1.0" data-plans="demo"></div>', encoding='utf-8')
        page = self.build(self.ws)
        self.assertEqual(page.count('href="../../roadmap-view/index.html'), 1)
        self.assertLess(page.index('href="../../roadmap-view/index.html'), page.index('id="print-report-plan"'))

    def test_initiative_reads_bare_root_ids_and_accepts_a_map(self):
        child = self.link_child()
        self.write(child, 'plan-view.html', '')
        states = {'T-0001': 'Complete', 'T-0002': 'Ready to run', 'child-one:T-0001': 'Ready to run'}
        self.write(self.ws, 'view/summary.json', json.dumps(dict(now='Synthetic current line.', board_states=states)))
        page = self.build(self.ws, '--initiative', '--map', str(self.root / 'absent.json'), '--map-scope', 'all')
        self.assertIn('Synthetic current line.', page)
        self.assertNotIn('describes an earlier board', page)
        checked = self.run_view(self.ws, '--initiative', '--map', str(self.root / 'absent.json'), '--map-scope', 'all', '--check')
        self.assertEqual((checked.returncode, checked.stderr), (0, ''))
        self.assertIn('id="task-child-one:T-0001"', page)
        start = page.index('id="print-report-plan"')
        self.assertIn('href="../child-one/plan-view.html"', page[:start])
        self.assertNotIn('href="../child-one/plan-view.html"', page[start:])

    def test_check_follows_reports_and_initiative(self):
        self.build(self.ws)
        report = self.ws / REPORT
        for name, change in (('report changes', lambda: self.write(self.ws, REPORT, '## Result\n\nAnother result.\n')),
                             ('report disappears', report.unlink),
                             ('report appears', lambda: self.write(self.ws, REPORT, '## Result\n\nBack.\n')),
                             ('initiative appears', lambda: self.write(self.ws, 'initiative.json', '{}'))):
            with self.subTest(case=name):
                change()
                self.assertNotEqual(self.run_view(self.ws, '--check').returncode, 0)
                self.build(self.ws)
                self.assertEqual(self.run_view(self.ws, '--check').returncode, 0)

    def test_check_of_an_initiative_follows_its_roadmap_link(self):
        self.link_child()
        self.build(self.ws)
        roadmap = self.root / 'docs' / 'roadmap-view'
        roadmap.mkdir()
        (roadmap / 'index.html').write_text('<div data-release="1.0" data-plans="demo"></div>', encoding='utf-8')
        done = self.run_view(self.ws, '--check')
        self.assertEqual((done.returncode, 'roadmap link' in done.stdout), (1, True))
        self.build(self.ws)
        self.assertEqual(self.run_view(self.ws, '--check').returncode, 0)

    def contract(self, source, target):
        self.write(self.ws, 'initiative.json', json.dumps(dict(
            children={'child-one': 'F-0001'}, contracts=[{'from': source, 'to': target, 'receipt': 'r'}])))

    def test_a_plan_shows_one_box_for_a_part_and_joins_its_tasks_only_on_request(self):
        self.link_child()
        self.contract('child-one:T-0001', 'demo:T-0002')
        own = self.build(self.ws)
        self.assertEqual(part_box(own), [(None, 'Synthetic child · Ready to run', 0)])
        self.assertEqual(sorted(re.findall(r'data-go="task-([^"]*)"', own)), ['T-0002', 'demo:T-0001'])
        self.assertIn('  x_child_one_ --&gt; t_T_0002'.replace('&gt;', '>'), own)
        self.assertIn('<p class="cover-figure"><b>1</b><small> of 3 tasks</small></p>', own)
        self.assertEqual(self.run_view(self.ws, '--check').returncode, 0)
        joint = self.build(self.ws, '--initiative')
        self.assertEqual(part_box(joint), [])
        self.assertEqual(sorted(re.findall(r'data-go="task-([^"]*)"', joint)), ['T-0002', 'child-one:T-0001', 'demo:T-0001'])
        self.assertIn(('Synthetic T-0001', '#task-child-one:T-0001'), cards(joint)['T-0002']['needed'])
        self.contract('child-one:T-0001', 'demo:T-0001')
        self.assertNotEqual(self.run_view(self.ws, '--check').returncode, 0)

    def test_a_grouping_that_makes_a_cycle_keeps_the_joint_view(self):
        child = self.link_child()
        self.write(self.ws, 'initiative.json', json.dumps(dict(children={'child-one': 'F-0001'}, contracts=[
            {'from': 'demo:T-0001', 'to': 'child-one:T-0001'}, {'from': 'child-one:T-0001', 'to': 'demo:T-0002'}])))
        self.assertIn('data-go="task-child-one:T-0001"', self.build(self.ws, '--initiative'))
        grouped = self.build(self.ws)
        self.assertNotIn('data-go="task-child-one:', grouped)
        self.write(child, 'task-board.md', (child / 'task-board.md').read_text(encoding='utf-8')
                   + '| T-0003 | Synthetic | briefs/T-0001.md | - | Draft | n/a |\n')
        self.write(self.ws, 'initiative.json', json.dumps(dict(children={'child-one': 'F-0001'}, contracts=[
            {'from': 'demo:T-0002', 'to': 'child-one:T-0001'}, {'from': 'child-one:T-0003', 'to': 'demo:T-0002'}])))
        self.assertIn('data-go="task-child-one:T-0001"', self.build(self.ws))

    def test_a_part_shows_what_it_receives_and_delivers(self):
        child = self.link_child()
        self.contract('child-one:T-0001', 'demo:T-0002')
        self.write(child, 'accepted-inputs.json', json.dumps([dict(task='demo:T-0001')]))
        self.write(self.ws, 'plan-view.html', '')
        page = self.build(child)
        sides = [(name, re.findall(r'<li><a href="([^"]*)">(.*?)</a><p>(.*?)</p></li>', body)) for name, body in
                 re.findall(r'<section><h3>(.*?)</h3>(.*?)</section>', section(page, 'links'), re.S)]
        self.assertEqual(sides, [('Receives', [('../demo/plan-view.html#task-T-0001', 'Synthetic T-0001', 'BroadcastKit SDK · Complete')]),
                                 ('Delivers', [('../demo/plan-view.html#task-T-0002', 'Synthetic T-0002', 'BroadcastKit SDK · Ready to run')])])
        self.assertNotIn('id="graph"', page, 'one task has no process to draw')
        self.write(child, 'task-board.md', (child / 'task-board.md').read_text(encoding='utf-8')
                   + '| T-0002 | Second | briefs/T-0001.md | T-0001 | Draft | n/a |\n')
        page = self.build(child)
        self.assertIn('id="links"', page)
        self.assertIn('<svg class="process"', section(page, 'graph'))

    def test_contract_with_an_unknown_end_is_refused(self):
        self.link_child()
        for source, target in (('child-one:T-0009', 'demo:T-0002'), ('child-one:T-0001', 'absent:T-0001')):
            with self.subTest(source=source, target=target):
                self.contract(source, target)
                done = self.run_view(self.ws)
                self.assertEqual(done.returncode, 1)
                self.assertIn('refused: contract %s -> %s names an unknown task' % (source, target), done.stdout)
                self.assertFalse((self.ws / 'plan-view.html').exists())

    def test_questions_of_every_plan_are_listed_by_title(self):
        child = self.link_child()
        self.write(child, 'questions.md', '## Q-0001 · Same number · open\n\n## Q-0002 · Only here · open\n')
        page = self.build(self.ws)
        self.assertEqual(re.findall(r'<li><b>(.*?)</b>', section(page, 'waiting')), ['Choose a path', 'Same number', 'Only here'])
        self.assertIn('<div class="cover-you"><p>You</p><b>Choose a path</b></div>', page)

    def test_costs_show_only_when_recorded(self):
        self.write(self.ws, 'resource-usage.md',
                   '| Run ID | Event | Task | Role | Time |\n|---|---|---|---|---|\n'
                   '| run-0001 | start | T-0001 | executor | 2026-01-01T10:00:00Z |\n'
                   '| run-0001 | finish | T-0001 | executor | 2026-01-01T11:00:00Z |\n')
        page = self.build(self.ws)
        self.assertNotRegex(re.sub(r'<style.*?</style>|<script.*?</script>|<[^>]*>', ' ', page, flags=re.S), r'(?i)\bcosts?\b')
        self.write(self.ws, 'usage.telemetry.jsonl', json.dumps(dict(
            scope='role', run_id='run-0001', metrics=dict(cost=2.5, currency='USD', cost_basis='billed'))) + '\nbroken\n')
        page = self.build(self.ws)
        self.assertIn('<dl class="cost-figures"><div><dt>Role cost</dt><dd><b>2.5 USD</b><span>total · basis: billed</span></dd></div>'
                      '<div><dt>Incomplete record</dt><dd><b>1 unreadable line was skipped</b></dd></div></dl>', page)
        self.assertEqual(page.count('<h2>Cost</h2><ul><li>Role cost · 2.5 USD · total · basis: billed</li>'
                                    '<li>Incomplete record · 1 unreadable line was skipped</li></ul>'), 2)

    def test_closing_markup_is_not_read_as_a_path(self):
        self.write(self.ws, 'view/summary.json', json.dumps(dict(now='A </b> mark.')))
        self.assertIn('A &lt;/b&gt; mark.', self.build(self.ws))

    def test_open_sessions_of_a_part(self):
        child = self.link_child()
        self.write(child, 'resource-usage.md', '| Run ID | Event | Task | Role | Time |\n|---|---|---|---|---|\n'
                   '| run-0001 | start | T-0001 | executor | 2026-01-01T10:00:00Z |\n'
                   '| run-0002 | start | PLAN | coordinator | 2026-01-01T11:00:00Z |\n')
        page = self.build(self.ws)
        live = re.findall(r'<article [^>]*id="task-([^"]*)"[^>]*><h3>[^<]*</h3><p class="task-state"><i [^>]*></i>[^<]*Open session</p>', page)
        self.assertEqual(live, ['child-one:T-0001'])
        self.assertIn('<li>Synthetic T-0001 · Doing the work</li><li>The plan · Coordinating the work</li>', page)

    def test_parts_without_a_board_are_boxes(self):
        child = self.link_child()
        self.write(child, 'plan.md', '# Plan — Synthetic child\n\nGate: Lite\n')
        (child / 'task-board.md').unlink()
        old = self.workspace('child-old', 'Synthetic old child', [('T-0001', 'Ready to run', 'n/a')])
        self.write(old, 'task-board.md', (old / 'task-board.md').read_text(encoding='utf-8').replace(
            'Schema: tackle-workspace/5\n\n', ''))
        self.write(self.ws, 'initiative.json', json.dumps(dict(
            children={'child-one': 'F-0001', 'child-old': 'F-0001', 'child-two': 'F-0001'},
            contracts=[{'from': 'child-one:T-0001', 'to': 'demo:T-0002', 'receipt': 'r'}])))
        done = self.run_view(self.ws)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        for note in ('note: child-one has no board to show', 'note: child-old has no board to show',
                     'note: the folder of child-two was not found'):
            with self.subTest(note=note):
                self.assertIn(note, done.stderr)
        page = (self.ws / 'plan-view.html').read_text(encoding='utf-8')
        self.assertEqual([name for _, name, _ in index(page)][1:], ['Synthetic child', 'Synthetic old child', 'child-two'])
        notes = re.findall(r'<li><span class="plain"><span><b>.*?</b><small>(.*?)</small>', page)
        self.assertEqual(len(notes), 3, 'each part without a board says why it has no progress')
        self.assertNotIn('id="task-child-old:', page)
        self.assertIn('x_child_one_ --> t_T_0002', page)
        self.assertEqual(self.run_view(self.ws, '--check').returncode, 0)
        (self.root / 'docs' / 'plans' / 'child-two').mkdir()
        self.assertNotEqual(self.run_view(self.ws, '--check').returncode, 0)
        refused = self.run_view(self.ws, '--initiative')
        self.assertEqual(refused.returncode, 1)
        self.assertIn('refused: sibling child-one has no tackle-workspace/5', refused.stdout)

    def test_invalid_file_of_another_folder_is_ignored(self):
        child = self.link_child()
        valid = (child / 'initiative.json').read_text(encoding='utf-8')
        for name, page_of, broken, folder in (('child', self.ws, child, 'child-one'), ('parent', child, self.ws, 'demo')):
            with self.subTest(case=name):
                self.write(child, 'initiative.json', valid)
                self.write(broken, 'initiative.json', '{')
                for flags in ((), ('--check',)):
                    done = self.run_view(page_of, *flags)
                    self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                    self.assertEqual(done.stderr.count('note: ignored the invalid initiative.json of %s' % folder), 1)
                    self.assertNotIn('Traceback', done.stderr)

    def test_check_follows_the_parent_file(self):
        child = self.link_child()
        self.build(child)
        self.write(self.ws, 'initiative.json', json.dumps(dict(children={'child-one': 'F-0001'}, contracts=[])))
        done = self.run_view(child, '--check')
        self.assertEqual(done.returncode, 1)
        self.assertIn('demo:initiative.json', done.stdout)

    def test_task_blocked_by_a_dotted_sibling_is_not_recommended(self):
        self.workspace('plan-1.2.0-api', 'Synthetic api', [('T-0005', 'Ready to run', 'n/a')])
        self.write(self.ws, 'AGENTS.md', '## Sibling workspaces\n\n| Sibling | Path | Relation |\n|---|---|---|\n'
                   '| plan-1.2.0-api | docs/plans/plan-1.2.0-api | api |\n')
        board = (self.ws / 'task-board.md').read_text(encoding='utf-8').replace(
            'briefs/T-0001.md | - | Complete', 'briefs/T-0001.md | T-0005 [plan-1.2.0-api] | Ready to run')
        self.write(self.ws, 'task-board.md', board)
        (self.ws / 'questions.md').unlink()
        page = self.build(self.ws)
        self.assertIn('<h2>Recommendation</h2><p>Synthetic T-0002</p>', page)
        self.assertNotIn('<h2>Recommendation</h2><p>Synthetic T-0001</p>', page)

    def test_a_report_with_references_leaves_no_line_on_its_card(self):
        card = lambda: re.search(r'<article class="task[^"]*" id="task-T-0001".*?</article>', self.build(self.ws), re.S).group(0)
        self.assertNotIn('class="task-line"', card())
        self.write(self.ws, REPORT, '## Result\n\nThe tool works.\n')
        self.assertIn('<p class="task-line">The tool works.</p>', card())
        self.write(self.ws, REPORT, '## Result\n\nThe tool works after 3 h.\n')
        self.assertNotIn('class="task-line"', card())
        self.write(self.ws, 'view/summary.json', json.dumps(dict(tasks={'T-0001': 'It adds the export.'})))
        self.assertIn('<p class="task-line">It adds the export.</p>', card())

    def test_no_absolute_path_reaches_the_page_or_its_digests(self):
        board = (self.ws / 'task-board.md').read_text(encoding='utf-8')
        board = board.replace('briefs/T-0001.md', str(self.ws / 'briefs' / 'T-0001.md'))
        board = board.replace(REPORT, HOMES + '/someone/check.log')
        self.write(self.ws, 'task-board.md', board)
        page = self.build(self.ws)
        self.assertIn('tackle-input-digest', page)
        self.assertNotIn(str(self.root), page)
        self.assertNotIn(HOMES + '/someone', page)
        self.assertEqual(self.run_view(self.ws, '--check').returncode, 0)


if __name__ == '__main__':
    unittest.main()
