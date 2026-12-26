"""Direct cases for the small pieces of maintaining/mutation_check.py that a whole-tool run cannot pin down.

The tool is loaded as a module from the checked-out copy, so a mutated copy is the one under test. Cases that
start a child use a short command and the tool's own guarded launcher; none of them leaves a process behind.
The expected values come from the construction of each input, never from the tool output.
"""
import collections
import hashlib
import importlib.util
import io
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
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


class Scripted:
    """A stand-in worker for stage one: each module answers as scripted and the order of the runs is kept."""

    def __init__(self, tool, answers):
        self.tool = tool
        self.answers = answers
        self.ran = []

    def run_test(self, test, timeout, phase=None):
        self.ran.append(test)
        return self.answers.get(test, self.tool.Child('pass', None))


class StageOneOrderCases(Direct):
    def setUp(self):
        super().setUp()
        self.mutant = SimpleNamespace(id='p.py::f::negate::1', path='p.py')

    def line(self, key='other', mutant='p.py::f::negate::1', by='c.py::test_one', **changes):
        record = {'schema': self.tool.JOURNAL_SCHEMA, 'run': key, 'mutant': mutant, 'status': 'killed', 'stage': 1,
                  'by': by}
        record.update(changes)
        return json.dumps({name: value for name, value in record.items() if value is not None})

    def context(self, modules, seconds=None, lines=None):
        context = self.tool.Context({'p.py': modules}, 5, 30, [])
        context.seconds = dict(seconds or {})
        if lines is not None:
            journal = self.tool.Journal(SimpleNamespace(previous='\n'.join(lines).encode()))
            journal.load('mine', {})
            context.journal = journal
        return context

    def play(self, context, **answers):
        worker = Scripted(self.tool, {name: self.tool.Child(*answer) for name, answer in answers.items()})
        return context.stage_one(worker, self.mutant), worker.ran

    def test_the_module_that_killed_the_mutant_before_runs_first_and_alone_when_it_kills(self):
        context = self.context(['a.py', 'b.py', 'c.py'], {'a.py': 1, 'b.py': 2, 'c.py': 3},
                               [self.line(by='b.py::test_two')])
        outcome, ran = self.play(context, **{'b.py': ('fail', 'test_two')})
        self.assertEqual(ran, ['b.py'])
        self.assertEqual(outcome, self.tool.Outcome('killed', 1, 'b.py::test_two'))

    def test_the_newest_line_for_the_mutant_names_the_module_that_runs_first(self):
        lines = [self.line(key='k1', by='b.py::test_two'), self.line(key='k2', mutant='p.py::g::negate::1', by='a.py::t'),
                 self.line(key='k3', by='c.py::test_one')]
        context = self.context(['a.py', 'b.py', 'c.py'], {'a.py': 1, 'b.py': 2, 'c.py': 3}, lines)
        self.assertEqual(self.play(context)[1], ['c.py', 'a.py', 'b.py'])

    def test_a_hint_for_a_screened_out_or_unselected_module_is_ignored(self):
        for module in ('b.py', 'c.py', 'z.py'):
            context = self.context(['a.py', 'b.py', 'c.py'], {'a.py': 3, 'b.py': 1, 'c.py': 2},
                                   [self.line(by=module + '::t')])
            context.excluded.add('b.py')
            context.pinned.add(('c.py', 'p.py'))
            self.assertEqual(self.play(context)[1], ['a.py'], module)
        context = self.context(['a.py', 'b.py', 'c.py'], {'a.py': 3, 'b.py': 1, 'c.py': 2}, [self.line(by='z.py::t')])
        self.assertEqual(self.play(context)[1], ['b.py', 'c.py', 'a.py'])

    def test_without_a_hint_the_modules_run_by_ascending_seconds_and_ties_by_path(self):
        context = self.context(['d.py', 'c.py', 'b.py', 'a.py'], {'a.py': 2.0, 'b.py': 1.0, 'c.py': 2.0, 'd.py': 3.0})
        self.assertEqual(self.play(context)[1], ['b.py', 'a.py', 'c.py', 'd.py'])

    def test_modules_without_seconds_run_after_the_timed_ones_by_path(self):
        context = self.context(['a.py', 'b.py', 'c.py', 'd.py'], {'d.py': 5.0, 'c.py': 1.0})
        self.assertEqual(self.play(context)[1], ['c.py', 'd.py', 'a.py', 'b.py'])

    def test_a_hint_is_not_a_result_when_the_module_passes_now(self):
        context = self.context(['a.py', 'b.py', 'c.py'], {'a.py': 1, 'b.py': 3, 'c.py': 2},
                               [self.line(by='b.py::test_two')])
        outcome, ran = self.play(context)
        self.assertEqual(ran, ['b.py', 'a.py', 'c.py'])
        self.assertEqual(outcome, self.tool.Outcome('survived', None, None))
        self.assertEqual(context.journal.entries, {})

    def test_a_timeout_in_stage_one_lets_a_later_module_kill(self):
        context = self.context(['a.py', 'b.py'], {'a.py': 1, 'b.py': 2})
        outcome, ran = self.play(context, **{'a.py': ('timeout', None), 'b.py': ('fail', 'test_two')})
        self.assertEqual(ran, ['a.py', 'b.py'])
        self.assertEqual(outcome, self.tool.Outcome('killed', 1, 'b.py::test_two'))

    def test_a_timeout_without_a_kill_is_a_timeout_after_every_module_ran(self):
        context = self.context(['a.py', 'b.py', 'c.py'], {'a.py': 1, 'b.py': 2, 'c.py': 3})
        outcome, ran = self.play(context, **{'a.py': ('timeout', None), 'c.py': ('fail', None)})
        self.assertEqual(ran, ['a.py', 'b.py', 'c.py'])
        self.assertEqual(outcome, self.tool.Outcome('timeout', None, None))

    def test_a_module_that_breaks_at_import_errors_only_when_nothing_kills_or_times_out(self):
        context = self.context(['a.py', 'b.py'], {'a.py': 1, 'b.py': 2})
        outcome, ran = self.play(context, **{'a.py': ('fail', None)})
        self.assertEqual((outcome, ran), (self.tool.Outcome('error', None, None), ['a.py', 'b.py']))

    def test_the_unit_fallback_still_ends_at_its_first_timeout(self):
        context = self.context(['a.py'])
        worker = Scripted(self.tool, {'u1.py': self.tool.Child('timeout', None)})
        outcome = context.decide(worker, ['u1.py', 'u2.py'], 2)
        self.assertEqual((outcome, worker.ran), (self.tool.Outcome('timeout', None, None), ['u1.py']))

    def test_a_malformed_stage_two_or_incomplete_line_gives_no_hint_and_is_still_counted(self):
        lines = ['not json', self.line(by=None), self.line(stage=2, by='c.py::t'), self.line(stage=True, by='c.py::t'),
                 self.line(status='survived', by='c.py::t'), self.line(mutant=None, by='c.py::t'), '[1]']
        context = self.context(['a.py', 'b.py', 'c.py'], {'a.py': 1, 'b.py': 2, 'c.py': 3}, lines)
        self.assertEqual(self.play(context)[1], ['a.py', 'b.py', 'c.py'])
        self.assertEqual(context.journal.ignored, 7)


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

    def test_a_failed_subtest_names_its_test_whatever_describes_it(self):
        class Cases(unittest.TestCase):
            def test_a(self):
                with self.subTest(*self.label[0], **self.label[1]):
                    self.fail('no')

        for label in ((('loose (text)',), {}), (('two\nlines',), {}), (('loose',), {'n': 1}), ((), {'n': 'a) b'}), ((), {})):
            with self.subTest(label=label):
                Cases.label, stream = label, io.StringIO()
                unittest.TextTestRunner(stream=stream).run(Cases('test_a'))
                self.assertEqual(self.judged(1, stream.getvalue()), self.tool.Child('fail', 'test_a'))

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


