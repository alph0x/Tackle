"""Timeline and cost figures: the pure module, and the page the real command writes. All data is synthetic."""
import html
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
SCRIPTS = ROOT / 'skills' / 'tackle' / 'scripts'
TEMPLATE = ROOT / 'skills' / 'tackle' / 'references' / 'plan-view.template.md'
# Joined here, so that no home folder is written in the suite.
HOMES = '/' + 'Users'
sys.dont_write_bytecode = True
sys.path.insert(0, str(SCRIPTS))
import plan_timeline  # noqa: E402
import plan_view  # noqa: E402

HEADER = ('| Run ID | Event | Task | Role | Host | Tier | Model | Effort | Timestamp | Status | Tokens | Cost | Verification | Source |\n'
          '|---|---|---|---|---|---|---|---|---|---|---|---|---|---|\n')


def at(clock, day=5):
    return '2026-01-%02dT%sZ' % (day, clock)


def row(run, event, task, when, role='executor', source='n/a', check='n/a'):
    return '| %s | %s | %s | %s | host | fast | model-a | medium | %s | success | n/a | n/a | %s | %s |\n' % (
        run, event, task, role, when, check, source)


def pair(run, task, begin, end, role='executor', source='n/a'):
    return row(run, 'start', task, begin, role) + row(run, 'finish', task, end, role, source)


def member(usage='', telemetry='', key=''):
    return dict(key=key, usage=HEADER + usage, telemetry=telemetry)


def task(ident, stage=1, status='Ready to run', deps=()):
    return dict(id=ident, stage=stage, status=status, deps=list(deps))


def model(usage, tasks=None):
    return plan_timeline.timeline([member(usage)], [task('T-0001')] if tasks is None else tasks)


def record(ident, amount, scope='role', currency='USD', basis='billed', when=None, collector='tool'):
    metrics = dict(cost=amount, currency=currency)
    if basis:
        metrics['cost_basis'] = basis
    return json.dumps(dict(scope=scope, collector=collector, run_id=ident, scope_id=ident,
                           captured_at=when or at('12:00:00'), metrics=metrics)) + '\n'


def plain(fragment):
    return ' '.join(html.unescape(re.sub(r'<[^>]+>', ' ', fragment)).split())


class Intervals(unittest.TestCase):
    def test_union_of_intervals(self):
        cases = [
            ('overlap', ('10:00:00', '10:10:00'), ('10:05:00', '10:20:00'), 1200, 0),
            ('equal', ('10:00:00', '10:10:00'), ('10:00:00', '10:10:00'), 600, 0),
            ('contiguous', ('10:00:00', '10:10:00'), ('10:10:00', '10:20:00'), 1200, 0),
            ('one second apart', ('10:00:00', '10:10:00'), ('10:10:01', '10:20:00'), 1199, 1),
            ('zero', ('10:00:00', '10:00:00'), ('10:00:00', '10:00:00'), 0, 0),
        ]
        for name, first, second, observed, idle in cases:
            with self.subTest(case=name):
                found = model(pair('run-0001', 'T-0001', at(first[0]), at(first[1]))
                              + pair('run-0002', 'T-0001', at(second[0]), at(second[1])))
                self.assertEqual((found['observed'], found['idle'], found['n'], found['m']), (observed, idle, 2, 2))

    def test_work_excludes_coordination(self):
        found = model(pair('run-0001', 'T-0001', at('10:00:00'), at('10:10:00'))
                      + pair('run-0002', 'T-0001', at('10:00:00'), at('19:09:00'), 'coordinator'))
        self.assertEqual((found['work'], found['observed']), (600, 32940))
        self.assertEqual((found['rows'][0]['work'], found['rows'][0]['observed']), (600, 32940))

    def test_work_has_its_own_coverage(self):
        ui = plan_view.UI['en']
        cases = [
            ('execution open', row('run-0001', 'start', 'T-0001', at('10:00:00'))
             + pair('run-0002', 'T-0001', at('10:00:00'), at('19:00:00'), 'coordinator'),
             [('Execution and review', 'No duration', 0, 1), ('All roles', '9 h', 1, 2)]),
            ('coordination open', pair('run-0001', 'T-0001', at('10:00:00'), at('10:00:10'))
             + row('run-0002', 'start', 'T-0001', at('10:00:00'), 'coordinator'),
             [('Execution and review', '10 s', 1, 1), ('All roles', '10 s', 1, 2)]),
        ]
        for name, usage, expected in cases:
            with self.subTest(case=name):
                self.assertEqual(plan_view.time_figures(model(usage), ui), expected)

    def test_stage_without_interval_has_no_waits(self):
        found = model(row('run-0001', 'start', 'T-0001', at('10:00:00')))
        text = plain(plan_view.stage_table(found['stages'], plan_view.UI['en']))
        self.assertIn('0 of 1 with an interval', text)
        self.assertIn('— —', text)
        self.assertNotIn('0 s', text)

    def test_unused_values_are_gone(self):
        self.assertNotIn('members_sessions', model(''))
        self.assertFalse(hasattr(plan_view, 'keyed_label'))
        for lang in ('en', 'es'):
            with self.subTest(lang=lang):
                self.assertFalse({'tl_observed', 'tl_with_interval'} & set(plan_view.UI[lang]))

    def test_zones_and_milliseconds(self):
        found = model(pair('run-0001', 'T-0001', '2026-01-05T12:00:00+02:00', '2026-01-05T10:00:01.500Z'))
        self.assertEqual(found['observed'], 1.5)

    def test_runs_without_interval(self):
        start = row('run-0001', 'start', 'T-0001', at('10:00:00'))
        end = row('run-0001', 'finish', 'T-0001', at('10:01:00'))
        cases = [
            ('duplicate', start + start + end), ('duplicate', start + end + end), ('orphan', end),
            ('no_finish', start), ('incomplete', start + row('run-0001', 'observe-incomplete', 'T-0001', at('10:01:00'))),
            ('no_start', row('run-0001', 'observe-incomplete', 'T-0001', at('10:01:00'))),
            ('mismatch', start + row('run-0001', 'finish', 'T-0002', at('10:01:00'))),
            ('mismatch', start + row('run-0001', 'finish', 'T-0001', at('10:01:00'), 'reviewer')),
            ('start_time', row('run-0001', 'start', 'T-0001', '2026-01-05T10:00:00') + end),
            ('finish_time', start + row('run-0001', 'finish', 'T-0001', 'n/a')),
            ('end_before_start', start + row('run-0001', 'finish', 'T-0001', at('09:59:59'))),
        ]
        for reason, usage in cases:
            with self.subTest(case=reason):
                found = model(usage)
                self.assertEqual([e['reason'] for e in found['events']], [reason])
                self.assertEqual((found['n'], found['m'], found['partial']), (0, 1, True))

    def test_gap_is_unknown_only_when_an_unmeasured_run_could_fill_it(self):
        base = pair('run-0001', 'T-0001', at('10:00:00'), at('10:01:00')) + pair('run-0002', 'T-0001', at('10:05:00'), at('10:06:00'))
        cases = [('starts at gap end', '10:05:00', 240, 0, 0), ('starts just before gap end', '10:04:59', 0, 240, 1)]
        for name, clock, idle, unknown, causes in cases:
            with self.subTest(case=name):
                found = model(base + row('run-0003', 'start', 'T-0001', at(clock)))
                self.assertEqual((found['idle'], found['unknown'], found['causes']), (idle, unknown, causes))
        with self.subTest(case='no valid start affects its task only'):
            tasks = [task('T-0001'), task('T-0002', 2)]
            found = model(base + row('run-0003', 'finish', 'T-0002', at('09:00:00')), tasks)
            self.assertEqual((found['rows'][0]['idle'], found['rows'][0]['unknown']), (240, 0))
            self.assertEqual(found['unknown'], 240)
            self.assertEqual([(s['stage'], s['idle']) for s in found['stages']], [(1, 240), (2, 0)])

    def test_rows_others_focused_and_unkeyed_tables(self):
        usage = pair('run-0001', 'PLAN', at('10:00:00'), at('10:00:10'))
        found = model(usage)
        self.assertEqual((found['rows'][0]['m'], found['other']['observed']), (0, 10))
        focused = model(usage + pair('run-0002', 'T-0001', at('11:00:00'), at('11:00:05')), [])
        self.assertEqual(([r['id'] for r in focused['rows']], focused['stages']), (['PLAN', 'T-0001'], []))
        old = dict(key='', telemetry='', usage=HEADER.replace('| Task |', '| Point |') + usage
                   + '\n| Role | Count |\n|---|---|\n| executor | 2 |\n')
        found = plan_timeline.timeline([old], [])
        self.assertEqual((found['rows'][0]['id'], found['unkeyed'], found['m']), ('PLAN', 1, 1))

    def test_same_run_id_counts_once_per_member(self):
        usage = pair('run-0001', 'T-0001', at('10:00:00'), at('10:00:10'))
        found = plan_timeline.timeline([member(usage, key='one'), member(usage, key='two')],
                                       [task('one:T-0001'), task('two:T-0001')])
        self.assertEqual((found['m'], found['observed'], found['other']), (2, 10, None))

    def test_axis_compresses_from_one_day(self):
        cases = [('one day', '2026-01-06T10:00:10Z', 1), ('under one day', '2026-01-06T10:00:09.999Z', 0)]
        for name, begin, strips in cases:
            with self.subTest(case=name):
                found = model(pair('run-0001', 'T-0001', at('10:00:00'), at('10:00:10'))
                              + pair('run-0002', 'T-0001', begin, at('11:00:00', 6)))
                self.assertEqual(sum(1 for span in found['axis'] if span['kind'] == 'compressed'), strips)

    def test_axis_marks_use_a_round_step(self):
        found = model(pair('run-0001', 'T-0001', at('10:00:00'), at('18:00:00')))
        ticks = plan_timeline.axis_ticks(found['axis'])
        self.assertEqual((ticks['step'], len(ticks['marks'])), (5400, 6))

    def test_role_types(self):
        for role, kind in (('executorHelper', 'exec'), ('repair', 'exec'), ('reviewer', 'review'), ('lock', 'review'),
                           ('lock-second', 'review'), ('reviewer-second', 'review'), ('adversary', 'review'),
                           ('coordinator', 'other')):
            with self.subTest(role=role):
                self.assertEqual(plan_timeline.role_kind(role), kind)


