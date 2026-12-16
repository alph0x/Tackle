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

    def bind(self, session, task, role='executor', ttl=3600, checkout=None):
        return run('bind', '--checkout', checkout or self.checkout, '--session', session, '--workspace',
                   self.workspace, '--task', task, '--role', role, '--ttl-seconds', ttl)

    def resolve(self, session, checkout=None):
        return run('resolve', '--checkout', checkout or self.checkout, '--session', session)

    def file(self, session):
        return self.checkout / '.tackle/bindings' / (session + '.json')

    def state(self, result, code, state, reason=None):
        got, data, err = result
        self.assertEqual(got, code, (data, err[-200:]))
        self.assertIsInstance(data, dict)
        self.assertEqual((data.get('state'), data.get('reason')), (state, reason))
        return data


class Contract(Base):
    def test_unbound_planning(self):
        data = self.state(self.resolve('plan-1'), 0, 'unbound')
        self.assertIsNone(data.get('binding'))
        self.assertEqual(run('list', '--checkout', self.checkout)[:2], (0, []))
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

    def test_crashed_gitignore_is_rewritten(self):
        for content in (b'', b'*.tmp\n'):
            crashed = self.root / ('crashed-%d' % len(content))
            (crashed / '.tackle/bindings').mkdir(parents=True)
            ignore = crashed / '.tackle/bindings/.gitignore'
            ignore.write_bytes(content)
            self.state(self.bind('exec-c', tid(2), checkout=crashed), 0, 'bound')
            self.assertEqual(ignore.read_text().splitlines(), ['*'])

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

    def test_brief_changed(self):
        self.state(self.bind('exec-1', tid(1)), 0, 'bound')
        self.state(self.bind('exec-2', tid(2)), 0, 'bound')
        with open(self.workspace / ('tasks/%s.md' % tid(1)), 'a', encoding='utf-8') as handle:
            handle.write('Edited.\n')
        self.state(self.resolve('exec-1'), 3, 'stale', 'brief-changed')
        self.state(self.resolve('exec-2'), 0, 'bound')
        self.state(self.bind('exec-9', tid(1)), 0, 'bound')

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

    def test_expired(self):
        self.state(self.bind('exec-1', tid(1), ttl=1), 0, 'bound')
        time.sleep(2.2)
        self.state(self.resolve('exec-1'), 3, 'stale', 'expired')

    def test_checkout_changed(self):
        self.state(self.bind('exec-1', tid(1)), 0, 'bound')
        other = self.root / 'other-checkout'
        (other / '.tackle/bindings').mkdir(parents=True)
        shutil.copy2(self.file('exec-1'), other / '.tackle/bindings/exec-1.json')
        self.state(self.resolve('exec-1', checkout=other), 3, 'stale', 'checkout-changed')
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
        del self.statuses[tid(1)]
        self.write_board()
        self.state(self.resolve('exec-1'), 4, 'unknown', 'task-missing')

    def test_unreadable_brief_and_linked_brief(self):
        self.state(self.bind('exec-1', tid(1)), 0, 'bound')
        brief = self.workspace / ('tasks/%s.md' % tid(1))
        text = brief.read_text()
        brief.unlink()
        self.state(self.resolve('exec-1'), 4, 'unknown', 'brief-unreadable')
        (self.root / 'outside-brief.md').write_text(text, encoding='utf-8')
        brief.symlink_to(self.root / 'outside-brief.md')
        self.state(self.resolve('exec-1'), 4, 'unknown', 'linked-input')
        code, data, _ = self.bind('exec-2', tid(1), role='coordinator')
        self.assertEqual((code, data), (6, {'error': 'linked-input'}))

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
            code, data, _ = self.bind('exec-r', task)
            self.assertEqual((code, data), (6, {'error': reason}))
        self.write_board(extra='| %s | Escape | `../../escape.md` | none | In progress | pending |\n' % tid(9))
        code, data, _ = self.bind('exec-r', tid(9))
        self.assertEqual((code, data), (6, {'error': 'brief-outside-workspace'}))
        self.assertFalse(self.file('exec-r').exists())

    def test_usage_errors(self):
        good = {'--session': 'exec-u', '--ttl-seconds': '60', '--task': tid(1), '--role': 'executor'}
        for key, value in (('--session', '../x'), ('--session', ''), ('--ttl-seconds', '0'),
                           ('--ttl-seconds', '604801'), ('--task', 'task-1'), ('--role', 'Exec')):
            args = dict(good, **{key: value})
            code, _, _ = run('bind', '--checkout', self.checkout, '--workspace', self.workspace,
                             *[x for pair in args.items() for x in pair])
            self.assertEqual(code, 2, (key, value))
        self.assertEqual(run('resolve', '--checkout', 'relative/path', '--session', 'exec-u')[0], 2)
        self.assertFalse((self.checkout / '.tackle').exists())

    def test_relative_existing_paths_are_usage_errors(self):
        base = ['--session', 'exec-u', '--task', tid(1), '--role', 'executor', '--ttl-seconds', '60']
        self.assertEqual(run('resolve', '--checkout', 'checkout', '--session', 'exec-u', cwd=self.root)[0], 2)
        self.assertEqual(run('bind', '--checkout', self.checkout, '--workspace', 'main/docs/plans/demo', *base,
                             cwd=self.root)[0], 2)
        self.assertFalse((self.checkout / '.tackle').exists())

    def test_board_parsing(self):
        for n in (8, 10, 11):
            (self.workspace / 'tasks' / (tid(n) + '.md')).write_text('# %s\n' % tid(n), encoding='utf-8')
        stray = '| %s | stray | tasks/stray.md |\n\n' % tid(1)
        short = '| %s | short |\n' % tid(1)
        rows = ''.join(ROW % (t, t, t, s) for t, s in self.statuses.items())
        more = ('| %s | Bold | `tasks/%s.md` | none | **Complete** | pending |\n' % (tid(8), tid(8))
                + '| `%s` | Ticks | `tasks/%s.md` | none | In progress | pending |\n' % (tid(10), tid(10))
                + '| %s | Spaced | ` tasks/%s.md ` | none | In progress | pending |\n' % (tid(11), tid(11)))
        fenced = '\n```\n' + HEADER + ROW % (tid(6), tid(6), tid(6), 'In progress') + '```\n'
        tilded = '~~~\n' + ROW % (tid(7), tid(7), tid(7), 'In progress') + '~~~\n'
        extra = ('\n| Task | Owner |\n|---|---|\n| %s | alice |\n\n| Status | Note |\n|---|---|\n| Complete | x |\n\n'
                 '| Brief | Path |\n|---|---|\n' % tid(1))
        (self.workspace / 'task-board.md').write_text(stray + HEADER + short + rows + more + fenced + tilded + extra,
                                                     encoding='utf-8')
        self.state(self.bind('exec-1', tid(1)), 0, 'bound')
        self.state(self.resolve('exec-1'), 0, 'bound')
        for task in (tid(6), tid(7)):
            self.assertEqual(self.bind('exec-x', task)[:2], (6, {'error': 'task-missing'}))
        self.assertEqual(self.bind('exec-x', tid(8))[:2], (6, {'error': 'task-closed'}))
        self.state(self.bind('exec-10', tid(10)), 0, 'bound')
        data = self.state(self.bind('exec-11', tid(11)), 0, 'bound')
        self.assertEqual(data['binding']['brief'], 'tasks/%s.md' % tid(11))

    def test_linked_store(self):
        outside = self.root / 'outside-store'
        outside.mkdir()
        (self.checkout / '.tackle').symlink_to(outside)
        code, data, _ = self.bind('exec-1', tid(1))
        self.assertEqual((code, data), (6, {'error': 'linked-input'}))
        self.assertEqual(list(outside.iterdir()), [])
        self.state(self.resolve('exec-1'), 4, 'unknown', 'linked-input')
        self.assertEqual(run('list', '--checkout', self.checkout)[0], 4)

    def test_linked_bindings_directory(self):
        outside = self.root / 'outside-bindings'
        outside.mkdir()
        (self.checkout / '.tackle').mkdir()
        (self.checkout / '.tackle/bindings').symlink_to(outside)
        code, data, _ = self.bind('exec-1', tid(1))
        self.assertEqual((code, data), (6, {'error': 'linked-input'}))
        self.assertEqual(list(outside.iterdir()), [])
        self.assertEqual(run('release', '--checkout', self.checkout, '--session', 'exec-1')[:2],
                         (4, {'error': 'linked-input'}))

    def test_rebind_own(self):
        self.state(self.bind('exec-1', tid(1)), 0, 'bound')
        data = self.state(self.bind('exec-1', tid(3)), 0, 'bound')
        self.assertEqual(data['binding']['task'], tid(3))
        self.assertEqual(json.loads(self.file('exec-1').read_text())['task'], tid(3))
        self.state(self.bind('exec-2', tid(1)), 0, 'bound')

    def test_stale_binding_never_blocks(self):
        self.state(self.bind('exec-1', tid(1), ttl=1), 0, 'bound')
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