BASE_FILES = {'p.py': b'p base\n', 'q.py': b'q base\n'}
LISTING = [('eval/bad', 'eval/bad', 1), ('eval/slow', 'eval/slow', 1), ('eval/kill', 'eval/kill', 1),
           ('eval/tail', 'eval/tail', 1)]
LIMIT = 10


class Daemon(threading.Thread):
    """A thread that never keeps a red run alive."""

    def __init__(self, *arguments, **options):
        super().__init__(*arguments, daemon=True, **options)


Ran = collections.namedtuple('Ran', 'kind copy target scope files')


class World:
    """What every stand-in copy did: each child in order, with the bytes and scope of the copy that ran it."""

    def __init__(self, tool, behave):
        self.tool = tool
        self.behave = behave
        self.lock = threading.Lock()
        self.log = []
        self.live = 0
        self.peak = 0
        self.doubled = False

    def child(self, copy, kind, target, default):
        with self.lock:
            self.log.append(Ran(kind, copy.index, target, copy.scope, dict(copy.files)))
            copy.live += 1
            self.live += 1
            self.peak = max(self.peak, self.live)
            self.doubled = self.doubled or copy.live > 1
        try:
            reply = self.behave(kind, copy, target) if self.behave else None
            return default if reply is None else reply
        finally:
            with self.lock:
                copy.live -= 1
                self.live -= 1

    def seen(self, kind):
        return [entry for entry in self.log if entry.kind == kind]


