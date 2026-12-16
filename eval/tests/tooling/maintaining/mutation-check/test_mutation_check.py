"""Differential mutation check: every case runs the tool as a subprocess on a disposable Git repository.

Each test states one guarantee. The expected statuses come from the fixture construction and the contract,
never from the tool output. A fixture holds a small package, its unittest modules and, for the second stage,
a stub runner that logs what it sees.
"""
import ast
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import random
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[5]
TOOL = ROOT / 'maintaining/mutation_check.py'
HELPER = ROOT / 'maintaining/changed_functions.py'
GIT_ENV = dict(os.environ, GIT_CONFIG_GLOBAL='/dev/null', GIT_CONFIG_NOSYSTEM='1')
UNKNOWN_BASE = '0123456789abcdef0123456789abcdef01234567'
MUTANT = re.compile(r'^mutant (\S+) (\S+) line=(\d+) operator=(\S+) digest=([0-9a-f]{12})'
                    r'(?: stage=([12]) by=(\S+))?(?: reason=(.*))?$')

sys.dont_write_bytecode = True
_spec = importlib.util.spec_from_file_location('changed_functions_for_digests', HELPER)
helper = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(helper)


def git(cwd, *arguments):
    command = ['git', '-c', 'user.name=fixture', '-c', 'user.email=fixture@invalid',
               '-c', 'commit.gpgsign=false', *arguments]
    return subprocess.run(command, cwd=str(cwd), env=GIT_ENV, check=True, capture_output=True, text=True).stdout


def write(root, files):
    for relative, content in files.items():
        path = Path(root) / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content if isinstance(content, bytes) else content.encode())


def sha256(data):
    return hashlib.sha256(data if isinstance(data, bytes) else data.encode()).hexdigest()


def digest12(source, name=None):
    """The twelve-character prefix of a function digest, from the helper's contract."""
    for qualname, node in helper.iter_functions(ast.parse(source)):
        if name is None or qualname == name:
            return helper.function_digest(node)[:12]
    raise AssertionError('no function ' + str(name))


def header(depth):
    return ('import hashlib\nimport sys\nimport unittest\nfrom pathlib import Path\n'
            'ROOT = Path(__file__).resolve().parents[%d]\nsys.path.insert(0, str(ROOT))\n' % depth)


def unit(imports, body, depth=3):
    return header(depth) + imports + '\n\n\nclass Cases(unittest.TestCase):\n' + body


def pinned_body(relative, source):
    return ('    def test_source_bytes(self):\n'
            '        data = (ROOT / %r).read_bytes()\n'
            '        self.assertEqual(hashlib.sha256(data).hexdigest(), %r)\n' % (relative, sha256(source)))


STUB = '''import argparse
import json
import os
import subprocess
import sys
import time

parser = argparse.ArgumentParser()
parser.add_argument('--root')
parser.add_argument('--changed', action='append')
parser.add_argument('--output')
args = parser.parse_args()
log = os.environ.get('MC_STUB_LOG')
if log:
    seen = {}
    for name in args.changed:
        with open(os.path.join(args.root, name)) as handle:
            seen[name] = handle.read()
    with open(log, 'a') as handle:
        handle.write(json.dumps({'changed': args.changed, 'files': seen}) + '\\n')
time.sleep(float(os.environ.get('MC_STUB_SLEEP', '0')))
os.makedirs(args.output)
suites = []
for family in ('eval/stage2', 'eval/pinned'):
    if os.path.isdir(os.path.join(args.root, family)):
        child = subprocess.run([sys.executable, '-B', '-m', 'unittest', 'discover', '-s', family,
                                '-p', 'test_*.py'], cwd=args.root, capture_output=True)
        suites.append({'path': family, 'passed': child.returncode == 0})
passed = all(item['passed'] for item in suites)
with open(os.path.join(args.output, 'results.json'), 'w') as handle:
    json.dump({'passed': passed, 'suites': suites}, handle)
sys.exit(0 if passed else 1)
'''

CLAMP_BASE = 'def clamp(x, lo, hi):\n    return x, False\n'
CLAMP = ('def clamp(x, lo, hi):\n    if x < lo:\n        return lo, True\n    if x > hi:\n'
         '        return hi, True\n    return x, False\n')
CLAMP_WEAK = unit('from pkg.mod import clamp', (
    '    def test_in_range(self):\n        self.assertEqual(clamp(5, 0, 10), (5, False))\n'))
CLAMP_STRONG = CLAMP_WEAK + (
    '\n    def test_below(self):\n        self.assertEqual(clamp(-1, 0, 10), (0, True))\n'
    '\n    def test_at_low(self):\n        self.assertEqual(clamp(0, 0, 10), (0, False))\n'
    '\n    def test_above(self):\n        self.assertEqual(clamp(11, 0, 10), (10, True))\n'
    '\n    def test_at_high(self):\n        self.assertEqual(clamp(10, 0, 10), (10, False))\n')
CLAMP_FILES = {'pkg/__init__.py': '', 'pkg/mod.py': CLAMP_BASE, 'eval/tests/unit/test_clamp.py': CLAMP_WEAK}
CLAMP_IDS = ['pkg/mod.py::clamp::%s::%d' % (operator, number)
             for operator, count in (('compare', 2), ('negate', 2), ('return-none', 3), ('constant', 3))
             for number in range(1, count + 1)]
# With only the in-range test, a boundary or a clipped branch is never exercised.
CLAMP_WEAK_SURVIVORS = {'pkg/mod.py::clamp::' + name for name in (
    'compare::1', 'compare::2', 'constant::1', 'constant::2', 'return-none::1', 'return-none::2')}

ABS_BASE = 'def abs_val(n):\n    return n\n'
ABS = 'def abs_val(n):\n    if n <= 0:\n        return -n\n    return n\n'
ABS_TEST = unit('from pkg.absval import abs_val', (
    '    def test_values(self):\n        self.assertEqual(abs_val(-3), 3)\n        self.assertEqual(abs_val(4), 4)\n'
    '        self.assertEqual(abs_val(0), 0)\n        self.assertEqual(abs_val(1), 1)\n'))
ABS_FILES = {'pkg/__init__.py': '', 'pkg/absval.py': ABS_BASE, 'eval/tests/unit/test_absval.py': ABS_TEST}
# Replacing <= by < changes nothing: zero maps to zero either way.
ABS_EQUIVALENT = 'pkg/absval.py::abs_val::compare::1'

LOOP_BASE = 'def countdown(n):\n    return 0\n'
LOOP = 'def countdown(n):\n    while n > 0:\n        n -= 1\n    return n\n'
LOOP_TEST = (header(3) + 'import os\nimport subprocess\n\nfrom pkg.loop import countdown\n\n'
             "RECORD = os.environ.get('MC_PIDS')\nif RECORD:\n"
             "    sleeper = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'])\n"
             "    with open(RECORD, 'a') as handle:\n"
             "        handle.write('%d\\n%d\\n' % (os.getpid(), sleeper.pid))\n\n\n"
             'class Cases(unittest.TestCase):\n    def test_reaches_zero(self):\n'
             '        self.assertEqual(countdown(3), 0)\n')
LOOP_FILES = {'pkg/__init__.py': '', 'pkg/loop.py': LOOP_BASE, 'eval/tests/unit/test_loop.py': LOOP_TEST}
LOOP_HANG = 'pkg/loop.py::countdown::arith::1'
LOOP_IDS = ['pkg/loop.py::countdown::%s' % name for name in (
    'compare::1', 'negate::1', 'constant::1', 'constant::2', 'arith::1', 'return-none::1')]

PICK_BASE = 'def pick(items):\n    return None\n'
PICK = 'def pick(items):\n    return items[0]\n'
PICK_IMPORT_TEST = unit('from pkg.pick import pick', (
    '    def test_value(self):\n        self.assertEqual(VALUE, 7)\n')).replace(
        'class Cases', 'VALUE = pick([7])\n\n\nclass Cases')
PICK_VALUE_TEST = unit('from pkg.pick import pick', (
    '    def test_second_item_is_not_taken(self):\n        self.assertEqual(pick([7, 8]), 7)\n'))

FLIP_BASE = 'def flip(flag):\n    return flag\n'
FLIP = 'def flip(flag):\n    return not flag\n'
FLIP_STAGE_ONE = unit('from pkg.flip import flip', (
    '    def test_not_none(self):\n        self.assertIsNotNone(flip(True))\n'))
STAGE_TWO_KILLS = unit('from pkg.flip import flip', (
    '    def test_flips(self):\n        self.assertFalse(flip(True))\n'), depth=2)


def flip_files(stage_two):
    return {'pkg/__init__.py': '', 'pkg/flip.py': FLIP_BASE, 'eval/tests/unit/test_flip.py': FLIP_STAGE_ONE,
            'eval/run_suites.py': STUB, 'eval/stage2/test_stage2.py': stage_two}


PROBE_BASE = 'def probe(a, b):\n    return None\n'
PROBE = '''def probe(a, b):
    """Docstring is never mutated."""
    n = a + b
    n *= 2
    label: 'text' = f'v{n + 1}'
    if n > 3 and a:
        return not b
    return 'no'
'''
# operator, line, replacement of one fragment: the expected mutated text of each id, in id order.
PROBE_EXPECTED = [
    ('arith::1', 3, 'n = a + b', 'n = (a - b)'),
    ('arith::2', 4, 'n *= 2', 'n //= 2'),
    ('bool-op::1', 6, 'if n > 3 and a:', 'if (n > 3 or a):'),
    ('compare::1', 6, 'if n > 3 and a:', 'if (n >= 3) and a:'),
    ('constant::1', 4, 'n *= 2', 'n *= (3)'),
    ('constant::2', 6, 'if n > 3 and a:', 'if n > (4) and a:'),
    ('constant::3', 8, "return 'no'", "return ('')"),
    ('negate::1', 6, 'if n > 3 and a:', 'if (not (n > 3 and a)):'),
    ('negate::2', 7, 'return not b', 'return (b)'),
    ('return-none::1', 7, 'return not b', 'return None'),
    ('return-none::2', 8, "return 'no'", 'return None'),
]


class Report:
    def __init__(self, text):
        self.lines = text.splitlines()
        self.mutants = {}
        self.summary = self.result = None
        for line in self.lines:
            if line.startswith('mutant '):
                match = MUTANT.match(line)
                if match is None:
                    raise AssertionError('malformed mutant line: ' + line)
                name, status, number, operator, digest, stage, by, reason = match.groups()
                self.mutants[name] = dict(status=status, line=int(number), operator=operator, digest=digest,
                                          stage=stage, by=by, reason=reason)
            elif line.startswith('summary '):
                self.summary = dict(item.split('=') for item in line.split()[1:])
            elif line.startswith('result: '):
                self.result = line[len('result: '):]

    def statuses(self):
        return {name: item['status'] for name, item in self.mutants.items()}

    def prefixed(self, prefix):
        return [line for line in self.lines if line.startswith(prefix)]


def snapshot(root):
    """Every file's bytes, mode, mtime and inode, the index bytes and the porcelain status."""
    entries = {}
    root = Path(root)
    for current, directories, names in os.walk(str(root)):
        directories.sort()
        if Path(current) == root:
            directories[:] = [name for name in directories if name != '.git']
        for name in sorted(names):
            path = Path(current) / name
            relative = path.relative_to(root).as_posix()
            info = path.lstat()
            reserved = '/variants/h' in '/' + relative or '/heldout/' in '/' + relative
            if stat.S_ISLNK(info.st_mode):
                content = 'link:' + os.readlink(str(path))
            elif reserved:
                content = None
            else:
                content = sha256(path.read_bytes())
            entries[relative] = (content, info.st_mode, info.st_mtime_ns, info.st_ino)
    index = root / '.git' / 'index'
    entries['.git/index'] = (sha256(index.read_bytes()), index.lstat().st_mtime_ns)
    status = subprocess.run(
        ['git', '--no-optional-locks', 'status', '--porcelain', '--', '.',
         ':(exclude,glob)eval/scenarios/*/variants/h*/**', ':(exclude,glob)docs/plans/*/heldout/**'],
        cwd=str(root), env=GIT_ENV, capture_output=True, text=True)
    entries['status'] = (status.returncode, status.stdout)
    return entries


