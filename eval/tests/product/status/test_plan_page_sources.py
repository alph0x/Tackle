"""Where each recorded fact and each curated word lands on the plan view page.

The shipped command builds small workspaces, and each case follows one source to its place: summary fields, board rows,
decision and requirement records, a Focused plan, the parts of a plan and the map. All data is synthetic.
"""
import html
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from plan_view_dom import cards
from test_plan_view import TEMPLATE, decision_id, island_of, req_id, task_id

SCRIPT = Path(__file__).resolve().parents[4] / 'skills' / 'tackle' / 'scripts' / 'plan_view.py'
ONE, TWO, THREE = task_id(1), task_id(2), task_id(3)
NOW = '2026-10-01'
MAP = {'schema': 'tackle-map/1', 'project': 'Demo', 'summary': 'Two parts.', 'verified_at': {'revision': 'v1'}, 'groups': [{'id': 'core', 'title': 'Core'}],
       'components': [{'id': 'store', 'group': 'core', 'title': 'Store', 'text': 'Keeps.', 'sources': ['plan.md']}, {'id': 'view', 'group': 'core', 'title': 'View', 'text': 'Shows.', 'sources': []}],
       'relations': [['view', 'store']]}


def plain(fragment):
    return ' '.join(html.unescape(re.sub(r'<[^>]+>', ' ', fragment)).split())


def section(page, ident):
    found = re.search(r'<section class="sec[^"]*" id="%s">.*?(?=\n<section class="sec|\n<nav class="pager|\n<footer|\n\n)' % ident, page, re.S)
    return found.group(0) if found else ''


def index_here(page):
    return re.findall(r'<a href="#([^"]*)">(.*?)</a>', re.search(r'<div class="rail-here">.*?</div>', page).group(0))


