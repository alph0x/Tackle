"""Concurrent family runs keep results, counts and order, isolate temporary areas and stop cleanly."""
import contextlib
import glob
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[5]
spec = importlib.util.spec_from_file_location('suite_runner', ROOT / 'eval/run_suites.py')
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)

PRELUDE = '''import os, tempfile, time, unittest


def wait_for(path, seconds):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if os.path.exists(path):
            return True
        time.sleep(0.01)
    return os.path.exists(path)


def put(path, text=''):
    with open(path, 'w') as handle:
        handle.write(text)


def get(path):
    with open(path) as handle:
        return handle.read()


def gone(pid, seconds):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        time.sleep(0.01)
    return False


class Case(unittest.TestCase):
'''
AWK = 'TACKLE_AWK_COVERAGE={ "host_missing": ["busybox"], "system_status": "executed", "host_executed": ["gawk"] }'
AWK_MANY = ('TACKLE_AWK_COVERAGE={ "host_missing": ["busybox", "original-awk"], "system_status": "executed", '
            '"host_executed": ["gawk", "mawk"] }')
TIMING = re.compile(rb'(Ran \d+ tests? in )[0-9.]+s')


def source(*bodies):
    """One test module; each body becomes the body of one test method."""
    text = PRELUDE
    for number, body in enumerate(bodies):
        text += '    def test_%d(self):\n' % number
        text += ''.join('        %s\n' % line for line in body.strip().splitlines())
    return text


def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


class FakeChild:
    """A child process that survives terminate until it is killed; every call made on it is recorded."""

    def __init__(self, obeys=False):
        self.calls = []
        self.alive = True
        self.obeys = obeys

    def poll(self):
        return None if self.alive else -9

    def terminate(self):
        self.calls.append('terminate')
        self.alive = not self.obeys

    def kill(self):
        self.calls.append('kill')
        self.alive = False

    def wait(self, timeout=None):
        self.calls.append(('wait', timeout))
        if self.alive and timeout is not None:
            raise subprocess.TimeoutExpired('child', timeout)
        return -9


class FakeReader:
    def __init__(self):
        self.joined = []

    def join(self, timeout=None):
        self.joined.append(timeout)


class Fixture(unittest.TestCase):
    stuck = []

    def setUp(self):
        if self.stuck:
            self.fail('an earlier case found the runner stuck: ' + self.stuck[0])
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(os.path.realpath(self.temporary.name))
        self.manifest = {'version': 1, 'suites': []}

    def family(self, name, body, expected=1, serial=None, module=None, prefix='eval/'):
        directory = self.root / prefix / name
        directory.mkdir(parents=True, exist_ok=True)
        leaf = name.rsplit('/', 1)[-1]
        (directory / ('test_%s.py' % leaf)).write_text(module or source(body))
        row = {'path': prefix + name, 'files': ['test_%s.py' % leaf], 'tests': expected}
        if serial is not None:
            row['serial'] = serial
        self.manifest['suites'].append(row)

    def write_manifest(self):
        path = self.root / 'manifest.json'
        path.write_text(json.dumps(self.manifest))
        return path

    def execute(self, name, jobs, **options):
        """Run the runner in process; a hang fails the test instead of blocking it."""
        def expired(number, frame):
            self.stuck.append('no result within the deadline')
            raise self.failureException('the runner did not finish within its deadline')
        previous = signal.signal(signal.SIGALRM, expired)
        signal.alarm(120)
        console = io.StringIO()
        try:
            with contextlib.redirect_stdout(console):
                report = runner.run(self.root, self.manifest, self.root / name, jobs=jobs, **options)
        finally:
            signal.alarm(0)
            signal.signal(signal.SIGALRM, previous)
        return report, console.getvalue()

    def command(self, output, *extra):
        return [sys.executable, '-B', str(ROOT / 'eval/run_suites.py'), '--root', str(self.root),
                '--manifest', str(self.write_manifest()), '--output', str(self.root / output), *extra]

    def owned_temporary(self):
        owned = Path(os.path.realpath(tempfile.mkdtemp(prefix='owned-')))
        self.addCleanup(shutil.rmtree, owned, True)
        return owned