FAKE_GIT = ('import json\nimport os\nimport sys\n'
            "with open(os.environ['MC_GIT_LOG'], 'a') as handle:\n"
            '    handle.write(json.dumps(sys.argv[1:]) + "\\n")\n'
            "os.execv(os.environ['MC_REAL_GIT'], [os.environ['MC_REAL_GIT']] + sys.argv[1:])\n")


def subcommand(call):
    index = 0
    while index < len(call):
        if call[index] in ('-C', '-c'):
            index += 2
        elif call[index].startswith('-'):
            index += 1
        else:
            return call[index]
    return None


class Fixture:
    def __init__(self, root, base):
        self.root = Path(root)
        self.base = base


class Run:
    def __init__(self, done):
        self.code = done.returncode
        self.out = done.stdout
        self.err = done.stderr
        self.report = Report(done.stdout)


class ToolCase(unittest.TestCase):
    def setUp(self):
        self.work = Path(os.path.realpath(tempfile.mkdtemp(prefix='mutation-case-')))
        self.addCleanup(shutil.rmtree, str(self.work), True)
        self.scratch = self.work / 'scratch'
        self.scratch.mkdir()
        self.count = 0

    def make(self, base, tree=None, executable=(), symlinks=None, locked=()):
        """Commit base, then stage the tree files over it, so the changes stay uncommitted."""
        self.count += 1
        root = self.work / ('repo%d' % self.count)
        root.mkdir()
        git(root, 'init', '-q')
        write(root, base)
        git(root, 'add', '-A')
        git(root, 'commit', '-q', '-m', 'base')
        fixture = Fixture(root, git(root, 'rev-parse', 'HEAD').strip())
        self.restage(fixture, tree or {}, executable, symlinks)
        if os.geteuid() != 0:
            for relative in locked:
                os.chmod(str(root / relative), 0)
        return fixture

    def restage(self, fixture, files, executable=(), symlinks=None):
        write(fixture.root, files)
        for relative in executable:
            os.chmod(str(fixture.root / relative), 0o755)
        for name, target in (symlinks or {}).items():
            os.symlink(target, str(fixture.root / name))
        git(fixture.root, 'add', '-A')

    def command(self, *arguments, env=None, timeout=600):
        environment = dict(GIT_ENV, TMPDIR=str(self.scratch))
        environment.update(env or {})
        done = subprocess.run([sys.executable, '-I', '-B', str(TOOL)] + [str(item) for item in arguments],
                              cwd=str(self.work), env=environment, capture_output=True, text=True, timeout=timeout)
        return Run(done)

    def run_tool(self, fixture, *extra, env=None, check=True):
        before = snapshot(fixture.root) if check else None
        run = self.command('--repo', fixture.root, '--base', fixture.base, *extra, env=env)
        if check:
            self.assertEqual(snapshot(fixture.root), before, 'the run changed the checkout')
            self.assertEqual(sorted(path.as_posix() for path in fixture.root.rglob('__pycache__')), [])
        return run

    def git_log(self):
        """Route every Git call of the tool through a logging wrapper; return (environment, log path)."""
        wrapper = self.work / 'fakebin'
        wrapper.mkdir(exist_ok=True)
        script = wrapper / 'git'
        script.write_text('#!%s\n%s' % (sys.executable, FAKE_GIT))
        os.chmod(str(script), 0o755)
        log = self.work / 'git.log'
        return {'PATH': str(wrapper) + os.pathsep + os.environ['PATH'], 'MC_GIT_LOG': str(log),
                'MC_REAL_GIT': shutil.which('git')}, log

    def git_calls(self, log, root=None):
        calls = [json.loads(item) for item in log.read_text().splitlines()] if log.exists() else []
        if root is None:
            return calls
        return [call for call in calls if '-C' in call and call[call.index('-C') + 1] == str(root)]

    def assert_one_error(self, run):
        self.assertEqual(run.code, 2, run.err)
        self.assertEqual(run.out, '')
        lines = run.err.splitlines()
        self.assertEqual(len(lines), 1, run.err)
        self.assertTrue(lines[0].startswith('error: '), lines[0])

    def justification_file(self, entries, schema='tackle-mutation-justifications/1', raw=None):
        path = self.work / 'justifications.json'
        path.write_text(raw if raw is not None else json.dumps({'schema': schema, 'entries': entries}))
        return path


