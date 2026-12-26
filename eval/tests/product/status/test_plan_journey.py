"""The high-level reading of a plan: milestones, journey, grouped members and handoffs. All data is synthetic."""
import contextlib
import copy
import io
import json
import re
import unittest

from plan_view_dom import cards
from test_plan_records import Workspaces, SIBLINGS
import plan_view


def step_task(ident, status='Draft'):
    return dict(id=ident, title='Title ' + ident, status=status)


def member_task(ident, member=0, status='Draft', deps=(), sib_deps=()):
    return dict(id=ident, member=member, status=status, deps=list(deps), sib_deps=list(sib_deps))


def outside(slug, ref):
    return dict(id='x:%s:%s' % (slug, ref), slug=slug, task_id=ref)


def node(key, title, status, done, total, deps, href):
    return dict(id='x:%s:' % key, slug=key, task_id='', title=title, status=status, done=done, total=total,
                deps=deps, external=True, href=href)


class MilestoneRows(unittest.TestCase):
    def test_columns_in_any_position_and_case(self):
        plan = ('# Plan\n\n| Other | Value |\n|---|---|\n| one | two |\n\n'
                '| requirement OWNERS | Note | MILESTONE | Observable Result |\n|---|---|---|---|\n'
                '| `T-0001`, one:T-0002 and AT-0003, T-0004a | n | First | It works |\n'
                '| T-0005 |\n'
                '\n| T-0006 | n | Third | no |\n\n'
                '| Milestone | Requirement owners |\n|---|---|\n| Second | T-0007 |\n')
        self.assertEqual(plan_view.milestone_rows(plan),
                         [('First', 'It works', ['T-0001', 'one:T-0002']), ('', '', ['T-0005'])])

    def test_optional_result_and_cut_row(self):
        plan = '| Milestone | Requirement owners |\n|---|---|\n| First |\n'
        self.assertEqual(plan_view.milestone_rows(plan), [('First', '', [])])

    def test_no_table(self):
        cases = [('empty', ''), ('header only', '| Milestone | Requirement owners |'),
                 ('no rule', '| Milestone | Requirement owners |\n| First | T-0001 |\n'),
                 ('no owners', '| Milestone | Value |\n|---|---|\n| First | T-0001 |\n'),
                 ('no milestone', '| Value | Requirement owners |\n|---|---|\n| First | T-0001 |\n')]
        for name, plan in cases:
            with self.subTest(case=name):
                self.assertEqual(plan_view.milestone_rows(plan), [])