class Copy:
    """A stand-in worker copy: the bytes of two paths, a scope and the children it ran."""

    def __init__(self, world, index):
        self.world = world
        self.index = index
        self.files = dict(BASE_FILES)
        self.scope = (None, None)
        self.runner = True
        self.live = 0
        self.remaining = None

    def write(self, path, data):
        self.files[path] = data

    def registry_listing(self):
        return LISTING

    def run_test(self, test, timeout, phase=None):
        return self.world.child(self, 'test', test, self.world.tool.Child('pass', None))

    def logged_suites(self, path, timeout, phase):
        return self.world.child(self, 'suites', '%s:%s' % (path, phase), ('pass', {}))

    def run_family(self, raw, count, remaining):
        self.remaining = remaining
        return self.world.child(self, 'family', raw, 'pass')


class Stage2(Direct):
    """Stage-two work over stand-in copies, with threads that a red run cannot leave behind."""

    def setUp(self):
        super().setUp()
        patcher = mock.patch.object(self.tool.threading, 'Thread', Daemon)
        patcher.start()
        self.addCleanup(patcher.stop)

    def build(self, behave=None, stage2=30):
        self.world = World(self.tool, behave)
        context = self.tool.Context({'p.py': ['t_p.py'], 'q.py': ['t_q.py']}, 5, stage2, [])
        context.registry = self.registry()
        context.posted = []
        post = context.post

        def recording(function):
            task = post(function)
            context.posted.append(task)
            return task

        context.post = recording
        return context

    def settled(self, context):
        """Every posted task was run or given up: none is left for a copy to take."""
        self.assertEqual([task for task in context.posted if not task.ticket.empty()], [])

    def copy(self, index):
        return Copy(self.world, index)

    def mutant(self, path='p.py', number=1):
        data = ('%s mutated %d\n' % (path[0], number)).encode()
        source = SimpleNamespace(data=BASE_FILES[path], render=lambda start, end, replacement: ('x = 1\n', data))
        return SimpleNamespace(id='%s::mutant-%d' % (path, number), path=path, source=source, start=0, end=0,
                               replacement='', data=data)

    def families(self, *names):
        return [(name, name, 1) for name in names]

    def thread(self, target):
        thread = Daemon(target=target)
        thread.start()
        self.addCleanup(thread.join, LIMIT)
        return thread

    def serving(self, context, copies):
        """Start copies that have no mutant left and wait for posted work until the test dismisses them."""
        for copy in copies:
            self.thread(lambda copy=copy: context.idle(copy))
        self.addCleanup(context.dismiss, len(copies))

    def drive(self, context, copies, mutants):
        box = []

        def go():
            try:
                box.append(self.tool.run_mutants(context, copies, mutants))
            except BaseException as error:
                box.append(error)

        thread = Daemon(target=go)
        thread.start()
        thread.join(LIMIT)
        if thread.is_alive():
            context.registry.stop()
            context.dismiss(len(copies))
            self.fail('the run did not end within %d s' % LIMIT)
        if isinstance(box[0], BaseException):
            raise box[0]
        return box[0]