class Statuses(ToolCase):
    def test_weak_test_leaves_survivors_until_each_branch_is_tested(self):
        """A mutant only a missing assertion lets live keeps the run red; a test per branch kills it."""
        fixture = self.make(CLAMP_FILES, {'pkg/mod.py': CLAMP})
        weak = self.run_tool(fixture)
        report = weak.report
        self.assertEqual(report.lines[0], 'mutation-check repo=%s base=%s workers=1' % (fixture.root, fixture.base))
        self.assertTrue(report.lines[1].startswith('copy files='), report.lines[1])
        self.assertEqual(sorted(report.mutants), sorted(CLAMP_IDS))
        self.assertEqual(list(report.mutants), sorted(report.mutants), 'mutants are printed in id order')
        survivors = {name for name, status in report.statuses().items() if status == 'survived'}
        self.assertEqual(survivors, CLAMP_WEAK_SURVIVORS)
        self.assertEqual({status for name, status in report.statuses().items() if name not in survivors},
                         {'killed'})
        killed = report.mutants['pkg/mod.py::clamp::return-none::3']
        self.assertEqual((killed['stage'], killed['line'], killed['operator']), ('1', 6, 'return-none'))
        self.assertEqual(killed['by'], 'eval/tests/unit/test_clamp.py::test_in_range')
        self.assertEqual(killed['digest'], digest12(CLAMP))
        self.assertEqual(report.summary, dict(mutants='10', killed='4', survived='6', justified='0',
                                              timeout='0', error='0'))
        self.assertEqual(report.lines[-2].split()[0], 'summary')
        self.assertEqual(report.lines[-1], 'result: complete')
        self.assertEqual(weak.code, 1)
        self.restage(fixture, {'eval/tests/unit/test_clamp.py': CLAMP_STRONG})
        strong = self.run_tool(fixture)
        self.assertEqual(set(strong.report.statuses().values()), {'killed'})
        self.assertEqual(strong.report.summary['killed'], '10')
        self.assertEqual(strong.report.lines[-1], 'result: complete')
        self.assertEqual(strong.code, 0, strong.out)
        self.assertEqual(strong.err, '')

    def test_equivalent_mutant_is_red_until_justified(self):
        """A person justifies an equivalent mutant with the printed digest; nothing excuses it otherwise."""
        fixture = self.make(ABS_FILES, {'pkg/absval.py': ABS})
        plain = self.run_tool(fixture)
        expected = {name: 'killed' for name in (
            'pkg/absval.py::abs_val::' + item for item in (
                'negate::1', 'constant::1', 'return-none::1', 'return-none::2'))}
        expected[ABS_EQUIVALENT] = 'survived'
        self.assertEqual(plain.report.statuses(), expected)
        self.assertEqual(plain.code, 1)
        self.assertEqual(plain.report.mutants[ABS_EQUIVALENT]['digest'], digest12(ABS))
        entry = {'mutant': ABS_EQUIVALENT, 'digest': digest12(ABS), 'reason': 'zero maps to zero either way'}
        excused = self.run_tool(fixture, '--justifications', self.justification_file([entry]))
        item = excused.report.mutants[ABS_EQUIVALENT]
        self.assertEqual((item['status'], item['reason']), ('justified', 'zero maps to zero either way'))
        self.assertEqual(excused.report.summary['justified'], '1')
        self.assertEqual(excused.report.summary['survived'], '0')
        self.assertEqual(excused.report.lines[-1], 'result: complete')
        self.assertEqual(excused.code, 0, excused.out)

    def test_justification_file_errors_exit_two(self):
        """A malformed justification file is an environment error, never a silent pass."""
        fixture = self.make(ABS_FILES, {'pkg/absval.py': ABS})
        good = {'mutant': ABS_EQUIVALENT, 'digest': digest12(ABS), 'reason': 'equivalent'}
        cases = {
            'empty reason': self.justification_file([dict(good, reason='')]),
            'blank reason': self.justification_file([dict(good, reason='   ')]),
            'invalid json': self.justification_file([], raw='{not json'),
            'other schema': self.justification_file([good], schema='other/1'),
            'missing digest': self.justification_file([{'mutant': ABS_EQUIVALENT, 'reason': 'equivalent'}]),
            'short digest': self.justification_file([dict(good, digest='abc')]),
            'not a list': self.justification_file(None, raw=json.dumps(
                {'schema': 'tackle-mutation-justifications/1', 'entries': {}})),
        }
        for label, path in cases.items():
            with self.subTest(label=label):
                self.assert_one_error(self.run_tool(fixture, '--justifications', path))
        with self.subTest(label='missing file'):
            self.assert_one_error(self.run_tool(fixture, '--justifications', self.work / 'absent.json'))

    def test_stale_justifications_never_excuse_a_survivor(self):
        """An id with no mutant, and an excuse for an older version of the function, only print a warning."""
        fixture = self.make(ABS_FILES, {'pkg/absval.py': ABS})
        unknown = 'pkg/absval.py::abs_val::compare::9'
        older = digest12(ABS_BASE)
        self.assertNotEqual(older, digest12(ABS))
        entries = [{'mutant': unknown, 'digest': digest12(ABS), 'reason': 'no such mutant'},
                   {'mutant': ABS_EQUIVALENT, 'digest': older, 'reason': 'older function'}]
        run = self.run_tool(fixture, '--justifications', self.justification_file(entries))
        self.assertEqual(run.report.prefixed('stale-justification'),
                         ['stale-justification ' + ABS_EQUIVALENT, 'stale-justification ' + unknown])
        self.assertEqual(run.report.mutants[ABS_EQUIVALENT]['status'], 'survived')
        self.assertEqual(run.code, 1)

    def test_timeout_is_not_a_kill_and_leaves_no_child_process(self):
        """A mutant that hangs is timed out with its whole process group and keeps the run incomplete."""
        fixture = self.make(LOOP_FILES, {'pkg/loop.py': LOOP})
        pids = self.work / 'pids.txt'
        run = self.run_tool(fixture, '--timeout', '3', env={'MC_PIDS': str(pids)})
        expected = {name: 'killed' for name in LOOP_IDS}
        expected[LOOP_HANG] = 'timeout'
        self.assertEqual(run.report.statuses(), expected)
        self.assertEqual(run.report.summary, dict(mutants='6', killed='5', survived='0', justified='0',
                                                  timeout='1', error='0'))
        self.assertEqual(run.report.lines[-1], 'result: incomplete (timeout)')
        self.assertEqual(run.code, 3)
        recorded = [int(item) for item in pids.read_text().split()]
        self.assertGreaterEqual(len(recorded), 4)
        deadline = time.time() + 15
        alive = recorded
        while alive and time.time() < deadline:
            alive = [pid for pid in recorded if self.alive(pid)]
            time.sleep(0.1)
        self.assertEqual(alive, [], 'a child or grandchild outlived the check')

    def alive(self, pid):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        return True

    def test_justified_timeout_keeps_the_run_incomplete(self):
        """A justification accounts for a timed-out mutant but the run still cannot close."""
        fixture = self.make(LOOP_FILES, {'pkg/loop.py': LOOP})
        entry = {'mutant': LOOP_HANG, 'digest': digest12(LOOP), 'reason': 'the loop is meant to hang'}
        run = self.run_tool(fixture, '--timeout', '3', '--justifications', self.justification_file([entry]))
        self.assertEqual(run.report.mutants[LOOP_HANG]['status'], 'justified')
        self.assertEqual(run.report.summary['timeout'], '0')
        self.assertEqual(run.report.summary['justified'], '1')
        self.assertEqual(run.report.lines[-1], 'result: incomplete (timeout)')
        self.assertEqual(run.code, 3)

    def test_survivor_outranks_timeout_in_exit_status(self):
        """Exit 1 for an unjustified survivor wins over exit 3 for a timeout."""
        both = LOOP + '\n\ndef identity(x):\n    return x\n'
        files = dict(LOOP_FILES)
        files['pkg/loop.py'] = LOOP_BASE + '\n\ndef identity(x):\n    return 0\n'
        files['eval/tests/unit/test_loop.py'] = LOOP_TEST.replace(
            'from pkg.loop import countdown', 'from pkg.loop import countdown, identity').rstrip('\n') + (
            '\n\n    def test_identity_is_called(self):\n        identity(1)\n')
        fixture = self.make(files, {'pkg/loop.py': both})
        run = self.run_tool(fixture, '--timeout', '3')
        statuses = run.report.statuses()
        self.assertEqual(statuses[LOOP_HANG], 'timeout')
        self.assertEqual(statuses['pkg/loop.py::identity::return-none::1'], 'survived')
        self.assertEqual(run.report.lines[-1], 'result: incomplete (timeout)')
        self.assertEqual(run.code, 1)

    def test_import_error_is_not_a_kill(self):
        """A mutant that only breaks a module at import is an error, never evidence a test caught it."""
        files = {'pkg/__init__.py': '', 'pkg/pick.py': PICK_BASE, 'eval/tests/unit/test_pick_import.py': PICK_IMPORT_TEST}
        fixture = self.make(files, {'pkg/pick.py': PICK})
        run = self.run_tool(fixture)
        self.assertEqual(run.report.statuses(), {'pkg/pick.py::pick::constant::1': 'error',
                                                 'pkg/pick.py::pick::return-none::1': 'killed'})
        self.assertEqual(run.report.lines[-1], 'result: incomplete (error)')
        self.assertEqual(run.code, 3)

    def test_import_error_continues_to_the_next_module(self):
        """A module that cannot import under a mutant does not hide a later module that fails a test."""
        files = {'pkg/__init__.py': '', 'pkg/pick.py': PICK_BASE, 'eval/tests/unit/test_pick_import.py': PICK_IMPORT_TEST,
                 'eval/tests/unit/test_pick_value.py': PICK_VALUE_TEST}
        fixture = self.make(files, {'pkg/pick.py': PICK})
        run = self.run_tool(fixture)
        mutants = run.report.mutants
        self.assertEqual(mutants['pkg/pick.py::pick::constant::1']['status'], 'killed')
        self.assertEqual(mutants['pkg/pick.py::pick::constant::1']['by'],
                         'eval/tests/unit/test_pick_value.py::test_second_item_is_not_taken')
        self.assertIn(mutants['pkg/pick.py::pick::return-none::1']['by'].split('::')[0],
                      ('eval/tests/unit/test_pick_import.py', 'eval/tests/unit/test_pick_value.py'))
        self.assertEqual(run.report.lines[-1], 'result: complete')
        self.assertEqual(run.code, 0)

    def test_cap_and_sample_make_the_run_incomplete(self):
        """A capped or sampled run can never exit 0, and the same seed keeps the same mutants."""
        fixture = self.make(CLAMP_FILES, {'pkg/mod.py': CLAMP, 'eval/tests/unit/test_clamp.py': CLAMP_STRONG})
        capped = self.run_tool(fixture, '--max-mutants', '1')
        self.assertEqual(list(capped.report.mutants), [sorted(CLAMP_IDS)[0]])
        self.assertEqual(capped.report.lines[-1], 'result: incomplete (capped)')
        self.assertEqual(capped.report.summary['mutants'], '1')
        self.assertEqual(capped.code, 3)
        expected = sorted(random.Random(7).sample(sorted(CLAMP_IDS), 2))
        first = self.run_tool(fixture, '--sample', '2', '--seed', '7')
        second = self.run_tool(fixture, '--sample', '2', '--seed', '7')
        self.assertEqual(list(first.report.mutants), expected)
        self.assertEqual(list(second.report.mutants), expected)
        self.assertEqual(first.report.lines[-1], 'result: incomplete (sampled)')
        self.assertEqual(first.code, 3)
        other = self.run_tool(fixture, '--sample', '2', '--seed', '8')
        self.assertEqual(list(other.report.mutants), sorted(random.Random(8).sample(sorted(CLAMP_IDS), 2)))
        both = self.command('--repo', fixture.root, '--base', fixture.base, '--max-mutants', '1', '--sample', '1')
        self.assert_one_error(both)

    def test_only_changed_functions_are_mutated(self):
        """Unchanged and merely reformatted functions, and test files, are never mutated."""
        base = {'pkg/__init__.py': '', 'eval/tests/unit/test_extra.py': unit(
            'from pkg.mod import changed_fn', '    def test_helper(self):\n        self.assertEqual(helper_value(), 2)\n'
        ).replace('class Cases', 'def helper_value():\n    return 1\n\n\nclass Cases'),
            'pkg/mod.py': ('def changed_fn(x):\n    return x + 2\n\n\ndef unchanged_weak(x):\n    return x\n\n\n'
                           'def only_reformatted(a, b):\n    return a + b\n'),
            'eval/tests/unit/test_mod.py': unit(
                'from pkg.mod import changed_fn, only_reformatted, unchanged_weak',
                '    def test_changed(self):\n        self.assertEqual(changed_fn(1), 2)\n'
                '\n    def test_calls_only(self):\n        unchanged_weak(1)\n        only_reformatted(1, 2)\n')}
        tree = {'pkg/mod.py': ('def changed_fn(x):\n    return x + 1\n\n\ndef unchanged_weak(x):\n    return x\n\n\n'
                               'def only_reformatted(a, b):\n    # reformatted only\n    return (a +\n            b)\n'),
                'eval/tests/unit/test_extra.py': base['eval/tests/unit/test_extra.py'].replace(
                    'return 1', 'return 2')}
        run = self.run_tool(self.make(base, tree))
        self.assertEqual(sorted(run.report.mutants), ['pkg/mod.py::changed_fn::%s' % name for name in (
            'arith::1', 'constant::1', 'return-none::1')])
        self.assertEqual(set(run.report.statuses().values()), {'killed'})
        self.assertEqual(run.report.prefixed('test-file-skipped'), ['test-file-skipped eval/tests/unit/test_extra.py'])
        self.assertEqual(run.code, 0)

    def test_return_none_mutant_needs_a_value_assertion(self):
        """A test that calls a function without checking its value cannot kill the return-none mutant."""
        files = {'pkg/__init__.py': '', 'pkg/ident.py': 'def identity(x):\n    return None\n',
                 'eval/tests/unit/test_ident.py': unit('from pkg.ident import identity', (
                     '    def test_calls(self):\n        identity(3)\n'))}
        fixture = self.make(files, {'pkg/ident.py': 'def identity(x):\n    return x\n'})
        weak = self.run_tool(fixture)
        self.assertEqual(weak.report.statuses(), {'pkg/ident.py::identity::return-none::1': 'survived'})
        self.assertEqual(weak.code, 1)
        self.restage(fixture, {'eval/tests/unit/test_ident.py': unit('from pkg.ident import identity', (
            '    def test_value(self):\n        self.assertEqual(identity(3), 3)\n'))})
        strong = self.run_tool(fixture)
        self.assertEqual(strong.report.statuses(), {'pkg/ident.py::identity::return-none::1': 'killed'})
        self.assertEqual(strong.code, 0)

    def test_comment_only_change_is_complete_with_no_mutants(self):
        """With no changed function there is nothing to mutate and the run is complete."""
        files = {'pkg/__init__.py': '', 'pkg/mod.py': 'def f(x):\n    return x + 1\n'}
        fixture = self.make(files, {'pkg/mod.py': '# a note\ndef f(x):\n    return x + 1\n'})
        run = self.run_tool(fixture)
        self.assertEqual(run.report.prefixed('summary'),
                         ['summary mutants=0 killed=0 survived=0 justified=0 timeout=0 error=0'])
        self.assertEqual(run.report.lines[-1], 'result: complete')
        self.assertEqual(run.code, 0)

    def test_sites_in_unchanged_nested_functions_are_not_mutated(self):
        """A mutant belongs to the innermost changed function that contains its site."""
        base = 'def outer(x):\n    def inner(y):\n        return y + 1\n    return inner(x) * 2\n'
        tree = base.replace('* 2', '* 3')
        files = {'pkg/__init__.py': '', 'pkg/nest.py': base, 'eval/tests/unit/test_nest.py': unit(
            'from pkg.nest import outer', '    def test_outer(self):\n        self.assertEqual(outer(2), 9)\n')}
        run = self.run_tool(self.make(files, {'pkg/nest.py': tree}))
        self.assertEqual(sorted(run.report.mutants), ['pkg/nest.py::outer::%s' % name for name in (
            'arith::1', 'constant::1', 'return-none::1')])
        self.assertFalse([name for name in run.report.mutants if 'inner' in name])
        self.assertEqual(set(run.report.statuses().values()), {'killed'})
        self.assertEqual(run.code, 0)

    def test_qualified_names_of_methods_and_async_functions(self):
        """Methods and coroutines are mutated under their qualified names."""
        base = ('class Box:\n    def __init__(self, value):\n        self.value = value\n\n'
                '    def get(self):\n        return None\n\n    async def aget(self):\n        return None\n')
        tree = base.replace('return None', 'return self.value')
        test = unit('import asyncio\n\nfrom pkg.box import Box', (
            '    def test_get(self):\n        self.assertEqual(Box(3).get(), 3)\n'
            '\n    def test_aget(self):\n        self.assertEqual(asyncio.run(Box(4).aget()), 4)\n'))
        files = {'pkg/__init__.py': '', 'pkg/box.py': base, 'eval/tests/unit/test_box.py': test}
        run = self.run_tool(self.make(files, {'pkg/box.py': tree}))
        self.assertEqual(run.report.statuses(), {'pkg/box.py::Box.get::return-none::1': 'killed',
                                                 'pkg/box.py::Box.aget::return-none::1': 'killed'})
        self.assertEqual(run.code, 0)

    def test_candidate_modules_must_name_the_script(self):
        """Only a test module that names the changed file as a token or an import can kill its mutants."""
        source = 'def inc(x):\n    return x + 1\n'
        loader = "import importlib\nmodule = importlib.import_module('pkg.' + 'mo' + 'd')\n"
        strong = ('\n\nclass Cases(unittest.TestCase):\n    def test_inc(self):\n'
                  '        self.assertEqual(module.inc(1), 2)\n')
        files = {'pkg/__init__.py': '', 'pkg/mod.py': 'def inc(x):\n    return x\n',
                 'eval/tests/unit/test_import_form.py': unit('from pkg.mod import inc', (
                     '    def test_not_none(self):\n        self.assertIsNotNone(inc(1))\n')),
                 'eval/tests/unit/test_unrelated.py': header(3) + loader + strong,
                 'eval/tests/unit/test_lookalike.py': header(3) + '# see pkg/remod.py\n' + loader + strong}
        fixture = self.make(files, {'pkg/mod.py': source})
        before = self.run_tool(fixture)
        self.assertEqual(before.report.statuses(), {
            'pkg/mod.py::inc::arith::1': 'survived', 'pkg/mod.py::inc::constant::1': 'survived',
            'pkg/mod.py::inc::return-none::1': 'killed'})
        self.assertEqual(before.code, 1)
        self.restage(fixture, {'eval/tests/unit/test_token.py': header(3) + '# covers pkg/mod.py\n' + loader + strong})
        after = self.run_tool(fixture)
        self.assertEqual(set(after.report.statuses().values()), {'killed'})
        self.assertEqual(after.report.mutants['pkg/mod.py::inc::arith::1']['by'].split('::')[0],
                         'eval/tests/unit/test_token.py')
        self.assertEqual(after.code, 0)


