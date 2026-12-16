"""Exercise discovery and child outcomes using disposable real test suites."""
import importlib.util
import json
import os
import select
import signal
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import tempfile
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[5]
spec = importlib.util.spec_from_file_location('suite_runner', ROOT / 'eval/run_suites.py')
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.directory = self.root / 'eval/example'
        self.directory.mkdir(parents=True)
        self.test = self.directory / 'test_example.py'
        self.test.write_text('import unittest\nclass Example(unittest.TestCase):\n    def test_real(self):\n        print(\'TACKLE_AWK_COVERAGE={ "host_missing": ["busybox"], "system_status": "executed", "host_executed": ["gawk"] }\')\n        self.assertEqual(2 + 2, 4)\n')
        self.manifest = {'version': 1, 'excluded_directories': ['eval/scenarios', 'eval/example/fixtures'], 'suites': [
            {'path': 'eval/example', 'files': ['test_example.py'], 'tests': 1}]}

    def execute(self):
        return runner.run(self.root, self.manifest, self.root / 'output')

    def test_real_nonempty_suite_passes_and_retains_streams(self):
        console = StringIO()
        with redirect_stdout(console):
            result = self.execute()
        self.assertTrue(result['passed'])
        self.assertEqual(result['tests'], 1)
        record = result['suites'][0]
        self.assertEqual(record['exit'], 0)
        self.assertIn('test_real', (self.root / 'output' / record['stderr']).read_text())
        self.assertEqual(record['awk_coverage']['system_status'], 'executed')
        self.assertEqual(record['awk_coverage']['host_executed'], ['gawk'])
        self.assertEqual(record['awk_coverage']['host_missing'], ['busybox'])
        self.assertEqual(record['awk_coverage']['stdout'], record['stdout'])
        self.assertIn('TACKLE_AWK_COVERAGE=', (self.root / 'output' / record['stdout']).read_text())
        self.assertIn('awk coverage system=executed', console.getvalue())
        self.assertIn('python', result)

    def test_planted_regression_is_not_green(self):
        self.test.write_text(self.test.read_text().replace('2 + 2, 4', '2 + 2, 5'))
        self.assertFalse(self.execute()['passed'])

    def test_zero_discovered_tests_is_not_green(self):
        self.test.write_text('"""No tests."""\n')
        result = self.execute()
        self.assertFalse(result['passed'])
        self.assertEqual(result['suites'][0]['tests'], 0)

    def test_unintended_method_subset_is_not_green(self):
        self.manifest['suites'][0]['tests'] = 2
        self.assertFalse(self.execute()['passed'])

    def test_missing_registered_file_rejects(self):
        self.test.unlink()
        with self.assertRaises(ValueError):
            self.execute()

    def test_unregistered_file_rejects(self):
        (self.directory / 'test_new.py').write_text('')
        with self.assertRaises(ValueError):
            self.execute()

    def test_unregistered_family_rejects(self):
        other = self.root / 'eval/new_family'
        other.mkdir()
        (other / 'test_new.py').write_text('')
        with self.assertRaises(ValueError):
            self.execute()

    def test_missing_family_rejects(self):
        self.manifest['suites'][0]['path'] = 'eval/absent'
        with self.assertRaises(ValueError):
            self.execute()

    def test_explicit_synthetic_fixture_exclusion(self):
        fixtures = self.directory / 'fixtures'
        fixtures.mkdir()
        (fixtures / 'test_deliberately_broken.py').write_text('raise AssertionError()')
        self.assertTrue(self.execute()['passed'])

    def test_path_traversal_and_duplicate_registry_reject(self):
        self.manifest['suites'].append(dict(self.manifest['suites'][0]))
        with self.assertRaises(ValueError):
            self.execute()
        self.manifest['suites'] = [{'path': '../outside', 'files': ['test_example.py'], 'tests': 1}]
        with self.assertRaises(ValueError):
            self.execute()

    def test_registry_itself_cannot_exclude_a_real_suite(self):
        self.manifest['excluded_directories'].append('eval/example')
        with self.assertRaises(ValueError):
            self.execute()

    def test_import_error_fails(self):
        self.test.write_text('raise ImportError("planted")\n')
        self.assertFalse(self.execute()['passed'])

    def test_skipped_required_test_is_not_green(self):
        self.test.write_text(self.test.read_text().replace('    def test_real', '    @unittest.skip("planted omission")\n    def test_real'))
        self.assertFalse(self.execute()['passed'])

    def test_cli_retains_discovery_rejection(self):
        self.test.unlink()
        manifest = self.root / 'manifest.json'
        manifest.write_text(json.dumps(self.manifest))
        output = self.root / 'output'
        child = subprocess.run([sys.executable, str(ROOT / 'eval/run_suites.py'),
                                '--root', str(self.root), '--manifest', str(manifest),
                                '--output', str(output)], capture_output=True)
        self.assertEqual(child.returncode, 2)
        self.assertFalse(json.loads((output / 'results.json').read_text())['passed'])
        self.assertEqual((output / 'discovery.stderr').read_bytes(), child.stderr)


