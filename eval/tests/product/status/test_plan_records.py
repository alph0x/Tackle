"""What plan_view.py reads from the records of a plan and its members, and the exact figures, digests and refusals it
derives from them. The pure functions run in this process; the refusals go through main. All data is synthetic."""
import contextlib
import hashlib
import html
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

from test_plan_costs import HEADER, SCRIPTS, at, pair, record, row
import plan_view

TEMPLATE = SCRIPTS.parent / 'references' / 'plan-view.template.md'

UI, EXPORT = plan_view.UI['en'], plan_view.EXPORT_UI['en']
BOARD = ('# Board\n\nSchema: tackle-workspace/5\n\n| Task | What | Brief | Depends on | Status | Verification |\n'
         '|---|---|---|---|---|---|\n')


def task(ident, status='Ready to run', deps=()):
    return dict(id=ident, status=status, deps=list(deps))


def plain(fragment):
    return ' '.join(html.unescape(re.sub(r'<[^>]+>', ' ', fragment)).split())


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
        page = plan_view.waiting_section(plan_view.waiting_rows(questions, [], [], UI), [], UI)
        self.assertIn('<li><b>One</b><span>Determines: the path</span><span>Recommendation: go left</span><span>Cost: two days</span></li>'
                      '<li><b>Untitled</b></li>', page)

    def test_codes_of_known_tasks_read_as_titles(self):
        titles = {'demo:T-0001': 'Pay', 'one:T-0001': 'Refund', 'T-0001': 'No plan'}
        for text, plan, shown in (('End T-0001.', 'demo', 'End “Pay”.'), ('End `T-0001`, then', 'one', 'End “Refund”, then'), ('one:T-0001 (T-0001)', 'demo', '“Refund” (“Pay”)'),
                                  ('T-0001 [one] first', 'demo', '“Refund” first'), ('T-0001 [two] first', 'demo', 'T-0001 [two] first'), ('T-0001', '', '“No plan”'),
                                  ('`T-0002` or T-0001x', 'demo', '`T-0002` or T-0001x'), ('See logs/T-0001/a.md', 'demo', 'See logs/T-0001/a.md'),
                                  ('See T-0001/a.md and x-T-0001', 'demo', 'See T-0001/a.md and x-T-0001'), ('T-0001-report', 'demo', 'T-0001-report'), ('See T-0001.md.', 'demo', 'See T-0001.md.')):
            with self.subTest(text=text):
                item = dict(id='Q-0001', title=text, cost='', other=text)
                self.assertEqual(plan_view.with_titles(item, ('title', 'cost', 'gone'), titles, plan), dict(item, title=shown))

    def test_each_plan_reads_its_own_codes(self):
        text = 'End T-0002 first'
        asks = '# Questions\n\n## Q-0001 · Why T-0002? · open\n**Determines**: {0}\nRecommendation: {0}\n**Cost**: {0}\n'.format(text)
        duties = '\n## Obligations\n\n| Obligation | What | Owner | Trigger | State |\n|---|---|---|---|---|\n| O-0001 | Sign T-0002 | owner | After T-0002 | open |\n'
        one = self.plan('one', ('T-0002', 'Draft', 'n/a'), ('T-0003', 'Blocked', 'Needs T-0002'), title='First part')
        self.write(one, 'task-board.md', (one / 'task-board.md').read_text(encoding='utf-8').replace('Do T-0002', 'Child work') + duties)
        self.write(one, 'questions.md', asks)
        board = self.ws / 'task-board.md'
        board.write_text(board.read_text(encoding='utf-8').replace('Do T-0002', 'Own work'), encoding='utf-8')
        self.initiative(self.ws, children={'one': 1})
        for own, shown in (('', 'Child work'), (asks, 'Own work')):
            with self.subTest(shown=shown):
                self.write(self.ws, 'questions.md', own)
                self.assertEqual(self.main()[0], 0)
                page = (self.ws / 'plan-view.html').read_text(encoding='utf-8')
                self.assertIn('<h2>Recommendation</h2><p>End “%s” first</p>' % shown, page)
        waiting = plain(re.search(r'<section class="sec waiting".*?</section>', page, re.S).group(0))
        for plan in ('Own work', 'Child work'):
            self.assertIn('Why “{0}”? Determines: End “{0}” first Recommendation: End “{0}” first Cost: End “{0}” first'.format(plan), waiting)
        self.assertIn('Do T-0003 Blocked · Needs “Child work”', waiting)
        self.assertIn('Sign “Child work” Trigger: After “Child work”', waiting)
        self.assertIn('<li><b>O-0001 · Sign T-0002</b><span>Trigger: After T-0002</span></li>', page)

    def test_an_empty_obligation_invents_no_text(self):
        owed = [dict(obligation='O-0001', owner='owner'), dict(obligation='O-0002', owner='owner', what='Sign', trigger='')]
        rows = plan_view.waiting_rows([], [], owed, UI)
        self.assertEqual(rows, [('Open obligations', [('O-0001', '', []), ('O-0002', 'Sign', [])])])
        self.assertIn('<ul class="status-list"><li><b>Untitled</b></li><li><b>Sign</b></li></ul>', plan_view.waiting_section(rows, [], UI))

    def test_a_text_with_codes_points_to_the_technical_part(self):
        """The reader sees where the text is; the technical part of the parent holds it whole, a child's too."""
        one = self.plan('one', ('T-0003', 'Blocked', 'Needs `T-0099`'), ('T-0004', 'Blocked', 'Needs the `bank`'), ('T-0005', 'Blocked', 'Since session 5, after 3 hours'), title='First part')
        self.write(one, 'questions.md', '# Questions\n\n## Q-0001 · Keep one-more? · open\n**Determines**: `D-0007`\nRecommendation: Read docs/a.md\n')
        self.plan('one-more')
        self.initiative(self.ws, children={'one': 1})
        self.assertEqual(self.main()[0], 0)
        page = (self.ws / 'plan-view.html').read_text(encoding='utf-8')
        waiting = plain(re.search(r'<section class="sec waiting".*?</section>', page, re.S).group(0))
        self.assertTrue(waiting.endswith('Open questions See Technical detail Determines: See Technical detail Recommendation: See Technical detail '
                                         'Tasks waiting or blocked Do T-0003 Blocked · See Technical detail Do T-0004 Blocked · Needs the bank Do T-0005 Blocked · See Technical detail'), waiting)
        technical = plain(page[page.index('id="technical"'):page.index('class="print-reports"')])
        for text in ('Waiting on you 4 records', 'Q-0001 · Keep one-more? Determines: `D-0007` Recommendation: Read docs/a.md', 'T-0003 · Do T-0003 Blocked · Needs `T-0099`',
                     'T-0005 · Do T-0005 Blocked · Since session 5, after 3 hours'):
            self.assertIn(text, technical)
        self.assertIn('<h2>Recommendation</h2><p>Do T-0002</p>', page)
        self.write(self.ws, 'questions.md', '# Questions\n\n## Q-0002 · First? · open\nRecommendation: end one-more\n')
        self.assertEqual(self.main()[0], 0)
        self.assertNotIn('<p>end one-more</p>', (self.ws / 'plan-view.html').read_text(encoding='utf-8'))

    def test_curated_summary(self):
        pairs = [dict(title=' A ', text=' b '), dict(title='A'), dict(text='b'), 'loose']
        data = dict(title=' T ', outcomes=pairs, tasks={'T-0001': ' one ', 'demo:T-0002': 'two', 'x T-0003': 'no', 'T-0004': ''},
                    milestones={'M': ' first ', 'N': 3, 'O': dict(text='no title'), 'P': dict(title='second', text=' why ')}, now='now', next=[' step ', '', 4], you=['ask', ' ', 5],
                    decisions=[dict(text='chosen', date=' today '), dict(date='never')], as_of='then', board_states={'T-0001': 'Draft', 'T-0002': 3})
        expected = dict(title='T', kicker='', objective='', outcomes=[dict(title='A', text='b')], tasks={'T-0001': 'one', 'demo:T-0002': 'two'},
                        milestones={'M': dict(title='first', text=''), 'P': dict(title='second', text='why')}, now='now', next=['step'], owner=['ask'], decisions=[dict(text='chosen', date='today')],
                        as_of='then', board_states={'T-0001': 'Draft'})
        for name in ('view/summary.json', 'summary.json'):
            with self.subTest(name=name):
                folder = self.root / name.replace('/', '-')
                self.write(folder, name, json.dumps(data))
                self.assertEqual(plan_view.load_summary(folder), expected)
        self.write(self.ws, 'view/summary.json', '{"next": "step", "you": {"a": 1}}')
        self.assertEqual([plan_view.load_summary(self.ws)[name] for name in ('next', 'owner')], [[], []])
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