class Splicing(ToolCase):
    def test_mutated_text_of_every_operator(self):
        """Each operator replaces its node's range and nothing else; only expression nodes gain parentheses."""
        files = {'pkg/__init__.py': '', 'pkg/probe.py': PROBE_BASE, 'eval/run_suites.py': STUB,
                 'eval/stage2/test_stage2.py': unit('', '    def test_always(self):\n        self.assertTrue(True)\n',
                                                    depth=2)}
        fixture = self.make(files, {'pkg/probe.py': PROBE})
        log = self.work / 'stub.log'
        run = self.run_tool(fixture, env={'MC_STUB_LOG': str(log)})
        prefix = 'pkg/probe.py::probe::'
        self.assertEqual(list(run.report.mutants), [prefix + item[0] for item in PROBE_EXPECTED])
        for name, line, _, _ in PROBE_EXPECTED:
            self.assertEqual(run.report.mutants[prefix + name]['line'], line, name)
        self.assertEqual(set(run.report.statuses().values()), {'survived'})
        entries = [json.loads(item) for item in log.read_text().splitlines()]
        texts = [item['files']['pkg/probe.py'] for item in entries]
        self.assertEqual(len(texts), 2 + len(PROBE_EXPECTED))
        self.assertEqual(texts[0], PROBE)
        self.assertEqual(texts[2:], [PROBE.replace(old, new, 1) for _, _, old, new in PROBE_EXPECTED])
        for _, _, old, new in PROBE_EXPECTED:
            self.assertNotEqual(PROBE.replace(old, new, 1), PROBE)
            compile(PROBE.replace(old, new, 1), 'probe', 'exec')


class Stages(ToolCase):
    def stub_log(self, name='stub.log'):
        return [json.loads(item) for item in (self.work / name).read_text().splitlines()]

    def test_stage_two_runs_only_for_stage_one_survivors(self):
        """A mutant killed in the first stage never reaches the second; a survivor dies there."""
        fixture = self.make(flip_files(STAGE_TWO_KILLS), {'pkg/flip.py': FLIP})
        run = self.run_tool(fixture, env={'MC_STUB_LOG': str(self.work / 'stub.log')})
        mutants = run.report.mutants
        negated = mutants['pkg/flip.py::flip::negate::1']
        self.assertEqual((negated['status'], negated['stage'], negated['by']), ('killed', '2', 'eval/stage2'))
        first = mutants['pkg/flip.py::flip::return-none::1']
        self.assertEqual((first['status'], first['stage']), ('killed', '1'))
        self.assertEqual(first['by'], 'eval/tests/unit/test_flip.py::test_not_none')
        entries = self.stub_log()
        self.assertEqual([item['changed'] for item in entries], [['pkg/flip.py']] * 3)
        texts = [item['files']['pkg/flip.py'] for item in entries]
        self.assertEqual(texts[0], FLIP, 'first call is the unmutated baseline')
        self.assertTrue(texts[1].startswith(FLIP), 'second call is the neutral mutant')
        neutral = texts[1][len(FLIP):]
        self.assertTrue(neutral.startswith('#') and neutral.count('\n') == 1, repr(neutral))
        self.assertEqual(texts[2], FLIP.replace('not flag', '(flag)'), 'one call for the one survivor')
        self.assertEqual(run.report.lines[-1], 'result: complete')
        self.assertEqual(run.code, 0)

    def test_stage_two_unavailable_when_baseline_fails(self):
        """A second stage that fails on the unmutated copy gives no kill evidence and blocks completion."""
        failing = unit('from pkg.flip import flip', (
            '    def test_never(self):\n        self.assertEqual(flip(True), "never")\n'), depth=2)
        fixture = self.make(flip_files(failing), {'pkg/flip.py': FLIP})
        run = self.run_tool(fixture, env={'MC_STUB_LOG': str(self.work / 'stub.log')})
        self.assertEqual(run.report.statuses(), {'pkg/flip.py::flip::negate::1': 'survived',
                                                 'pkg/flip.py::flip::return-none::1': 'killed'})
        self.assertFalse([item for item in run.report.mutants.values() if item['stage'] == '2'])
        self.assertEqual(run.report.lines[-1], 'result: incomplete (stage2-unavailable)')
        self.assertEqual(run.code, 1)

    def test_stage_two_trusts_only_families_that_pass_both_baselines(self):
        """A byte-pinning family is excluded by name while a sound family still decides."""
        files = flip_files(STAGE_TWO_KILLS)
        files['eval/pinned/test_pinned.py'] = unit('', pinned_body('pkg/flip.py', FLIP), depth=2)
        fixture = self.make(files, {'pkg/flip.py': FLIP})
        run = self.run_tool(fixture)
        self.assertEqual(run.report.prefixed('stage2-excluded'), ['stage2-excluded eval/pinned pkg/flip.py'])
        negated = run.report.mutants['pkg/flip.py::flip::negate::1']
        self.assertEqual((negated['status'], negated['stage'], negated['by']), ('killed', '2', 'eval/stage2'))
        self.assertEqual(run.report.lines[-1], 'result: complete')
        self.assertEqual(run.code, 0)
        quiet = unit('from pkg.flip import flip', '    def test_always(self):\n        self.assertTrue(True)\n', depth=2)
        self.restage(fixture, {'eval/stage2/test_stage2.py': quiet})
        silent = self.run_tool(fixture)
        self.assertEqual(silent.report.mutants['pkg/flip.py::flip::negate::1']['status'], 'survived',
                         'a failure of an excluded family is no kill')
        self.assertEqual(silent.report.prefixed('stage2-excluded'), ['stage2-excluded eval/pinned pkg/flip.py'])
        self.assertEqual(silent.report.lines[-1], 'result: complete')
        self.assertEqual(silent.code, 1)

    def test_stage_two_has_its_own_timeout(self):
        """The second stage may outlast the per-child timeout; its own limit still applies."""
        fixture = self.make(flip_files(STAGE_TWO_KILLS), {'pkg/flip.py': FLIP})
        slow = {'MC_STUB_SLEEP': '4'}
        long = self.run_tool(fixture, '--timeout', '2', '--stage2-timeout', '60', env=slow)
        self.assertEqual(long.report.mutants['pkg/flip.py::flip::negate::1']['stage'], '2')
        self.assertEqual(long.report.lines[-1], 'result: complete')
        self.assertEqual(long.code, 0)
        short = self.run_tool(fixture, '--timeout', '60', '--stage2-timeout', '2', env=slow)
        self.assertEqual(short.report.mutants['pkg/flip.py::flip::negate::1']['status'], 'survived')
        self.assertEqual(short.report.lines[-1], 'result: incomplete (stage2-unavailable)')
        self.assertEqual(short.code, 1)

    def test_stage_two_unavailable_when_bytes_are_pinned(self):
        """A family that pins the file bytes fails on the neutral mutant, so it can never kill."""
        pinned = unit('', pinned_body('pkg/flip.py', FLIP), depth=2)
        fixture = self.make(flip_files(pinned), {'pkg/flip.py': FLIP})
        run = self.run_tool(fixture, env={'MC_STUB_LOG': str(self.work / 'stub.log')})
        self.assertEqual(run.report.statuses()['pkg/flip.py::flip::negate::1'], 'survived')
        self.assertFalse([item for item in run.report.mutants.values() if item['stage'] == '2'])
        self.assertEqual(run.report.lines[-1], 'result: incomplete (stage2-unavailable)')
        self.assertEqual(run.code, 1)
        self.assertEqual(len(self.stub_log()), 2, 'baseline and neutral mutant only')

    def test_baseline_and_byte_pinning_modules_give_no_kill_evidence(self):
        """A module that fails unmutated, or fails on any byte change, never counts as a kill."""
        source = 'def inc(x):\n    return x + 1\n'
        files = {'pkg/__init__.py': '', 'pkg/mod.py': 'def inc(x):\n    return x\n',
                 'eval/tests/unit/test_a_weak.py': unit('from pkg.mod import inc', (
                     '    def test_not_none(self):\n        self.assertIsNotNone(inc(1))\n')),
                 'eval/tests/unit/test_b_failing.py': unit('from pkg.mod import inc', (
                     '    def test_broken(self):\n        self.assertEqual(inc(1), 2)\n        self.fail("broken")\n')),
                 'eval/tests/unit/test_c_pinned.py': unit('from pkg.mod import inc', pinned_body('pkg/mod.py', source))}
        fixture = self.make(files, {'pkg/mod.py': source})
        run = self.run_tool(fixture)
        self.assertEqual(run.report.prefixed('baseline-excluded'),
                         ['baseline-excluded eval/tests/unit/test_b_failing.py'])
        self.assertEqual(run.report.prefixed('byte-sensitive-excluded'),
                         ['byte-sensitive-excluded eval/tests/unit/test_c_pinned.py pkg/mod.py'])
        self.assertEqual(run.report.statuses(), {
            'pkg/mod.py::inc::arith::1': 'survived', 'pkg/mod.py::inc::constant::1': 'survived',
            'pkg/mod.py::inc::return-none::1': 'killed'})
        self.assertEqual(run.report.mutants['pkg/mod.py::inc::return-none::1']['by'].split('::')[0],
                         'eval/tests/unit/test_a_weak.py')
        self.assertEqual(run.code, 1)