class Records(unittest.TestCase):
    def test_moments(self):
        base = plan_timeline.parse_time('2026-01-05T10:00:00Z')
        cases = [('minutes east', '2026-01-05T12:30:00+02:30', 0), ('minutes west', '2026-01-05T07:15:00-02:45', 0),
                 ('no colon, no seconds', '2026-01-05 11:00 +0100', 0), ('last valid minute', '2026-01-05T10:59:00+00:59', 0),
                 ('widest zone', '2026-01-06T09:59:00+23:59', 0), ('short fraction', '2026-01-05T10:00:00.5Z', 500),
                 ('long fraction', '2026-01-05T10:00:00,1239Z', 123), ('quoted', '`2026-01-05T10:00:00Z`', 0),
                 ('minute out of range', '2026-01-05T10:00:00+00:60', None),
                 ('zone out of range', '2026-01-05T10:00:00+24:00', None),
                 ('month out of range', '2026-13-05T10:00:00Z', None), ('no zone', '2026-01-05T10:00:00', None)]
        for name, value, delta in cases:
            with self.subTest(case=name):
                self.assertEqual(plan_timeline.parse_time(value), None if delta is None else base + delta)

    def test_moment_text(self):
        base = plan_timeline.parse_time('2026-01-05T10:00:01Z')
        self.assertEqual([plan_timeline.utc_text(base + extra) for extra in (0, 7, 500)],
                         ['2026-01-05 10:00:01', '2026-01-05 10:00:01.007', '2026-01-05 10:00:01.500'])
        self.assertEqual([repr(plan_timeline.seconds_of(ms)) for ms in (2000, 2001)], ['2', '2.001'])

    def test_every_column_of_a_session(self):
        header = '| Run ID | Event | Point | Role | Model | Note | %s | Verification | Source | %s |\n|---|---|---|---|---|---|---|---|---|---|\n'
        line = '| %s | %s | T-0001 | %s | %s | a \\| b | %s | %s | %s | %s |\n'
        for when in ('Timestamp', 'Time', 'At', 'Observed at', 'Observed', 'Date', 'When'):
            for outcome in ('Result', 'Outcome', 'Status', 'State'):
                with self.subTest(when=when, outcome=outcome):
                    usage = (header % (when, outcome) + line % ('run-0001', 'start', 'lock', 'first', '10 o\'clock', '', '', '')
                             + line % ('run-0001', 'finish', 'lock', '', '`2026-01-05T10:00:00Z`', 'checked', 'origin', 'good'))
                    found, = plan_timeline.member_sessions(member('\n' + usage, key='one'))[0]
                    self.assertEqual({k: found[k] for k in ('member', 'run', 'task', 'role', 'model', 'start', 'finish', 'result',
                                                           'source', 'verification', 'finish_source', 'reason')},
                                     dict(member='one', run='run-0001', task='T-0001', role='lock', model='first', start="10 o'clock",
                                          finish='2026-01-05T10:00:00Z', result='good', source='origin', verification='checked',
                                          finish_source='origin', reason='start_time'))
                    self.assertEqual(found['first_ms'], plan_timeline.parse_time('2026-01-05T10:00:00Z'))

    def test_moments_in_free_text_are_not_the_time(self):
        header = '| Run ID | Verification | Source | Event | Task | Role | Finished |\n|---|---|---|---|---|---|---|\n'
        usage = header + ''.join('| %s | %s | %s | %s | T-0001 | lock | %s |\n' % (at('09:00:00'), at('08:00:00'), at('07:00:00'), event, when)
                                 for event, when in (('start', at('10:00:00')), ('finish', at('10:00:05'))))
        found = plan_timeline.timeline([dict(key='', usage=usage, telemetry='')], [])
        self.assertEqual((found['observed'], found['sessions'][0]['start']), (5, at('10:00:00')))

    def test_table_edges(self):
        first, last = row('run-0001', 'start', 'T-0001', at('10:00:00')), row('run-0001', 'finish', 'T-0001', at('10:00:05'))
        bare = '| Run ID | Event | Task | Role | Timestamp |\n'
        short = '| run-0001 | start | T-0001 | lock | %s |\n| run-0001 | finish | T-0001 | lock | %s\n' % (at('10:00:00'), at('10:00:05'))
        cases = [('blank row between', HEADER + first + '|  |  |\n' + last, 1, 5, 0),
                 ('rule without bars after a row', HEADER + last + first + '---\n', 1, 5, 0),
                 ('header without a rule', bare + short, 1, 5, 0),
                 ('row cut before the time', bare + short.replace(' | %s |\n' % at('10:00:00'), '\n', 1), 1, 0, 0),
                 ('unknown event', HEADER + row('run-0001', 'pause', 'T-0001', at('10:00:00')), 0, 0, 0),
                 ('no run', HEADER + row('', 'start', 'T-0001', at('10:00:00')), 0, 0, 0),
                 ('text outside a table', HEADER + 'x' + first[1:], 0, 0, 0),
                 ('two tables without runs', '| A |\n|---|\n| b |\n\n| C |\n|---|', 0, 0, 2)]
        for name, usage, count, observed, unkeyed in cases:
            with self.subTest(case=name):
                found = plan_timeline.timeline([dict(key='', usage=usage, telemetry='')], [])
                self.assertEqual((found['m'], found['observed'], found['unkeyed']), (count, observed, unkeyed))

    def test_an_escaped_bar_can_end_a_row(self):
        self.assertEqual(plan_timeline.cells('| a | b \\|'), ['a', 'b |'])
        self.assertEqual(plan_timeline.cells('|a|b|'), ['a', 'b'])

    def test_gaps_and_their_sessions(self):
        base = ''.join(pair('run-%04d' % n, 'T-0001', at('10:%02d:00' % (n * 5)), at('10:%02d:00' % (n * 5 + 1))) for n in range(3))
        touching = pair('run-0008', 'T-0001', at('10:01:00'), at('10:02:00'))
        found = model(base + touching + row('run-0009', 'start', 'T-0001', at('10:07:00')))
        self.assertEqual([(g['seconds'], g['kind']) for g in found['gaps']], [(180, 'idle'), (240, 'unknown')])
        self.assertEqual((found['causes'], found['first'], found['last'], found['partial']),
                         (1, plan_timeline.parse_time(at('10:00:00')), plan_timeline.parse_time(at('10:11:00')), True))
        self.assertEqual([s['seconds'] for s in found['sessions']], [60, 60, 60, 60, None])
        self.assertFalse(model(base)['partial'])

    def test_a_discordant_run_weighs_once_on_each_task_it_names(self):
        base = ''.join(pair('run-%s-%d' % (ident, n), ident, at('1%d:00:00' % n), at('1%d:01:00' % n))
                       for ident in ('T-0001', 'T-0002') for n in (0, 1))
        found = model(base + row('run-0009', 'start', 'T-0001', at('10:30:00')) + row('run-0009', 'finish', 'T-0002', at('10:31:00')),
                      [task('T-0001'), task('T-0002', 2)])
        self.assertEqual([(r['m'], r['causes'], r['idle'], r['unknown']) for r in found['rows'] + found['stages']],
                         [(3, 1, 0, 3540), (2, 1, 0, 3540)] * 2)
        same = model(base + row('run-0009', 'start', 'T-0001', at('09:00:00')) + row('run-0009', 'observe-incomplete', 'T-0002', at('09:05:00'))
                     + row('run-0009', 'finish', 'T-0001', at('09:10:00')), [task('T-0001'), task('T-0002', 2)])
        self.assertEqual([r['unknown'] for r in same['rows']], [0, 0])

    def test_rows_use_the_name_of_their_task(self):
        listed = [dict(task('T-0001', 3, 'Complete'), name='one:T-0001'), dict(id='T-0002', name='one:T-0002', stage=None)]
        found = plan_timeline.timeline([member(pair('run-0001', 'T-0001', at('10:00:00'), at('10:00:10'))
                                               + pair('run-0002', 'T-0002', at('10:00:00'), at('10:00:10')), key='one')], listed)
        self.assertEqual([(r['id'], r['stage'], r['status'], r['n']) for r in found['rows']],
                         [('T-0001', 3, 'Complete', 1), ('T-0002', None, '', 1)])
        self.assertEqual([(s['stage'], s['n']) for s in found['stages']], [(3, 1)])