class JourneySteps(unittest.TestCase):
    def steps(self, tasks, rows=(), curated=None, lines=None, names=None, stage=None):
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors):
            found, self.milestones = plan_view.journey_steps(tasks, list(rows), curated or {}, lines or {},
                                            names or {t['id']: t['id'] for t in tasks},
                                            stage or {t['id']: 1 for t in tasks})
        return found, errors.getvalue()

    def test_milestones_then_other_tasks(self):
        tasks = [step_task('T-0001'), step_task('T-0002'), step_task('T-0003'), step_task('T-0004'),
                 step_task('T-0005'), step_task('T-0006')]
        rows = [('First', 'Result one', ['T-0002', 'one:T-0002', 'T-0001', 'T-0002']), ('Second', 'no', ['T-0009']),
                ('Third', '', ['T-0003']), ('Fourth', 'Result four', ['T-0003'])]
        names = {t['id']: t['id'] for t in tasks}
        names.update({'one:T-0002': 'T-0002', 'T-0009': 'T-0009'})
        found, errors = self.steps(
            tasks, rows, curated={'Fourth': dict(title='Chosen', text='Chosen text')},
            lines={'T-0001': 'One.', 'T-0002': 'Two.', 'T-0004': 'Four.'}, names=names,
            stage={'T-0001': 1, 'T-0002': 1, 'T-0003': 1, 'T-0004': 3, 'T-0005': 2, 'T-0006': 2})
        self.assertEqual(found, [
            dict(title='Result one', text='Two. One.', state='now', tasks=['T-0002', 'T-0001']),
            dict(title='Third', text='', state='later', tasks=['T-0003']),
            dict(title='Chosen', text='Chosen text', state='later', tasks=['T-0003']),
            dict(title='Title T-0005', text='', state='later', tasks=['T-0005']),
            dict(title='Title T-0006', text='', state='later', tasks=['T-0006']),
            dict(title='Title T-0004', text='Four.', state='later', tasks=['T-0004'])])
        self.assertEqual(errors, 'note: the milestone Second names no task on the board\n')

    def test_unknown_name_and_missing_line(self):
        tasks = [step_task('T-0001'), step_task('T-0002')]
        found, errors = self.steps(tasks, [('First', '', ['T-0001', 'T-0008', 'T-0002'])], lines={'T-0002': 'Two.'})
        self.assertEqual((found, errors), ([dict(title='First', text='Two.', state='now', tasks=['T-0001', 'T-0002'])], ''))

    def test_state_of_a_step(self):
        cases = [('done', 'Complete', 'Complete', 'done'), ('owner', 'Complete', 'Waiting on owner', 'waiting'),
                 ('owner first', 'Blocked', 'Waiting on owner', 'waiting'), ('blocked', 'Blocked', 'In progress', 'blocked'),
                 ('interrupted', 'Interrupted', 'Draft', 'blocked'), ('unverifiable', 'Unverifiable', 'Draft', 'blocked'),
                 ('partly done', 'Complete', 'Draft', 'now'), ('in progress', 'In progress', 'Draft', 'now'),
                 ('checking', 'Checking', 'Draft', 'now'), ('not started', 'Ready to run', 'Skipped', 'later')]
        for name, first, second, expected in cases:
            with self.subTest(case=name):
                tasks = [step_task('T-0001', first), step_task('T-0002', second), step_task('T-0003', 'Checking')]
                found, _ = self.steps(tasks, [('First', '', ['T-0001', 'T-0002'])])
                self.assertEqual([step['state'] for step in found], [expected, 'now'])

    def test_first_later_step_becomes_now(self):
        cases = [('after done', ['Complete', 'Draft', 'Draft'], ['done', 'now', 'later']),
                 ('waiting', ['Draft', 'Waiting on owner'], ['later', 'waiting']),
                 ('blocked', ['Draft', 'Blocked'], ['later', 'blocked']),
                 ('now', ['Draft', 'Checking'], ['later', 'now']),
                 ('all done', ['Complete'], ['done']), ('nothing', [], [])]
        for name, statuses, expected in cases:
            with self.subTest(case=name):
                tasks = [step_task('T-%04d' % at, status) for at, status in enumerate(statuses, 1)]
                found, _ = self.steps(tasks)
                self.assertEqual([step['state'] for step in found], expected)


class PlanState(unittest.TestCase):
    def test_states(self):
        cases = [('empty', [], 'Unverifiable'), ('complete', ['Complete', 'Complete'], 'Complete'),
                 ('owner', ['Blocked', 'Waiting on owner'], 'Waiting on owner'),
                 ('blocked', ['Blocked', 'In progress'], 'Blocked'), ('interrupted', ['Interrupted'], 'Blocked'),
                 ('unverifiable', ['Unverifiable'], 'Blocked'), ('partly done', ['Complete', 'Ready to run'], 'In progress'),
                 ('in progress', ['In progress'], 'In progress'), ('checking', ['Checking'], 'In progress'),
                 ('ready', ['Draft', 'Ready to run'], 'Ready to run'), ('draft', ['Draft', 'Skipped'], 'Draft')]
        for name, statuses, expected in cases:
            with self.subTest(case=name):
                self.assertEqual(plan_view.plan_state([dict(status=status) for status in statuses]), expected)