class Isolation(ToolCase):
    def tracked(self, fixture):
        output = subprocess.run(['git', '--no-optional-locks', 'ls-files', '-z'], cwd=str(fixture.root), env=GIT_ENV,
                                capture_output=True).stdout
        return [item.decode() for item in output.split(b'\0') if item]

    def kept(self, run):
        paths = [item.split(' ', 1)[1] for item in run.report.prefixed('copy-kept ')]
        return [Path(item) for item in paths]

    def inside(self, path, parent):
        path, parent = os.path.realpath(str(path)), os.path.realpath(str(parent))
        return path == parent or path.startswith(parent + os.sep)

    def test_git_in_the_copy_starts_no_background_maintenance(self):
        """No detached garbage collection may outlive the run or rewrite a removed copy."""
        fixture = self.make(CLAMP_FILES, {'pkg/mod.py': CLAMP})
        environment, log = self.git_log()
        run = self.run_tool(fixture, '--max-mutants', '1', env=environment)
        self.assertEqual(run.report.lines[-1], 'result: incomplete (capped)')
        calls = [call for call in self.git_calls(log) if subcommand(call) in ('init', 'add', 'commit')]
        self.assertGreaterEqual(len(calls), 3)
        for call in calls:
            self.assertIn('gc.auto=0', call)
            self.assertIn('maintenance.auto=false', call)
        self.assertEqual(sorted(path.name for path in self.scratch.iterdir()), [], 'something outlived the run')

    def test_child_temporary_directory_lies_outside_the_copy(self):
        """Children write their temporary files in the worker area, never in the copy."""
        record = self.work / 'tmpdirs.txt'
        probe = (header(3) + 'import os\nimport tempfile\n\nfrom pkg.mod import clamp\n\n'
                 "with open(os.environ['MC_TMP_OUT'], 'a') as handle:\n"
                 "    handle.write('%s\\n%s\\n' % (tempfile.gettempdir(), ROOT))\n\n\n"
                 'class Cases(unittest.TestCase):\n    def test_in_range(self):\n'
                 '        self.assertEqual(clamp(5, 0, 10), (5, False))\n')
        files = dict(CLAMP_FILES, **{'eval/tests/unit/test_clamp.py': probe})
        fixture = self.make(files, {'pkg/mod.py': CLAMP})
        self.run_tool(fixture, '--max-mutants', '1', env={'MC_TMP_OUT': str(record)})
        lines = record.read_text().splitlines()
        self.assertGreaterEqual(len(lines), 4)
        for temporary, copy in zip(lines[0::2], lines[1::2]):
            temporary, copy = os.path.realpath(temporary), os.path.realpath(copy)
            area = os.path.dirname(copy)
            self.assertTrue(temporary.startswith(area + os.sep), (temporary, area))
            self.assertFalse(temporary == copy or temporary.startswith(copy + os.sep), (temporary, copy))

    def test_copy_is_real_and_skips_symlinks(self):
        """The worker copy holds regular files with their modes, no symlink and no bytecode, outside the checkout."""
        files = dict(CLAMP_FILES, **{'bin/tool.sh': '#!/bin/sh\nexit 0\n'})
        fixture = self.make(files, {'pkg/mod.py': CLAMP}, executable=['bin/tool.sh'],
                            symlinks={'link.py': 'pkg/mod.py'})
        run = self.run_tool(fixture, '--keep-copy')
        expected = len(self.tracked(fixture)) - 1
        self.assertEqual(run.report.lines[1], 'copy files=%d reserved-excluded=0 symlinks-skipped=1' % expected)
        self.assertFalse([name for name in run.report.mutants if name.startswith('link.py')])
        copies = self.kept(run)
        self.assertEqual(len(copies), 1)
        copy = copies[0]
        self.assertTrue(copy.is_dir())
        self.assertFalse(self.inside(copy, fixture.root))
        self.assertTrue((copy / '.git').is_dir())
        for current, directories, names in os.walk(str(copy)):
            for name in directories + names:
                self.assertFalse(os.path.islink(os.path.join(current, name)), name)
                self.assertFalse(name.endswith('.pyc') or name == '__pycache__', name)
        self.assertFalse(os.path.lexists(str(copy / 'link.py')))
        self.assertTrue(os.access(str(copy / 'bin/tool.sh'), os.X_OK))
        self.assertEqual((copy / 'pkg/mod.py').read_bytes(), CLAMP.encode(), 'the copy ends with the original bytes')

    def test_checkout_is_never_modified_by_a_run(self):
        """Files, modes, mtimes, the index bytes and the status stay equal; no bytecode lands in the checkout."""
        fixture = self.make(CLAMP_FILES, {'pkg/mod.py': CLAMP})
        before = snapshot(fixture.root)
        environment, log = self.git_log()
        for arguments in ((), ('--keep-copy', '--workers', '2')):
            run = self.run_tool(fixture, *arguments, check=False, env=environment)
            self.assertEqual(sorted(run.report.mutants), sorted(CLAMP_IDS), 'the runs really mutated')
            self.assertEqual(run.code, 1)
        self.assertEqual(snapshot(fixture.root), before)
        calls = self.git_calls(log, fixture.root)
        self.assertTrue(calls)
        for call in calls:
            self.assertIn('--no-optional-locks', call, 'a Git call on the checkout may rewrite the index')
        self.assertEqual(sorted(path.as_posix() for path in fixture.root.rglob('__pycache__')), [])
        self.assertEqual(sorted(path.as_posix() for path in fixture.root.rglob('*.pyc')), [])

    def test_reserved_paths_are_never_opened_or_copied(self):
        """Held-out paths are excluded without being opened, even when unreadable; lookalikes are mutated."""
        secret = 'def secret(x):\n    return x\n'
        visible = 'def visible(x):\n    return x\n'
        loader = ("import importlib.util\nspec = importlib.util.spec_from_file_location(\n"
                  "    'oracle_check', ROOT / 'eval/scenarios/s99/variants/dx/oracle/check.py')\n"
                  'module = importlib.util.module_from_spec(spec)\nspec.loader.exec_module(module)\n')
        test = header(3) + loader + ('\n\nclass Cases(unittest.TestCase):\n    def test_visible(self):\n'
                                     '        self.assertEqual(module.visible(1), 2)\n')
        base = {'pkg/__init__.py': '', 'eval/tests/unit/test_visible.py': test,
                'eval/scenarios/s99/variants/h1/oracle/check.py': secret,
                'docs/plans/x/heldout/y.py': secret,
                'eval/scenarios/s99/variants/dx/oracle/check.py': visible}
        reserved = ['eval/scenarios/s99/variants/h1/oracle/check.py', 'docs/plans/x/heldout/y.py']
        tree = {name: 'def %s(x):\n    return x + 1\n' % ('visible' if 'dx' in name else 'secret') for name in
                reserved + ['eval/scenarios/s99/variants/dx/oracle/check.py']}
        fixture = self.make(base, tree, locked=reserved)
        environment, log = self.git_log()
        run = self.run_tool(fixture, '--keep-copy', env=environment)
        for call in self.git_calls(log, fixture.root):
            if subcommand(call) in ('status', 'diff'):
                for marker in ('variants/h', 'heldout'):
                    self.assertTrue([item for item in call if item.startswith(':(exclude') and marker in item],
                                    'Git could open a reserved path: %r' % (call,))
        self.assertEqual(run.err, '')
        self.assertEqual(run.code, 0, run.out)
        expected = len(self.tracked(fixture)) - 2
        self.assertEqual(run.report.lines[1], 'copy files=%d reserved-excluded=2 symlinks-skipped=0' % expected)
        self.assertNotIn('variants/h', run.out)
        self.assertNotIn('heldout', run.out)
        self.assertEqual(sorted(run.report.mutants), ['eval/scenarios/s99/variants/dx/oracle/check.py::visible::%s' % name
                                                      for name in ('arith::1', 'constant::1', 'return-none::1')])
        copy = self.kept(run)[0]
        for name in reserved:
            self.assertFalse(os.path.lexists(str(copy / name)), name)
        self.assertTrue((copy / 'eval/scenarios/s99/variants/dx/oracle/check.py').is_file())

    def test_temporary_directory_inside_the_repository_is_refused(self):
        """A TMPDIR inside the checkout would let a copy or a child write there, so the run refuses it."""
        fixture = self.make(CLAMP_FILES, {'pkg/mod.py': CLAMP})
        inside = fixture.root / 'scratch'
        inside.mkdir()
        environment, log = self.git_log()
        run = self.run_tool(fixture, env=dict(environment, TMPDIR=str(inside)))
        self.assert_one_error(run)
        self.assertEqual(list(inside.iterdir()), [])
        self.assertEqual([call for call in self.git_calls(log) if subcommand(call) == 'init'], [],
                         'a copy was started before the refusal')

    def test_workers_do_not_change_the_report(self):
        """Two workers print the same report as one and each builds its own copy."""
        fixture = self.make(CLAMP_FILES, {'pkg/mod.py': CLAMP})
        one = self.run_tool(fixture, '--keep-copy')
        two = self.run_tool(fixture, '--keep-copy', '--workers', '2')

        def normalized(run):
            return [re.sub(r' workers=\d+$', '', item) for item in run.report.lines if not item.startswith('copy-kept ')]
        self.assertEqual(two.report.lines[0].split()[-1], 'workers=2')
        self.assertEqual(normalized(two), normalized(one))
        copies = self.kept(two)
        self.assertEqual(len(copies), 2)
        self.assertEqual(len({str(item) for item in copies}), 2)
        for copy in copies:
            self.assertTrue((copy / 'pkg/mod.py').is_file())
            self.assertFalse(self.inside(copy, fixture.root))
        self.assertEqual(two.code, 1)


SCENARIO = 'eval/scenarios/s98/variants/v1/oracle/check.py'
SCENARIO_TWO = 'eval/scenarios/s98/variants/v2/oracle/check.py'
FIXTURE_MODULE = 'eval/scenarios/s98/variants/v1/input/fixture/pkg/mod.py'
FIXTURE_SIBLING = 'eval/scenarios/s98/variants/v1/input/fixture/pkg/other.py'
DECOY = 'eval/scenarios/s99/variants/h1/oracle/check.py'
RELEVANCE = 'maintaining/mutation_relevance.json'
RELEVANCE_SCHEMA = 'tackle-mutation-relevance/1'
STAGE_TWO_DIR = 'eval/stage2/'
CASES_MODULE = 'eval/tests/unit/test_cases.py'

BOX_BASE = 'def flip(box, flag):\n    box.append(flag)\n'
BOX = 'def flip(box, flag):\n    box.append(not flag)\n'
MARK_BASE = 'def mark(box, flag):\n    box.append(flag)\n'
MARK = 'def mark(box, flag):\n    box.append(not flag)\n'
INC_BASE = 'def inc(x):\n    return x\n'
INC = 'def inc(x):\n    return x + 1\n'
FAILING_RUNNER = 'import sys\nsys.exit(3)\n'
LOGGED = "import os\n\nwith open(os.environ['MC_LOG'], 'a') as handle:\n    handle.write(os.path.basename(__file__) + '\\n')\n"


def loaded(*pairs, hide=False):
    """Source that loads modules by file path; with hide, the file name never appears as one token."""
    text = ('import importlib.util\n\n\ndef load(name, relative):\n'
            '    spec = importlib.util.spec_from_file_location(name, ROOT / relative)\n'
            '    module = importlib.util.module_from_spec(spec)\n    spec.loader.exec_module(module)\n'
            '    return module\n\n\n')
    for variable, relative in pairs:
        where = '%r + %r' % (relative[:-4], relative[-4:]) if hide else repr(relative)
        text += '%s = load(%r, %s)\n' % (variable, variable, where)
    return text


def hidden_pin(relative, source):
    """A byte pin whose text never holds the pinned file name as one token."""
    return ('    def test_source_bytes(self):\n        data = (ROOT / (%r + %r)).read_bytes()\n'
            '        self.assertEqual(hashlib.sha256(data).hexdigest(), %r)\n' % (relative[:-4], relative[-4:],
                                                                                 sha256(source)))


def flips(variable, exact, function='flip', name='test_flips'):
    check = 'self.assertEqual(box, [False])' if exact else 'self.assertEqual(len(box), 1)'
    return ('    def test_%s(self):\n        box = []\n        %s.%s(box, True)\n        %s\n'
            % (name[len('test_'):], variable, function, check))


def stage_unit(imports, body):
    return unit(imports, body, depth=2)


DECOY_READER = stage_unit(loaded(('one', SCENARIO)), (
    '    def test_flips(self):\n        self.assertTrue((ROOT / %r).read_text())\n        box = []\n'
    '        one.flip(box, True)\n        self.assertEqual(box, [False])\n' % DECOY))
BROKEN_UNIT = stage_unit('', '    def test_flips(self):\n        self.fail("broken")\n')


FAMILY_STUB = STUB.replace("('eval/stage2', 'eval/pinned')", "('eval/stage2', 'eval/tests/unit')")
TEST_DIR = 'eval/tests/unit/'


