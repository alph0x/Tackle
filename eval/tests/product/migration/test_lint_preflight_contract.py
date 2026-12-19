import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[4]
COMPACT = ROOT / 'skills/tackle/scripts/migrate/compact.py'
INSTALL = str(ROOT / 'skills/tackle')
LINT = str(ROOT / 'skills/tackle/scripts/lint.py')
EMPTY = 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'
SOURCE_SHA = 'ab' * 32

PROBE = r'''
import importlib.util, json, os, stat, sys, tempfile, types
from pathlib import Path

script, lab, mode, *buckets = sys.argv[1:]
lab = Path(lab)
spec = importlib.util.spec_from_file_location('probe_compact', script)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

probe_tmp = lab / 'probe-tmp'
tempfile.tempdir = str(probe_tmp)
os.umask(0o022)
outside = lab / 'outside'
state = {'row': 0, 'built': False}
log = {}
real_mkdtemp = tempfile.mkdtemp
real_fchmod = os.fchmod


def counting_mkdtemp(*args, **kwargs):
    log['mkdtemp'] += 1
    return real_mkdtemp(*args, **kwargs)


def recording_fchmod(fd, asked):
    before = stat.S_IMODE(os.fstat(fd).st_mode)
    log['fchmod'].append([before, asked])
    return real_fchmod(fd, asked)


def fake_materialize(files, workspace, inventory=None):
    log['materialize'].append([str(workspace), files, inventory])
    Path(workspace).mkdir()


def fake_mirror(source, workspace):
    log['mirror'].append([str(source), str(workspace)])
    return ['mirror-a', 'mirror-b']


def fake_inventory(workspace):
    log['inventory'].append(str(workspace))
    return str(workspace)


def fake_inventory_sha(entries):
    return 'inv-1' if state['row'] in (10, 12) else 'inv-0'


def fake_identity(install):
    log['identity'].append(str(install))
    return 'other' if state['row'] in (11, 12) else 'cd' * 32


def build_cleanup_tree(base):
    base = Path(base)
    (base / 'locked' / 'inner').mkdir(parents=True)
    (base / 'locked' / 'inner' / 'f').write_text('x')
    os.chmod(base / 'locked' / 'inner', 0o400)
    os.chmod(base / 'locked', 0o400)
    os.symlink(str(outside), str(base / 'escape'))


def fake_row(argv, cwd):
    row = int(argv[4])
    state['row'] = row
    log['rows'].append({'row': row, 'argv': argv, 'cwd': str(cwd),
                        'present': (Path(cwd) / 'docs' / 'plans' / 'ws').is_dir()})
    if mode == 'cleanup' and not state['built']:
        state['built'] = True
        build_cleanup_tree(cwd)
    out, err, code, sig, timed_out, launch = b'', b'', 0, None, False, None
    if row == 5:
        code = 1
    elif row == 3:
        out, code = b'finding', 1
    elif row == 4:
        err = b'oops \xfe'
    elif row == 6:
        timed_out = True
    elif row == 7:
        code, sig = -9, 9
    elif row == 8:
        out, code = b'note \xff', 3
    elif row == 9:
        code, launch = 127, 'boom'
    return out, err, code, sig, timed_out, launch, 1.0, 2.0, 3.0


def make_writable(path):
    for current, directories, _ in os.walk(path):
        os.chmod(current, 0o700)


module._materialize = fake_materialize
module._mirror_citations = fake_mirror
module._inventory = fake_inventory
module._inventory_sha = fake_inventory_sha
module._install_identity = fake_identity
module._run_lint_row = fake_row
tempfile.mkdtemp = counting_mkdtemp
os.fchmod = recording_fchmod

results = []
try:
    probe_tmp.mkdir()
    if mode == 'cleanup':
        (outside / 'keep').mkdir(parents=True)
        (outside / 'keep' / 'note').write_text('keep')
        os.chmod(outside, 0o500)
    root = Path(lab / 'probe-source/docs/plans/ws')
    tree = types.SimpleNamespace(files='FILES', inventory='INVENTORY')
    for bucket in buckets:
        log.clear()
        log.update({'mkdtemp': 0, 'fchmod': [], 'materialize': [], 'mirror': [], 'inventory': [],
                    'identity': [], 'rows': []})
        state['row'] = 0
        state['built'] = False
        plan = {'operation_id': 'op-probe', 'source': {'sha256': 'ab' * 32},
                'observed': {'bucket': bucket}, 'install_sha256': 'cd' * 32}
        item = {'bucket': bucket, 'report': module._lint_preflight(root, tree, plan)}
        item.update({key: log[key] for key in log})
        item['listing'] = sorted(os.listdir(tempfile.tempdir))
        if mode == 'cleanup':
            item['outside_mode'] = stat.S_IMODE(os.stat(outside).st_mode)
            item['note_exists'] = (outside / 'keep' / 'note').exists()
        results.append(item)
finally:
    if outside.exists():
        os.chmod(outside, 0o700)
    if probe_tmp.exists():
        make_writable(probe_tmp)
print(json.dumps(results))
'''


def clean_row(row):
    return {'row': row, 'argv': [sys.executable, '-I', LINT, '--row', str(row), 'ws'],
            'child_exit': 0, 'signal': None, 'timeout': False, 'launch_error': None,
            'inputs_stable': True, 'verdict': 'PASS', 'stdout': '', 'stdout_sha256': EMPTY,
            'stderr': '', 'stderr_sha256': EMPTY}