class GroupMembers(unittest.TestCase):
    MEMBERS = [('root', None), ('one', None), ('two', None)]
    TITLES = dict(one='One', two='Two')
    VIEWS = dict(one='../one/plan-view.html', two=None)

    def group(self, tasks, externals=()):
        return plan_view.group_members(tasks, list(externals), self.MEMBERS, self.TITLES, self.VIEWS)

    def test_members_become_nodes(self):
        tasks = [member_task('T-0001', status='Complete'),
                 member_task('T-0002', deps=['T-0001', 'T-0003', 'T-0004'],
                             sib_deps=[('away', 'T-0009'), ('two', 'T-0007'), ('two', 'T-0006')]),
                 member_task('T-0003', 1, 'Complete', sib_deps=[('two', 'T-0007')]),
                 member_task('T-0004', 1, 'Ready to run', ['T-0001', 'T-0003'], [('away', 'T-0008'), ('two', 'T-0006')])]
        externals = [outside('away', 'T-0009'), outside('two', 'T-0007'), outside('away', 'T-0008'),
                     outside('away', 'T-0005')]
        before = copy.deepcopy((tasks, externals))
        own, nodes = self.group(tasks, externals)
        self.assertEqual(own, [member_task('T-0001', status='Complete'),
                               member_task('T-0002', deps=['T-0001'],
                                           sib_deps=[('away', 'T-0009'), ('two', ''), ('one', '')])])
        self.assertEqual(nodes, [
            node('one', 'One', 'In progress', 1, 2, ['x:two:', 'T-0001', 'x:away:T-0008'], '../one/plan-view.html'),
            node('two', 'Two', 'Unverifiable', 0, 0, [], None),
            outside('away', 'T-0009'), outside('away', 'T-0008')])
        self.assertEqual((tasks, externals), before)

    def test_single_plan(self):
        tasks = [member_task('T-0001')]
        own, nodes = plan_view.group_members(tasks, [], [('root', None)], {}, {})
        self.assertEqual((own, nodes), (tasks, []))
        self.assertIsNot(own[0], tasks[0])

    def test_cycle(self):
        cases = [('through the root', [member_task('T-0001', deps=['T-0004']), member_task('T-0002', 1, deps=['T-0001']),
                                       member_task('T-0004', 1)]),
                 ('between members', [member_task('T-0001', 1, deps=['T-0002']), member_task('T-0002', 2),
                                      member_task('T-0003', 2, deps=['T-0004']), member_task('T-0004', 1)])]
        for name, tasks in cases:
            with self.subTest(case=name):
                self.assertIsNone(self.group(tasks))