class ScreenCases(Stage2):
    ALL = {'eval/a': True, 'eval/b': True}
    HALF = {'eval/a': True, 'eval/b': False}
    NONE = {'eval/a': False, 'eval/b': False}

    def trust(self, baseline, neutral, served):
        started = threading.Event()

        def behave(kind, copy, target):
            if kind != 'suites':
                return None
            if target.endswith('baseline'):
                if served:
                    started.wait(5)
                return baseline
            started.set()
            return neutral

        context = self.build(behave)
        owner, helper, mutant = self.copy(1), self.copy(2), self.mutant()
        if served:
            self.serving(context, [helper])
        result = context.trusted_families(owner, mutant, mutant.data)
        return context, result, owner, helper, mutant

    def test_the_two_screens_follow_the_serial_rule_whoever_runs_the_neutral_one(self):
        rows = [
            ('both pass', ('pass', self.ALL), ('pass', self.ALL), {'eval/a', 'eval/b'}, set(), {}),
            ('the baseline fails one', ('failed', self.HALF), ('pass', self.ALL), {'eval/a'}, {'eval/b'}, {}),
            ('the neutral run fails one', ('pass', self.ALL), ('failed', self.HALF), {'eval/a'}, {'eval/b'}, {}),
            ('nothing passes and the runner failed', ('failed', self.NONE), ('failed', self.NONE), None,
             {'eval/a', 'eval/b'}, {'p.py': []}),
            ('the neutral run times out', ('pass', self.ALL), ('timeout', {}), None, set(), {}),
            ('the neutral run errors', ('pass', self.ALL), ('error', {}), None, set(), {}),
            ('the baseline times out', ('timeout', {}), ('pass', self.ALL), None, set(), {}),
            ('the baseline errors', ('error', {}), ('pass', self.ALL), None, set(), {}),
        ]
        for served in (False, True):
            for label, baseline, neutral, trusted, excluded, units in rows:
                with self.subTest(served=served, row=label):
                    context, result, owner, helper, mutant = self.trust(baseline, neutral, served)
                    self.assertEqual(result, trusted)
                    self.assertEqual({name for name, _ in context.excluded_families}, excluded)
                    self.assertEqual((context.blocked, context.units), (trusted is None, units))
                    self.settled(context)
                    self.assertEqual((owner.files, owner.scope),
                                     (dict(BASE_FILES, **{'p.py': mutant.data}), ('p.py', mutant.id)))
                    self.assertEqual((helper.files, helper.scope), (BASE_FILES, (None, None)))
                    ran = sorted((entry.target.split(':')[1], entry.copy) for entry in self.world.seen('suites'))
                    if served:
                        self.assertEqual(ran, [('stage2-baseline', 1), ('stage2-neutral', 2)])
                    elif baseline[0] in ('pass', 'failed'):
                        self.assertEqual(ran, [('stage2-baseline', 1), ('stage2-neutral', 1)])
                    else:
                        self.assertEqual(ran, [('stage2-baseline', 1)])

    def test_a_served_neutral_screen_overlaps_the_baseline_in_another_copy(self):
        context, result, owner, helper, mutant = self.trust(('pass', self.ALL), ('pass', self.ALL), True)
        baseline, neutral = self.world.seen('suites')
        self.assertEqual((baseline.target, baseline.copy, baseline.files), ('p.py:stage2-baseline', 1, BASE_FILES))
        self.assertEqual((neutral.target, neutral.copy, neutral.scope), ('p.py:stage2-neutral', 2, ('p.py', None)))
        self.assertEqual(neutral.files, dict(BASE_FILES, **{'p.py': self.tool.neutral(BASE_FILES['p.py'])}))

    def test_an_owner_that_ran_its_own_neutral_screen_still_kills_at_stage_two(self):
        mutated = []

        def behave(kind, copy, target):
            if kind == 'suites':
                return ('failed', {'eval/kill': False}) if target.endswith(':stage2') else (
                    'pass', {'eval/bad': False, 'eval/kill': True})
            if kind == 'family':
                return 'fail' if copy.files['p.py'] == mutated[0].data else 'pass'

        context = self.build(behave)
        owner = self.copy(1)
        mutated.append(self.mutant())
        outcome = context.evaluate(owner, mutated[0])
        self.assertEqual(outcome, self.tool.Outcome('killed', 2, 'eval/kill'))
        neutral = [entry for entry in self.world.seen('suites') if entry.target.endswith('neutral')]
        self.assertEqual([(entry.copy, entry.files['p.py']) for entry in neutral],
                         [(1, self.tool.neutral(BASE_FILES['p.py']))])
        self.assertEqual(owner.files, BASE_FILES)
        self.settled(context)