class Workspaces(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        (self.root / '.git').mkdir()

    def plan(self, name, rows, title='Demo plan', summary=None, export=None, **files):
        """A Full plan: rows are (id, title, needs, state)."""
        ws = self.root / 'docs' / 'plans' / name
        board = '# Board\n\nSchema: tackle-workspace/5\n\n| Task | What | Brief | Depends on | Status | Verification |\n|---|---|---|---|---|---|\n' + ''.join(
            '| %s | %s | briefs/%s.md | %s | %s | %s |\n' % (ident, what, ident, needs or '-', state, 'checked' if state == 'Complete' else '') for ident, what, needs, state in rows)
        written = {'plan.md': '# Plan — %s\n\nThe plan says what ships.\n' % title, 'task-board.md': board, 'view/summary.json': json.dumps(summary or {}),
                   'view/export-summary.json': json.dumps(export or {}), **{'briefs/%s.md' % row[0]: '# Brief\n' for row in rows}, **files}
        for path, text in written.items():
            (ws / path).parent.mkdir(parents=True, exist_ok=True)
            (ws / path).write_text(text, encoding='utf-8')
        return ws

    def build(self, ws, *flags):
        done = subprocess.run([sys.executable, '-I', '-B', str(SCRIPT), '--template', str(TEMPLATE), *flags, str(ws), str(ws / 'plan-view.html')], capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return (ws / 'plan-view.html').read_text(encoding='utf-8')


class OnePlan(Workspaces):
    ROWS = [(ONE, 'First', '', 'Complete'), (TWO, 'Second', ONE, 'In progress'), (THREE, 'Third', TWO, 'Draft')]

    def test_each_curated_field_has_one_place(self):
        summary = dict(title='A readable title', objective='What it is for.', now='Here we are.', next=['Then this.'], outcomes=[dict(title='You can', text='do this.')],
                       tasks={ONE: dict(text='It opens the door.', changed='The lock changed.', limit='One key.'), TWO: 'It walks in.', THREE: dict(changed='Only this.')},
                       decisions=[dict(text='We chose wood.', why='It is warm.', group='Material')], findings=[dict(title='It creaked', text='At night.', changed='We oiled it.')],
                       limits=[dict(title='No window', text='Not in this version.')])
        page = self.build(self.plan('demo', self.ROWS, summary=summary, **{'decisions.md': '## %s · Wood · active · %s\n\nWhy.\n' % (decision_id(1), NOW)}))
        self.assertEqual(index_here(page), [('journey', 'Journey'), ('graph', 'How it is built'), ('overview', 'What it makes possible'), ('choices', 'Decisions that shaped it'), ('findings', 'What went wrong and what changed'),
                                            ('waiting', 'What stays open'), ('technical', 'Technical detail')])
        self.assertIn('<h1>A readable title</h1>', page)
        self.assertIn('<title>A readable title</title>', page)
        self.assertIn('What it is for.', page)
        self.assertEqual(re.findall(r'<p class="task-line">(.*?)</p>', page), ['It opens the door.', 'It walks in.'])
        self.assertEqual(re.findall(r'<dt>(What changed|Accepted limit)</dt><dd>(.*?)</dd>', page), [('What changed', 'The lock changed.'), ('Accepted limit', 'One key.'), ('What changed', 'Only this.')])
        self.assertIn('You can do this.', plain(section(page, 'overview')))
        self.assertIn('Material We chose wood. It is warm. See the record of the decision', plain(section(page, 'choices')))
        self.assertIn('It creaked At night. What changed We oiled it.', plain(section(page, 'findings')))
        self.assertEqual(plain(section(page, 'waiting')), 'What stays open Here we are. Waits on you Nothing waits on you. Left to do Then this. Risks and limits No window Not in this version.')

    def test_what_is_left_comes_from_the_open_work_of_the_reports_first(self):
        left = lambda export: plain(section(self.build(self.plan('demo', self.ROWS, summary=dict(next=['Summary step.']), export=export)), 'waiting')).partition('Left to do ')[2]
        self.assertEqual(left(dict(progress=dict(open_work=[dict(title='Paint', text='The door.')], next=['Export step.']))), 'Paint The door.')
        self.assertEqual(left(dict(progress=dict(next=['Export step.']))), 'Export step.')
        self.assertEqual(left({}), 'Summary step.')

    def test_one_task_keeps_its_words(self):
        page = self.build(self.plan('demo', [(ONE, 'Only', '', 'Skipped'), (TWO, 'Real', '', 'Blocked')][1:], summary=dict(tasks={TWO: dict(changed='Moved.', limit='Slow.')})))
        self.assertIn('Moved.', cards_text(page))
        self.assertIn('Slow.', cards_text(page))
        self.assertEqual(index_here(page)[0], ('journey', 'Tasks'))
        self.assertIn('<div><dt>Now</dt><dd>Real</dd></div>', page)

    def test_one_step_is_no_journey_on_the_page_or_in_the_reports(self):
        page = self.build(self.plan('demo', [(ONE, 'Only', '', 'Draft'), (TWO, 'Dropped', '', 'Skipped')]))
        self.assertEqual(index_here(page)[0], ('journey', 'Tasks'))
        self.assertEqual(sorted(cards(page)), [ONE, TWO])
        self.assertNotIn('class="step k-', page)
        self.assertNotIn('class="report-journey"', page)
        page = self.build(self.plan('demo', self.ROWS[:2]))
        self.assertEqual(index_here(page)[0], ('journey', 'Journey'))
        self.assertIn('class="report-journey"', page)

    def test_the_cover_says_where_the_work_is(self):
        cover = lambda *states: re.search(r'<dl>(.*?)</dl>', self.build(self.plan('demo', [(task_id(n), 'Step %d' % n, '', state) for n, state in enumerate(states, 1)]))).group(1)
        for states, expected in ((('Complete', 'Waiting on owner', 'Draft'), 'Now Step 2'), (('Complete', 'Blocked'), 'Now Step 2'), (('Checking', 'Blocked'), 'Now Step 1'), (('In progress',), 'Now Step 1'), (('Waiting on owner',), 'Now Step 1'), (('Complete', 'Complete'), 'Status Everything is done'), (('Complete', 'Skipped'), 'Status Everything is done')):
            with self.subTest(states=states):
                self.assertEqual(plain(cover(*states)), expected)
        for states in (('Skipped', 'Skipped'), ('Draft',), ('Complete', 'Draft')):
            with self.subTest(states=states):
                self.assertNotIn('Everything is done', self.build(self.plan('demo', [(task_id(n), 'Step %d' % n, '', state) for n, state in enumerate(states, 1)])))

    def test_a_long_journey_folds_the_finished_steps_that_come_first(self):
        def steps(done, count):
            page = self.build(self.plan('demo', [(task_id(n), 'Step %d' % n, task_id(n - 1) if n > 1 else '', 'Complete' if n <= done else 'Draft') for n in range(1, count + 1)]))
            return re.findall(r'<details class="step k-(\w+)" id="step-\d+"><summary><span[^>]*>.*?</span><h3>(.*?)</h3>.*?<span class="step-count">(.*?)<small>', page), len(cards(page))
        found, shown = steps(10, 13)
        self.assertEqual(found, [('done', '10 steps complete', '10 tasks'), ('now', 'Step 11', '1 task'), ('later', 'Step 12', '1 task'), ('later', 'Step 13', '1 task')])
        self.assertEqual(shown, 13)
        self.assertEqual([len(steps(*case)[0]) for case in ((10, 12), (1, 13), (2, 13))], [12, 13, 12])
        self.assertEqual(steps(1, 13)[0][0], ('done', 'Step 1', '1 task'))

    def test_records_say_what_is_missing(self):
        decisions = '## %s · Door · active · %s\n\nWood.\n\n## %s\n\n## %s · Roof · active · %s, session 4\n\nTin.\n' % (decision_id(1), NOW, decision_id(2), decision_id(3), NOW)
        table = ('\n| Criterion | Required behavior | Observable output/effect | Boundary cases | Valid alternatives |\n|---|---|---|---|---|\n| `%s` | Opens the `door` | It opens | Locked | A window |\n'
                 '\n| Criterion | Text |\n|---|---|\n| `%s` | Closes it |\n' % (req_id(1), req_id(2)))
        page = self.build(self.plan('demo', self.ROWS, **{'decisions.md': decisions, 'plan.md': '# Plan — Demo\n\nThe plan says what ships.\n' + table}))
        records = {ident: plain(body) for ident, body in re.findall(r'<details class="record" id="([^"]*)">(.*?)</details>', page, re.S)}
        self.assertEqual(records['decision-record-' + decision_id(1)], '%s Door active · %s Wood.' % (decision_id(1), NOW))
        self.assertEqual(records['decision-record-' + decision_id(2)], '%s Unknown Unknown · Unknown –' % decision_id(2))
        self.assertEqual(records['decision-record-' + decision_id(3)], '%s Roof active · %s, session 4 Tin.' % (decision_id(3), NOW))
        self.assertTrue(records['requirement-' + req_id(1)].startswith('%s Opens the door No task yet Required behavior Opens the door Observable output/effect It opens Boundary cases Locked Valid alternatives A window' % req_id(1)))
        self.assertEqual(records['requirement-' + req_id(2)], '%s Closes it No task yet Required behavior Closes it What you can observe –' % req_id(2))
        self.assertEqual((records['record-' + ONE], records['record-' + TWO]), ('%s First Complete Brief briefs/%s.md Verification checked' % (ONE, ONE), '%s Second In progress Brief briefs/%s.md Verification –' % (TWO, TWO)))
        self.assertEqual([entry[:3] for entry in island_of(page)['search'] if 'decision' in entry[1]], [['Door', '#decision-record-' + decision_id(1), 'Decision'], [decision_id(2), '#decision-record-' + decision_id(2), 'Decision'], ['Roof', '#decision-record-' + decision_id(3), 'Decision']])
        self.assertIn('data-records="tasks"', page)

    def test_the_reports_menu_starts_on_both(self):
        page = self.build(self.plan('demo', self.ROWS))
        self.assertEqual(re.findall(r'<option value="(\w+)"( selected)?>', page), [('plan', ''), ('progress', ''), ('both', ' selected')])

    def test_a_long_title_is_cut_only_in_the_bar(self):
        for size, shown in ((40, 'x' * 40), (41, 'x' * 39 + '…')):
            page = self.build(self.plan('demo', self.ROWS, summary=dict(title='x' * size)))
            self.assertIn('<span class="brand-name">%s</span>' % shown, page)
            self.assertIn('<h1>%s</h1>' % ('x' * size), page)

    def test_a_recorded_cost_has_its_own_section(self):
        usage = ('| Run ID | Event | Task | Role | Time |\n|---|---|---|---|---|\n| run-0001 | start | %s | executor | 2026-01-01T10:00:00Z |\n' % ONE)
        page = self.build(self.plan('demo', self.ROWS, **{'resource-usage.md': usage, 'usage.telemetry.jsonl': json.dumps(dict(
            scope='role', run_id='run-0001', metrics=dict(cost=2.5, currency='USD', cost_basis='billed'))) + '\n'}))
        self.assertIn(('cost', 'Cost'), index_here(page))
        self.assertIn('2.5 USD', plain(section(page, 'cost')))


def cards_text(page):
    return plain(' '.join(re.findall(r'<article .*?</article>', page, re.S)))


class FocusedPlan(Workspaces):
    def test_a_focused_plan_shows_its_requirements_its_checks_and_its_state(self):
        ws = self.root / 'docs' / 'plans' / 'lite'
        ws.mkdir(parents=True)
        body = 'Gate: Lite\n# Fix the parser\n\n- Purpose / requirements: %s it accepts quotes; %s it rejects a bare quote.\n- Cases → checks: %s → `run quoted`.\n%s'
        (ws / 'plan.md').write_text(body % (req_id(1), req_id(2), req_id(1), '- Validation: run everything\n- State: Ready\n'), encoding='utf-8')
        page = self.build(ws)
        self.assertEqual(index_here(page)[0], ('journey', 'Requirements'))
        tiles = [plain(tile) for tile in re.findall(r'<li>(.*?)</li>', section(page, 'journey'))]
        self.assertEqual([len(re.findall('<p>', tile)) for tile in re.findall(r'<li>(.*?)</li>', section(page, 'journey'))], [1, 0])
        self.assertIn('run quoted', tiles[0])
        self.assertIn('<div><dt>State</dt><dd>Ready</dd></div>', page)
        self.assertNotIn('<small>', re.search(r'<nav class="rail".*?</nav>', page, re.S).group(0), 'its own entry needs no note')
        technical = section(page, 'technical')
        self.assertIn('run everything', plain(technical))
        self.assertIn('How it is checked run quoted', plain(re.search(r'id="requirement-%s">.*?</details>' % req_id(1), technical, re.S).group(0)))
        self.assertNotIn('data-records="tasks"', page)
        (ws / 'plan.md').write_text(body % (req_id(1), req_id(2), req_id(1), ''), encoding='utf-8')
        page = self.build(ws)
        self.assertNotIn('<dt>State</dt>', page)
        self.assertNotIn('Validation', plain(section(page, 'technical')))


class PlanWithParts(Workspaces):
    def setUp(self):
        super().setUp()
        self.whole = self.plan('whole', [(ONE, 'Start', '', 'Complete'), (TWO, 'Join', ONE, 'Draft')], title='The whole', **{'initiative.json': json.dumps(dict(
            children={'left': 'F-0001', 'right': 'F-0002'}, contracts=[{'from': 'whole:' + ONE, 'to': 'left:' + ONE}, {'from': 'left:' + ONE, 'to': 'right:' + ONE}, {'from': 'right:' + ONE, 'to': 'whole:' + TWO}]))})
        up = {'initiative.json': json.dumps(dict(parent='whole', feature='F-0001'))}
        self.left = self.plan('left', [(ONE, 'Left work', '', 'Complete')], title='Left part', **up)
        self.right = self.plan('right', [(ONE, 'Right work', '', 'In progress'), (THREE, 'Right rest', ONE, 'Draft')], title='Right part', **up)

    def test_the_search_reaches_every_part_and_every_page_links_from_where_it_is(self):
        self.build(self.left)
        self.build(self.whole)
        entries = lambda page: sorted(tuple(entry[:3]) for entry in island_of(page)['search'])
        self.assertEqual(entries(self.build(self.whole)), sorted([
            ('Left part', '../left/plan-view.html', 'Part. 1 of 1 task done'), ('Start', '#task-whole:' + ONE, 'Complete in The whole'),
            ('Left work', '../left/plan-view.html#task-' + ONE, 'Complete in Left part'), ('Right work', '#task-right:' + ONE, 'In progress in Right part'),
            ('Right rest', '#task-' + THREE, 'Draft in Right part'), ('Join', '#task-' + TWO, 'Draft in The whole'), ('Right part', '#task-' + THREE, 'Part. 0 of 2 tasks done')]), 'a part without a view opens its cards on this page')
        self.assertEqual(entries(self.build(self.left)), sorted([
            ('Left part', '#top', 'Part. 1 of 1 task done'), ('Start', '../whole/plan-view.html#task-' + ONE, 'Complete in The whole'),
            ('Left work', '#task-' + ONE, 'Complete in Left part'), ('Right work', '../whole/plan-view.html#task-right:' + ONE, 'In progress in Right part'),
            ('Right rest', '../whole/plan-view.html#task-right:' + THREE, 'Draft in Right part'), ('Right part', '../whole/plan-view.html#task-right:' + THREE, 'Part. 0 of 2 tasks done'), ('Join', '../whole/plan-view.html#task-' + TWO, 'Draft in The whole')]))
        self.assertEqual(entries(self.build(self.right)), sorted([
            ('Left part', '../left/plan-view.html', 'Part. 1 of 1 task done'), ('Right part', '#top', 'Part. 0 of 2 tasks done'),
            ('Start', '../whole/plan-view.html#task-' + ONE, 'Complete in The whole'), ('Left work', '../left/plan-view.html#task-' + ONE, 'Complete in Left part'),
            ('Right work', '#task-' + ONE, 'In progress in Right part'), ('Join', '../whole/plan-view.html#task-' + TWO, 'Draft in The whole'),
            ('Right rest', '#task-' + THREE, 'Draft in Right part')]))
        (self.whole / 'plan-view.html').unlink()
        self.assertEqual([entry[0] for entry in entries(self.build(self.left))], ['Left part', 'Left work', 'Right part', 'Right rest', 'Right work'], 'without the page of the plan its own tasks have nowhere to open')

    def test_the_search_finds_every_decision_and_component_from_any_page(self):
        (self.whole / 'decisions.md').write_text('## %s · Paint it blue · active · %s\n\nWhy.\n' % (decision_id(1), NOW), encoding='utf-8')
        (self.right / 'decisions.md').write_text('## %s · Hang it right · active · %s\n\nWhy.\n\n## %s\n\n' % (decision_id(1), NOW, decision_id(2)), encoding='utf-8')
        (self.root / 'map.json').write_text(json.dumps(MAP), encoding='utf-8')
        delta = dict(schema='tackle-map-delta/1', plan='The whole', base_revision='v1', changes=[dict(op='add', id='door', group='core', title='Door', text='Opens.', task=ONE, state='planned')])
        (self.whole / 'map-delta.json').write_text(json.dumps(delta), encoding='utf-8')
        (self.whole / 'view/summary.json').write_text(json.dumps(dict(map=dict(components={'store': dict(title='Shop')}))), encoding='utf-8')
        flags = ('--map', str(self.root / 'map.json'), '--map-scope', 'all')
        found = lambda ws: [tuple(entry) for entry in island_of(self.build(ws, *flags))['search'] if '#decision' in entry[1] or '#component' in entry[1]]
        self.assertEqual(found(self.right), [('Hang it right', '#decision-record-' + decision_id(1), 'Decision in Right part', ''), (decision_id(2), '#decision-record-' + decision_id(2), 'Decision in Right part', '')],
                         'a page that is not built yet gets no link')
        self.build(self.whole, *flags)
        far, near = '../whole/plan-view.html', '../right/plan-view.html'
        decisions = lambda whole, right: [('Paint it blue', whole + '#decision-record-' + decision_id(1), 'Decision in The whole', ''), ('Hang it right', right + '#decision-record-' + decision_id(1), 'Decision in Right part', ''),
                                          (decision_id(2), right + '#decision-record-' + decision_id(2), 'Decision in Right part', '')]
        self.assertEqual(found(self.whole)[:3], decisions('', near))
        self.assertEqual(found(self.right), decisions(far, '') + [('Shop', far + '#component-store', 'Architecture component', 'Keeps.'), ('View', far + '#component-view', 'Architecture component', 'Shows.'),
                                                                  ('Door', far + '#component-door', 'Architecture component', 'Opens.')])
        summary = dict(tasks={ONE: 'It opens the house.', 'left:' + ONE: 'It holds the roof.', 'whole:' + TWO: 'It meets.', 'whole:' + THREE: 'It rests.'}, map=dict(components={'store': dict(title='Shop', before='It kept old things.')}))
        (self.whole / 'view/summary.json').write_text(json.dumps(summary), encoding='utf-8')
        words = {entry[0]: entry[3] for entry in island_of(self.build(self.right, *flags))['search']}
        self.assertEqual((words['Start'], words['Left work'], words['Join'], words['Right rest'], words['Shop']), ('It opens the house.', 'It holds the roof.', 'It meets.', 'It rests.', 'It kept old things. Keeps.'), 'the words of the plan are searched from its parts too')
        (self.right / 'view/summary.json').write_text(json.dumps(dict(tasks={ONE: 'It has its own words.', THREE: 'It sleeps.'})), encoding='utf-8')
        for ws in (self.whole, self.right, self.left):
            self.assertEqual({entry[0]: entry[3] for entry in island_of(self.build(ws, *flags))['search']}['Right rest'], 'It rests. It sleeps.', 'the words of a part are searched from every page')
        (self.left / 'reports').mkdir()
        (self.left / ('reports/%s-report.md' % ONE)).write_text('## Result\n\nIt stands straight.\n', encoding='utf-8')
        board = self.left / 'task-board.md'
        board.write_text(board.read_text(encoding='utf-8').replace('| checked |', '| reports/%s-report.md |' % ONE), encoding='utf-8')
        for ws in (self.whole, self.right, self.left):
            self.assertEqual({entry[0]: entry[3] for entry in island_of(self.build(ws, *flags))['search']}['Left work'], 'It holds the roof. It stands straight.', 'the line that a part takes from its report counts too')
        narrow = island_of(self.build(self.right, '--map', str(self.root / 'map.json'), '--map-scope', 'changed'))['search']
        self.assertEqual([entry[0] for entry in narrow if '#component' in entry[1]], ['Door'], 'only what the page of the plan draws')
        change = lambda task, state, text: dict(op='change', id='view', text=text, task=task, state=state)
        delta['changes'] += [change('whole:' + TWO, 'done', 'Not yet.'), change('left:' + ONE, 'planned', 'Already.')]
        (self.whole / 'map-delta.json').write_text(json.dumps(delta), encoding='utf-8')
        words = {entry[0]: entry[3] for entry in island_of(self.build(self.right, *flags))['search']}
        self.assertEqual(words['View'], 'Shows. Already.', 'the board says what is done, not the map')
        (self.whole / 'map-delta.json').write_text('{"changes": 3}', encoding='utf-8')
        self.assertEqual([entry[0] for entry in found(self.right)[3:]], ['Shop', 'View'], 'a delta that its own plan would refuse adds nothing')

    def test_a_component_that_a_part_adds_is_found_from_every_page_once(self):
        (self.root / 'map.json').write_text(json.dumps(MAP), encoding='utf-8')
        add = lambda ident, title, task: dict(op='add', id=ident, group='core', title=title, text='New.', task=task, state='planned')
        for ws, change in ((self.whole, add('door', 'Door', ONE)), (self.right, add('lamp', 'Lamp', ONE))):
            (ws / 'map-delta.json').write_text(json.dumps(dict(schema='tackle-map-delta/1', plan='Demo', base_revision='v1', changes=[change])), encoding='utf-8')
        flags = ('--map', str(self.root / 'map.json'), '--map-scope', 'all')
        for ws in (self.left, self.whole, self.right):
            self.build(ws, *flags)
        found = lambda ws: {entry[0]: entry[1].partition('#')[0] for entry in island_of(self.build(ws, *flags))['search'] if '#component' in entry[1]}
        whole, right = '../whole/plan-view.html', '../right/plan-view.html'
        self.assertEqual(found(self.left), dict(Store=whole, View=whole, Door=whole, Lamp=right))
        self.assertEqual(found(self.whole), dict(Store='', View='', Door='', Lamp=right))
        self.assertEqual(found(self.right), dict(Store='', View='', Lamp='', Door=whole))
        for ws, text in ((self.whole, 'Shows more.'), (self.right, 'Shows it all.')):
            (ws / 'map-delta.json').write_text(json.dumps(dict(schema='tackle-map-delta/1', plan='Demo', base_revision='v1', changes=[
                dict(op='change', id='view', text=text, task=ONE, state='planned')])), encoding='utf-8')
        said = lambda ws: [entry for entry in island_of(self.build(ws, *flags))['search'] if entry[0] == 'View']
        self.assertEqual([(entry[1].partition('#')[0], sorted(entry[3].split('. '))) for ws in (self.left, self.whole, self.right) for entry in said(ws)],
                         [(whole, ['Shows', 'Shows it all.', 'Shows more']), ('', ['Shows', 'Shows it all.', 'Shows more']), ('', ['Shows', 'Shows it all', 'Shows more.'])], 'one entry with the words of every page')

    def test_a_part_without_a_board_is_found_by_its_box_and_a_title_reads_without_code_marks(self):
        up = json.loads((self.whole / 'initiative.json').read_text(encoding='utf-8'))
        up['children']['later'] = 'F-0003'
        (self.whole / 'initiative.json').write_text(json.dumps(up), encoding='utf-8')
        (self.root / 'docs/plans/later').mkdir()
        (self.root / 'docs/plans/later/plan.md').write_text('# Plan — Later part\n\nGate: Lite\n', encoding='utf-8')
        board = self.whole / 'task-board.md'
        board.write_text(board.read_text(encoding='utf-8').replace('| Join |', '| `Join` it |'), encoding='utf-8')
        found = lambda ws: {entry[0]: tuple(entry[1:3]) for entry in island_of(self.build(ws))['search']}
        page = found(self.whole)
        self.assertEqual((page['Later part'], 'Join it' in page), (('#graph', 'Part'), True))
        page = found(self.right)
        self.assertEqual((page['Later part'], 'Join it' in page), (('../whole/plan-view.html#graph', 'Part'), True))

    def test_a_part_goes_stale_with_what_it_reads_from_the_plan_and_the_other_parts(self):
        (self.whole / 'reports').mkdir()
        (self.whole / ('reports/%s-report.md' % ONE)).write_text('## Result\n\nIt opens.\n', encoding='utf-8')
        board = self.whole / 'task-board.md'
        board.write_text(board.read_text(encoding='utf-8').replace('| checked |', '| reports/%s-report.md |' % ONE), encoding='utf-8')
        self.build(self.whole)
        self.build(self.right)
        check = lambda: subprocess.run([sys.executable, '-I', '-B', str(SCRIPT), '--template', str(TEMPLATE), '--check', str(self.right), str(self.right / 'plan-view.html')], capture_output=True, text=True, timeout=60)
        self.assertEqual(check().returncode, 0)
        for folder, name, key in ((self.whole, 'decisions.md', 'whole:decisions.md'), (self.left, 'decisions.md', 'left:decisions.md'), (self.whole, 'map-delta.json', 'whole:map-delta.json'), (self.left, 'map-delta.json', 'left:map-delta.json'), (self.left, 'view/summary.json', 'left:view/summary.json'), (self.left, 'task-board.md', 'left:task-board.md'), (self.whole, 'reports/%s-report.md' % ONE, 'whole:reports/%s-report.md' % ONE)):
            with self.subTest(changed=key):
                path = folder / name
                kept = path.read_text(encoding='utf-8') if path.is_file() else None
                path.write_text((kept or '') + '\n| %s | Late | briefs/%s.md | - | Draft | v |\n' % (TWO, TWO), encoding='utf-8')
                done = check()
                self.assertEqual(done.returncode, 1)
                self.assertIn(key, done.stdout)
                path.write_text(kept, encoding='utf-8') if kept is not None else path.unlink()

    def test_a_byte_that_is_no_text_in_another_part_makes_the_page_stale_without_a_crash(self):
        self.build(self.right)
        board = self.left / 'task-board.md'
        board.write_bytes(board.read_bytes().replace(b'Left work', b'Left \xff work'))
        done = subprocess.run([sys.executable, '-I', '-B', str(SCRIPT), '--template', str(TEMPLATE), '--check', str(self.right), str(self.right / 'plan-view.html')], capture_output=True, text=True, timeout=60)
        self.assertEqual((done.returncode, done.stderr), (1, ''))
        self.assertIn('left:task-board.md', done.stdout)

    def test_a_part_says_its_place_in_the_plan(self):
        self.build(self.whole)
        page = self.build(self.right)
        self.assertIn('<p class="part-at">Part 2 of 2</p><h1>Right part</h1>', page)
        self.assertIn('<title>Right part · The whole</title>', page)
        boxes = re.findall(r'<rect( class="here")? x="([^"]*)"', re.search(r'<a class="minimap".*?</a>', page, re.S).group(0))
        ordered = [mark != '' for mark, _ in sorted(boxes, key=lambda box: float(box[1]))]
        self.assertEqual(ordered, [False, False, True, False], 'the second part is the third box of the chain')
        self.assertIn('class="pager"', page)
        self.assertNotIn('class="pager"', self.build(self.whole))

    def test_a_part_with_one_task_keeps_its_words_and_its_connections(self):
        self.build(self.whole)
        (self.left / 'view/summary.json').write_text(json.dumps(dict(tasks={ONE: dict(text='It works.', changed='A hinge.', limit='No paint.')})), encoding='utf-8')
        page = self.build(self.left)
        self.assertEqual(index_here(page), [('journey', 'Tasks'), ('links', 'What it connects to'), ('waiting', 'What stays open'), ('technical', 'Technical detail')])
        self.assertEqual(cards_text(page), 'Left work Complete It works. What changed A hinge. Accepted limit No paint.')
        self.assertEqual(plain(section(page, 'links')).split('leaves ready. ')[1], 'Receives Start The whole · Complete Delivers Right work Right part · In progress')

    def test_a_part_without_a_board_keeps_the_place_of_the_others(self):
        up = json.loads((self.whole / 'initiative.json').read_text(encoding='utf-8'))
        up['children']['later'] = 'F-0003'
        up['contracts'].append({'from': 'later:' + ONE, 'to': 'right:' + ONE})
        (self.whole / 'initiative.json').write_text(json.dumps(up), encoding='utf-8')
        (self.root / 'docs/plans/later').mkdir()
        (self.root / 'docs/plans/later/plan.md').write_text('# Plan — Later part\n\nGate: Lite\n', encoding='utf-8')
        page = self.build(self.right)
        place = re.search(r'<div class="minimap">.*?</div>', page, re.S).group(0)
        self.assertEqual((place.count('<rect'), place.count('<path')), (5, 4), 'its box and its connection stay in the drawing')
        self.assertIn('<b>Later part</b><small>', page)

    def test_the_place_is_left_out_when_the_parts_need_each_other(self):
        up = json.loads((self.whole / 'initiative.json').read_text(encoding='utf-8'))
        up['contracts'] = [{'from': 'right:' + ONE, 'to': 'whole:' + TWO}, {'from': 'whole:' + TWO, 'to': 'right:' + THREE}]
        (self.whole / 'initiative.json').write_text(json.dumps(up), encoding='utf-8')
        self.assertNotIn('class="minimap"', self.build(self.right))

    def test_the_place_is_left_out_when_the_plan_cannot_be_drawn(self):
        for broken in ('| %s | Start | briefs/%s.md | %s | Complete | v |\n' % (ONE, ONE, task_id(9)), '| %s | Start | briefs/%s.md | %s | Complete | v |\n' % (ONE, ONE, TWO)):
            with self.subTest(row=broken):
                board = self.whole / 'task-board.md'
                kept = board.read_text(encoding='utf-8')
                board.write_text(re.sub(r'\| %s \|.*\n' % ONE, lambda found: broken, kept, count=1), encoding='utf-8')
                page = self.build(self.right)
                board.write_text(kept, encoding='utf-8')
                self.assertNotIn('class="minimap"', page)
                self.assertIn('Right work', page)

    def test_the_journey_of_the_plan_links_a_task_to_the_part_that_details_it(self):
        self.assertNotIn('Open this part', self.build(self.whole))
        self.build(self.left)
        page = self.build(self.whole)
        self.assertEqual(re.findall(r'<a href="([^"]*)">Open this part</a>', page), ['../left/plan-view.html#task-' + ONE])
        self.assertIn('<div><dt>Parts</dt><dd>2, each with its own plan</dd></div>', page)
        self.assertEqual(re.findall(r'aria-label="(Left part[^"]*|Right part[^"]*)"', page), ['Left part · Complete', 'Right part · In progress'])

    def test_a_finished_box_of_another_plan_has_a_solid_arrow(self):
        table = '# AGENTS\n\n## Sibling workspaces\n\n| Sibling | Path | Relation |\n|---|---|---|\n| left | docs/plans/left | feeds |\n| right | docs/plans/right | feeds |\n'
        arrows = lambda needs: re.findall(r'<path class="(met|open)"', section(self.build(self.plan('alone', [(ONE, 'Mine', needs, 'Draft')], **{'AGENTS.md': table})), 'graph'))
        self.assertEqual((arrows('%s [left]' % ONE), arrows('%s [right]' % ONE)), (['met'], ['open']))


class MapOfThePlan(Workspaces):
    def setUp(self):
        super().setUp()
        (self.root / 'map.json').write_text(json.dumps(MAP), encoding='utf-8')
        self.flags = ('--map', str(self.root / 'map.json'), '--map-scope', 'all')

    def delta(self, task, **facts):
        return json.dumps(dict(schema='tackle-map-delta/1', plan='Demo', base_revision='v1', changes=[dict(dict(op='change', id='store', text='Keeps more.', task=task, state='planned'), **facts)]))

    def test_words_files_and_tasks_reach_the_card_and_the_search(self):
        said = dict(map=dict(components={'store': dict(title='Shop', before='It kept.')}))
        page = self.build(self.plan('demo', OnePlan.ROWS, summary=said, **{'map-delta.json': self.delta(ONE)}), *self.flags)
        store = island_of(page)['architecture']['components']['store']
        self.assertEqual((store['title'], store['before'], store['after'], store['state'], store['tasks'], store['sources']), ('Shop', 'It kept.', 'Keeps more.', 'change', [['First', '#task-' + ONE]], ['plan.md']))
        self.assertIn(['Shop', '#component-store', 'Architecture component', 'It kept. Keeps more.'], island_of(page)['search'])
        self.assertIn('  c_view --> c_store', page, 'a connection without words has a plain arrow')

    def test_a_change_without_a_text_keeps_the_description(self):
        page = self.build(self.plan('demo', OnePlan.ROWS, **{'map-delta.json': json.dumps(dict(schema='tackle-map-delta/1', plan='Demo', base_revision='v1', changes=[
            dict(op='change', id='store', title='Store', task=ONE, state='planned')]))}), *self.flags)
        self.assertEqual(island_of(page)['architecture']['components']['store']['after'], 'Keeps.')

    def test_the_finished_change_describes_a_component_with_work_left(self):
        page = self.build(self.plan('demo', OnePlan.ROWS, **{'map-delta.json': json.dumps(dict(schema='tackle-map-delta/1', plan='Demo', base_revision='v1', changes=[
            dict(op='change', id='store', text='Still to come.', task=THREE, state='planned'), dict(op='change', id='store', text='Already here.', task=ONE, state='done')]))}), *self.flags)
        store = island_of(page)['architecture']['components']['store']
        self.assertEqual((store['after'], store['state'], store['tasks']), ('Already here.', 'partly', [['Third', '#task-' + THREE], ['First', '#task-' + ONE]]))

    def test_a_repeated_number_means_the_task_of_the_plan_itself(self):
        whole = self.plan('whole', [(ONE, 'Start', '', 'Complete')], **{'initiative.json': json.dumps(dict(children={'left': 'F-0001'})), 'map-delta.json': self.delta(ONE)})
        left = self.plan('left', [(ONE, 'Left work', '', 'Draft')], **{'initiative.json': json.dumps(dict(parent='whole', feature='F-0001'))})
        store = lambda page: [island_of(page)['architecture']['components']['store'][key] for key in ('state', 'tasks')]
        self.assertEqual(store(self.build(whole, *self.flags)), ['change', [['Start', '#task-whole:' + ONE]]])
        (whole / 'decisions.md').write_text('## %s · Door · active · %s\n\nWood.\n' % (decision_id(1), NOW), encoding='utf-8')
        self.assertIn(['Door', '#decision-record-' + decision_id(1), 'Decision in Demo plan', ''], island_of(self.build(whole, *self.flags))['search'])
        (whole / 'map-delta.json').write_text(self.delta('left:' + ONE), encoding='utf-8')
        self.assertEqual(store(self.build(whole, *self.flags)), ['wait', [['Left work', None]]])
        self.assertEqual(section(self.build(left, *self.flags), 'architecture'), '', 'a part with no change of its own leaves the map to its plan')
        (left / 'map-delta.json').write_text(self.delta(ONE), encoding='utf-8')
        self.assertEqual(store(self.build(left, *self.flags)), ['wait', [['Left work', '#task-' + ONE]]])


if __name__ == '__main__':
    unittest.main()
