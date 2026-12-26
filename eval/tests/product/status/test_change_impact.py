"""The shipped change-impact script answers, read-only, which tasks to re-verify when a file or an artifact changes.

Each case builds a disposable repository with one workspace and runs the shipped script as a child process with
`python3 -I -B`. Expected digests come from `hashlib` over the bytes the case wrote, and expected lines come from
the fixture's construction, never from the script's output. Ids are four digits. The audit cases run the child
under an audit hook that records every open, write open and process start.
"""
import hashlib
import json
import os
import shlex
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
SCRIPT = REPO / 'skills/tackle/scripts/change_impact.py'
SCRIPTS = SCRIPT.parent
HEADING = '## Acceptance and recovery'
LIMIT = 'limit: Focused (Lite) keeps no task board, so no per-task answer exists'
IFACE = b'# iface\ndef iface():\n    return 1\n'
IFACE2 = b'# iface\ndef iface():\n    return 2\n'
B_OUT = b'def b_out():\n    return 1\n'
B_OUT2 = b'def b_out():\n    return 2\n'
HEAD = ('# Task board\n\nSchema: tackle-workspace/5\n\nStates: Draft, Ready to run, In progress, Checking, Complete, '
        'Blocked, Interrupted, Skipped, Unverifiable, Waiting on owner.\n\n'
        '| Task | What | Brief | Depends on | Status | Verification |\n|---|---|---|---|---|---|\n')
DECLARED = ('# AGENTS\n\n## Sibling workspaces\n\n| Sibling | Path | Relation |\n|---|---|---|\n'
            '| core | docs/plans/beta | shared code |\n')
DRIVER = '''
import json, os, runpy, sys
events, opened = [], []
WRITE = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC
WATCHED = ('os.mkdir', 'os.rmdir', 'os.remove', 'os.rename', 'os.symlink', 'os.link', 'os.truncate',
           'subprocess.Popen', 'os.system', 'os.posix_spawn', 'os.exec', 'os.fork', 'tempfile.mkdtemp',
           'tempfile.mkstemp', 'shutil.copyfile', 'shutil.rmtree', 'shutil.move', 'os.chmod', 'os.utime')
def hook(name, args):
    if name == 'open':
        path, mode, flags = args
        opened.append(path if isinstance(path, str) else repr(path))
        if (isinstance(mode, str) and any(c in mode for c in 'wax+')) or (isinstance(flags, int) and flags & WRITE):
            events.append(['write-open', str(path)])
    elif name in WATCHED:
        events.append([name])
sys.addaudithook(hook)
events_path, script = sys.argv[1:3]
code = 0
try:
    sys.argv = [script] + sys.argv[3:]
    runpy.run_path(script, run_name='__main__')
except SystemExit as exc:
    code = exc.code if isinstance(exc.code, int) else 0
payload = json.dumps(dict(events=events, opened=opened, prefixes=[sys.prefix, sys.base_prefix, sys.exec_prefix]))
with open(events_path, 'w') as stream:
    stream.write(payload)
sys.exit(code)
'''


def sha(data):
    return hashlib.sha256(data).hexdigest()


def ref(data):
    return 'sha256:' + sha(data)[:12]


def line_of(text, needle):
    """The 1-based number of the first line of text that starts with needle."""
    for number, line in enumerate(text.split('\n'), 1):
        if line.startswith(needle):
            return number
    raise AssertionError(needle)


def task(ident, title, depends='none', scope=(), digests=(), consumes=(), produces=(), goal='A demo goal.',
         heading=True, extra=''):
    """A brief's text. A consumes or produces of None leaves the field out; an empty tuple writes none."""
    lines = ['# Task %s — %s' % (ident, title), '', '- **Depends on**: ' + depends,
             '- **Write scope**: ' + ', '.join('`%s`' % entry for entry in scope)]
    lines.append('- **Inputs**: ' + ('; '.join('`%s` sha256 `%s`' % pair for pair in digests) or 'the repository'))
    lines.append('- **Goal**: ' + goal)
    for field, items in (('Consumes', consumes), ('Produces', produces)):
        if items is None:
            continue
        if not items:
            lines.append('- **%s**: none' % field)
            continue
        lines.append('- **%s**:' % field)
        lines.extend('  - ' + item for item in items)
    if extra:
        lines.append(extra)
    if heading:
        lines += ['', HEADING, '', 'Run the check and compare.']
    return '\n'.join(lines) + '\n'


def base_tasks():
    """The five tasks of the base fixture, keyed by id, with digests of the original bytes."""
    return {
        'T-0001': dict(title='iface', scope=['src/iface.py'], produces=['`iface`'], consumes=()),
        'T-0002': dict(title='b', depends='T-0001', scope=['src/b_out.py'], digests=[('src/iface.py', sha(IFACE))],
                       consumes=['`iface` from T-0001'], produces=['`b_out`']),
        'T-0003': dict(title='c', depends='T-0002', scope=['src/c_out.py'], digests=[('src/b_out.py', sha(B_OUT))],
                       consumes=['`b_out` from T-0002'], produces=()),
        'T-0004': dict(title='d', depends='T-0001', scope=['src/d.py'], consumes=(), produces=(),
                       goal='Mention src/iface.py in prose only.'),
        'T-0005': dict(title='e', scope=['src/e.py'], consumes=(), produces=()),
    }


READERS = ('change_impact.py', 'plan_view.py', 'plan_page.py', 'plan_diagram.py', 'decompose_check.py')


class Fixture:
    def __init__(self, tmp, tasks=None, files=None, rows=None, agents=None, board=None):
        self.tmp = Path(tmp).resolve()
        self.repo = self.tmp / 'repo'
        self.ws = self.repo / 'docs/plans/demo'
        self.specs = base_tasks() if tasks is None else tasks
        self.texts = {}
        names = {'src/iface.py': IFACE, 'src/b_out.py': B_OUT}
        names.update(files or {})
        for name, data in names.items():
            self.put(name, data)
        (self.tmp / 'home').mkdir(exist_ok=True)
        (self.tmp / 'tmp').mkdir(exist_ok=True)
        for ident, spec in self.specs.items():
            fields = dict(spec)
            title = fields.pop('title')
            raw = fields.pop('raw', None)
            text = raw if raw is not None else task(ident, title, **fields)
            self.texts[ident] = text
            if ident not in (rows or {}):
                self.put('docs/plans/demo/tasks/%s-%s.md' % (ident, title), text.encode('utf-8'))
        order = list(self.specs) if board is None else board
        table = ''.join(self.row(ident, (rows or {}).get(ident)) for ident in order)
        self.put('docs/plans/demo/task-board.md', (HEAD + table).encode('utf-8'))
        if agents is not None:
            self.put('docs/plans/demo/AGENTS.md', agents.encode('utf-8'))

    def row(self, ident, override):
        spec = self.specs[ident]
        if override is not None:
            return override
        return '| %s | %s | `tasks/%s-%s.md` | %s | Draft | v |\n' % (
            ident, spec['title'], ident, spec['title'], spec.get('depends', 'none'))

    def put(self, name, data):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data if isinstance(data, bytes) else data.encode('utf-8'))

    def brief_cell(self, ident):
        return 'tasks/%s-%s.md' % (ident, self.specs[ident]['title'])

    def env(self):
        return {'PATH': os.environ.get('PATH', '/usr/bin:/bin'), 'HOME': str(self.tmp / 'home'),
                'TMPDIR': str(self.tmp / 'tmp'), 'PYTHONDONTWRITEBYTECODE': '1'}

    def run(self, *args, workspace='docs/plans/demo', audit=False, cwd=None):
        argv = (['--workspace', workspace] if workspace is not None else []) + [str(a) for a in args]
        if not audit:
            command = [sys.executable, '-I', '-B', str(SCRIPT)] + argv
            events = None
        else:
            events = self.tmp / 'audit.json'
            command = [sys.executable, '-I', '-B', '-c', DRIVER, str(events), str(SCRIPT)] + argv
        process = subprocess.run(command, cwd=str(cwd or self.repo), env=self.env(), capture_output=True, text=True,
                                 stdin=subprocess.DEVNULL, timeout=60)
        if events is not None:
            process.audit = json.loads(events.read_text())
        return process

    def snapshot(self):
        seen = {}
        for path in sorted(self.repo.rglob('*')):
            info = os.lstat(path)
            body = sha(path.read_bytes()) if stat.S_ISREG(info.st_mode) and info.st_mode & 0o400 else None
            seen[str(path)] = (stat.S_IMODE(info.st_mode), info.st_mtime_ns, info.st_ino, info.st_size, body)
        return seen


