"""Direct cases for the small pieces of maintaining/mutation_check.py that a whole-tool run cannot pin down.

The tool is loaded as a module from the checked-out copy, so a mutated copy is the one under test. Cases that
start a child use a short command and the tool's own guarded launcher; none of them leaves a process behind.
The expected values come from the construction of each input, never from the tool output.
"""
import hashlib
import importlib.util
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from test_mutation_check import GIT_ENV, TOOL, header, snapshot
from test_mutation_check_fast import (
    CHECK_BASE, HIDDEN_LOAD, OTHER_CHECK, STRICT_INC, UNIT_DIR, FastCase, clamp_fixture)

sys.dont_write_bytecode = True


def load_tool():
    spec = importlib.util.spec_from_file_location('mutation_check_under_test', str(TOOL))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Direct(unittest.TestCase):
    def setUp(self):
        self.tool = load_tool()
        self.dir = Path(os.path.realpath(tempfile.mkdtemp(prefix='mutation-unit-')))
        self.addCleanup(shutil.rmtree, str(self.dir), True)

    def registry(self):
        registry = self.tool.Registry()
        self.addCleanup(registry.close)
        return registry


class RegistryCases(Direct):
    def test_a_child_killed_by_sigkill_ends_its_guard_the_same_way(self):
        registry = self.registry()
        errors = self.dir / 'guard.err'
        with open(str(errors), 'wb') as handle:
            process = registry.spawn([sys.executable, '-c', 'import os, signal; os.kill(os.getpid(), signal.SIGKILL)'],
                                     stderr=handle)
            self.assertEqual(process.wait(timeout=60), -signal.SIGKILL)
        registry.release(process)
        self.assertEqual(errors.read_bytes(), b'')

    def test_a_child_killed_by_sigterm_ends_its_guard_the_same_way(self):
        registry = self.registry()
        process = registry.spawn([sys.executable, '-c', 'import os, signal; os.kill(os.getpid(), signal.SIGTERM)'])
        self.assertEqual(process.wait(timeout=60), -signal.SIGTERM)
        registry.release(process)

    def test_a_stopped_registry_says_so_and_refuses_children(self):
        registry = self.registry()
        self.assertIs(registry.is_stopped(), False)
        registry.stop()
        self.assertIs(registry.is_stopped(), True)
        with self.assertRaises(self.tool.Stopped):
            registry.spawn([sys.executable, '-c', 'pass'])

    def test_a_running_registry_starts_a_guarded_child_and_forgets_it(self):
        registry = self.registry()
        process = registry.spawn([sys.executable, '-c', 'import sys; sys.exit(3)'])
        self.assertIn(process.pid, registry.groups)
        self.assertEqual(process.wait(timeout=60), 3)
        registry.release(process)
        self.assertNotIn(process.pid, registry.groups)

    def test_a_stopped_run_hands_out_no_more_items(self):
        for count in (1, 3):
            registry = self.registry()
            registry.stop()
            seen = []
            self.tool.dispatch(registry, ['w%d' % number for number in range(count)], [1, 2, 3],
                               lambda worker, item: seen.append(item))
            self.assertEqual(seen, [], 'a stopped run still took an item with %d workers' % count)

    def test_every_item_is_taken_once_over_several_workers(self):
        registry = self.registry()
        seen, lock = [], threading.Lock()

        def task(worker, item):
            with lock:
                seen.append(item)

        self.tool.dispatch(registry, ['a', 'b', 'c'], list(range(30)), task)
        self.assertEqual(sorted(seen), list(range(30)))
        self.assertFalse(registry.is_stopped())

    def test_the_first_failure_stops_the_run_and_is_raised(self):
        registry = self.registry()
        seen = []

        def task(worker, item):
            seen.append(item)
            raise ValueError('boom %d' % item)

        with self.assertRaisesRegex(ValueError, 'boom 1'):
            self.tool.dispatch(registry, ['only'], [1, 2, 3], task)
        self.assertEqual(seen, [1])
        self.assertTrue(registry.is_stopped())


