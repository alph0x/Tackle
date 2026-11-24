"""A release registry result stays verifiable after its records tree moves.

Guarantee: `full_registry.py` stores the path of `results.json` relative to its metadata file beside the hash,
and `release_support.registry` opens the copy through that reference. The reader refuses a changed byte, a
missing copy and a reference that leaves the package, never falls back to the absolute `results` field or to a
sibling copy, and labels a legacy record that has only the absolute field.
Concrete fault: a producer that writes only the absolute path, a reader that opens the absolute path first, joins
the reference without the escape and symlink checks, checks only the hash, guesses a sibling copy for a legacy
record, or prints a path in a diagnostic.
Consumer: the controller's `ci-replay` phase through `support.registry`. Valid alternative: a package placed
deeper under another root with a nested results directory is accepted.
Every case runs the real producer and the real reader on a disposable repository with a stub suite runner.
"""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[5]
PRODUCER = ROOT / 'maintaining/release/full_registry.py'
CI_REPLAY = ROOT / 'maintaining/release/ci_replay.py'
VERSION = tuple(sys.version_info[:3])

_HELPER = importlib.util.spec_from_file_location('release_identity_fixture', Path(__file__).with_name('test_release_identity.py'))
helper = importlib.util.module_from_spec(_HELPER)
_HELPER.loader.exec_module(helper)
_SUPPORT = importlib.util.spec_from_file_location('release_support_under_test', ROOT / 'maintaining/release/release_support.py')
support = importlib.util.module_from_spec(_SUPPORT)
_SUPPORT.loader.exec_module(support)

STUB = '''import argparse, json, pathlib
parser = argparse.ArgumentParser()
parser.add_argument('--phase')
parser.add_argument('--output')
parser.add_argument('--changed', action='append', default=[])
args = parser.parse_args()
out = pathlib.Path(args.output)
out.mkdir(parents=True)
%s
'''
PASSING = STUB % "(out / 'results.json').write_text(json.dumps({'passed': True, 'complete': True, 'tests': 7}))"
FAILING = STUB % "(out / 'results.json').write_text(json.dumps({'passed': False, 'complete': True, 'tests': 7}))"
SILENT = STUB % 'pass'

MISSING = 'registry results copy missing'
LEAVES = 'registry results reference leaves the package'
MALFORMED = 'registry results reference malformed'
LEGACY_GONE = 'registry legacy results path missing'
NO_REFERENCE = 'registry result reference missing'
DRIFT = 'registry result bytes drift'
DIAGNOSTICS = {MISSING, LEAVES, MALFORMED, LEGACY_GONE, NO_REFERENCE, DRIFT}
BASE_KEYS = {'argv', 'cwd', 'start', 'timeout_seconds', 'timeout', 'launch_error', 'native_exit', 'cleanup_errors',
             'pid', 'finish', 'stdout_sha256', 'stderr_sha256', 'exit', 'signal', 'complete', 'passed', 'revision',
             'interpreter', 'interpreter_identity', 'changed_paths', 'results', 'revision_after', 'results_sha256',
             'tests'}


class Shim:
    def __init__(self, cleanup):
        self.addCleanup = cleanup


class Produced:
    """One real producer run: the fixture, the records directory, the metadata file and the candidate."""

    def __init__(self, case, stub=PASSING):
        self.fixture = helper.Fixture(case)
        self.fixture.commit(files={'skills/tackle/SKILL.md': '**Tackle 2.3.4**\n', 'eval/run_suites.py': stub})
        self.fixture.seal()
        self.candidate = self.fixture.git('rev-parse', 'HEAD')
        self.records = self.fixture.root / 'out/records'
        argv = [sys.executable, '-I', '-B', str(PRODUCER), '--config', str(self.fixture.config),
                '--repo', str(self.fixture.repo), '--workspace', str(self.fixture.workspace),
                '--candidate', self.candidate, '--records', str(self.records), '--version', '2.3.4',
                '--interpreter', sys.executable, '--label', 'py310']
        self.result = subprocess.run(argv, cwd=self.fixture.root, env=self.fixture.env, capture_output=True, text=True)
        found = sorted(self.records.glob('*.metadata.json'))
        self.meta = found[0] if found else None

    @property
    def name(self):
        return self.meta.name[:-len('.metadata.json')]

    def data(self, meta=None):
        return json.loads((meta or self.meta).read_text())


