"""A declared check is accepted only when every required step has evidence of success, and the shipped
entry scripts answer an invalid argument or a refused specification with one diagnostic line and no effect.

The test builds disposable roots and runs the shipped scripts as subprocesses. It computes each expected
value from the published contract before it reads the record. Standard library only; no network.
"""
import importlib.util
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile
import unittest
import hashlib


REPO = Path(__file__).resolve().parents[5]
SCRIPTS = REPO / 'skills/tackle/scripts'
CAPTURE = SCRIPTS / 'capture.py'
RUNNER = SCRIPTS / 'lint_runner.py'
EVIDENCE = SCRIPTS / 'evidence_capture.py'
PREPARED = SCRIPTS / 'prepared_job_example.py'
RETRO = SCRIPTS / 'retro_confidence.py'
OUTSIDE_SCOPE = ('codex_usage.py', 'evaluation_rounds.py', 'lint.py', 'plan_view.py', 'record.py', 'migrate/compact.py')

REFUSAL_LINE = re.compile(r'[A-Za-z]*Error: \S.*')
BASE_KEYS = {
    'layout', 'event_id', 'store', 'argv', 'cwd', 'capture_runtime', 'actor', 'model', 'effort', 'selectors',
    'extra_inputs', 'membership_before', 'inputs_before', 'timeout_seconds', 'prior_records', 'prior_objects',
    'start', 'program', 'end', 'child_exit', 'signal', 'timeout', 'launch_error', 'membership_after',
    'inputs_after', 'artifacts', 'streams', 'inputs_stable', 'artifacts_present', 'accepted'}
BASE_RECEIPT = (b'# Check summary\n\n[Raw check record](result.json); [start](start.json); '
                b'[stdout](stdout.bin); [stderr](stderr.bin).\n\n'
                b'Immutable bytes: blobs/<sha256> aliases the initiative object pool. '
                b'Check [retirement status](retired.json) before reuse. Role finish: n/a. '
                b'Check passed is not deliverable accepted.\n')

DRIVER = '''
import importlib.util, json, os, runpy, sys
events, opened = [], []
WRITE = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC
WATCHED = ('os.mkdir', 'os.rmdir', 'os.remove', 'os.rename', 'os.symlink', 'os.link', 'os.truncate',
           'subprocess.Popen', 'os.system', 'os.posix_spawn', 'os.exec', 'os.fork', 'tempfile.mkdtemp',
           'tempfile.mkstemp', 'shutil.copyfile', 'shutil.rmtree', 'shutil.move')
def hook(name, args):
    if name == 'open':
        path, mode, flags = args
        opened.append(str(path))
        if (isinstance(mode, str) and any(c in mode for c in 'wax+')) or (isinstance(flags, int) and flags & WRITE):
            events.append(['write-open', str(path)])
    elif name in WATCHED:
        events.append([name])
sys.addaudithook(hook)
mode, events_path, script = sys.argv[1:4]
code, has_main = 0, None
try:
    if mode == 'import':
        spec = importlib.util.spec_from_file_location('probe_module', script)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        has_main = callable(getattr(module, 'main', None))
    else:
        sys.argv = [script] + sys.argv[4:]
        runpy.run_path(script, run_name='__main__')
except SystemExit as exc:
    if exc.code is None:
        code = 0
    elif isinstance(exc.code, int):
        code = exc.code
    else:
        sys.stderr.write(str(exc.code) + chr(10))
        code = 1
payload = json.dumps(dict(events=events, opened=opened, has_main=has_main))
with open(events_path, 'w') as stream:
    stream.write(payload)
sys.exit(code)
'''