class LogCases(Direct):
    def log(self, name, resume, content=None):
        path = self.dir / name
        if content is not None:
            path.write_bytes(content)
        repo = self.dir / 'repo'
        repo.mkdir(exist_ok=True)
        log = self.tool.Log(str(path), '--journal', str(repo), resume)
        self.addCleanup(log.close)
        return path, log

    def test_a_cut_last_line_is_ended_for_a_plain_log_too(self):
        path, log = self.log('timing.jsonl', False, b'{"a": 1}\n{"b"')
        log.append({'c': 3})
        self.assertEqual(path.read_bytes(), b'{"a": 1}\n{"b"\n{"c": 3}\n')
        self.assertEqual(log.previous, b'')

    def test_a_plain_log_keeps_whole_and_empty_files_as_they_are(self):
        path, log = self.log('whole.jsonl', False, b'{"a": 1}\n')
        log.append({'c': 3})
        self.assertEqual(path.read_bytes(), b'{"a": 1}\n{"c": 3}\n')
        path, log = self.log('empty.jsonl', False)
        log.append({'c': 3})
        self.assertEqual(path.read_bytes(), b'{"c": 3}\n')
        path, log = self.log('one.jsonl', False, b'x')
        log.append({'c': 3})
        self.assertEqual(path.read_bytes(), b'x\n{"c": 3}\n')

    def test_a_record_is_one_line_with_sorted_keys(self):
        path, log = self.log('sorted.jsonl', True)
        log.append({'b': 1, 'a': {'z': 2, 'y': 3}})
        self.assertEqual(path.read_bytes(), b'{"a": {"y": 3, "z": 2}, "b": 1}\n')

    def test_a_new_or_complete_file_gets_no_blank_line(self):
        path, _ = self.log('empty.jsonl', True)
        self.assertEqual(path.read_bytes(), b'')
        path, log = self.log('whole.jsonl', True, b'{"a": 1}\n')
        self.assertEqual(path.read_bytes(), b'{"a": 1}\n')
        self.assertEqual(log.previous, b'{"a": 1}\n')

    def test_a_cut_last_line_is_ended_before_the_next_record(self):
        path, log = self.log('cut.jsonl', True, b'{"a": 1}\n{"b"')
        log.append({'c': 3})
        self.assertEqual(path.read_bytes(), b'{"a": 1}\n{"b"\n{"c": 3}\n')

    def test_only_the_resumable_file_is_synced_to_disk(self):
        with mock.patch.object(self.tool.os, 'fsync') as synced:
            _, resumable = self.log('journal.jsonl', True)
            resumable.append({'a': 1})
            self.assertEqual(synced.call_count, 1)
            _, plain = self.log('timing.jsonl', False)
            plain.append({'a': 1})
            self.assertEqual(synced.call_count, 1)

    def test_a_file_inside_the_repository_is_refused(self):
        repo = self.dir / 'repo'
        repo.mkdir()
        with self.assertRaisesRegex(self.tool.ToolError, '^--timing resolves inside the repository$'):
            self.tool.Log(str(repo / 'x.jsonl'), '--timing', str(repo), False)


class JournalCases(Direct):
    def mutant(self, replacement=b'xyz'):
        return self.tool.Mutant('p.py::f::negate::1', None, 'p.py', 'f', 'negate', 3, 'abc123abc123', 10, 20, replacement)

    def record(self, **changes):
        record = {'schema': self.tool.JOURNAL_SCHEMA, 'run': 'key', 'mutant': 'p.py::f::negate::1',
                  'digest': 'abc123abc123', 'start': 10, 'end': 20,
                  'replacement': hashlib.sha256(b'xyz').hexdigest(), 'status': 'killed', 'stage': 1,
                  'by': 'eval/tests/x/test_a.py::test_one'}
        record.update(changes)
        return record

    def journal(self):
        journal = self.tool.Journal(None)
        journal.key = 'key'
        return journal

    def test_the_replacement_digest_is_the_hash_of_the_replacement_bytes(self):
        self.assertEqual(self.tool.replacement_digest(self.mutant()), hashlib.sha256(b'xyz').hexdigest())

    def test_a_line_for_the_same_replacement_is_accepted(self):
        mutant = self.mutant()
        outcome = self.journal().accept(self.record(), {mutant.id: mutant})
        self.assertEqual(outcome, self.tool.Outcome('killed', 1, 'eval/tests/x/test_a.py::test_one'))

    def test_a_line_for_another_replacement_is_ignored(self):
        mutant = self.mutant()
        other = self.record(replacement=hashlib.sha256(b'abc').hexdigest())
        self.assertIsNone(self.journal().accept(other, {mutant.id: mutant}))
        self.assertIsNone(self.journal().accept(self.record(replacement=None), {mutant.id: mutant}))
        self.assertIsNone(self.journal().accept(self.record(), {mutant.id: self.mutant(b'other')}))

    def test_worker_copies_that_disagree_on_the_tree_stop_the_key(self):
        workers = [SimpleNamespace(tree='a' * 40), SimpleNamespace(tree='b' * 40)]
        args = SimpleNamespace(timeout=1, stage2_timeout=2)
        with self.assertRaisesRegex(self.tool.ToolError, '^the worker copies disagree on the tree$'):
            self.tool.run_key(workers, 'c' * 40, args)