class SpreadCases(Stage2):
    def test_a_failure_in_a_serving_copy_sets_the_verdict_and_the_runner_confirms_it(self):
        busy, gate = threading.Event(), threading.Event()

        def behave(kind, copy, target):
            if target == 'eval/slow':
                busy.set()
                gate.wait(LIMIT)
            elif target == 'eval/kill':
                gate.set()
                return 'fail'
            elif kind == 'suites':
                return ('failed', {'eval/kill': False})

        context = self.build(behave)
        owner, helper, mutant = self.copy(1), self.copy(2), self.mutant()
        context.seen_excluded = {'p.py': {'eval/bad'}}

        def serve():
            busy.wait(LIMIT)
            context.serve(helper)

        self.thread(serve)
        survived = self.tool.Outcome('survived', None, None)
        outcome = context.stage_two(owner, mutant, {'eval/slow', 'eval/kill', 'eval/tail'}, survived)
        self.assertEqual(outcome, self.tool.Outcome('killed', 2, 'eval/kill'))
        self.assertEqual([(entry.kind, entry.copy, entry.target) for entry in self.world.log],
                         [('family', 1, 'eval/slow'), ('family', 2, 'eval/kill'), ('suites', 1, 'p.py:stage2')])
        kill = self.world.log[1]
        self.assertEqual((kill.scope, kill.files['p.py']), (('p.py', mutant.id), mutant.data))
        self.assertEqual((helper.files, helper.scope), (BASE_FILES, (None, None)))
        self.settled(context)

    def spread(self, names, behave, helpers, stage2=30):
        context = self.build(behave, stage2)
        copies = [self.copy(number) for number in range(1, helpers + 2)]
        self.serving(context, copies[1:])
        verdict = context.screen_families(copies[0], self.families(*names), self.mutant())
        return context, verdict, copies

    def test_the_verdict_equals_the_serial_one_with_and_without_serving_copies(self):
        names = ['eval/a', 'eval/b', 'eval/c']
        for helpers in (0, 2):
            for position in range(3):
                for kind in ('fail', 'timeout'):
                    with self.subTest(helpers=helpers, position=position, kind=kind):
                        def behave(_, copy, target):
                            time.sleep(0.05)
                            return kind if target == names[position] else None

                        context, verdict, copies = self.spread(names, behave, helpers)
                        self.assertEqual(verdict, kind)
                        ran = [entry.target for entry in self.world.seen('family')]
                        self.assertEqual(len(ran), len(set(ran)))
                        self.settled(context)
                        for copy in copies[1:]:
                            self.assertEqual((copy.files, copy.scope), (BASE_FILES, (None, None)))
            with self.subTest(helpers=helpers, kind='pass'):
                context, verdict, _ = self.spread(names, lambda *item: time.sleep(0.05), helpers)
                self.assertEqual((verdict, len(self.world.seen('family'))), ('pass', 3))

    def test_a_failure_in_the_owner_stops_every_later_family_in_registry_order(self):
        names = ['eval/a', 'eval/b', 'eval/c', 'eval/d']
        context, verdict, _ = self.spread(
            names, lambda kind, copy, target: 'fail' if target == 'eval/b' else None, 0)
        self.assertEqual((verdict, [entry.target for entry in self.world.seen('family')]),
                         ('fail', ['eval/a', 'eval/b']))

    def test_the_spread_never_runs_two_children_in_one_copy_or_more_than_the_copies(self):
        names = ['eval/f%d' % number for number in range(6)]
        context, verdict, copies = self.spread(names, lambda *item: time.sleep(0.3), 2)
        self.assertEqual(verdict, 'pass')
        self.assertEqual(sorted(entry.target for entry in self.world.seen('family')), names)
        self.assertFalse(self.world.doubled)
        self.assertTrue(2 <= self.world.peak <= 3, self.world.peak)
        self.assertEqual({entry.copy for entry in self.world.seen('family')}, {1, 2, 3})
        for entry in self.world.seen('family'):
            if entry.copy != 1:
                self.assertEqual((entry.scope, entry.files['p.py']), (('p.py', 'p.py::mutant-1'), b'p mutated 1\n'))

    def test_one_budget_covers_the_whole_spread(self):
        def behave(kind, copy, target):
            time.sleep(min(0.3, copy.remaining))
            return 'pass' if copy.remaining >= 0.3 else 'timeout'

        names = ['eval/a', 'eval/b', 'eval/c']
        context, verdict, _ = self.spread(names, behave, 0, stage2=0.5)
        self.assertEqual((verdict, [entry.target for entry in self.world.seen('family')]),
                         ('timeout', ['eval/a', 'eval/b']))
        context, verdict, _ = self.spread(names + ['eval/d'], behave, 1, stage2=0.5)
        self.assertEqual(verdict, 'timeout')

    def test_two_trusted_families_run_in_two_copies_at_once(self):
        both = threading.Barrier(2)

        def behave(kind, copy, target):
            both.wait(LIMIT / 2)

        context, verdict, copies = self.spread(['eval/a', 'eval/b'], behave, 1)
        self.assertEqual(verdict, 'pass')
        self.assertEqual(sorted((entry.target, entry.copy) for entry in self.world.seen('family')),
                         [('eval/a', 1), ('eval/b', 2)])