class PortableResults(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.shared = Produced(Shim(cls.addClassCleanup))

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.work = Path(os.path.realpath(self.temp.name))

    def read(self, meta, produced=None):
        return support.registry(meta, VERSION, sys.executable, (produced or self.shared).candidate)

    def refuse(self, meta, text, produced=None):
        with self.assertRaises(ValueError) as caught:
            self.read(meta, produced)
        self.assertEqual(str(caught.exception), text)

    def copy(self, produced=None, under=None):
        """Copy the whole records directory, symlinks preserved; return the copied metadata file."""
        produced = produced or self.shared
        target = Path(under or self.work / 'pkg')
        shutil.copytree(produced.records, target, symlinks=True)
        return target / produced.meta.name

    def edit(self, meta, **fields):
        data = json.loads(meta.read_text())
        for key, value in fields.items():
            if value is KeyError:
                data.pop(key, None)
            else:
                data[key] = value
        meta.write_text(json.dumps(data))

    def results_of(self, meta, produced=None):
        return meta.parent / (produced or self.shared).name / 'results.json'

    def test_producer_stores_a_relative_reference_beside_the_hash(self):
        shared = self.shared
        self.assertEqual(shared.result.returncode, 0, shared.result.stdout + shared.result.stderr)
        data = shared.data()
        self.assertEqual(data['results_ref'], shared.name + '/results.json')
        self.assertFalse(os.path.isabs(data['results_ref']))
        self.assertNotIn('..', data['results_ref'].split('/'))
        copy = shared.records / data['results_ref']
        self.assertEqual(data['results_sha256'], hashlib.sha256(copy.read_bytes()).hexdigest())
        self.assertEqual(data['results'], str(shared.records / shared.name / 'results.json'))
        self.assertEqual(set(data), BASE_KEYS | {'results_ref'})

    def test_relocated_package_reads_after_the_original_tree_is_deleted(self):
        produced = Produced(self)
        before = self.read(produced.meta, produced)
        moved = self.work / 'elsewhere/deeper'
        moved.parent.mkdir()
        shutil.copytree(produced.records, moved, symlinks=True)
        shutil.rmtree(produced.fixture.root / 'out')
        after = self.read(moved / produced.meta.name, produced)
        self.assertEqual(after.pop('record'), str(moved / produced.meta.name))
        self.assertEqual(after, {key: value for key, value in before.items() if key != 'record'})
        self.assertIs(after['passed'], True)
        self.assertIs(after['complete'], True)
        self.assertEqual(after['tests'], 7)

    def test_changed_byte_is_refused(self):
        meta = self.copy()
        results = self.results_of(meta)
        raw = results.read_bytes()
        results.write_bytes(b'[' + raw[1:])
        self.refuse(meta, DRIFT)

    def test_missing_copy_is_refused(self):
        meta = self.copy()
        self.results_of(meta).unlink()
        self.refuse(meta, MISSING)
        shutil.rmtree(self.results_of(meta).parent)
        self.refuse(meta, MISSING)

    def test_reference_that_leaves_the_package_is_refused(self):
        meta = self.copy(under=self.work / 'box/pkg')
        results = self.results_of(meta)
        outside = self.work / 'box/outside'
        outside.mkdir()
        shutil.copy2(results, outside / 'results.json')
        name = self.shared.name
        (meta.parent / 'linkdir').symlink_to(name)
        (meta.parent / 'alias.json').symlink_to(Path(name) / 'results.json')
        absolute = self.shared.data()['results']
        self.assertTrue(Path(absolute).is_file())
        for reference in ('../outside/results.json', name + '/../../outside/results.json', absolute,
                          'linkdir/results.json', 'alias.json'):
            with self.subTest(reference=reference):
                self.edit(meta, results_ref=reference)
                self.refuse(meta, LEAVES)

    def test_malformed_reference_is_refused(self):
        meta = self.copy()
        name = self.shared.name
        for reference in ('', 7, ['x'], None, True, 'a//b', name + '/results.json/', 'a/../results.json',
                          name + '/../' + name + '/results.json', name, 'bad\0name'):
            with self.subTest(reference=reference):
                self.edit(meta, results_ref=reference)
                self.refuse(meta, MALFORMED)

    def test_absolute_field_is_never_consulted_when_a_reference_exists(self):
        meta = self.copy()
        absolute = self.shared.data()['results']
        self.edit(meta, results_ref=self.shared.name + '/gone.json')
        self.assertTrue(Path(absolute).is_file())
        self.refuse(meta, MISSING)
        self.edit(meta, results_ref=self.shared.name + '/results.json')
        results = self.results_of(meta)
        results.write_bytes(b'[' + results.read_bytes()[1:])
        self.assertEqual(support.sha(absolute), self.shared.data()['results_sha256'])
        self.refuse(meta, DRIFT)

    def test_nested_layout_under_another_root_is_accepted(self):
        meta = self.copy(under=self.work / 'one/two/pkg')
        nested = meta.parent / self.shared.name / 'a/b'
        nested.mkdir(parents=True)
        shutil.move(str(self.results_of(meta)), str(nested / 'results.json'))
        self.edit(meta, results_ref=self.shared.name + '/a/b/results.json')
        got = self.read(meta)
        expected = self.read(self.shared.meta)
        for key in ('passed', 'complete', 'interpreter', 'candidate', 'tests'):
            self.assertEqual(got[key], expected[key], key)

    def test_legacy_record_is_read_and_labelled(self):
        meta = self.copy()
        self.edit(meta, results_ref=KeyError)
        got = self.read(meta)
        expected = self.read(self.shared.meta)
        self.assertEqual(got.pop('results_form'), 'legacy-absolute')
        for key in ('passed', 'complete', 'interpreter', 'candidate', 'tests'):
            self.assertEqual(got[key], expected[key], key)

    def test_legacy_record_whose_path_is_gone_is_refused_without_guessing_a_sibling(self):
        meta = self.copy()
        self.edit(meta, results_ref=KeyError, results=str(self.work / 'vanished/results.json'))
        self.refuse(meta, LEGACY_GONE)
        produced = Produced(self)
        moved = self.work / 'moved'
        shutil.copytree(produced.records, moved, symlinks=True)
        legacy = moved / produced.meta.name
        self.edit(legacy, results_ref=KeyError)
        shutil.rmtree(produced.fixture.root / 'out')
        copy = moved / produced.name / 'results.json'
        self.assertEqual(support.sha(copy), json.loads(legacy.read_text())['results_sha256'])
        self.refuse(legacy, LEGACY_GONE, produced)

    def test_record_with_no_reference_is_refused(self):
        meta = self.copy()
        self.edit(meta, results_ref=KeyError, results=KeyError)
        self.refuse(meta, NO_REFERENCE)

    def test_failed_and_missing_results_keep_their_semantics(self):
        failing = Produced(self, FAILING)
        self.assertEqual(failing.result.returncode, 1)
        self.assertFalse(failing.data()['passed'])
        self.refuse_failed(failing)
        silent = Produced(self, SILENT)
        self.assertEqual(silent.result.returncode, 1)
        data = silent.data()
        self.assertNotIn('results_ref', data)
        self.assertNotIn('results_sha256', data)
        self.refuse_failed(silent)

    def refuse_failed(self, produced):
        with self.assertRaises(ValueError) as caught:
            self.read(produced.meta, produced)
        self.assertEqual(str(caught.exception), 'failed or incomplete registry')

    def test_diagnostics_are_distinct_and_reveal_no_path(self):
        absolute = self.shared.data()['results']
        name = self.shared.name
        cases = {
            DRIFT: {'results_ref': name + '/results.json'},
            MISSING: {'results_ref': name + '/gone.json'},
            LEAVES: {'results_ref': absolute},
            MALFORMED: {'results_ref': ''},
            LEGACY_GONE: {'results_ref': KeyError, 'results': str(self.work / 'vanished/results.json')},
            NO_REFERENCE: {'results_ref': KeyError, 'results': KeyError},
        }
        seen = set()
        for number, (expected, fields) in enumerate(cases.items()):
            meta = self.copy(under=self.work / f'case{number}')
            if expected == DRIFT:
                results = self.results_of(meta)
                results.write_bytes(b'[' + results.read_bytes()[1:])
            self.edit(meta, **fields)
            with self.assertRaises(ValueError) as caught:
                self.read(meta)
            self.assertEqual(str(caught.exception), expected)
            seen.add(str(caught.exception))
        self.assertEqual(seen, DIAGNOSTICS)
        self.assertEqual(len(DIAGNOSTICS), 6)
        for text in DIAGNOSTICS:
            self.assertNotIn('/', text)
            self.assertNotIn(os.sep, text)
            self.assertNotIn('results.json', text)

    def test_controller_reads_records_only_through_the_shared_reader(self):
        text = CI_REPLAY.read_text()
        self.assertEqual(text.count('support.registry('), 2)
        for opener in ("['results']", '["results"]', "'results_ref'", "'results_sha256'", 'results.json'):
            self.assertNotIn(opener, text)


if __name__ == '__main__':
    unittest.main()
