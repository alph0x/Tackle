"""Path guard: may one session read or write these paths, and why.

Every answer comes from the shipped command on a disposable project with real bindings. Protected
names and listed paths are denied for reads and writes; a write is compared with the claimed task's
scope, its plan folder and the temporary folder; a link never widens either; an observation that
cannot be made is `unknown`, never `allow`. The command opens no asked path and writes nothing.
Every secret here is invented.
"""
import contextlib
import hashlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

TASK = 'T-%02d' % 1
ROOT = Path(__file__).resolve().parents[5]
SCRIPT = ROOT / 'skills/tackle/scripts/path_guard.py'
BINDING = ROOT / 'skills/tackle/scripts/binding.py'
TASK = 'T-%02d' % 1
BRIEF = 'tasks/%s.md' % TASK

BOARD = ('Schema: workspace/5\n\n| Task | What | Brief | Depends on | Status | Verification |\n'
         '|---|---|---|---|---|---|\n| {0} | Work | `tasks/{0}.md` | none | %s | pending |\n').format(TASK)
SCOPE = '`src/`, `docs/one.md`, `lib`, `new/deep/`'
CODES = {'allow': 0, 'deny': 3, 'unknown': 4}


class Base(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='path-guard-test-')
        self.addCleanup(temp.cleanup)
        self.root = Path(os.path.realpath(temp.name))
        self.project = self.root / 'project'
        self.plan = self.root / 'main/docs/plans/demo'
        self.tmp = self.root / 'tmp'
        self.outside = self.root / 'outside'
        for folder in (self.project / 'src', self.project / 'lib', self.project / 'docs', self.plan / 'tasks',
                       self.tmp, self.outside):
            folder.mkdir(parents=True)
        self.env = dict(os.environ, TMPDIR=str(self.tmp))
        self.write_plan(self.plan, SCOPE)

    def write_plan(self, plan, scope, status='In progress'):
        (plan / 'tasks').mkdir(parents=True, exist_ok=True)
        (plan / 'task-board.md').write_text(BOARD % status, encoding='utf-8')
        (plan / BRIEF).write_text('# %s\n\n- **Write scope**: %s\n' % (TASK, scope), encoding='utf-8')

    def bind(self, session='exec', plan=None, project=None):
        done = subprocess.run([sys.executable, '-I', '-B', str(BINDING), 'bind', '--checkout',
                               str(project or self.project), '--session', session, '--workspace',
                               str(plan or self.plan), '--task', TASK, '--role', 'executor',
                               '--ttl-seconds', '600'], capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def command(self, *args, cwd=None):
        return subprocess.run([sys.executable, '-I', '-B', str(SCRIPT), *map(str, args)], capture_output=True,
                              text=True, timeout=30, env=self.env, cwd=cwd)

    def answer(self, done):
        data = json.loads(done.stdout)
        self.assertEqual(set(data), {'schema', 'decision', 'task', 'paths'}, done.stderr)
        self.assertEqual(data['schema'], 'tackle-path-guard/1')
        self.assertEqual(done.stdout, json.dumps(data, sort_keys=True) + '\n')
        self.assertEqual(done.returncode, CODES[data['decision']])
        return data

    def ask(self, action, *paths, session='exec', project=None):
        args = ['--checkout', project or self.project, '--session', session, '--action', action]
        for path in paths:
            args += ['--path', path]
        data = self.answer(self.command(*args))
        self.assertEqual([p['path'] for p in data['paths']], [str(p) for p in paths])
        return data

    def expect(self, action, path, decision, reason, **kwargs):
        entry = self.ask(action, path, **kwargs)['paths'][0]
        self.assertEqual((entry['decision'], entry['reason']), (decision, reason), (action, str(path)))

    def put(self, name, text='x\n', base=None):
        path = (base or self.project) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8')
        return path

    def protect(self, text):
        self.put('.tackle/protected-paths', text)

    def link(self, name, target):
        path = self.project / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.symlink_to(target)
        return path


class Protected(Base):
    def test_secret_names(self):
        self.bind()
        for path in ('.env', '.ENV', '.env.local', 'config/id_rsa', 'src/ID_ED25519', '.ssh/config', '.aws/x',
                     '.gnupg', 'src/a.pem', 'a.KEY', 'b.p%d' % 12, 'b.pfx', 'b.jks', 'b.keystore', '.netrc', '.npmrc',
                     '.pypirc', '.pgpass', '.htpasswd', 'id_dsa', 'id_ecdsa', '.env.example.local'):
            for action in ('read', 'write'):
                with self.subTest(path=path, action=action):
                    self.expect(action, path, 'deny', 'protected-name')
        self.expect('read', self.outside / '.env', 'deny', 'protected-name')

    def test_similar_names(self):
        for path in ('.env.example', '.env.sample', '.ENV.Template', '.environment.md', 'credential_guard.py',
                     'secrets.md', 'monkey', 'src/key.py'):
            with self.subTest(path=path):
                self.expect('read', path, 'allow', 'readable')

    def test_project_list(self):
        self.protect('# owned by the owner\n\nsrc/private.txt\nvault/\n conf/*.ini \r\nlogs/day-*-raw\n')
        for path in ('src/private.txt', 'SRC/Private.TXT', 'vault', 'vault/deep/x', 'conf/db.ini',
                     'conf/.ini/child', 'logs/day-1-raw'):
            for action in ('read', 'write'):
                with self.subTest(path=path, action=action):
                    self.expect(action, path, 'deny', 'protected-path')
        for path in ('src/private.txt.bak', 'src/public.txt', 'vault2', 'conf/db.ini2', 'conf/a/db.ini',
                     'logs/day-1-rawer'):
            with self.subTest(path=path):
                self.expect('read', path, 'allow', 'readable')

    def test_list_with_a_byte_order_mark(self):
        self.protect('\ufeffprivado\n')
        self.expect('read', 'privado/x', 'deny', 'protected-path')

    def test_listed_folder_without_slash(self):
        self.protect('privado\n')
        self.expect('read', 'privado/x', 'deny', 'protected-path')

    def test_listed_path_through_another_case_of_the_project(self):
        upper = self.root / 'PROJECT'
        if not upper.exists():
            self.skipTest('case-sensitive file system')
        self.protect('privado\nsolo\n')
        for path in ('privado/x', 'solo'):
            self.expect('read', upper / path, 'deny', 'protected-path')

    def test_damaged_list(self):
        listing = self.project / '.tackle/protected-paths'
        self.put('.tackle/other', 'a\n')

        def linked():
            listing.symlink_to(self.project / '.tackle/other')

        def dangling():
            listing.symlink_to(self.project / 'nowhere')

        def linked_parent():
            shutil.rmtree(self.project / '.tackle')
            self.put('a\n', base=self.outside)
            (self.project / '.tackle').symlink_to(self.outside)

        def bytes_of(data):
            return lambda: listing.write_bytes(data)

        cases = [linked, dangling, listing.mkdir, lambda: os.mkfifo(listing), bytes_of(b'\xff\n'),
                 bytes_of(b'ok\n../x\n'), bytes_of(b'a/**\n'), bytes_of(b'/etc/x\n'), bytes_of(b'a\\b\n'),
                 bytes_of(b'./\n'), linked_parent]
        for number, damage in enumerate(cases):
            if listing.is_dir() and not listing.is_symlink():
                listing.rmdir()
            elif os.path.lexists(listing):
                listing.unlink()
            damage()
            for action in ('read', 'write'):
                with self.subTest(case=number, action=action):
                    self.expect(action, 'src/a', 'unknown', 'protected-list-invalid')
        self.expect('read', '.env', 'deny', 'protected-name')

    def test_writing_the_list(self):
        self.bind()
        self.write_plan(self.plan, SCOPE)
        for session in ('exec', 'free'):
            for path in ('.tackle/protected-paths', '.tackle/Protected-Paths', '.tackle/protected-paths/below'):
                with self.subTest(session=session, path=path):
                    self.expect('write', path, 'deny', 'protected-list', session=session)
        # The written path counts even where the walk leaves it: a link, then `..` back.
        self.link('.tackle/hop', '../src')
        self.expect('write', '.tackle/hop/../protected-paths/below', 'deny', 'protected-list')
        self.protect('vault\n')
        self.expect('write', '.tackle/protected-paths', 'deny', 'protected-list')
        self.expect('read', '.tackle/protected-paths', 'allow', 'readable')

    def test_project_inside_a_secret_named_folder(self):
        project = self.root / '.aws/project'
        (project / 'src').mkdir(parents=True)
        self.bind(project=project)
        self.expect('read', 'src/a.py', 'allow', 'readable', project=project)
        self.expect('write', 'src/a.py', 'allow', 'in-scope', project=project)
        self.expect('write', project / 'src/a.py', 'allow', 'in-scope', project=project)
        self.expect('read', '../credentials', 'deny', 'protected-name', project=project)
        self.expect('read', '.env', 'deny', 'protected-name', project=project)
        # The folder that was only walked to reach the project is judged once it is the asked path.
        self.expect('read', '..', 'deny', 'protected-name', project=project)


class Scope(Base):
    def test_scope(self):
        self.bind()
        for path in ('src/a.py', 'src/deep/er/a.py', 'src', 'docs/one.md', 'lib/a.py', self.project / 'src/a.py'):
            with self.subTest(path=path):
                self.expect('write', path, 'allow', 'in-scope')
        for path in ('src2/a.py', 'docs/one.md.bak', 'docs/one.md/x', 'docs/two.md', 'SRC/a.py', 'library', '.'):
            with self.subTest(path=path):
                self.expect('write', path, 'deny', 'outside-scope')
        self.assertEqual(self.ask('write', 'src/a.py')['task'], TASK)

    def test_new_folder_inside_the_scope(self):
        self.bind()
        self.expect('write', 'new/deep/er/still/a.py', 'allow', 'in-scope')

    def test_leaving_with_dot_dot(self):
        self.bind()
        self.expect('write', 'src/../../otro', 'deny', 'outside-scope')

    def test_plan_folder(self):
        self.bind()
        for path in ('reports/%s-report.md' % TASK, 'verification-records/%s/red.txt' % TASK, 'task-board.md'):
            with self.subTest(path=path):
                self.expect('write', self.plan / path, 'allow', 'workspace')
        self.expect('write', self.plan.parent / 'other/plan.md', 'deny', 'outside-scope')

    def test_plan_inside_the_project(self):
        plan = self.project / 'docs/plans/demo'
        self.write_plan(plan, SCOPE)
        self.bind(plan=plan)
        alias = self.root / 'alias'
        alias.symlink_to(self.project)
        for project in (self.project, alias):
            self.expect('write', 'docs/plans/demo/report.md', 'allow', 'workspace', project=project)
            self.expect('write', 'docs/plans/other/report.md', 'deny', 'outside-scope', project=project)

    def test_plan_named_through_a_link(self):
        self.bind()
        alias = self.root / 'alias'
        alias.symlink_to(self.root / 'main')
        folder = alias / 'docs/plans/demo'
        for path in (folder, folder / 'r.md', folder / 'reports/new.md'):
            with self.subTest(path=path):
                self.expect('write', path, 'allow', 'workspace')
        self.expect('write', folder.parent / 'other/r.md', 'deny', 'outside-scope')
        (self.plan / 'latest').symlink_to(self.plan / 'r.md')
        self.expect('write', folder / 'latest', 'allow', 'workspace')
        (self.plan / 'out').symlink_to(self.project / 'docs/two.md')
        self.expect('write', folder / 'out', 'deny', 'outside-scope')
        # Writing a link itself changes the folder that holds it, not the plan it points to.
        self.link('shortcut', self.plan)
        self.expect('write', 'shortcut', 'deny', 'outside-scope')

    def test_temporary_folder_choice(self):
        self.bind()
        first, second, third = (self.root / name for name in ('first', 'second', 'third'))
        for folder in (first, second, third):
            folder.mkdir()
        cases = (
            ({'TMPDIR': str(first), 'TEMP': str(second), 'TMP': str(third)}, first),
            ({'TMPDIR': 'first', 'TEMP': str(second), 'TMP': str(third)}, second),
            ({'TMPDIR': str(self.root / 'absent'), 'TEMP': '', 'TMP': str(third)}, third),
            ({'TMPDIR': '/', 'TEMP': str(second), 'TMP': ''}, second),
            ({'TMPDIR': 'first', 'TEMP': str(self.root / 'absent'), 'TMP': ''}, Path('/tmp')),
        )
        for variables, chosen in cases:
            self.env.update(variables)
            for folder in (first, second, third, Path('/tmp')):
                wanted = ('allow', 'temporary') if folder == chosen else ('deny', 'outside-scope')
                # Where the fixtures themselves live under /tmp, choosing /tmp admits them all.
                if chosen == Path('/tmp') != folder and Path(os.path.realpath('/tmp')) in self.root.parents:
                    continue
                with self.subTest(variables=variables, folder=folder):
                    data = self.answer(self.command(
                        '--checkout', self.project, '--session', 'exec', '--action', 'write', '--path',
                        folder / 'path-guard-scratch', cwd=self.root))
                    self.assertEqual((data['decision'], data['paths'][0]['reason']), wanted)

    def test_a_binding_belongs_to_its_checkout(self):
        self.bind()
        other = self.root / 'other-worktree'
        other.mkdir()
        self.expect('write', self.project / 'docs/two.md', 'deny', 'outside-scope')
        self.expect('write', self.project / 'docs/two.md', 'allow', 'no-task', project=other)
        self.expect('write', 'docs/two.md', 'allow', 'no-task', project=other)

    def test_unsafe_plan(self):
        for number, plan in enumerate((self.project, self.root)):
            self.write_plan(plan, SCOPE)
            session = 'unsafe-%d' % number
            self.bind(session=session, plan=plan)
            with self.subTest(plan=plan):
                self.expect('write', 'src/a.py', 'unknown', 'workspace-unsafe', session=session)
                self.expect('read', 'src/a.py', 'allow', 'readable', session=session)
            shutil.rmtree(self.project / '.tackle')

    def test_temporary_folder(self):
        real = self.tmp
        written = self.root / 'tmp-link'
        written.symlink_to(real)
        self.env['TMPDIR'] = str(written)
        self.bind()
        self.expect('write', written / 'scratch', 'allow', 'temporary')
        self.expect('write', real / 'scratch', 'allow', 'temporary')
        self.put('keep', base=self.outside)
        (self.tmp / 'away').symlink_to(self.outside / 'keep')
        self.expect('write', real / 'away', 'deny', 'outside-scope')
        (self.tmp / 'into').symlink_to(self.project / 'docs/two.md')
        self.expect('write', real / 'into', 'deny', 'outside-scope')

    def test_project_inside_the_temporary_folder(self):
        self.env['TMPDIR'] = str(self.root)
        self.bind()
        self.expect('write', 'docs/two.md', 'deny', 'outside-scope')
        self.expect('write', self.root / 'scratch', 'allow', 'temporary')

    def test_project_through_links(self):
        self.protect('vault\n')
        self.bind()
        one = self.root / 'one'
        one.symlink_to(self.project)
        hidden = self.root / '.aws'
        hidden.mkdir()
        (hidden / 'two').symlink_to(one)
        three = self.root / 'three'
        three.symlink_to(hidden / 'two')
        paths = ('src/a.py', 'docs/two.md', 'vault/x', '.env', self.plan / 'r.md', self.tmp / 't')
        wanted = [('allow', 'in-scope'), ('deny', 'outside-scope'), ('deny', 'protected-path'),
                  ('deny', 'protected-name'), ('allow', 'workspace'), ('allow', 'temporary')]
        for project in (self.project, one, three):
            with self.subTest(project=project):
                got = self.ask('write', *paths, project=project)['paths']
                self.assertEqual([(p['decision'], p['reason']) for p in got], wanted)
                self.expect('write', project / 'src/a.py', 'allow', 'in-scope', project=project)

    def test_invalid_scope(self):
        scopes = ('', '`src/*`', '`src/?.py`', '`src/../docs`', '`/etc/x`', 'src/', '`src/` `lib`', '`src/`, ',
                  '`.`', '`src/`\n- **Write scope**: `lib`')
        for number, scope in enumerate(scopes):
            self.write_plan(self.plan, scope)
            session = 'scope-%d' % number
            self.bind(session=session)
            with self.subTest(scope=scope):
                self.expect('write', 'src/a.py', 'unknown', 'scope-unresolved', session=session)
                self.expect('write', self.plan / 'r.md', 'unknown', 'scope-unresolved', session=session)
                self.expect('read', 'src/a.py', 'allow', 'readable', session=session)
            shutil.rmtree(self.project / '.tackle')


class Bindings(Base):
    def test_without_a_binding(self):
        for path in ('docs/two.md', self.outside / 'x'):
            self.expect('write', path, 'allow', 'no-task')
        self.assertIsNone(self.ask('write', 'a')['task'])
        self.assertFalse((self.project / '.tackle').exists())

    def test_unusable_binding(self):
        self.bind()
        record = self.project / '.tackle/bindings/exec.json'
        saved, brief = record.read_bytes(), (self.plan / BRIEF).read_bytes()

        def expired():
            data = json.loads(saved)
            data.update(bound_at='2020-01-01T00:00:00Z', expires_at='2020-01-01T00:10:00Z')
            record.write_text(json.dumps(data))

        cases = (
            ('expired', expired),
            ('brief-changed', lambda: (self.plan / BRIEF).write_bytes(brief + b'more\n')),
            ('task-closed', lambda: (self.plan / 'task-board.md').write_text(BOARD % 'Complete')),
            ('invalid-binding', lambda: record.write_text('{')),
            ('board-unreadable', lambda: (self.plan / 'task-board.md').unlink()),
        )
        for reason, damage in cases:
            record.write_bytes(saved)
            self.write_plan(self.plan, SCOPE)
            damage()
            with self.subTest(reason=reason):
                self.expect('write', 'src/a.py', 'unknown', reason)
                self.expect('read', 'src/a.py', 'allow', 'readable')
        shutil.rmtree(self.project / '.tackle')
        (self.project / '.tackle').mkdir()
        (self.project / '.tackle/bindings').symlink_to(self.outside)
        self.expect('write', 'src/a.py', 'unknown', 'linked-input')
        (self.project / '.tackle/bindings').unlink()
        (self.project / '.tackle/bindings').write_text('')
        self.expect('write', 'src/a.py', 'unknown', 'invalid-binding')

    def test_invalid_arguments(self):
        base = ['--checkout', self.project, '--session', 'exec']
        query = base + ['--action', 'read', '--path', 'a']
        missing = 'give --action and --path, or --changed-since'
        exclusive = '--changed-since takes no --action or --path'
        required = 'the following arguments are required: '
        messages = (
            (base, missing), (base + ['--action', 'read'], missing), (base + ['--path', 'a'], missing),
            (query + ['--changed-since', 'HEAD'], exclusive),
            (base + ['--action', 'write', '--changed-since', 'HEAD'], exclusive),
            (base + ['--path', 'a', '--changed-since', 'HEAD'], exclusive),
            (query[2:], required + '--checkout'), (query[:2] + query[4:], required + '--session'),
        )
        for args, message in messages:
            with self.subTest(message=message, args=[str(a) for a in args]):
                done = self.command(*args)
                self.assertEqual((done.returncode, done.stdout, done.stderr),
                                 (2, '', 'path_guard.py: %s\n' % message))
        cases = (
            ['--checkout', self.project, '--session', '', '--action', 'read', '--path', 'a'],
            ['--checkout', self.project, '--session', 'a/b', '--action', 'read', '--path', 'a'],
            ['--checkout', self.project, '--session', '../x', '--action', 'read', '--path', 'a'],
            ['--checkout', self.root / 'absent', '--session', 'exec', '--action', 'read', '--path', 'a'],
            ['--checkout', 'relative', '--session', 'exec', '--action', 'read', '--path', 'a'],
            base + ['--action', 'run', '--path', 'a'], base + ['--action', 'read', '--path', ''],
            base + ['--act', 'read', '--path', 'a'], query + ['--help'], query + ['-h'],
        )
        for args in cases:
            with self.subTest(args=[str(a) for a in args[2:]]):
                done = self.command(*args)
                self.assertEqual((done.returncode, done.stdout, len(done.stderr.splitlines())), (2, '', 1),
                                 done.stderr)


class Links(Base):
    def setUp(self):
        super().setUp()
        self.bind()

    def test_link_out_of_the_scope(self):
        self.put('x', base=self.outside)
        self.link('src/out', self.outside / 'x')
        self.link('src/secret', '../.env')
        self.link('src/inside', '../docs/two.md')
        self.expect('write', 'src/out', 'deny', 'outside-scope')
        self.expect('write', 'src/inside', 'deny', 'outside-scope')
        self.expect('write', 'src/secret', 'deny', 'protected-name')
        self.expect('read', 'src/secret', 'deny', 'protected-name')

    def test_secret_name_passed_through_outside_the_project(self):
        self.put('x', base=self.outside)
        (self.outside / '.env').symlink_to(self.outside / 'x')
        self.link('src/via', self.outside / '.env')
        self.expect('read', 'src/via', 'deny', 'protected-name')

    def test_link_into_the_scope_from_outside_it(self):
        self.link('docs/back', '../src/a.py')
        self.expect('write', 'docs/back', 'deny', 'outside-scope')

    def test_scope_folder_that_is_a_link(self):
        (self.project / 'lib').rmdir()
        self.link('lib', self.outside)
        self.expect('write', 'lib/a', 'deny', 'outside-scope')

    def test_link_and_dot_dot(self):
        (self.outside / 'folder').mkdir()
        self.link('src/away', self.outside / 'folder')
        self.expect('write', 'src/away/../x', 'deny', 'outside-scope')
        self.protect('privado\n')
        (self.project / 'privado').mkdir()
        self.link('src/hidden', '../privado')
        self.expect('write', 'src/hidden/../x', 'deny', 'protected-path')
        self.expect('read', 'src/hidden/../x', 'deny', 'protected-path')

    def test_link_chain(self):
        self.put('almacen/x')
        self.link('.env', 'almacen/x')
        self.link('src/alias', '../.env')
        self.expect('read', 'src/alias', 'deny', 'protected-name')

    def test_link_named_as_a_secret_to_the_project(self):
        self.link('.env', '.')
        self.expect('read', '.env/a', 'deny', 'protected-name')
        self.expect('read', '.env', 'deny', 'protected-name')

    def test_link_back_to_the_project(self):
        self.protect('privado\n')
        self.link('src/self', self.project)
        self.expect('read', 'src/self/privado/x', 'deny', 'protected-path')

    def test_circular_link(self):
        self.link('src/loop', 'pool')
        self.link('src/pool', 'loop')
        for action in ('read', 'write'):
            self.expect(action, 'src/loop/x', 'unknown', 'path-unresolved')
        self.link('src/.env', '.env')
        self.expect('read', 'src/.env', 'deny', 'protected-name')
        # A chain is followed for 40 links and no further.
        self.put('src/end')
        target = 'end'
        for number in range(1, 42):
            self.link('src/hop%d' % number, target)
            target = 'hop%d' % number
        self.expect('read', 'src/hop40', 'allow', 'readable')
        self.expect('read', 'src/hop41', 'unknown', 'path-unresolved')

    def test_unreadable_folder(self):
        folder = self.project / 'src/locked'
        folder.mkdir()
        folder.chmod(0)
        self.addCleanup(folder.chmod, 0o700)
        if os.access(folder, os.X_OK):
            self.skipTest('permissions do not apply to this user')
        self.expect('write', 'src/locked/a', 'unknown', 'path-unresolved')


class Answers(Base):
    def test_three_paths(self):
        self.bind()
        self.link('src/loop', 'loop')
        data = self.ask('write', 'src/a', 'src/loop', 'docs/two.md')
        self.assertEqual(data['decision'], 'deny')
        self.assertEqual([(p['decision'], p['reason']) for p in data['paths']],
                         [('allow', 'in-scope'), ('unknown', 'path-unresolved'), ('deny', 'outside-scope')])
        self.assertEqual(self.ask('write', 'src/a', 'src/loop')['decision'], 'unknown')

    def test_opens_nothing_and_writes_nothing(self):
        self.bind()
        os.mkfifo(self.project / 'src/pipe')
        self.put('src/closed', 'invented-secret\n').chmod(0)
        self.addCleanup((self.project / 'src/closed').chmod, 0o600)

        def snapshot():
            found = {}
            for path in sorted(self.root.rglob('*')):
                info = os.lstat(path)
                found[str(path)] = (info.st_mode, info.st_mtime_ns, info.st_size)
            return found

        before, temporary = snapshot(), os.stat(self.tmp).st_mtime_ns
        for action, reason in (('read', 'readable'), ('write', 'in-scope')):
            data = self.ask(action, 'src/pipe', 'src/closed')
            self.assertEqual([p['reason'] for p in data['paths']], [reason, reason])
            self.assertNotIn('invented-secret', json.dumps(data))
        self.expect('write', 'docs/two.md', 'deny', 'outside-scope')
        self.assertEqual((os.stat(self.tmp).st_mtime_ns, os.listdir(self.tmp)), (temporary, []))
        self.assertEqual(snapshot(), before)
        # Without -B, the run that imports the other scripts still leaves no bytecode beside them.
        install = self.root / 'install'
        shutil.copytree(SCRIPT.parent, install, ignore=shutil.ignore_patterns('__pycache__'))
        done = subprocess.run([sys.executable, '-I', str(install / SCRIPT.name), '--checkout', str(self.project),
                               '--session', 'exec', '--action', 'write', '--path', 'src/a'], capture_output=True,
                              text=True, timeout=30, env=self.env)
        self.assertEqual(self.answer(done)['paths'][0]['reason'], 'in-scope')
        self.assertEqual(list(install.rglob('__pycache__')), [])


class Changed(Base):
    def setUp(self):
        super().setUp()
        self.git('init', '-q')
        for name in ('src/kept', 'src/changed', 'src/gone', 'docs/old.md', 'docs/touched.md', 'docs/staged.md'):
            self.put(name, name + '\n')
        self.put('.gitignore', 'ignored/\n')
        self.git('add', '.')
        self.git('commit', '-qm', 'base')

    def git(self, *args):
        done = subprocess.run(['git', '-C', str(self.project), '-c', 'user.name=t', '-c', 'user.email=t@t',
                               '-c', 'commit.gpgsign=false', *args], capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout.strip()

    def since(self, revision='HEAD', project=None):
        data = self.answer(self.command('--checkout', project or self.project, '--session', 'exec',
                                        '--changed-since', revision))
        return data['decision'], [(p['path'], p['decision'], p['reason']) for p in data['paths']]

    def test_after_the_fact(self):
        self.bind()
        base = self.git('rev-parse', 'HEAD')
        self.put('src/committed')
        self.git('add', 'src/committed')
        self.git('commit', '-qm', 'later')
        self.put('src/changed', 'other\n')
        self.put('src/new file')
        (self.project / 'src/gone').unlink()
        self.git('mv', 'docs/old.md', 'src/moved.md')
        self.put('docs/staged.md', 'staged\n')
        self.git('add', 'docs/staged.md')
        os.utime(self.project / 'docs/touched.md', ns=(1, 1))
        self.put('ignored/x')
        index = (self.project / '.git/index').read_bytes()
        decision, paths = self.since(base)
        self.assertEqual(decision, 'deny')
        self.assertEqual(paths, [
            ('docs/old.md', 'deny', 'outside-scope'), ('docs/staged.md', 'deny', 'outside-scope'),
            ('src/changed', 'allow', 'in-scope'), ('src/committed', 'allow', 'in-scope'),
            ('src/gone', 'allow', 'in-scope'), ('src/moved.md', 'allow', 'in-scope'),
            ('src/new file', 'allow', 'in-scope')])
        self.assertEqual((self.project / '.git/index').read_bytes(), index)

    def test_folder_replaced_by_a_file(self):
        self.bind()
        shutil.rmtree(self.project / 'src')
        self.put('src', 'now a file\n')
        self.assertEqual({reason for _, _, reason in self.since()[1]}, {'in-scope'})

    def test_inherited_git_variables_do_not_pick_the_repository(self):
        self.bind()
        other = self.root / 'other-repository'
        subprocess.run(['git', 'clone', '-q', str(self.project), str(other)], check=True, capture_output=True,
                       timeout=60)
        self.put('outside.md')
        wanted = ('deny', [('outside.md', 'deny', 'outside-scope')])
        for variables in ({'GIT_DIR': str(other / '.git'), 'GIT_WORK_TREE': str(other)},
                          {'GIT_INDEX_FILE': str(self.root / 'no-index')},
                          {'GIT_OBJECT_DIRECTORY': str(self.root / 'no-objects')}):
            with self.subTest(variables=sorted(variables)):
                kept = dict(self.env)
                self.env.update(variables)
                self.assertEqual(self.since(), wanted)
                self.env = kept

    def test_from_a_subfolder(self):
        self.put('docs/old.md', 'other\n')
        self.assertEqual(self.since(project=self.project / 'src'), ('allow', [('../docs/old.md', 'allow', 'no-task')]))

    def test_no_changes_and_bad_revision(self):
        self.assertEqual(self.since(), ('allow', []))
        plain = self.root / 'plain'
        plain.mkdir()
        self.env['GIT_CEILING_DIRECTORIES'] = str(self.root)
        tree = self.git('rev-parse', 'HEAD^{tree}')
        for project, revision in ((self.project, '-x'), (self.project, '--all'), (self.project, 'absent'),
                                  (self.project, tree), (plain, 'HEAD')):
            with self.subTest(revision=revision, project=project.name):
                done = self.command('--checkout', project, '--session', 'exec', '--changed-since=' + revision)
                self.assertEqual((done.returncode, done.stdout, done.stderr),
                                 (2, '', 'path_guard.py: git rev-parse failed for %s\n' % project))

    def test_without_git(self):
        self.env['PATH'] = str(self.outside)
        done = self.command('--checkout', self.project, '--session', 'exec', '--changed-since', 'HEAD')
        self.assertEqual((done.returncode, done.stdout), (2, ''))
        self.assertTrue(done.stderr.startswith('path_guard.py: git cannot run: '), done.stderr)

    def test_staged_back_to_the_revision(self):
        base = self.git('rev-parse', 'HEAD')
        original = (self.project / 'docs/old.md').read_text()
        self.put('docs/old.md', 'other\n')
        self.git('commit', '-qam', 'later')
        self.put('docs/old.md', original)
        self.git('add', 'docs/old.md')
        self.assertEqual(self.since(base), ('allow', []))

    def test_copied_list(self):
        self.protect('vault\n')
        self.assertEqual(self.since(), ('deny', [('.tackle/protected-paths', 'deny', 'protected-list')]))
        self.put('.git/info/exclude', '.tackle/protected-paths\n')
        self.assertEqual(self.since(), ('allow', []))


class InProcess(Base):
    """Failures that need a change between two reads, or a fault no input produces."""

    def run_main(self, patched):
        """(exit code, answer) of one write of src/a with `patched` in place."""
        spec = importlib.util.spec_from_file_location('path_guard_under_test', SCRIPT)
        module = importlib.util.module_from_spec(spec)
        with patch.object(sys, 'dont_write_bytecode', True):
            spec.loader.exec_module(module)
        binding = module.load('binding')
        out, err = io.StringIO(), io.StringIO()
        with patched(module, binding), patch.object(module, 'load', lambda name: binding if name == 'binding'
                                                    else importlib.import_module(name)):
            with patch.object(sys, 'path', [str(SCRIPT.parent), *sys.path]):
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    code = module.main(['--checkout', str(self.project), '--session', 'exec', '--action', 'write',
                                        '--path', 'src/a'])
        return code, json.loads(out.getvalue())

    def test_brief_changed_after_the_binding_was_resolved(self):
        self.bind()
        brief = (self.plan / BRIEF).read_bytes()
        for reason, second in (('brief-changed', lambda binding: b'other'),
                               ('brief-unreadable', lambda binding: binding.Refused('brief-unreadable'))):
            with self.subTest(reason=reason):
                code, data = self.run_main(lambda module, binding: patch.object(
                    binding, 'read_brief', side_effect=[brief, second(binding)]))
                self.assertEqual((code, data['paths'][0]['reason']), (4, reason))

    def test_an_unexpected_failure_is_never_allow(self):
        code, data = self.run_main(lambda module, binding: patch.object(module, 'walk', side_effect=RuntimeError))
        self.assertEqual((code, data['decision']), (4, 'unknown'))


if __name__ == '__main__':
    unittest.main()