class ScenarioReach(ToolCase):
    def reach(self, exact):
        """One scenario oracle with a decoy reader, a broken module, a stem-selected module and a decider.

        The runner reports two families. The first holds the reader, a module that fails on the unmutated bytes
        only, the decider, a helper and a notes file.
        The second holds the stem-selected module that stage one already ran and a broken module.
        """
        files = {'eval/run_suites.py': FAMILY_STUB, DECOY: 'VALUE = 1\n', SCENARIO: BOX_BASE,
                 STAGE_TWO_DIR + 'test_reader.py': DECOY_READER, STAGE_TWO_DIR + 'helper.py': 'VALUE = 1\n',
                 STAGE_TWO_DIR + 'test_notes.txt': 'notes\n',
                 STAGE_TWO_DIR + 'test_changed.py': stage_unit('', (
                     '    def test_differs(self):\n        self.assertNotEqual((ROOT / %r).read_text(), %r)\n'
                     % (SCENARIO, BOX))),
                 STAGE_TWO_DIR + 'test_independent.py': stage_unit(loaded(('one', SCENARIO)), flips('one', exact)),
                 TEST_DIR + 'test_stem.py': unit(loaded(('one', SCENARIO)), flips('one', False)),
                 TEST_DIR + 'test_late.py': unit('', '    def test_flips(self):\n        self.fail("broken")\n')}
        return self.make(files, {SCENARIO: BOX}, locked=[DECOY])

    def assert_quiet(self, run, fixture):
        self.assertEqual(run.err, '')
        for name in ('variants/h', 'heldout', 'PermissionError'):
            self.assertNotIn(name, run.out)
        if os.geteuid() != 0:
            self.assertEqual(stat.S_IMODE((fixture.root / DECOY).stat().st_mode), 0)

    def test_unit_that_reads_an_excluded_file_never_decides_a_scenario_mutant(self):
        """A module that fails the unmutated copy stays named and excluded while an independent module decides."""
        key = SCENARIO + '::flip::negate::1'
        excluded = ['stage2-unit-excluded %stest_changed.py %s' % (STAGE_TWO_DIR, SCENARIO),
                    'stage2-unit-excluded %stest_reader.py %s' % (STAGE_TWO_DIR, SCENARIO),
                    'stage2-unit-excluded %stest_late.py %s' % (TEST_DIR, SCENARIO)]
        families = ['stage2-excluded eval/stage2 ' + SCENARIO, 'stage2-excluded eval/tests/unit ' + SCENARIO]
        strong = self.reach(True)
        killed = self.run_tool(strong, '--keep-copy')
        mutant = killed.report.mutants[key]
        self.assertEqual((mutant['status'], mutant['stage']), ('killed', '2'))
        self.assertEqual(mutant['by'].split('::')[0], STAGE_TWO_DIR + 'test_independent.py')
        self.assertEqual(killed.report.prefixed('stage2-unit-excluded'), excluded)
        self.assertEqual(killed.report.prefixed('stage2-excluded'), families)
        self.assertEqual(killed.report.prefixed('stage2-trusted'),
                         ['stage2-trusted %s %stest_independent.py' % (SCENARIO, STAGE_TWO_DIR)])
        self.assertEqual(killed.report.lines[-1], 'result: complete')
        self.assertEqual(killed.code, 0)
        self.assert_quiet(killed, strong)
        copy = Path(killed.report.prefixed('copy-kept ')[0].split(' ', 1)[1])
        self.assertFalse(os.path.lexists(str(copy / DECOY)))
        self.assertEqual(killed.report.lines[1], 'copy files=%d reserved-excluded=1 symlinks-skipped=0' % (
            len(git(strong.root, 'ls-files').split()) - 1))
        weak = self.reach(False)
        quiet = self.run_tool(weak)
        self.assertEqual(quiet.report.mutants[key]['status'], 'survived')
        self.assertFalse([item for item in quiet.report.mutants.values() if item['stage'] == '2'],
                         'the failing family verdict is no kill')
        self.assertEqual(quiet.report.prefixed('stage2-unit-excluded'), excluded)
        self.assertEqual(quiet.report.lines[-1], 'result: complete')
        self.assertEqual(quiet.code, 1)
        self.assert_quiet(quiet, weak)

    def two_paths(self, exact):
        """Two scenario oracles; one family holds an independent module and one byte pin per oracle."""
        body = flips('one', exact) + '\n' + flips('two', exact, 'mark', 'test_marks')
        files = {'eval/run_suites.py': STUB, SCENARIO: BOX_BASE, SCENARIO_TWO: MARK_BASE,
                 STAGE_TWO_DIR + 'test_independent.py': stage_unit(loaded(('one', SCENARIO), ('two', SCENARIO_TWO)), body),
                 STAGE_TWO_DIR + 'test_pin_one.py': stage_unit('', pinned_body(SCENARIO, BOX)),
                 STAGE_TWO_DIR + 'test_pin_two.py': stage_unit('', pinned_body(SCENARIO_TWO, MARK))}
        return self.make(files, {SCENARIO: BOX, SCENARIO_TWO: MARK})

    def test_byte_pin_is_excluded_per_unit_and_path(self):
        """A module that pins one oracle's bytes is excluded for that oracle only; the others still decide."""
        first, second = SCENARIO + '::flip::negate::1', SCENARIO_TWO + '::mark::negate::1'
        killed = self.run_tool(self.two_paths(True))
        self.assertEqual(killed.report.statuses(), {first: 'killed', second: 'killed'})
        for name in (first, second):
            item = killed.report.mutants[name]
            self.assertEqual((item['stage'], item['by'].split('::')[0]), ('2', STAGE_TWO_DIR + 'test_independent.py'))
        pins = ['stage2-unit-excluded %stest_pin_one.py %s' % (STAGE_TWO_DIR, SCENARIO),
                'stage2-unit-excluded %stest_pin_two.py %s' % (STAGE_TWO_DIR, SCENARIO_TWO)]
        self.assertEqual(killed.report.prefixed('stage2-unit-excluded'), pins)
        self.assertEqual(killed.report.prefixed('stage2-trusted'), [
            'stage2-trusted %s %stest_independent.py,%stest_pin_two.py' % (SCENARIO, STAGE_TWO_DIR, STAGE_TWO_DIR),
            'stage2-trusted %s %stest_independent.py,%stest_pin_one.py' % (SCENARIO_TWO, STAGE_TWO_DIR, STAGE_TWO_DIR)])
        self.assertEqual(killed.report.lines[-1], 'result: complete')
        self.assertEqual(killed.code, 0)
        quiet = self.run_tool(self.two_paths(False))
        self.assertEqual(quiet.report.statuses(), {first: 'survived', second: 'survived'})
        self.assertFalse([item for item in quiet.report.mutants.values() if item['stage'] == '2'],
                         'a pin of the other oracle and the family verdict are no kill')
        self.assertEqual(quiet.report.prefixed('stage2-unit-excluded'), pins)
        self.assertEqual(quiet.report.lines[-1], 'result: complete')
        self.assertEqual(quiet.code, 1)

    def unavailable(self, path, kind):
        """A fixture whose second stage cannot give kill evidence for the path, in the way the kind says."""
        files = {'eval/run_suites.py': STUB, path: BOX_BASE, DECOY: 'VALUE = 1\n'}
        bodies = {'baseline': BROKEN_UNIT, 'pinned': stage_unit('', pinned_body(path, BOX)),
                  'decoy': DECOY_READER.replace(repr(SCENARIO), repr(path)), 'runner': BROKEN_UNIT}
        for name in ('test_first.py', 'test_second.py'):
            files[STAGE_TWO_DIR + name] = bodies[kind]
        if kind == 'runner':
            files['eval/run_suites.py'] = FAILING_RUNNER
        return self.make(files, {path: BOX}, locked=[DECOY])

    def test_stage_two_stays_unavailable_when_no_unit_can_give_evidence(self):
        """With no usable unit the survivor stays and the run stays incomplete, on a scenario path and a plain one."""
        for path in (SCENARIO, 'pkg/mod.py'):
            key = path + '::flip::negate::1'
            for kind in ('baseline', 'pinned', 'decoy', 'runner'):
                with self.subTest(path=path, kind=kind):
                    run = self.run_tool(self.unavailable(path, kind))
                    self.assertEqual(run.report.mutants[key]['status'], 'survived')
                    self.assertFalse([item for item in run.report.mutants.values() if item['stage'] == '2'])
                    self.assertEqual(run.report.prefixed('stage2-trusted'), [])
                    self.assertEqual(run.report.lines[-1], 'result: incomplete (stage2-unavailable)')
                    self.assertEqual(run.code, 1)
            with self.subTest(path=path, kind='no runner'):
                run = self.run_tool(self.make({path: BOX_BASE}, {path: BOX}))
                self.assertEqual(run.report.mutants[key]['status'], 'survived')
                self.assertEqual(run.report.lines[-1], 'result: complete')
                self.assertEqual(run.code, 1)

    def entry(self, source, tests, reason='the listed module asserts the values of the source'):
        return {'source': source, 'tests': tests, 'reason': reason}

    def mapped(self, entries, tests, siblings=BOX_BASE, executable=()):
        files = {FIXTURE_MODULE: BOX_BASE, FIXTURE_SIBLING: siblings}
        files.update(tests)
        tree = {FIXTURE_MODULE: BOX, FIXTURE_SIBLING: BOX,
                RELEVANCE: json.dumps({'schema': RELEVANCE_SCHEMA, 'entries': entries})}
        return self.make(files, tree, executable=executable)

    def values_module(self, exact=True):
        body = flips('one', exact) + '\n' + flips('two', exact, name='test_sibling_flips')
        return {CASES_MODULE: unit(loaded(('one', FIXTURE_MODULE), ('two', FIXTURE_SIBLING), hide=True), body)}

    def test_mapped_fixture_module_is_checked_by_its_declared_test_only(self):
        """A fixture module reaches the test that exercises it through an entry; its sibling never does."""
        weak = {'eval/tests/unit/test_weak.py': unit(loaded(('one', FIXTURE_MODULE)), flips('one', False))}
        tests = dict(self.values_module(), **weak)
        mine, other = FIXTURE_MODULE + '::flip::negate::1', FIXTURE_SIBLING + '::flip::negate::1'
        run = self.run_tool(self.mapped([self.entry(FIXTURE_MODULE, [CASES_MODULE])], tests,
                                        executable=[FIXTURE_MODULE, CASES_MODULE]))
        self.assertEqual(run.report.statuses(), {mine: 'killed', other: 'survived'})
        self.assertEqual((run.report.mutants[mine]['stage'], run.report.mutants[mine]['by']),
                         ('1', CASES_MODULE + '::test_flips'))
        self.assertEqual(run.code, 1)
        removed = self.run_tool(self.mapped([], tests))
        self.assertEqual(removed.report.statuses(), {mine: 'survived', other: 'survived'})
        self.assertEqual(removed.code, 1)

    def test_mapping_adds_to_the_stem_selection_and_runs_each_module_once(self):
        """A stem-selected module keeps its kills, a mapped module adds its own and no module runs twice."""
        key = FIXTURE_MODULE + '::flip::negate::1'
        log = self.work / 'runs.log'
        both, mapped, stem = ('eval/tests/unit/test_%s.py' % name for name in ('both', 'mapped', 'stem'))
        listed = [self.entry(FIXTURE_MODULE, [both, mapped])]
        for label, mapped_exact, stem_exact, killer in (('mapped decides', True, False, mapped),
                                                        ('stem decides', False, True, stem)):
            with self.subTest(label=label):
                tests = {both: unit(loaded(('one', FIXTURE_MODULE)) + LOGGED, flips('one', False)),
                         mapped: unit(loaded(('one', FIXTURE_MODULE), hide=True), flips('one', mapped_exact)),
                         stem: unit(loaded(('one', FIXTURE_MODULE)), flips('one', stem_exact))}
                if log.exists():
                    log.unlink()
                run = self.run_tool(self.mapped(listed, tests), env={'MC_LOG': str(log)})
                self.assertEqual(run.report.mutants[key]['by'].split('::')[0], killer)
                runs = log.read_text().splitlines()
                self.assertEqual(set(runs), {'test_both.py'})
                self.assertIn(len(runs), (2, 3), 'baseline and byte screen once each, the mutant at most once')
        plain = self.run_tool(self.mapped([], tests), env={'MC_LOG': str(log)})
        self.assertEqual(plain.report.mutants[key]['by'].split('::')[0], stem)

    def test_mapped_modules_pass_the_same_screens_as_selected_ones(self):
        """A mapped module that fails unmutated, pins the bytes or breaks at import never counts as a kill."""
        names = ('eval/tests/unit/test_broken.py', 'eval/tests/unit/test_pinned.py', 'eval/tests/unit/test_importing.py')
        tests = {
            names[0]: unit(loaded(('one', FIXTURE_MODULE), hide=True),
                           '    def test_inc(self):\n        self.assertEqual(one.inc(1), 3)\n'),
            names[1]: unit('', hidden_pin(FIXTURE_MODULE, INC)),
            names[2]: unit(loaded(('one', FIXTURE_MODULE), hide=True) + 'assert one.inc(1) == 2\n',
                           '    def test_loaded(self):\n        self.assertTrue(one)\n')}
        files = dict({FIXTURE_MODULE: INC_BASE}, **tests)
        tree = {FIXTURE_MODULE: INC, RELEVANCE: json.dumps(
            {'schema': RELEVANCE_SCHEMA, 'entries': [self.entry(FIXTURE_MODULE, list(names))]})}
        run = self.run_tool(self.make(files, tree))
        self.assertEqual(run.report.prefixed('baseline-excluded'), ['baseline-excluded ' + names[0]])
        self.assertEqual(run.report.prefixed('byte-sensitive-excluded'),
                         ['byte-sensitive-excluded %s %s' % (names[1], FIXTURE_MODULE)])
        self.assertEqual(sorted(run.report.mutants), [FIXTURE_MODULE + '::inc::%s' % name for name in (
            'arith::1', 'constant::1', 'return-none::1')])
        self.assertEqual(set(run.report.statuses().values()), {'error'})
        self.assertEqual(run.report.summary, dict(mutants='3', killed='0', survived='0', justified='0',
                                                  timeout='0', error='3'))
        self.assertEqual(run.report.lines[-1], 'result: incomplete (error)')
        self.assertEqual(run.code, 3)

    def test_mapping_errors_exit_two_and_write_nothing(self):
        """A bad mapping is an input error: one line, an empty stdout, no reserved name and no written file."""
        files = {FIXTURE_MODULE: BOX_BASE, FIXTURE_SIBLING: BOX, DECOY: 'VALUE = 1\n', 'pkg/helper.py': 'VALUE = 1\n',
                 'eval/stage2/test_extra.py': stage_unit('', '    def test_ok(self):\n        self.assertTrue(True)\n'),
                 'eval/tests/unit/test_gone.py': unit('', '    def test_ok(self):\n        self.assertTrue(True)\n')}
        files.update(self.values_module())
        fixture = self.make(files, {FIXTURE_MODULE: BOX}, locked=[DECOY],
                            symlinks={'eval/tests/unit/test_link.py': 'test_cases.py'})
        write(fixture.root, {'pkg/untracked.py': 'VALUE = 1\n', 'eval/tests/unit/test_untracked.py': 'VALUE = 1\n'})
        os.unlink(str(fixture.root / 'eval/tests/unit/test_gone.py'))
        good = self.entry(FIXTURE_MODULE, [CASES_MODULE])

        def mapping(*entries, schema=RELEVANCE_SCHEMA):
            return json.dumps({'schema': schema, 'entries': list(entries)})

        source = 'names a source that is not a tracked regular file'
        member = 'names a test that is not a tracked test module'
        schema = 'the relevance file has another schema'

        def entry_error(number, text):
            return 'error: relevance entry %d %s' % (number, text)

        bad = {
            'invalid json': ('{not json', None), 'not an object': ('[]', 'error: ' + schema),
            'other schema': (mapping(good, schema='other/1'), 'error: ' + schema),
            'no entry list': (json.dumps({'schema': RELEVANCE_SCHEMA, 'entries': {}}),
                              'error: the relevance file has no entry list'),
            'entry not an object': (mapping('text'), entry_error(1, 'is not an object')),
            'untracked source': (mapping(self.entry('pkg/untracked.py', [CASES_MODULE])), entry_error(1, source)),
            'missing source': (mapping(self.entry('pkg/absent.py', [CASES_MODULE])), entry_error(1, source)),
            'reserved source': (mapping(self.entry(DECOY, [CASES_MODULE])), entry_error(1, source)),
            'source not text': (mapping(self.entry(3, [CASES_MODULE])), entry_error(1, source)),
            'missing test': (mapping(self.entry(FIXTURE_MODULE, ['eval/tests/unit/test_absent.py'])),
                             entry_error(1, member)),
            'untracked test': (mapping(self.entry(FIXTURE_MODULE, ['eval/tests/unit/test_untracked.py'])),
                               entry_error(1, member)),
            'reserved test': (mapping(self.entry(FIXTURE_MODULE, [DECOY])), entry_error(1, member)),
            'symlinked test': (mapping(self.entry(FIXTURE_MODULE, ['eval/tests/unit/test_link.py'])),
                               entry_error(1, member)),
            'not a test file': (mapping(self.entry(FIXTURE_MODULE, ['pkg/helper.py'])), entry_error(1, member)),
            'test outside the test tree': (mapping(self.entry(FIXTURE_MODULE, ['eval/stage2/test_extra.py'])),
                                           entry_error(1, member)),
            'test equals source': (mapping(self.entry(CASES_MODULE, [CASES_MODULE])),
                                   entry_error(1, 'names its own source as a test')),
            'duplicate source': (mapping(good, good), entry_error(2, 'repeats a source')),
            'no tests': (mapping(self.entry(FIXTURE_MODULE, [])), entry_error(1, 'names no tests')),
            'tests not a list': (mapping(self.entry(FIXTURE_MODULE, CASES_MODULE)), entry_error(1, 'names no tests')),
            'empty reason': (mapping(self.entry(FIXTURE_MODULE, [CASES_MODULE], '')), entry_error(1, 'has no reason')),
            'blank reason': (mapping(self.entry(FIXTURE_MODULE, [CASES_MODULE], '   ')),
                             entry_error(1, 'has no reason')),
            'reason not text': (mapping(self.entry(FIXTURE_MODULE, [CASES_MODULE], 4)),
                                entry_error(1, 'has no reason')),
            'no reason': (mapping({'source': FIXTURE_MODULE, 'tests': [CASES_MODULE]}),
                          entry_error(1, 'has no reason')),
            'tracked test missing on disk': (mapping(self.entry(FIXTURE_MODULE, ['eval/tests/unit/test_gone.py'])),
                                             'error: a mapped test module is missing from the checkout'),
        }
        for label, (text, message) in bad.items():
            with self.subTest(label=label):
                write(fixture.root, {RELEVANCE: text})
                run = self.run_tool(fixture)
                self.assert_one_error(run)
                self.assertNotIn('variants/h', run.err)
                if message is None:
                    self.assertTrue(run.err.startswith('error: cannot read the relevance file: '), run.err)
                else:
                    self.assertEqual(run.err.rstrip('\n'), message)
        with self.subTest(label='source without a changed function'):
            write(fixture.root, {RELEVANCE: mapping(self.entry('pkg/helper.py', [CASES_MODULE]))})
            run = self.run_tool(fixture)
            self.assertEqual((run.err, run.code), ('', 1))
            self.assertEqual(run.report.mutants[FIXTURE_MODULE + '::flip::negate::1']['status'], 'survived')

    def test_repository_mapping_names_the_fixture_modules_and_resolves(self):
        """The shipped mapping parses, resolves against the tracked tree and gives each fixture module a test."""
        data = json.loads((ROOT / RELEVANCE).read_text(encoding='utf-8'))
        self.assertEqual(data['schema'], RELEVANCE_SCHEMA)
        listed = {item for item in git(ROOT, 'ls-files', '-z', '--', '.', *helper.RESERVED_EXCLUDES).split('\0') if item}
        pair = 'eval/tests/tooling/behavior/ask-or-act-pair/test_ask_or_act_pair.py'
        fixtures = ('eval/scenarios/s94-ask-or-act-over-ask/variants/v1/input/fixture/tallyroom/report.py',
                    'eval/scenarios/s94-ask-or-act-over-ask/variants/v2/input/fixture/pantrybook/slug.py',
                    'eval/scenarios/s95-ask-or-act-under-ask/variants/v1/input/fixture/cronsheet/export.py',
                    'eval/scenarios/s95-ask-or-act-under-ask/variants/v2/input/fixture/parcelo/quote.py')
        sources = [entry['source'] for entry in data['entries']]
        self.assertEqual(len(sources), len(set(sources)))
        for entry in data['entries']:
            self.assertTrue(entry['reason'].strip())
            self.assertTrue(entry['tests'])
            for path in [entry['source']] + entry['tests']:
                self.assertIn(path, listed)
                self.assertFalse(helper.is_reserved(path), 'a reserved path is named')
            for path in entry['tests']:
                self.assertTrue(path.startswith('eval/tests/') and os.path.basename(path).startswith('test_'), path)
                self.assertTrue(path.endswith('.py') and path != entry['source'], path)
        by_source = {entry['source']: entry['tests'] for entry in data['entries']}
        for path in fixtures:
            self.assertIn(pair, by_source.get(path, []), path)

    def test_workers_print_the_same_scenario_report(self):
        """Two workers print the stage-two kill and the mapped kill that one worker prints."""
        def normalized(run):
            return [re.sub(r' workers=\d+$', '', item) for item in run.report.lines if not item.startswith('copy-kept ')]
        listed = [self.entry(FIXTURE_MODULE, [CASES_MODULE])]
        for label, build in (('stage two', lambda: self.reach(True)),
                             ('mapped', lambda: self.mapped(listed, self.values_module()))):
            with self.subTest(label=label):
                fixture = build()
                one = self.run_tool(fixture, '--keep-copy')
                two = self.run_tool(fixture, '--keep-copy', '--workers', '2')
                self.assertEqual(two.report.lines[0].split()[-1], 'workers=2')
                self.assertEqual(normalized(two), normalized(one))
                self.assertIn('killed', one.report.statuses().values())
                self.assertEqual(two.code, one.code)


    def test_stage_one_kill_stays_final_once_units_exist(self):
        """A mutant that a stage-one module kills keeps that kill after stage-two modules became available."""
        both_base = BOX_BASE + '\n\ndef zeta(x):\n    return x\n'
        both = BOX + '\n\ndef zeta(x):\n    return x + 1\n'
        stem = unit(loaded(('one', SCENARIO)), '    def test_zeta(self):\n        self.assertEqual(one.zeta(1), 2)\n')
        files = {'eval/run_suites.py': STUB, DECOY: 'VALUE = 1\n', SCENARIO: both_base, TEST_DIR + 'test_stem.py': stem,
                 STAGE_TWO_DIR + 'test_reader.py': DECOY_READER,
                 STAGE_TWO_DIR + 'test_independent.py': stage_unit(loaded(('one', SCENARIO)), flips('one', True))}
        run = self.run_tool(self.make(files, {SCENARIO: both}, locked=[DECOY]))
        self.assertEqual(run.report.statuses(), {
            SCENARIO + '::flip::negate::1': 'killed', SCENARIO + '::zeta::arith::1': 'killed',
            SCENARIO + '::zeta::constant::1': 'killed', SCENARIO + '::zeta::return-none::1': 'killed'})
        stages = {name: item['stage'] for name, item in run.report.mutants.items()}
        self.assertEqual(stages, {SCENARIO + '::flip::negate::1': '2', SCENARIO + '::zeta::arith::1': '1',
                                  SCENARIO + '::zeta::constant::1': '1', SCENARIO + '::zeta::return-none::1': '1'})
        self.assertEqual(run.report.lines[-1], 'result: complete')
        self.assertEqual(run.code, 0)

    def test_unit_trust_stays_silent_while_a_family_decides(self):
        """A family that passes both baselines decides alone and no unit line appears in the report."""
        files = flip_files(STAGE_TWO_KILLS)
        files['eval/pinned/test_pinned.py'] = unit('', pinned_body('pkg/flip.py', FLIP), depth=2)
        run = self.run_tool(self.make(files, {'pkg/flip.py': FLIP}))
        self.assertEqual(run.report.prefixed('stage2-excluded'), ['stage2-excluded eval/pinned pkg/flip.py'])
        self.assertEqual(run.report.prefixed('stage2-unit'), [])
        self.assertEqual(run.report.prefixed('stage2-trusted'), [])
        self.assertEqual(run.report.mutants['pkg/flip.py::flip::negate::1']['by'], 'eval/stage2')
        self.assertEqual(run.report.lines[-1], 'result: complete')