class ConcurrentFamilyTests(Fixture):
    def test_jobs_keep_results_order_counts_and_streams(self):
        flags = self.root / 'flags'
        flags.mkdir()
        self.family('a', 'print(%r)\nif os.environ.get("TEST_WAIT_FLAGS"):\n'
                         '    flag = os.path.join(os.environ["TEST_WAIT_FLAGS"], "b.pid")\n'
                         '    self.assertTrue(wait_for(flag, 20))\n'
                         '    self.assertTrue(gone(int(get(flag)), 20))' % AWK)
        self.family('b', 'if os.environ.get("TEST_WAIT_FLAGS"):\n'
                         '    put(os.path.join(os.environ["TEST_WAIT_FLAGS"], "b.pid"), str(os.getpid()))\n'
                         'self.assertEqual(1, 2)')
        self.family('c', None, module=PRELUDE + '    @unittest.skip("planted omission")\n'
                                                '    def test_skipped(self):\n        self.fail()\n')
        self.family('d', 'self.assertTrue(True)', expected=2)
        serial_report, serial_console = self.execute('serial', 1)
        with mock.patch.dict(os.environ, {'TEST_WAIT_FLAGS': str(flags)}):
            fast_report, fast_console = self.execute('fast', 3)
        self.assertEqual([item['path'] for item in fast_report['suites']], ['eval/a', 'eval/b', 'eval/c', 'eval/d'])
        self.assertEqual([item['passed'] for item in fast_report['suites']], [True, False, False, False])
        self.assertEqual(fast_report['suites'][2]['skipped'], 1)
        self.assertEqual(fast_report['suites'][3]['tests'], 1)
        self.assertEqual(fast_console, serial_console)
        self.assertEqual([line.split()[0] for line in fast_console.splitlines() if 'tests=' in line],
                         ['a', 'b', 'c', 'd'])
        self.assertEqual(fast_report['tests'], serial_report['tests'])

        def stripped(report):
            return dict(report, suites=[{k: v for k, v in item.items() if k not in ('start', 'end', 'stderr_sha256')}
                                        for item in report['suites']])
        self.assertEqual(stripped(fast_report), stripped(serial_report))
        for slow, quick in zip(serial_report['suites'], fast_report['suites']):
            self.assertEqual((self.root / 'serial' / slow['stdout']).read_bytes(),
                             (self.root / 'fast' / quick['stdout']).read_bytes())
            self.assertEqual(TIMING.sub(rb'\1X', (self.root / 'serial' / slow['stderr']).read_bytes()),
                             TIMING.sub(rb'\1X', (self.root / 'fast' / quick['stderr']).read_bytes()))
            self.assertEqual(slow['awk_coverage'] if 'awk_coverage' in slow else None,
                             quick['awk_coverage'] if 'awk_coverage' in quick else None)
        self.assertEqual(json.loads((self.root / 'fast/results.json').read_text()), fast_report)

    def rendezvous_families(self, directory, seconds):
        for name, other in (('p', 'q'), ('q', 'p')):
            self.family(name, 'put(%r)\nself.assertTrue(wait_for(%r, %d))'
                        % (str(directory / name), str(directory / other), seconds))

    def test_jobs_run_families_at_the_same_time(self):
        together = self.root / 'together'
        together.mkdir()
        self.rendezvous_families(together, 20)
        report, _ = self.execute('concurrent', 2)
        self.assertEqual([item['passed'] for item in report['suites']], [True, True])
        self.manifest['suites'].clear()
        apart = self.root / 'apart'
        apart.mkdir()
        self.rendezvous_families(apart, 3)
        report, _ = self.execute('single', 1)
        self.assertEqual([item['passed'] for item in report['suites']], [False, True])

    def test_serial_family_runs_alone(self):
        log = self.root / 'log.txt'
        rendezvous = self.root / 'rendezvous'
        rendezvous.mkdir()

        def mark(name, edge):
            return ('with open(%r, "a") as handle:\n    handle.write("%s %s %%d\\n" %% time.monotonic_ns())'
                    % (str(log), name, edge))

        def logged(name, middle):
            return mark(name, 'start') + '\n' + middle + '\n' + mark(name, 'end')
        self.family('s', logged('s', 'wait_for(%r, 1.0)' % str(rendezvous / 'p')), serial=True)
        for name, other in (('p', 'q'), ('q', 'p')):
            self.family(name, logged(name, 'put(%r)\nwait_for(%r, 20)'
                                     % (str(rendezvous / name), str(rendezvous / other))))
        report, _ = self.execute('serial-alone', 3)
        self.assertEqual([item['passed'] for item in report['suites']], [True, True, True])
        spans = {}
        for line in log.read_text().splitlines():
            name, edge, stamp = line.split()
            spans.setdefault(name, {})[edge] = int(stamp)
        self.assertEqual(sorted(spans), ['p', 'q', 's'])
        for other in ('p', 'q'):
            self.assertTrue(spans['s']['end'] < spans[other]['start'] or spans[other]['end'] < spans['s']['start'])
        self.assertTrue(spans['p']['start'] < spans['q']['end'] and spans['q']['start'] < spans['p']['end'])

    def test_each_family_gets_its_own_temporary_area(self):
        for name in ('a', 'b', 'c'):
            self.family(name, 'print("ENV=" + os.environ["TMPDIR"])\nprint("TEMP=" + tempfile.gettempdir())\n'
                              'put(os.path.join(tempfile.gettempdir(), "leftover.txt"), "x")')
        for jobs in (1, 3):
            owned = self.owned_temporary()
            output = 'out-%d' % jobs
            child = subprocess.run(self.command(output, '--jobs', str(jobs)), capture_output=True,
                                   env=dict(os.environ, TMPDIR=str(owned)))
            self.assertEqual(child.returncode, 0, child.stderr)
            report = json.loads((self.root / output / 'results.json').read_text())
            seen = []
            for record in report['suites']:
                lines = (self.root / output / record['stdout']).read_text().splitlines()
                values = dict(line.split('=', 1) for line in lines if line.startswith(('ENV=', 'TEMP=')))
                self.assertEqual(os.path.realpath(values['ENV']), os.path.realpath(values['TEMP']))
                seen.append(os.path.realpath(values['ENV']))
            self.assertEqual(len(set(seen)), 3)
            for area in seen:
                self.assertTrue(area.startswith(str(owned) + os.sep), area)
                self.assertFalse(area.startswith(str(self.root) + os.sep), area)
                self.assertFalse(os.path.exists(area))
            self.assertEqual(os.listdir(owned), [])

    def test_serial_flag_and_jobs_values_are_validated_before_running(self):
        self.family('a', 'self.assertTrue(True)')
        for bad in (False, 1, 'yes'):
            self.manifest['suites'][0]['serial'] = bad
            with self.assertRaisesRegex(ValueError, 'invalid serial flag: eval/a'):
                runner.validate(self.root, self.manifest)
        self.manifest['suites'][0]['serial'] = True
        self.assertEqual(len(runner.validate(self.root, self.manifest)), 1)
        for value in ('0', '-1', 'x'):
            output = 'bad-%s' % value
            child = subprocess.run(self.command(output, '--jobs=' + value), capture_output=True)
            self.assertEqual(child.returncode, 2)
            self.assertIn(('must be a positive integer: ' + value).encode(), child.stderr)
            self.assertFalse((self.root / output).exists())

    def blocking_runner(self, jobs, setup=None):
        pids = self.root / 'pids'
        pids.mkdir()
        for name in ('p', 'q'):
            self.family(name, (setup or {}).get(name, '') + 'put(%r, str(os.getpid()))\nwait_for(%r, 60)'
                        % (str(pids / name), str(self.root / 'never')))
        owned = self.owned_temporary()
        process = subprocess.Popen(self.command('blocked', '--jobs', str(jobs)), stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL, env=dict(os.environ, TMPDIR=str(owned)),
                                   start_new_session=True)
        self.addCleanup(self.reap, process, pids)
        deadline = time.monotonic() + 60
        names = ('p', 'q')
        while time.monotonic() < deadline and process.poll() is None:
            if all((pids / name).is_file() and (pids / name).read_text() for name in names):
                return process, [int((pids / name).read_text()) for name in names], owned
            time.sleep(0.02)
        if process.poll() is None:
            self.stuck.append('no family started')
        self.fail('family processes did not start; runner exit %r' % process.poll())

    def reap(self, process, pids):
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(process.pid, signal.SIGKILL)
        process.wait()
        found = [int(path.read_text()) for path in pids.iterdir() if path.read_text()]
        deadline = time.monotonic() + 10
        while any(alive(pid) for pid in found) and time.monotonic() < deadline:
            time.sleep(0.02)
        survivors = [pid for pid in found if alive(pid)]
        for pid in survivors:
            with contextlib.suppress(ProcessLookupError):
                os.kill(pid, signal.SIGKILL)
        self.assertEqual(survivors, [])

    def wait_gone(self, pids, seconds):
        deadline = time.monotonic() + seconds
        while any(alive(pid) for pid in pids) and time.monotonic() < deadline:
            time.sleep(0.02)
        self.assertEqual([pid for pid in pids if alive(pid)], [])

    def test_sigterm_stops_children_and_leaves_no_report(self):
        process, pids, owned = self.blocking_runner(2)
        process.send_signal(signal.SIGTERM)
        self.assertEqual(process.wait(timeout=20), 143)
        self.wait_gone(pids, 5)
        self.assertFalse((self.root / 'blocked/results.json').exists())
        self.assertEqual(glob.glob(str(owned / 'run-suites-*')), [])
        self.assertEqual(os.listdir(owned), [])

    def test_group_kill_takes_family_children_with_it(self):
        process, pids, _ = self.blocking_runner(2)
        os.killpg(process.pid, signal.SIGKILL)
        process.wait(timeout=10)
        self.wait_gone(pids, 10)

    def test_dry_run_and_empty_selection_ignore_jobs(self):
        marker = self.root / 'ran'
        self.family('a', 'put(%r)' % str(marker))
        reports = []
        for name, extra in (('plain', ()), ('jobs', ('--jobs', '3'))):
            child = subprocess.run(self.command(name, '--dry-run', *extra), capture_output=True)
            self.assertEqual(child.returncode, 0, child.stderr)
            reports.append(json.loads((self.root / name / 'results.json').read_text()))
        self.assertEqual(reports[0], reports[1])
        self.assertEqual(reports[0]['suites'], [])
        self.assertFalse(marker.exists())
        manifest = json.loads((ROOT / 'eval/suite-manifest.json').read_text())
        outputs = []
        for name, options in (('empty-plain', {}), ('empty-jobs', {'jobs': 3})):
            with contextlib.redirect_stdout(io.StringIO()):
                report = runner.run(ROOT, manifest, self.root / name, changed=['docs/plans/none.md'], **options)
            outputs.append(report)
        self.assertEqual(outputs[0], outputs[1])
        self.assertEqual(outputs[0]['suites'], [])
        self.assertEqual(outputs[0]['scope'], 'no affected suites')

    def cli(self, *args, **options):
        return subprocess.run([sys.executable, '-B', str(ROOT / 'eval/run_suites.py'), *args], capture_output=True,
                              timeout=120, **options)

    def selection_file(self):
        (self.root / 'eval').mkdir(exist_ok=True)
        mapping = {'version': 1, 'families': [row['path'] for row in self.manifest['suites']], 'rules': [],
                   'ignored_patterns': ['docs/plans/**'], 'global_patterns': [], 'test_source_regressions': []}
        (self.root / 'eval/check-selection.json').write_text(json.dumps(mapping))

    def test_children_are_terminated_then_killed_after_the_grace_period(self):
        marks = self.root / 'marks'
        marks.mkdir()
        setup = {'p': 'import signal\nsignal.signal(signal.SIGTERM, signal.SIG_IGN)\n',
                 'q': 'import signal, sys\nsignal.signal(signal.SIGTERM, lambda number, frame: (put(%r), sys.exit(0)))\n'
                      % str(marks / 'term')}
        process, pids, _ = self.blocking_runner(2, setup)
        started = time.monotonic()
        process.send_signal(signal.SIGTERM)
        self.assertEqual(process.wait(timeout=40), 143)
        self.assertGreaterEqual(time.monotonic() - started, 9.0)
        self.wait_gone(pids, 5)
        self.assertTrue((marks / 'term').is_file())

    def test_family_area_removal_restores_access_and_never_follows_links(self):
        outside = self.root / 'outside'
        outside.mkdir()
        outside.chmod(0o500)
        self.addCleanup(outside.chmod, 0o700)
        self.family('a', 'locked = os.path.join(tempfile.gettempdir(), "locked", "inner")\n'
                         'os.makedirs(locked)\nput(os.path.join(locked, "x"), "x")\n'
                         'os.chmod(locked, 0o500)\nos.chmod(os.path.dirname(locked), 0o500)\n'
                         'os.symlink(%r, os.path.join(tempfile.gettempdir(), "dirlink"))' % str(outside))
        owned = self.owned_temporary()
        child = subprocess.run(self.command('out'), capture_output=True, timeout=120,
                               env=dict(os.environ, TMPDIR=str(owned)))
        self.assertEqual(child.returncode, 0, child.stderr)
        self.assertEqual(os.listdir(owned), [])
        self.assertEqual(outside.stat().st_mode & 0o777, 0o500)

    def test_removal_failures_never_change_a_family_outcome(self):
        self.family('a', 'os.chmod(os.path.dirname(tempfile.gettempdir()), 0o500)')
        owned = self.owned_temporary()
        child = subprocess.run(self.command('out'), capture_output=True, timeout=120,
                               env=dict(os.environ, TMPDIR=str(owned)))
        self.assertEqual(child.returncode, 0, child.stderr)
        report = json.loads((self.root / 'out/results.json').read_text())
        self.assertEqual([suite['passed'] for suite in report['suites']], [True])
        self.assertEqual(os.listdir(owned), [])

    def test_stop_children_waits_ten_seconds_then_kills_only_the_survivors(self):
        stubborn, obedient, late = FakeChild(), FakeChild(obeys=True), FakeChild()
        readers = [FakeReader() for _ in range(3)]
        ticks = iter([100.0, 100.0, 105.0, 111.0])
        running = dict(zip(range(3), zip((stubborn, obedient, late), readers)))
        with mock.patch.object(runner.time, 'monotonic', lambda: next(ticks, 111.0)):
            runner.stop_children(running)
        self.assertEqual(stubborn.calls, ['terminate', ('wait', 10.0), 'kill', ('wait', None)])
        self.assertEqual(obedient.calls, ['terminate', ('wait', 5.0), ('wait', None)])
        self.assertEqual(late.calls, ['terminate', ('wait', 0), 'kill', ('wait', None)])
        for reader in readers:
            self.assertEqual(len(reader.joined), 1)
            self.assertGreater(reader.joined[0], 0)
            self.assertLessEqual(reader.joined[0], 10)

    def kill_held(self, path):
        if path.is_file() and path.read_text():
            with contextlib.suppress(ProcessLookupError):
                os.kill(int(path.read_text()), signal.SIGKILL)

    def test_interrupt_exits_even_when_a_grandchild_holds_the_output_pipe(self):
        held = self.root / 'held'
        self.addCleanup(self.kill_held, held)
        setup = {'p': 'import subprocess, sys\n'
                      'child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(300)"], '
                      'start_new_session=True)\n'
                      'put(%r, str(child.pid))\n' % str(held)}
        process, pids, _ = self.blocking_runner(2, setup)
        process.send_signal(signal.SIGTERM)
        self.assertEqual(process.wait(timeout=45), 143)
        self.wait_gone(pids, 5)

    def test_names_progress_lines_and_records_follow_the_family_path(self):
        self.selection_file()
        self.family('x/y', 'print("ENV=" + os.environ["TMPDIR"])')
        self.family('lint/rows', 'print("plain")', prefix='eval/tests/product/')
        self.family('crash', None, module='import os\nos._exit(3)\n')
        self.family('awk', 'print(%r)' % AWK_MANY)
        owned = self.owned_temporary()
        child = subprocess.run(self.command('out'), capture_output=True, timeout=120,
                               env=dict(os.environ, TMPDIR=str(owned)))
        self.assertEqual(child.returncode, 1, child.stderr)
        self.assertEqual(child.stdout.decode().splitlines(), [
            'x-y PASS tests=1 expected=1', 'tests-product-lint-rows FAIL tests=1 expected=1',
            'crash FAIL tests=0 expected=1', 'awk PASS tests=1 expected=1',
            'awk coverage system=executed host-executed=gawk,mawk host-missing=busybox,original-awk stdout=awk.stdout'])
        text = (self.root / 'out/results.json').read_text()
        report = json.loads(text)
        self.assertEqual(text, json.dumps(report, indent=2) + '\n')
        self.assertEqual(report['scope'], 'complete registry')
        self.assertEqual(report['registry_sha256'], hashlib.sha256(
            json.dumps(self.manifest, sort_keys=True).encode()).hexdigest())
        self.assertIn('eval/check-selection.json', report['inputs'])
        first, lint, crash, awk = report['suites']
        self.assertEqual((first['stdout'], first['stderr']), ('x-y.stdout', 'x-y.stderr'))
        area = next(line for line in (self.root / 'out' / first['stdout']).read_text().splitlines()
                    if line.startswith('ENV='))[4:]
        self.assertEqual(os.path.basename(area), 'x-y')
        self.assertTrue(os.path.basename(os.path.dirname(area)).startswith('run-suites-'))
        self.assertEqual(lint['stdout'], 'tests-product-lint-rows.stdout')
        self.assertIn('awk_coverage_error', lint)
        self.assertNotIn('awk_coverage', lint)
        self.assertIs(lint['passed'], False)
        self.assertEqual((crash['tests'], crash['exit'], crash['passed']), (0, 3, False))
        self.assertIs(awk['passed'], True)

    def read_lines(self, process, count):
        deadline = time.monotonic() + 60
        buffer = b''
        while buffer.count(b'\n') < count and time.monotonic() < deadline:
            ready, _, _ = select.select([process.stdout], [], [], 1)
            if ready:
                chunk = os.read(process.stdout.fileno(), 4096)
                if not chunk:
                    break
                buffer += chunk
        return buffer.decode().splitlines()[:count]

    def test_progress_lines_appear_while_later_families_still_run(self):
        awk_line = 'awk coverage system=executed host-executed=gawk host-missing=busybox stdout=a.stdout'
        for plain, expected in ((True, ['a PASS tests=1 expected=1']),
                                (False, ['a PASS tests=1 expected=1', awk_line])):
            self.manifest['suites'].clear()
            release = self.root / ('release-%s' % plain)
            self.family('a', 'print("plain")' if plain else 'print(%r)' % AWK)
            self.family('b', 'self.assertTrue(wait_for(%r, 60))' % str(release))
            buffered = {name: value for name, value in os.environ.items() if name != 'PYTHONUNBUFFERED'}
            process = subprocess.Popen(self.command('live-%s' % plain), stdout=subprocess.PIPE, env=buffered,
                                       stderr=subprocess.DEVNULL, start_new_session=True)
            self.addCleanup(self.reap_group, process)
            seen = self.read_lines(process, len(expected))
            release.write_text('go')
            self.assertEqual(seen, expected)
            self.assertEqual(process.wait(timeout=60), 0)

    def reap_group(self, process):
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(process.pid, signal.SIGKILL)
        process.wait()
        if process.stdout:
            process.stdout.close()

    def test_results_selection_baseline_and_output_rules(self):
        self.family('a', 'self.assertTrue(True)')
        self.family('b', 'self.assertTrue(True)')
        self.selection_file()
        part, _ = self.execute('part', 1, changed=['eval/a/test_a.py'])
        self.assertEqual((part['scope'], part['complete'], [s['path'] for s in part['suites']]),
                         ('selected families only', False, ['eval/a']))
        text = (self.root / 'part/results.json').read_text()
        self.assertEqual(text, json.dumps(json.loads(text), indent=2) + '\n')
        self.assertIn('eval/check-selection.json', part['inputs'])
        with self.assertRaises(FileExistsError):
            self.execute('part', 1)
        dry, console = self.execute('deep/er/out', 1, dry_run=True)
        self.assertEqual(dry['scope'], 'dry-run')
        self.assertEqual(console, json.dumps(dry, indent=2) + '\n')
        self.assertEqual((self.root / 'deep/er/out/results.json').read_text(), console)
        none, console = self.execute('none', 1, changed=['docs/plans/x.md'])
        self.assertEqual(none['scope'], 'no affected suites')
        self.assertEqual((self.root / 'none/results.json').read_text(), json.dumps(none, indent=2) + '\n')
        baseline = self.root / 'base.json'
        both, _ = self.execute('both', 1, dry_run=True, manifest_baseline=self.manifest,
                               manifest_baseline_path=baseline, manifest_baseline_sha256='a' * 64)
        self.assertEqual(both['inputs'], {str(baseline): 'a' * 64})
        digest_only, _ = self.execute('digest', 1, dry_run=True, manifest_baseline_sha256='a' * 64)
        self.assertEqual(digest_only['inputs'], {})
        with self.assertRaises(ValueError):
            self.execute('path', 1, dry_run=True, manifest_baseline_path=baseline)

    def test_cli_options_messages_and_the_rejection_record(self):
        self.rendezvous_families(self.root, 3)
        report = self.cli('--root', str(self.root), '--manifest', str(self.write_manifest()),
                          '--output', str(self.root / 'default-jobs'))
        self.assertEqual(report.returncode, 1)
        self.assertEqual([s['passed'] for s in json.loads((self.root / 'default-jobs/results.json').read_text())['suites']],
                         [False, True])
        helped = self.cli('--help').stdout.decode()
        for phrase in ('Repository-relative changed path', 'Families to run at once', 'Validate and explain selection',
                       'Explicit baseline registry JSON', 'Expected lowercase SHA-256'):
            self.assertIn(phrase, ' '.join(helped.split()))
        default = self.cli('--dry-run', '--output', str(self.root / 'default-root'))
        self.assertEqual(default.returncode, 0, default.stderr)
        self.assertEqual(json.loads((self.root / 'default-root/results.json').read_text())['scope'], 'dry-run')
        phased = self.cli(*self.command('phase', '--phase', 'development', '--dry-run')[3:])
        self.assertEqual(phased.returncode, 0, phased.stderr)
        self.assertEqual(self.cli(*self.command('bad-phase', '--phase', 'bogus')[3:]).returncode, 2)
        unnamed = self.cli('--root', str(self.root), '--manifest', str(self.write_manifest()))
        self.assertEqual(unnamed.returncode, 2)
        self.assertIn(b'--output', unnamed.stderr)
        valid = self.write_manifest()
        wrong = self.root / 'wrong.json'
        wrong.write_text(valid.read_text())
        cases = [
            (['--manifest-baseline', str(wrong)], '--manifest-baseline and --manifest-baseline-sha256 must be supplied together'),
            (['--manifest-baseline', 'wrong.json', '--manifest-baseline-sha256', 'a' * 64],
             '--manifest-baseline must be an absolute path'),
            (['--manifest-baseline', str(wrong), '--manifest-baseline-sha256', 'A' * 64],
             '--manifest-baseline-sha256 must be 64 lowercase hexadecimal characters'),
            (['--manifest-baseline', str(wrong), '--manifest-baseline-sha256', 'a' * 64],
             'manifest baseline SHA-256 does not match supplied digest')]
        for number, (extra, message) in enumerate(cases):
            output = self.root / 'nested' / str(number) / 'out'
            argv = ['--root', str(self.root), '--manifest', str(valid), '--output', str(output), *extra]
            child = self.cli(*argv, cwd=str(self.root))
            self.assertEqual(child.returncode, 2)
            self.assertEqual(child.stderr.decode(), 'suite discovery rejected: ' + message + '\n')
            self.assertEqual((output / 'discovery.stderr').read_text(), child.stderr.decode())
            record = {'passed': False, 'phase': 'discovery', 'tests': 0, 'error': message,
                      'command': [sys.executable, str(ROOT / 'eval/run_suites.py'), *argv], 'cwd': str(self.root),
                      'stderr': 'discovery.stderr', 'exit': 2}
            self.assertEqual((output / 'results.json').read_text(), json.dumps(record, indent=2) + '\n')

    def test_registry_validation_rejects_each_malformed_row(self):
        self.family('a', 'self.assertTrue(True)')
        (self.root / 'test_outside.py').write_text('')
        (self.root / 'eval/ab').mkdir()
        (self.root / 'eval/abc').mkdir()
        (self.root / 'eval/abc/data').write_text('x')
        (self.root / 'eval/untracked.txt').write_text('x')
        outer = Path(tempfile.mkdtemp(prefix='outer-'))
        self.addCleanup(shutil.rmtree, outer, True)
        (self.root / 'eval/escape').symlink_to(outer)
        subprocess.run(['git', 'init', '-q'], cwd=self.root, check=True)
        subprocess.run(['git', 'add', '-A', '-f', 'eval/a', 'eval/abc'], cwd=self.root, check=True)
        self.assertEqual(len(runner.validate(self.root, self.manifest)), 1)
        base = json.loads(json.dumps(self.manifest))

        def rejects(message, change):
            manifest = json.loads(json.dumps(base))
            change(manifest)
            with self.assertRaisesRegex(ValueError, '^' + re.escape(message) + '$'):
                runner.validate(self.root, manifest)

        def row(manifest, **fields):
            manifest['suites'][0].update(fields)
        rejects('missing nonempty version 1 suite registry', lambda m: m.update(version=2))
        rejects('missing nonempty version 1 suite registry', lambda m: m.update(suites=[]))
        rejects('only explicit synthetic fixture or trial-output trees may be excluded',
                lambda m: m.update(excluded_directories=['eval/other']))
        rejects('missing or duplicate suite: eval/a', lambda m: m['suites'].append(dict(m['suites'][0])))
        rejects('missing or duplicate suite: eval/none', lambda m: m['suites'].append(
            {'path': 'eval/none', 'files': ['test_a.py'], 'tests': 1}))
        rejects("invalid suite source: ''", lambda m: row(m, source=''))
        rejects('invalid suite source: 5', lambda m: row(m, source=5))
        rejects('suite source must remain inside repository: ../x', lambda m: row(m, source='../x'))
        rejects('suite source must remain inside repository: /abs', lambda m: row(m, source='/abs'))
        rejects('suite source escapes repository: eval/escape', lambda m: row(m, source='eval/escape'))
        rejects('suite source has no tracked inputs: eval/untracked.txt',
                lambda m: row(m, source='eval/untracked.txt'))
        rejects('suite source has no tracked inputs: eval/ab', lambda m: row(m, source='eval/ab'))
        for good in ('eval/a/test_a.py', 'eval/a', 'eval/abc'):
            manifest = json.loads(json.dumps(base))
            row(manifest, source=good)
            self.assertEqual(len(runner.validate(self.root, manifest)), 1)
        needs = 'suite needs explicit files and positive expected test count'
        for fields in ({'files': []}, {'tests': 0}, {'tests': True}, {'tests': '1'}):
            rejects(needs, lambda m, fields=fields: row(m, **fields))
        for name in ('sub/test_a.py', 'helper.py', 'test_a.txt'):
            rejects('invalid test filename: ' + name, lambda m, name=name: row(m, files=[name]))
        broken = 'missing, symlinked or duplicated test: '
        rejects(broken + str(self.root / 'eval/a/test_missing.py'), lambda m: row(m, files=['test_missing.py']))
        (self.root / 'eval/a/test_link.py').symlink_to('test_a.py')
        rejects(broken + str(self.root / 'eval/a/test_link.py'), lambda m: row(m, files=['test_link.py']))
        (self.root / 'eval/a/test_link.py').unlink()
        rejects(broken + str(self.root / 'eval/a/test_a.py'), lambda m: row(m, files=['test_a.py', 'test_a.py']))
        excluded = self.root / 'eval/fx/fixtures'
        excluded.mkdir(parents=True)
        (excluded / 'test_fx.py').write_text('')
        rejects('registered test is excluded: ' + str(excluded / 'test_fx.py'), lambda m: (
            m['suites'].append({'path': 'eval/fx/fixtures', 'files': ['test_fx.py'], 'tests': 1}),
            m.update(excluded_directories=['eval/fx/fixtures'])))
        (self.root / 'eval/a/test_new.py').write_text('')
        with self.assertRaisesRegex(ValueError, r'^test inventory mismatch: unregistered=\[[^\]]*test_new\.py[^\]]*\]; missing=\[\]$'):
            runner.validate(self.root, base)

    def test_source_admission_ignores_tracked_names_that_are_not_text(self):
        self.family('a', 'self.assertTrue(True)')
        subprocess.run(['git', 'init', '-q'], cwd=self.root, check=True)
        subprocess.run(['git', 'add', '-f', 'eval/a'], cwd=self.root, check=True)
        blob = subprocess.run(['git', 'hash-object', '-w', '--stdin'], cwd=self.root, input=b'x',
                              capture_output=True, check=True).stdout.strip()
        subprocess.run([b'git', b'update-index', b'--add', b'--cacheinfo',
                        b'100644,' + blob + b',eval/a/\xff-name'], cwd=self.root, check=True)
        self.manifest['suites'][0]['source'] = 'eval/a'
        self.assertEqual(len(runner.validate(self.root, self.manifest)), 1)


if __name__ == '__main__':
    unittest.main()