def parse(stdout):
    return [shlex.split(line) for line in stdout.splitlines()]


def fields(parts):
    found = {}
    for token in parts[1:]:
        if '=' in token:
            key, value = token.split('=', 1)
            found[key] = value
        else:
            found[token] = True
    return found


class Answer:
    """A parsed answer: its first line, its task lines, its unaffected lines and its summary."""

    def __init__(self, process):
        self.process = process
        self.lines = process.stdout.splitlines()
        self.parts = parse(process.stdout)
        self.tasks = {}
        self.order = []
        self.unaffected = {}
        for parts in self.parts:
            if parts[0] == 'task':
                self.tasks.setdefault(parts[1], []).append(dict(fields(parts[1:]), id=parts[1]))
                self.order.append(parts[1])
            elif parts[0] == 'unaffected':
                self.unaffected[parts[1]] = fields(parts[1:])['reason']
                self.order.append(parts[1])
        self.header = fields(self.parts[0]) if self.parts else {}
        self.summary = fields(self.parts[-1]) if self.parts else {}

    def one(self, ident):
        found = self.tasks.get(ident, [])
        assert len(found) == 1, (ident, found, self.process.stdout)
        return found[0]

    def relation(self, ident, relation):
        found = [r for r in self.tasks.get(ident, []) if r['relation'] == relation]
        assert len(found) == 1, (ident, relation, self.tasks.get(ident), self.process.stdout)
        return found[0]