class Costs(Workspaces):
    def test_loading_the_module_writes_no_bytecode(self):
        folder = self.root / 'bin'
        folder.mkdir()
        for name in ('plan_view.py', 'plan_costs.py'):
            shutil.copy(SCRIPTS / name, folder / name)
        environment = {name: value for name, value in os.environ.items() if name not in ('PYTHONDONTWRITEBYTECODE', 'PYTHONPYCACHEPREFIX')}
        code = ('import sys; sys.dont_write_bytecode = True; import plan_view; sys.dont_write_bytecode = False; '
                'assert plan_view.load_costs() is plan_view.load_costs(); assert sys.dont_write_bytecode is False')
        done = subprocess.run([sys.executable, '-c', code], cwd=folder, env=environment, capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(sorted(path.name for path in folder.iterdir()), ['plan_costs.py', 'plan_view.py'])


class Navigation(Workspaces):
    def test_the_box_of_a_related_plan(self):
        progress = '<span class="sibling-progress">1 of 2 tasks complete</span>'
        slug = '<span class="sibling-slug">%s</span>'
        box = '<li><span class="sibling-plan" data-sibling="key">%s</span></li>'
        self.assertEqual(plan_view.plan_box('key', self.ws, 'core', 1, 2, UI),
                         box % (slug % 'Demo' + '<span class="sibling-relation">core</span>' + progress
                                + '<span class="sibling-note">no plan view yet</span>'))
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

class Stories(Workspaces):
    def story(self, tasks, export=None, summary=None, fields=None):
        page = plan_view.executive_progress_story(export, summary, fields or {}, tasks, False, UI, EXPORT)
        return {plain(title): body for title, body in re.findall(r'<section class="report-section"><h2>(.*?)</h2>(.*?)</section>', page, re.S)}

    def test_progress_from_the_board(self):
        tasks = [dict(status=status) for status in ('Complete', 'Draft', 'In progress', 'Draft')]
        item = '<article class="executive-item"><h3>%s</h3><p>%s</p></article>'
        found = self.story(tasks, fields=dict(validation='make test'))
        self.assertEqual({name: found[name] for name in found if name != 'Current state'}, {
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
        self.assertEqual(sorted(done), ['Current state'])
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

    def test_order_of_recommendations(self):
        done, ready = dict(task('T-0001', status='Complete'), title='One'), dict(task('T-0002', deps=['T-0001']), title='Two')
        blocked = dict(task('T-0003', deps=['T-0002']), title='Three')
        outside = dict(task('T-0004'), title='Four', sib_deps=[('api', 'T-0009')])
        node = lambda status: [dict(id='x:api:T-0009', status=status)]
        steps = dict(progress=dict(next=['export step']))
        cases = [('question', ([dict(recommendation='`advice`')], dict(next=['step']), steps, [ready], []), 'advice'),
                 ('question about a workspace', ([dict(recommendation='end one-more first')], dict(next=['step']), steps, [ready], []), 'step'),
                 ('question without advice', ([dict(recommendation='')], dict(next=['step']), steps, [ready], []), 'step'),
                 ('executive step', ([], dict(next=[]), steps, [ready], []), 'export step'),
                 ('first that can start', ([], None, None, [done, blocked, ready], []), 'Two'),
                 ('the work of a child', ([], None, None, [dict(task('T-0005', deps=['one:T-0001']), title='Own'), dict(task('one:T-0001'), title='Theirs')], []), 'Theirs'),
                 ('waits outside', ([], None, None, [outside], node('Draft')), None),
                 ('outside is done', ([], None, None, [outside], node('Complete')), 'Four'), ('all done', ([], None, None, [done], []), None)]
        for name, values, expected in cases:
            with self.subTest(case=name):
                shown = plan_view.recommendation_html(*values, ['one-more'], UI)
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
                 for name in ('plan_view', 'plan_costs', 'architecture_map')}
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
        expected.update({'accepted-inputs.json': 'absent', 'initiative.json': self.file(one, 'initiative.json'), 'demo:initiative.json': self.file(self.ws, 'initiative.json'),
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
            names = ('task-board.md', 'plan.md', 'AGENTS.md', 'resource-usage.md', 'questions.md', 'initiative.json', 'view/summary.json', 'summary.json')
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
                self.assertEqual('<section class="sec" id="architecture" data-map="none">' in page, shown)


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
        hero = re.search(r'<section class="hero" data-title-size="(\w+)"><div class="hero-copy"><p class="kicker">(.*?)</p><h1>(.*?)</h1>(.*?)</div><aside', page, re.S)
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
        start, end = ['snapshot', 'journey', 'waiting'], ['export', 'technical']
        self.assertEqual(menu(self.page()), start + ['graph', 'tasks'] + end)
        self.write(self.ws, 'view/summary.json', json.dumps(dict(outcomes=[dict(title='A', text='b')])))
        self.assertEqual(menu(self.page('--map', self.root / 'none.json')), start + ['overview', 'graph', 'tasks'] + end)
        self.write(self.ws, 'view/summary.json', '{}')
        self.write(self.ws, 'plan.md', 'Gate: Lite\n# Fix it\n\n- Purpose / requirements: R0001 the parser works.\n- State: Ready at last\n')
        page = self.page()
        self.assertEqual(menu(page), ['snapshot', 'waiting'] + end)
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

def steps(*states):
    return [dict(title='Step %d' % n, text='', state=state) for n, state in enumerate(states, 1)]


class FirstReading(Workspaces):
    """The parts a reader sees first: the journey, the costs, the handoffs and the child plans."""

    def test_the_journey_on_the_page(self):
        item = ('<li class="step is-%s"><span class="step-mark" aria-hidden="true">%s</span><div><h3>%s <span class="step-state">%s</span></h3>%s</div></li>')
        found = [dict(title='First <b>', text='Left <i>', state='done'), dict(title='Second', text='', state='now'),
                 dict(title='Third', text='', state='blocked'), dict(title='Fourth', text='', state='later')]
        shell = ('<section class="sec journey" id="journey"><header class="sec-head"><h2>Journey</h2><p class="sec-lede">%s</p></header>'
                 '<ol class="journey-steps">%s</ol>%s</section>')
        items = (item % ('done', '✓', 'First &lt;b&gt;', 'Complete', '<p>Left &lt;i&gt;</p>') + item % ('now', '', 'Second', 'Now', '')
                 + item % ('blocked', '', 'Third', 'Blocked', '') + item % ('later', '', 'Fourth', 'Later', ''))
        self.assertEqual(plan_view.journey_section(found, True, [], UI), shell % ('1 of 4 milestones complete. Now: Second. Blocked: Third.', items, ''))
        self.assertEqual(plan_view.journey_section(found[:1], False, [('Role cost', '3 USD', 'total')], UI),
                         shell % ('1 of 1 step complete.', items.split('</li>')[0] + '</li>',
                                  '<dl class="cost-figures"><div><dt>Role cost</dt><dd><b>3 USD</b><span>total</span></dd></div></dl>'))
        self.assertEqual(plan_view.journey_section([], True, [('Role cost', '3 USD', '')], UI), '')
        self.assertIn('0 of 3 steps complete. Now: Step 1, Step 3. Waiting on you: Step 2.</p>', plan_view.journey_section(steps('now', 'waiting', 'now'), False, [], UI))

    def test_the_journey_in_print(self):
        lines = '<ol class="report-journey"><li class="is-done"><b>Step 1</b><span>Complete</span></li><li class="is-waiting"><b>Step 2</b><span>Waiting on you</span></li></ol>'
        section = plan_view.executive_section
        self.assertEqual(plan_view.journey_report(steps('done', 'waiting'), 0, [], UI), section('Journey', lines))
        self.assertEqual(plan_view.journey_report(steps('done', 'waiting'), 3, [], UI),
                         section('Journey', lines + '<p class="executive-note">Steps not listed here: 3.</p>'))
        self.assertEqual(plan_view.journey_report([], 3, [], UI), section('Journey', '<p class="executive-note">Steps not listed here: 3.</p>'))
        self.assertEqual(plan_view.journey_report([], 0, [('Role cost', '3 USD', 'total'), ('Note', 'x', '')], UI),
                         section('Cost', '<ul><li>Role cost · 3 USD · total</li><li>Note · x</li></ul>'))
        self.assertEqual(plan_view.journey_report([], 0, [], UI), '')

    def test_a_long_journey_folds_its_first_complete_steps(self):
        """The page keeps every step, in order."""
        cases = [(['done'] * 12, 0), (['done'] * 13, 13), (['done'] * 2 + ['now'] + ['later'] * 5 + ['done'] * 5, 2), (['done'] + ['now'] * 12, 0), (['later'] * 13, 0)]
        for states, folded in cases:
            with self.subTest(states=states):
                page = plan_view.journey_section(steps(*states), False, [], UI)
                fold = re.search(r'<li class="step is-done"><span class="step-mark" aria-hidden="true">✓</span><details><summary>(\d+) steps complete</summary>'
                                 r'<ol class="journey-steps">(.*?)</ol></details></li>', page)
                self.assertEqual((fold.group(1), fold.group(2).count('<h3>')) if fold else None, (str(folded), folded) if folded else None)
                self.assertEqual(re.findall(r'<h3>Step (\d+) ', page), [str(n) for n in range(1, len(states) + 1)])

    def test_the_heading_counts_milestones_only_when_every_step_is_one(self):
        self.write(self.ws, 'plan.md', '# Plan — Demo\n\n| Milestone | Requirement owners |\n|---|---|\n| First | T-0001 |\n| Second | T-0002 |\n')
        board = (self.ws / 'task-board.md').read_text(encoding='utf-8')
        for extra, heading in (('', '1 of 2 milestones complete.'), ('| T-0003 | More | tasks/T-0002.md | - | Skipped | n/a |\n', '1 of 2 milestones complete.'),
                               ('| T-0003 | More | tasks/T-0002.md | - | Draft | n/a |\n', '1 of 3 steps complete.')):
            with self.subTest(extra=extra):
                self.write(self.ws, 'task-board.md', board + extra)
                self.assertEqual(self.main()[0], 0)
                self.assertIn('<p class="sec-lede">%s' % heading, (self.ws / 'plan-view.html').read_text(encoding='utf-8'))

    def test_a_report_lists_every_milestone_and_counts_other_steps(self):
        states = {(16, 14): 'Waiting on owner', (16, 15): 'Blocked'}
        row, line = '| T-%04d | Do %d | tasks/T-0002.md | - | %s | n/a |\n', '| M%d | Result %d | T-%04d |\n'
        for count, milestones, listed, more in ((12, 2, 12, None), (13, 2, 2, '11'), (14, 14, 14, None), (13, 0, 1, '12'), (16, 2, 4, '12')):
            with self.subTest(count=count, milestones=milestones):
                self.write(self.ws, 'plan.md', '# Plan — Demo\n\n| Milestone | Observable result | Requirement owners |\n|---|---|---|\n'
                           + ''.join(line % (n, n, n) for n in range(1, milestones + 1)))
                self.write(self.ws, 'task-board.md', BOARD + ''.join(row % (n, n, states.get((count, n), 'Draft')) for n in range(1, count + 1)))
                self.assertEqual(self.main()[0], 0)
                report = (self.ws / 'plan-view.html').read_text(encoding='utf-8').split('id="print-report-both"')[1]
                self.assertEqual(len(re.findall(r'<li class="is-\w+">', report)), listed)
                self.assertEqual(re.findall(r'Steps not listed here: (\d+)', report), [more] if more else [])
                road = re.search(r'<h2>Road map</h2>(.*?)</section>', report, re.S)
                self.assertEqual(road.group(1).count('<h3>') if road else 0, listed if milestones else 0)

    def test_milestone_words_without_codes(self):
        tasks = [dict(task('T-0001'), title='Pay'), dict(task('T-0002'), title='Refund')]
        for key, result, title in (('First', 'Shops `sell`', 'Shops sell'), ('First', 'T-0001 passes', 'First'), ('M-0001', 'See eval/run.py', 'Pay, Refund'), ('First', 'Refunds arrive in 2 days', 'Refunds arrive in 2 days'),
                                   ('M0001', '', 'Pay, Refund'), ('Base', '', 'Base'), ('one-more', 'Kept in one-more', 'Pay, Refund')):
            with self.subTest(key=key, result=result):
                found, _ = plan_view.journey_steps(tasks, [(key, result, ['T-0001', 'T-0002'])], {}, {}, {t['id']: t['id'] for t in tasks}, {}, None, ['one-more'])
                self.assertEqual([step['title'] for step in found], [title])

    def test_a_workspace_name_never_titles_a_step(self):
        self.plan('one-more')
        self.write(self.ws, 'AGENTS.md', SIBLINGS + '| one-more | docs/plans/one-more | base |\n')
        self.write(self.ws, 'plan.md', '# Plan — Demo\n\n| Milestone | Observable result | Requirement owners |\n|---|---|---|\n| First | one-more ends | T-0001 |\n')
        self.assertEqual(self.main()[0], 0)
        self.assertIn('<h3>First <', (self.ws / 'plan-view.html').read_text(encoding='utf-8'))

    def test_recorded_costs(self):
        group = dict(scope='session', currency='EUR', basis='', estimate=True, amount='1.5', n=1, m=3, total=False)
        whole = dict(group, scope='role', basis='billed', estimate=False, total=True)
        figures = [('Session cost · API-equivalent estimate', '1.5 EUR', 'observed sum, 1 of 3 runs; not a total · basis not declared'),
                   ('Role cost', '1.5 EUR', 'total · basis: billed')]
        self.assertEqual(plan_view.cost_figures(dict(groups=[group, whole], unreadable=0), UI), figures)
        self.assertEqual(plan_view.cost_figures(dict(groups=[group], unreadable=2), UI), figures[:1] + [('Incomplete record', '2 unreadable lines were skipped', '')])
        self.assertEqual(plan_view.cost_figures(dict(groups=[], unreadable=2), UI), [])
        self.assertEqual(plan_view.cost_figures(dict(groups=[whole], unreadable=0), plan_view.UI['es'])[0][1], '1,5 EUR')

    def test_costs_come_from_every_member(self):
        other = self.plan('one')
        for folder in (self.ws, other):
            self.write(folder, 'resource-usage.md', HEADER + pair('run-0001', 'T-0001', at('10:00:00'), at('10:00:10')))
            self.write(folder, 'usage.telemetry.jsonl', record('run-0001', 1, currency='/tmp/c.md', basis='/tmp/b.md'))
        found = lambda members: [(g['amount'], g['m'], g['currency'], g['basis']) for g in plan_view.read_costs(self.ws, members)['groups']]
        self.assertEqual(found([]), [('1', 1, '[local]', '[local]')])
        self.assertEqual(found([('demo', self.ws), ('one', other)]), [('2', 2, '[local]', '[local]')])

    def test_the_handoffs_of_a_child(self):
        near, far = dict(plan='Base', title='In <b>', status='Complete', href='../v.html#t'), dict(plan='Next', title='Out', status='Draft', href=None)
        side = '<div class="handoff-side"><h3>%s</h3>%s</div>'
        self.assertEqual(plan_view.handoff_strip('Mine', [near], [far, far], UI),
                         '<div class="handoff">' + side % ('Receives', '<ul><li><a href="../v.html#t">In &lt;b&gt;</a><span>Base · Complete</span></li></ul>')
                         + '<div class="handoff-self"><h3>This part</h3><p>Mine</p></div>'
                         + side % ('Delivers', '<ul>%s</ul>' % ('<li><b>Out</b><span>Next · Draft</span></li>' * 2)) + '</div>')
        self.assertIn(side % ('Delivers', '<p>Nothing to another plan.</p>'), plan_view.handoff_strip('Mine', [near], [], UI))
        self.assertIn(side % ('Receives', '<p>Nothing from another plan.</p>'), plan_view.handoff_strip('Mine', [], [far], UI))
        self.assertEqual(plan_view.handoff_strip('Mine', [], [], UI), '')

    def test_the_run_records_of_the_technical_part(self):
        label = lambda scope: 'The plan' if scope == 'PLAN' else scope
        found = plan_view.run_collections(
            [dict(scope='PLAN', role='coordinator'), dict(scope='Task <b>', role='odd')],
            [('Asked', [('Q-0001', 'Why <b>', [('Cost: ', 'a & b'), ('X · ', 'y')])]), ('Owed', [('O-0002', 'Sign', [])])],
            [dict(obligation='O-0001', what='Watch', owner='team', trigger='soon')], 'Snap <b>', label, UI)
        self.assertEqual([(title, count, content) for title, _, count, content in found], [
            (UI['working'], 2, '<ul class="status-list"><li>The plan · %s</li><li>Task &lt;b&gt; · odd</li></ul>' % UI['roles']['coordinator']),
            ('Waiting on you', 2, '<ul class="status-list"><li><b>Q-0001 · Why &lt;b&gt;</b><span>Cost: a &amp; b</span><span>X · y</span></li><li><b>O-0002 · Sign</b></li></ul>'),
            ('Waiting on the team', 1, '<ul class="status-list"><li><b>O-0001 · Watch</b><span>Owner: team · Trigger: soon</span></li></ul>'),
            (UI['mission_raw_snapshot'], 1, '<pre class="snap">Snap &lt;b&gt;</pre>')])
        self.assertEqual([note for _, note, _, _ in found], [UI['technical_sessions_note'], UI['technical_waiting_note'], UI['technical_team_note'], UI['technical_snapshot_note']])
        self.assertEqual(plan_view.run_collections([], [], [], '', label, UI), [])

    def test_the_line_of_each_task(self):
        other = self.plan('one-more')
        own = 'reports/T-0001-report.md'
        for folder, text in ((self.ws, b'## Result\n\nIt works \xff.\n'), (other, b'## Result\n\nSee one-more.\n')):
            (folder / 'reports').mkdir()
            (folder / own).write_bytes(text)
        self.write(other, 'reports/T-0002-report.md', '## Result\n\nIt ends.\n')
        tasks = [dict(id='T-0001', member=0, status='Complete', verification=own),
                 dict(id='one:T-0001', ref='T-0001', member=1, status='Complete', verification=own),
                 dict(id='T-0002', member=0, status='Draft', verification=own), dict(id='T-0003', member=0, status='Draft', verification=''),
                 dict(id='one:T-0002', ref='T-0002', member=1, status='Complete', verification='reports/T-0002-report.md')]
        members = [('demo', self.ws), ('one', other)]
        derived = {'T-0001': 'It works �.', 'one:T-0001': '', 'T-0002': '', 'T-0003': '', 'one:T-0002': 'It ends.'}
        self.assertEqual(plan_view.task_lines(self.ws, members, tasks, None), derived)
        self.assertEqual(plan_view.task_lines(self.ws, [], tasks[:1], None), {'T-0001': derived['T-0001']})
        self.assertEqual(plan_view.task_lines(self.ws, members, tasks, dict(tasks={'T-0001': 'Written.', 'T-0003': 'Will come.'})),
                         dict(derived, **{'T-0001': 'Written.', 'T-0003': 'Will come.'}))

    def test_text_that_needs_nothing_else(self):
        for text, clean in (('Plain words.', True), ('See T-0001.', False), ('Kept in docs/a.md today.', False), ('From [local] now.', False),
                            ('In one-more now.', False), ('A `term`.', False), ('Refunds take 2 days.', True), ('Ended in RUN-2.', False)):
            with self.subTest(text=text):
                self.assertEqual(plan_view.clean_text(text, ['one-more']), text if clean else '')

    def test_text_of_a_work_record(self):
        log = ('See T-0001.', 'In one-more now.', 'Ended in RUN-2.', 'Session 3 ended.', 'En la sesión del 20.', 'Kept 2026-12-20.', 'El 20 de diciembre acabó.',
               'Ended December 20.', 'Ended 20 May.', 'On Dec 20.', 'Took 3 h.', 'Took 3h20min.', 'Took 3 h 20.', 'Tardó 1,5 horas.', 'In 45min.', 'Duró 2 semanas.', 'After 3 months.')
        for text, clean in [(text, False) for text in log] + [(text, True) for text in ('The session stays open.', 'It may keep 3 shops.', 'It holds 20 decks.', 'It has 3 menus.', 'Step 3 may repeat.')]:
            with self.subTest(text=text):
                self.assertEqual(plan_view.work_text(text, ['one-more']), text if clean else '')

    def test_the_printed_paragraph_of_each_child(self):
        one, two = self.plan('one', title='First part'), self.plan('two', title='Second part')
        self.write(one, 'view/summary.json', json.dumps(dict(objective='Do one thing.')))
        self.write(two, 'plan.md', '# Plan — Second part\n\n## Objective\n\nDo what docs/a.md says.\n')
        three = self.plan('three')
        self.write(three, 'plan.md', '# Plan — Third part\n\n## Objective\n\nDo the rest.\n')
        members = [('demo', self.ws), ('one', one), ('two', two), ('three', three), ('gone', self.plans / 'gone')]
        progress = [('demo', '', 1, 2, ''), ('one', '', 1, 3, ''), ('two', '', 1, 1, ''), ('three', '', 0, 1, ''), ('gone', '', 0, 0, 'sibling_missing')]
        self.assertEqual(plan_view.member_story(members, progress, UI), plan_view.executive_section('Plans in this delivery', plan_view.executive_pairs([
            dict(title='First part', text='Do one thing. 1 of 3 tasks complete.'), dict(title='Second part', text='1 of 1 task complete.'),
            dict(title='Third part', text='Do the rest. 0 of 1 task complete.'),
            dict(title='gone', text='Folder not found.')])))
        self.assertEqual(plan_view.member_story(members[:1], progress[:1], UI), '')
        self.assertEqual([plan_view.sentence(text) for text in ('done', 'Done.')], ['Done.', 'Done.'])
        self.assertEqual(plan_view.member_story([], [], UI), '')

    def test_a_child_box_in_the_graph(self):
        child = dict(id='x:one:', slug='one', task_id='', title='Child', status='Complete', done=2, total=2, deps=[], external=True, href='../one/v.html')
        outside = dict(id='x:api:T-0009', slug='api', task_id='T-0009', title='Outside', status='Draft', deps=[], external=True, href=None)
        own = dict(id='T-0001', title='Mine', status='Draft', deps=[], sib_deps=[('one', ''), ('api', 'T-0009')])
        nodes, deps = plan_view.graph_nodes([own], [child, outside])
        ids = [n['id'] for n in nodes]
        stage = plan_view.stages_of(ids, deps)
        page = plan_view.graph_svg(nodes, plan_view.choose_layout(ids, stage, plan_view.reduce_edges(ids, deps))[:3], set(), UI)
        self.assertIn('<a class="xnode-link" href="../one/v.html" data-sibling="one"><g class="xnode is-plan s-done" role="img" aria-label="Plan · 2 of 2 · Child · Complete">', page)
        self.assertIn('<g class="xnode s-draft" role="img" aria-label="api · Outside · Draft">', page)
        self.assertEqual(re.findall(r'<text class="nid"[^>]*>([^<]*)', page), ['Plan · 2 of 2', 'api', 'Draft'])
        self.assertEqual(re.findall(r'<text class="band-c"[^>]*>([^<]*)', page), ['1 of 1 complete', '0 of 1 complete'])
        self.assertEqual(page.count('<g class="glyph">'), 2)
        child_box = re.search(r'<g class="xnode is-plan.*?</a>', page).group(0)
        self.assertEqual(re.sub(r'<title>.*?</title>', '', child_box.split('">', 1)[1]), '<rect class="node-box" x="24.0" y="88.0" width="192" height="57"/><g class="glyph"><rect class="glyph-frame" x="192.0" y="102.0" width="10" height="10"/><rect class="glyph-fill" x="192.0" y="102.0" width="10" height="10"/></g><text class="nid" x="38.0" y="112.0">Plan · 2 of 2</text><text class="nt" x="38.0" y="133.0"><tspan x="38.0" dy="0">Child</tspan></text></g></a>')
        self.assertIn('["one · Child"]:::external', plan_view.mermaid_tasks([own], [child, outside]))
        self.assertIn('["api · T-0009 Outside"]:::external', plan_view.mermaid_tasks([own], [child, outside]))
        near = dict(own, sib_deps=[('one', ''), ('api', 'T-0009')], deps=[])
        text = plan_view.mermaid_tasks([near], [child, outside])
        ends = re.findall(r'^  (\w+)\["', text, re.M)
        self.assertEqual([end[:2] for end in ends], ['x_', 'x_', 't_'])
        self.assertEqual(re.findall(r'^  (\w+) --> (\w+)$', text, re.M), [(ends[0], ends[2]), (ends[1], ends[2])])

    def test_a_task_of_another_plan_has_no_link(self):
        self.assertEqual(plan_view.task_mark('T-0001', ['T-0001'], ' class="ref"'), '<a class="ref" href="#task-T-0001">T-0001</a>')
        self.assertEqual(plan_view.task_mark('T-0002', ['T-0001']), '<span>T-0002</span>')

    def test_milestones_reach_the_page_and_the_reports(self):
        self.write(self.ws, 'plan.md', '# Plan — Demo\n\n| Milestone | Observable result | Requirement owners |\n|---|---|---|\n'
                   '| First | Base ready | T-0001 |\n| Second | All ready | T-0002 |\n')
        self.write(self.ws, 'view/summary.json', json.dumps(dict(milestones={'First': dict(title='The base', text='It holds.')})))
        self.assertEqual(self.main()[0], 0)
        page = (self.ws / 'plan-view.html').read_text(encoding='utf-8')
        journey = re.search(r'<section class="sec journey".*?</section>', page, re.S).group(0)
        self.assertEqual(plain(journey), 'Journey 1 of 2 milestones complete. Now: All ready. ✓ The base Complete It holds. All ready Now')
        plan_report = page.split('id="print-report-plan"')[1].split('id="print-report-progress"')[0]
        self.assertIn('<h2>Road map</h2><div class="executive-grid"><article class="executive-item"><h3>The base</h3><p>It holds.</p></article>'
                      '<article class="executive-item"><h3>All ready</h3></article></div>', plan_report)
        self.write(self.ws, 'plan.md', '# Plan — Demo\n\nNo milestones.\n')
        self.assertEqual(self.main()[0], 0)
        self.assertNotIn('<h2>Road map</h2>', (self.ws / 'plan-view.html').read_text(encoding='utf-8'))


class Options(Workspaces):
    """Branches of main that no other case reaches."""

    def page(self, *options):
        code, out, err = self.main(*options)
        self.assertEqual(code, 0, out + err)
        return (self.ws / 'plan-view.html').read_text(encoding='utf-8')

    def test_open_sessions_are_named_in_words(self):
        self.write(self.ws, 'resource-usage.md', HEADER + ''.join(row('run-%s' % scope, 'start', scope, at('10:00:00')) for scope in ('PLAN', 'RUN', 'T-0002', 'T-0009')))
        page = self.page()
        working = re.search(r'<div id="working-now".*?</div>', page, re.S).group(0)
        self.assertEqual(re.findall(r'<li data-working-scope="([^"]*)"><span class="pulse" aria-hidden="true"></span>([^<]*)</li>', working),
                         [('PLAN', 'The plan'), ('RUN', 'The run'), ('T-0002', 'Do T-0002'), ('T-0009', 'T-0009')])
        self.write(self.ws, 'resource-usage.md', HEADER)
        self.assertNotIn('id="working-now"', self.page())

    def test_the_menu_names_the_first_reading_section(self):
        self.write(self.ws, 'view/summary.json', json.dumps(dict(decisions=[dict(text='Picked')])))
        self.assertIn('<a href="#choices">Outcomes</a>', self.page())

    def test_a_changed_map_scope_and_a_delta_without_a_map(self):
        base = self.root / 'base.json'
        base.write_text(json.dumps(dict(schema='tackle-map/1', project='Demo', summary='A demo.', components=[], relations=[])), encoding='utf-8')
        self.assertEqual(self.main('--map-scope', 'some')[0], 2)
        self.assertNotIn('data-map="none"', self.page())
        self.write(self.ws, 'map-delta.json', '{}')
        self.assertIn('data-map="none"', self.page())
        self.assertIn('&quot;map_scope&quot;:&quot;all&quot;', self.page())
        self.assertIn('&quot;map_scope&quot;:&quot;changed&quot;', self.page('--map-scope', 'changed'))

    def test_a_bad_language_line_stops_the_build(self):
        self.write(self.ws, 'AGENTS.md', 'Plan language: x\n')
        code, out, err = self.main()
        self.assertEqual((code, out, err[:22]), (2, '', 'language declaration: '))

    def test_page_mode_returns_its_own_exit_code(self):
        self.write(self.root, 'part.html', '<h1>Part</h1>')
        self.assertEqual(self.main('--page', self.root / 'part.html')[0], 2)

    def test_the_boxes_of_children_use_their_names(self):
        self.plan('one', ('T-0003', 'Draft', 'n/a'), title='First part')
        bare = self.plan('two', ('T-0004', 'Draft', 'n/a'))
        self.write(bare, 'plan.md', 'No title.\n')
        self.initiative(self.ws, children={'one': 1, 'two': 1})
        self.assertEqual(re.findall(r'aria-label="(Plan · [^"]*)"', self.page()), ['Plan · 0 of 1 · First part · Draft', 'Plan · 0 of 1 · two · Draft'])

    def test_journey_names_reach_across_members(self):
        self.plan('one', ('T-0001', 'Draft', 'n/a'), ('T-0003', 'Draft', 'n/a'), title='First part')
        self.write(self.ws, 'plan.md', '# Plan — Demo\n\n| Milestone | Observable result | Requirement owners |\n|---|---|---|\n'
                   '| First | Ours | demo:T-0002 |\n| Second | Theirs | one:T-0001, demo:T-0003 |\n')
        self.initiative(self.ws, children={'one': 1})
        self.assertEqual(re.findall(r'<li class="step is-(\w+)">.*?<h3>(.*?) <', self.page()), [('now', 'Ours'), ('later', 'Theirs'), ('done', 'Do T-0001')])


class ChildAdvice(Workspaces):
    def test_the_first_task_that_can_start_may_belong_to_a_child(self):
        for state, waits, expected in (('Ready to run', 'one:T-0003', 'Do T-0004'), ('Complete', 'one:T-0003', 'Do T-0002')):
            with self.subTest(state=state):
                self.plan('one', ('T-0003', state, 'n/a', 'T-0004') if state != 'Complete' else ('T-0003', state, 'n/a'), ('T-0004', 'Draft', 'n/a'), title='First part')
                self.plan('demo', ('T-0001', 'Complete', 'n/a'), ('T-0002', 'Draft', 'n/a', 'T-0003 [one]'))
                self.initiative(self.ws, children={'one': 1})
                self.assertEqual(self.main()[0], 0)
                page = (self.ws / 'plan-view.html').read_text(encoding='utf-8')
                self.assertIn('<h2>Recommendation</h2><p>%s</p>' % expected, page)


class ChildSteps(Workspaces):
    """Work of a child plan that no milestone of the parent names."""

    def steps(self, *options):
        code, out, err = self.main(*options)
        self.assertEqual(code, 0, out + err)
        page = (self.ws / 'plan-view.html').read_text(encoding='utf-8')
        return [(state, title, plain(rest)) for state, title, rest in re.findall(r'<li class="step is-(\w+)">.*?<h3>(.*?) <span class="step-state">[^<]*</span></h3>(.*?)</div></li>', page)]

    def test_one_step_with_the_title_of_the_plan(self):
        self.plan('one', ('T-0003', 'Complete', 'n/a'), ('T-0004', 'Draft', 'n/a', 'T-0003'), ('T-0005', 'Draft', 'n/a', 'T-0004'), title='First part')
        self.plan('two', ('T-0006', 'Complete', 'n/a'), ('T-0007', 'Complete', 'n/a'), title='Second part')
        self.write(self.ws, 'plan.md', '# Plan — Demo\n\n| Milestone | Observable result | Requirement owners |\n|---|---|---|\n| First | Shared | T-0001, one:T-0004 |\n')
        self.write(self.ws, 'view/summary.json', json.dumps(dict(tasks={'T-0002': 'Own words.', 'T-0003': 'Child words.'})))
        self.initiative(self.ws, children={'one': 1, 'two': 1})
        self.assertEqual(self.steps(), [('now', 'Shared', ''), ('later', 'Do T-0002', 'Own words.'), ('now', 'First part', ''), ('done', 'Second part', '')])
        self.assertEqual([title for _, title, _ in self.steps('--initiative')],
                         ['Shared', 'Do T-0002', 'Do T-0003', 'Do T-0006', 'Do T-0007', 'Do T-0005'])


class Drawing(unittest.TestCase):
    """Where the boxes and arrows of the task graph go."""

    def draw(self, tasks, live=()):
        ids, deps = [t['id'] for t in tasks], {t['id']: t['deps'] for t in tasks}
        layout = plan_view.choose_layout(ids, plan_view.stages_of(ids, deps), plan_view.reduce_edges(ids, deps))
        return plan_view.graph_svg(tasks, layout[:3], set(live), UI)

    def test_a_small_graph(self):
        """An outside node, a fan-out, an arrow that skips two stages, a long title and one live task."""
        needs = {1: [], 2: [1], 3: ['x:api:T-0009', 1], 4: [2], 5: [3, 1], 6: [4, 5, 8], 7: [1, 8], 8: []}
        words = {1: 'One', 2: 'Two words that need several lines here', 3: 'Three', 4: 'Four', 5: 'Five', 6: 'Six', 7: 'Seven', 8: 'Eight'}
        ident = lambda n: n if isinstance(n, str) else 'T-%04d' % n
        tasks = [dict(id='x:api:T-0009', slug='api', task_id='T-0009', title='Outside', status='Complete', deps=[], external=True, href=None)]
        tasks += [dict(id=ident(n), title=words[n], status='Complete' if n < 3 else 'Draft', deps=[ident(d) for d in needs[n]]) for n in needs]
        page = self.draw(tasks, ['T-0003'])
        self.assertEqual(re.search(r'<svg class="flow-svg" viewBox="([^"]*)" width="(\d+)" height="(\d+)"', page).groups(), ('0 0 1006 409', '1006', '409'))
        self.assertEqual(re.findall(r'<g class="stage" data-stage="(\d)"><rect class="band" x="([\d.]+)" y="0" width="(\d+)" height="(\d+)"/>'
                                    r'<text class="band-h" x="([\d.]+)" y="27">([^<]*)</text><text class="band-c" x="([\d.]+)" y="45">([^<]*)<', page),
                         [('1', '12.0', '216', '409', '24.0', 'Stage 1', '24.0', '1 of 2 complete'),
             ('2', '270.0', '216', '409', '282.0', 'Stage 2', '282.0', '1 of 3 complete'),
             ('3', '524.0', '216', '409', '536.0', 'Stage 3', '536.0', '0 of 2 complete'),
             ('4', '778.0', '216', '409', '790.0', 'Stage 4', '790.0', '0 of 1 complete')])
        self.assertEqual(re.findall(r'<rect class="node-box" x="([\d.]+)" y="([\d.]+)" width="(\d+)" height="(\d+)"/>', page), [('24.0', '98.1', '192', '74'),
             ('24.0', '190.1', '192', '74'),
             ('282.0', '180.0', '192', '74'),
             ('282.0', '88.0', '192', '74'),
             ('536.0', '213.3', '192', '74'),
             ('536.0', '121.3', '192', '74'),
             ('790.0', '213.3', '192', '74'),
             ('282.0', '272.0', '192', '74'),
             ('24.0', '311.6', '192', '74')])
        self.assertEqual(re.findall(r'<(?:tspan|text class="n[it]d?") x="([\d.]+)" (?:dy|y)="([\d.]+)">([^<]*)', page), [('38.0', '122.1', 'api'),
             ('38.0', '143.1', ''),
             ('38.0', '0', 'Outside'),
             ('38.0', '214.1', 'Complete'),
             ('38.0', '235.1', ''),
             ('38.0', '0', 'One'),
             ('296.0', '204.0', 'Complete'),
             ('296.0', '225.0', ''),
             ('296.0', '0', 'Two words that need'),
             ('296.0', '17', 'several lines here'),
             ('296.0', '112.0', 'Draft'),
             ('296.0', '133.0', ''),
             ('296.0', '0', 'Three'),
             ('550.0', '237.3', 'Draft'),
             ('550.0', '258.3', ''),
             ('550.0', '0', 'Four'),
             ('550.0', '145.3', 'Draft'),
             ('550.0', '166.3', ''),
             ('550.0', '0', 'Five'),
             ('804.0', '237.3', 'Draft'),
             ('804.0', '258.3', ''),
             ('804.0', '0', 'Six'),
             ('296.0', '296.0', 'Draft'),
             ('296.0', '317.0', ''),
             ('296.0', '0', 'Seven'),
             ('38.0', '335.6', 'Draft'),
             ('38.0', '356.6', ''),
             ('38.0', '0', 'Eight')])
        self.assertEqual(re.findall(r'<circle class="live-dot" cx="([\d.]+)" cy="([\d.]+)" r="4"/>', page), [('434.0', '107.0')])
        self.assertEqual(re.findall(r'<g class="glyph"><\w+ ([^>]*?)/?>', page), ['class="glyph-frame" x="192.0" y="204.1" width="10" height="10"',
             'class="glyph-frame" x="450.0" y="194.0" width="10" height="10"',
             'class="glyph-frame" x="450.0" y="102.0" width="10" height="10"',
             'class="glyph-frame" x="704.0" y="227.3" width="10" height="10"',
             'class="glyph-frame" x="704.0" y="135.3" width="10" height="10"',
             'class="glyph-frame" x="958.0" y="227.3" width="10" height="10"',
             'class="glyph-frame" x="450.0" y="286.0" width="10" height="10"',
             'class="glyph-frame" x="192.0" y="325.6" width="10" height="10"'])
        spaced = re.sub(r'([MLQ])(?=\d)', r'\1 ', page)
        self.assertEqual(re.findall(r'<path class="edge (\w+)" data-from="([^"]*)" data-to="([^"]*)" d="([^"]*)" marker-end="url\(#arrow\)"/>', spaced),
                         [('met', 'T-0001', 'T-0002', 'M 216.0 227.1 L 232.9 227.1 Q 238.0 227.1 238.0 222.1 L 238.0 222.1 Q 238.0 217.0 243.1 217.0 L 282.0 217.0'),
             ('met', 'T-0001', 'T-0003', 'M 216.0 227.1 L 231.0 227.1 Q 238.0 227.1 238.0 220.1 L 238.0 132.0 Q 238.0 125.0 245.0 125.0 L 282.0 125.0'),
             ('met',
              'x:api:T-0009',
              'T-0003',
              'M 216.0 135.1 L 221.9 135.1 Q 227.0 135.1 227.0 130.1 L 227.0 130.1 Q 227.0 125.0 232.1 125.0 L 282.0 125.0'),
             ('met', 'T-0002', 'T-0004', 'M 474.0 217.0 L 487.7 217.0 Q 494.7 217.0 494.7 224.0 L 494.7 243.3 Q 494.7 250.3 501.7 250.3 L 536.0 250.3'),
             ('open', 'T-0003', 'T-0005', 'M 474.0 125.0 L 508.3 125.0 Q 515.3 125.0 515.3 132.0 L 515.3 151.3 Q 515.3 158.3 522.3 158.3 L 536.0 158.3'),
             ('open', 'T-0004', 'T-0006', 'M 728.0 250.3 L 790.0 250.3'),
             ('open', 'T-0005', 'T-0006', 'M 728.0 158.3 L 762.3 158.3 Q 769.3 158.3 769.3 165.3 L 769.3 243.3 Q 769.3 250.3 776.3 250.3 L 790.0 250.3'),
             ('open',
              'T-0008',
              'T-0006',
              'M 216.0 348.6 L 253.0 348.6 Q 260.0 348.6 260.0 355.6 L 260.0 361.0 Q 260.0 368.0 267.0 368.0 L 741.7 368.0 Q 748.7 368.0 748.7 361.0 L 748.7 '
              '257.3 Q 748.7 250.3 755.7 250.3 L 790.0 250.3'),
             ('met', 'T-0001', 'T-0007', 'M 216.0 227.1 L 264.0 227.1 Q 271.0 227.1 271.0 234.1 L 271.0 303.5 Q 271.0 309.0 276.5 309.0 L 282.0 309.0'),
             ('open', 'T-0008', 'T-0007', 'M 216.0 348.6 L 242.0 348.6 Q 249.0 348.6 249.0 341.6 L 249.0 316.0 Q 249.0 309.0 256.0 309.0 L 282.0 309.0')])

    def test_eight_graphs_keep_their_drawing(self):
        """Each graph lists its tasks as <title><state>[* when live][-<dependency>...]; the digest is of the whole drawing.
        A drawing that changes on purpose needs a look at the page before a new digest."""
        titles = ['A', 'Two words', 'A title that needs two lines', 'A much longer title that cannot fit in fewer than three lines at all']
        for code, digested in (
            ('30* 02*-1 12-1', '659b82227fe9b0e7'),
            ('01* 31 30*-1-2 31-1-2-3 20-1', '9ff0095bad2f87d3'),
            ('10* 12-1 32-1-2 11* 32-1-2-4 32-1-2-4', 'db71e7d591867771'),
            ('12 02-1 02 11-1 22-2-3-4 10*-3-4 11', '8fa4a54eab33fe00'),
            ('10 31*-1 22-1-2 30* 31-2 11-1-3 32 32-4-5-6', '2a0ed4a0d73a22cf'),
            ('20 02-1 02-1 22*-1 10 31 10-1-2-3 31-4-5-7', '5fa29f74f6b73e63'),
            ('21 01 22-1-2 20-1-2 10-3-4 21-2-3-5 00 01*-1-2', '2295bf97d9a3cd60'),
            ('30 20-1 02-2 02 00-1 32-1-4 32-2 02*-5', '857dd7fb20bbacd8'),
        ):
            with self.subTest(graph=code):
                tasks, live = [], []
                for number, item in enumerate(code.split(), 1):
                    head, *deps = item.split('-')
                    tasks.append(dict(id='T-%04d' % number, title=titles[int(head[0])], status=('Complete', 'Draft', 'In progress')[int(head[1])],
                                      deps=['T-%04d' % int(d) for d in deps]))
                    live += ['T-%04d' % number] if head.endswith('*') else []
                self.assertEqual(digest(self.draw(tasks, live))[:16], digested)

    def test_the_room_between_stages_follows_the_turning_arrows(self):
        widths = {}
        for count in (1, 5, 6, 24, 25, 87, 89):
            left, right = ['T-%04d' % n for n in range(1, count + 1)], ['T-%04d' % (1000 + n) for n in range(1, count + 1)]
            tasks = [dict(id=i, title='S', status='Draft', deps=[]) for i in left + right]
            chains = {(a, b): [a, b] for a, b in zip(left, reversed(right))}
            page = plan_view.graph_svg(tasks, ({}, [left, right], chains), set(), UI)
            widths[count] = re.search(r'viewBox="0 0 (\d+)', page).group(1)
        self.assertEqual(widths, {1: '494', 5: '494', 6: '509', 24: '707', 25: '707', 87: '699', 89: '699'})


class SourceRecords(unittest.TestCase):
    """The exact text of the folded technical part."""

    def test_requirements(self):
        rows = [dict(id='R0001', behavior='Do `it`', output='Out', boundary='Edge', alternative='Alt'), dict(id='R0002')]
        head = ('<article class="requirement-card%s" id="requirement-{0}" data-requirement="{0}" data-tasks="%s"><button type="button" class="requirement-id req-toggle" '
                'aria-pressed="false" aria-label="Show the tasks that cover {0}">{0}</button><p class="req-purpose">%s</p>'
                '<p class="req-owner"><span class="req-k">Tasks</span>%s</p><details class="req-evidence"><summary>Exact source details</summary><dl>%s</dl></details></article>')
        fields = lambda *values: ''.join('<div class="req-field req-%s"><dt>%s</dt><dd>%s</dd></div>' % (name, UI[name], value)
                                         for name, value in zip(('behavior', 'output', 'boundary', 'alternative'), values))
        section = '<section class="sec" id="requirements"><header class="sec-head"><h2>Requirements</h2><p class="sec-lede">%s</p></header><div class="requirement-list">%%s</div></section>' % UI['requirements_intro']
        first = head.format('R0001') % ('', 'T-0001 T-0002', 'Do <code>it</code>', '<a class="ref" href="#task-T-0001">T-0001</a><span class="ref">T-0002</span>',
                                        fields('Do <code>it</code>', 'Out', 'Edge', 'Alt'))
        second = lambda klass: head.format('R0002') % (klass, '', '', '<span class="none">No task yet</span>', fields(*'––––'))
        cover = {'R0001': ['T-0001', 'T-0002']}
        self.assertEqual(plan_view.requirements_section(rows, cover, ['T-0001'], False, UI), section % (first + second(' is-uncovered')))
        self.assertEqual(plan_view.requirements_section(rows[1:], {}, [], True, UI), section % second(''))
        self.assertEqual(plan_view.requirements_section([], {}, [], False, UI), section % '<p class="empty">No canonical requirement rows were recorded.</p>')

    def test_collections(self):
        fold = ('<details class="technical-collection"><summary><span>%s</span><span class="technical-count">%d records</span></summary>'
                '<div class="technical-collection-body"><p class="technical-collection-note">%s</p>%s</div></details>')
        fact = lambda name, value: '<div><dt>%s</dt><dd>%s</dd></div>' % (name, value)
        record = lambda ident, *facts: '<article class="technical-record"><h4 class="mono">%s</h4><dl>%s</dl></article>' % (ident, ''.join(facts))
        grid = '<div class="technical-record-grid">%s</div>'
        table = ('<div class="tw" tabindex="0" role="region" aria-label="Decision log"><table><thead><tr><th scope="col">Decision</th><th scope="col">Title</th>'
                 '<th scope="col">State</th><th scope="col">Date</th></tr></thead><tbody>%s</tbody></table></div>')
        line = '<tr><th scope="row"><a href="#decision-record-{0}">{0}</a></th><td>%s</td><td>%s</td><td>%s</td></tr>'
        page = '<div class="technical-content"><h2>Source records</h2><p>Open one collection to inspect its complete recorded values.</p>%s</div>'
        reqs = {'R0001': ('Do it', 'Look'), 'R0002': ('Other', '')}
        tasks = [dict(id='T-0001', title='One', status='Draft', brief='b.md', verification=''), dict(id='T-0002', title='Two', status='Complete', brief='c.md', verification='ok')]
        decisions = [dict(id='D-0001', title='Pick', state='open', date='today'), dict(id='D-0002', title='Keep', state='', date='')]
        row = lambda ident, title, *facts: ('<article class="technical-record" data-record-task="{0}"><h4><a href="#task-{0}"><span class="mono">{0}</span> · {1}</a></h4>'
                                            '<dl>{2}</dl></article>').format(ident, title, ''.join(facts))
        self.assertEqual(plan_view.technical_details(reqs, {'R0001': ['T-0001', 'T-0003']}, {'validation': 'make'}, tasks, decisions, ['T-0001', 'T-0002'], False, UI,
                                                     [('More', 'note', 3, '<b>x</b>')]), page % (
            fold % ('Requirement coverage', 2, UI['technical_coverage_note'], grid % (
                record('R0001', fact('Required behavior', 'Do it'), fact('What you can observe', 'Look'), fact('Tasks', '<a href="#task-T-0001">T-0001</a>, <span>T-0003</span>'))
                + record('R0002', fact('Required behavior', 'Other'), fact('What you can observe', '—'), fact('Tasks', 'No task yet'))))
            + fold % ('Tasks', 2, UI['technical_tasks_note'], grid % (
                row('T-0001', 'One', fact('Status', 'Draft'), fact('Brief', '<code>b.md</code>'), fact('Verification', '—'))
                + row('T-0002', 'Two', fact('Status', 'Complete'), fact('Brief', '<code>c.md</code>'), fact('Verification', 'ok'))))
            + fold % ('Decision log', 2, UI['technical_decisions_note'], table % (
                line.format('D-0001') % ('Pick', 'open', 'today') + line.format('D-0002') % ('Keep', 'Unknown', 'Unknown')))
            + fold % ('More', 3, 'note', '<b>x</b>')))
        focused = fold % ('Requirement coverage', 1, UI['technical_coverage_note'], grid % record(
            'R0001', fact('Required behavior', 'Do it'), fact('How it is checked', 'Look')) + '%s') + fold % ('Decision log', 0, UI['technical_decisions_note'], table % '')
        one = {'R0001': reqs['R0001']}
        self.assertEqual(plan_view.technical_details(one, {}, {'validation': 'make'}, [], [], [], True, UI),
                         page % (focused % '<p class="technical-validation"><b>Validation</b>: make</p>'))
        self.assertEqual(plan_view.technical_details(one, {}, {}, [], [], [], True, UI), page % (focused % ''))

    def test_decision_records(self):
        full, bare = dict(id='D-0001', title='Pick', state='open', date='today', body='Because.'), dict(id='D-0002')
        record = ('<article class="decision-record" id="decision-record-{0}" data-decision-id="{0}" data-search="%s"><div class="decision-record-head">'
                  '<span class="requirement-id">{0}</span><time class="decision-date">%s</time><span class="decision-state">%s</span></div><h4 class="decision-title">%s</h4>'
                  '<details class="decision-raw"><summary>Decision record</summary><div><div class="decision-text"><p>%s</p></div>%s</div></details></article>')
        page = plan_view.decisions_section([full, bare], UI)
        self.assertEqual(re.findall(r'<article.*?</article>', page), [
            record.format('D-0001') % ('D-0001 Pick open today Because.', 'today', 'open', 'Pick', 'Because.',
                                       '<details class="decision-source"><summary>Original record</summary><pre>Because.</pre></details>'),
            record.format('D-0002') % ('D-0002    ', 'Unknown', 'Unknown', 'Unknown', '–', '')])
        self.assertIn('<summary>Canonical decision archive · 2 records</summary>', page)

    def test_curated_choices(self):
        choices = lambda count: plan_view.choices_section(dict(decisions=[dict(text='Pick <%d>' % n) for n in range(count)]), UI)
        page = '<section class="sec" id="choices"><header class="sec-head"><h2>Why the choices matter</h2></header><div class="decision-story-wrap"><ol class="decision-story">%s</ol>%s</div></section>'
        cards = lambda count: ''.join('<li class="decision-card"><p class="decision-text">Pick &lt;%d&gt;</p></li>' % n for n in range(count))
        self.assertEqual(choices(6), page % (cards(6), ''))
        self.assertEqual(choices(7), page % (cards(7), '<button type="button" class="tool story-more" data-more="Show all 7" data-less="Show fewer" aria-expanded="false" hidden>Show all 7</button>'))
        self.assertEqual((choices(0), plan_view.choices_section(None, UI)), ('', ''))

    def test_outcomes_and_plan_story(self):
        outcomes = [dict(title='A', text='b'), dict(title='C', text='d')]
        self.assertEqual(re.findall(r'<span class="outcome-index">(\d+)</span><h3 class="outcome-title">(.*?)</h3><p class="outcome-text">(.*?)</p>',
                                    plan_view.presentation_overview(dict(outcomes=outcomes), UI)), [('01', 'A', 'b'), ('02', 'C', 'd')])
        section, pairs, bullets = plan_view.executive_section, plan_view.executive_pairs, plan_view.executive_bullets
        step, choice = dict(title='Step', text='x'), dict(title='Pick', text='y')
        story = lambda plan, summary=None, steps=(): plan_view.executive_plan_story(dict(plan=plan), summary, list(steps), EXPORT)
        self.assertEqual(story(dict(themes=outcomes, included=['in'], deferred=['out'], roadmap=[choice], key_choices=[choice]), steps=[step]),
                         section('Expected outcomes', pairs(outcomes)) + section('Included in this release', bullets(['in']))
                         + section('Deferred or separate', bullets(['out'])) + section('Road map', pairs([choice])) + section('Key choices', pairs([choice])))
        self.assertEqual(story({}, dict(outcomes=outcomes), [step]), section('Expected outcomes', pairs(outcomes)) + section('Road map', pairs([step])))
        self.assertEqual((story({}), pairs([])), ('', ''))


if __name__ == '__main__':
    unittest.main()
