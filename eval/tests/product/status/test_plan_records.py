"""What plan_view.py reads from the records of a plan and its members, and the exact figures, digests and refusals it
derives from them. The pure functions run in this process; the refusals go through main. All data is synthetic."""
import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from test_plan_timeline import HEADER, SCRIPTS, TEMPLATE, at, model, pair, plain, plan_timeline, plan_view, record, row, task

UI, EXPORT = plan_view.UI['en'], plan_view.EXPORT_UI['en']
BOARD = ('# Board\n\nSchema: tackle-workspace/5\n\n| Task | What | Brief | Depends on | Status | Verification |\n'
         '|---|---|---|---|---|---|\n')
SIBLINGS = '## Sibling workspaces\n\n| Sibling | Path | Relation |\n|---|---|---|\n'


def digest(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def quiet(function, *values):
    """The function's result and what it wrote to stderr."""
    notes = io.StringIO()
    with contextlib.redirect_stderr(notes):
        return function(*values), notes.getvalue()


class Workspaces(unittest.TestCase):
    """A repository with plan folders, and main run in this process."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve() / 'repo'
        self.plans = self.root / 'docs' / 'plans'
        self.ws = self.plan('demo', ('T-0001', 'Complete', 'n/a'), ('T-0002', 'Ready to run', 'n/a'))
        plan_view.IGNORED_INITIATIVES.clear()

    def write(self, folder, name, text):
        path = Path(folder) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8')

    def plan(self, name, *tasks, title=None):
        folder = self.plans / name
        for summary in ('view/summary.json', 'view/export-summary.json'):
            self.write(folder, summary, '{}')
        self.write(folder, 'plan.md', '# Plan — %s\n\nThe goal of this plan is to show recorded work.\n' % (title or name.title()))
        rows = ''
        for ident, status, check, *deps in tasks:
            rows += '| %s | Do %s | tasks/%s.md | %s | %s | %s |\n' % (ident, ident, ident, ', '.join(deps) or '-', status, check)
            self.write(folder, 'tasks/%s.md' % ident, '# %s\n' % ident)
        self.write(folder, 'task-board.md', BOARD + rows)
        return folder

    def initiative(self, folder, **data):
        self.write(folder, 'initiative.json', json.dumps(data))

    def main(self, *options, ws=None, template=TEMPLATE):
        ws = ws or self.ws
        out, err = io.StringIO(), io.StringIO()
        argv = ['plan_view.py', '--template', str(template), *map(str, options), str(ws), str(Path(ws) / 'plan-view.html')]
        with mock.patch.object(sys, 'argv', argv), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = plan_view.main()
            except SystemExit as stop:
                code = stop.code
        return code, out.getvalue(), err.getvalue()

    def refusals(self, *options, ws=None):
        code, out, _ = self.main(*options, ws=ws)
        self.assertEqual(code, 1, out)
        return [line[len('refused: '):] for line in out.splitlines()]


class Reading(Workspaces):
    def test_question_fields_end_where_another_starts(self):
        text = ('## Q-0001 · One · open\n**Determines**: the path\nRecommendation: go left\nloose line\n**Cost**: two days\nCoste: three\n'
                '**Determines**: ignored\n## Q-0002 · Two · open\n**Determines**: the end\n## Q-0003 · Three · open\nloose line\n')
        fields = ('id', 'determines', 'recommendation', 'cost')
        self.assertEqual([tuple(q[name] for name in fields) for q in plan_view.open_questions(text)],
                         [('Q-0001', 'the path', 'go left', 'two days'), ('Q-0002', 'the end', '', ''), ('Q-0003', '', '', '')])
        for name in ('Cost', 'Coste'):
            with self.subTest(name=name):
                self.assertEqual(plan_view.open_questions('## Q-0001 · One · open\n%s: much\n' % name)[0]['cost'], 'much')

    def test_waiting_questions_show_advice_and_cost(self):
        questions = [dict(id='Q-0001', title='One', determines='the path', recommendation='go left', cost='two days'),
                     dict(id='Q-0002', title='', determines='', recommendation='', cost='')]
        page = plan_view.waiting_section(questions, [], [], UI)
        self.assertIn('<li><b>Q-0001 · One</b><span>Determines: the path</span><span>Recommendation: go left</span><span>Cost: two days</span></li>'
                      '<li><b>Q-0002</b><span>no recommendation recorded</span><span>no cost recorded</span></li>', page)

    def test_curated_summary(self):
        pairs = [dict(title=' A ', text=' b '), dict(title='A'), dict(text='b'), 'loose']
        data = dict(title=' T ', outcomes=pairs, tasks={'T-0001': ' one ', 'demo:T-0002': 'two', 'x T-0003': 'no', 'T-0004': ''},
                    milestones={'M': ' first ', 'N': 3}, now='now', next=[' step ', '', 4], you=['ask', ' ', 5],
                    decisions=[dict(text='chosen', date=' today '), dict(date='never')], as_of='then', board_states={'T-0001': 'Draft', 'T-0002': 3})
        expected = dict(title='T', kicker='', objective='', outcomes=[dict(title='A', text='b')], tasks={'T-0001': 'one', 'demo:T-0002': 'two'},
                        milestones={'M': 'first'}, now='now', next=['step'], owner=['ask'], decisions=[dict(text='chosen', date='today')],
                        as_of='then', board_states={'T-0001': 'Draft'})
        for name in ('view/summary.json', 'summary.json'):
            with self.subTest(name=name):
                folder = self.root / name.replace('/', '-')
                self.write(folder, name, json.dumps(data))
                self.assertEqual(plan_view.load_summary(folder), expected)
        for name, text in (('broken', '{'), ('list', '[]')):
            with self.subTest(case=name):
                self.write(self.ws, 'view/summary.json', text)
                self.assertIsNone(plan_view.load_summary(self.ws))
        self.assertIsNone(plan_view.load_summary(self.root))

    def test_result_paragraph(self):
        cases = [('prose before', 'Loose text.\n\n## Results\n\nA `new`\n**line**.\n\nMore.\n', 'A new line.'),
                 ('next heading', '## Result\n### Other\n\nText.\n', ''), ('none', 'Loose text.\n', '')]
        for name, text, expected in cases:
            with self.subTest(case=name):
                self.assertEqual(plan_view.result_paragraph(text), expected)

    def test_plan_names(self):
        for heading, expected in (('# Plan — One — two', 'One — two'), ('# Only a title', 'Only a title'),
                                  ('# Plan — From /tmp/x.md', 'From [local]'), ('Text', '')):
            with self.subTest(heading=heading):
                self.write(self.ws, 'plan.md', heading + '\n')
                self.assertEqual(plan_view.plan_name(self.ws), expected)

    def test_public_text_of_file_links_and_ends(self):
        cases = [('/tmp/a.:', '[local].:'), ('file:///work/repo/a%20b.md', 'a b.md'), ('file://localhost/work/repo/c.md', 'c.md'),
                 ('file:///odd/place', '[local]'), ('~/notes.md', '[local]'), ('/api/users', '/api/users'), ('/', '/'), ('a // b', 'a // b')]
        for text, expected in cases:
            with self.subTest(text=text):
                self.assertEqual(plan_view.public_text(text, '/work/repo'), expected)
        self.assertEqual(plan_view.public_text('~/notes.md C:\\notes\\a.md', os.getcwd()), '[local] [local]')

    def test_invalid_initiative_reasons(self):
        shape, names, contracts = 'it is not an object', 'parent or children is invalid', 'contracts is invalid'
        good = {'from': 'a:T-0001', 'to': 'b:T-0001'}
        cases = [('[]', shape), ('{"parent": 3}', names), ('{"children": ["one"]}', names), ('{"contracts": {}}', contracts)]
        cases += [(json.dumps(dict(contracts=[good, item])), contracts) for item in ('loose', {'from': 'a'}, {'to': 'a'}, dict(good, to=3))]
        for text, reason in cases:
            with self.subTest(text=text):
                self.write(self.ws, 'initiative.json', text)
                self.assertEqual(self.refusals(), ['initiative.json is invalid (%s)' % reason])

    def test_siblings_that_repeat_a_child_or_the_parent(self):
        one, two = self.plan('one'), self.plan('two')
        self.write(self.ws, 'AGENTS.md', SIBLINGS + '| first | docs/plans/one | api |\n| two | docs/plans/other | web |\n')
        self.initiative(self.ws, children={'one': 1, 'two': 1})
        self.assertEqual({slug: (folder.name, relation) for slug, (folder, relation) in plan_view.declared_siblings(self.ws).items()},
                         {'first': ('one', 'api'), 'two': ('other', 'web')})
        self.initiative(two, parent='demo')
        self.assertIn('aria-label="Parent plan"', plan_view.sibling_plans(two, UI))
        self.write(two, 'AGENTS.md', SIBLINGS + '| base | docs/plans/demo | core |\n')
        self.assertNotIn('Parent plan', plan_view.sibling_plans(two, UI))
        self.assertIn('data-sibling="base"', plan_view.sibling_plans(two, UI))

    def test_waiting_records_of_every_member(self):
        obligations = '\n## Obligations\n\n| Obligation | What | Owner | Trigger | State |\n|---|---|---|---|---|\n'
        other = self.plan('one', ('T-0001', 'Draft', 'n/a'))
        for folder, extra in ((self.ws, '| O-0001 | keep | Owner | now | open |\n| O-0001 | again | Owner | now | open |\n'),
                              (other, '| O-0001 | keep | team | now | open |\n| O-0002 | only | team | now | open |\n')):
            board = (folder / 'task-board.md').read_text(encoding='utf-8')
            (folder / 'task-board.md').write_bytes((board + obligations + extra).encode('utf-8') + b'\xff\n')
        questions, found = plan_view.member_waiting([('demo', self.ws), ('one', other)])
        self.assertEqual((questions, [(o['obligation'], o['what']) for o in found]),
                         ([], [('demo:O-0001', 'keep'), ('one:O-0001', 'keep'), ('O-0002', 'only')]))

    def test_open_sessions_take_the_ids_of_the_page(self):
        other = self.plan('one')
        for folder in (self.ws, other):
            self.write(folder, 'resource-usage.md', HEADER + ''.join(
                row('run-%s' % scope, 'start', scope, at('10:00:00')) for scope in ('T-0001', 'T-0002', 'T-0009', 'PLAN', 'RUN')))
        tasks = [dict(id='demo:T-0001', alias='demo:T-0001'), dict(id='one:T-0001', alias='one:T-0001'), dict(id='T-0002', alias='one:T-0002'),
                 dict(id='x:one:T-0009')]
        self.assertEqual([run['scope'] for run in plan_view.member_runs([('demo', self.ws), ('one', other)], tasks)],
                         ['demo:T-0001', 'T-0002', 'T-0009', 'PLAN', 'RUN', 'one:T-0001', 'T-0002', 'one:T-0009', 'PLAN', 'RUN'])

    def test_names_and_order_of_tasks(self):
        tasks = [dict(id='demo:T-0010', ref='T-0010', alias='demo:T-0010', member=0), dict(id='T-0002', ref='T-0002', alias='demo:T-0002', member=0),
                 dict(id='two:T-0001', ref='T-0001', alias='two:T-0001', member=2), dict(id='one:T-0010', ref='T-0010', alias='one:T-0010', member=1),
                 dict(id='T-0005', ref='T-0005', alias='one:T-0005', member=1)]
        self.assertEqual(plan_view.task_aliases(tasks, 'demo'), {
            'T-0010': 'demo:T-0010', 'demo:T-0010': 'demo:T-0010', 'T-0002': 'T-0002', 'demo:T-0002': 'T-0002', 'two:T-0001': 'two:T-0001',
            'one:T-0010': 'one:T-0010', 'one:T-0005': 'T-0005', 'demo:T-0005': 'T-0005'})
        self.assertEqual([t['id'] for t in sorted(tasks, key=plan_view.task_order)],
                         ['T-0002', 'T-0005', 'demo:T-0010', 'one:T-0010', 'two:T-0001'])
        self.assertEqual([plan_view.task_order(dict(id='T-0002')), plan_view.task_order(dict(id='one:T-0002', member=1))], [(0, 2), (2, 2)])

    def test_the_longest_word_of_a_title(self):
        self.assertEqual([plan_view.longest_word(text) for text in ('', 'one three', 'well-known')], [1, 5, 5])


class Timeline(Workspaces):
    def test_records_of_the_timeline(self):
        self.write(self.ws, 'resource-usage.md', HEADER)
        data = (HEADER + pair('run-0001', '/tmp/a.md', at('10:00:00'), at('10:00:10'))).encode('utf-8') + b'\n\xff\n'
        (self.ws / 'resource-usage.md').write_bytes(data)
        self.write(self.ws, 'resource-usage.telemetry.jsonl', record('run-0001', 1, currency='/tmp/c.md', basis='/tmp/b.md'))
        found = plan_view.build_timeline(self.ws, None, [], None)
        self.assertEqual([r['id'] for r in found['timeline']['rows'] if r['id']], ['[local]'])
        self.assertEqual([(g['currency'], g['basis']) for g in found['costs']['groups']], [('[local]', '[local]')])
        self.assertEqual(plan_view.telemetry_digests(self.ws, 'p:'),
                         {'p:resource-usage.telemetry.jsonl': digest(record('run-0001', 1, currency='/tmp/c.md', basis='/tmp/b.md'))})
        self.assertEqual(plan_view.telemetry_digests(self.root),
                         {'resource-usage.telemetry.jsonl': 'absent', 'usage.telemetry.jsonl': 'absent'})

    def test_rows_of_members_that_repeat_a_task(self):
        other = self.plan('one')
        for folder, end in ((self.ws, '10:00:10'), (other, '10:00:20')):
            self.write(folder, 'resource-usage.md', HEADER + pair('run-0001', 'T-0001', at('10:00:00'), at(end)))
        with (other / 'resource-usage.md').open('a', encoding='utf-8') as usage:
            usage.write(pair('run-0002', 'T-0002', at('10:00:00'), at('10:00:30')))
        tasks = [dict(id=ident, alias=alias, title='T', status='Draft', deps=[], sib_deps=[]) for ident, alias in (
            ('demo:T-0001', 'demo:T-0001'), ('one:T-0001', 'one:T-0001'), ('T-0002', 'one:T-0002'))]
        found = plan_view.build_timeline(self.ws, [('demo', self.ws), ('one', other)], tasks, None)['timeline']['rows']
        self.assertEqual([(r['id'], r['work']) for r in found if r['id']], [('demo:T-0001', 10), ('one:T-0001', 20), ('T-0002', 30)])

    def test_both_kinds_of_wait(self):
        found = dict(idle=60, unknown=120, causes=1)
        self.assertEqual(plan_view.waits_text(found, UI), 'No recorded activity: 1 min · Activity not determinable: 2 min (caused by 1 session)')

    def test_sessions_without_a_time_come_last(self):
        found = model(row('run-0001', 'start', 'T-0001', 'n/a') + pair('run-0002', 'T-0001', at('10:00:00'), at('10:00:10')))
        titles = re.findall(r'<caption>([^<]*)', plan_view.session_list(found['sessions'], UI, False))
        self.assertEqual(titles, ['5 Jan 2026 · 1 session', 'no valid time · 1 session'])
        self.assertEqual(plan_view.track_html(dict(sessions=[]), [], []), '')

    def test_axis_marks_near_the_end_and_idle_strips(self):
        for left, last in ((90.0, 0), (90.5, 1)):
            with self.subTest(left=left):
                axis = [dict(kind='active', start=0, end=0, left=left, width=0.0)]
                self.assertEqual(plan_view.axis_html(axis, UI).count('tl-last'), last)
        axis = model(pair('run-0001', 'T-0001', at('10:00:00'), at('11:00:00')) + pair('run-0002', 'T-0001', at('10:00:00', 7), at('11:00:00', 7)))['axis']
        self.assertIn('· 1 d 23 h · No recorded activity</li>', plan_view.axis_html(axis, UI))

    def test_a_complete_record(self):
        self.write(self.ws, 'resource-usage.md', HEADER + pair('run-0001', 'T-0001', at('10:00:00'), at('10:00:10')))
        self.write(self.ws, 'usage.telemetry.jsonl', record('run-0001', 2))
        found = plan_view.build_timeline(self.ws, None, [dict(task('T-0001'), title='First')], None)
        self.assertEqual(plan_view.cost_figures(found['costs'], UI), [('Role cost', '2 USD', 'total · basis: billed')])
        for shown in (plan_view.timeline_report(found, UI), plan_view.header_figures(found['timeline'], UI)):
            self.assertIn('10 s', shown)
            self.assertNotIn('Partial observed time', shown)

    def test_loading_the_module_writes_no_bytecode(self):
        folder = self.root / 'bin'
        folder.mkdir()
        for name in ('plan_view.py', 'plan_timeline.py'):
            shutil.copy(SCRIPTS / name, folder / name)
        environment = {name: value for name, value in os.environ.items() if name not in ('PYTHONDONTWRITEBYTECODE', 'PYTHONPYCACHEPREFIX')}
        code = ('import sys; sys.dont_write_bytecode = True; import plan_view; sys.dont_write_bytecode = False; '
                'assert plan_view.load_timeline() is plan_view.load_timeline(); assert sys.dont_write_bytecode is False')
        done = subprocess.run([sys.executable, '-c', code], cwd=folder, env=environment, capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(sorted(path.name for path in folder.iterdir()), ['plan_timeline.py', 'plan_view.py'])


class Navigation(Workspaces):
    def test_the_box_of_a_related_plan(self):
        progress = '<span class="sibling-progress">1 of 2 tasks complete</span>'
        slug = '<span class="sibling-slug">%s</span>'
        box = '<li><span class="sibling-plan" data-sibling="key">%s</span></li>'
        self.assertEqual(plan_view.plan_box('key', self.ws, 'core', 1, 2, UI),
                         box % (slug % 'Demo' + '<span class="sibling-relation">core</span>' + progress
                                + '<span class="sibling-folder">demo</span><span class="sibling-note">no plan view yet</span>'))
        self.write(self.ws, 'plan.md', 'Text\n')
        self.assertEqual(plan_view.plan_box('key', self.ws, '', 0, 0, UI, 'sibling_no_board'),
                         box % (slug % 'key' + '<span class="sibling-note">no board to show</span>'))
        self.write(self.ws, 'plan-view.html', '')
        self.assertEqual(plan_view.plan_box('key', self.ws, '', 1, 2, UI), '<li><a class="sibling-plan" data-sibling="key" '
                         'href="../demo/plan-view.html">' + slug % 'key' + progress + '</a></li>')

    def test_progress_of_a_delivery_with_a_missing_board(self):
        one = self.plan('one', ('T-0001', 'Complete', 'n/a'))
        gone = self.plans / 'gone'
        for name, folders, partial, total in (('whole', [self.ws, one], False, 3), ('part', [self.ws, gone], True, 2), ('alone', [gone], False, 0)):
            with self.subTest(case=name):
                shown = plan_view.sibling_entry('key', folders, '', UI)
                self.assertEqual(('partial progress' in shown, 'of %d tasks' % total in shown), (partial, total > 0))

    def test_plans_of_a_joint_page(self):
        one = self.plan('one')
        members = [('demo', self.ws), ('one', one)]
        progress = [('demo', '', 1, 2, ''), ('one', '', 0, 0, '')]
        slugs = lambda output: re.findall(r'data-sibling="([^"]*)"', plan_view.initiative_progress(progress, UI, members, output))
        self.write(one, 'plan-view.html', '')
        self.assertEqual(slugs(self.root / 'joint.html'), ['one'])
        self.write(self.ws, 'plan-view.html', '')
        self.assertEqual((slugs(self.root / 'joint.html'), slugs(self.ws / 'plan-view.html'), slugs(None)), (['demo', 'one'], ['one'], ['one']))
        label = lambda *note: re.search(r'aria-label="([^"]*)"', plan_view.initiative_progress(
            [progress[0], ('one', '', 0, 0, *note)], UI, members, None)).group(1)
        self.assertEqual((label(''), label('sibling_no_board')), ('Plans in this delivery', 'Plans in this delivery · partial progress'))

    def test_printed_boxes_have_no_links(self):
        self.assertEqual(plan_view.print_safe('<a class="sibling-plan" data-sibling="a" href="../a/v.html"><b>A\nB</b></a> <a href="x">y</a>'),
                         '<span class="sibling-plan" data-sibling="a"><b>A\nB</b></span> <a href="x">y</a>')


class Stories(Workspaces):
    def story(self, tasks, export=None, summary=None, fields=None):
        page = plan_view.executive_progress_story(export, summary, fields or {}, tasks, False, UI, EXPORT)
        return {plain(title): body for title, body in re.findall(r'<section class="report-section"><h2>(.*?)</h2>(.*?)</section>', page, re.S)}

    def test_progress_from_the_board(self):
        tasks = [dict(status=status) for status in ('Complete', 'Draft', 'In progress', 'Draft')]
        item = '<article class="executive-item"><h3>%s</h3><p>%s</p></article>'
        found = self.story(tasks, fields=dict(validation='make test'))
        self.assertEqual({name: found[name] for name in found if name != 'Current state'}, {
            'What is complete': '<div class="executive-grid">%s</div>' % item % ('What is complete', '1 of 4 recorded tasks are complete.'),
            'Open work': '<div class="executive-grid">%s%s</div>' % (item % ('Draft', '2 recorded tasks are Draft.'),
                                                                     item % ('In progress', '1 recorded task is In progress.')),
            'Next steps': '<ul><li>Continue the remaining recorded work before release.</li></ul>',
            'Evidence and limits': '<p>A validation check is recorded for this plan.</p>'})
        self.assertEqual(found['Current state'],
                         '<div class="executive-progress"><div class="report-figure" aria-hidden="true"><p class="report-count"><b>1</b><span>/4</span></p>'
                         '<p class="report-strip"><i class="s-done"></i><i class="s-draft"></i><i class="s-prog"></i><i class="s-draft"></i></p></div>'
                         '<ul><li>1 of 4 recorded tasks are complete.</li><li>3 recorded tasks remain open or unfinished.</li></ul>'
                         '<p class="executive-note"><strong>Current task states:</strong> Draft: 2 · In progress: 1 · Complete: 1</p></div>')

    def test_progress_at_both_ends(self):
        done = self.story([dict(status='Complete')])
        self.assertEqual(sorted(done), ['Current state', 'What is complete'])
        self.assertNotIn('remain', done['Current state'])
        self.assertEqual(sorted(self.story([dict(status='Draft')])), ['Current state', 'Next steps', 'Open work'])
        self.assertEqual(self.story([]), {'Current state': '<div class="executive-progress"><ul><li>No task board is available.</li></ul></div>'})

    def test_written_prose_replaces_the_derived_lines(self):
        open_work, steps = dict(title='Written', text='work'), ['a', 'b', 'c', 'd']
        written = self.story([dict(status='Draft')], dict(progress=dict(open_work=[open_work], next=['mine'], evidence='seen')), dict(next=steps),
                             dict(validation='make test'))
        self.assertEqual((plain(written['Open work']), plain(written['Next steps']), plain(written['Evidence and limits'])), ('Written work', 'mine', 'seen'))
        self.assertEqual(self.story([dict(status='Draft')], None, dict(next=steps))['Next steps'], '<ul><li>a</li><li>b</li><li>c</li></ul>')
        self.assertEqual(self.story([], None, dict(next=steps))['Next steps'], '<ul><li>a</li><li>b</li><li>c</li></ul>')

    def test_reports_carry_the_purpose_and_the_states(self):
        self.write(self.ws, 'view/summary.json', json.dumps(dict(objective='A written objective.')))
        self.write(self.ws, 'task-board.md', 'States: Ready to run, Complete, Revisión.\n\n'
                   + (self.ws / 'task-board.md').read_text(encoding='utf-8').replace('Ready to run', 'Revisión'))
        code, out, err = self.main()
        self.assertEqual(code, 0, out + err)
        progress = (self.ws / 'plan-view.html').read_text(encoding='utf-8').split('id="print-report-progress"')[1]
        self.assertTrue(progress.startswith(' data-total="2" data-completed="1" data-state-counts="{&quot;Complete&quot;:1,&quot;Revisión&quot;:1}">'))
        self.assertIn('<strong>Purpose:</strong> A written objective.</p>', progress.split('id="print-report-both"')[0])

    def test_reports_of_complete_tasks(self):
        other = self.plan('one')
        for folder, text in ((self.ws, b'## Result\n\nFrom /tmp/x.md \xff.\n'), (other, b'## Result\n\nOther.\n')):
            (folder / 'reports').mkdir()
            (folder / 'reports' / 'T-0001-report.md').write_bytes(text)
        own = 'reports/T-0001-report.md'
        listed = lambda: [dict(id='T-0001', status='Complete', verification=own + ' '),
                          dict(id='one:T-0001', ref='T-0001', member=1, status='Complete', verification=own),
                          dict(id='T-0002', status='Complete', verification=' - '), dict(id='T-0003', status='Complete', verification='n/a'),
                          dict(id='T-0004', status='Draft', verification=own)]
        members = [('demo', self.ws), ('one', other)]
        nothing = dict(result='', check='', path='', local='')
        derived = [dict(result='From [local] �.', check=own, path=own, local=own),
                   dict(result='Other.', check=own, path='../one/' + own, local=own), nothing, nothing, None]
        curated = [dict(derived[0], result='Written.')] + derived[1:]
        tasks_text = {'T-0001': 'Written.', 'T-0004': 'Not yet.'}
        for name, summary, expected in (('no summary', None, derived), ('no declared states', dict(tasks=tasks_text, board_states=None), curated),
                                        ('declared complete', dict(tasks=tasks_text, board_states={'T-0001': 'Complete'}), curated),
                                        ('declared open', dict(tasks=tasks_text, board_states={'T-0001': 'Draft'}), derived)):
            with self.subTest(case=name):
                tasks = listed()
                plan_view.task_reports(self.ws, members, tasks, summary, self.root)
                self.assertEqual([t.get('report') for t in tasks], expected)
        alone = listed()[:1]
        plan_view.task_reports(self.ws, [], alone, None, self.root)
        self.assertEqual(alone[0]['report'], derived[0])

    def test_text_of_task_reports(self):
        full = dict(result='Good & done', check='make test', path='../one/reports/r.md', local='reports/r.md')
        empty = dict(result='', check='', path='', local='')
        card = '<p><b>Result:</b> %s</p><p><b>Check:</b> %s</p><p><b>Report:</b> %s</p>'
        link = '<a href="../one/reports/r.md">../one/reports/r.md</a>'
        for name, report, linked, values in (('linked', full, True, ('Good &amp; done', 'make test', link)),
                                             ('plain', full, False, ('Good &amp; done', 'make test', '../one/reports/r.md')),
                                             ('empty', empty, True, ('no result recorded', 'no check recorded', 'no own report recorded'))):
            with self.subTest(case=name):
                self.assertEqual(plan_view.task_report_html(report, UI, linked), card % values)
        tasks = [dict(id='T-0001', title='One', report=full), dict(id='T-0002', title='Two', report=empty), dict(id='T-0003', title='Three'),
                 dict(id='T-0004', title='Four', report=dict(full, check='see reports/r.md')),
                 dict(id='T-0005', title='Five', report=dict(result='R', check='c', path='p.md'))]
        self.assertEqual(re.findall(r'<tr><td>(.*?)</td><td>(.*?)</td><td>(.*?)</td></tr>', plan_view.task_reports_section(tasks, UI)), [
            ('T-0001 · One', 'Good &amp; done', 'make test<br><small>Report: reports/r.md</small>'),
            ('T-0002 · Two', 'no result recorded', 'no check recorded<br><small>no own report recorded</small>'),
            ('T-0004 · Four', 'Good &amp; done', 'see reports/r.md'), ('T-0005 · Five', 'R', 'c<br><small>Report: p.md</small>')])
        self.assertEqual(plan_view.task_reports_section(tasks[2:3], UI), '')

    def test_order_of_recommendations(self):
        done, ready = dict(task('T-0001', status='Complete'), title='One'), dict(task('T-0002', deps=['T-0001']), title='Two')
        blocked = dict(task('T-0003', deps=['T-0002']), title='Three')
        outside = dict(task('T-0004'), title='Four', sib_deps=[('api', 'T-0009')])
        node = lambda status: [dict(id='x:api:T-0009', status=status)]
        steps = dict(progress=dict(next=['export step']))
        cases = [('question', ([dict(recommendation='advice')], dict(next=['step']), steps, [ready], []), 'advice'),
                 ('question without advice', ([dict(recommendation='')], dict(next=['step']), steps, [ready], []), 'step'),
                 ('executive step', ([], dict(next=[]), steps, [ready], []), 'export step'),
                 ('first that can start', ([], None, None, [done, blocked, ready], []), 'T-0002 · Two'),
                 ('waits outside', ([], None, None, [outside], node('Draft')), None),
                 ('outside is done', ([], None, None, [outside], node('Complete')), 'T-0004 · Four'), ('all done', ([], None, None, [done], []), None)]
        for name, values, expected in cases:
            with self.subTest(case=name):
                shown = plan_view.recommendation_html(*values, UI)
                self.assertEqual(shown, plan_view.executive_section('Recommendation', '<p>%s</p>' % expected) if expected else '')


class Freshness(Workspaces):
    def related(self):
        """demo is the parent of one and two; one reads a brief of api and has a report; the board of lone is outside."""
        report = 'reports/%s-report.md'
        one = self.plan('one', ('T-0001', 'Complete', report % 'T-0001'), ('T-0002', 'Ready to run', report % 'T-0002'),
                        ('T-0003', 'Blocked', report % 'T-0003'), ('T-0004', 'Draft', 'n/a'))
        for number in (1, 2, 3):
            self.write(one, report % ('T-%04d' % number), 'report %d' % number)
        self.write(one, 'task-board.md', (one / 'task-board.md').read_text(encoding='utf-8')
                   .replace('tasks/T-0004.md', '../two/tasks/T-0001.md').replace('tasks/T-0002.md', '../../outside.md'))
        two = self.plan('two', ('T-0001', 'Draft', 'n/a'))
        self.write(two, 'plan-view.html', '')
        self.plan('lone')
        self.write(one, 'AGENTS.md', SIBLINGS + '| two | docs/plans/two | peer |\n| lone | docs/plans/lone | peer |\n')
        self.initiative(self.ws, children={'one': 1, 'two': 1})
        self.initiative(one, parent='demo')
        return one, two

    def file(self, folder, name):
        return digest((folder / name).read_text(encoding='utf-8'))

    def fixed(self, prefix, folder):
        return {prefix + name: self.file(folder, name) if (folder / name).is_file() else 'absent' for name in plan_view.WORKSPACE_INPUTS}

    def scripts(self):
        found = {'%s script' % name.replace('_', '-'): digest((SCRIPTS / ('%s.py' % name)).read_text(encoding='utf-8'))
                 for name in ('plan_view', 'plan_timeline', 'architecture_map')}
        return dict(found, template=digest(TEMPLATE.read_text(encoding='utf-8')), **{'map base': 'absent'})

    def telemetry(self, prefix=''):
        return {prefix + 'resource-usage.telemetry.jsonl': 'absent', prefix + 'usage.telemetry.jsonl': 'absent'}

    def reports(self, prefix=''):
        return {prefix + 'reports/T-%04d-report.md' % n: digest('report %d' % n) for n in (1, 3)}

    def test_every_input_of_one_plan(self):
        one, two = self.related()
        self.write(self.root / 'docs' / 'roadmap-view', 'index.html', '<i data-release="1.0" data-plans="demo"></i>')
        found = plan_view.input_digests(one, TEMPLATE, None, 'all')
        expected = dict(self.fixed('', one), **self.scripts(), **self.telemetry(), **self.reports())
        expected.update({'initiative.json': self.file(one, 'initiative.json'), 'demo:initiative.json': self.file(self.ws, 'initiative.json'),
                         'tasks/T-0001.md': self.file(one, 'tasks/T-0001.md'), 'tasks/T-0003.md': self.file(one, 'tasks/T-0003.md'),
                         '../../outside.md': 'outside the workspace', 'two:tasks/T-0001.md': self.file(two, 'tasks/T-0001.md'),
                         'roadmap link': '../../roadmap-view/index.html#version-1.0'})
        for name in ('two', 'lone', 'demo'):
            for part in ('task-board.md', 'plan.md'):
                expected['%s:%s' % (name, part)] = self.file(self.plans / name, part)
            expected['%s:plan-view.html' % name] = 'present' if name == 'two' else 'absent'
        self.assertEqual(found['inputs'], expected)

    def test_the_record_and_its_overall_digest(self):
        base = self.root / 'base.json'
        for given, mode in ((None, 'default'), (base, 'given')):
            with self.subTest(mode=mode):
                found = plan_view.input_digests(self.ws, TEMPLATE, given, 'changed')
                overall = hashlib.sha256()
                for name, value in [*sorted(found['inputs'].items()), ('--map', mode), ('--map-scope', 'changed')]:
                    overall.update(('%s\0%s\0' % (name, value)).encode('utf-8'))
                self.assertEqual((found['schema'], found['digest'], found['map'], found['map_scope'], list(found['inputs'])),
                                 ('tackle-input-digest/1', overall.hexdigest(), mode, 'changed', sorted(found['inputs'])))

    def test_two_hidden_briefs_are_told_apart(self):
        first, second, third = ('/tmp/%s.md' % name for name in ('a', 'b', 'c'))
        board = (self.ws / 'task-board.md').read_text(encoding='utf-8')
        def inputs(one, two):
            self.write(self.ws, 'task-board.md', board.replace('tasks/T-0001.md', one).replace('tasks/T-0002.md', two))
            return {name for name in plan_view.input_digests(self.ws, TEMPLATE, None, 'all')['inputs'] if '[local]' in name}
        with mock.patch.object(plan_view, 'repo_root', return_value=Path('/work/repo')):
            both = inputs(first, second)
            self.assertEqual(len(both), 2)
            for one, two in ((third, second), (first, third)):
                with self.subTest(one=one, two=two):
                    self.assertEqual(len(both & inputs(one, two)), 1)

    def test_the_map_base_in_use(self):
        self.write(self.root, '.tackle/map/architecture.json', 'the default')
        self.write(self.root, 'mine.json', 'the given')
        for given, text in ((None, 'the default'), (self.root / 'mine.json', 'the given')):
            with self.subTest(text=text):
                self.assertEqual(plan_view.input_digests(self.ws, TEMPLATE, given, 'all')['inputs']['map base'], digest(text))

    def test_every_input_of_a_joint_page(self):
        one, two = self.related()
        members = plan_view.initiative_members(self.ws) + [('gone', self.plans / 'gone')]
        self.assertEqual([key for key, _ in members], ['demo', 'one', 'two', 'gone'])
        self.initiative(self.ws, parent='lone', children={'one': 1, 'two': 1})
        self.initiative(self.plans / 'lone', children={'demo': 1})
        self.write(self.root / 'docs' / 'roadmap-view', 'index.html', '<i data-release="1.0" data-plans="demo"></i>')
        found = plan_view.initiative_digests(members, TEMPLATE, None, 'all')['inputs']
        expected = dict(self.fixed('demo:', self.ws), **self.scripts(), **self.reports('one:'))
        for key, folder in members:
            names = ('task-board.md', 'plan.md', 'AGENTS.md', 'resource-usage.md', 'questions.md', 'initiative.json')
            expected.update({'%s:%s' % (key, name): self.file(folder, name) if (folder / name).is_file() else 'absent' for name in names},
                            **self.telemetry(key + ':'))
            expected['%s:folder' % key] = 'absent' if key == 'gone' else 'present'
            if key != 'demo':
                expected['%s:plan-view.html' % key] = 'present' if key == 'two' else 'absent'
        for key, folder, briefs in (('demo', self.ws, (1, 2)), ('one', one, (1, 3)), ('two', two, (1,))):
            expected.update({'%s:tasks/T-%04d.md' % (key, n): self.file(folder, 'tasks/T-%04d.md' % n) for n in briefs})
        expected.update({'roadmap link': '../../roadmap-view/index.html#version-1.0', 'lone:task-board.md': self.file(self.plans / 'lone', 'task-board.md'), 'one:../../outside.md': 'outside the workspace',
                         'lone:initiative.json': self.file(self.plans / 'lone', 'initiative.json')})
        self.assertEqual(found, expected)

    def test_notes_on_states_that_changed(self):
        one = self.plan('one', ('T-0001', 'Draft', 'n/a'), ('T-0003', 'Draft', 'n/a'), ('T-0010', 'Draft', 'n/a'))
        self.initiative(self.ws, children={'one': 1})
        members = plan_view.initiative_members(self.ws)
        states = {'demo:T-0001': 'Draft', 'T-0002': 'Ready to run', 'one:T-0001': 'Complete', 'one:T-0010': 'Complete', 'T-0008': 'Draft'}
        self.write(self.ws, 'view/summary.json', json.dumps(dict(board_states=states)))
        self.write(self.ws, 'view/export-summary.json', json.dumps(dict(authority=dict(canonical_states={'T-0001': 'Complete'}))))
        joint = ('note: the curated summary (as of ?) describes an earlier board: T-0003: not in the summary → Draft; T-0008: Draft → not on the board; '
                 'T-0010: Complete → Draft; demo:T-0001: Draft → Complete; one:T-0001: Complete → Draft')
        rest = 'note: the executive summary (as of ?) describes an earlier board: T-0002: not in the summary → Ready to run'
        found, notes = quiet(plan_view.check_divergence_notes, self.ws, members)
        self.assertEqual((found[0], found[1].startswith(rest), notes), (joint, True, ''))
        self.assertEqual(plan_view.check_divergence_notes(self.ws)[1:], [rest])
        named = json.dumps(dict(board_states={'demo:T-0003': 'Complete'}))
        self.write(self.ws, 'view/summary.json', named)
        changed = 'T-0003: Complete → Draft'
        self.assertIn(changed, quiet(plan_view.check_divergence_notes, self.ws, members)[0][0])
        self.assertIn(changed, self.main()[2])
        self.write(one, 'plan.md', '# Plan\n\nGate: Lite\n')
        self.assertNotIn('T-0010', quiet(plan_view.check_divergence_notes, self.ws, members)[0][0])
        shutil.rmtree(one)
        self.assertEqual(len(quiet(plan_view.check_divergence_notes, self.ws, members)[0]), 2)
        self.write(self.ws, 'plan.md', '# Plan\n\nGate: Lite\n')
        self.assertEqual(plan_view.check_divergence_notes(self.ws), [])
        self.assertEqual(plan_view.state_divergence_notes(dict(board_states={'T-0001': 'Draft'}), None, []), [])

    def test_summaries_take_the_ids_of_the_page(self):
        tasks = [dict(id='T-0002', ref='T-0002', alias='demo:T-0002', member=0)]
        summary, export = dict(board_states={'demo:T-0002': 'Draft'}, tasks={'demo:T-0002': 'line'}), dict(board_states=None)
        plan_view.qualify_summaries(tasks, 'demo', summary, None, export)
        self.assertEqual((summary, export), (dict(board_states={'T-0002': 'Draft'}, tasks={'T-0002': 'line'}), dict(board_states=None)))


class Gathering(Workspaces):
    def gather(self, strict=False, root=None):
        problems = []
        found, notes = quiet(plan_view.initiative_gather, plan_view.initiative_members(root or self.ws), problems, strict)
        return found, problems, notes.splitlines()

    def test_tasks_edges_and_outside_nodes(self):
        self.write(self.ws, 'AGENTS.md', SIBLINGS + '| api | docs/plans/one | client |\n| gone | docs/plans/gone | later |\n')
        one = self.plan('one', ('T-0001', 'Complete', 'n/a'), ('T-0003', 'Draft', 'n/a', 'T-0001', 'T-0002 [core]', 'T-0007 [far]', 'T-0008 [far]'),
                        ('T-0004', 'Draft', 'n/a', 'T-0007 [far]'))
        self.write(one, 'AGENTS.md', SIBLINGS + '| core | docs/plans/demo | base |\n| far | docs/plans/far | other |\n')
        self.write(one, 'tasks/T-0001.md', '- **Traces to**: R0001\n')
        far = self.plan('far', ('T-0007', 'Draft', 'n/a'), ('T-0008', 'Complete', 'n/a'))
        self.write(self.ws, 'task-board.md', (self.ws / 'task-board.md').read_text(encoding='utf-8').replace(
            'tasks/T-0002.md | -', 'tasks/T-0002.md | T-0009 [gone]'))
        self.initiative(self.ws, contracts=[{'from': 'one:T-0001', 'to': 'demo:T-0002'}, {'from': 'demo:T-0001', 'to': 'api:T-0004'},
                                            {'from': 'gone:T-0009', 'to': 'demo:T-0002'}, {'from': 'gone:T-0005', 'to': 'demo:T-0001'}])
        for linked in (False, True):
            if linked:
                self.write(far, 'plan-view.html', '')
            (text, states, tasks, externals, progress), problems, notes = self.gather()
            self.assertEqual((problems, notes), ([], ['note: the folder of gone was not found', 'outside the initiative: far']))
            self.assertEqual([(t['id'], t['deps'], t['sib_deps'], t['plan'], t['traces'], t['member']) for t in tasks], [
                ('demo:T-0001', [], [('gone', 'T-0005')], 'Demo', '', 0),
                ('T-0002', ['api:T-0001'], [('gone', 'T-0009')], 'Demo', '', 0),
                ('api:T-0001', [], [], 'One', 'R0001', 1),
                ('T-0003', ['api:T-0001', 'T-0002'], [('far', 'T-0007'), ('far', 'T-0008')], 'One', '', 1),
                ('T-0004', ['demo:T-0001'], [('far', 'T-0007')], 'One', '', 1)])
            href = '../far/plan-view.html#task-%s'
            self.assertEqual([(e['id'], e['title'], e['status'], e['href']) for e in externals], [
                ('x:gone:T-0009', 'T-0009', 'Unverifiable', None), ('x:far:T-0007', 'Do T-0007', 'Draft', href % 'T-0007' if linked else None),
                ('x:far:T-0008', 'Do T-0008', 'Complete', href % 'T-0008' if linked else None), ('x:gone:T-0005', 'T-0005', 'Unverifiable', None)])
            self.assertEqual(progress, [('demo', '', 1, 2, ''), ('api', 'client', 1, 3, ''), ('gone', 'later', 0, 0, 'sibling_missing')])

    def test_a_focused_member_shows_no_board(self):
        one = self.plan('one', ('T-0003', 'Draft', 'n/a'))
        self.write(one, 'plan.md', '# Plan\n\nGate: Lite\n')
        self.initiative(self.ws, children={'one': 1})
        (_, _, tasks, _, progress), problems, notes = self.gather()
        self.assertEqual(([t['id'] for t in tasks], progress[1], problems, notes),
                         (['T-0001', 'T-0002'], ('one', '', 0, 0, 'sibling_no_board'), [], ['note: one has no board to show']))

    def test_a_board_that_changes_while_it_is_read(self):
        self.plan('one', ('T-0003', 'Draft', 'n/a'))
        self.initiative(self.ws, children={'one': 1})
        read = plan_view.read_board
        with mock.patch.object(plan_view, 'read_board', side_effect=lambda ws, problems, **kept: ('', [], []) if ws.name == 'one' else read(ws, problems, **kept)):
            self.assertRaisesRegex(OSError, '^the task board of one changed after it was checked$', self.gather)

    def test_a_plan_alone_has_no_plan_name(self):
        tasks = self.gather()[0][2]
        self.assertEqual([(t['id'], 'plan' in t) for t in tasks], [('T-0001', False), ('T-0002', False)])

    def test_every_problem_of_a_member(self):
        self.write(self.ws, 'AGENTS.md', SIBLINGS + '| api | docs/plans/one | client |\n')
        one = self.plan('one')
        self.write(one, 'AGENTS.md', SIBLINGS + '| core | docs/plans/demo | base |\n| far | docs/plans/far | x |\n| bare | docs/plans/bare | x |\n')
        self.plan('far', ('T-0007', 'Draft', 'n/a'))
        line = '| %s | Do it | %s | %s | %s | n/a |\n'
        self.write(one, 'task-board.md', BOARD + line % ('T-0003', '', 'T-0006', 'Odd') + line % ('T-0004', '../../x.md', 'T-0009 [core]', 'Draft')
                   + line % ('T-0005', 'tasks/none.md', 'T-0008 [far], T-0001 [bare], T-0001 [who]', 'Draft')
                   + line % ('T-0005', 'tasks/none.md', '-', 'Draft') + '| T-0006 | short |\n')
        _, problems, _ = self.gather()
        self.assertEqual(problems, [
            'api: task T-0006 has fewer cells than the task table header', 'api: task T-0003 has status Odd, outside the board states',
            'api: task T-0003 names no brief', 'api: task T-0003 depends on unknown task T-0006',
            'api: brief ../../x.md for task T-0004 is outside the workspace',
            "task api:T-0004 depends on T-0009 [core], which is not on the sibling's board", 'api: missing brief tasks/none.md for task T-0005',
            "task api:T-0005 depends on T-0008 [far], which is not on the sibling's board",
            'sibling bare has no tackle-workspace/5 task-board.md at docs/plans/bare',
            'task api:T-0005 depends on T-0001 [who], but no sibling named who is declared', 'api: duplicate task id T-0005'])

    def test_a_strict_page_names_each_member_without_a_board_once(self):
        self.write(self.ws, 'AGENTS.md', SIBLINGS + '| api | docs/plans/one | client |\n')
        self.write(self.ws, 'task-board.md', (self.ws / 'task-board.md').read_text(encoding='utf-8').replace(
            'tasks/T-0002.md | -', 'tasks/T-0002.md | T-0009 [api]'))
        self.initiative(self.ws, contracts=[{'from': 'api:T-0009', 'to': 'demo:T-0002'}, {'from': 'demo:T-0002', 'to': 'one:T-0009'}])
        self.assertEqual(self.gather(strict=True)[1:], (['sibling api has no tackle-workspace/5 task-board.md at docs/plans/one'], []))


class Command(Workspaces):
    def test_help(self):
        code, out, _ = self.main('--help')
        shown = ' '.join(out.split())
        self.assertEqual(code, 0)
        for text in ('Write the plan view of a workspace.', 'the project map (tackle-map/1) to draw before and after the plan',
                     'draw the whole map, or only the changed components with their neighbors (default all)',
                     'compare the input digests recorded in the page with the inputs now, and write nothing', '--page FRAGMENT',
                     'write an auxiliary page: the plan view base around this HTML body fragment',
                     'write one page over the workspace and its declared siblings (one hop), or check it with --check'):
            with self.subTest(text=text):
                self.assertIn(text, shown)

    def test_wrong_use(self):
        code, _, err = self.main('--initiative', '--page', 'x.html')
        self.assertEqual((code, err.splitlines()[-1]), (2, 'plan_view.py: error: --initiative takes no --page'))
        usage = 'usage: the template needs one html block and the workspace must be a directory\n'
        self.write(self.root, 'two.md', '```html\na\n```\n```html\nb\n```\n')
        self.assertEqual(self.main(template=self.root / 'two.md'), (2, '', usage))
        self.assertEqual(self.main(ws=self.plans / 'gone'), (2, '', usage))

    def test_files_that_cannot_be_read_or_written(self):
        missing = self.root / 'none.md'
        self.assertEqual(self.main(template=missing), (2, '', "cannot read the template: [Errno 2] No such file or directory: '%s'\n" % missing))
        with mock.patch.object(sys, 'argv', ['plan_view.py', str(self.ws), 'x.html']):
            with self.assertRaises(SystemExit) as stop:
                quiet(plan_view.main)
        self.assertEqual(stop.exception.code, 2)
        self.write(self.root, 'slots.md', '```html\n<head></head>{{unheard}}\n```\n')
        self.assertEqual(self.main(template=self.root / 'slots.md'), (2, '', "the template names unknown slots: 'unheard'\n"))
        with mock.patch.object(plan_view.os, 'replace', side_effect=OSError('disk full')):
            self.assertEqual(self.main(), (2, '', 'cannot write the output: disk full\n'))
        self.assertEqual([path.name for path in self.ws.glob('.*')], ['.plan-view.html.partial'])
        (self.ws / 'task-board.md').rename(self.ws / 'board.md')
        (self.ws / 'task-board.md').symlink_to('board.md')
        for joint in (False, True):
            with self.subTest(joint=joint):
                if joint:
                    self.initiative(self.ws, children={'one': 1})
                code, out, err = self.main()
                self.assertEqual((code, out, 'cannot read the task board: [Errno ' in err), (2, '', True))

    def test_both_summaries_are_required(self):
        for name in ('summary.json', 'export-summary.json'):
            (self.ws / 'view' / name).unlink()
        self.assertEqual(self.main(), (1, '', 'view incomplete: missing curated summary view/summary.json, view/export-summary.json\n'))

    def test_empty_records(self):
        self.write(self.ws, 'plan.md', '')
        self.assertEqual(self.refusals(), ['plan.md is missing or empty'])
        self.write(self.ws, 'task-board.md', '# Board\n')
        self.assertEqual(self.refusals(), ['plan.md is missing or empty', 'the board has no task rows'])
        (self.ws / 'task-board.md').unlink()
        self.assertEqual(self.refusals(), ['plan.md is missing or empty', 'task-board.md is missing or empty'])
        self.assertEqual(self.refusals('--initiative'),
                         ['plan.md is missing or empty', 'sibling demo has no tackle-workspace/5 task-board.md at docs/plans/demo'])
        self.write(self.ws, 'initiative.json', '{"children": {"one": 1}}')
        self.assertEqual(self.refusals(), ['plan.md is missing or empty', 'task-board.md is missing or empty'])

    def test_prose_that_declares_no_states(self):
        note = 'note: %s declares no board states, so its status prose cannot be checked for staleness\n'
        curated, executive = note % 'the curated summary', note % 'the executive summary'
        pairs = [dict(title='A', text='b')]
        cases = [(dict(now='x'), {}, curated), (dict(next=['x']), {}, curated), (dict(you=['x']), {}, curated), (dict(title='x'), {}, '')]
        cases += [({}, dict(progress={key: value}), executive) for key, value in (
            ('achievements', pairs), ('open_work', pairs), ('current_dependency', 'x'), ('next', ['x']), ('evidence', 'x'))]
        cases += [({}, dict(progress=dict(meaning='x')), '')]
        for summary, export, expected in cases:
            with self.subTest(summary=summary, export=export):
                self.write(self.ws, 'view/summary.json', json.dumps(summary))
                self.write(self.ws, 'view/export-summary.json', json.dumps(export))
                self.assertEqual(self.main(), (0, '', expected))

    def test_maps_that_cannot_be_used(self):
        base, delta = self.root / 'base.json', self.ws / 'map-delta.json'
        good = json.dumps(dict(schema='tackle-map/1', project='Demo', summary='A demo.', components=[], relations=[]))
        parse = lambda text: str(plan_view.read_json(text)[1])
        for text in ('[]', '{"schema": "other"}'):
            with self.subTest(text=text):
                base.write_text(text, encoding='utf-8')
                self.assertEqual(self.refusals('--map', base), ['the base map is not schema tackle-map/1'])
        base.write_text('{', encoding='utf-8')
        self.assertEqual(self.refusals('--map', base), ['cannot read the base map ' + parse(base)])
        base.write_text(good, encoding='utf-8')
        delta.write_text('{', encoding='utf-8')
        self.assertEqual(self.refusals('--map', base), ['cannot read the map delta ' + parse(delta)])
        delta.write_text('{}', encoding='utf-8')
        found = self.refusals('--map', base)
        self.assertTrue(found and all(line.startswith('map: ') for line in found), found)
        with (self.ws / 'task-board.md').open('a', encoding='utf-8') as board:
            board.write('| T-0003 | Do it | tasks/none.md | - | Draft | n/a |\n')
        found = self.refusals('--map', base)
        self.assertEqual((found[0], found[1][:5]), ('missing brief tasks/none.md for task T-0003', 'map: '))
        self.write(self.ws, 'task-board.md', BOARD + '| T-0001 | Do it | tasks/T-0001.md | - | Draft | n/a |\n')
        with mock.patch.object(plan_view, 'load_map_recipe', side_effect=ImportError('no module')):
            self.assertEqual(self.main('--map', base), (2, '', 'cannot load the architecture map script: no module\n'))
        delta.unlink()
        for options, shown in ((('--map', self.root / 'none.json'), True), ((), False)):
            with self.subTest(options=options):
                self.assertEqual(self.main(*options)[0], 0)
                page = (self.ws / 'plan-view.html').read_text(encoding='utf-8')
                self.assertEqual(('<section class="sec" id="architecture" data-map="none">' in page, 'href="#architecture"' in page), (shown, shown))


class Assembly(Workspaces):
    """What main puts around the sections."""

    def page(self, *options):
        code, out, err = self.main(*options)
        self.assertEqual(code, 0, out + err)
        return (self.ws / 'plan-view.html').read_text(encoding='utf-8')

    def titled(self, heading, **summary):
        self.write(self.ws, 'plan.md', heading + '\n\n## Objective\n\nThe goal of the plan is to show recorded work.\n')
        self.write(self.ws, 'view/summary.json', json.dumps(summary))
        page = self.page()
        hero = re.search(r'<section class="hero" data-title-size="(\w+)"><div class="hero-copy"><p class="kicker">(.*?)</p><h1>(.*?)</h1>(.*?)<p class="hero-link">', page, re.S)
        return page, hero.groups()

    def test_titles_and_objective(self):
        goal = '<p class="objective">%s</p>'
        plan_goal = goal % 'The goal of the plan is to show recorded work.'
        self.assertEqual(self.titled('# Big plan — One — two')[1], ('short', 'Big plan', 'One — two', plan_goal))
        self.assertEqual(self.titled('# Only a title')[1], ('short', UI['kicker'], 'Only a title', plan_goal))
        self.assertEqual(self.titled('# Big plan — One', title='Written', kicker='Mine', objective='My goal.')[1], ('short', 'Mine', 'Written', goal % 'My goal.'))
        self.write(self.ws, 'plan.md', '# Plan — One\n\nThe plan has no goal.\n')
        self.write(self.ws, 'view/summary.json', '{}')
        self.assertNotIn('<p class="objective">', self.page())

    def test_long_titles(self):
        for count, size, brand in ((28, 'short', 28), (29, 'long', 29), (40, 'long', 40), (41, 'long', 39)):
            with self.subTest(count=count):
                page, hero = self.titled('# ' + 'x' * count)
                self.assertEqual(hero[0], size)
                self.assertIn('>%s%s<' % ('x' * brand, '…' if count > 40 else ''), page.split('<main')[0].split('<title>')[1].split('</title>')[1])
                self.assertIn('--title-word:%d}' % count, page)
        self.write(self.ws, 'view/export-summary.json', json.dumps(dict(title='y' * 50)))
        self.assertIn('--title-word:50}', self.page())

    def test_the_menu_lists_the_sections_shown(self):
        menu = lambda page: re.findall(r'<a href="#([\w-]+)">', re.search(r'<nav\b[^>]*class="[^"]*nav[^"]*".*?</nav>', page, re.S).group(0))
        start, end = ['snapshot', 'timeline', 'waiting'], ['requirements', 'decisions', 'export']
        self.assertEqual(menu(self.page()), start + ['graph', 'tasks'] + end)
        self.write(self.ws, 'view/summary.json', json.dumps(dict(outcomes=[dict(title='A', text='b')])))
        self.assertEqual(menu(self.page('--map', self.root / 'none.json')), start + ['overview', 'graph', 'tasks', 'architecture'] + end)
        self.write(self.ws, 'view/summary.json', '{}')
        self.write(self.ws, 'plan.md', 'Gate: Lite\n# Fix it\n\n- Purpose / requirements: R0001 the parser works.\n- State: Ready at last\n')
        page = self.page()
        self.assertEqual(menu(page), start + end)
        island = json.loads(re.search(r'<script[^>]*id="plan-view-data"[^>]*>(.*?)</script>', page, re.S).group(1))
        self.assertEqual((island['snapshot'], island['focused']), ('Ready at last', True))

    def test_the_data_of_the_page(self):
        self.write(self.ws, 'plan.md', '# Plan — Demo\n\n| ID | Behavior | Check |\n|---|---|---|\n| R0010 | ten | c |\n| R2000 | two | c |\n| R0031 | none | c |\n')
        self.write(self.ws, 'tasks/T-0001.md', '- **Traces to**: R2000, R0010\n')
        self.write(self.ws, 'task-board.md', BOARD + '| T-0003 | Do <b> & é | tasks/T-0001.md | T-0002, T-0001, T-0002 | Draft | n/a |\n'
                   '| T-0001 | One | tasks/T-0001.md | - | Complete | n/a |\n| T-0002 | Two | tasks/T-0002.md | - | Draft | n/a |\n')
        self.write(self.ws, 'briefs/é.md', '')
        self.write(self.ws, 'task-board.md', (self.ws / 'task-board.md').read_text(encoding='utf-8').replace('tasks/T-0002.md', 'briefs/é.md'))
        page = self.page()
        raw = re.search(r'<script[^>]*id="plan-view-data"[^>]*>(.*?)</script>', page, re.S).group(1)
        self.assertIn(r'Do \u003cb\u003e \u0026 \u00e9', raw)
        found = json.loads(raw)
        self.assertEqual([(t['id'], t['deps']) for t in found['tasks']], [('T-0001', []), ('T-0002', []), ('T-0003', ['T-0001', 'T-0002'])])
        self.assertEqual(list(found['requirements'].items()), [('R0010', ['T-0001', 'T-0003']), ('R0031', []), ('R2000', ['T-0001', 'T-0003'])])
        chips = {name: plain(chip) for name, chip in re.findall(r'<button[^>]*data-filter="([^"]*)"[^>]*>(.*?)</button>', page, re.S)}
        self.assertTrue(any(text.endswith('2') for text in chips.values()), chips)
        self.assertEqual(sum(int(re.search(r'\d+$', text).group(0)) for text in chips.values()), 6)
        meta = re.search(r'<meta name="tackle-input-digest" content="([^"]*)">', page).group(1)
        self.assertIn(r'briefs/\u00e9.md', meta)
        self.assertTrue(page.endswith('</html>\n'), page[-40:])
        self.assertRegex(page, r'<meta name="tackle-file-revision" content="[0-9a-f]{16}"')

    def test_related_plans_and_advice_open_each_report(self):
        one = self.plan('one')
        self.write(self.ws, 'questions.md', '## Q-0001 · One · open\nRecommendation: go left\n')
        opening = ('<div class="report-body"><section class="report-section"><h2>Recommendation</h2><p>go left</p></section>'
                   '<section class="report-section report-siblings"><h2>%s</h2>')
        self.initiative(self.ws, parent='one')
        self.assertEqual(self.page().count(opening % 'Parent plan'), 3)
        self.write(self.ws, 'AGENTS.md', SIBLINGS + '| first | docs/plans/one | api |\n')
        self.assertEqual(self.page().count(opening % 'Sibling plans'), 3)
        self.initiative(self.ws, children={'one': 1})
        self.assertEqual(self.page().count(opening % 'Plans in this delivery'), 3)


if __name__ == '__main__':
    unittest.main()