class SelectionCases(Direct):
    def test_the_distinguishing_segment_skips_every_directory_another_copy_holds(self):
        self.assertEqual(self.tool.distinguishing_segment('a/x/check.py', ['b/x/check.py']), 'a')
        self.assertEqual(self.tool.distinguishing_segment('x/check.py', ['x/check.py']), None)
        self.assertEqual(self.tool.distinguishing_segment('a/b/check.py', ['a/c/check.py']), 'b')


class PeerCases(FastCase):
    def test_a_test_path_file_of_the_same_name_is_not_a_peer(self):
        """The module names only the bare stem, so it selects exactly when no other copy competes for the name."""
        module = header(3) + '# check.py\n' + HIDDEN_LOAD + '\n\nclass Cases(unittest.TestCase):\n' + STRICT_INC
        files = {'pkg/__init__.py': '', 'pkg/alpha/__init__.py': '', 'pkg/alpha/check.py': CHECK_BASE,
                 'eval/tests/aux/check.py': OTHER_CHECK, UNIT_DIR + 'test_alpha.py': module}
        run = self.run_tool(self.make(files, {'pkg/alpha/check.py': 'def inc(x):\n    return x + 1\n'}))
        self.assertEqual(set(run.report.statuses().values()), {'killed'})
        self.assertEqual(run.report.prefixed('stage1-selected'), ['stage1-selected pkg/alpha/check.py 1'])
        self.assertEqual(run.code, 0)


class RegistryFileCases(Direct):
    def test_a_registry_path_with_spaces_gets_a_normalised_name(self):
        path = self.dir / 'manifest.json'
        path.write_text(json.dumps({'suites': [{'path': 'eval/a b\tc', 'tests': 3}, {'path': 'eval/plain', 'tests': 1}]}))
        self.assertEqual(self.tool.read_registry(str(path)),
                         [('eval/a b\tc', 'eval/a_b_c', 3), ('eval/plain', 'eval/plain', 1)])


class ChildOutputCases(Direct):
    def judged(self, code, stderr):
        return self.tool.judge_child(code, stderr)

    def test_a_module_run_reads_as_timeout_pass_or_its_first_named_failure(self):
        Child = self.tool.Child
        self.assertEqual(self.judged(None, ''), Child('timeout', None))
        self.assertEqual(self.judged(0, 'FAIL: test_a (m.Cases)'), Child('pass', None))
        self.assertEqual(self.judged(1, 'ERROR: test_b (m.Cases)\nFAIL: test_a (m.Cases)\n'),
                         Child('fail', 'test_b'))

    def test_a_failure_that_names_no_test_is_still_a_failure(self):
        Child = self.tool.Child
        self.assertEqual(self.judged(1, ''), Child('fail', None))
        self.assertEqual(self.judged(1, 'ERROR: setUpModule (m)\n'), Child('fail', None))
        self.assertEqual(self.judged(1, 'ERROR: tearDownModule (m)\n'), Child('fail', None))
        self.assertEqual(self.judged(1, 'ERROR: test_x (unittest.loader._FailedTest.test_x)\n'), Child('fail', None))
        self.assertEqual(self.judged(1, 'ERROR: tearDownModule (m)\nFAIL: test_c (m.Cases)\n'), Child('fail', 'test_c'))


