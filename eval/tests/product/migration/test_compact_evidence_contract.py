"""The compact migration's native-lint capture, its re-validation and the physical findings decide on exact inputs.

`compact.py`'s `_check_native` captures rows 1-21 as job receipts and resumes a capture only when the recorded
argv, cwd and workspace digests match. `_native_results` re-binds a capture to its stage, workspace and install
and re-derives every verdict. `_physical_findings` turns the checkpoint, candidate and receipts into the S, A, V
and Z finding lists. Each contract is driven here in-process with the module's collaborators replaced by
recorded stand-ins, so each test is fast and names the finding it expects; temporary synthetic data only.
"""
import contextlib
import copy
import importlib.util
import json
import os
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[4]
spec = importlib.util.spec_from_file_location('compact_evidence_contract', ROOT / 'skills/tackle/scripts/migrate/compact.py')
compact = importlib.util.module_from_spec(spec)
spec.loader.exec_module(compact)

TASK_ONE = 'T' + '-01'
TASK_TWO = 'T' + '-02'
TASK_NINE = 'T' + '-09'
WARN_ROWS = (8, 13, 15, 20, 21)
STABLE = 'inventory-stable'


class CheckNativeContract(unittest.TestCase):
    """`_check_native`: receipts per row, exact result records, and resume only on an identical capture."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name).resolve()
        self.install = self.base / 'install'
        (self.install / 'scripts').mkdir(parents=True)
        self.script = self.install / 'scripts' / 'lint.py'
        self.script.write_bytes(b'# lint stand-in\n')
        self.cwd = self.base / 'project'
        self.workspace = self.cwd / 'docs/plans/ws'
        self.workspace.mkdir(parents=True)
        self.job = self.base / 'job'
        self.job.mkdir()
        self.calls = []
        self.identity = 'install-ok'
        self.inventory = [STABLE]

    def row(self, argv, cwd):
        number = int(argv[4])
        self.calls.append(number)
        out, err, code, sig, timed_out, launch = b'', b'', 1 if number == 5 else 0, None, False, None
        if number == 6:
            timed_out = True
        if number == 9:
            code, launch = 127, 'boom'
        return out, err, code, sig, timed_out, launch, 1.0, 2.0, time.monotonic()

    def run_native(self):
        rows = {number: {'command_sha256': 'cmd-%d' % number} for number in range(1, 22)}
        with mock.patch.object(compact, '_run_lint_row', self.row), \
                mock.patch.object(compact, '_inventory', lambda root: self.inventory[0]), \
                mock.patch.object(compact, '_inventory_sha', lambda entries: entries), \
                mock.patch.object(compact, '_install_identity', lambda root: self.identity), \
                mock.patch.object(compact, 'canonical_rows', lambda source, digest, name: rows):
            return compact._check_native(self.install, self.cwd, 'ws', self.job, 'candidate', self.workspace,
                                         'source-sha', 'catalog-sha', 'install-ok')

    def argv(self, number):
        return [sys.executable, '-I', str(self.script), '--row', str(number), 'ws']

    def test_capture_records_each_row_under_its_receipt_names(self):
        checks = self.run_native()
        self.assertEqual(self.calls, list(range(1, 22)))
        self.assertEqual([check['row'] for check in checks], list(range(1, 22)))
        self.assertEqual(set().union(*(set(check) for check in checks)), {'row', 'result'})
        for number, check in zip(range(1, 22), checks):
            prefix = 'receipts/candidate/row-%02d-' % number
            self.assertEqual(check['result']['path'], prefix + 'result.json')
            result = json.loads((self.job / check['result']['path']).read_bytes())
            self.assertEqual(result['stdout']['path'], prefix + 'stdout.bin')
            self.assertEqual(result['stderr']['path'], prefix + 'stderr.bin')
            runtime = result.pop('runtime')
            self.assertTrue(0 <= runtime < 60, runtime)
            timed_out, launch = number == 6, 'boom' if number == 9 else None
            code = 127 if number == 9 else 1 if number == 5 else 0
            self.assertEqual(result, {
                'row': number, 'argv': self.argv(number), 'cwd': str(self.cwd), 'start': 1.0, 'end': 2.0,
                'actor': str(os.getuid()), 'script_sha256': compact._sha(b'# lint stand-in\n'),
                'command_sha256': 'cmd-%d' % number, 'exit': code, 'child_exit': code, 'signal': None,
                'timeout': timed_out, 'launch_error': launch, 'complete': not timed_out and launch is None,
                'inputs_stable': True, 'artifacts_present': True,
                'verdict': 'ERROR' if number in (6, 9) else 'PASS',
                'stdout': result['stdout'], 'stderr': result['stderr'], 'workspace': str(self.workspace),
                'workspace_sha256_before': STABLE, 'workspace_sha256_after': STABLE,
                'install_sha256': 'install-ok', 'catalog_sha256': 'catalog-sha', 'source_sha256': 'source-sha'},
                number)

    def test_a_changed_install_makes_every_row_unstable(self):
        self.identity = 'install-changed'
        checks = self.run_native()
        for check in checks:
            result = json.loads((self.job / check['result']['path']).read_bytes())
            self.assertEqual((result['inputs_stable'], result['verdict']), (False, 'ERROR'), check['row'])

    def test_an_identical_capture_resumes_without_running_a_row(self):
        first = self.run_native()
        self.calls.clear()
        self.assertEqual(self.run_native(), first)
        self.assertEqual(self.calls, [])

    def test_a_capture_that_differs_in_one_binding_is_refused(self):
        self.run_native()
        result_path = self.job / 'receipts/candidate/row-01-result.json'
        original = result_path.read_bytes()
        for key, value in (('argv', ['other']), ('cwd', '/elsewhere'), ('workspace_sha256_before', 'drift'),
                           ('workspace_sha256_after', 'drift')):
            with self.subTest(key=key):
                record = json.loads(original)
                record[key] = value
                result_path.write_bytes(compact._canonical(record))
                self.calls.clear()
                with self.assertRaises(compact.PendingError) as raised:
                    self.run_native()
                self.assertEqual(str(raised.exception), 'existing-native-capture-conflict')
                self.assertEqual(self.calls, [])
        result_path.write_bytes(original)

    def test_an_interrupted_row_capture_is_refused(self):
        for stream in ('stdout.bin', 'stderr.bin'):
            with self.subTest(stream=stream):
                for path in self.job.rglob('*'):
                    if path.is_file():
                        path.unlink()
                (self.job / 'receipts/candidate').mkdir(parents=True, exist_ok=True)
                (self.job / ('receipts/candidate/row-01-' + stream)).write_bytes(b'partial')
                self.calls.clear()
                with self.assertRaises(compact.PendingError) as raised:
                    self.run_native()
                self.assertEqual(str(raised.exception), 'interrupted-native-capture-unresolved')
                self.assertEqual(self.calls, [])


class NativeResultsContract(unittest.TestCase):
    """`_native_results`: a capture is bound to its stage, workspace, install and rows, and verdicts re-derive."""

    def setUp(self):
        self.script = Path(compact.__file__).resolve().parents[2] / 'scripts/lint.py'
        self.workspace = Path('/project/docs/plans/ws')
        self.cwd = Path('/project')
        self.state = {'source_sha256': 'source', 'install_sha256': 'install', 'catalog_sha256': 'catalog'}
        self.results = {}
        for number in range(1, 22):
            self.results['receipts/pre-stamp/row-%02d-result.json' % number] = {
                'row': number, 'argv': [sys.executable, '-I', str(self.script), '--row', str(number), 'ws'],
                'cwd': '/project', 'workspace': '/project/docs/plans/ws', 'script_sha256': 'script',
                'command_sha256': 'cmd-%d' % number, 'source_sha256': 'source', 'catalog_sha256': 'catalog',
                'install_sha256': 'install', 'exit': 1 if number == 5 else 0, 'child_exit': 1 if number == 5 else 0,
                'workspace_sha256_before': 'tree', 'workspace_sha256_after': 'tree', 'timeout': False,
                'launch_error': None, 'signal': None, 'inputs_stable': True, 'artifacts_present': True,
                'verdict': 'PASS', 'stdout': {'path': 'out', 'sha256': '0'}, 'stderr': {'path': 'err', 'sha256': '0'}}

    def capture(self):
        return {'schema': 'tackle-migration-capture/1', 'stage': 'pre-stamp', 'workspace': str(self.workspace),
                'cwd': str(self.cwd), 'source_sha256': 'source', 'candidate_sha256': 'tree', 'install_sha256': 'install',
                'catalog_sha256': 'catalog', 'mirrored': [],
                'checks': [{'row': number, 'result': {'path': 'receipts/pre-stamp/row-%02d-result.json' % number,
                                                       'sha256': '0'}} for number in range(1, 22)]}

    def native(self, capture):
        rows = {number: {'command_sha256': 'cmd-%d' % number} for number in range(1, 22)}
        with mock.patch.object(compact, '_validate_mirror', lambda entry, cwd, stage: None), \
                mock.patch.object(compact, '_validate_reference_graph',
                                  lambda job, state, ref: compact._canonical(self.results[ref['path']])), \
                mock.patch.object(compact, '_evidence_checked', lambda job, state, ref: (ref, None, b'')), \
                mock.patch.object(compact, '_sha', lambda data: 'script'), \
                mock.patch.object(compact, 'canonical_rows', lambda source, digest, name: rows):
            return compact._native_results('/job', self.state, capture, self.workspace, self.cwd, 'pre-stamp', 'tree')

    def refused(self, capture, message, error=compact.PendingError):
        with self.assertRaises(error) as raised:
            self.native(capture)
        self.assertIs(type(raised.exception), error)
        self.assertEqual(str(raised.exception), message)

    def test_a_bound_capture_returns_its_rows(self):
        self.assertEqual([result['row'] for result in self.native(self.capture())], list(range(1, 22)))

    def test_each_capture_binding_is_checked(self):
        for key, value in (('schema', 'other/1'), ('stage', 'post-stamp'), ('workspace', '/other'), ('cwd', '/other'),
                           ('candidate_sha256', 'x'), ('source_sha256', 'x'), ('install_sha256', 'x'),
                           ('catalog_sha256', 'x'), ('mirrored', {})):
            with self.subTest(key=key):
                capture = self.capture()
                capture[key] = value
                self.refused(capture, 'native-capture-binding-conflict:pre-stamp')

    def test_capture_shape_and_row_coverage_are_checked(self):
        capture = self.capture()
        del capture['mirrored']
        self.refused(capture, 'invalid-capture-keys', compact.MigrationError)
        capture = self.capture()
        capture['checks'] = capture['checks'][:-1]
        self.refused(capture, 'native-capture-row-coverage:pre-stamp')
        capture = self.capture()
        capture['checks'][0]['extra'] = True
        self.refused(capture, 'invalid-native-check-keys', compact.MigrationError)

    def test_each_child_binding_is_checked(self):
        for key, value in (('row', 2), ('argv', ['x']), ('cwd', '/other'), ('workspace', '/other'),
                           ('script_sha256', 'x'), ('command_sha256', 'x'), ('source_sha256', 'x'),
                           ('catalog_sha256', 'x'), ('install_sha256', 'x'), ('exit', '0'), ('exit', 1),
                           ('workspace_sha256_before', 'x'), ('workspace_sha256_after', 'x')):
            with self.subTest(key=key, value=value):
                saved = copy.deepcopy(self.results)
                self.results['receipts/pre-stamp/row-03-result.json'][key] = value
                self.refused(self.capture(), 'native-child-binding-conflict:pre-stamp:3')
                self.results = saved

    def test_a_recorded_verdict_that_does_not_re_derive_is_refused(self):
        self.results['receipts/pre-stamp/row-03-result.json']['verdict'] = 'FAIL'
        self.refused(self.capture(), 'native-verdict-drift')


def report(header, lines):
    return ('report %s %s' % (header, ','.join(lines))).encode()


class PhysicalFindingsContract(unittest.TestCase):
    """`_physical_findings`: each input defect yields exactly its named finding, and a clean candidate yields none."""

    ALLOWED = ['AGENTS.md', 'README.md', 'task-board.md', 'plan.md', 'design-contract.md', 'decisions.md',
               'questions.md', 'reference.md', 'history.md', 'resource-usage.md', 'current-work.md',
               'handoff-brief.md', 'map-delta.json', 'requirements-delta.md', 'plan-view.html', 'plan-view.stamp.js',
               '.context-lock']

    def world(self):
        files = {name: b'old ' + name.encode() for name in self.ALLOWED}
        files.update({'notes/kept.md': b'kept\n', ('tasks/' + TASK_ONE + '.md'): b'brief one\n'})
        inventory = {'notes/kept.md': {'type': 'file', 'mode': 0o644}, 'notes': {'type': 'directory', 'mode': 0o755}}
        return {
            'original': dict(files), 'expected': dict(files), 'current': dict(files),
            'methodology': 'Tackle 10.2.0', 'gaps': [(TASK_NINE, 'gap')], 'classification': 'known',
            'checkpoint_inventory': {'a': {'type': 'file', 'mode': 0o644}}, 'checkpoint_sha256': None,
            'probe_inventory': None, 'restored': None,
            'mapped': dict(inventory), 'candidate_inventory': dict(inventory), 'final_inventory': None,
            'schema_current': '5', 'schema_expected': '5', 'context_error': None,
            'old_states': [(TASK_ONE, 'Ready')], 'new_states': None, 'erratum': False, 'body_preserved': True,
            'receipt_lines': {}, 'lite_expected': 'Ready', 'lite_current': None,
            'pre': [{'row': number, 'verdict': 'PASS'} for number in range(1, 22)],
            'post': [{'row': number, 'verdict': 'PASS'} for number in range(1, 22)],
            'marker': {'operation_id': 'op', 'target_methodology': '10.8.0', 'revision': 'rev'},
            'methodology_current': 'Tackle 10.8.0'}

    def findings(self, **changes):
        world = self.world()
        world.update(changes)
        base = Path('/lab')
        job = base / 'job'
        candidate = job / 'candidate-project/docs/plans/demo'
        checkpoint = job / 'checkpoint'
        probe = job / 'restore-probe'
        sha = compact._inventory_sha
        checkpoint_sha = sha(world['checkpoint_inventory'])
        state = {'candidate': str(candidate), 'checkpoint': str(checkpoint), 'operation_id': 'op',
                 'checkpoint_sha256': world['checkpoint_sha256'] or checkpoint_sha, 'candidate_sha256': 'candidate',
                 'source_sha256': 'source'}
        manifest = {'observed': {'methodology': world['methodology'], 'classification': world['classification']},
                    'context': {'date': '2026-12-09'}}
        catalog = {'target_methodology': '10.8.0', 'revision': 'rev'}
        current, expected, original = world['current'], world['expected'], world['original']
        marker = dict({'after_sha256': compact._sha(current.get('history.md', b''))}, **world['marker'])
        receipts = {
            'pre-stamp.json': 'pre', 'post-stamp.json': 'post',
            'transition.json': {'before_inventory': {'before': {'type': 'file', 'mode': 0o644}},
                                'final_inventory': world['final_inventory'] or world['candidate_inventory']},
            'restore-probe.json': {'restored_inventory_sha256': world['restored'] or checkpoint_sha},
            'marker.json': marker}
        inventories = {str(checkpoint): world['checkpoint_inventory'], str(candidate): world['candidate_inventory'],
                       str(probe): world['probe_inventory'] or world['checkpoint_inventory']}
        trees = {str(checkpoint): original, str(candidate): current}
        native_seen = []

        def native(job_path, state_value, capture, workspace, cwd, stage, expected_hash):
            native_seen.append((capture, stage, str(workspace), str(cwd)))
            return world[capture]

        def context(path):
            if world['context_error']:
                raise ValueError(world['context_error'])

        def board(files):
            return None, None, (world['new_states'] if files is current and world['new_states'] is not None
                                else world['old_states'])

        def lite(files):
            return world['lite_current'] if files is current and world['lite_current'] is not None else world['lite_expected']

        patches = {
            '_recheck_mirrors': lambda job_path: None,
            '_tree': lambda path: types.SimpleNamespace(files=trees[str(path)]),
            '_inventory': lambda path: copy.deepcopy(inventories[str(path)]),
            '_adapter_chain': lambda files, methodology, context_value, directories=None: expected,
            '_selection_lifecycle_findings': lambda *args: [],
            '_supported_methodology': lambda files, target: None,
            '_history_usage_prefix_findings': lambda before, after: [],
            '_closed_receipt_gaps': lambda files: world['gaps'],
            '_read_json': lambda path: copy.deepcopy(receipts[Path(path).name]),
            '_native_results': native,
            'schema': types.SimpleNamespace(schema_of=lambda files: world['schema_current'] if files is current
                                            else world['schema_expected']),
            'Context': context,
            '_declared_briefs': lambda files: {},
            '_board_observation': board,
            '_closed_erratum_authorized': lambda *args: world['erratum'],
            '_closed_report_body_preserved': lambda before, after, status: world['body_preserved'],
            '_brief_receipt_lines': lambda data: world['receipt_lines'][data],
            '_transformed_inventory': lambda *args: world['mapped'],
            '_lite_state': lite,
            '_readiness': lambda path, manifest_value, results: {'findings': []},
            '_methodology': lambda files: world['methodology_current'],
            '_dated_history': lambda *args: None,
        }
        with contextlib.ExitStack() as stack:
            for name, value in patches.items():
                stack.enter_context(mock.patch.object(compact, name, value))
            failures, readiness = compact._physical_findings(str(job), state, manifest, catalog)
        self.assertEqual(native_seen, [('pre', 'pre-stamp', str(candidate), '/lab/job/candidate-project'),
                                       ('post', 'post-stamp', str(candidate), '/lab/job/candidate-project')])
        return failures

    def assertFindings(self, failures, **expected):
        self.assertEqual(failures, dict({'S': [], 'A': [], 'V': [], 'Z': []}, **expected))

    def test_a_clean_candidate_has_no_finding(self):
        self.assertFindings(self.findings())

    def test_receipt_gaps_are_checked_only_before_tackle_10_2(self):
        gap = [('closed-receipt-incomplete:' + TASK_NINE)]
        for methodology, found in ((None, gap), ('Tackle 10.1.9', gap), ('Tackle 10.1', gap), ('Tackle 9.4.0 candidate', gap),
                                   ('Tackle 10.2', []), ('Tackle 10.2.0', []), ('Tackle 10.2.1', []), ('Tackle 11.0', []),
                                   ('Custom process', [])):
            with self.subTest(methodology=methodology):
                self.assertFindings(self.findings(methodology=methodology), A=found)

    def test_checkpoint_structure_and_context_findings(self):
        self.assertFindings(self.findings(checkpoint_sha256='other'), S=['checkpoint-drift'],
                            V=['restore-probe-drift', 'restore-probe-receipt-drift'])
        self.assertFindings(self.findings(schema_current='lite', schema_expected='4'))
        self.assertFindings(self.findings(schema_current='4'), S=['target-structure-missing'])
        self.assertFindings(self.findings(context_error='context-refused'), A=['context-refused'])

    def test_declared_procedure_carriers_may_change(self):
        current = dict(self.world()['current'])
        for name in self.ALLOWED:
            if name != 'history.md':
                current[name] = b'prepared ' + name.encode()
        self.assertFindings(self.findings(current=current))

    def test_other_preserved_bytes_must_not_change(self):
        current = dict(self.world()['current'], **{'notes/kept.md': b'changed\n'})
        self.assertFindings(self.findings(current=current), A=['preserved-bytes-drift:notes/kept.md'])

    def test_briefs_of_open_and_closed_tasks(self):
        changed = dict(self.world()['current'], **{('tasks/' + TASK_ONE + '.md'): b'prepared brief\n'})
        self.assertFindings(self.findings(current=changed, old_states=[(TASK_ONE, 'Ready'), (TASK_TWO, 'Ready')]))
        for status in ('Complete', 'Skipped', 'Unverifiable'):
            with self.subTest(status=status):
                states = [(TASK_ONE, status)]
                self.assertFindings(self.findings(current=changed, old_states=states),
                                    A=[('closed-brief-changed-without-authorized-erratum:' + TASK_ONE),
                                       ('preserved-bytes-drift:tasks/' + TASK_ONE + '.md')])
                self.assertFindings(self.findings(current=changed, old_states=states, erratum=True))
                self.assertFindings(self.findings(old_states=states))

    def test_historical_reports_keep_their_body_and_receipts(self):
        def run(current_report, body_preserved=True, prior=('H', ['a']), now=('H', ['a'])):
            expected = dict(self.world()['expected'], **{('reports/' + TASK_ONE + '-report.md'): report(*prior)})
            current = dict(self.world()['current'])
            if current_report is not None:
                current[('reports/' + TASK_ONE + '-report.md')] = current_report
            lines = {report(*prior): prior if prior[0] is not None else None}
            if current_report is not None:
                lines[current_report] = now
            return self.findings(expected=expected, original=expected, current=current, body_preserved=body_preserved,
                                 receipt_lines=lines)
        self.assertFindings(run(report('H', ['a'])))
        self.assertFindings(run(report('H', ['a', 'b']), now=('H', ['a', 'b'])))
        self.assertFindings(run(report('X', ['a']), prior=('', ['a']), now=('X', ['a'])))
        self.assertFindings(run(None), A=[('historical-report-rewritten:' + TASK_ONE)])
        self.assertFindings(run(report('H', ['a']), body_preserved=False), A=[('historical-report-rewritten:' + TASK_ONE)])
        self.assertFindings(run(report('H', ['a']), now=None), A=[('historical-report-receipt-invalid:' + TASK_ONE)])
        self.assertFindings(run(report('X', ['a']), now=('X', ['a'])), A=[('historical-report-receipt-rewritten:' + TASK_ONE)])
        self.assertFindings(run(report('H', ['b']), now=('H', ['b'])), A=[('historical-report-receipt-rewritten:' + TASK_ONE)])

    def test_historical_report_with_unreadable_prior_receipts_is_invalid(self):
        expected = dict(self.world()['expected'], **{('reports/' + TASK_ONE + '-report.md'): b'prior'})
        current = dict(self.world()['current'], **{('reports/' + TASK_ONE + '-report.md'): b'now'})
        self.assertFindings(self.findings(expected=expected, original=expected, current=current,
                                          receipt_lines={b'prior': None, b'now': ('H', ['a'])}),
                            A=[('historical-report-receipt-invalid:' + TASK_ONE)])

    def test_preserved_types_and_modes(self):
        world = self.world()
        mode = dict(world['candidate_inventory'], **{'notes/kept.md': {'type': 'file', 'mode': 0o600}})
        self.assertFindings(self.findings(candidate_inventory=mode, final_inventory=mode),
                            S=['preserved-type-or-mode-drift:notes/kept.md'])
        kind = dict(world['candidate_inventory'], **{'notes/kept.md': {'type': 'symlink', 'mode': 0o644, 'target': 'x'}})
        self.assertFindings(self.findings(candidate_inventory=kind, final_inventory=kind),
                            S=['preserved-type-or-mode-drift:notes/kept.md'])
        target = dict(world['candidate_inventory'], **{'notes/kept.md': {'type': 'file', 'mode': 0o644, 'target': 'x'}})
        self.assertFindings(self.findings(candidate_inventory=target, final_inventory=target),
                            S=['preserved-type-or-mode-drift:notes/kept.md'])
        missing = {key: value for key, value in world['candidate_inventory'].items() if key != 'notes/kept.md'}
        self.assertFindings(self.findings(candidate_inventory=missing, final_inventory=missing),
                            S=['preserved-type-or-mode-drift:notes/kept.md'])

    def test_task_state_lite_state_and_classification(self):
        self.assertFindings(self.findings(new_states=[(TASK_ONE, 'Complete')]), A=['migration-changed-task-state'])
        for state in ('Ready', 'running', 'blocked'):
            with self.subTest(state=state):
                self.assertFindings(self.findings(schema_expected='lite', lite_expected=state))
        lite = ['lite-state-unknown-closed-or-changed']
        self.assertFindings(self.findings(schema_expected='lite', lite_expected='done'), A=lite)
        self.assertFindings(self.findings(schema_expected='lite', lite_expected='Ready', lite_current='running'), A=lite)
        self.assertFindings(self.findings(schema_expected='5', lite_expected='done'))
        self.assertFindings(self.findings(classification='unknown'), A=['workspace-closure-or-state-unknown'])

    def test_native_verdicts_allow_warn_only_on_warn_rows(self):
        warn = [{'row': number, 'verdict': 'WARN' if number in WARN_ROWS else 'PASS'} for number in range(1, 22)]
        self.assertFindings(self.findings(pre=warn, post=warn))
        bad = [{'row': number, 'verdict': {3: 'FAIL', 4: 'WARN'}.get(number, 'PASS')} for number in range(1, 22)]
        self.assertFindings(self.findings(pre=bad, post=bad),
                            V=['pre-stamp:row3:FAIL', 'pre-stamp:row4:WARN', 'post-stamp:row3:FAIL', 'post-stamp:row4:WARN'])

    def test_restore_probe_marker_and_methodology(self):
        self.assertFindings(self.findings(probe_inventory={'other': {'type': 'file', 'mode': 0o644}}), V=['restore-probe-drift'])
        self.assertFindings(self.findings(restored='other'), V=['restore-probe-receipt-drift'])
        world = self.world()
        for key in ('operation_id', 'target_methodology', 'revision', 'after_sha256'):
            with self.subTest(key=key):
                marker = dict(world['marker'])
                marker[key] = 'other'
                self.assertFindings(self.findings(marker=marker), Z=['marker-stamp-transition-drift'])
        self.assertFindings(self.findings(final_inventory={'other': {'type': 'file', 'mode': 0o644}}),
                            Z=['marker-stamp-transition-drift'])
        self.assertFindings(self.findings(methodology_current='Tackle 10.7.0'), Z=['methodology-not-current'])
        without = {key: value for key, value in world['current'].items() if key != 'AGENTS.md'}
        self.assertFindings(self.findings(current=without, methodology_current='Tackle 10.7.0'))


if __name__ == '__main__':
    unittest.main()
