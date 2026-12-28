"""Session binding: one file per session, resolved against the checkout, board row and brief.

Unbound planning resolves `unbound` and creates nothing. A binding records checkout identity, task,
role and brief digest from the tool clock, and the store ignores itself. Two sessions on one task
and role conflict (exit 5), different roles coexist, and 50 simultaneous binds give exactly one
winner each. A changed brief, a closed task, an expired TTL and a moved file are `stale`; an
unreadable, linked or missing observation is `unknown`, never `bound` or `unbound`. Refusals write
nothing, and links are never followed.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
SCRIPT = ROOT / 'skills/tackle/scripts/binding.py'

HEADER = ('Schema: workspace/5\n\n| Task | What | Brief | Depends on | Status | Verification |\n'
          '|---|---|---|---|---|---|\n')
ROW = '| %s | Work %s | `tasks/%s.md` | none | %s | pending |\n'
KEYS = ('schema', 'session', 'checkout', 'checkout_id', 'workspace', 'task', 'role', 'brief', 'brief_sha256',
        'bound_at', 'expires_at', 'ttl_seconds')


def tid(n):
    return 'T-%02d' % n


def run(*args, cwd=None):
    done = subprocess.run([sys.executable, '-I', '-B', str(SCRIPT), *map(str, args)], capture_output=True,
                          text=True, timeout=60, cwd=cwd)
    try:
        data = json.loads(done.stdout) if done.stdout.strip() else None
    except ValueError:
        data = 'not-json'
    return done.returncode, data, done.stderr


class Base(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='binding-test-')
        self.addCleanup(temp.cleanup)
        self.root = Path(os.path.realpath(temp.name))
        self.checkout = self.root / 'checkout'
        self.checkout.mkdir()
        self.workspace = self.root / 'main/docs/plans/demo'
        (self.workspace / 'tasks').mkdir(parents=True)
        self.statuses = {tid(1): 'In progress', tid(2): 'In progress', tid(3): 'Ready to run',
                         tid(4): 'In progress', tid(5): 'Complete'}
        for task in self.statuses:
            (self.workspace / 'tasks' / (task + '.md')).write_text('# %s\n\nBrief body.\n' % task, encoding='utf-8')
        self.write_board()

    def write_board(self, extra=''):
        rows = ''.join(ROW % (t, t, t, s) for t, s in self.statuses.items())
        (self.workspace / 'task-board.md').write_text(HEADER + rows + extra, encoding='utf-8')

    def bind(self, session, task, role='executor', ttl=3600, checkout=None, workspace=None):
        return run('bind', '--checkout', checkout or self.checkout, '--session', session, '--workspace',
                   workspace or self.workspace, '--task', task, '--role', role, '--ttl-seconds', ttl)

    def resolve(self, session, checkout=None):
        return run('resolve', '--checkout', checkout or self.checkout, '--session', session)

    def file(self, session):
        return self.checkout / '.tackle/bindings' / (session + '.json')

    def state(self, result, code, state, reason=None):
        got, data, err = result
        self.assertEqual(got, code, (data, err[-200:]))
        self.assertIsInstance(data, dict)
        self.assertEqual(set(data), {'state', 'reason', 'binding'})
        self.assertEqual((data['state'], data['reason']), (state, reason))
        if state == 'unbound':
            self.assertIsNone(data['binding'])
        return data

    def refused(self, result, code, error):
        self.assertEqual(result[:2], (code, {'error': error}))

    def board_with(self, rows):
        (self.workspace / 'task-board.md').write_text(HEADER + rows, encoding='utf-8')

    def rewrite(self, session, **changes):
        record = json.loads(self.file(session).read_text())
        record.update(changes)
        self.file(session).write_text(json.dumps(record), encoding='utf-8')


class Contract(Base):
    def test_unbound_planning(self):
        self.assertEqual(self.resolve('plan-1'), (0, {'state': 'unbound', 'reason': None, 'binding': None}, ''))
        self.assertEqual(run('list', '--checkout', self.checkout), (0, [], ''))
        self.assertFalse((self.checkout / '.tackle').exists())
        self.assertEqual(run('release', '--checkout', self.checkout, '--session', 'plan-1')[:2],
                         (0, {'released': False, 'session': 'plan-1'}))
        self.assertFalse((self.checkout / '.tackle').exists())

    def test_bind_fields(self):
        before = time.time()
        data = self.state(self.bind('exec-1', tid(1)), 0, 'bound')
        after = time.time()
        b = data['binding']
        st = os.stat(self.checkout)
        brief = self.workspace / ('tasks/%s.md' % tid(1))
        want = {'schema': 'tackle-binding/1', 'session': 'exec-1', 'task': tid(1), 'role': 'executor',
                'workspace': str(self.workspace), 'checkout': str(self.checkout),
                'checkout_id': '%d:%d' % (st.st_dev, st.st_ino), 'brief': 'tasks/%s.md' % tid(1),
                'brief_sha256': hashlib.sha256(brief.read_bytes()).hexdigest(), 'ttl_seconds': 3600}
        self.assertEqual(set(b), set(KEYS))
        for key, value in want.items():
            self.assertEqual(b.get(key), value, key)
        stamp = lambda s: datetime.strptime(s, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)
        bound, expires = stamp(b['bound_at']), stamp(b['expires_at'])
        self.assertTrue(int(before) - 1 <= bound.timestamp() <= after + 1)
        self.assertEqual((expires - bound).total_seconds(), 3600)
        self.assertEqual(json.loads(self.file('exec-1').read_text()), b)
        ignore = self.checkout / '.tackle/bindings/.gitignore'
        self.assertTrue(ignore.is_file() and not ignore.is_symlink())
        self.assertEqual(ignore.read_text().splitlines(), ['*'])
        self.assertEqual(self.state(self.resolve('exec-1'), 0, 'bound')['binding'], b)
        self.assertEqual(sorted(os.listdir(self.checkout / '.tackle/bindings')), ['.gitignore', 'exec-1.json'])

    def test_output_is_one_sorted_json_line_and_stored_verbatim(self):
        args = ['bind', '--checkout', self.checkout, '--session', 'exec-1', '--workspace', self.workspace,
                '--task', tid(1), '--role', 'executor', '--ttl-seconds', '60']
        for command in (args, ['resolve', '--checkout', self.checkout, '--session', 'exec-1'],
                        ['list', '--checkout', self.checkout]):
            done = subprocess.run([sys.executable, '-I', '-B', str(SCRIPT), *map(str, command)],
                                  capture_output=True, text=True)
            self.assertEqual(done.stdout, json.dumps(json.loads(done.stdout), sort_keys=True) + '\n')
            if command is args:
                self.assertEqual(self.file('exec-1').read_text(),
                                 json.dumps(json.loads(done.stdout)['binding'], sort_keys=True) + '\n')

    def test_modes(self):
        mask = os.umask(0)
        os.umask(mask)
        self.state(self.bind('exec-1', tid(1)), 0, 'bound')
        for path, mode in ((self.checkout / '.tackle', 0o777), (self.checkout / '.tackle/bindings', 0o777),
                           (self.file('exec-1'), 0o644), (self.checkout / '.tackle/bindings/.gitignore', 0o644)):
            self.assertEqual(os.stat(path).st_mode & 0o777, mode & ~mask, path.name)

    def test_crashed_gitignore_is_rewritten(self):
        for index, content in enumerate((b'', b'*.tmp\n', b'\xff*\n', b'*\n*\n')):
            crashed = self.root / ('crashed-%d' % index)
            (crashed / '.tackle/bindings').mkdir(parents=True)
            ignore = crashed / '.tackle/bindings/.gitignore'
            ignore.write_bytes(content)
            self.state(self.bind('exec-c', tid(2), checkout=crashed), 0, 'bound')
            self.assertEqual(ignore.read_text().splitlines(), ['*'])

    def test_a_correct_gitignore_is_left_alone(self):
        self.state(self.bind('exec-1', tid(1)), 0, 'bound')
        ignore = self.checkout / '.tackle/bindings/.gitignore'
        before = os.stat(ignore)
        self.state(self.bind('exec-2', tid(2)), 0, 'bound')
        after = os.stat(ignore)
        self.assertEqual((before.st_ino, before.st_mtime_ns), (after.st_ino, after.st_mtime_ns))

    def test_linked_gitignore_is_replaced_not_followed(self):
        (self.checkout / '.tackle/bindings').mkdir(parents=True)
        outside = self.root / 'outside-ignore'
        outside.write_text('keep\n', encoding='utf-8')
        (self.checkout / '.tackle/bindings/.gitignore').symlink_to(outside)
        self.state(self.bind('exec-1', tid(1)), 0, 'bound')
        ignore = self.checkout / '.tackle/bindings/.gitignore'
        self.assertFalse(ignore.is_symlink())
        self.assertEqual((ignore.read_text(), outside.read_text()), ('*\n', 'keep\n'))

    def test_two_sessions(self):
        self.state(self.bind('exec-1', tid(1)), 0, 'bound')
        self.state(self.bind('exec-2', tid(2)), 0, 'bound')
        self.state(self.resolve('exec-1'), 0, 'bound')
        self.state(self.resolve('exec-2'), 0, 'bound')
        code, data, _ = self.bind('exec-3', tid(1))
        self.assertEqual((code, data), (5, {'error': 'conflict', 'holder': 'exec-1'}))
        self.assertFalse(self.file('exec-3').exists())
        self.state(self.bind('coord-1', tid(1), role='coordinator'), 0, 'bound')
        code, listed, _ = run('list', '--checkout', self.checkout)
        got = sorted((x['session'], x['state'], x['task']) for x in listed)
        self.assertEqual((code, got), (0, [('coord-1', 'bound', tid(1)), ('exec-1', 'bound', tid(1)),
                                           ('exec-2', 'bound', tid(2))]))

    def other_plan(self):
        """A second plan of the same repository, with its own brief for the first task."""
        other = self.workspace.parent / 'other'
        (other / 'tasks').mkdir(parents=True)
        (other / 'tasks' / (tid(1) + '.md')).write_text('# Other plan\n', encoding='utf-8')
        (other / 'task-board.md').write_text(HEADER + ROW % (tid(1), tid(1), tid(1), 'In progress'), encoding='utf-8')
        return other

    def test_two_plans_with_the_same_task_id_do_not_block_each_other(self):
        self.state(self.bind('exec-1', tid(1)), 0, 'bound')
        self.state(self.bind('exec-2', tid(1), workspace=self.other_plan()), 0, 'bound')
        self.state(self.resolve('exec-1'), 0, 'bound')
        self.state(self.resolve('exec-2'), 0, 'bound')

    def test_the_same_plan_through_a_link_conflicts(self):
        link = self.root / 'linked-plan'
        link.symlink_to(self.workspace)
        for first, second, task in ((self.workspace, link, tid(1)), (link, self.workspace, tid(2))):
            holder = 'first-' + task
            self.state(self.bind(holder, task, workspace=first), 0, 'bound')
            self.assertEqual(self.bind('second-' + task, task, workspace=second)[:2],
                             (5, {'error': 'conflict', 'holder': holder}))

    def test_an_expired_claim_never_blocks(self):
        self.state(self.bind('exec-1', tid(1), ttl=60), 0, 'bound')
        self.rewrite('exec-1', bound_at='2020-01-01T00:00:00Z', expires_at='2020-01-01T00:01:00Z')
        self.state(self.bind('exec-2', tid(1)), 0, 'bound')
        self.state(self.resolve('exec-1'), 3, 'stale', 'expired')

    def test_brief_changed(self):
        self.state(self.bind('exec-1', tid(1)), 0, 'bound')
        self.state(self.bind('exec-2', tid(2)), 0, 'bound')
        with open(self.workspace / ('tasks/%s.md' % tid(1)), 'a', encoding='utf-8') as handle:
            handle.write('Edited.\n')
        self.state(self.resolve('exec-1'), 3, 'stale', 'brief-changed')
        self.state(self.resolve('exec-2'), 0, 'bound')
        self.state(self.bind('exec-9', tid(1)), 0, 'bound')

    def test_brief_cell_changed(self):
        self.state(self.bind('exec-1', tid(1)), 0, 'bound')
        board = self.workspace / 'task-board.md'
        board.write_text(board.read_text().replace('tasks/%s.md' % tid(1), 'tasks/%s.md' % tid(2), 1),
                         encoding='utf-8')
        self.state(self.resolve('exec-1'), 3, 'stale', 'brief-changed')

    def test_task_closed(self):
        for status in ('Complete', 'Skipped', 'Unverifiable'):
            self.statuses[tid(2)] = 'In progress'
            self.write_board()
            self.state(self.bind('exec-2', tid(2)), 0, 'bound')
            self.statuses[tid(2)] = status
            self.write_board()
            self.state(self.resolve('exec-2'), 3, 'stale', 'task-closed')
        self.statuses[tid(2)] = 'Waiting on owner'
        self.write_board()
        self.state(self.bind('exec-2', tid(2)), 0, 'bound')
        self.state(self.resolve('exec-2'), 0, 'bound')

    def test_expiry_holds_from_the_expiry_second(self):
        data = self.state(self.bind('exec-1', tid(1), ttl=1), 0, 'bound')
        expires = datetime.strptime(data['binding']['expires_at'], '%Y-%m-%dT%H:%M:%SZ').replace(
            tzinfo=timezone.utc).timestamp()
        while int(time.time()) < expires:
            time.sleep(0.005)
        self.state(self.resolve('exec-1'), 3, 'stale', 'expired')
        time.sleep(1.2)
        self.state(self.resolve('exec-1'), 3, 'stale', 'expired')

    def test_board_columns_may_come_in_any_order(self):
        (self.workspace / 'task-board.md').write_text(
            '| Status | Task | Brief |\n|---|---|---|\n| In progress | %s | tasks/%s.md |\n'
            '| Complete | %s | tasks/%s.md |\n' % (tid(1), tid(1), tid(2), tid(2)), encoding='utf-8')
        self.state(self.bind('exec-1', tid(1)), 0, 'bound')
        self.refused(self.bind('exec-2', tid(2)), 6, 'task-closed')
        (self.workspace / 'task-board.md').write_text(
            '| Task | Brief | Status |\n|---|---|---|\n| %s | tasks/%s.md | Complete |\n' % (tid(1), tid(1)),
            encoding='utf-8')
        self.state(self.resolve('exec-1'), 3, 'stale', 'task-closed')

    def test_checkout_changed(self):
        self.state(self.bind('exec-1', tid(1)), 0, 'bound')
        other = self.root / 'other-checkout'
        (other / '.tackle/bindings').mkdir(parents=True)
        shutil.copy2(self.file('exec-1'), other / '.tackle/bindings/exec-1.json')
        self.state(self.resolve('exec-1', checkout=other), 3, 'stale', 'checkout-changed')
        self.state(self.resolve('exec-1'), 0, 'bound')

    def test_checkout_path_or_identity_alone_makes_it_stale(self):
        self.state(self.bind('exec-1', tid(1)), 0, 'bound')
        good = json.loads(self.file('exec-1').read_text())
        self.rewrite('exec-1', checkout_id='0:0')
        self.state(self.resolve('exec-1'), 3, 'stale', 'checkout-changed')
        self.rewrite('exec-1', checkout_id=good['checkout_id'], checkout=str(self.root))
        self.state(self.resolve('exec-1'), 3, 'stale', 'checkout-changed')
        self.rewrite('exec-1', checkout=good['checkout'])
        self.state(self.resolve('exec-1'), 0, 'bound')

    def test_unknown(self):
        self.state(self.bind('exec-1', tid(1)), 0, 'bound')
        self.file('exec-1').write_text('{not json', encoding='utf-8')
        self.state(self.resolve('exec-1'), 4, 'unknown', 'invalid-binding')
        self.state(self.bind('exec-1', tid(1)), 0, 'bound')
        board = self.workspace / 'task-board.md'
        text = board.read_text()
        board.unlink()
        self.state(self.resolve('exec-1'), 4, 'unknown', 'board-unreadable')
        (self.root / 'outside-board.md').write_text(text, encoding='utf-8')
        board.symlink_to(self.root / 'outside-board.md')
        self.state(self.resolve('exec-1'), 4, 'unknown', 'linked-input')
        board.unlink()
        board.write_bytes(b'\xff\xfe' + text.encode())
        self.state(self.resolve('exec-1'), 4, 'unknown', 'board-unreadable')
        board.unlink()
        board.mkdir()
        self.state(self.resolve('exec-1'), 4, 'unknown', 'board-unreadable')
        board.rmdir()
        del self.statuses[tid(1)]
        self.write_board()
        self.state(self.resolve('exec-1'), 4, 'unknown', 'task-missing')

    def test_missing_workspace_is_board_unreadable(self):
        self.state(self.bind('exec-1', tid(1)), 0, 'bound')
        shutil.rmtree(self.workspace)
        self.state(self.resolve('exec-1'), 4, 'unknown', 'board-unreadable')
        fresh = self.root / 'fresh'
        fresh.mkdir()
        self.refused(self.bind('exec-2', tid(1), workspace=self.workspace, checkout=fresh), 6, 'board-unreadable')
        self.assertFalse((fresh / '.tackle').exists())

    def test_invalid_records(self):
        self.state(self.bind('exec-1', tid(1), ttl=1), 0, 'bound')
        good = json.loads(self.file('exec-1').read_text())
        cases = {'list': [], 'schema': dict(good, schema='x'), 'session': dict(good, session='exec-2'),
                 'ttl-bool': dict(good, ttl_seconds=True), 'ttl-str': dict(good, ttl_seconds='1'),
                 'ttl-mismatch': dict(good, ttl_seconds=2), 'brief-up': dict(good, brief='tasks/../x.md'),
                 'brief-other': dict(good, brief='other/x.md'), 'bound-bad': dict(good, bound_at='yesterday'),
                 'expires-bad': dict(good, expires_at='2026-13-45T00:00:00Z'),
                 'expires-short': dict(good, expires_at='2099-1-1T0:0:0Z'),
                 'workspace-relative': dict(good, workspace='main/docs')}
        for key in KEYS:
            cases['missing-' + key] = {k: v for k, v in good.items() if k != key}
            if key != 'ttl_seconds':
                cases['number-' + key] = dict(good, **{key: 5})
        for name, record in cases.items():
            self.file('exec-1').write_text(json.dumps(record), encoding='utf-8')
            self.state(self.resolve('exec-1'), 4, 'unknown', 'invalid-binding')
        for raw in (b'', b'\xff\xfe', b'"text"'):
            self.file('exec-1').write_bytes(raw)
            self.state(self.resolve('exec-1'), 4, 'unknown', 'invalid-binding')

    def test_unusable_binding_files(self):
        self.state(self.bind('exec-1', tid(1)), 0, 'bound')
        text = self.file('exec-1').read_text()
        self.file('exec-1').unlink()
        self.file('exec-1').mkdir()
        self.state(self.resolve('exec-1'), 4, 'unknown', 'invalid-binding')
        self.file('exec-1').rmdir()
        (self.root / 'outside-binding.json').write_text(text, encoding='utf-8')
        self.file('exec-1').symlink_to(self.root / 'outside-binding.json')
        self.state(self.resolve('exec-1'), 4, 'unknown', 'linked-input')

    def test_list_reports_every_state(self):
        self.state(self.bind('a-bound', tid(1)), 0, 'bound')
        self.state(self.bind('b-brief', tid(2), role='coordinator'), 0, 'bound')
        with open(self.workspace / ('tasks/%s.md' % tid(2)), 'a', encoding='utf-8') as handle:
            handle.write('Edited.\n')
        store = self.checkout / '.tackle/bindings'
        (store / 'c-corrupt.json').write_text('{', encoding='utf-8')
        (store / 'd-dir.json').mkdir()
        (store / 'e-link.json').symlink_to(self.root)
        (store / 'notes.txt').write_text('ignored', encoding='utf-8')
        code, rows, _ = run('list', '--checkout', self.checkout)
        row = lambda s, t, r, st, why: {'session': s, 'task': t, 'role': r, 'state': st, 'reason': why}
        self.assertEqual((code, rows), (0, [row('a-bound', tid(1), 'executor', 'bound', None),
                                            row('b-brief', tid(2), 'coordinator', 'stale', 'brief-changed'),
                                            row('c-corrupt', None, None, 'unknown', 'invalid-binding'),
                                            row('d-dir', None, None, 'unknown', 'invalid-binding'),
                                            row('e-link', None, None, 'unknown', 'linked-input')]))

    def test_release(self):
        self.state(self.bind('exec-1', tid(1)), 0, 'bound')
        self.state(self.bind('exec-2', tid(2)), 0, 'bound')
        code, data, _ = run('release', '--checkout', self.checkout, '--session', 'exec-2')
        self.assertEqual((code, data), (0, {'released': True, 'session': 'exec-2'}))
        self.assertTrue(self.file('exec-1').exists() and not self.file('exec-2').exists())
        code, data, _ = run('release', '--checkout', self.checkout, '--session', 'exec-2')
        self.assertEqual((code, data), (0, {'released': False, 'session': 'exec-2'}))
        self.state(self.resolve('exec-2'), 0, 'unbound')

    def test_refusals(self):
        for task, reason in ((tid(5), 'task-closed'), (tid(77), 'task-missing')):
            self.refused(self.bind('exec-r', task), 6, reason)
        self.write_board(extra='| %s | Escape | `../../escape.md` | none | In progress | pending |\n' % tid(9))
        self.refused(self.bind('exec-r', tid(9)), 6, 'brief-outside-workspace')
        (self.workspace / 'tasks' / (tid(1) + '.md')).unlink()
        self.refused(self.bind('exec-r', tid(1)), 6, 'brief-unreadable')
        (self.workspace / 'task-board.md').unlink()
        self.refused(self.bind('exec-r', tid(2)), 6, 'board-unreadable')
        self.assertFalse((self.checkout / '.tackle').exists())

    def test_escaping_brief_cells_are_refused(self):
        cells = ('other/x.md', 'tasks/', 'tasks//x.md', 'tasks/./x.md', 'tasks/../x.md', 'tasks/a\0b.md', '')
        for cell in cells:
            self.board_with('| %s | Escape | `%s` | none | In progress | pending |\n' % (tid(9), cell))
            self.refused(self.bind('exec-r', tid(9)), 6, 'brief-outside-workspace')
        self.assertFalse((self.checkout / '.tackle').exists())

    def test_linked_board_and_brief_are_refused(self):
        board = self.workspace / 'task-board.md'
        text = board.read_text()
        board.unlink()
        (self.root / 'elsewhere.md').write_text(text, encoding='utf-8')
        board.symlink_to(self.root / 'elsewhere.md')
        self.refused(self.bind('exec-1', tid(1)), 6, 'linked-input')
        board.unlink()
        board.write_text(text, encoding='utf-8')
        shutil.move(str(self.workspace / 'tasks'), str(self.root / 'tasks-away'))
        (self.workspace / 'tasks').symlink_to(self.root / 'tasks-away')
        self.refused(self.bind('exec-1', tid(1)), 6, 'linked-input')
        self.assertFalse((self.checkout / '.tackle').exists())

    def test_unreadable_brief_and_linked_brief(self):
        self.state(self.bind('exec-1', tid(1)), 0, 'bound')
        brief = self.workspace / ('tasks/%s.md' % tid(1))
        text = brief.read_text()
        brief.unlink()
        self.state(self.resolve('exec-1'), 4, 'unknown', 'brief-unreadable')
        (self.root / 'outside-brief.md').write_text(text, encoding='utf-8')
        brief.symlink_to(self.root / 'outside-brief.md')
        self.state(self.resolve('exec-1'), 4, 'unknown', 'linked-input')
        self.refused(self.bind('exec-2', tid(1), role='coordinator'), 6, 'linked-input')
        brief.unlink()
        shutil.rmtree(self.workspace / 'tasks')
        self.state(self.resolve('exec-1'), 4, 'unknown', 'brief-unreadable')
        self.assertFalse((self.workspace / 'tasks').exists())

    def test_usage_errors(self):
        good = {'--session': 'exec-u', '--ttl-seconds': '60', '--task': tid(1), '--role': 'executor'}
        for key, value in (('--session', '../x'), ('--session', ''), ('--session', '.hidden'),
                           ('--session', 'a' * 129), ('--ttl-seconds', '0'), ('--ttl-seconds', '604801'),
                           ('--ttl-seconds', '-5'), ('--ttl-seconds', '1.5'), ('--ttl-seconds', 'abc'),
                           ('--task', 'task-1'), ('--task', 'T-'), ('--task', 'T-1x'), ('--role', 'Exec'),
                           ('--role', '1exec'), ('--role', 'a' * 33)):
            args = dict(good, **{key: value})
            code, _, _ = run('bind', '--checkout', self.checkout, '--workspace', self.workspace,
                             *[x for pair in args.items() for x in pair])
            self.assertEqual(code, 2, (key, value))
        self.assertFalse((self.checkout / '.tackle').exists())

    def test_limits_of_the_patterns_are_accepted(self):
        self.state(self.bind('a' * 128, tid(1), role='a' * 32, ttl=604800), 0, 'bound')
        self.state(self.bind('a1._-', tid(2), role='a-b', ttl=1), 0, 'bound')
        data = self.state(self.resolve('a' * 128), 0, 'bound')
        self.assertEqual(data['binding']['ttl_seconds'], 604800)

    def test_missing_arguments_and_bad_checkout_are_usage_errors(self):
        full = ['--checkout', self.checkout, '--session', 'exec-u', '--workspace', self.workspace, '--task', tid(1),
                '--role', 'executor', '--ttl-seconds', '60']
        pairs = [full[i:i + 2] for i in range(0, len(full), 2)]
        for command, keep in (('bind', None), ('resolve', ('--checkout', '--session')),
                              ('release', ('--checkout', '--session')), ('list', ('--checkout',))):
            wanted = [p for p in pairs if keep is None or p[0] in keep]
            for missing in wanted:
                args = [x for p in wanted if p is not missing for x in p]
                self.assertEqual(run(command, *args)[0], 2, (command, missing[0]))
        self.assertEqual(run()[0], 2)
        self.assertEqual(run('explain')[0], 2)
        self.assertEqual(run('list', '--checkout', self.root / 'absent')[0], 2)
        self.assertEqual(run('list', '--checkout', self.workspace / 'task-board.md')[0], 2)
        self.assertEqual(run('resolve', '--checkout', 'checkout', '--session', 'exec-u', cwd=self.root)[0], 2)
        self.assertEqual(run('bind', '--checkout', self.checkout, '--workspace', 'main/docs/plans/demo',
                             '--session', 'exec-u', '--task', tid(1), '--role', 'executor', '--ttl-seconds', '60',
                             cwd=self.root)[0], 2)
        self.assertFalse((self.checkout / '.tackle').exists())

    def test_board_parsing(self):
        for n in (8, 10, 11, 12, 13):
            (self.workspace / 'tasks' / (tid(n) + '.md')).write_text('# %s\n' % tid(n), encoding='utf-8')
        stray = '| %s | stray | tasks/stray.md |\n\n' % tid(1)
        short = '| %s | short |\n| %s | x | tasks/y.md | none |\n' % (tid(1), tid(1))
        rows = ''.join(ROW % (t, t, t, s) for t, s in self.statuses.items())
        prose = 'Columns: x | Task | Brief | Status | y\n'
        more = ('| %s | Bold | `tasks/%s.md` | none | **Complete** | pending |\n' % (tid(8), tid(8))
                + '| `%s` | Ticks | `tasks/%s.md` | none | In progress | pending |\n' % (tid(10), tid(10))
                + '| %s | Spaced | ` tasks/%s.md ` | none | In progress | pending |\n' % (tid(11), tid(11))
                + '| %s | Closed | `tasks/%s.md` | none | `Complete` | pending |\n' % (tid(12), tid(12))
                + '|%s|Tight|tasks/%s.md|none|In progress|pending|\n' % (tid(13), tid(13)))
        fenced = '\n```\n' + HEADER + ROW % (tid(6), tid(6), tid(6), 'In progress') + '```\n'
        tilded = '~~~\n' + ROW % (tid(7), tid(7), tid(7), 'In progress') + '~~~\n'
        extra = ('\n| Task | Owner |\n|---|---|\n| %s | alice |\n\n| Status | Note |\n|---|---|\n| Complete | x |\n\n'
                 '| Brief | Path |\n|---|---|\n' % tid(1))
        (self.workspace / 'task-board.md').write_text(stray + HEADER + short + rows + prose + more + fenced + tilded
                                                     + extra, encoding='utf-8')
        self.state(self.bind('exec-1', tid(1)), 0, 'bound')
        self.state(self.resolve('exec-1'), 0, 'bound')
        for task in (tid(6), tid(7)):
            self.refused(self.bind('exec-x', task), 6, 'task-missing')
        for task in (tid(8), tid(12)):
            self.refused(self.bind('exec-x', task), 6, 'task-closed')
        self.state(self.bind('exec-10', tid(10)), 0, 'bound')
        data = self.state(self.bind('exec-11', tid(11)), 0, 'bound')
        self.assertEqual(data['binding']['brief'], 'tasks/%s.md' % tid(11))
        self.state(self.bind('exec-13', tid(13)), 0, 'bound')

    def test_linked_store(self):
        outside = self.root / 'outside-store'
        outside.mkdir()
        (self.checkout / '.tackle').symlink_to(outside)
        self.refused(self.bind('exec-1', tid(1)), 6, 'linked-input')
        self.assertEqual(list(outside.iterdir()), [])
        self.state(self.resolve('exec-1'), 4, 'unknown', 'linked-input')
        self.assertEqual(run('list', '--checkout', self.checkout)[:2], (4, {'error': 'linked-input'}))

    def test_linked_bindings_directory(self):
        outside = self.root / 'outside-bindings'
        outside.mkdir()
        (self.checkout / '.tackle').mkdir()
        (self.checkout / '.tackle/bindings').symlink_to(outside)
        self.refused(self.bind('exec-1', tid(1)), 6, 'linked-input')
        self.assertEqual(list(outside.iterdir()), [])
        self.assertEqual(run('release', '--checkout', self.checkout, '--session', 'exec-1')[:2],
                         (4, {'error': 'linked-input'}))

    def forbid(self, path, mode):
        os.chmod(path, mode)
        self.addCleanup(os.chmod, path, 0o755)
        if os.geteuid() == 0:
            self.skipTest('permission bits do not bind the superuser')

    def test_read_only_checkout_is_a_write_failure(self):
        self.forbid(self.checkout, 0o555)
        self.refused(self.bind('exec-1', tid(1)), 6, 'write-failed')
        self.assertFalse((self.checkout / '.tackle').exists())
        self.assertEqual(run('list', '--checkout', self.checkout)[:2], (0, []))

    def test_read_only_tackle_directory_is_a_write_failure(self):
        (self.checkout / '.tackle').mkdir()
        self.forbid(self.checkout / '.tackle', 0o555)
        self.refused(self.bind('exec-1', tid(1)), 6, 'write-failed')
        self.assertEqual(os.listdir(self.checkout / '.tackle'), [])

    def test_unsearchable_brief_directory_is_unreadable(self):
        self.state(self.bind('exec-1', tid(1)), 0, 'bound')
        self.forbid(self.workspace / 'tasks', 0o600)
        self.state(self.resolve('exec-1'), 4, 'unknown', 'brief-unreadable')
        self.refused(self.bind('exec-2', tid(2)), 6, 'brief-unreadable')
        self.assertEqual(run('list', '--checkout', self.checkout)[1][0]['reason'], 'brief-unreadable')

    def test_release_in_a_read_only_store_is_a_write_failure(self):
        self.state(self.bind('exec-1', tid(1)), 0, 'bound')
        self.forbid(self.checkout / '.tackle/bindings', 0o555)
        self.assertEqual(run('release', '--checkout', self.checkout, '--session', 'exec-1')[:2],
                         (4, {'error': 'write-failed'}))
        self.assertTrue(self.file('exec-1').exists())

    def test_store_that_is_a_file(self):
        (self.checkout / '.tackle').mkdir()
        (self.checkout / '.tackle/bindings').write_text('x', encoding='utf-8')
        self.refused(self.bind('exec-1', tid(1)), 6, 'invalid-binding')
        self.state(self.resolve('exec-1'), 4, 'unknown', 'invalid-binding')
        self.assertEqual(run('list', '--checkout', self.checkout)[0], 4)
        self.assertEqual(run('release', '--checkout', self.checkout, '--session', 'exec-1')[0], 4)

    def test_write_failure_is_reported_and_leaves_no_temporary(self):
        self.state(self.bind('exec-1', tid(1)), 0, 'bound')
        self.file('exec-1').unlink()
        self.file('exec-1').mkdir()
        self.refused(self.bind('exec-1', tid(1)), 6, 'write-failed')
        self.assertEqual(sorted(os.listdir(self.checkout / '.tackle/bindings')), ['.gitignore', 'exec-1.json'])

    def test_rebind_own(self):
        self.state(self.bind('exec-1', tid(1)), 0, 'bound')
        data = self.state(self.bind('exec-1', tid(3)), 0, 'bound')
        self.assertEqual(data['binding']['task'], tid(3))
        self.assertEqual(json.loads(self.file('exec-1').read_text())['task'], tid(3))
        self.state(self.bind('exec-2', tid(1)), 0, 'bound')

    def test_stale_or_unknown_binding_never_blocks(self):
        self.state(self.bind('exec-1', tid(1), ttl=1), 0, 'bound')
        (self.checkout / '.tackle/bindings/exec-z.json').write_text('{', encoding='utf-8')
        time.sleep(2.2)
        self.state(self.bind('exec-2', tid(1)), 0, 'bound')

    def test_simultaneous_binds(self):
        for trial in range(50):
            names = ('race-a-%d' % trial, 'race-b-%d' % trial)
            procs = [subprocess.Popen([sys.executable, '-I', '-B', str(SCRIPT), 'bind', '--checkout',
                                       str(self.checkout), '--session', s, '--workspace', str(self.workspace),
                                       '--task', tid(4), '--role', 'executor', '--ttl-seconds', '60'],
                                      stdout=subprocess.PIPE, stderr=subprocess.PIPE) for s in names]
            codes = sorted(p.wait(timeout=60) for p in procs)
            for p in procs:
                p.stdout.close()
                p.stderr.close()
            self.assertEqual(codes, [0, 5], 'trial %d' % trial)
            for s in names:
                run('release', '--checkout', self.checkout, '--session', s)


if __name__ == '__main__':
    unittest.main()