class Handoffs(Workspaces):
    def family(self, *contracts):
        self.initiative(self.ws, parent='root')
        root = self.plan('root', ('T-0001', 'Draft', 'n/a'))
        self.initiative(root, children={'demo': 'child'},
                        contracts=[dict({'from': source, 'to': target}) for source, target in contracts])

    def found(self):
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors):
            result = plan_view.handoffs(self.ws)
        return result, errors.getvalue()

    def test_plan_without_parent(self):
        self.write(self.ws, 'accepted-inputs.json', json.dumps([dict(task='base:T-0001')]))
        self.assertEqual(self.found(), (([], []), ''))

    def test_receives_and_delivers(self):
        base = self.plan('base', ('T-0001', 'Complete', 'n/a'), ('T-0002', 'In progress', 'n/a'))
        self.write(base, 'plan-view.html', '')
        after = self.plan('after', ('T-0001', 'Draft', 'n/a'))
        self.write(after, 'plan.md', 'No heading.\n')
        self.family(('base:T-0001', 'demo:T-0001'), ('base:T-0002', 'demo:T-0002'), ('demo:T-0001', 'after:T-0001'),
                    ('demo:T-0002', 'after:T-0001'), ('base:T-0001', 'after:T-0009'))
        accepted = ['base:T-0001', 'gone:T-0004', 'base:T-0008', '../base:T-0001', 'T-0001', 'base:T-0001x']
        self.write(self.ws, 'accepted-inputs.json', json.dumps([dict(task=name) for name in accepted]))
        view = '../base/plan-view.html#task-'
        receives = [dict(id='x:base:T-0001', plan='Base', title='Do T-0001', status='Complete', own=['T-0001'], href=view + 'T-0001'),
                    dict(id='x:base:T-0002', plan='Base', title='Do T-0002', status='In progress', own=['T-0002'], href=view + 'T-0002'),
                    dict(id='x:gone:T-0004', plan='gone', title='T-0004', status='Unverifiable', own=[], href=None),
                    dict(id='x:base:T-0008', plan='Base', title='T-0008', status='Unverifiable', own=[], href=view + 'T-0008')]
        delivers = [dict(id='x:after:T-0001', plan='after', title='Do T-0001', status='Draft', own=['T-0001', 'T-0002'], href=None)]
        self.assertEqual(self.found(), ((receives, delivers), ''))

    def links(self):
        """The titles each card needs and leads to, and those of the part that lists the handoffs."""
        self.assertEqual(self.main()[0], 0)
        page = (self.ws / 'plan-view.html').read_text(encoding='utf-8')
        side = lambda name: re.findall(r'<li><(?:a[^>]*|span)>(.*?)</', re.search(r'<h3>%s</h3>(.*?)</section>' % name, page, re.S).group(1))
        return {ident: tuple([title for title, _ in card[key]] for key in ('needed', 'led')) for ident, card in cards(page).items()}, side('Receives'), side('Delivers')

    def test_cards_count_the_handoffs_of_their_task(self):
        self.plan('base', ('T-0001', 'Complete', 'n/a'), ('T-0002', 'Complete', 'n/a'))
        self.family(('base:T-0001', 'demo:T-0002'), ('demo:T-0002', 'root:T-0001'))
        self.write(self.ws, 'accepted-inputs.json', json.dumps([dict(task='base:T-0002')]))
        self.assertEqual(self.links(), ({'T-0001': ([], []), 'T-0002': (['Do T-0001'], ['Do T-0001'])}, ['Do T-0001', 'Do T-0002'], ['Do T-0001']))
        self.write(self.ws, 'AGENTS.md', '## Sibling workspaces\n\n| Sibling | Path | Relation |\n|---|---|---|\n| first | docs/plans/base | first |\n')
        self.plan('demo', ('T-0001', 'Draft', 'n/a', 'T-0002'), ('T-0002', 'Draft', 'n/a', 'T-0001 [first]'))
        self.assertEqual(self.links()[0], {'T-0001': (['Do T-0002'], []), 'T-0002': (['Do T-0001'], ['Do T-0001', 'Do T-0001'])})
        self.plan('demo', ('T-0002', 'Draft', 'n/a'))
        self.assertEqual(self.links(), ({'T-0002': ([], [])}, ['Do T-0001', 'Do T-0002'], ['Do T-0001']), 'one task leaves its handoffs to their own part')

    def test_a_change_in_any_handed_plan_makes_the_page_stale(self):
        far = self.plan('far', ('T-0001', 'Complete', 'n/a'))
        self.family()
        self.write(self.ws, 'accepted-inputs.json', json.dumps([dict(task='far:T-0001')]))
        self.assertEqual(self.main()[0], 0)
        self.assertEqual(self.main('--check')[0], 0)
        board = far / 'task-board.md'
        board.write_text(board.read_text(encoding='utf-8').replace('| Complete |', '| Blocked |'), encoding='utf-8')
        code, out, _ = self.main('--check')
        self.assertEqual((code, out.strip()), (1, 'view stale: far:task-board.md'))

    def test_invalid_accepted_inputs(self):
        self.family(('base:T-0001', 'demo:T-0001'))
        item = dict(id='x:base:T-0001', plan='base', title='T-0001', status='Unverifiable', own=['T-0001'], href=None)
        for text in ('{', '{}', '[1]', '[{}]', '[{"task": 1}]'):
            with self.subTest(text=text):
                self.write(self.ws, 'accepted-inputs.json', text)
                self.assertEqual(self.found(), (([item], []),
                                                'note: ignored the invalid accepted-inputs.json of demo\n'))


class SkippedTasks(unittest.TestCase):
    def test_skipped_tasks_count_for_nothing(self):
        tasks = [step_task('T-0001', 'Complete'), step_task('T-0002', 'Skipped'), step_task('T-0003', 'Skipped')]
        found, _ = plan_view.journey_steps(tasks, [('First', 'Base', ['T-0001', 'T-0002'])], {}, {}, {t['id']: t['id'] for t in tasks}, {t['id']: 0 for t in tasks})
        self.assertEqual(found, [dict(title='Base', text='', state='done', tasks=['T-0001'])])
        self.assertEqual([plan_view.plan_state(tasks), plan_view.plan_state(tasks[1:])], ['Complete', 'Unverifiable'])


if __name__ == '__main__':
    unittest.main()