class WorkerCases(Direct):
    def worker(self):
        worker = object.__new__(self.tool.Worker)
        root = self.dir / 'area'
        worker.copy = str(root / 'copy')
        worker.temporary = str(root / 'tmp')
        os.makedirs(worker.copy)
        os.makedirs(worker.temporary)
        worker.environment = self.tool.child_environment(worker.temporary)
        worker.registry = self.registry()
        worker.counter = 0
        worker.index = 1
        worker.timing = None
        worker.scope = (None, None)
        worker.elapsed = 0.0
        return worker

    def test_every_direct_family_run_gets_its_own_new_directory(self):
        worker = self.worker()
        source = ("import os\nimport unittest\n\n\nclass Cases(unittest.TestCase):\n    def test_one(self):\n"
                  "        area = os.environ['TMPDIR']\n"
                  "        with open(os.path.join(os.path.dirname(area), 'seen.txt'), 'a') as handle:\n"
                  "            handle.write(area + '\\n')\n")
        name = self.family(worker, 'solo', source)
        self.assertEqual([worker.run_family(name, 1, 60) for _ in range(3)], ['pass'] * 3)
        seen = (Path(worker.temporary) / 'seen.txt').read_text().split()
        self.assertEqual(len(set(seen)), 3)
        for area in seen:
            self.assertEqual(os.path.dirname(area), worker.temporary)
            self.assertTrue(os.path.basename(area).startswith('family-'), area)
            self.assertFalse(os.path.exists(area), 'a family directory outlived its run')

    def family(self, worker, name, source):
        folder = Path(worker.copy) / name
        folder.mkdir()
        (folder / 'test_case.py').write_text(source)
        return name

    def test_a_child_gives_back_both_streams_apart(self):
        worker = self.worker()
        code = "import sys\nsys.stdout.write('o' * 5000)\nsys.stderr.write('e' * 700)\nsys.exit(4)\n"
        result = worker.child([sys.executable, '-c', code], 60)
        self.assertEqual(result, (4, 'o' * 5000, 'e' * 700))

    def test_output_that_is_not_utf8_is_replaced_not_fatal(self):
        worker = self.worker()
        code = "import sys\nsys.stdout.buffer.write(b'a\\xffb')\nsys.stderr.buffer.write(b'c\\xfed')\n"
        self.assertEqual(worker.child([sys.executable, '-c', code], 60), (0, 'a\ufffdb', 'c\ufffdd'))

    def test_a_child_that_outlives_its_limit_has_no_exit_code(self):
        worker = self.worker()
        code, out, err = worker.child([sys.executable, '-c', 'import time; time.sleep(30)'], 0.5)
        self.assertIsNone(code)
        self.assertEqual((out, err), ('', ''))
        self.assertEqual(worker.registry.groups, set())

    def test_a_family_that_ran_no_test_is_no_pass_even_when_none_were_expected(self):
        worker = self.worker()
        name = self.family(worker, 'empty', '')
        self.assertEqual(worker.run_family(name, 0, 60), 'fail')

    def test_a_family_with_the_listed_count_passes_and_tolerates_its_own_cleanup(self):
        worker = self.worker()
        source = ("import os\nimport shutil\nimport unittest\n\nshutil.rmtree(os.environ['TMPDIR'])\n\n\n"
                  "class Cases(unittest.TestCase):\n    def test_one(self):\n        pass\n")
        name = self.family(worker, 'solo', source)
        self.assertEqual(worker.run_family(name, 1, 60), 'pass')
        self.assertEqual(worker.run_family(name, 2, 60), 'fail')

    def test_a_module_at_the_top_of_the_copy_runs(self):
        worker = self.worker()
        (Path(worker.copy) / 'test_top.py').write_text(
            'import unittest\n\n\nclass Cases(unittest.TestCase):\n    def test_one(self):\n        pass\n')
        self.assertEqual(worker.run_test('test_top.py', 60), self.tool.Child('pass', None))