TEST = 'import unittest\nclass Case(unittest.TestCase):\n{methods}'


def module(*names):
    return TEST.format(methods=''.join('    def test_%s(self):\n        self.assertTrue(True)\n' % name for name in names))


class RecountTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.suites = []
        self.manifest_path = self.root / 'manifest.json'
        self.calls = 0

    def family(self, name, files, expected):
        directory = self.root / 'eval' / name
        directory.mkdir(parents=True)
        for filename, source in files.items():
            (directory / filename).write_text(source)
        self.suites.append({'path': 'eval/' + name, 'files': sorted(files), 'tests': expected})

    def command(self, output, *arguments):
        self.manifest_path.write_text(json.dumps({'version': 1, 'excluded_directories': ['eval/scenarios'],
                                                  'suites': self.suites}))
        return [sys.executable, str(ROOT / 'eval/run_suites.py'), '--root', str(self.root),
                '--manifest', str(self.manifest_path), '--output', str(output), *arguments]

    def recount(self, *arguments, output=None):
        self.calls += 1
        output = output or self.root / ('output-%d' % self.calls)
        self.last_output = output
        command = self.command(output, *arguments)
        before = self.manifest_path.read_bytes()
        child = subprocess.run(command, capture_output=True, text=True)
        self.assertEqual(self.manifest_path.read_bytes(), before)
        results = output / 'results.json'
        return child, json.loads(results.read_text()) if results.exists() else None

    def test_matching_families_are_counted_without_running_a_test(self):
        sentinel = self.root / 'ran'
        source = ('import unittest\nfrom pathlib import Path\nprint("import-time output")\n'
                  'def setUpModule():\n    Path(%r).write_text("module")\n'
                  'class Case(unittest.TestCase):\n    @classmethod\n    def setUpClass(cls):\n'
                  '        Path(%r).write_text("class")\n    def setUp(self):\n        Path(%r).write_text("each")\n'
                  '    def test_one(self):\n        Path(%r).write_text("body")\n'
                  '    def test_two(self):\n        pass\n') % ((str(sentinel),) * 4)
        self.family('alpha', {'test_alpha.py': source}, 2)
        self.family('beta', {'test_beta.py': module('a', 'b', 'c')}, 3)
        child, report = self.recount('--recount')
        self.assertEqual(child.returncode, 0)
        self.assertEqual(child.stdout, 'eval/alpha MATCH discovered=2 expected=2 loader_errors=0\n'
                                       'eval/beta MATCH discovered=3 expected=3 loader_errors=0\n')
        self.assertNotIn('Ran ', child.stdout + child.stderr)
        self.assertFalse(sentinel.exists())
        self.assertTrue(report['passed'])
        self.assertEqual(report['scope'], 'recount')
        self.assertEqual((self.last_output / 'results.json').read_text(), json.dumps(report, indent=2) + '\n')
        self.assertEqual(report['tests'], 5)
        self.assertEqual(report['registered_tests'], 5)
        self.assertEqual([(s['path'], s['discovered'], s['expected'], s['loader_errors'], s['matched'])
                          for s in report['suites']],
                         [('eval/alpha', 2, 2, 0, True), ('eval/beta', 3, 3, 0, True)])

    def test_stale_registered_count_is_a_difference(self):
        self.family('alpha', {'test_alpha.py': module('a', 'b')}, 3)
        self.family('beta', {'test_beta.py': module('a')}, 1)
        child, report = self.recount('--recount')
        self.assertEqual(child.returncode, 1)
        self.assertEqual(child.stdout, 'eval/alpha DIFF discovered=2 expected=3 loader_errors=0\n'
                                       'eval/beta MATCH discovered=1 expected=1 loader_errors=0\n')
        self.assertFalse(report['passed'])
        self.assertEqual(report['tests'], 3)
        self.assertEqual([s['matched'] for s in report['suites']], [False, True])

    def test_import_failure_with_an_equal_count_is_a_difference(self):
        self.family('alpha', {'test_alpha.py': 'raise ImportError("planted")\n'}, 1)
        child, report = self.recount('--recount')
        self.assertEqual(child.returncode, 1)
        self.assertEqual(child.stdout, 'eval/alpha DIFF discovered=1 expected=1 loader_errors=1\n')
        self.assertFalse(report['passed'])

    def test_a_child_that_crashes_has_no_count(self):
        self.family('alpha', {'test_alpha.py': 'import os\nos._exit(3)\n'}, 1)
        child, report = self.recount('--recount')
        self.assertEqual(child.returncode, 1)
        self.assertEqual(child.stdout, 'eval/alpha DIFF discovered=None expected=1 loader_errors=None\n')
        self.assertIsNone(report['suites'][0]['discovered'])
        self.assertFalse(report['passed'])
        self.assertEqual(report['tests'], 0)

    def test_a_child_that_exits_nonzero_after_its_result_has_no_count(self):
        self.family('alpha', {'test_alpha.py': 'import atexit, os\natexit.register(os._exit, 5)\n' + module('a')}, 1)
        child, report = self.recount('--recount')
        self.assertEqual(child.returncode, 1)
        self.assertEqual(child.stdout, 'eval/alpha DIFF discovered=None expected=1 loader_errors=None\n')
        self.assertFalse(report['passed'])

    def test_same_module_name_in_two_families_is_counted_per_family(self):
        self.family('alpha', {'test_same.py': module('a', 'b')}, 2)
        self.family('beta', {'test_same.py': module('a', 'b', 'c', 'd')}, 4)
        child, report = self.recount('--recount')
        self.assertEqual(child.returncode, 0)
        self.assertEqual([s['discovered'] for s in report['suites']], [2, 4])

    def test_skipped_methods_and_subtests_count_as_the_run_line_does(self):
        source = ('import unittest\nclass Case(unittest.TestCase):\n'
                  '    @unittest.skip("planted")\n    def test_skipped(self):\n        pass\n'
                  '    def test_loop(self):\n        for value in range(3):\n'
                  '            with self.subTest(value=value):\n                self.assertTrue(True)\n')
        self.family('alpha', {'test_alpha.py': source}, 2)
        child, report = self.recount('--recount')
        self.assertEqual(child.returncode, 0)
        self.assertEqual(report['suites'][0]['discovered'], 2)

    def test_only_selected_families_are_counted(self):
        self.family('alpha', {'test_alpha.py': module('a')}, 1)
        self.family('beta', {'test_beta.py': module('a', 'b')}, 5)
        (self.root / 'eval/check-selection.json').write_text(json.dumps({
            'version': 1, 'families': ['eval/alpha', 'eval/beta'],
            'rules': [{'patterns': ['src/producer.py'], 'families': ['eval/alpha'], 'exclude': [], 'reason': 'producer'}],
            'global_patterns': ['eval/run_suites.py'],
            'ignored_patterns': ['docs/plans/**'], 'test_source_regressions': ['eval/alpha', 'eval/beta']}))
        (self.root / 'eval/run_suites.py').touch()
        (self.root / 'src').mkdir()
        (self.root / 'src/producer.py').write_text('# Fixture producer\n')
        subprocess.run(['git', 'init', '-q'], cwd=self.root, check=True)
        subprocess.run(['git', '-c', 'core.excludesFile=/dev/null', 'add', '-f', '--', '.'], cwd=self.root, check=True)
        child, report = self.recount('--recount', '--changed', 'src/producer.py')
        self.assertEqual(child.returncode, 0)
        self.assertEqual(child.stdout, 'eval/alpha MATCH discovered=1 expected=1 loader_errors=0\n')
        self.assertFalse(report['complete'])
        self.assertEqual(report['registered_tests'], 6)
        child, report = self.recount('--recount', '--changed', 'docs/plans/note.md')
        self.assertEqual(child.returncode, 0)
        self.assertEqual(report['scope'], 'no affected suites')
        self.assertEqual(child.stdout, json.dumps(report, indent=2) + '\n')
        self.assertIsNone(report['passed'])

    def test_each_family_line_reaches_a_reader_before_later_families_are_counted(self):
        release = self.root / 'release'
        waiting = ('import time\nfrom pathlib import Path\nend = time.time() + 150\n'
                   'while not Path(%r).exists() and time.time() < end:\n    time.sleep(0.05)\n' % str(release)) + module('a')
        self.family('alpha', {'test_alpha.py': module('a')}, 1)
        self.family('beta', {'test_beta.py': waiting}, 1)
        environment = {key: value for key, value in os.environ.items() if key != 'PYTHONUNBUFFERED'}
        process = subprocess.Popen(self.command(self.root / 'output', '--recount'), stdout=subprocess.PIPE,
                                   stderr=subprocess.DEVNULL, env=environment, start_new_session=True)
        try:
            ready, _, _ = select.select([process.stdout], [], [], 60)
            line = process.stdout.readline().decode() if ready else None
            release.write_text('go')
            process.stdout.read()
            code = process.wait(timeout=120)
        finally:
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGKILL)
            process.wait()
            process.stdout.close()
            release.unlink(missing_ok=True)
        self.assertEqual(line, 'eval/alpha MATCH discovered=1 expected=1 loader_errors=0\n')
        self.assertEqual(code, 0)

    def test_unwritable_stdout_is_reported_as_a_rejection(self):
        self.family('alpha', {'test_alpha.py': module('a')}, 1)
        (self.root / 'eval/check-selection.json').write_text(json.dumps({
            'version': 1, 'families': ['eval/alpha'], 'rules': [], 'global_patterns': ['eval/run_suites.py'],
            'ignored_patterns': ['docs/plans/**'], 'test_source_regressions': ['eval/alpha']}))
        (self.root / 'eval/run_suites.py').touch()
        subprocess.run(['git', 'init', '-q'], cwd=self.root, check=True)
        subprocess.run(['git', '-c', 'core.excludesFile=/dev/null', 'add', '-f', '--', '.'], cwd=self.root, check=True)
        reader, writer = os.pipe()
        os.close(reader)
        try:
            child = subprocess.run(self.command(self.root / 'output', '--recount', '--changed', 'docs/plans/note.md'),
                                   stdout=writer, stderr=subprocess.PIPE, text=True, timeout=120,
                                   env={key: value for key, value in os.environ.items() if key != 'PYTHONUNBUFFERED'})
        finally:
            os.close(writer)
        self.assertIn('suite discovery rejected: [Errno 32] Broken pipe', child.stderr)

    def test_recount_and_dry_run_exclude_each_other(self):
        self.family('alpha', {'test_alpha.py': module('a')}, 1)
        child, report = self.recount('--recount', '--dry-run')
        self.assertEqual(child.returncode, 2)
        self.assertIsNone(report)
        self.assertFalse((self.root / 'output-1').exists())

    def test_exclusion_error_names_both_flags(self):
        self.family('alpha', {'test_alpha.py': module('a')}, 1)
        child, _ = self.recount('--recount', '--dry-run')
        self.assertIn('--recount and --dry-run are mutually exclusive', child.stderr)

    def test_output_directory_may_be_nested(self):
        self.family('alpha', {'test_alpha.py': module('a')}, 1)
        output = self.root / 'deep/er/out'
        child, report = self.recount('--recount', output=output)
        self.assertEqual(child.returncode, 0)
        self.assertTrue(report['passed'])

    def test_existing_output_directory_is_never_reused(self):
        self.family('alpha', {'test_alpha.py': module('a')}, 1)
        output = self.root / 'taken'
        output.mkdir()
        child, report = self.recount('--recount', output=output)
        self.assertEqual(child.returncode, 2)
        self.assertIsNone(report)

    def test_help_says_no_test_runs(self):
        child = subprocess.run([sys.executable, str(ROOT / 'eval/run_suites.py'), '--help'],
                               capture_output=True, text=True)
        text = ' '.join(child.stdout.split())
        self.assertIn('--recount Compare each selected family\'s discovered test count with its registered count; '
                      'no test runs and nothing is written to the registry', text)


if __name__ == '__main__':
    unittest.main()