def load_capture():
    spec = importlib.util.spec_from_file_location('shipped_capture_under_test', CAPTURE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def digest(data):
    return hashlib.sha256(data).hexdigest()


def snapshot(*roots):
    seen = {}
    for root in roots:
        for path in sorted(Path(root).rglob('*')):
            if path.is_symlink():
                seen[str(path)] = ('link', os.readlink(path))
            elif path.is_dir():
                seen[str(path)] = ('dir',)
            else:
                data = path.read_bytes()
                seen[str(path)] = ('file', len(data), digest(data))
    return seen


def say(line, stream=''):
    return 'printf "%s\\n" ' + shlex.quote(line) + (' >&2' if stream else '') + '\n'


def step(name, code=0):
    return say('TACKLE-STEP %s exit %s' % (name, code))


class Observation:
    def __init__(self, process, root):
        self.process = process
        self.receipt = None
        self.dir = None
        self.record = None
        text = process.stdout.strip()
        if text:
            self.receipt = Path(text)
            self.dir = self.receipt.parent
            self.record = json.loads((self.dir / 'result.json').read_text())


class Base(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        top = Path(self.temp.name).resolve()
        self.root = top / 'root'
        self.home = top / 'home'
        self.tmp = top / 'tmp'
        for path in (self.root, self.home, self.tmp, self.root / 'ws'):
            path.mkdir()
        self.env = {'PATH': os.environ.get('PATH', '/usr/bin:/bin'), 'HOME': str(self.home),
                    'TMPDIR': str(self.tmp), 'PYTHONDONTWRITEBYTECODE': '1'}

    def run_script(self, script, *args, cwd=None):
        return subprocess.run([sys.executable, '-I', '-B', str(script)] + [str(a) for a in args],
                              cwd=str(cwd or self.root), env=self.env, capture_output=True, text=True,
                              stdin=subprocess.DEVNULL, timeout=60)

    def run_audited(self, mode, script, *args, cwd=None):
        events = self.tmp.parent / 'audit-events.json'
        if events.exists():
            events.unlink()
        process = subprocess.run([sys.executable, '-I', '-B', '-c', DRIVER, mode, str(events), str(script)]
                                 + [str(a) for a in args], cwd=str(cwd or self.root), env=self.env,
                                 capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)
        return process, json.loads(events.read_text())

    def tree(self):
        return snapshot(self.root, self.home, self.tmp)

    def assert_one_line(self, process, pattern=None):
        lines = process.stderr.splitlines()
        self.assertEqual(len(lines), 1, process.stderr)
        self.assertNotIn('Traceback', process.stderr)
        if pattern is not None:
            self.assertRegex(lines[0], pattern)


class CompositeCheckTests(Base):
    def spec(self, **over):
        value = dict(workspace='ws', argv=['sh', 'check.sh'], selectors=[dict(glob='check.sh', required=True)],
                     artifacts=[], timeout_seconds=20)
        value.update(over)
        return value

    def observe(self, script, name='spec.json', **over):
        (self.root / 'check.sh').write_text(script)
        (self.root / name).write_text(json.dumps(self.spec(**over)))
        return Observation(self.run_script(CAPTURE, name), self.root)

    def expect(self, obs, code, accepted, state, evidence, child=0):
        self.assertEqual(obs.process.returncode, code, obs.process.stderr)
        self.assertEqual(obs.process.stderr, '')
        self.assertIs(obs.record['accepted'], accepted)
        self.assertEqual(obs.record['check_state'], state)
        self.assertEqual(obs.record['step_evidence'], evidence)
        self.assertEqual(obs.record['child_exit'], child)
        self.assertEqual(json.loads((obs.dir / 'start.json').read_text())['required_steps'],
                         obs.record['required_steps'])

    def test_every_required_step_evidenced_is_accepted(self):
        obs = self.observe(step('build') + step('verify'), required_steps=['build', 'verify'])
        self.expect(obs, 0, True, 'passed', {'build': [0], 'verify': [0]})
        self.assertEqual(load_capture().read_record(obs.dir, require_pass=True)['check_state'], 'passed')

    def test_failed_middle_step_is_not_hidden_by_a_final_zero_exit(self):
        script = 'false; printf "TACKLE-STEP build exit %s\\n" $?\n' + step('verify')
        obs = self.observe(script, required_steps=['build', 'verify'])
        self.expect(obs, 1, False, 'failed', {'build': [1], 'verify': [0]})
        receipt = (obs.dir / 'receipt.md').read_text()
        state = [line for line in receipt.splitlines() if line.startswith('Check state:')]
        self.assertEqual(len(state), 1)
        self.assertIn('failed', state[0])
        self.assertIn('build', state[0])
        self.assertEqual(obs.process.stdout.strip(), str(obs.receipt))

    def test_optional_step_that_recovers_still_passes(self):
        obs = self.observe(step('fast', 1) + step('fallback') + step('result'), required_steps=['result'])
        self.expect(obs, 0, True, 'passed', {'result': [0]})

    def test_declared_check_without_any_evidence_is_unverified(self):
        obs = self.observe(':\n', required_steps=['build', 'verify'])
        self.expect(obs, 1, False, 'unverified', {'build': [], 'verify': []})
        receipt = (obs.dir / 'receipt.md').read_text()
        state = [line for line in receipt.splitlines() if line.startswith('Check state:')]
        self.assertEqual(len(state), 1)
        for word in ('unverified', 'build', 'verify'):
            self.assertIn(word, state[0])
        self.assertTrue(obs.receipt.is_file())

    def test_only_the_exact_step_line_on_stdout_counts(self):
        shapes = [
            say('TACKLE-STEP build exit 0', 'err'),
            say('x TACKLE-STEP build exit 0'),
            say('see TACKLE-STEP build exit 0 above'),
            say('TACKLE-STEP built exit 0'),
            say('TACKLE-STEP build exit zero'),
            say('TACKLE-STEP build exit 0 ok'),
            say('TACKLE-STEP build exit 0x'),
            say('tackle-step build exit 0'),
            say('TACKLE-STEP  build exit 0'),
            say('TACKLE-STEP build exit -0'),
        ]
        for script in shapes:
            with self.subTest(script=script):
                obs = self.observe(script, required_steps=['build'])
                self.expect(obs, 1, False, 'unverified', {'build': []})

    def test_conflicting_lines_for_one_step_fail_in_either_order(self):
        for first, second in ((0, 1), (1, 0)):
            with self.subTest(order=(first, second)):
                obs = self.observe(step('build', first) + step('build', second), required_steps=['build'])
                self.expect(obs, 1, False, 'failed', {'build': [first, second]})

    def test_child_failure_after_clean_steps_is_failed_and_kept_apart(self):
        obs = self.observe(step('build') + 'exit 3\n', required_steps=['build'])
        self.expect(obs, 1, False, 'failed', {'build': [0]}, child=3)

    def test_timeout_and_signal_are_recorded_apart_from_step_evidence(self):
        obs = self.observe(step('build') + 'exec sleep 30\n', required_steps=['build'], timeout_seconds=1)
        self.assertEqual(obs.process.returncode, 1)
        self.assertIs(obs.record['timeout'], True)
        self.assertEqual(obs.record['check_state'], 'failed')
        self.assertEqual(obs.record['step_evidence'], {'build': [0]})
        self.assertIs(obs.record['accepted'], False)
        obs = self.observe(step('build') + 'kill -9 $$\n', required_steps=['build'])
        self.assertEqual(obs.process.returncode, 1)
        self.assertEqual(obs.record['signal'], 9)
        self.assertEqual(obs.record['child_exit'], -9)
        self.assertEqual(obs.record['check_state'], 'failed')
        self.assertIs(obs.record['accepted'], False)

    def test_undeclared_composite_keeps_the_base_acceptance_and_bytes(self):
        script = 'false; printf "TACKLE-STEP build exit %s\\n" $?\n' + step('verify')
        obs = self.observe(script)
        self.assertEqual(obs.process.returncode, 0)
        self.assertIs(obs.record['accepted'], True)
        self.assertEqual(set(obs.record), BASE_KEYS)
        self.assertEqual((obs.dir / 'receipt.md').read_bytes(), BASE_RECEIPT)

    def test_invalid_step_declarations_are_refused_without_any_effect(self):
        bad = [[], 'build', [1], [True], ['a', 'a'], [''], ['a b'], None, ['-x'], {'build': 0}]
        (self.root / 'check.sh').write_text(step('build'))
        for value in bad:
            with self.subTest(value=value):
                (self.root / 'spec.json').write_text(json.dumps(self.spec(required_steps=value)))
                before = self.tree()
                process = self.run_script(CAPTURE, 'spec.json')
                self.assertEqual(process.returncode, 1)
                self.assertEqual(process.stdout, '')
                self.assert_one_line(process, REFUSAL_LINE)
                self.assertEqual(self.tree(), before)

    def test_forged_records_are_rejected_by_the_reader(self):
        capture = load_capture()
        failed = self.observe('false; printf "TACKLE-STEP build exit %s\\n" $?\n' + step('verify'),
                              required_steps=['build', 'verify'])
        self.assertEqual(failed.record['child_exit'], 0)
        passed = self.observe(step('build') + step('verify'), name='second.json', required_steps=['build', 'verify'])
        unverified = self.observe(':\n', name='third.json', required_steps=['build'])
        edits = [
            (failed, lambda r: r.update(accepted=True, check_state='passed')),
            (failed, lambda r: (r.pop('check_state'), r.pop('step_evidence'), r.update(accepted=True))),
            (failed, lambda r: r.pop('check_state')),
            (failed, lambda r: r.pop('step_evidence')),
            (passed, lambda r: r['step_evidence'].update(build=[0, 0])),
            (passed, lambda r: r.update(step_evidence={'build': [True], 'verify': [0]})),
            (unverified, lambda r: r.update(check_state='passed', accepted=True)),
            (unverified, lambda r: r.update(check_state='passed')),
        ]
        for index, (item, edit) in enumerate(edits):
            with self.subTest(edit=index):
                path = item.dir / 'result.json'
                original = path.read_bytes()
                record = json.loads(original)
                edit(record)
                path.write_text(json.dumps(record))
                try:
                    with self.assertRaises(ValueError):
                        capture.read_record(item.dir)
                finally:
                    path.write_bytes(original)
        self.assertEqual(capture.read_record(passed.dir, require_pass=True)['check_state'], 'passed')
        self.assertEqual(capture.read_record(unverified.dir)['check_state'], 'unverified')
        with self.assertRaises(ValueError):
            capture.read_record(unverified.dir, require_pass=True)
        with self.assertRaises(ValueError):
            capture.read_record(failed.dir, require_pass=True)

    def test_step_keys_without_a_declaration_are_rejected(self):
        capture = load_capture()
        obs = self.observe(step('build'))
        path = obs.dir / 'result.json'
        record = json.loads(path.read_bytes())
        record['check_state'] = 'passed'
        path.write_text(json.dumps(record))
        with self.assertRaises(ValueError):
            capture.read_record(obs.dir)

    def test_unverified_record_cannot_serve_as_a_prior_record(self):
        first = self.observe(':\n', required_steps=['build'])
        self.assertEqual(first.record['check_state'], 'unverified')
        relative = str(first.dir.relative_to(self.root))
        (self.root / 'check.sh').write_text(step('build'))
        (self.root / 'next.json').write_text(json.dumps(self.spec(required_steps=['build'], prior_records=[relative])))
        before = self.tree()
        process = self.run_script(CAPTURE, 'next.json')
        self.assertEqual(process.returncode, 1)
        self.assertEqual(process.stdout, '')
        self.assert_one_line(process, REFUSAL_LINE)
        self.assertEqual(self.tree(), before)
        store = self.root / 'ws/evidence'
        self.assertFalse((store / '.lock').exists())
        self.assertEqual(list(store.glob('**/.pending-*')), [])


class CaptureAdmissionTests(Base):
    def write_spec(self, name='spec.json', **over):
        value = dict(workspace='ws', argv=['sh', 'check.sh'], selectors=[dict(glob='check.sh', required=True)],
                     artifacts=[], timeout_seconds=20)
        value.update(over)
        (self.root / name).write_text(json.dumps(value))
        (self.root / 'check.sh').write_text('exit 3\n')

    def test_usage_errors_exit_two_with_one_line_and_no_effect(self):
        (self.root / '--help').write_text('not a specification')
        for args in ((), ('a.json', 'b.json'), ('--help',), ('-x',)):
            with self.subTest(args=args):
                before = self.tree()
                process, audit = self.run_audited('run', CAPTURE, *args)
                self.assertEqual(process.returncode, 2)
                self.assert_one_line(process, r'usage: capture\.py <spec\.json>')
                self.assertEqual(process.stdout, '')
                self.assertEqual(self.tree(), before)
                self.assertEqual([p for p in audit['opened'] if p.endswith('--help')], [])
                self.assertEqual(audit['events'], [])

    def test_refused_specifications_name_their_error_and_leave_nothing(self):
        (self.root / 'directory.json').mkdir()
        (self.root / 'invalid.json').write_text('{not json')
        (self.root / 'list.json').write_text('[]')
        (self.root / 'noargv.json').write_text(json.dumps(dict(workspace='ws', selectors=[], artifacts=[], timeout_seconds=5)))
        (self.root / 'notimeout.json').write_text(json.dumps(dict(workspace='ws', argv=['true'], selectors=[], artifacts=[])))
        (self.root / 'traverse.json').write_text(json.dumps(dict(
            workspace='ws', argv=['true'], selectors=[dict(glob='../*', required=False)], artifacts=[], timeout_seconds=5)))
        (self.root / 'noartifacts.json').write_text(json.dumps(dict(
            workspace='ws', argv=['true'], selectors=[], timeout_seconds=5)))
        cases = {'missing': 'absent.json', 'directory': 'directory.json', 'invalid': 'invalid.json',
                 'list': 'list.json', 'no argv': 'noargv.json', 'no timeout': 'notimeout.json',
                 'outside': '../outside.json', 'selector': 'traverse.json', 'no artifacts': 'noartifacts.json'}
        for label, name in cases.items():
            with self.subTest(case=label):
                before = self.tree()
                process = self.run_script(CAPTURE, name)
                self.assertEqual(process.returncode, 1)
                self.assertEqual(process.stdout, '')
                self.assert_one_line(process, REFUSAL_LINE)
                self.assertEqual(self.tree(), before)

    def test_failed_child_keeps_its_receipt_and_a_refusal_has_none(self):
        self.write_spec()
        child = Observation(self.run_script(CAPTURE, 'spec.json'), self.root)
        self.assertEqual(child.process.returncode, 1)
        self.assertEqual(child.process.stderr, '')
        self.assertIsNotNone(child.receipt)
        self.assertEqual(child.record['child_exit'], 3)
        self.assertNotIn('check_state', child.record)
        store = self.root / 'ws/evidence'
        records = sorted(p.name for p in store.glob('observation-*'))
        (self.root / 'spec.json').write_text('{}')
        before = self.tree()
        refused = self.run_script(CAPTURE, 'spec.json')
        self.assertEqual(refused.returncode, 1)
        self.assertEqual(refused.stdout, '')
        self.assert_one_line(refused, REFUSAL_LINE)
        self.assertEqual(sorted(p.name for p in store.glob('observation-*')), records)
        self.assertEqual(self.tree(), before)


class RunnerAdmissionTests(Base):
    def config(self, **over):
        value = dict(workspace='ws', timeout_seconds=20, slug='demo', selectors=[])
        value.update(over)
        return value

    def test_usage_errors_exit_two_with_one_line_and_no_directory(self):
        for args in ((), ('a.json', 'b.json'), ('--help',), ('-x',)):
            with self.subTest(args=args):
                before = self.tree()
                process = self.run_script(RUNNER, *args)
                self.assertEqual(process.returncode, 2)
                self.assert_one_line(process, r'usage: lint_runner\.py <config\.json>')
                self.assertEqual(process.stdout, '')
                self.assertEqual(self.tree(), before)
                for pattern in ('lint-*', 'evidence', 'verification-records'):
                    self.assertEqual(list(self.root.rglob(pattern)), [])

    def test_refused_configurations_create_no_directory(self):
        capture_copy = self.root / 'capture_copy.py'
        capture_copy.write_bytes(CAPTURE.read_bytes() + b'# changed\n')
        files = {
            'invalid.json': '{not json',
            'list.json': '[]',
            'noslug.json': json.dumps({k: v for k, v in self.config().items() if k != 'slug'}),
            'nosel.json': json.dumps({k: v for k, v in self.config().items() if k != 'selectors'}),
            'legacy.json': json.dumps(dict(destination='dest', timeout_seconds=20, slug='demo')),
            'pin.json': json.dumps(self.config(capture_script='capture_copy.py')),
        }
        for name, text in files.items():
            (self.root / name).write_text(text)
        expected = {'absent.json': None, 'invalid.json': None, 'list.json': None, 'noslug.json': None,
                    'nosel.json': 'ValueError', 'legacy.json': 'ValueError', 'pin.json': 'ValueError'}
        for name, error in expected.items():
            with self.subTest(config=name):
                before = self.tree()
                process = self.run_script(RUNNER, name)
                self.assertEqual(process.returncode, 1)
                self.assertEqual(process.stdout, '')
                self.assert_one_line(process, REFUSAL_LINE)
                if error:
                    self.assertTrue(process.stderr.startswith(error + ':'), process.stderr)
                self.assertEqual(self.tree(), before)
                self.assertEqual(list(self.root.rglob('lint-*')), [])
        self.assertFalse((self.root / 'dest').exists())


class EntryScriptTests(Base):
    def test_evidence_script_import_is_inert_and_cli_refusals_are_one_line(self):
        process, audit = self.run_audited('import', EVIDENCE)
        self.assertEqual(audit['events'], [], process.stderr)
        self.assertIs(audit['has_main'], True)
        cases = {'no argument': (), 'help': ('--help',), 'outside': ('..',), 'absent workspace': ('nothing',),
                 'missing input': ('ws',)}
        for label, args in cases.items():
            with self.subTest(case=label):
                before = self.tree()
                result = self.run_script(EVIDENCE, *args)
                self.assertEqual(result.returncode, 1)
                self.assertEqual(result.stdout, '')
                self.assert_one_line(result)
                self.assertEqual(self.tree(), before)
                self.assertFalse((self.root / 'ws/evidence').exists())

    def prepared_fixture(self):
        (self.root / 'owned').mkdir()
        (self.root / 'records').mkdir()
        (self.root / 'owned/config.txt').write_bytes(b'version=old\n')
        (self.root / 'owned/revision.txt').write_bytes(b'fixture-initial\n')

    def test_prepared_job_import_is_inert_and_arguments_are_refused(self):
        self.prepared_fixture()
        before = self.tree()
        process, audit = self.run_audited('import', PREPARED)
        self.assertEqual(audit['events'], [], process.stderr)
        self.assertIs(audit['has_main'], True)
        self.assertEqual(self.tree(), before)
        for args in (('--help',), ('x',)):
            with self.subTest(args=args):
                result = self.run_script(PREPARED, *args)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, '')
                self.assert_one_line(result, r'usage: prepared_job_example\.py')
                self.assertEqual(self.tree(), before)
        applied = self.run_script(PREPARED)
        self.assertEqual(applied.returncode, 0, applied.stdout + applied.stderr)
        self.assertEqual((self.root / 'owned/config.txt').read_bytes(), b'version=new\n')

    def test_unreadable_profile_path_ends_with_one_line_and_no_effect(self):
        (self.root / 'folder').mkdir()
        for argument in ('absent.md', 'folder', '--unknown'):
            with self.subTest(argument=argument):
                before = self.tree()
                process = self.run_script(RETRO, argument)
                self.assertEqual(process.returncode, 1)
                self.assertEqual(process.stdout, '')
                self.assert_one_line(process, REFUSAL_LINE)
                self.assertEqual(self.tree(), before)
        helped = self.run_script(RETRO, '--help')
        self.assertEqual(helped.returncode, 0)
        self.assertEqual(helped.stdout, 'usage: retro_confidence.py <profile-path>\n'
                                        'Print confidence statistics for profile entries.\n')
        self.assertEqual(helped.stderr, '')
        bare = self.run_script(RETRO)
        self.assertEqual(bare.returncode, 2)
        self.assertEqual(bare.stderr, 'usage: retro_confidence.py <profile-path>\n')
        self.assertEqual(bare.stdout, '')
        (self.root / 'profile.md').write_text(
            '## Hypotheses\n\n- id: HM \u00b7 baseline \u00b7 confidence: x \u00b7 observations: '
            'a:\u2713@2026-01-01; b:\u2713@2026-01-02 \u00b7 status: active\n', encoding='utf-8')
        valid = self.run_script(RETRO, 'profile.md')
        self.assertEqual(valid.returncode, 0)
        self.assertEqual(valid.stdout, 'HM 2 0 2 0.3424 active\n')
        self.assertEqual(valid.stderr, '')

    def test_entries_outside_the_edited_set_leave_no_file(self):
        for name in OUTSIDE_SCOPE:
            for args in (('--help',), (), ('--unknown',)):
                before = self.tree()
                process = self.run_script(SCRIPTS / name, *args)
                self.assertEqual(self.tree(), before, (name, args))
                print('entry %s %s exit=%s stderr_lines=%s' % (name, ' '.join(args) or '(none)',
                      process.returncode, len(process.stderr.splitlines())), file=sys.stderr)

    def test_every_script_leaves_no_file_with_help_or_no_argument(self):
        scripts = sorted(SCRIPTS.rglob('*.py'))
        self.assertGreater(len(scripts), 10)
        for script in scripts:
            for args in (('--help',), ()):
                before = self.tree()
                process = self.run_script(script, *args)
                self.assertEqual(self.tree(), before, (str(script.relative_to(SCRIPTS)), args, process.stderr[-300:]))


if __name__ == '__main__':
    unittest.main()