class LintPreflightContractTests(unittest.TestCase):
    def preflight_probe(self, lab, mode, buckets):
        done = subprocess.run([sys.executable, '-I', '-B', '-c', PROBE, str(COMPACT), str(lab), mode, *buckets],
                              capture_output=True, timeout=60)
        self.assertEqual(done.returncode, 0, (done.stdout, done.stderr))
        return json.loads(done.stdout)

    def test_lint_preflight_skips_only_outside_the_5_and_lite_buckets(self):
        """The preflight skips every bucket except 5 and lite, with the exact skip report, and starts nothing."""
        with tempfile.TemporaryDirectory() as temporary:
            lab = Path(temporary).resolve()
            probe = self.preflight_probe(lab, 'rows', ['5', 'lite', '4', '6', '', 'Lite'])
            root = str(lab / 'probe-source/docs/plans/ws')
            self.assertEqual([item['bucket'] for item in probe], ['5', 'lite', '4', '6', '', 'Lite'])
            for item in probe[:2]:
                self.assertIsNone(item['report']['skipped'], item['bucket'])
                self.assertEqual(len(item['report']['rows']), 21, item['bucket'])
            for item in probe[2:]:
                self.assertEqual(item['report'], {
                    'schema': 'tackle-migration-lint-preflight/1', 'operation_id': 'op-probe',
                    'source_sha256': SOURCE_SHA, 'workspace': root,
                    'skipped': 'structure-requires-migration', 'rows': [], 'mirrored': []}, item['bucket'])
                self.assertEqual((item['mkdtemp'], item['materialize'], item['rows']), (0, [], []), item['bucket'])
                self.assertEqual(item['listing'], [], item['bucket'])

    def test_lint_preflight_report_pins_every_row_and_stability_input(self):
        """The bucket 5 report holds the exact header and rows 1 to 21, each with argv, outcome, stability and digests."""
        with tempfile.TemporaryDirectory() as temporary:
            lab = Path(temporary).resolve()
            item = self.preflight_probe(lab, 'rows', ['5'])[0]
            root = str(lab / 'probe-source/docs/plans/ws')
            report = item['report']
            self.assertEqual({key: value for key, value in report.items() if key != 'rows'}, {
                'schema': 'tackle-migration-lint-preflight/1', 'operation_id': 'op-probe',
                'source_sha256': SOURCE_SHA, 'workspace': root, 'skipped': None,
                'mirrored': ['mirror-a', 'mirror-b']})
            expected = [clean_row(row) for row in range(1, 22)]
            expected[2].update(verdict='FAIL', stdout='finding', child_exit=1,
                               stdout_sha256='8bf18252cb6dadd5f42fca108271e688696209cdb6fae22e32318b204e6eb37d')
            expected[3].update(verdict='ERROR', stderr='oops �',
                               stderr_sha256='1f7185fca7438ad7f38b7557d68d60a265efab5a7ed1f49a343970390a71a9ea')
            expected[4].update(verdict='ERROR', child_exit=1)
            expected[5].update(verdict='ERROR', timeout=True)
            expected[6].update(verdict='ERROR', child_exit=-9, signal=9)
            expected[7].update(verdict='WARN', stdout='note �', child_exit=3,
                               stdout_sha256='15e58d8744ade2b2f5d938769f6f2f82f888b3a546fd1188cdba6fbbe50fb7cb')
            expected[8].update(verdict='ERROR', child_exit=127, launch_error='boom')
            expected[9].update(verdict='ERROR', inputs_stable=False)
            expected[10].update(verdict='ERROR', inputs_stable=False)
            expected[11].update(verdict='ERROR', inputs_stable=False)
            self.assertEqual(report['rows'], expected)
            calls = item['rows']
            self.assertEqual([call['row'] for call in calls], list(range(1, 22)))
            self.assertEqual(len({call['cwd'] for call in calls}), 1)
            temp_root = Path(calls[0]['cwd'])
            workspace = str(temp_root / 'docs' / 'plans' / 'ws')
            self.assertTrue(all(call['present'] for call in calls))
            self.assertEqual(item['materialize'], [[workspace, 'FILES', 'INVENTORY']])
            self.assertEqual(item['mirror'], [[root, workspace]])
            self.assertEqual(item['inventory'], [workspace] * 22)
            self.assertEqual(item['identity'], [INSTALL] * 19)
            self.assertEqual(item['mkdtemp'], 1)
            self.assertEqual(item['listing'], [])

    def test_lint_preflight_cleanup_restores_owner_access_without_following_links(self):
        """The cleanup restores owner access on every copied directory, removes the whole tree and follows no link out."""
        with tempfile.TemporaryDirectory() as temporary:
            lab = Path(temporary).resolve()
            item = self.preflight_probe(lab, 'cleanup', ['5'])[0]
            self.assertEqual(len(item['report']['rows']), 21)
            self.assertEqual(item['listing'], [])
            self.assertEqual(sorted(item['fchmod']),
                             [[0o400, 0o700], [0o400, 0o700], [0o755, 0o755], [0o755, 0o755], [0o755, 0o755]])
            self.assertEqual(item['outside_mode'], 0o500)
            self.assertTrue(item['note_exists'])


if __name__ == '__main__':
    unittest.main()