STUB_MODES = '''import argparse
import json
import os
import sys
import time

parser = argparse.ArgumentParser()
parser.add_argument('--root')
parser.add_argument('--changed', action='append')
parser.add_argument('--output')
args = parser.parse_args()
with open(os.path.join(args.root, args.changed[0])) as handle:
    text = handle.read()
intact = 'not flag' in text
mode = os.environ['MC_STUB_MODE']
if mode == 'neutral' and text.rstrip().endswith('neutral'):
    sys.exit(3)
if not intact and mode == 'error':
    sys.exit(3)
if not intact and mode == 'hang':
    time.sleep(60)
os.makedirs(args.output)
suites = []
if mode == 'two':
    suites = [{'path': 'eval/stage2', 'passed': intact}, {'path': 'eval/pinned', 'passed': intact}]
with open(os.path.join(args.output, 'results.json'), 'w') as handle:
    json.dump({'passed': intact, 'suites': suites}, handle)
sys.exit(0 if intact else 1)
'''
TOUCHING = ("import os\nimport subprocess\n\nmode = os.environ['MC_MODE']\ntarget = os.environ['MC_REAL']\n"
            "if mode == 'file':\n    with open(os.path.join(target, 'pkg/note.txt'), 'a') as handle:\n"
            "        handle.write('changed\\n')\nelse:\n"
            "    subprocess.run(['git', '-C', target, 'update-index', '--assume-unchanged', 'pkg/note.txt'], check=True)\n")