class ServeCases(Stage2):
    def test_a_copy_serves_another_path_only_after_its_own_mutant_is_restored(self):
        baseline_up, neutral_ran = threading.Event(), threading.Event()
        base_p, base_q = BASE_FILES['p.py'], BASE_FILES['q.py']
        later = []

        def behave(kind, copy, target):
            if target == 't_p.py':
                if copy.scope[1] == 'p.py::mutant-1':
                    baseline_up.wait(LIMIT)
                else:
                    later.append(neutral_ran.is_set())
                return self.tool.Child('fail', 'test_p')
            if target == 'q.py:stage2-baseline':
                baseline_up.set()
                neutral_ran.wait(LIMIT)
                return ('pass', {'eval/bad': False, 'eval/dep': True})
            if target == 'q.py:stage2-neutral':
                neutral_ran.set()
                return ('pass', {'eval/bad': False, 'eval/dep': copy.files['p.py'] == base_p})
            if target == 'eval/dep':
                return 'fail' if copy.files['q.py'] != base_q else 'pass'
            if target == 'q.py:stage2':
                return ('failed', {'eval/bad': False, 'eval/dep': False})

        context = self.build(behave)
        entries = []
        for name in ('serve', 'idle'):
            def watched(worker, original=getattr(context, name)):
                entries.append((worker.scope, dict(worker.files)))
                return original(worker)

            setattr(context, name, watched)
        mutants = [self.mutant('p.py'), self.mutant('q.py'), self.mutant('p.py', 2)]
        results = self.drive(context, [self.copy(1), self.copy(2)], mutants)
        killed = self.tool.Outcome('killed', 1, 't_p.py::test_p')
        self.assertEqual(results, {'p.py::mutant-1': killed, 'p.py::mutant-2': killed,
                                   'q.py::mutant-1': self.tool.Outcome('killed', 2, 'eval/dep')})
        self.assertEqual(later, [True], 'a copy took its next mutant before it served the posted screen')
        self.assertTrue(entries)
        self.assertEqual([item for item in entries if item != ((None, None), BASE_FILES)], [])
        baseline, neutral = [entry for entry in self.world.seen('suites') if 'stage2-' in entry.target]
        self.assertNotEqual(baseline.copy, neutral.copy)
        self.assertEqual(neutral.files['p.py'], base_p)
        self.settled(context)

    def test_workers_that_are_all_inside_stage_two_serve_nobody_and_finish_within_the_budget(self):
        barrier, together, again = threading.Barrier(3), threading.Barrier(3), threading.Barrier(3)

        def behave(kind, copy, target):
            if kind == 'test':
                barrier.wait(LIMIT)
            elif kind == 'suites':
                if target.endswith(':stage2'):
                    return ('failed', {'eval/kill': False})
                return ('pass', {'eval/bad': False, 'eval/slow': True, 'eval/kill': True, 'eval/tail': False})
            elif target == 'eval/slow':
                together.wait(LIMIT)
            elif target == 'eval/kill':
                again.wait(LIMIT)
                return 'fail'

        context = self.build(behave, stage2=LIMIT)
        mutants = [self.mutant('p.py', number) for number in (1, 2, 3)]
        started = time.monotonic()
        results = self.drive(context, [self.copy(number) for number in (1, 2, 3)], mutants)
        self.assertLess(time.monotonic() - started, LIMIT)
        self.assertEqual({item.id: results[item.id] for item in mutants},
                         {item.id: self.tool.Outcome('killed', 2, 'eval/kill') for item in mutants})
        for item in mutants:
            ran = [(entry.copy, entry.target) for entry in self.world.seen('family') if entry.scope[1] == item.id]
            owner = ran[0][0]
            self.assertEqual(ran, [(owner, 'eval/slow'), (owner, 'eval/kill')])
        self.assertEqual(len({entry.copy for entry in self.world.seen('family')}), 3)
        screens = sorted(entry.target for entry in self.world.seen('suites') if 'stage2-' in entry.target)
        self.assertEqual(screens, ['p.py:stage2-baseline', 'p.py:stage2-neutral'])
        self.settled(context)

    def test_one_worker_runs_every_mutant_and_all_of_its_own_posted_work(self):
        def behave(kind, copy, target):
            if kind == 'suites':
                if target.endswith(':stage2'):
                    return ('failed', {'eval/kill': False})
                return ('pass', {'eval/bad': False, 'eval/slow': True, 'eval/kill': True, 'eval/tail': False})
            if target == 'eval/kill':
                return 'fail'

        context = self.build(behave)
        results = self.drive(context, [self.copy(1)], [self.mutant('p.py', 1), self.mutant('p.py', 2)])
        self.assertEqual(results, {'p.py::mutant-%d' % number: self.tool.Outcome('killed', 2, 'eval/kill')
                                   for number in (1, 2)})
        self.assertEqual([entry.target for entry in self.world.seen('family')], ['eval/slow', 'eval/kill'] * 2)
        self.settled(context)

    def test_a_failing_mutant_ends_the_run_while_other_copies_wait_to_serve(self):
        def behave(kind, copy, target):
            if target == 't_p.py':
                raise RuntimeError('boom')

        context = self.build(behave)
        with self.assertRaises(RuntimeError):
            self.drive(context, [self.copy(1), self.copy(2)], [self.mutant('p.py')])

    def test_idle_copies_wait_for_posted_work_until_they_are_dismissed(self):
        context = self.build()
        server = self.thread(lambda: context.idle(self.copy(1)))
        server.join(0.7)
        self.assertTrue(server.is_alive(), 'a copy left before it was dismissed')
        context.dismiss(1)
        server.join(LIMIT)
        self.assertFalse(server.is_alive())

    def test_an_idle_copy_takes_posted_work_and_its_owner_waits_for_the_result(self):
        context = self.build()
        running = threading.Event()

        def slow(copy):
            running.set()
            time.sleep(0.8)
            return copy.index

        self.serving(context, [self.copy(2)])
        task = context.post(slow)
        self.assertTrue(running.wait(LIMIT))
        self.assertEqual(context.finish(task, self.copy(1)), 2)
        self.settled(context)

    def test_an_owner_runs_posted_work_nobody_has_taken_itself(self):
        context = self.build()
        task = context.post(lambda copy: copy.index)
        self.assertEqual(context.finish(task, self.copy(1)), 1)
        self.settled(context)

    def test_a_task_runs_once_and_a_cancelled_one_never_runs(self):
        context = self.build()
        ran = []
        cancelled = context.post(lambda copy: ran.append(copy.index))
        taken = context.post(lambda copy: ran.append(copy.index))
        cancelled.cancel()
        context.serve(self.copy(2))
        taken.cancel()
        context.finish(taken, self.copy(3))
        self.assertEqual(ran, [2])
        self.settled(context)

    def test_work_that_fails_in_a_serving_copy_fails_its_owner_too(self):
        context = self.build()

        def broken(copy):
            raise RuntimeError('broken')

        task = context.post(broken)

        def serve():
            with self.assertRaises(RuntimeError):
                context.serve(self.copy(2))

        self.thread(serve).join(LIMIT)
        with self.assertRaises(RuntimeError):
            context.finish(task, self.copy(1))


if __name__ == '__main__':
    unittest.main()