class BudgetCases(Direct):
    def families(self, budget, moment=100.0):
        context = self.tool.Context({}, 1, budget, [])
        calls = []

        class Worker:
            def run_family(self, raw, count, remaining):
                calls.append((raw, count, remaining))
                return 'pass'

        with mock.patch.object(self.tool, 'time', SimpleNamespace(monotonic=lambda: moment)):
            verdict = context.screen_families(Worker(), [('eval/one', 'eval/one', 1)])
        return verdict, calls

    def test_a_budget_used_up_before_a_family_starts_gives_a_timeout_without_a_run(self):
        self.assertEqual(self.families(0), ('timeout', []))

    def test_a_family_still_inside_the_budget_runs_with_what_is_left(self):
        self.assertEqual(self.families(0.5), ('pass', [('eval/one', 1, 0.5)]))


class GitCases(Direct):
    def copy(self):
        folder = self.dir / 'copy'
        folder.mkdir()
        environment = self.tool.child_environment(str(self.dir))
        self.tool.git_in_copy(str(folder), environment, 'init', '-q')
        return str(folder), environment

    def test_a_failing_git_reports_its_first_two_hundred_characters(self):
        folder, environment = self.copy()
        with self.assertRaises(self.tool.ToolError) as caught:
            self.tool.git_in_copy(folder, environment, 'nosuch\udcff' + 'x' * 300)
        message = str(caught.exception)
        prefix = 'git failed in the copy: '
        self.assertTrue(message.startswith(prefix), message)
        self.assertEqual(len(message), len(prefix) + 200)
        self.assertIn('\ufffd', message)

    def test_git_output_that_is_not_utf8_is_replaced(self):
        folder, environment = self.copy()
        self.tool.git_in_copy(folder, environment, 'config', 'section.key', 'a\udcffb')
        self.assertEqual(self.tool.git_in_copy(folder, environment, 'config', '--get', 'section.key'), 'a\ufffdb')

    def test_a_missing_git_is_a_tool_error(self):
        empty = self.dir / 'empty'
        empty.mkdir()
        environment = dict(self.tool.child_environment(str(self.dir)), PATH=str(empty))
        with self.assertRaisesRegex(self.tool.ToolError, '^cannot run git in the copy: '):
            self.tool.git_in_copy(str(self.dir), environment, 'status')


class BuildCases(Direct):
    def build(self, count, failing):
        built = []

        class Copy:
            def __init__(self, index):
                self.index = index
                self.removed = False

            def remove(self):
                self.removed = True

        def factory(temporary, repo, entries, registry, index, timing):
            if index in failing:
                raise self.tool.ToolError('copy %d failed' % index)
            made = Copy(index)
            built.append(made)
            return made

        workers = []
        with mock.patch.object(self.tool, 'Worker', factory):
            try:
                self.tool.build_workers(self.registry(), 'tmp', 'repo', {}, count, None, workers)
            except self.tool.ToolError as error:
                return str(error), workers, built
        return None, workers, built

    def test_one_failed_copy_is_the_error_and_every_built_copy_goes(self):
        message, workers, built = self.build(3, {2})
        self.assertEqual(message, 'copy 2 failed')
        self.assertEqual(workers, [])
        self.assertEqual(len(built), 2)
        self.assertTrue(all(item.removed for item in built))

    def test_a_single_failing_copy_is_the_error_too(self):
        message, workers, built = self.build(1, {1})
        self.assertEqual(message, 'copy 1 failed')
        self.assertEqual((workers, built), ([], []))

    def test_built_copies_come_back_in_order(self):
        message, workers, _ = self.build(3, set())
        self.assertIsNone(message)
        self.assertEqual([item.index for item in workers], [1, 2, 3])


class OptionCases(Direct):
    def parse(self, *arguments):
        return self.tool.parser().parse_args(['--repo', str(self.dir)] + list(arguments))

    def test_documented_defaults(self):
        args = self.parse('--base', 'abc')
        self.assertEqual((args.timeout, args.seed), (120, 0))

    def test_the_base_is_required(self):
        with self.assertRaises(self.tool.ToolError):
            self.parse()

    def test_the_repository_is_required(self):
        with self.assertRaises(self.tool.ToolError):
            self.tool.parser().parse_args(['--base', 'abc'])

    def test_an_abbreviated_option_is_not_accepted(self):
        with self.assertRaises(self.tool.ToolError):
            self.parse('--bas', 'abc')


class WatchCases(Direct):
    def test_a_fresh_watch_has_seen_no_refresh(self):
        self.assertIs(self.tool.Watch(str(self.dir), [], str(self.dir / 'index'), b'', {}, {}).refreshed, False)