class ImpactCase(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

    def fixture(self, **kwargs):
        return Fixture(tempfile.mkdtemp(dir=self.temp.name), **kwargs)

    def answer(self, fx, *args, **kwargs):
        process = fx.run(*args, **kwargs)
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        self.assertEqual(process.stderr, '')
        self.assertTrue(process.stdout.endswith('\n') and not process.stdout.endswith('\n\n'), repr(process.stdout))
        return Answer(process)

    def exact(self, found, **expected):
        """The record holds exactly the expected fields besides its id, status and datum."""
        got = {key: value for key, value in found.items() if key not in ('id', 'status', 'datum')}
        self.assertEqual(got, expected)

    def refused(self, fx, *args, message, **kwargs):
        before = fx.snapshot()
        process = fx.run(*args, **kwargs)
        self.assertEqual(process.returncode, 2, process.stdout + process.stderr)
        self.assertEqual(process.stdout, '')
        self.assertEqual(len(process.stderr.splitlines()), 1, process.stderr)
        self.assertTrue(process.stderr.startswith('error: '), process.stderr)
        self.assertIn(message, process.stderr)
        self.assertNotIn('Traceback', process.stderr)
        self.assertEqual(fx.snapshot(), before)
        return process.stderr


class InterfaceChanges(ImpactCase):
    def test_changed_interface_gives_one_answer_per_task_with_check_and_source(self):
        fx = self.fixture()
        fx.put('src/iface.py', IFACE2)
        out = self.answer(fx, '--path', 'src/iface.py')
        self.assertEqual(out.lines[0], 'change-impact workspace=docs/plans/demo gate=full path=src/iface.py current=%s'
                         % ref(IFACE2))
        first = out.one('T-0001')
        self.assertEqual((first['relation'], first['state'], first['reference'], first['current']),
                         ('writes', 'repeat', 'none', ref(IFACE2)))
        self.assertEqual(first['artifact'], 'src/iface.py')
        self.assertEqual(first['status'], 'Draft')
        second = out.one('T-0002')
        text = fx.texts['T-0002']
        self.assertEqual((second['relation'], second['state']), ('consumes-output', 'repeat'))
        self.assertEqual((second['artifact'], second['reference'], second['current']),
                         ('iface', ref(IFACE), ref(IFACE2)))
        self.assertEqual(second['check'], 'tasks/T-0002-b.md:%d' % line_of(text, HEADING))
        self.assertEqual(second['source'], 'tasks/T-0002-b.md:%d' % line_of(text, '  - `iface` from T-0001'))
        third = out.one('T-0003')
        self.exact(third, relation='candidate', state='por revisar', artifact='b_out', reference='none',
                   current='none', via='T-0002', check='tasks/T-0003-c.md:%d' % line_of(fx.texts['T-0003'], HEADING),
                   source='tasks/T-0003-c.md:%d' % line_of(fx.texts['T-0003'], '  - `b_out` from T-0002'))
        self.assertIn('unknown until its check repeats', third['datum'])
        self.assertIn('T-0002', third['datum'])
        self.assertEqual(out.unaffected, {'T-0004': 'order-only', 'T-0005': 'no-declared-relation'})
        self.assertEqual(out.order, ['T-0001', 'T-0002', 'T-0003', 'T-0004', 'T-0005'])
        self.assertEqual(out.lines[-1], 'summary repeat=2 unchanged=0 por-revisar=1 unaffected=2')
        self.assertEqual(out.lines[-2].split()[0], 'unaffected')

    def test_a_candidate_never_answers_repeat_and_a_chain_stays_candidates(self):
        specs = base_tasks()
        specs['T-0006'] = dict(title='f', depends='T-0003', scope=['src/f.py'], consumes=['`c_out` from T-0003'],
                               produces=())
        specs['T-0003']['produces'] = ['`c_out`']
        fx = self.fixture(tasks=specs)
        fx.put('src/iface.py', IFACE2)
        out = self.answer(fx, '--path', 'src/iface.py')
        sixth = out.one('T-0006')
        self.assertEqual((sixth['relation'], sixth['state'], sixth['via']), ('candidate', 'por revisar', 'T-0003'))
        self.assertEqual(out.one('T-0003')['via'], 'T-0002')
        for ident, lines in out.tasks.items():
            for found in lines:
                if found['relation'] == 'candidate':
                    self.assertEqual(found['state'], 'por revisar', ident)

    def test_a_candidate_with_a_direct_line_keeps_the_direct_line_only(self):
        specs = base_tasks()
        specs['T-0003']['scope'] = ['src/iface.py']
        fx = self.fixture(tasks=specs)
        fx.put('src/iface.py', IFACE2)
        out = self.answer(fx, '--path', 'src/iface.py')
        self.assertEqual([r['relation'] for r in out.tasks['T-0003']], ['writes'])

    def test_prose_and_fenced_mentions_create_no_relation(self):
        specs = base_tasks()
        specs['T-0005']['consumes'] = ['`other` exists `src/e.py@abc1234:1 — "x"`']
        specs['T-0005']['extra'] = ('```\n- **Consumes**:\n  - `iface` from T-0001\n```\n'
                                    'The path src/iface.py appears here and in the goal of T-0004.')
        fx = self.fixture(tasks=specs)
        fx.put('src/iface.py', IFACE2)
        out = self.answer(fx, '--path', 'src/iface.py')
        self.assertNotIn('T-0004', out.tasks)
        self.assertNotIn('T-0005', out.tasks)
        self.assertEqual(out.unaffected['T-0005'], 'no-declared-relation')

    def test_same_bytes_leave_the_consumer_unchanged_and_its_descendant_unaffected(self):
        fx = self.fixture()
        fx.put('src/iface.py', IFACE)
        out = self.answer(fx, '--path', 'src/iface.py')
        second = out.one('T-0002')
        self.assertEqual((second['relation'], second['state'], second['reference'], second['current']),
                         ('consumes-output', 'unchanged', ref(IFACE), ref(IFACE)))
        self.assertEqual(out.one('T-0001')['state'], 'repeat')
        self.assertEqual(out.unaffected, {'T-0003': 'upstream-unchanged', 'T-0004': 'order-only',
                                          'T-0005': 'no-declared-relation'})
        self.assertNotIn('T-0003', out.tasks)
        self.assertEqual(out.lines[-1], 'summary repeat=1 unchanged=1 por-revisar=0 unaffected=3')

    def test_report_is_named_when_present_and_never_opened_and_a_missing_heading_gives_no_check(self):
        fx = self.fixture()
        fx.put('src/iface.py', IFACE2)
        out = self.answer(fx, '--path', 'src/iface.py')
        self.assertNotIn('ran', out.one('T-0002'))
        fx.put('docs/plans/demo/reports/T-0002-report.md', 'a report that must stay closed\n')
        fx.put('docs/plans/demo/history.md', 'history\n')
        process = fx.run('--path', 'src/iface.py', audit=True)
        self.assertEqual(process.returncode, 0, process.stderr)
        out = Answer(process)
        self.assertEqual(out.one('T-0002')['ran'], 'reports/T-0002-report.md')
        self.assertNotIn('ran', out.one('T-0001'))
        self.assertEqual([p for p in process.audit['opened'] if 'report' in p or 'history' in p], [])
        specs = base_tasks()
        specs['T-0002']['heading'] = False
        bare = self.fixture(tasks=specs)
        out = self.answer(bare, '--path', 'src/iface.py')
        self.assertEqual(out.one('T-0002')['check'], 'none')


class OutputStates(ImpactCase):
    def test_consumer_output_answers_unchanged_repeat_and_por_revisar_by_its_digest(self):
        answers = []
        for variant in ('equal', 'altered', 'unknown'):
            specs = base_tasks()
            if variant == 'unknown':
                specs['T-0003']['digests'] = []
            fx = Fixture(tempfile.mkdtemp(dir=self.temp.name), tasks=specs)
            fx.put('src/b_out.py', B_OUT2 if variant == 'altered' else B_OUT)
            out = self.answer(fx, '--path', 'src/b_out.py')
            answers.append(out)
            self.assertEqual(out.one('T-0002')['relation'], 'writes')
            self.assertEqual(out.one('T-0002')['state'], 'repeat')
            third = out.one('T-0003')
            self.assertEqual(third['relation'], 'consumes-output')
            self.assertEqual(third['source'], 'tasks/T-0003-c.md:%d' % line_of(fx.texts['T-0003'],
                                                                                  '  - `b_out` from T-0002'))
        self.assertEqual([a.one('T-0003')['state'] for a in answers], ['unchanged', 'repeat', 'por revisar'])
        self.assertEqual(answers[1].one('T-0003')['reference'], ref(B_OUT))
        self.assertEqual(answers[1].one('T-0003')['current'], ref(B_OUT2))
        self.assertEqual(answers[2].one('T-0003')['reference'], 'none')
        self.assertIn('Inputs', answers[2].one('T-0003')['datum'])
        self.assertIn('src/b_out.py', answers[2].one('T-0003')['datum'])

    def test_missing_digest_and_unpinned_citation_answer_por_revisar_with_the_place_to_look(self):
        specs = base_tasks()
        specs['T-0002']['digests'] = []
        specs['T-0005']['consumes'] = ['`iface` exists `src/iface.py:2 — "def iface"`']
        fx = self.fixture(tasks=specs)
        fx.put('src/iface.py', IFACE2)
        out = self.answer(fx, '--path', 'src/iface.py')
        second = out.one('T-0002')
        self.assertEqual((second['relation'], second['state'], second['reference']),
                         ('consumes-output', 'por revisar', 'none'))
        self.assertIn('Inputs', second['datum'])
        self.assertIn('src/iface.py', second['datum'])
        fifth = out.one('T-0005')
        self.exact(fifth, relation='cites', state='por revisar', artifact='iface', reference='none', current='none',
                   check='tasks/T-0005-e.md:%d' % line_of(fx.texts['T-0005'], HEADING),
                   source='tasks/T-0005-e.md:%d' % line_of(fx.texts['T-0005'], '  - `iface` exists'))
        self.assertIn('@', fifth['datum'])
        self.assertIn('pin', fifth['datum'])
        self.exact(second, relation='consumes-output', state='por revisar', artifact='iface', reference='none',
                   current=ref(IFACE2), check='tasks/T-0002-b.md:%d' % line_of(fx.texts['T-0002'], HEADING),
                   source='tasks/T-0002-b.md:%d' % line_of(fx.texts['T-0002'], '  - `iface` from T-0001'))

    def test_pinned_citation_answers_by_the_two_grounding_phases(self):
        cases = [
            ('grounded', b'# top\ndef f():\n    pass\n', 2, 'unchanged'),
            ('drifted:5', b'a\nb\nc\nd\ndef f():\n', 2, 'repeat'),
            ('stale', b'a\nb\nc\n', 2, 'repeat'),
            ('ambiguous', b'a\nb\ndef f():\nd\ndef f():\n', 2, 'repeat'),
            ('grounded', b'a\ndef f():\nc\ndef f():\n', 2, 'unchanged'),
            ('drifted:3', b'a\nb\ndef f():\n', 99, 'repeat'),
            ('drifted:1', b'def f():\nb\nc\n', 0, 'repeat'),
            ('grounded', b'def f():\nb\nc\n', 1, 'unchanged'),
            ('grounded', b'a\nb\ndef f():', 3, 'unchanged'),
            ('drifted:2', b'a\ndef f():', 3, 'repeat'),
            ('drifted:2', b'a\ndef f():', 0, 'repeat'),
            ('grounded', b'\xff\xfe\ndef f():\n', 2, 'unchanged'),
        ]
        for grounding, body, number, state in cases:
            specs = base_tasks()
            specs['T-0005']['consumes'] = ['`f` exists `src/iface.py@abc1234:%d — "def f"`' % number]
            fx = Fixture(tempfile.mkdtemp(dir=self.temp.name), tasks=specs)
            fx.put('src/iface.py', body)
            out = self.answer(fx, '--path', 'src/iface.py')
            fifth = out.relation('T-0005', 'cites')
            self.assertEqual((fifth['state'], fifth['grounding'], fifth['current'], fifth['reference']),
                             (state, grounding, grounding, 'abc1234'), (grounding, number))
            self.assertEqual(fifth['artifact'], 'f')

    def test_deleted_path_named_by_a_brief_answers_absent_and_an_unnamed_absent_path_is_refused(self):
        specs = base_tasks()
        specs['T-0005']['consumes'] = ['`f` exists `src/iface.py@abc1234:2 — "def iface"`']
        fx = self.fixture(tasks=specs)
        (fx.repo / 'src/iface.py').unlink()
        out = self.answer(fx, '--path', 'src/iface.py')
        fifth = out.one('T-0005')
        self.assertEqual((fifth['relation'], fifth['state'], fifth['reference'], fifth['current'], fifth['grounding']),
                         ('cites', 'repeat', 'abc1234', 'absent', 'stale'))
        self.assertEqual(out.lines[0], 'change-impact workspace=docs/plans/demo gate=full path=src/iface.py '
                                       'current=absent')
        self.assertEqual(out.one('T-0001')['current'], 'absent')
        self.assertEqual(out.one('T-0001')['state'], 'repeat')
        second = out.one('T-0002')
        self.assertEqual((second['relation'], second['state'], second['current']), ('consumes-output', 'repeat',
                                                                                        'absent'))
        self.refused(fx, '--path', 'src/never_named.py', message='no brief names src/never_named.py')

    def test_input_digest_relation_follows_the_bytes_with_no_writer(self):
        specs = base_tasks()
        data = b'{"k": 1}\n'
        specs['T-0003']['digests'].append(('ext/data.json', sha(data)))
        states = []
        for body in (data, b'{"k": 2}\n', None):
            fx = Fixture(tempfile.mkdtemp(dir=self.temp.name), tasks=specs)
            if body is not None:
                fx.put('ext/data.json', body)
            else:
                fx.put('ext/data.json', data)
                (fx.repo / 'ext/data.json').unlink()
            out = self.answer(fx, '--path', 'ext/data.json')
            third = out.relation('T-0003', 'digest')
            self.assertEqual(len(out.tasks), 1)
            self.assertEqual(third['source'], 'tasks/T-0003-c.md:%d' % line_of(fx.texts['T-0003'], '- **Inputs**'))
            states.append((third['state'], third['reference'], third['current']))
        self.assertEqual(states, [('unchanged', ref(data), ref(data)), ('repeat', ref(data), ref(b'{"k": 2}\n')),
                                  ('repeat', ref(data), 'absent')])

    def test_writer_with_its_own_digest_answers_by_that_digest(self):
        specs = base_tasks()
        specs['T-0001']['digests'] = [('src/iface.py', sha(IFACE))]
        states = []
        for body in (IFACE, IFACE2):
            fx = Fixture(tempfile.mkdtemp(dir=self.temp.name), tasks=specs)
            fx.put('src/iface.py', body)
            out = self.answer(fx, '--path', 'src/iface.py')
            found = out.relation('T-0001', 'writes')
            states.append((found['state'], found['reference']))
        self.assertEqual(states, [('unchanged', ref(IFACE)), ('repeat', ref(IFACE))])


class UnreadableBriefs(ImpactCase):
    def check(self, specs, rows, expect, cell='tasks/T-0006-g.md', **kwargs):
        fx = self.fixture(tasks=specs, rows=rows, **kwargs)
        fx.put('src/iface.py', IFACE2)
        out = self.answer(fx, '--path', 'src/iface.py')
        base = Fixture(tempfile.mkdtemp(dir=self.temp.name), tasks=base_tasks())
        base.put('src/iface.py', IFACE2)
        for ident in ('T-0001', 'T-0002', 'T-0003', 'T-0004'):
            if ident in out.tasks:
                self.assertEqual(out.tasks[ident], Answer(base.run('--path', 'src/iface.py')).tasks[ident])
        unknown = out.one('T-0006')
        self.exact(unknown, relation='unknown', state='por revisar', artifact='none', reference='none',
                   current='none', check='none', source=cell + ':1')
        self.assertIn(expect, unknown['datum'])
        return out

    def test_each_unreadable_brief_answers_unknown_and_the_others_stand(self):
        def six(**extra):
            specs = base_tasks()
            specs['T-0006'] = dict(title='g', scope=['src/g.py'], consumes=(), produces=(), **extra)
            return specs
        self.check(six(extra='- **Write scope**: `src/other.py`'), {}, 'conflicting field values')
        self.check(six(extra='- **Touches**: `src/g.py`'), {}, 'migrate first')
        missing = {'T-0006': '| T-0006 | g | `tasks/T-0006-g.md` | none | Draft | v |\n'}
        specs = six()
        self.check(specs, missing, 'is absent')
        escape = {'T-0006': '| T-0006 | g | `../../outside.md` | none | Draft | v |\n'}
        self.check(specs, escape, 'leaves the workspace', cell='../../outside.md')

    def test_legacy_brief_answers_unknown_with_the_flag_and_the_missing_fields(self):
        specs = base_tasks()
        specs['T-0005'].update(consumes=None, produces=None)
        fx = self.fixture(tasks=specs)
        fx.put('src/iface.py', IFACE2)
        out = self.answer(fx, '--path', 'src/iface.py')
        fifth = out.one('T-0005')
        self.exact(fifth, relation='unknown', state='por revisar', artifact='none', reference='none', current='none',
                   check='tasks/T-0005-e.md:%d' % line_of(fx.texts['T-0005'], HEADING), source='tasks/T-0005-e.md:1',
                   legacy=True)
        self.assertIn('Consumes', fifth['datum'])
        self.assertIn('Produces', fifth['datum'])
        self.assertNotIn('legacy', out.one('T-0002'))

    def test_a_brief_with_a_ledger_field_is_not_legacy(self):
        specs = base_tasks()
        specs['T-0005'].update(consumes=None, produces=())
        fx = self.fixture(tasks=specs)
        out = self.answer(fx, '--path', 'src/iface.py')
        self.assertEqual(out.unaffected['T-0005'], 'no-declared-relation')
        specs['T-0005'].update(consumes=(), produces=None)
        self.assertEqual(self.answer(self.fixture(tasks=specs), '--path', 'src/iface.py').unaffected['T-0005'],
                         'no-declared-relation')


class ArtifactSelector(ImpactCase):
    def test_artifact_answers_producer_repeat_and_consumers_por_revisar(self):
        fx = self.fixture()
        out = self.answer(fx, '--artifact', 'iface')
        self.assertEqual(out.lines[0], 'change-impact workspace=docs/plans/demo gate=full artifact=iface')
        first = out.one('T-0001')
        self.assertEqual((first['relation'], first['state'], first['artifact'], first['reference'], first['current']),
                         ('writes', 'repeat', 'iface', 'none', 'none'))
        self.assertEqual(first['source'], 'tasks/T-0001-iface.md:%d' % line_of(fx.texts['T-0001'], '  - `iface`'))
        second = out.one('T-0002')
        self.exact(second, relation='consumes-output', state='por revisar', artifact='iface', reference='none',
                   current='none', check='tasks/T-0002-b.md:%d' % line_of(fx.texts['T-0002'], HEADING),
                   source='tasks/T-0002-b.md:%d' % line_of(fx.texts['T-0002'], '  - `iface` from T-0001'))
        self.assertIn('no revision is recorded for artifact iface', second['datum'])
        third = out.one('T-0003')
        self.assertEqual((third['relation'], third['state'], third['via']), ('candidate', 'por revisar', 'T-0002'))
        self.assertEqual(out.unaffected, {'T-0004': 'order-only', 'T-0005': 'no-declared-relation'})
        self.assertEqual(out.lines[-1], 'summary repeat=1 unchanged=0 por-revisar=2 unaffected=2')
        self.assertNotIn('unchanged', [r['state'] for rows in out.tasks.values() for r in rows])
        self.refused(fx, '--artifact', 'no_such_artifact', message='no brief names no_such_artifact')

    def test_artifact_name_is_matched_exactly_and_a_consumer_of_another_name_is_not_a_consumer(self):
        specs = base_tasks()
        specs['T-0005'].update(consumes=['`iface2` from T-0001'])
        fx = self.fixture(tasks=specs)
        out = self.answer(fx, '--artifact', 'iface')
        self.assertEqual([r['relation'] for r in out.tasks['T-0005']], ['candidate'])
        self.refused(fx, '--artifact', 'ifac', message='no brief names ifac')
        self.refused(fx, '--artifact', 'iface ', message='no brief names iface ')


class ReadOnly(ImpactCase):
    def test_query_changes_nothing_and_opens_only_named_files_without_writing_or_spawning(self):
        fx = self.fixture()
        fx.put('src/iface.py', IFACE2)
        fx.put('docs/plans/demo/reports/T-0001-report.md', 'r\n')
        fx.put('docs/plans/demo/verification-records/T-0001/x.md', 'v\n')
        fx.put('docs/plans/demo/history.md', 'h\n')
        fx.put('docs/plans/demo/AGENTS.md', DECLARED)
        before = fx.snapshot()
        process = fx.run('--path', 'src/iface.py', audit=True)
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertEqual(fx.snapshot(), before)
        self.assertEqual(process.audit['events'], [])
        allowed = {'src/iface.py', 'docs/plans/demo/AGENTS.md', 'docs/plans/demo/task-board.md',
                   'docs/plans/demo/plan.md'}
        allowed |= {'docs/plans/demo/tasks/%s-%s.md' % (i, s['title']) for i, s in fx.specs.items()}
        names = {Path(p).name for p in allowed} | {'demo'}
        prefixes = tuple({way for p in process.audit['prefixes'] if p for way in (p, os.path.realpath(p))})
        scripts = {str(SCRIPTS / n) for n in READERS}
        for opened in process.audit['opened']:
            if not os.path.isabs(opened):
                self.assertIn(opened, names | {'docs', 'plans', 'tasks'}, opened)
                continue
            if opened.startswith(str(fx.repo) + '/'):
                self.assertIn(opened[len(str(fx.repo)) + 1:], allowed | {'docs/plans'}, opened)
            else:
                self.assertTrue(opened in scripts or opened.startswith(prefixes) or
                                (opened.startswith(str(SCRIPTS / '__pycache__') + '/') and opened.endswith('.pyc')),
                                opened)
        self.assertEqual(Answer(process).one('T-0001')['relation'], 'writes')

    def test_a_query_leaves_every_byte_mode_time_and_inode_alone(self):
        fx = self.fixture()
        before = fx.snapshot()
        self.answer(fx, '--path', 'src/iface.py')
        self.answer(fx, '--artifact', 'iface')
        self.assertEqual(fx.snapshot(), before)


class LitePlans(ImpactCase):
    PLAN = ('Gate: Lite\n\n# Plan — tiny\n\n- Objective: change one thing.\n'
            '- Scope: `src/iface.py` and `src/other.py`.\n- Notes: only src/iface.py.bak is named here.\n'
            '- Validation: run the unit tests.\n  A wrapped line naming src/iface.py again.\n\n'
            'A stray paragraph naming src/iface.py after the fields.\n')

    def lite(self):
        fx = self.fixture(tasks={})
        (fx.ws / 'task-board.md').unlink()
        fx.put('docs/plans/demo/plan.md', self.PLAN)
        return fx

    def test_lite_plan_answers_from_the_plan_alone_with_the_validation_check(self):
        fx = self.lite()
        process = fx.run('--path', 'src/iface.py', audit=True)
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertEqual(process.stderr, '')
        lines = process.stdout.splitlines()
        self.assertEqual(lines[0], 'change-impact workspace=docs/plans/demo gate=lite path=src/iface.py current=%s'
                         % ref(IFACE))
        self.assertEqual(lines[1], LIMIT)
        self.assertEqual(lines[2:], ['lite line=6 field=Scope', 'lite line=9 field=Validation',
                                     'lite state=repeat check=plan.md:8',
                                     'summary repeat=1 unchanged=0 por-revisar=0 unaffected=0'])
        self.assertEqual([p for p in process.audit['opened'] if 'board' in p], [])
        other = self.answer(fx, '--path', 'src/other.py')
        self.assertEqual(other.lines[2:4], ['lite line=6 field=Scope', 'lite state=repeat check=plan.md:8'])

    def test_lite_plan_names_what_it_lacks_when_no_field_names_the_path(self):
        fx = self.lite()
        out = self.answer(fx, '--path', 'src/b_out.py')
        self.assertEqual(out.lines[1], LIMIT)
        self.assertTrue(out.lines[2].startswith('lite state="por revisar" check=none datum="'), out.lines[2])
        self.assertIn('Consumes', out.parts[2][-1])
        self.assertIn('plan.md', out.parts[2][-1])
        self.assertEqual(out.lines[-1], 'summary repeat=0 unchanged=0 por-revisar=1 unaffected=0')
        self.assertEqual(len(out.lines), 4)
        gone = self.answer(fx, '--path', 'src/missing.py')
        self.assertIn('current=absent', gone.lines[0])

    def test_lite_field_names_with_spaces_are_quoted_and_a_missing_validation_field_gives_no_check(self):
        fx = self.lite()
        fx.put('docs/plans/demo/plan.md', 'Gate: Lite\n\n- **Out of scope**: src/iface.py is untouched.\n'
                                          '- Objective: x\n')
        out = self.answer(fx, '--path', 'src/iface.py')
        self.assertEqual(out.lines[2:], ['lite line=3 field="Out of scope"', 'lite state=repeat check=none',
                                         'summary repeat=1 unchanged=0 por-revisar=0 unaffected=0'])
        fx.put('docs/plans/demo/plan.md', 'Gate: Lite\n\n- Validation: first src/iface.py\n- Validation: second\n')
        self.assertEqual(self.answer(fx, '--path', 'src/iface.py').lines[3], 'lite state=repeat check=plan.md:3')
        fx.put('docs/plans/demo/plan.md', 'Gate: Lite\n- Scope: src/iface.py\n- Validation: second\n')
        self.assertEqual(self.answer(fx, '--path', 'src/iface.py').lines[3], 'lite state=repeat check=plan.md:3')
        fx.put('docs/plans/demo/plan.md', 'Gate: Lite \n\n- Scope: iface\n- Validation: v\n')
        self.assertEqual(self.answer(fx, '--artifact', 'iface').lines[3], 'lite state=repeat check=plan.md:4')
        self.assertEqual(self.answer(fx, '--artifact', 'iface').lines[0],
                         'change-impact workspace=docs/plans/demo gate=lite artifact=iface')

    def test_a_workspace_with_neither_board_nor_lite_plan_is_refused(self):
        fx = self.lite()
        fx.put('docs/plans/demo/plan.md', '# Plan\n\n- Scope: x\n')
        lack = 'the workspace has no task-board.md and no Focused (Lite) plan'
        self.refused(fx, '--path', 'src/iface.py', message=lack)
        (fx.ws / 'plan.md').unlink()
        self.refused(fx, '--path', 'src/iface.py', message=lack)
        fx.put('docs/plans/demo/plan.md', 'Gate: Standard\n')
        self.refused(fx, '--path', 'src/iface.py', message=lack)


class Siblings(ImpactCase):
    BRIEF = task('T-0001', 'core', scope=['src/shared.py'], produces=['`shared`'], consumes=())

    def build(self, slug='core', body=b'one\n', schema=5, board=True):
        specs = base_tasks()
        specs['T-0003'].update(depends='T-0002, T-0001 [%s]' % slug, digests=[('src/shared.py', sha(b'one\n'))],
                               consumes=['`b_out` from T-0002', '`shared` from T-0001 [%s]' % slug])
        fx = Fixture(tempfile.mkdtemp(dir=self.temp.name), tasks=specs, agents=DECLARED)
        fx.put('src/shared.py', body)
        if board:
            fx.put('docs/plans/beta/task-board.md', HEAD.replace('workspace/5', 'workspace/%d' % schema) +
                   '| T-0001 | core work | `tasks/T-0001-core.md` | none | Complete | v |\n')
        fx.put('docs/plans/beta/tasks/T-0001-core.md', self.BRIEF)
        fx.put('docs/plans/beta/reports/T-0001-report.md', 'sibling report\n')
        fx.put('docs/plans/beta/history.md', 'sibling history\n')
        return fx

    def test_declared_sibling_producer_answers_with_its_member_id_and_confined_source(self):
        states = []
        for body in (b'one\n', b'two\n'):
            fx = self.build(body=body)
            brief = self.BRIEF
            process = fx.run('--path', 'src/shared.py', audit=True)
            self.assertEqual(process.returncode, 0, process.stderr)
            third = Answer(process).relation('T-0003', 'consumes-output')
            states.append(third['state'])
            self.assertEqual(third['member'], 'core/T-0001')
            self.assertEqual(third['source'], '../beta/tasks/T-0001-core.md:%d' % line_of(brief, '- **Write scope**'))
            self.assertEqual(third['reference'], ref(b'one\n'))
            self.assertEqual(third['check'], 'tasks/T-0003-c.md:%d' % line_of(fx.texts['T-0003'], HEADING))
            opened = [Path(p).name for p in process.audit['opened']]
            self.assertIn('T-0001-core.md', opened)
            self.assertEqual([p for p in process.audit['opened'] if 'report' in p or 'history' in p], [])
        self.assertEqual(states, ['unchanged', 'repeat'])

    def test_a_sibling_board_or_brief_symlinked_into_a_reserved_folder_is_refused_before_it_is_opened(self):
        board = self.build()
        board.put('docs/plans/beta/heldout/real.md', (board.repo / 'docs/plans/beta/task-board.md').read_text())
        (board.repo / 'docs/plans/beta/task-board.md').unlink()
        (board.repo / 'docs/plans/beta/task-board.md').symlink_to(board.repo / 'docs/plans/beta/heldout/real.md')
        process = board.run('--path', 'src/shared.py', audit=True)
        self.assertEqual((process.returncode, process.stdout), (2, ''))
        self.assertEqual(process.stderr, 'error: a sibling task-board.md path is reserved\n')
        self.assertEqual([p for p in process.audit['opened'] if 'heldout' in os.path.realpath(p).lower()], [])
        brief = self.build()
        brief.put('docs/plans/beta/heldout/real.md', self.BRIEF)
        (brief.repo / 'docs/plans/beta/tasks/T-0001-core.md').unlink()
        (brief.repo / 'docs/plans/beta/tasks/T-0001-core.md').symlink_to(brief.repo / 'docs/plans/beta/heldout/real.md')
        process = brief.run('--path', 'src/shared.py', audit=True)
        self.assertEqual((process.returncode, process.stdout), (2, ''))
        self.assertEqual(process.stderr, 'error: a board brief path is reserved\n')
        self.assertEqual([p for p in process.audit['opened'] if 'heldout' in os.path.realpath(p).lower()], [])

    def test_undeclared_slug_and_a_sibling_without_a_board_answer_por_revisar(self):
        undeclared = self.build(slug='other')
        out = self.answer(undeclared, '--path', 'src/shared.py')
        third = out.relation('T-0003', 'consumes-output')
        self.assertEqual((third['state'], third['member']), ('por revisar', 'other/T-0001'))
        self.assertIn('not declared', third['datum'])
        self.assertIn('Sibling workspaces', third['datum'])
        old = self.build(schema=4)
        out = self.answer(old, '--path', 'src/shared.py')
        third = out.relation('T-0003', 'consumes-output')
        self.assertEqual((third['state'], third['member']), ('por revisar', 'core/T-0001'))
        self.assertIn('no tackle-workspace/5', third['datum'])

    def test_sibling_task_missing_from_its_board_or_with_an_unreadable_brief_answers_por_revisar(self):
        fx = self.build()
        fx.put('docs/plans/beta/task-board.md', HEAD + '| T-0002 | x | `tasks/T-0002-x.md` | none | Draft | v |\n')
        third = self.answer(fx, '--path', 'src/shared.py').relation('T-0003', 'consumes-output')
        self.assertEqual(third['state'], 'por revisar')
        self.assertIn('task T-0001 is not on the board of sibling core', third['datum'])
        fx = self.build()
        (fx.repo / 'docs/plans/beta/tasks/T-0001-core.md').unlink()
        third = self.answer(fx, '--path', 'src/shared.py').relation('T-0003', 'consumes-output')
        self.assertEqual(third['state'], 'por revisar')
        self.assertIn('is absent', third['datum'])
        self.assertEqual(third['source'], '../beta/tasks/T-0001-core.md:1')
        fx = self.build()
        fx.put('docs/plans/beta/task-board.md', HEAD + '| T-0001 | core | `../../x/y.md` | none | Draft | v |\n')
        third = self.answer(fx, '--path', 'src/shared.py').relation('T-0003', 'consumes-output')
        self.assertEqual(third['state'], 'por revisar')
        self.assertIn('leaves the workspace', third['datum'])


class BoardForms(ImpactCase):
    def test_link_form_cells_and_sibling_dependencies_answer_like_the_plain_forms(self):
        plain = self.fixture()
        plain.put('src/iface.py', IFACE2)
        expected = self.answer(plain, '--path', 'src/iface.py').process.stdout
        specs = base_tasks()
        specs['T-0002']['depends'] = 'T-0001, T-0007 [api]'
        rows = {'T-0002': '| T-0002 | b | [T-0002-b](tasks/T-0002-b.md) | T-0001, T-0007 [api] | Draft | v |\n',
                'T-0003': '| T-0003 | c | [tasks/T-0003-c.md](tasks/T-0003-c.md) | T-0002 | Draft | v |\n'}
        other = Fixture(tempfile.mkdtemp(dir=self.temp.name), tasks=specs, rows=rows)
        other.put('docs/plans/demo/tasks/T-0002-b.md', plain.texts['T-0002'])
        other.put('docs/plans/demo/tasks/T-0003-c.md', plain.texts['T-0003'])
        other.put('docs/plans/demo/task-board.md', HEAD + ''.join(
            rows.get(i) or other.row(i, None) for i in specs))
        other.put('src/iface.py', IFACE2)
        self.assertEqual(self.answer(other, '--path', 'src/iface.py').process.stdout, expected)


class AdversarialValues(ImpactCase):
    def test_directory_entries_with_and_without_a_trailing_slash_match_only_their_children(self):
        specs = base_tasks()
        specs['T-0005']['scope'] = ['src/pkg/']
        specs['T-0004']['scope'] = ['src/pkg']
        specs['T-0003']['scope'] = ['src/*.py']
        fx = self.fixture(tasks=specs, files={'src/pkg/m.py': b'm\n', 'src/pkg2/m.py': b'beside\n'})
        inside = self.answer(fx, '--path', 'src/pkg/m.py')
        self.assertEqual(inside.one('T-0005')['relation'], 'writes')
        self.assertEqual(inside.one('T-0004')['relation'], 'writes')
        self.assertNotIn('T-0003', inside.tasks)
        beside = self.answer(fx, '--path', 'src/pkg2/m.py')
        self.assertNotIn('T-0005', beside.tasks)
        self.assertNotIn('T-0004', beside.tasks)

    def test_spaces_non_ascii_letters_and_equivalent_spellings_answer_like_the_plain_path(self):
        specs = base_tasks()
        specs['T-0005']['scope'] = ['src/a b/é.py']
        fx = self.fixture(tasks=specs, files={'src/a b/é.py': b'x\n'})
        out = self.answer(fx, '--path', 'src/a b/é.py')
        self.assertEqual(out.lines[0], 'change-impact workspace=docs/plans/demo gate=full path="src/a b/é.py" '
                                       'current=%s' % ref(b'x\n'))
        fifth = out.one('T-0005')
        self.assertEqual(fifth['artifact'], 'src/a b/é.py')
        self.assertIn('artifact="src/a b/é.py"', out.lines[[i for i, p in enumerate(out.parts)
                                                            if p[:2] == ['task', 'T-0005']][0]])
        plain = self.answer(fx, '--path', 'src/iface.py').process.stdout
        for spelling in ('./src/iface.py', str(fx.repo / 'src/iface.py'), 'src/iface.py/', './/src//iface.py',
                         './src/./iface.py'):
            self.assertEqual(self.answer(fx, '--path', spelling).process.stdout, plain, spelling)


class Refusals(ImpactCase):
    def test_an_absolute_path_beside_the_repository_with_a_shared_prefix_is_outside_it(self):
        fx = self.fixture()
        beside = Path(str(fx.repo) + '2')
        (beside / 'src').mkdir(parents=True)
        (beside / 'src/iface.py').write_bytes(IFACE)
        self.refused(fx, '--path', str(beside / 'src/iface.py'), message='path is outside the repository')

    def test_reserved_paths_are_refused_before_any_open(self):
        fx = self.fixture()
        for name in ('eval/scenarios/x/variants/h1/f.py', 'docs/plans/demo/heldout/f.md',
                     'eval/scenarios/x/variants/hold/deep/g.py', 'docs/plans/other/heldout'):
            fx.put(name, 'decoy\n')
            os.chmod(fx.repo / name, 0)
        (fx.repo / 'alias').symlink_to(fx.repo / 'eval/scenarios/x/variants/h1')
        (fx.repo / 'alias2').symlink_to(fx.repo / 'docs/plans/demo/heldout')
        fx.put('eval/scenarios/x/variants/h1/readable.py', 'readable decoy\n')
        fx.put('docs/plans/demo/heldout/readable.md', 'readable decoy\n')
        for name in ('eval/scenarios/x/variants/h1/f.py', 'docs/plans/demo/heldout/f.md',
                     'eval/scenarios/x/variants/hold/deep/g.py', 'docs/plans/other/heldout',
                     './eval/scenarios/x/variants/h1/f.py', 'docs/plans/demo/heldout/missing.md',
                     str(fx.repo / 'docs/plans/demo/heldout/f.md'), 'alias/f.py', 'alias2/f.md',
                     'Eval/scenarios/x/variants/h1/readable.py', 'eval/scenarios/x/variants/H1/readable.py',
                     'EVAL/SCENARIOS/X/VARIANTS/H1/readable.py', 'docs/plans/demo/Heldout/readable.md',
                     'docs/plans/demo/HELDOUT/readable.md', 'Docs/Plans/demo/heldout/readable.md',
                     str(fx.repo / 'Eval/scenarios/x/variants/h1/readable.py')):
            process = fx.run('--path', name, audit=True)
            self.assertEqual(process.returncode, 2, (name, process.stdout))
            self.assertEqual(process.stdout, '')
            self.assertEqual(len(process.stderr.splitlines()), 1)
            self.assertTrue(process.stderr.startswith('error: '))
            self.assertIn('path is reserved', process.stderr)
            self.assertEqual([p for p in process.audit['opened'] if 'variants' in p.lower() or 'heldout' in p.lower()], [], name)
        for name in ('eval/scenarios/x/variants/f.py', 'docs/plans/demo/heldout-notes.md', 'eval/scenarios/x/h1.py'):
            fx.put(name, 'ordinary\n')
            self.assertEqual(self.answer(fx, '--path', name).header['path'], name)

    def assert_reserved_refusal(self, fx, workspace, message):
        process = fx.run('--path', 'src/iface.py', workspace=workspace, audit=True)
        self.assertEqual(process.returncode, 2, (workspace, process.stdout))
        self.assertEqual(process.stdout, '')
        self.assertEqual(len(process.stderr.splitlines()), 1, process.stderr)
        self.assertTrue(process.stderr.startswith('error: '), process.stderr)
        self.assertIn(message, process.stderr)
        self.assertEqual([p for p in process.audit['opened']
                          if 'variants' in os.path.realpath(p).lower() or 'heldout' in os.path.realpath(p).lower()
                          or 'variants' in p.lower() or 'heldout' in p.lower()], [], workspace)

    def test_a_symlinked_brief_or_workspace_that_resolves_into_a_reserved_folder_is_refused(self):
        fx = self.fixture()
        fx.put('docs/plans/demo/heldout/real.md', fx.texts['T-0005'])
        (fx.ws / 'tasks/T-0005-e.md').unlink()
        (fx.ws / 'tasks/T-0005-e.md').symlink_to(fx.ws / 'heldout/real.md')
        self.assert_reserved_refusal(fx, 'docs/plans/demo', 'error: a board brief path is reserved')
        other = self.fixture()
        other.put('eval/scenarios/x/variants/h1/docs/plans/nest/plan.md', 'Gate: Lite\n\n- Scope: src/iface.py\n')
        (other.repo / 'docs/plans/linked').symlink_to(other.repo / 'eval/scenarios/x/variants/h1/docs/plans/nest')
        self.assert_reserved_refusal(other, 'docs/plans/linked', 'error: the workspace path is reserved')
        self.assert_reserved_refusal(other, str(other.repo / 'docs/plans/linked'), 'error: the workspace path is reserved')

    def test_a_workspace_file_symlinked_into_a_reserved_folder_is_refused_before_it_is_opened(self):
        for name in ('AGENTS.md', 'task-board.md'):
            fx = self.fixture(agents='# AGENTS\n')
            fx.put('docs/plans/demo/heldout/real.md', (fx.ws / name).read_text())
            (fx.ws / name).unlink()
            (fx.ws / name).symlink_to(fx.ws / 'heldout/real.md')
            self.assert_reserved_refusal(fx, 'docs/plans/demo', 'error: the %s path is reserved' % name)
        lite = self.fixture(tasks={})
        (lite.ws / 'task-board.md').unlink()
        lite.put('docs/plans/demo/heldout/real.md', 'Gate: Lite\n\n- Scope: src/iface.py\n')
        (lite.ws / 'plan.md').symlink_to(lite.ws / 'heldout/real.md')
        self.assert_reserved_refusal(lite, 'docs/plans/demo', 'error: the plan.md path is reserved')

    def test_a_board_brief_cell_in_a_reserved_folder_is_refused_before_it_is_opened(self):
        for cell in ('heldout/T-0005-e.md', 'HELDOUT/T-0005-e.md', 'HeldOut/sub/T-0005-e.md'):
            row = {'T-0005': '| T-0005 | e | `%s` | none | Draft | v |\n' % cell}
            fx = self.fixture(rows=row)
            fx.put('docs/plans/demo/' + cell, fx.texts['T-0005'])
            self.assert_reserved_refusal(fx, 'docs/plans/demo', 'error: a board brief path is reserved')

    def test_a_workspace_inside_a_reserved_folder_is_refused_before_it_is_opened(self):
        fx = self.fixture()
        for folder in ('eval/scenarios/x/variants/h1', 'Eval/Scenarios/x/VARIANTS/H1', 'docs/plans/demo/heldout'):
            nested = folder + '/docs/plans/nest'
            fx.put(nested + '/plan.md', 'Gate: Lite\n\n- Scope: src/iface.py\n')
            self.assert_reserved_refusal(fx, nested, 'error: the workspace path is reserved')
            self.assert_reserved_refusal(fx, str(fx.repo / nested), 'error: the workspace path is reserved')

    def test_invalid_arguments_and_unsafe_paths_exit_two_with_one_error_line_and_no_change(self):
        fx = self.fixture()
        (fx.repo / 'link.py').symlink_to(fx.repo / 'src/iface.py')
        outside = Path(self.temp.name) / 'other/docs/x'
        outside.mkdir(parents=True)
        os.mkfifo(fx.repo / 'pipe')
        (fx.repo / 'through').symlink_to(outside)
        (outside / 'x.py').write_text('x\n')
        folder = 'the workspace must be a folder docs/plans/<name>'
        cases = [
            ((), {}, 'give exactly one of --path and --artifact'),
            ((), dict(workspace=None), '--workspace is required'),
            (('--workspace',), dict(workspace=None), 'missing value for --workspace'),
            (('--path',), {}, 'missing value for --path'),
            (('--path', 'src/iface.py', '--artifact', 'iface'), {}, 'give exactly one of --path and --artifact'),
            (('--bogus', 'x'), {}, 'unknown argument --bogus'),
            (('--path', 'src/iface.py', '--path', 'src/b_out.py'), {}, 'repeated option --path'),
            (('--path', 'src/iface.py', 'extra'), {}, 'unknown argument extra'),
            (('--path', ''), {}, 'missing value for --path'),
            (('--path', '..'), {}, 'path has a .. segment'),
            (('--path', 'src/../src/iface.py'), {}, 'path has a .. segment'),
            (('--path', 'src'), {}, 'path is a directory'),
            (('--path', 'link.py'), {}, 'path is a symbolic link'),
            (('--path', 'pipe'), {}, 'path is not a regular file'),
            (('--path', 'through/x.py'), {}, 'path leaves the repository'),
            (('--path', '/etc/hosts'), {}, 'path is outside the repository'),
            (('--path', str(fx.repo.parent)), {}, 'path is outside the repository'),
            (('--path', str(fx.repo)), {}, 'path names no file'),
            (('--path', '.'), {}, 'path names no file'),
            (('--path', 'src/iface.py'), dict(workspace=None), '--workspace is required'),
            (('--path', 'src/iface.py'), dict(workspace='docs/plans/missing'), folder),
            (('--path', 'src/iface.py'), dict(workspace='docs/plans/demo/tasks'), folder),
            (('--path', 'src/iface.py'), dict(workspace=str(outside)), folder),
            (('--path', 'src/iface.py'), dict(workspace='src'), folder),
            (('--path', 'src/iface.py'), dict(workspace='docs/demo'), folder),
            (('--path', 'src/iface.py'), dict(workspace='plans/demo'), folder),
            (('--path', 'src/never_named.py'), {}, 'no brief names src/never_named.py'),
        ]
        for args, kwargs, message in cases:
            self.refused(fx, *args, message=message, **kwargs)
        old = self.fixture()
        old.put('docs/plans/demo/task-board.md', HEAD.replace('workspace/5', 'workspace/4'))
        self.assertIn('error: migrate first: the board is not tackle-workspace/5',
                      self.refused(old, '--path', 'src/iface.py', message='migrate first'))

    def test_unreadable_board_and_file_exit_two_with_one_error_line(self):
        bad = self.fixture()
        bad.put('docs/plans/demo/task-board.md', b'\xff\xfe not utf-8\n')
        self.refused(bad, '--path', 'src/iface.py', message='the task board cannot be read')
        linked = self.fixture()
        (linked.ws / 'task-board.md').rename(linked.ws / 'real-board.md')
        (linked.ws / 'task-board.md').symlink_to(linked.ws / 'real-board.md')
        self.refused(linked, '--path', 'src/iface.py', message='the task board cannot be read')
        if os.geteuid() != 0:
            closed = self.fixture()
            os.chmod(closed.repo / 'src/iface.py', 0)
            self.refused(closed, '--path', 'src/iface.py', message='Permission denied')
            os.chmod(closed.repo / 'src/iface.py', 0o600)

    def test_help_prints_usage_and_exits_zero_without_writing(self):
        fx = self.fixture()
        before = fx.snapshot()
        for flag in ('--help', '-h'):
            process = fx.run(flag, workspace=None)
            self.assertEqual(process.returncode, 0)
            self.assertEqual(process.stdout, 'usage: change_impact.py --workspace DIR (--path FILE | --artifact NAME)\n')
            self.assertEqual(process.stderr, '')
        self.assertEqual(fx.snapshot(), before)


def raw_brief(ident, title, body):
    head = ['# Task %s — %s' % (ident, title), '', '- **Depends on**: none', '- **Write scope**: `src/%s.py`' % title,
            '- **Inputs**: the repository']
    return '\n'.join(head + body + ['', HEADING, '', 'Run the check.']) + '\n'


class FieldReaders(ImpactCase):
    def test_a_later_bullet_or_heading_ends_a_ledger_field_and_a_blank_line_does_not(self):
        body = ['- **Consumes**:', '  - `real` exists `src/e.py@abc1234:1 — "x"`',
                '- **Goal**: a later bullet ends the field.',
                '  - `afterbullet` exists `src/iface.py@abc1234:1 — "# iface"`',
                '- **Produces**:', '  - `made`', '', '  - `second`', '', '## Notes', '',
                '  - `afterheading` exists `src/iface.py@abc1234:1 — "# iface"`']
        specs = base_tasks()
        specs['T-0005'] = dict(title='e', raw=raw_brief('T-0005', 'e', body))
        fx = self.fixture(tasks=specs)
        out = self.answer(fx, '--path', 'src/iface.py')
        self.assertNotIn('T-0005', out.tasks)
        self.assertEqual(out.unaffected['T-0005'], 'no-declared-relation')
        for name in ('made', 'second'):
            self.assertEqual(self.answer(fx, '--artifact', name).one('T-0005')['relation'], 'writes')
        self.refused(fx, '--artifact', 'afterheading', message='no brief names afterheading')

    def test_inline_produces_names_its_first_span_when_it_starts_with_one(self):
        specs = base_tasks()
        specs['T-0004'] = dict(title='d', raw=raw_brief('T-0004', 'd', ['- **Consumes**: none',
                                                                         '- **Produces**: `solo`']))
        specs['T-0005'] = dict(title='e', raw=raw_brief('T-0005', 'e', ['- **Consumes**: none',
                                                                         '- **Produces**: `lead` then `later` text']))
        specs['T-0006'] = dict(title='f', raw=raw_brief('T-0006', 'f', ['- **Consumes**: none',
                                                                         '- **Produces**: files `a` and `b`']))
        specs['T-0007'] = dict(title='g', raw=raw_brief('T-0007', 'g', ['- **Consumes**: none',
                                                                         '- **Produces**: `unclosed text']))
        fx = self.fixture(tasks=specs)
        for name, ident in (('solo', 'T-0004'), ('lead', 'T-0005')):
            self.assertEqual(self.answer(fx, '--artifact', name).one(ident)['relation'], 'writes')
        for name in ('later', 'a', 'b', 'unclosed text'):
            self.refused(fx, '--artifact', name, message='no brief names ' + name)

    def test_an_absent_path_that_only_a_pinned_citation_names_is_answered(self):
        specs = base_tasks()
        specs['T-0005']['consumes'] = ['`note` exists `docs/gone.md@abc1234:1 — "title"`']
        fx = self.fixture(tasks=specs)
        out = self.answer(fx, '--path', 'docs/gone.md')
        self.assertEqual(out.lines[0], 'change-impact workspace=docs/plans/demo gate=full path=docs/gone.md '
                                       'current=absent')
        self.assertEqual((out.one('T-0005')['relation'], out.one('T-0005')['grounding']), ('cites', 'stale'))

    def test_artifact_query_ignores_citation_and_sibling_items_and_names_producers_exactly(self):
        specs = base_tasks()
        specs['T-0005']['consumes'] = ['`f` exists `src/iface.py@abc1234:2 — "def iface"`',
                                       '`g` from T-0001 [core]']
        fx = self.fixture(tasks=specs)
        out = self.answer(fx, '--artifact', 'iface')
        self.assertEqual(out.unaffected['T-0005'], 'no-declared-relation')
        self.assertEqual(out.one('T-0002')['relation'], 'consumes-output')

    def test_scope_entries_with_a_dot_slash_prefix_match_like_the_plain_entries(self):
        specs = base_tasks()
        specs['T-0005']['scope'] = ['./src/iface.py']
        specs['T-0004']['scope'] = ['./src/pkg/']
        fx = self.fixture(tasks=specs, files={'src/pkg/m.py': b'm\n'})
        self.assertEqual(self.answer(fx, '--path', 'src/iface.py').one('T-0005')['relation'], 'writes')
        self.assertEqual(self.answer(fx, '--path', 'src/pkg/m.py').one('T-0004')['relation'], 'writes')

    def test_a_double_quote_in_a_path_is_replaced_so_the_record_stays_parseable(self):
        specs = base_tasks()
        specs['T-0005']['scope'] = ['src/it"s.py']
        fx = self.fixture(tasks=specs, files={'src/it"s.py': b'q\n'})
        out = self.answer(fx, '--path', 'src/it"s.py')
        self.assertEqual(out.lines[0], 'change-impact workspace=docs/plans/demo gate=full path="src/it\'s.py" '
                                       'current=%s' % ref(b'q\n'))
        self.assertEqual(out.one('T-0005')['artifact'], "src/it's.py")

    def test_unaffected_reasons_need_lines_on_the_tasks_a_task_waits_for(self):
        fx = self.fixture(files={'src/e.py': b'e\n'})
        out = self.answer(fx, '--path', 'src/e.py')
        self.assertEqual(out.one('T-0005')['relation'], 'writes')
        self.assertEqual(out.unaffected, {'T-0001': 'no-declared-relation', 'T-0002': 'no-declared-relation',
                                          'T-0003': 'no-declared-relation', 'T-0004': 'no-declared-relation'})

    def test_invalid_utf8_in_a_brief_or_a_cited_file_does_not_stop_the_answer(self):
        fx = self.fixture()
        fx.put('docs/plans/demo/tasks/T-0005-e.md', fx.texts['T-0005'].encode('utf-8') + b'caf\xff\n')
        out = self.answer(fx, '--path', 'src/iface.py')
        self.assertEqual(out.unaffected['T-0005'], 'no-declared-relation')

    def test_loading_the_readers_leaves_no_bytecode_behind(self):
        fx = self.fixture()
        copy = Path(self.temp.name) / 'scripts'
        copy.mkdir()
        for name in READERS:
            (copy / name).write_bytes((SCRIPTS / name).read_bytes())
        env = fx.env()
        del env['PYTHONDONTWRITEBYTECODE']
        done = subprocess.run([sys.executable, '-I', str(copy / 'change_impact.py'), '--workspace', 'docs/plans/demo',
                               '--path', 'src/iface.py'], cwd=str(fx.repo), env=env, capture_output=True, text=True,
                              stdin=subprocess.DEVNULL, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(sorted(path.name for path in copy.iterdir()), sorted(READERS))


class Determinism(ImpactCase):
    def test_two_runs_print_the_same_bytes_in_board_order(self):
        fx = self.fixture(board=['T-0005', 'T-0004', 'T-0003', 'T-0002', 'T-0001'])
        fx.put('src/iface.py', IFACE2)
        first = self.answer(fx, '--path', 'src/iface.py')
        second = self.answer(fx, '--path', 'src/iface.py')
        self.assertEqual(first.process.stdout, second.process.stdout)
        self.assertEqual(first.order, ['T-0005', 'T-0004', 'T-0003', 'T-0002', 'T-0001'])
        self.assertEqual(first.one('T-0003')['via'], 'T-0002')
        self.assertEqual(first.unaffected['T-0004'], 'order-only')

    def test_a_chain_listed_against_the_board_order_still_reaches_every_candidate(self):
        specs = base_tasks()
        specs['T-0006'] = dict(title='f', depends='T-0003', scope=['src/f.py'], consumes=['`c_out` from T-0003'],
                               produces=())
        specs['T-0003']['produces'] = ['`c_out`']
        fx = self.fixture(tasks=specs, board=['T-0006', 'T-0005', 'T-0004', 'T-0003', 'T-0002', 'T-0001'])
        fx.put('src/iface.py', IFACE2)
        out = self.answer(fx, '--path', 'src/iface.py')
        self.assertEqual(out.one('T-0006')['via'], 'T-0003')
        self.assertEqual(out.one('T-0003')['via'], 'T-0002')


if __name__ == '__main__':
    unittest.main()
