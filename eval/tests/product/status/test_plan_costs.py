"""Cost figures: the pure module. All data is synthetic."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
SCRIPTS = ROOT / 'skills' / 'tackle' / 'scripts'
sys.dont_write_bytecode = True
sys.path.insert(0, str(SCRIPTS))
import plan_costs  # noqa: E402

HEADER = ('| Run ID | Event | Task | Role | Host | Tier | Model | Effort | Timestamp | Status | Tokens | Cost | Verification | Source |\n'
          '|---|---|---|---|---|---|---|---|---|---|---|---|---|---|\n')


def at(clock, day=5):
    return '2026-01-%02dT%sZ' % (day, clock)


def row(run, event, task, when, role='executor', source='n/a', check='n/a'):
    return '| %s | %s | %s | %s | host | fast | model-a | medium | %s | success | n/a | n/a | %s | %s |\n' % (
        run, event, task, role, when, check, source)


def pair(run, task, begin, end, role='executor', source='n/a'):
    return row(run, 'start', task, begin, role) + row(run, 'finish', task, end, role, source)


ONE = pair('run-0001', 'T-0001', at('10:00:00'), at('10:00:10'))


def member(usage='', telemetry='', key=''):
    return dict(key=key, usage=HEADER + usage, telemetry=telemetry)


def record(ident, amount, scope='role', currency='USD', basis='billed', when=None, collector='tool'):
    metrics = dict(cost=amount, currency=currency)
    if basis:
        metrics['cost_basis'] = basis
    return json.dumps(dict(scope=scope, collector=collector, run_id=ident, scope_id=ident,
                           captured_at=when or at('12:00:00'), metrics=metrics)) + '\n'


class Costs(unittest.TestCase):
    def costs(self, *members):
        return plan_costs.costs(list(members))

    def test_whole_result(self):
        found = self.costs(member(ONE, record('run-0001', 1)))
        group = dict(scope='role', currency='USD', basis='billed', estimate=False, amount='1', n=1, m=1, total=True)
        self.assertEqual(found, dict(groups=[group], runs=1, unreadable=0))

    def test_total_needs_every_run(self):
        usage = ONE + pair('run-0002', 'T-0001', at('11:00:00'), at('11:00:10'))
        both = record('run-0001', 0.1) + record('run-0002', 0.2)
        cases = [('all', both, '0.3', 2, True), ('one missing', record('run-0001', 0.1), '0.1', 1, False),
                 ('no basis', record('run-0001', 1, basis='') + record('run-0002', 2, basis=''), '3', 2, False),
                 ('newest wins', both + record('run-0001', 5, when=at('13:00:00')), '5.2', 2, True)]
        for name, telemetry, amount, n, total in cases:
            with self.subTest(case=name):
                group, = self.costs(member(usage, telemetry))['groups']
                self.assertEqual((group['amount'], group['n'], group['m'], group['total']), (amount, n, 2, total))

    def test_one_amount_per_record(self):
        cases = [
            ('cost and currency cost', dict(cost=1, currency='USD', cost_usd=2, cost_basis='billed'), [('1', False)]),
            ('cost and equivalent', dict(cost=1, currency='USD', api_equivalent_cost=2, cost_basis='API-Equivalent'),
             [('1', True)]),
            ('currency cost and equivalent', dict(cost_usd=3, api_equivalent_cost=4, currency='USD', cost_basis='Estimate'),
             [('3', True)]),
            ('billed and estimate', dict(cost=1, currency='USD', api_equivalent_cost=2, cost_basis='billed'),
             [('1', False), ('2', True)]),
            ('currency names in order', dict(cost_usd=1, cost_eur=dict(amount=2, currency='USD'), cost_basis='billed'),
             [('2', False)]),
        ]
        for name, metrics, expected in cases:
            with self.subTest(case=name):
                line = json.dumps(dict(scope='role', run_id='run-0001', metrics=metrics))
                found = self.costs(member(ONE, line))
                self.assertEqual([(g['amount'], g['estimate']) for g in found['groups']], expected)

    def test_scopes_currencies_and_shared_sessions(self):
        shared = pair('run-0001', 'T-0001', at('10:00:00'), at('10:00:10'), source='session-shared')
        first = member(shared, record('session-shared', 2, 'session') + record('run-0001', 1) + 'broken\n\n   \n[1]\n'
                       + record('account-one', 9, 'account'), 'one')
        second = member(shared, record('session-shared', 2, 'session') + record('run-0001', 3, currency='EUR')
                        + '[' * 100000 + '\n', 'two')
        found = self.costs(first, second)
        self.assertEqual([(g['scope'], g['currency'], g['amount'], g['n'], g['total']) for g in found['groups']],
                         [('role', 'EUR', '3', 1, False), ('role', 'USD', '1', 1, False), ('session', 'USD', '2', 2, True)])
        self.assertEqual((found['runs'], found['unreadable']), (2, 3))

    def test_shapes_of_a_recorded_amount(self):
        line = dict(scope='role', run_id='run-0001')
        cases = [('zero', dict(cost=0, currency='USD', basis='billed'), [('0', 'USD', 'billed', True)]),
                 ('nested amount', dict(cost=dict(amount=2, value=9, currency='EUR', basis='billed'), currency='USD', cost_basis='other'),
                  [('2', 'EUR', 'billed', True)]),
                 ('nested value', dict(cost=dict(value=3), currency='USD', cost_basis='billed'), [('3', 'USD', 'billed', True)]),
                 ('currency name', dict(cost_eur=2, currency='USD', cost_basis='billed'), [('2', 'EUR', 'billed', True)]),
                 ('long name', dict(cost_euro=2, cost_basis='billed'), []),
                 ('small', dict(cost=0.0000001, currency=' USD ', cost_basis=' billed '), [('0.0000001', 'USD', 'billed', True)]),
                 ('basis not text', dict(cost=1, currency='USD', cost_basis=4), [('1', 'USD', '', False)]),
                 ('negative', dict(cost=-1, currency='USD'), []), ('boolean', dict(cost=True, currency='USD'), []),
                 ('text', dict(cost='1', currency='USD'), []), ('infinite', dict(cost=float('inf'), currency='USD'), []),
                 ('no currency', dict(cost=1), []), ('blank currency', dict(cost=1, currency=' '), []),
                 ('numeric currency', dict(cost=1, currency=5), []), ('not a record', 4, [])]
        for name, metrics, expected in cases:
            with self.subTest(case=name):
                found = self.costs(member(ONE, json.dumps(dict(line, metrics=metrics))))
                self.assertEqual([(g['amount'], g['currency'], g['basis'], g['total']) for g in found['groups']], expected)

    def test_which_capture_is_newest(self):
        noon = at('12:00:00')
        cases = [('later', noon, at('13:00:00'), '2'), ('east zone', noon, '2026-01-05T12:30:00+01:00', '1'),
                 ('west zone', noon, '2026-01-05T11:30:00-0100', '2'), ('no seconds', '2026-01-05T12:00Z', at('12:00:01'), '2'),
                 ('milliseconds', at('12:00:00.001'), at('12:00:00,002'), '2'),
                 ('below milliseconds', at('12:00:00.0001'), at('12:00:00.0002'), '1'),
                 ('long fraction', noon, at('12:00:00.123456789'), '2'),
                 ('wrapped', noon, ' `2026-01-05 13:00 Z` ', '2'),
                 ('invalid date', '2026-13-01T00:00Z', '2020-01-01T00:00Z', '2'),
                 ('invalid zone minutes', '2020-01-01T00:00Z', '2026-01-05T12:00+01:75', '1'),
                 ('no zone', noon, '2026-01-05T13:00:00', '1'), ('trailing text', noon, '2026-01-05T13:00Z later', '1'),
                 ('number', noon, 5, '1')]
        for name, first, second, expected in cases:
            with self.subTest(case=name):
                group, = self.costs(member(ONE, record('run-0001', 1, when=first) + record('run-0001', 2, when=second)))['groups']
                self.assertEqual(group['amount'], expected)

    def test_capture_without_a_moment(self):
        bare = json.dumps(dict(scope='role', run_id='run-0001', metrics=dict(cost=1, currency='USD'))) + '\n'
        group, = self.costs(member(ONE, bare + record('run-0001', 2)))['groups']
        self.assertEqual(group['amount'], '2')

    def test_identity_of_a_record(self):
        metrics = dict(cost=1, currency='USD')
        lines = [dict(scope='role', metrics=metrics), dict(scope='session', metrics=metrics),
                 dict(scope='session', scope_id='session-one', metrics=metrics),
                 dict(scope='session', scope_id='session-one', collector='', metrics=metrics),
                 dict(scope='role', run_id=1234, metrics=metrics)]
        usage = pair('1234', 'T-0001', at('10:00:00'), at('10:00:10'), source='session-one')
        found = self.costs(member(usage, '\n'.join(map(json.dumps, lines))))
        self.assertEqual([(g['scope'], g['amount'], g['n']) for g in found['groups']], [('role', '1', 1), ('session', '1', 1)])

    def test_which_record_and_which_runs_count(self):
        usage = pair('run-0001', 'T-0001', at('10:00:00'), at('10:00:10'), source='session-one')
        two = (row('run-0001', 'finish', 'T-0001', at('10:00:10'), source='session-one') + row('run-0001', 'start', 'T-0001', at('10:00:00'))
               + row('run-0001', 'finish', 'T-0001', at('10:00:20'), source='session-two'))
        unfinished = (row('run-0001', 'start', 'T-0001', at('10:00:00'), source='session-one')
                      + row('run-0001', 'observe-incomplete', 'T-0001', at('10:00:10'), source='session-one'))
        cases = [('first of a tie', usage, record('run-0001', 1) + record('run-0001', 2), '1', 1, True),
                 ('two collectors', usage, record('session-one', 1, 'session', collector='a') + record('session-one', 2, 'session', collector='b'), '3', 1, True),
                 ('unknown run', usage, record('run-0001', 1) + record('run-0008', 2) + record('run-0009', 2), '5', 1, False),
                 ('two finishes', two, record('session-one', 1, 'session') + record('session-two', 2, 'session'), '3', 1, True),
                 ('start of a name', usage, record('session', 1, 'session'), '1', 0, False),
                 ('end of a name', usage, record('one', 1, 'session'), '1', 0, False),
                 ('literal name', usage, record('session.one', 1, 'session'), '1', 0, False),
                 ('only start and incomplete', unfinished, record('session-one', 1, 'session'), '1', 0, False),
                 ('no runs', '', record('run-0001', 1), '1', 0, False)]
        for name, rows, telemetry, amount, n, total in cases:
            with self.subTest(case=name):
                group, = self.costs(member(rows, telemetry))['groups']
                self.assertEqual((group['amount'], group['n'], group['total']), (amount, n, total))

    def test_missing_cost(self):
        found = self.costs(member(ONE, json.dumps(dict(scope='role', run_id='run-0001', metrics=dict(input=4)))))
        self.assertEqual(found, dict(groups=[], runs=1, unreadable=0))


class Tables(unittest.TestCase):
    def runs(self, usage):
        return plan_costs.costs([dict(key='', usage=usage, telemetry='')])['runs']

    def covered(self, usage, ident):
        found = plan_costs.costs([dict(key='', usage=usage, telemetry=record(ident, 1, 'session'))])
        return found['groups'][0]['n']

    def test_which_rows_start_a_run(self):
        head = '| Run ID | Event |\n|---|---|\n'
        start = '| run-0001 | start |\n'
        cases = [('plain', head + start, 1),
                 ('other column name', '| Run | Event |\n|---|---|\n' + start, 0),
                 ('ruled header in capitals', '| RUN ID | EVENT |\n|---|---|\n' + start, 1),
                 ('header without rule', '| Run ID | Event |\n' + start, 1),
                 ('other order', '| Event | Run ID |\n|---|---|\n| start | run-0001 |\n', 1),
                 ('no header', start, 0),
                 ('empty run', head + '|  | start |\n', 0),
                 ('cut row', head + '| run-0001 |\n', 0),
                 ('finish only', head + '| run-0001 | finish |\n', 0),
                 ('loose rule after a row', head + start + '---\n', 1),
                 ('blank row after a row', head + start + '|  |  |\n', 1),
                 ('two rules', head + '|---|---|\n' + start, 1),
                 ('line without a leading bar', head + 'x run-0001 | start |\n', 0),
                 ('several tables', head + start + '\n| Name | Value |\n|---|---|\n| run-0002 | start |\n\n'
                  + head + '| run-0003 | start |\n', 2)]
        for name, usage, expected in cases:
            with self.subTest(case=name):
                self.assertEqual(self.runs(usage), expected)

    def test_source_cell(self):
        head = '| Run ID | Event | Source |\n|---|---|---|\n| run-0001 | start | n/a |\n'
        cases = [('escaped bar', head + '| run-0001 | finish | tool\\|one |\n', 'tool|one', 1),
                 ('cut row', head + '| run-0001 | finish |\n', 'tool', 0),
                 ('no source column', '| Run ID | Event |\n|---|---|\n| run-0001 | start |\n| run-0001 | finish |\n', 'run-0001', 0)]
        for name, usage, ident, expected in cases:
            with self.subTest(case=name):
                self.assertEqual(self.covered(usage, ident), expected)


class OtherTables(unittest.TestCase):
    def test_only_the_columns_of_a_run_table_count(self):
        """Cells may touch their bars, and a table without Run ID starts no run, even with an unnamed column."""
        tight = '|Run ID|Event|Source|\n|---|---|---|\n|run-0001|start||\n|run-0001|finish|session-one|\n'
        other = '\n| Event | |\n|---|---|\n| start | x |\n'
        found = plan_costs.costs([dict(key='', usage=tight + other, telemetry=record('session-one', 1, 'session'))])
        self.assertEqual([(g['n'], g['m'], g['total']) for g in found['groups']], [(1, 1, True)])


if __name__ == '__main__':
    unittest.main()