class ReportCases(FastCase):
    def test_a_plain_run_ends_its_report_with_a_newline_and_keeps_named_areas(self):
        run = self.run_tool(clamp_fixture(self), '--keep-copy')
        self.assertTrue(run.out.endswith('\n'))
        self.assertFalse(run.out.endswith('\n\n'))
        self.assertEqual(run.report.prefixed('index-refreshed'), [])
        kept = [item.split(' ', 1)[1] for item in run.report.prefixed('copy-kept ')]
        self.assertEqual(len(kept), 1)
        self.assertEqual(Path(kept[0]).name, 'copy')
        self.assertTrue(Path(kept[0]).parent.name.startswith('mutation-check-'), kept[0])

    def test_a_cut_timing_file_keeps_json_lines(self):
        """A timing file that ends mid-line gets its next record on a fresh line, so every later line parses."""
        timing = self.work / 'timing.jsonl'
        timing.write_bytes(b'{"kind": "mu')
        self.run_tool(clamp_fixture(self), '--timing', timing)
        lines = timing.read_bytes().split(b'\n')
        self.assertEqual(lines[0], b'{"kind": "mu')
        self.assertEqual(lines[-1], b'')
        records = [json.loads(item) for item in lines[1:-1]]
        self.assertEqual({item['kind'] for item in records}, {'child', 'mutant', 'phase'})

    def test_an_unexpected_task_error_is_one_line_and_exit_two(self):
        """An exception that is no tool error, raised in a prepare task, ends the run with one error line."""
        driver = ("import importlib.util, sys\nfrom unittest import mock\n"
                  "spec = importlib.util.spec_from_file_location('tool', sys.argv[1])\n"
                  "tool = importlib.util.module_from_spec(spec)\nspec.loader.exec_module(tool)\n"
                  "with mock.patch.object(tool.Context, 'screen_module', side_effect=RuntimeError('boom')):\n"
                  "    sys.exit(tool.main(sys.argv[2:]))\n")
        fixture = clamp_fixture(self)
        before = snapshot(fixture.root)
        done = subprocess.run([sys.executable, '-I', '-B', '-c', driver, str(TOOL), '--repo', str(fixture.root),
                               '--base', fixture.base, '--workers', '2'], cwd=str(self.work),
                              env=dict(GIT_ENV, TMPDIR=str(self.scratch)), capture_output=True, text=True,
                              timeout=300)
        self.assertEqual((done.returncode, done.stdout, done.stderr), (2, '', 'error: RuntimeError: boom\n'))
        self.assertEqual(sorted(path.name for path in self.scratch.iterdir()), [])
        self.assertEqual(snapshot(fixture.root), before)

    def synced(self, option, path):
        """The number of fsync calls one tool run makes with the given log option."""
        counts = self.work / 'fsync.count'
        driver = ("import importlib.util, os, sys\n"
                  "spec = importlib.util.spec_from_file_location('tool', sys.argv[1])\n"
                  "tool = importlib.util.module_from_spec(spec)\nspec.loader.exec_module(tool)\n"
                  "real = os.fsync\n\ndef counted(descriptor):\n"
                  "    with open(os.environ['MC_COUNT'], 'a') as handle:\n        handle.write('x')\n"
                  "    real(descriptor)\n\nos.fsync = counted\n"
                  "sys.exit(tool.main(sys.argv[2:]))\n")
        fixture = clamp_fixture(self)
        done = subprocess.run([sys.executable, '-I', '-B', '-c', driver, str(TOOL), '--repo', str(fixture.root),
                               '--base', fixture.base, option, str(path)], cwd=str(self.work),
                              env=dict(GIT_ENV, TMPDIR=str(self.scratch), MC_COUNT=str(counts)),
                              capture_output=True, text=True, timeout=600)
        self.assertIn(done.returncode, (0, 1), done.stderr)
        return len(counts.read_text()) if counts.exists() else 0

    def test_only_the_journal_is_synced_to_disk(self):
        self.assertEqual(self.synced('--timing', self.work / 'timing.jsonl'), 0)
        self.assertGreaterEqual(self.synced('--journal', self.work / 'journal.jsonl'), 10)


if __name__ == '__main__':
    unittest.main()