class Axis(unittest.TestCase):
    def axis(self, *runs):
        return model(''.join(pair('run-%04d' % n, 'T-0001', begin, end) for n, (begin, end) in enumerate(runs)))['axis']

    def test_span_and_strip_widths(self):
        axis = self.axis((at('10:00:00'), at('11:00:00')), (at('10:00:00', 7), at('13:00:00', 7)))
        self.assertEqual([(s['kind'], round(s['left'], 6), round(s['width'], 6)) for s in axis],
                         [('active', 0, 24.5), ('compressed', 24.5, 6), ('active', 30.5, 69.5)])
        self.assertEqual(axis[1]['gap'], 'idle')
        points = [plan_timeline.axis_position(axis, plan_timeline.parse_time(when))
                  for when in (at('10:00:00'), at('10:30:00'), at('11:00:00'), at('10:00:00', 7), at('11:30:00', 7), at('13:00:00', 7))]
        self.assertEqual([round(p, 6) for p in points], [0, 12.25, 24.5, 30.5, 65.25, 100])

    def test_instants_share_the_axis(self):
        axis = self.axis((at('10:00:00'), at('10:00:00')), (at('10:00:00', 7), at('10:00:00', 7)))
        self.assertEqual([(round(s['left'], 6), round(s['width'], 6)) for s in axis], [(0, 47), (47, 6), (53, 47)])
        self.assertEqual([plan_timeline.axis_position(axis, plan_timeline.parse_time(at('10:00:00', day))) for day in (5, 7)], [23.5, 76.5])

    def test_many_strips_leave_room_for_activity(self):
        axis = self.axis(*((at('10:00:00', 2 * n + 1), at('10:00:00' if n else '20:00:00', 2 * n + 1)) for n in range(11)))
        self.assertEqual({round(s['width'], 6) for s in axis if s['kind'] == 'compressed'}, {4})
        self.assertEqual([round(s['width'], 6) for s in axis if s['kind'] == 'active'], [40] + [2] * 10)

    def test_marks(self):
        cases = [
            ('two seconds', [(at('10:00:00'), at('10:00:02'))], 1, ['10:00'] * 3), ('an instant', [(at('10:00:00'), at('10:00:00'))], 1, ['10:00']),
            ('five minutes', [(at('10:00:30'), at('10:05:30'))], 60, ['10:01', '10:02', '10:03', '10:04', '10:05']),
            ('both ends on a mark', [(at('10:00:00'), at('10:07:00'))], 60, ['10:0%d' % n for n in range(8)]),
            ('the second span needs room', [(at('00:00:00'), at('06:00:00')), (at('00:00:00', 9), at('01:00:00', 9))], 3600,
             ['0%d:00' % n for n in range(7)] + ['01:00']),
        ]
        for name, runs, step, expected in cases:
            with self.subTest(case=name):
                ticks = plan_timeline.axis_ticks(self.axis(*runs))
                self.assertEqual((ticks['step'], [plan_timeline.utc_text(mark['ms'])[11:16] for mark in ticks['marks']]), (step, expected))


    def test_marks_of_short_sessions_far_apart(self):
        minutes = lambda n, day: ('2026-%02d-05T10:00:00Z' % day, '2026-%02d-05T10:0%d:00Z' % (day, n))
        ticks = plan_timeline.axis_ticks(self.axis(minutes(3, 1), minutes(3, 6)))
        self.assertEqual((ticks['step'], [plan_timeline.utc_text(mark['ms'])[5:16] for mark in ticks['marks']]),
                         (60, ['01-05 10:0%d' % n for n in range(4)] + ['06-05 10:0%d' % n for n in range(1, 4)]))

    def test_marks_that_no_round_step_gives(self):
        hours = lambda *spans: self.axis(*(tuple('2026-01-%02dT%02d:%02d:00Z' % (1 + h // 24, h % 24, h % 1 * 60) for h in span)
                                           for span in spans))
        few = hours((7, 16), (70, 76.5), (120.5, 128), (196, 200.5), (242.5, 251.5), (299.5, 310), (363, 369.5), (408.5, 417.5), (480.5, 488.5))
        ticks = plan_timeline.axis_ticks(few)
        finer = plan_timeline.step_marks(few, 28800000)
        self.assertEqual((len(finer), len(plan_timeline.step_marks(few, 43200000)), ticks['step']), (9, 3, 28800))
        self.assertEqual([finer.index(mark) for mark in ticks['marks']], [0, 1, 2, 3, 5, 6, 7, 8])
        four = hours((10, 16), (77, 81), (121, 124.5), (172.5, 178), (253, 263), (307, 312.5), (368.5, 377), (437, 443.5), (503.5, 515))
        self.assertEqual(plan_timeline.axis_ticks(four), dict(step=43200, marks=plan_timeline.step_marks(four, 43200000)))
        ages = self.axis(('1970-01-01T00:00:00Z', '2030-01-01T00:00:00Z'))
        ticks = plan_timeline.axis_ticks(ages)
        longest = 38707200
        slip = self.axis(('1026-12-25T10:00:00Z', '2026-12-25T11:00:00Z'))
        self.assertEqual((plan_timeline.axis_ticks(slip)['step'], len(plan_timeline.axis_ticks(slip)['marks'])), (longest, 8))
        self.assertEqual((ticks['step'], [mark['ms'] // (longest * 1000) for mark in ticks['marks']]), (longest, [0, 7, 14, 21, 27, 34, 41, 48]))

    def test_a_mark_after_a_strip_needs_eight_percent(self):
        for left, expected in ((18, [0, 1000, 2000]), (17.9, [0, 1000])):
            with self.subTest(left=left):
                axis = [dict(kind='active', start=0, end=1000, left=0, width=10), dict(kind='compressed', left=10, width=1),
                        dict(kind='active', start=2000, end=2999, left=left, width=5)]
                self.assertEqual([mark['ms'] for mark in plan_timeline.step_marks(axis, 1000)], expected)


class Costs(unittest.TestCase):
    def costs(self, *members):
        found = plan_timeline.timeline(list(members), [])
        return plan_timeline.costs(list(members), found['sessions'])

    def test_total_needs_every_run(self):
        usage = pair('run-0001', 'T-0001', at('10:00:00'), at('10:00:10')) + pair('run-0002', 'T-0001', at('11:00:00'), at('11:00:10'))
        both = record('run-0001', 0.1) + record('run-0002', 0.2)
        cases = [('all', both, '0.3', 2, True), ('one missing', record('run-0001', 0.1), '0.1', 1, False),
                 ('no basis', record('run-0001', 1, basis='') + record('run-0002', 2, basis=''), '3', 2, False),
                 ('newest wins', both + record('run-0001', 5, when=at('13:00:00')), '5.2', 2, True)]
        for name, telemetry, amount, n, total in cases:
            with self.subTest(case=name):
                group, = self.costs(member(usage, telemetry))['groups']
                self.assertEqual((group['amount'], group['n'], group['m'], group['total']), (amount, n, 2, total))

    def test_one_amount_per_record(self):
        usage = pair('run-0001', 'T-0001', at('10:00:00'), at('10:00:10'))
        cases = [
            ('cost and currency cost', dict(cost=1, currency='USD', cost_usd=2, cost_basis='billed'), [('1', False)]),
            ('cost and equivalent', dict(cost=1, currency='USD', api_equivalent_cost=2, cost_basis='api-equivalent'),
             [('1', True)]),
            ('currency cost and equivalent', dict(cost_usd=3, api_equivalent_cost=4, currency='USD', cost_basis='estimate'),
             [('3', True)]),
            ('billed and estimate', dict(cost=1, currency='USD', api_equivalent_cost=2, cost_basis='billed'),
             [('1', False), ('2', True)]),
        ]
        for name, metrics, expected in cases:
            with self.subTest(case=name):
                line = json.dumps(dict(scope='role', run_id='run-0001', metrics=metrics))
                found = self.costs(member(usage, line))
                self.assertEqual([(g['amount'], g['estimate']) for g in found['groups']], expected)

    def test_scopes_currencies_and_shared_sessions(self):
        first = member(pair('run-0001', 'T-0001', at('10:00:00'), at('10:00:10'), source='session-shared'),
                       record('session-shared', 2, 'session') + record('run-0001', 1) + 'broken\n'
                       + record('account-one', 9, 'account'), 'one')
        second = member(pair('run-0001', 'T-0001', at('10:00:00'), at('10:00:10'), source='session-shared'),
                        record('session-shared', 2, 'session') + record('run-0001', 3, currency='EUR'), 'two')
        found = self.costs(first, second)
        self.assertEqual([(g['scope'], g['currency'], g['amount'], g['n'], g['total']) for g in found['groups']],
                         [('role', 'EUR', '3', 1, False), ('role', 'USD', '1', 1, False), ('session', 'USD', '2', 2, True)])
        self.assertEqual(found['unreadable'], 1)

    def test_shapes_of_a_recorded_amount(self):
        line = dict(scope='role', run_id='run-0001')
        cases = [('zero', dict(cost=0, currency='USD', basis='billed'), [('0', 'USD', 'billed', True)]),
                 ('nested amount', dict(cost=dict(amount=2, currency='EUR', basis='billed'), currency='USD', cost_basis='other'),
                  [('2', 'EUR', 'billed', True)]),
                 ('nested value', dict(cost=dict(value=3), currency='USD', cost_basis='billed'), [('3', 'USD', 'billed', True)]),
                 ('small', dict(cost=0.0000001, currency=' USD ', cost_basis=' billed '), [('0.0000001', 'USD', 'billed', True)]),
                 ('negative', dict(cost=-1, currency='USD'), []), ('boolean', dict(cost=True, currency='USD'), []),
                 ('no currency', dict(cost=1), []), ('blank currency', dict(cost=1, currency=' '), []), ('not a record', 4, [])]
        for name, metrics, expected in cases:
            with self.subTest(case=name):
                found = self.costs(member(pair('run-0001', 'T-0001', at('10:00:00'), at('10:00:10')), json.dumps(dict(line, metrics=metrics))))
                self.assertEqual([(g['amount'], g['currency'], g['basis'], g['total']) for g in found['groups']], expected)

    def test_which_record_and_which_runs_count(self):
        usage = pair('run-0001', 'T-0001', at('10:00:00'), at('10:00:10'), source='session-one')
        two = (row('run-0001', 'start', 'T-0001', at('10:00:00')) + row('run-0001', 'finish', 'T-0001', at('10:00:10'), source='session-one')
               + row('run-0001', 'finish', 'T-0001', at('10:00:20'), source='session-two'))
        cases = [('first of a tie', usage, record('run-0001', 1) + record('run-0001', 2), '1', 1, True),
                 ('two collectors', usage, record('session-one', 1, 'session', collector='a') + record('session-one', 2, 'session', collector='b'), '3', 1, True),
                 ('unknown run', usage, record('run-0001', 1) + record('run-0008', 2) + record('run-0009', 2), '5', 1, False),
                 ('two finishes', two, record('session-one', 1, 'session') + record('session-two', 2, 'session'), '3', 1, True),
                 ('part of a name', usage, record('session', 1, 'session'), '1', 0, False),
                 ('no runs', '', record('run-0001', 1), '1', 0, False)]
        for name, rows, telemetry, amount, n, total in cases:
            with self.subTest(case=name):
                group, = self.costs(member(rows, telemetry))['groups']
                self.assertEqual((group['amount'], group['n'], group['total']), (amount, n, total))

    def test_missing_cost(self):
        found = self.costs(member(pair('run-0001', 'T-0001', at('10:00:00'), at('10:00:10')),
                                  json.dumps(dict(scope='role', run_id='run-0001', metrics=dict(input=4)))))
        self.assertEqual((found['groups'], found['runs']), ([], 1))
        self.assertEqual(plan_view.cost_figures(found, plan_view.UI['en']), [('Cost', 'No cost recorded.', '')])


class Blocker(unittest.TestCase):
    def test_longest_open_tail_first_on_tie(self):
        chain = [task('a:T-0001'), task('b:T-0001', deps=['a:T-0001']), task('a:T-0002', deps=['b:T-0001'])]
        self.assertEqual(plan_timeline.blocker(chain), dict(id='a:T-0001', count=2))
        tie = [task('T-0001'), task('T-0002'), task('T-0003', deps=['T-0001']), task('T-0004', deps=['T-0002'])]
        self.assertEqual(plan_timeline.blocker(tie), dict(id='T-0001', count=1))
        done = [task('T-0001'), task('T-0002', status='Complete', deps=['T-0001'])]
        self.assertIsNone(plan_timeline.blocker(done))


class Texts(unittest.TestCase):
    def test_public_text(self):
        cases = [('inside', '/work/repo/docs/a.md', 'docs/a.md'), ('outside', '/tmp/other/a.md', '[local]'),
                 ('beside the repository', '/work/other/a.md', '[local]'),
                 ('file address', 'file:///work/other/a.md', '[local]'),
                 ('home', '~/a.md', '[local]'), ('drive', 'C:\\work\\a.md', '[local]'),
                 ('spaced user', HOMES + '/Some Person/a.md', '[local]'),
                 ('angle brackets', '<%s/ana/out.log>' % HOMES, '<[local]>'),
                 ('closing tags', 'a </b> and </var> mark', 'a </b> and </var> mark'),
                 ('api route', 'Expose GET /api/orders', 'Expose GET /api/orders'),
                 ('command', 'Run /review now', 'Run /review now'),
                 ('relative', 'verification-records/a.out n/a', 'verification-records/a.out n/a'),
                 ('web', 'https://example.com/a/b', 'https://example.com/a/b')]
        for name, value, expected in cases:
            with self.subTest(case=name):
                self.assertEqual(plan_view.public_text(value, '/work/repo'), expected)

    def test_hidden_input_names_stay_distinct(self):
        names = [plan_view.public_key(name, '/work/repo') for name in ('/tmp/a.md', '/tmp/b.md', '/tmp/a.md', 'plan.md')]
        self.assertEqual((names[0] == names[2], names[0] == names[1], names[3]), (True, False, 'plan.md'))
        self.assertRegex(names[0], r'^\[local\] [0-9a-f]{8}$')

    def test_durations_and_plurals(self):
        ui = plan_view.UI['es']
        for value, expected in ((0, '0 s'), (0.4, '< 1 s'), (1, '1 s'), (1.5, '1 s'), (59.9, '59 s'), (60, '1 min'), (843, '14 min 3 s'),
                                (32940, '9 h 9 min'), (90061, '1 d 1 h')):
            with self.subTest(value=value):
                self.assertEqual(plan_view.duration_text(value, ui), expected)
        self.assertEqual(plan_view.counted(ui, 'mission_remaining', 1), '1 tarea registrada sigue abierta o incompleta.')
        self.assertEqual(plan_view.counted(ui, 'mission_remaining', 2), '2 tareas registradas siguen abiertas o incompletas.')

    def test_dates_in_the_view_language(self):
        ui = plan_view.UI['es']
        first = plan_timeline.parse_time('2026-12-21T14:29:00Z')
        last = plan_timeline.parse_time('2026-12-22T09:00:00Z')
        self.assertEqual(plan_view.moment_text(first, ui), '21 dic 2026, 14:29')
        self.assertEqual(plan_view.period_text(dict(first=first, last=last), ui), '21–22 dic 2026')


def broken(fragment):
    """The markup with one element per line, so a difference shows its place."""
    return re.sub(r'(?<!^)(<(?:li|tr|td|th|table|div|dl|ul|p|i)\b)', r'\n\1', fragment).split('\n')


class Output(unittest.TestCase):
    """The exact timeline of one small plan, as the page and the printed report show it."""

    @classmethod
    def setUpClass(cls):
        temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temporary.cleanup)
        cls.ws = Path(temporary.name).resolve() / 'docs' / 'plans' / 'demo'
        cls.ws.mkdir(parents=True)
        usage = (HEADER + pair('run-0001', 'T-0001', at('10:00:00'), at('11:00:00'), source='session-one')
                 + pair('run-0002', 'T-0001', at('10:30:00'), at('12:00:00'), 'coordinator')
                 + pair('run-0003', 'T-0002', at('10:00:00', 7), at('10:00:00', 7), 'reviewer')
                 + pair('run-0004', 'T-0002', at('13:00:00', 7), at('14:00:00', 7), 'reviewer')
                 + row('run-0005', 'start', 'T-0001', at('13:30:00', 7))
                 + row('run-0006', 'start', 'PLAN', 'n/a', '', '/tmp/a.log', 'seen').replace('model-a', '').replace('success', 'n/a')
                 + '\n| Role | Count |\n|---|---|\n| executor | 2 |\n')
        (cls.ws / 'resource-usage.md').write_text(usage, encoding='utf-8')
        estimate = dict(api_equivalent_cost=3, currency='USD', cost_basis='list')
        (cls.ws / 'usage.telemetry.jsonl').write_text(
            record('run-0001', 1.5) + record('session-one', 2, 'session', basis='')
            + json.dumps(dict(scope='role', run_id='run-0003', metrics=estimate)) + '\nbroken\n', encoding='utf-8')
        cls.tasks = [dict(task('T-0001'), title='First & only'), dict(task('T-0002', deps=['T-0001']), title='Second'),
                     dict(task('T-0003'), title='Idle /tmp/x')]
        cls.model = plan_view.build_timeline(cls.ws, None, cls.tasks, {'T-0001': 0, 'T-0002': 1, 'T-0003': 1})
        cls.page = plan_view.timeline_section(cls.model, plan_view.UI['en'])

    def rows(self):
        return re.findall(r'<li class="tl-row">.*?</details></li>', self.page, re.S)

    def test_around_the_rows(self):
        figure = '<div class="tl-figure"><dt>%s</dt><dd><b>%s</b>%s</dd></div>'
        expected = (
            '<section class="sec timeline" id="timeline"><header class="sec-head"><h2>Timeline</h2>'
            '<p class="sec-lede">Recorded sessions on a shared UTC axis. Open a row to see each session and its source.</p></header>'
            '<dl class="tl-figures">'
            + figure % ('Execution and review', '2 h', '<span>3 of 4 sessions with an interval · Partial observed time</span>')
            + figure % ('All roles', '3 h', '<span>4 of 6 sessions with an interval · Partial observed time</span>')
            + figure % ('Period', '5–7 Jan 2026', '') + figure % ('Sessions', '6', '') + '</dl>'
            '<p class="tl-empty">1 table without Run ID is not in the timeline.</p>'
            '<p class="tl-waits">Activity not determinable: 2 d 1 h (caused by 1 session)</p>'
            '<ul class="legend tl-legend"><li><i class="tl-key tl-exec" aria-hidden="true"></i>Execution</li>'
            '<li><i class="tl-key tl-review" aria-hidden="true"></i>Review</li>'
            '<li><i class="tl-key tl-other" aria-hidden="true"></i>Coordination and other roles</li></ul>'
            '<div class="tl-compressed"><p>Compressed on the axis</p>'
            '<ul><li>5 Jan 2026, 12:00 – 7 Jan 2026, 10:00 UTC · 1 d 22 h · Activity not determinable</li></ul></div>'
            '<div class="tl-axis" aria-hidden="true"><span>UTC</span><div>'
            '<span class="tl-date tl-newday" style="left:8.000%">5 Jan 10:30</span><span class="tl-date" style="left:20.000%">11:15</span>'
            '<span class="tl-date" style="left:32.000%">12:00</span><span class="tl-date tl-newday" style="left:45.750%">7 Jan 10:30</span>'
            '<span class="tl-date" style="left:57.375%">11:15</span><span class="tl-date" style="left:69.000%">12:00</span>'
            '<span class="tl-date" style="left:80.625%">12:45</span><span class="tl-date tl-last" style="left:92.250%">13:30</span>'
            '<span class="tl-date tl-cut" style="left:32.000%;width:6.000%"></span></div></div>'
            '<ol class="tl-rows">ROWS</ol>'
            '<div class="tl-stages"><h3>Waiting by stage</h3><table class="tl-table"><thead><tr><th scope="col">Stage</th>'
            '<th scope="col">No recorded activity</th><th scope="col">Activity not determinable</th></tr></thead><tbody>'
            '<tr><td data-label="Stage"><div>Stage 1<br><small>2 of 3 with an interval</small></div></td>'
            '<td data-label="No recorded activity"><div>0 s</div></td><td data-label="Activity not determinable"><div>0 s</div></td></tr>'
            '<tr><td data-label="Stage"><div>Stage 2<br><small>2 of 2 with an interval</small></div></td>'
            '<td data-label="No recorded activity"><div>3 h</div></td><td data-label="Activity not determinable"><div>0 s</div></td></tr>'
            '</tbody></table></div><dl class="tl-figures tl-facts">'
            + figure % ('Role cost', '1.5 USD', '<span>observed sum, 1 of 6 runs; not a total · basis: billed</span>')
            + figure % ('Role cost · API-equivalent estimate', '3 USD', '<span>observed sum, 1 of 6 runs; not a total · basis: list</span>')
            + figure % ('Session cost', '2 USD', '<span>observed sum, 1 of 6 runs; not a total · basis not declared</span>')
            + figure % ('Dependency holding delivery', 'T-0001 · First &amp; only', '<span>1 open task depends on it</span>')
            + '</dl><p class="tl-empty" role="note">1 unreadable telemetry line was skipped.</p></section>')
        self.assertEqual(broken(self.page.replace(''.join(self.rows()), 'ROWS')), broken(expected))

    def test_the_name_and_bars_of_each_row(self):
        grid = [('8.000', 1), ('20.000', 0), ('32.000', 0), ('45.750', 1), ('57.375', 0), ('69.000', 0), ('80.625', 0), ('92.250', 0)]
        common = ''.join('<i class="tl-grid%s" style="left:%s%%"></i>' % (' tl-newday' if day else '', left) for left, day in grid)
        common += '<i class="tl-cut" style="left:32.000%;width:6.000%"></i>'
        bar = '<i class="tl-bar tl-%s" style="left:min(%s%%,calc(100%% - 4px));width:%s%%"></i>'
        expected = [
            ('<b>T-0001</b> <span>First &amp; only</span><small>Execution and review: 1 h (partial time, 1 of 2 with an interval) · '
             'All roles: 2 h (partial time, 2 of 3 with an interval) · 3 sessions</small>',
             bar % ('other', '8.000', '24.000') + bar % ('exec', '0.000', '16.000')),
            ('<b>T-0002</b> <span>Second</span><small>Execution and review: 1 h · 2 sessions</small>',
             bar % ('review tl-zero', '38.000', '0.000') + bar % ('review', '84.500', '15.500')),
            ('<b>T-0003</b> <span>Idle [local]</span><small>No recorded sessions</small>', ''),
            ('<span>Coordination and other</span><small>Execution and review: No duration · '
             'All roles: No duration (partial time, 0 of 1 with an interval) · 1 session</small>', '')]
        for shown, (name, bars) in zip(self.rows(), expected):
            with self.subTest(row=plain(name)):
                self.assertEqual(broken(shown.split('</summary>')[0]), broken(
                    '<li class="tl-row"><details><summary><span class="tl-name">%s</span>'
                    '<span class="tl-track" aria-hidden="true">%s%s</span>' % (name, common, bars)))
        self.assertEqual(len(self.rows()), len(expected))

    def test_the_sessions_of_each_row(self):
        names = ['Who', 'Type', 'Model', 'Start (UTC)', 'End (UTC)', 'Duration', 'Result', 'Source']

        def table(caption, *rows):
            return '<table class="tl-table"><caption>%s</caption><thead><tr>%s</tr></thead><tbody>%s</tbody></table>' % (
                caption, ''.join('<th scope="col">%s</th>' % name for name in names),
                ''.join('<tr>%s</tr>' % ''.join('<td data-label="%s"><div>%s</div></td>' % found for found in zip(names, cells)) for cells in rows))

        def source(run, begin, end='', day=5, text=''):
            return '%s<small>Run ID run-%s · 2026-01-%02dT%s:00Z%s</small>' % (
                text, run, day, begin, ' – 2026-01-%02dT%s:00Z' % (day, end) if end else '')

        note = '<p class="tl-waits">%s</p>'
        both = 'Coordination and other roles'
        expected = [
            note % 'Period: 5–7 Jan 2026'
            + table('5 Jan 2026 · 2 sessions',
                    ('executor', 'Execution', 'model-a', '10:00', '11:00', '1 h', 'succeeded', source('0001', '10:00', '11:00', text='session-one')),
                    ('coordinator', both, 'model-a', '10:30', '12:00', '1 h 30 min', 'succeeded', source('0002', '10:30', '12:00')))
            + table('7 Jan 2026 · 1 session',
                    ('executor', 'Execution', 'model-a', '13:30', '—', 'no finish recorded', 'succeeded', source('0005', '13:30', day=7))),
            note % 'Period: 7 Jan 2026' + note % 'No recorded activity: 3 h'
            + table('7 Jan 2026 · 2 sessions',
                    ('reviewer', 'Review', 'model-a', '10:00', '10:00', '0 s', 'succeeded', source('0003', '10:00', '10:00', 7)),
                    ('reviewer', 'Review', 'model-a', '13:00', '14:00', '1 h', 'succeeded', source('0004', '13:00', '14:00', 7))),
            note % 'No recorded sessions',
            note % 'Period: no valid time'
            + table('no valid time · 1 session', ('Unknown<small>PLAN</small>', both, '—', '—', '—', 'no finish recorded', '—',
                                                  '[local] · seen<small>Run ID run-0006 · n/a</small>'))]
        for at_row, (shown, body) in enumerate(zip(self.rows(), expected)):
            with self.subTest(row=at_row):
                self.assertEqual(broken(shown.split('</summary>')[1]), broken('<div class="tl-body">%s</div></details></li>' % body))

    def test_the_printed_report(self):
        cells = [('T-0001 · First &amp; only', '5 Jan 2026, 10:00 UTC', '7 Jan 2026, 13:30 UTC', '1 h', '2 h', '3 · 2 of 3 with an interval'),
                 ('T-0002 · Second', '7 Jan 2026, 10:00 UTC', '7 Jan 2026, 14:00 UTC', '1 h', '1 h', '2'),
                 ('T-0003 · Idle [local]', '—', '—', '—', '—', '0'),
                 ('Coordination and other', '—', '—', 'No duration', 'No duration', '1 · 0 of 1 with an interval')]
        facts = ['Role cost · 1.5 USD · observed sum, 1 of 6 runs; not a total · basis: billed',
                 'Role cost · API-equivalent estimate · 3 USD · observed sum, 1 of 6 runs; not a total · basis: list',
                 'Session cost · 2 USD · observed sum, 1 of 6 runs; not a total · basis not declared',
                 'Dependency holding delivery · T-0001 · First &amp; only · 1 open task depends on it',
                 '1 unreadable telemetry line was skipped.']
        expected = (
            '<section class="report-section"><h2>Timeline</h2><p>Execution and review: 2 h · 3 of 4 sessions with an interval · '
            'Partial observed time · All roles: 3 h · 4 of 6 sessions with an interval · Partial observed time</p><table><thead><tr>%s</tr>'
            '</thead><tbody>%s</tbody></table><ul>%s</ul></section>') % (
            ''.join('<th scope="col">%s</th>' % name for name in ('Task', 'First event', 'Last event', 'Execution and review', 'All roles', 'Sessions')),
            ''.join('<tr>%s</tr>' % ''.join('<td>%s</td>' % cell for cell in line) for line in cells),
            ''.join('<li>%s</li>' % fact for fact in facts))
        self.assertEqual(broken(plan_view.timeline_report(self.model, plan_view.UI['en'])), broken(expected))

    def test_only_a_long_report_counts_the_rows_without_sessions(self):
        for total, rows, omitted in ((15, 16, []), (16, 3, ['14 tasks without recorded sessions'])):
            with self.subTest(tasks=total):
                listed = [dict(task('T-%04d' % (n + 1)), title='Title') for n in range(total)]
                shown = plan_view.timeline_report(plan_view.build_timeline(self.ws, None, listed, None), plan_view.UI['en'])
                self.assertEqual((shown.count('<tr><td>'), re.findall('<li>([^<]*without recorded sessions)</li>', shown)), (rows, omitted))

    def test_a_plan_without_sessions(self):
        (self.ws.parent / 'empty').mkdir()
        model = plan_view.build_timeline(self.ws.parent / 'empty', None, [], None)
        ui = plan_view.UI['en']
        self.assertEqual(plan_view.timeline_section(model, ui).split('</dl>', 1)[1],
                         '<p class="tl-empty">%s</p><ol class="tl-rows"></ol><dl class="tl-figures tl-facts">%s%s</dl></section>' % (
                             ui['tl_no_chart'], plan_view.figure_html('Cost', 'No cost recorded.'),
                             plan_view.figure_html(ui['tl_blocker'], ui['tl_no_blocker'])))
        self.assertNotIn('<table>', plan_view.timeline_report(model, ui))

    def test_axis_labels_follow_the_step(self):
        cases = [('seconds', at('10:00:00'), at('10:00:04'), ['5 Jan 10:00:00', '10:00:01', '10:00:02', '10:00:03', '10:00:04']),
                 ('one minute', at('10:00:00'), at('10:04:00'), ['5 Jan 10:00', '10:01', '10:02', '10:03', '10:04']),
                 ('midnight', at('18:00:00'), at('12:00:00', 6), ['5 Jan 18:00', '21:00', '6 Jan', '03:00', '06:00', '09:00', '12:00']),
                 ('days', at('00:00:00'), at('00:00:00', 9), ['5 Jan', '6 Jan', '7 Jan', '8 Jan', '9 Jan'])]
        for name, begin, end, labels in cases:
            with self.subTest(case=name):
                axis = model(pair('run-0001', 'T-0001', begin, end))['axis']
                self.assertEqual([label for _, label, _ in plan_view.tick_marks(axis, plan_view.UI['en'])], labels)

    def test_the_last_label_ends_at_its_mark(self):
        axis = [dict(kind='active', start=0, end=10000, left=0.0, width=100.0)]
        self.assertEqual(re.findall(r'tl-last" style="left:([0-9.]+)', plan_view.axis_html(axis, plan_view.UI['en'])), ['100.000'])

    def test_periods(self):
        ui = plan_view.UI['en']
        cases = [('one month', '2026-01-05', '2026-01-07', '5–7 Jan 2026'), ('one year', '2026-01-05', '2026-02-07', '5 Jan – 7 Feb 2026'),
                 ('two years', '2025-12-31', '2026-01-01', '31 Dec 2025 – 1 Jan 2026'), ('one day', '2026-01-05', '2026-01-05', '5 Jan 2026'),
                 ('same month of another year', '2025-01-05', '2026-01-07', '5 Jan 2025 – 7 Jan 2026')]
        for name, first, last, expected in cases:
            with self.subTest(case=name):
                found = dict(first=plan_timeline.parse_time(first + ' 10:00:00Z'), last=plan_timeline.parse_time(last + ' 10:00:00Z'))
                self.assertEqual(plan_view.period_text(found, ui), expected)


class Page(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        (self.root / '.git').mkdir()
        self.ws = self.root / 'docs' / 'plans' / 'demo'
        (self.ws / 'briefs').mkdir(parents=True)
        (self.ws / 'view').mkdir()
        self.write('view/summary.json', '{}')
        self.write('view/export-summary.json', '{}')
        self.write('plan.md', '# Demo — Synthetic plan\n\nThe goal of this plan is to show the work that is recorded for the team.\n')
        board = '# Board\n\n| Task | What | Brief | Depends on | Status | Verification |\n|---|---|---|---|---|---|\n'
        for ident, needs in (('T-0001', '-'), ('T-0002', 'T-0001')):
            board += '| %s | Synthetic %s | briefs/%s.md | %s | Ready to run | n/a |\n' % (ident, ident, ident, needs)
            self.write('briefs/%s.md' % ident, '# %s\n' % ident)
        self.write('task-board.md', board)
        self.write('resource-usage.md', HEADER + pair('run-0001', 'T-0001', at('10:00:00'), at('10:01:30'), source=HOMES + '/someone/trace.log')
                   + row('run-0002', 'start', 'T-0002', at('11:00:00')))
        self.write('usage.telemetry.jsonl', record('run-0001', 1.25))

    def write(self, name, text):
        (self.ws / name).write_text(text, encoding='utf-8')

    def run_view(self, *flags):
        return subprocess.run([sys.executable, '-B', str(SCRIPTS / 'plan_view.py'), '--template', str(TEMPLATE), *flags,
                               str(self.ws), str(self.root / 'view.html')], capture_output=True, text=True)

    def test_page_reads_as_the_records(self):
        done = self.run_view()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        page = (self.root / 'view.html').read_text(encoding='utf-8')
        section = re.search(r'<section class="sec timeline" id="timeline">.*?</section>', page, re.S).group(0)
        text = plain(section)
        for expected in ('Execution and review 1 min 30 s', '1 of 2 sessions with an interval', 'Partial observed time',
                         'no finish recorded', 'observed sum, 1 of 2 runs; not a total', '1.25 USD',
                         '1 open task depends on it', '[local]', '5 Jan 2026'):
            with self.subTest(expected=expected):
                self.assertIn(expected, text)
        self.assertNotIn('All roles 1', text)
        self.assertNotIn(HOMES + '/someone', page)
        self.assertIn('<th scope="col">Who</th>', section)
        self.assertIn('<th scope="col">Stage</th>', section)
        self.assertIn('href="#timeline"', page)
        self.assertLess(page.index('id="snapshot"'), page.index('id="timeline"'))
        self.assertLess(page.index('id="timeline"'), page.index('id="graph"'))
        self.assertEqual(page.count('<th scope="col">First event</th>'), 2)

    def test_check_follows_the_telemetry_in_use(self):
        self.assertEqual(self.run_view().returncode, 0)
        self.assertEqual(self.run_view('--check').returncode, 0)
        preferred = self.ws / 'resource-usage.telemetry.jsonl'
        for name, change in (('changed', lambda: self.write('usage.telemetry.jsonl', record('run-0001', 2))),
                             ('appears', lambda: preferred.write_text(record('run-0001', 3), encoding='utf-8')),
                             ('disappears', preferred.unlink)):
            with self.subTest(case=name):
                change()
                self.assertNotEqual(self.run_view('--check').returncode, 0)
                self.assertEqual(self.run_view().returncode, 0)


if __name__ == '__main__':
    unittest.main()