class Verdicts(ToolCase):
    def runner_fixture(self):
        return self.make({'eval/run_suites.py': STUB_MODES, 'pkg/mod.py': BOX_BASE}, {'pkg/mod.py': BOX})

    def test_stage_two_credits_only_what_the_runner_reports(self):
        """A failing run with no family detail, two failing families, an error and a hang each get their own label."""
        key = 'pkg/mod.py::flip::negate::1'
        fixture = self.runner_fixture()
        bare = self.run_tool(fixture, env={'MC_STUB_MODE': 'bare'})
        self.assertEqual((bare.report.mutants[key]['status'], bare.report.mutants[key]['stage']), ('killed', '2'))
        self.assertEqual(bare.report.mutants[key]['by'], 'run_suites')
        self.assertEqual((bare.report.lines[-1], bare.code), ('result: complete', 0))
        two = self.run_tool(fixture, env={'MC_STUB_MODE': 'two'})
        self.assertEqual(two.report.mutants[key]['by'], 'eval/pinned,eval/stage2')
        self.assertEqual((two.report.lines[-1], two.code), ('result: complete', 0))
        broken = self.run_tool(fixture, env={'MC_STUB_MODE': 'error'})
        self.assertEqual(broken.report.statuses(), {key: 'error'})
        self.assertEqual((broken.report.lines[-1], broken.code), ('result: incomplete (error)', 3))
        hung = self.run_tool(fixture, '--stage2-timeout', '3', env={'MC_STUB_MODE': 'hang'})
        self.assertEqual(hung.report.statuses(), {key: 'timeout'})
        self.assertEqual((hung.report.lines[-1], hung.code), ('result: incomplete (timeout)', 3))

    def test_runner_error_on_the_neutral_mutant_blocks_stage_two(self):
        """A runner that passes the unmutated copy but errors on the neutral mutant gives no kill evidence."""
        key = 'pkg/mod.py::flip::negate::1'
        run = self.run_tool(self.runner_fixture(), env={'MC_STUB_MODE': 'neutral'})
        self.assertEqual(run.report.statuses(), {key: 'survived'})
        self.assertEqual((run.report.lines[-1], run.code), ('result: incomplete (stage2-unavailable)', 1))

    def test_two_reasons_are_listed_in_order(self):
        """A capped run that also holds an import error names both reasons, separated by a comma and a space."""
        files = {'pkg/__init__.py': '', 'pkg/pick.py': PICK_BASE, 'eval/tests/unit/test_pick_import.py': PICK_IMPORT_TEST}
        fixture = self.make(files, {'pkg/pick.py': PICK})
        run = self.run_tool(fixture, '--max-mutants', '2')
        self.assertEqual(sorted(run.report.statuses().values()), ['error', 'killed'])
        self.assertEqual(run.report.summary, dict(mutants='2', killed='1', survived='0', justified='0',
                                                  timeout='0', error='1'))
        self.assertEqual((run.report.lines[-1], run.code), ('result: incomplete (capped, error)', 3))
        broken = 'pkg/pick.py::pick::constant::1'
        entry = {'mutant': broken, 'digest': digest12(PICK), 'reason': 'the mutant breaks the import'}
        excused = self.run_tool(fixture, '--max-mutants', '2', '--justifications', self.justification_file([entry]))
        self.assertEqual(excused.report.mutants[broken]['status'], 'justified')
        self.assertEqual(excused.report.summary, dict(mutants='2', killed='1', survived='0', justified='1',
                                                      timeout='0', error='0'))
        self.assertEqual((excused.report.lines[-1], excused.code), ('result: incomplete (capped, error)', 3))

    def test_mutant_that_cannot_be_encoded_is_an_error_not_a_kill(self):
        """A mutant whose text does not fit the file encoding counts as an error and never as a kill."""
        base = '# -*- coding: latin-1 -*-\ndef is_euro(x):\n    return None\n'
        tree = '# -*- coding: latin-1 -*-\ndef is_euro(x):\n    return x == "\\u20ac"\n'
        test = unit('from pkg.euro import is_euro', (
            '    def test_values(self):\n        self.assertTrue(is_euro("\\u20ac"))\n'
            '        self.assertFalse(is_euro("a"))\n'))
        files = {'pkg/__init__.py': '', 'pkg/euro.py': base, 'eval/tests/unit/test_euro.py': test}
        run = self.run_tool(self.make(files, {'pkg/euro.py': tree}))
        self.assertEqual(run.report.statuses(), {
            'pkg/euro.py::is_euro::compare::1': 'error', 'pkg/euro.py::is_euro::constant::1': 'killed',
            'pkg/euro.py::is_euro::return-none::1': 'killed'})
        self.assertEqual((run.report.lines[-1], run.code), ('result: incomplete (error)', 3))

    def test_input_errors_name_their_cause(self):
        """The argument conflict and the temporary-directory error each print their own cause on one line."""
        fixture = self.make(CLAMP_FILES, {'pkg/mod.py': CLAMP})
        both = self.command('--repo', fixture.root, '--base', fixture.base, '--max-mutants', '1', '--sample', '1')
        self.assertEqual((both.code, both.out, both.err),
                         (2, '', 'error: --max-mutants and --sample cannot be combined\n'))
        inside = fixture.root / 'scratch'
        inside.mkdir()
        refused = self.run_tool(fixture, env={'TMPDIR': str(inside)})
        self.assertEqual((refused.code, refused.out, refused.err),
                         (2, '', 'error: TMPDIR resolves inside the repository\n'))

    def test_checkout_change_during_the_run_is_an_error(self):
        """A change of the files alone, or of the index alone, makes the run fail with one error line."""
        for mode in ('file', 'index'):
            with self.subTest(mode=mode):
                files = {'pkg/__init__.py': '', 'pkg/mod.py': BOX_BASE, 'pkg/note.txt': 'note\n',
                         'eval/tests/unit/test_touch.py': unit(
                             loaded(('one', 'pkg/mod.py')) + TOUCHING, flips('one', True))}
                fixture = self.make(files, {'pkg/mod.py': BOX})
                run = self.run_tool(fixture, check=False, env={'MC_MODE': mode, 'MC_REAL': str(fixture.root)})
                self.assertEqual((run.code, run.out, run.err), (2, '', 'error: the checkout changed during the run\n'))


class Arguments(ToolCase):
    def test_invalid_arguments_exit_two_with_one_error_line(self):
        """Bad input is an environment error: one stderr line, an empty stdout and exit 2."""
        fixture = self.make(CLAMP_FILES, {'pkg/mod.py': CLAMP})
        plain = self.work / 'plain'
        plain.mkdir()
        root, base = fixture.root, fixture.base
        cases = {
            'missing base': ('--repo', root),
            'missing repo': ('--base', base),
            'unresolvable base': ('--repo', root, '--base', UNKNOWN_BASE),
            'option as base': ('--repo', root, '--base', '--keep-copy'),
            'not a repository': ('--repo', plain, '--base', base),
            'absent repository': ('--repo', self.work / 'absent', '--base', base),
            'zero timeout': ('--repo', root, '--base', base, '--timeout', '0'),
            'negative timeout': ('--repo', root, '--base', base, '--timeout', '-1'),
            'zero workers': ('--repo', root, '--base', base, '--workers', '0'),
            'zero cap': ('--repo', root, '--base', base, '--max-mutants', '0'),
            'zero sample': ('--repo', root, '--base', base, '--sample', '0'),
            'not a number': ('--repo', root, '--base', base, '--workers', 'two'),
            'unknown option': ('--repo', root, '--base', base, '--bogus'),
        }
        for label, arguments in cases.items():
            with self.subTest(label=label):
                self.assert_one_error(self.command(*arguments))


class RuleText(unittest.TestCase):
    def test_rule_text_names_command_and_duties(self):
        """The maintainer rule and the repository bullet carry the command and the three duties."""
        for name in ('MAINTAINING.md', 'AGENTS.md'):
            lines = [item for item in (ROOT / name).read_text(encoding='utf-8').splitlines()
                     if 'maintaining/mutation_check.py' in item]
            self.assertEqual(len(lines), 1, name)
            line = lines[0]
            for part in ('python3 -I -B maintaining/mutation_check.py --repo . --base', 'complete run',
                         'killed or justified', 'not a release gate'):
                self.assertIn(part, line, name)
            for sentence in re.split(r'(?<=[.!?])\s+', line.lstrip('- ').strip()):
                self.assertLessEqual(len(sentence.split()), 25, sentence)
        self.assertIn('MAINTAINING.md', [item for item in (ROOT / 'AGENTS.md').read_text(encoding='utf-8').splitlines()
                                         if 'maintaining/mutation_check.py' in item][0])
        guide = (ROOT / 'skills/tackle/references/guides/testing.md').read_text(encoding='utf-8')
        self.assertNotIn('mutation_check.py', guide)


if __name__ == '__main__':
    unittest.main()
