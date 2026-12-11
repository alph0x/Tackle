"""Faster maintaining/mutation_check.py runs: selection by path, direct family screening, parallel preparation,
the journal, the checkout check, child cleanup, the timing log and fail-fast module runs.

Every case runs the tool as a subprocess on a disposable Git repository. The expected values come from the
fixture construction, never from the tool output. A case that starts a hanging child bounds the hang and kills
every pid it recorded when it ends, so a red run leaks nothing.
"""
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import unittest
from pathlib import Path

from test_mutation_check import (
    BOX, BOX_BASE, CLAMP, CLAMP_FILES, CLAMP_STRONG, CLAMP_WEAK, FLIP, GIT_ENV, INC, INC_BASE, LOGGED, LOOP,
    LOOP_FILES, LOOP_HANG, LOOP_IDS, RELEVANCE, RELEVANCE_SCHEMA, ROOT, STAGE_TWO_KILLS, STUB, STUB_MODES, TOOL,
    Fixture, Run, ToolCase, digest12, flip_files, git, header, loaded, pinned_body, snapshot, unit)

CHECK_BASE = 'def inc(x):\n    return x\n'
CHECK = 'def inc(x):\n    return x + 1\n'
OTHER_CHECK = 'def inc(x):\n    return x * 2\n'
STRICT_INC = '    def test_inc(self):\n        self.assertEqual(one.inc(1), 2)\n'
WEAK_INC = '    def test_inc(self):\n        self.assertGreater(one.inc(1), 1)\n'
HIDDEN_LOAD = ("import importlib.util\n\nspec = importlib.util.spec_from_file_location(\n"
               "    'target', ROOT / ('pkg/al' + 'pha/check' + '.py'))\none = importlib.util.module_from_spec(spec)\n"
               "spec.loader.exec_module(one)\n")
UNIT_DIR = 'eval/tests/unit/'
ALWAYS = '    def test_always(self):\n        self.assertTrue(True)\n'
STAGE_TWO_QUIET = unit('from pkg.flip import flip', ALWAYS, depth=2)
FLIP_ID = 'pkg/flip.py::flip::negate::1'
GO_BASE = 'def go(x):\n    return None\n'
GO = 'def go(x):\n    return x\n'
HANG_BASE = 'def go(x):\n    return x\n'
HANG = 'def go(x):\n    return x + 1\n'
MANY_BASE = 'def many(x):\n    return None\n'
MANY = 'def many(x):\n' + ''.join('    x = x + %d\n' % number for number in range(1, 16)) + '    return x\n'


def swap(text, old, new):
    if old not in text:
        raise AssertionError('fixture text lacks ' + old)
    return text.replace(old, new)


def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def recorded(path):
    return [int(item) for item in Path(path).read_text().split()] if Path(path).exists() else []


def note_lines(relative, original, name='MC_LOG'):
    """Module source that appends 'clean' or 'mutated' to the log named by the environment on every import."""
    return ("import os\n\nwith open(os.environ[%r], 'a') as handle:\n"
            "    handle.write('%%s\\n' %% ('clean' if (ROOT / %r).read_text().startswith(%r) else 'mutated'))\n"
            % (name, relative, original))


def manifest(*pairs):
    return json.dumps({'version': 1, 'suites': [
        {'path': path, 'files': [name], 'tests': count} for path, name, count in pairs]})


def stage_two_files(stage_two, pinned=True, listed=True, stub=STUB):
    files = flip_files(stage_two)
    files['eval/run_suites.py'] = stub
    pairs = [('eval/stage2', 'test_stage2.py', 1)]
    if pinned:
        files['eval/pinned/test_pinned.py'] = unit('', pinned_body('pkg/flip.py', FLIP), depth=2)
        pairs.append(('eval/pinned', 'test_pinned.py', 1))
    if listed:
        files['eval/suite-manifest.json'] = manifest(*pairs)
    return files


STUB_UNDER = swap(STUB, 'cwd=args.root, capture_output=True)',
                  "cwd=args.root, capture_output=True,\n                                env=dict(os.environ, MC_UNDER_RUNNER='1'))")
STUB_SWITCH = swap(swap(STUB, "time.sleep(float(os.environ.get('MC_STUB_SLEEP', '0')))", (
    "time.sleep(float(os.environ.get('MC_STUB_SLEEP', '0')))\nif os.environ.get('MC_RUNNER_EXIT'):\n"
    "    sys.exit(int(os.environ['MC_RUNNER_EXIT']))\nneutral = False\nfor name in args.changed:\n"
    "    with open(os.path.join(args.root, name)) as handle:\n"
    "        neutral = neutral or handle.read().rstrip().endswith('neutral')")),
    "suites.append({'path': family, 'passed': child.returncode == 0})",
    "suites.append({'path': family, 'passed': child.returncode == 0 and not (\n"
    "        neutral and os.environ.get('MC_NEUTRAL_FAIL') == family)})")
STUB_RENDEZVOUS = swap(STUB, "time.sleep(float(os.environ.get('MC_STUB_SLEEP', '0')))", (
    "base = os.path.basename(args.changed[0])\nfolder = os.environ['MC_RENDEZVOUS']\n"
    "mine = os.path.join(folder, base + '.started')\nif not os.path.exists(mine):\n"
    "    open(mine, 'w').close()\n    others = [name for name in ('one.py', 'two.py') if name != base]\n"
    "    deadline = time.time() + 10\n"
    "    while time.time() < deadline and not all(os.path.exists(os.path.join(folder, name + '.started')) for name in others):\n"
    "        time.sleep(0.05)\n"
    "    if not all(os.path.exists(os.path.join(folder, name + '.started')) for name in others):\n"
    "        open(os.path.join(folder, 'rendezvous-missed'), 'w').close()"))

HANG_TEST = (header(3) + 'import os\nimport subprocess\nimport time\n\nfrom pkg.hang import go\n\n'
             "if 'return x + 1' not in (ROOT / 'pkg/hang.py').read_text():\n"
             "    sleeper = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'])\n"
             "    with open(os.environ['MC_PIDS'], 'a') as handle:\n"
             "        handle.write('%d\\n%d\\n' % (os.getpid(), sleeper.pid))\n"
             "    time.sleep(float(os.environ.get('MC_HANG', '300')))\n\n\n"
             'class Cases(unittest.TestCase):\n    def test_value(self):\n        self.assertEqual(go(3), 4)\n')
HANG_FILES = {'pkg/__init__.py': '', 'pkg/hang.py': HANG_BASE, 'eval/tests/unit/test_hang.py': HANG_TEST}
EDGE_TEST = HANG_TEST.replace(
    "if 'return x + 1' not in (ROOT / 'pkg/hang.py').read_text():", "TEXT = (ROOT / 'pkg/hang.py').read_text()\n"
    "if '(2)' in TEXT:\n    os.unlink(str(ROOT / 'pkg/hang.py'))\nif '(x - 1)' in TEXT:")


class FastCase(ToolCase):
    def settle(self, record):
        self.addCleanup(self.kill_recorded, record)

    def kill_recorded(self, record):
        for pid in recorded(record):
            try:
                os.kill(pid, signal.SIGKILL)
            except OSError:
                pass

    def launch(self, fixture, *extra, env=None):
        environment = dict(GIT_ENV, TMPDIR=str(self.scratch))
        environment.update(env or {})
        process = subprocess.Popen(
            [sys.executable, '-I', '-B', str(TOOL), '--repo', str(fixture.root), '--base', fixture.base]
            + [str(item) for item in extra], cwd=str(self.work), env=environment, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True, start_new_session=True)
        self.addCleanup(self.destroy, process)
        return process

    def destroy(self, process):
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except OSError:
            pass
        process.wait()
        for stream in (process.stdout, process.stderr):
            stream.close()

    def until(self, check, limit, process=None):
        deadline = time.time() + limit
        while time.time() < deadline:
            if check():
                return True
            if process is not None and process.poll() is not None:
                return check()
            time.sleep(0.05)
        return check()

    def assert_gone(self, record, limit=15):
        pids = recorded(record)
        self.until(lambda: not [pid for pid in pids if alive(pid)], limit)
        self.assertEqual([pid for pid in pids if alive(pid)], [], 'a child outlived the tool')

    def finish(self, process, limit):
        """Wait for the tool to end; a tool that is still running after the limit fails the case."""
        if not self.until(lambda: process.poll() is not None, limit):
            self.fail('the tool was still running after %d s' % limit)
        out, err = process.communicate()
        return process.returncode, out, err

    def run_other(self, tool, fixture, *extra, env=None):
        environment = dict(GIT_ENV, TMPDIR=str(self.scratch))
        environment.update(env or {})
        done = subprocess.run([sys.executable, '-I', '-B', str(tool), '--repo', str(fixture.root),
                               '--base', fixture.base] + [str(item) for item in extra], cwd=str(self.work),
                              env=environment, capture_output=True, text=True, timeout=600)
        return Run(done)

    def lines_of(self, path):
        return [item for item in Path(path).read_text().splitlines() if item] if Path(path).exists() else []

    def journal_records(self, path):
        records = []
        for item in self.lines_of(path):
            try:
                records.append(json.loads(item))
            except ValueError:
                pass
        return records

    def plain(self, run):
        return [item for item in run.report.lines if not item.startswith('journal')]

    def normalized(self, run):
        return [re.sub(r' workers=\d+$', '', item) for item in run.report.lines if not item.startswith('copy-kept ')]


class Selection(FastCase):
    def layout(self, extra=None, tests=None, tree=None):
        files = {'pkg/__init__.py': '', 'pkg/alpha/__init__.py': '', 'pkg/beta/__init__.py': '',
                 'pkg/alpha/check.py': CHECK_BASE, 'pkg/beta/check.py': OTHER_CHECK}
        files.update(extra or {})
        files.update(tests or {})
        return self.make(files, dict({'pkg/alpha/check.py': CHECK}, **(tree or {})))

    def beta_decoy(self):
        return header(3) + '# exercises pkg/beta/check.py\n' + HIDDEN_LOAD + LOGGED + (
            '\n\nclass Cases(unittest.TestCase):\n' + STRICT_INC)

    def test_path_decides_before_the_bare_stem(self):
        """A module that names only another directory's file of the same name never decides, nor even runs."""
        log = self.work / 'runs.log'
        tests = {UNIT_DIR + 'test_alpha.py': unit(loaded(('one', 'pkg/alpha/check.py')), WEAK_INC),
                 UNIT_DIR + 'test_beta.py': self.beta_decoy()}
        run = self.run_tool(self.layout(tests=tests), env={'MC_LOG': str(log)})
        base = 'pkg/alpha/check.py::inc::'
        self.assertEqual(run.report.statuses(), {base + 'arith::1': 'killed', base + 'return-none::1': 'killed',
                                                 base + 'constant::1': 'survived'})
        self.assertEqual(run.report.prefixed('stage1-selected'), ['stage1-selected pkg/alpha/check.py 1'])
        self.assertEqual(self.lines_of(log), [], 'the decoy module ran')
        self.assertEqual(run.code, 1)

    def test_a_declared_mapping_restores_the_module(self):
        """A module that the mapping names still joins the selection and kills what the path module misses."""
        tests = {UNIT_DIR + 'test_alpha.py': unit(loaded(('one', 'pkg/alpha/check.py')), WEAK_INC),
                 UNIT_DIR + 'test_beta.py': self.beta_decoy()}
        entry = {'source': 'pkg/alpha/check.py', 'tests': [UNIT_DIR + 'test_beta.py'],
                 'reason': 'the beta module exercises the alpha file'}
        mapping = json.dumps({'schema': RELEVANCE_SCHEMA, 'entries': [entry]})
        fixture = self.layout(tests=tests, tree={RELEVANCE: mapping})
        run = self.run_tool(fixture, env={'MC_LOG': str(self.work / 'runs.log')})
        item = run.report.mutants['pkg/alpha/check.py::inc::constant::1']
        self.assertEqual((item['status'], item['by']), ('killed', UNIT_DIR + 'test_beta.py::test_inc'))
        self.assertEqual(run.code, 0)

    def test_without_a_distinguishing_segment_the_stem_rule_stays(self):
        """When every directory name also appears in the other file's path, the bare stem still selects."""
        log = self.work / 'runs.log'
        module = header(3) + '# check.py\n' + (
            "import importlib.util\n\nspec = importlib.util.spec_from_file_location(\n"
            "    'target', ROOT / ('pkg/x/' + 'check.py'))\none = importlib.util.module_from_spec(spec)\n"
            "spec.loader.exec_module(one)\n") + LOGGED + '\n\nclass Cases(unittest.TestCase):\n' + STRICT_INC
        files = {'pkg/x/check.py': CHECK_BASE, 'pkg/x/x/check.py': OTHER_CHECK, UNIT_DIR + 'test_x.py': module}
        run = self.run_tool(self.make(files, {'pkg/x/check.py': CHECK}), env={'MC_LOG': str(log)})
        self.assertEqual(set(run.report.statuses().values()), {'killed'})
        self.assertTrue(self.lines_of(log), 'the stem-selected module did not run')
        self.assertEqual(run.code, 0)

    def test_byte_identical_twins_do_not_collide(self):
        """Two changed copies with the same bytes keep their directory names for selection."""
        log = self.work / 'runs.log'
        both = loaded(('one', 'sc/v1/oracle/check.py'), ('two', 'sc/v2/oracle/check.py'))
        body = STRICT_INC + '\n    def test_twin(self):\n        self.assertEqual(two.inc(1), 2)\n'
        decoy = header(3) + '# check.py\n' + LOGGED + '\n\nclass Cases(unittest.TestCase):\n' + ALWAYS
        files = {'sc/v1/oracle/check.py': CHECK_BASE, 'sc/v2/oracle/check.py': CHECK_BASE,
                 'other/v1/oracle/check.py': OTHER_CHECK, UNIT_DIR + 'test_sc.py': unit(both, body),
                 UNIT_DIR + 'test_decoy.py': decoy}
        run = self.run_tool(self.make(files, {'sc/v1/oracle/check.py': CHECK, 'sc/v2/oracle/check.py': CHECK}),
                            env={'MC_LOG': str(log)})
        self.assertEqual(len(run.report.mutants), 6)
        self.assertEqual({item['by'].split('::')[0] for item in run.report.mutants.values()}, {UNIT_DIR + 'test_sc.py'})
        self.assertEqual(self.lines_of(log), [], 'the decoy module ran')
        self.assertEqual(run.code, 0)

    def test_dotted_import_selects_only_its_package(self):
        """A module that imports the changed file from its package decides; one that imports the other does not."""
        log = self.work / 'runs.log'
        strict = '    def test_inc(self):\n        self.assertEqual(check.inc(1), 2)\n'
        other = unit('from pkg.beta import check\n' + LOGGED, '    def test_inc(self):\n        self.assertEqual(check.inc(2), 4)\n')
        tests = {UNIT_DIR + 'test_dot.py': unit('from pkg.alpha import check', strict),
                 UNIT_DIR + 'test_other.py': other}
        run = self.run_tool(self.layout(tests=tests), env={'MC_LOG': str(log)})
        self.assertEqual(set(run.report.statuses().values()), {'killed'})
        self.assertEqual({item['by'].split('::')[0] for item in run.report.mutants.values()}, {UNIT_DIR + 'test_dot.py'})
        self.assertEqual(self.lines_of(log), [])
        self.assertEqual(run.code, 0)

    def test_a_longer_directory_name_is_not_the_segment(self):
        """A directory whose name only starts with the segment gives no match."""
        log = self.work / 'runs.log'
        lookalike = header(3) + '# pkg/alpha2/check.py\n' + LOGGED + '\n\nclass Cases(unittest.TestCase):\n' + ALWAYS
        tests = {UNIT_DIR + 'test_alpha.py': unit(loaded(('one', 'pkg/alpha/check.py')), STRICT_INC),
                 UNIT_DIR + 'test_lookalike.py': lookalike}
        run = self.run_tool(self.layout(extra={'pkg/alpha2/check.py': OTHER_CHECK + '\n'}, tests=tests),
                            env={'MC_LOG': str(log)})
        self.assertEqual(set(run.report.statuses().values()), {'killed'})
        self.assertEqual(self.lines_of(log), [], 'a lookalike directory selected a module')
        self.assertEqual(run.code, 0)

    def test_a_path_inside_longer_text_still_selects(self):
        """A module that holds the whole path behind another name is selected without the segment as a token."""
        loader = ("import importlib.util\n\nspec = importlib.util.spec_from_file_location(\n"
                  "    'target', ROOT.joinpath('s' + 'c', 'v1', 'oracle', 'check' + '.py'))\n"
                  'one = importlib.util.module_from_spec(spec)\nspec.loader.exec_module(one)\n')
        module = header(3) + '# my-sc/v1/oracle/check.py\n' + loader + '\n\nclass Cases(unittest.TestCase):\n' + STRICT_INC
        files = {'sc/v1/oracle/check.py': CHECK_BASE, 'other/v1/oracle/check.py': OTHER_CHECK,
                 UNIT_DIR + 'test_sc.py': module}
        run = self.run_tool(self.make(files, {'sc/v1/oracle/check.py': CHECK}))
        self.assertEqual(set(run.report.statuses().values()), {'killed'})
        self.assertEqual(run.report.prefixed('stage1-selected'), ['stage1-selected sc/v1/oracle/check.py 1'])
        self.assertEqual(run.code, 0)

    def test_an_import_of_the_file_selects_it(self):
        """A module that imports the changed file by its dotted path is selected; one that imports another is not."""
        log = self.work / 'runs.log'
        strict = '    def test_inc(self):\n        self.assertEqual(check.inc(1), 2)\n'
        decoy = unit('import pkg.beta.check as check\n' + LOGGED,
                     '    def test_inc(self):\n        self.assertEqual(check.inc(2), 4)\n')
        tests = {UNIT_DIR + 'test_dotted.py': unit('import pkg.alpha.check as check', strict),
                 UNIT_DIR + 'test_decoy.py': decoy}
        run = self.run_tool(self.layout(tests=tests), env={'MC_LOG': str(log)})
        self.assertEqual(set(run.report.statuses().values()), {'killed'})
        self.assertEqual({item['by'].split('::')[0] for item in run.report.mutants.values()},
                         {UNIT_DIR + 'test_dotted.py'})
        self.assertEqual(self.lines_of(log), [])
        self.assertEqual(run.report.prefixed('stage1-selected'), ['stage1-selected pkg/alpha/check.py 1'])


class FamilyScreen(FastCase):
    def calls(self, name='stub.log'):
        return [json.loads(item) for item in self.lines_of(self.work / name)]

    def test_direct_failure_is_confirmed_by_the_runner(self):
        """A trusted family that fails directly kills only after one runner call under the mutant."""
        fixture = self.make(stage_two_files(STAGE_TWO_KILLS), {'pkg/flip.py': FLIP})
        run = self.run_tool(fixture, env={'MC_STUB_LOG': str(self.work / 'stub.log')})
        item = run.report.mutants[FLIP_ID]
        self.assertEqual((item['status'], item['stage'], item['by']), ('killed', '2', 'eval/stage2'))
        self.assertEqual(len(self.calls()), 3, 'baseline, neutral mutant and the confirmation')
        self.assertEqual(run.report.prefixed('stage2-excluded'), ['stage2-excluded eval/pinned pkg/flip.py'])
        self.assertEqual((run.report.lines[-1], run.code), ('result: complete', 0))

    def test_all_trusted_families_keep_the_runner_call(self):
        """With no excluded family the runner is called under the mutant as before."""
        fixture = self.make(stage_two_files(STAGE_TWO_KILLS, pinned=False), {'pkg/flip.py': FLIP})
        run = self.run_tool(fixture, env={'MC_STUB_LOG': str(self.work / 'stub.log')})
        self.assertEqual(run.report.mutants[FLIP_ID]['by'], 'eval/stage2')
        self.assertEqual(len(self.calls()), 3)

    def test_direct_pass_skips_the_runner(self):
        """A mutant that every trusted family passes survives without a runner call."""
        fixture = self.make(stage_two_files(STAGE_TWO_QUIET), {'pkg/flip.py': FLIP})
        run = self.run_tool(fixture, env={'MC_STUB_LOG': str(self.work / 'stub.log')})
        self.assertEqual(run.report.mutants[FLIP_ID]['status'], 'survived')
        self.assertEqual(len(self.calls()), 2, 'the baseline and the neutral mutant only')
        self.assertEqual((run.report.lines[-1], run.code), ('result: complete', 1))

    def test_without_a_manifest_the_runner_decides(self):
        """No registry file in the copy means no direct screen."""
        fixture = self.make(stage_two_files(STAGE_TWO_KILLS, listed=False), {'pkg/flip.py': FLIP})
        run = self.run_tool(fixture, env={'MC_STUB_LOG': str(self.work / 'stub.log')})
        self.assertEqual(run.report.mutants[FLIP_ID]['by'], 'eval/stage2')
        self.assertEqual(len(self.calls()), 3)
        quiet = self.make(stage_two_files(STAGE_TWO_QUIET, listed=False), {'pkg/flip.py': FLIP})
        again = self.run_tool(quiet, env={'MC_STUB_LOG': str(self.work / 'again.log')})
        self.assertEqual(again.report.mutants[FLIP_ID]['status'], 'survived')
        self.assertEqual(len(self.calls('again.log')), 3)

    def test_an_unusable_registry_leaves_the_runner_in_charge(self):
        """A registry file that does not parse, or lacks a trusted family, never gives a direct screen."""
        good = manifest(('eval/stage2', 'test_stage2.py', 1), ('eval/pinned', 'test_pinned.py', 1))
        bad = {'not json': '{', 'no suites': '{}', 'entry not an object': '{"suites": ["eval/stage2"]}',
               'count as text': good.replace('"tests": 1', '"tests": "1"', 1),
               'count as flag': good.replace('"tests": 1', '"tests": true', 1),
               'count differs': good.replace('"tests": 1', '"tests": 2', 1),
               'path as number': '{"suites": [{"path": 3, "tests": 1}]}',
               'family missing': manifest(('eval/pinned', 'test_pinned.py', 1))}
        for label, text in bad.items():
            with self.subTest(label=label):
                files = stage_two_files(STAGE_TWO_QUIET, listed=False)
                files['eval/suite-manifest.json'] = text
                log = 'registry-%s.log' % label.replace(' ', '-')
                run = self.run_tool(self.make(files, {'pkg/flip.py': FLIP}), env={'MC_STUB_LOG': str(self.work / log)})
                self.assertEqual(run.report.mutants[FLIP_ID]['status'], 'survived')
                self.assertEqual(len(self.calls(log)), 3, 'the runner call under the mutant was skipped')

    def test_a_registry_that_lists_only_the_trusted_families_still_screens(self):
        """A registry that names exactly the trusted families is enough for the direct screen."""
        files = stage_two_files(STAGE_TWO_QUIET, listed=False)
        files['eval/suite-manifest.json'] = manifest(('eval/stage2', 'test_stage2.py', 1))
        run = self.run_tool(self.make(files, {'pkg/flip.py': FLIP}), env={'MC_STUB_LOG': str(self.work / 'stub.log')})
        self.assertEqual(run.report.mutants[FLIP_ID]['status'], 'survived')
        self.assertEqual(len(self.calls()), 2, 'the runner was called under the mutant')

    def test_the_stage_two_budget_is_shared_and_ends_in_a_timeout(self):
        """A trusted family that outlasts the stage-two limit under the mutant gives a timeout, not a kill."""
        pids = self.work / 'pids.txt'
        self.settle(pids)
        slow = unit('import os\nimport subprocess\nimport time\n\nfrom pkg.flip import flip', (
            '    def test_flips(self):\n        if flip(True):\n'
            "            sleeper = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'])\n"
            "            with open(os.environ['MC_PIDS'], 'a') as handle:\n"
            "                handle.write('%d\\n%d\\n' % (os.getpid(), sleeper.pid))\n"
            "            time.sleep(float(os.environ.get('MC_HANG', '300')))\n"
            '        self.assertFalse(flip(True))\n'), depth=2)
        fixture = self.make(stage_two_files(slow), {'pkg/flip.py': FLIP})
        run = self.run_tool(fixture, '--stage2-timeout', '3', env={'MC_PIDS': str(pids), 'MC_HANG': '60',
                                                                  'MC_STUB_LOG': str(self.work / 'stub.log')})
        self.assertEqual(run.report.mutants[FLIP_ID]['status'], 'timeout')
        self.assertEqual((run.report.lines[-1], run.code), ('result: incomplete (timeout)', 3))
        self.assertEqual(len(self.calls()), 2, 'a timeout under the mutant needs no runner call')
        self.assert_gone(pids)

    def test_a_direct_failure_the_runner_does_not_reproduce_is_no_kill(self):
        """The runner's own result decides: a family that fails only outside the runner leaves a survivor."""
        outside = unit('import os\n\nfrom pkg.flip import flip', (
            '    def test_under_the_runner(self):\n        self.assertEqual(os.environ.get("MC_UNDER_RUNNER"), "1")\n'),
            depth=2)
        fixture = self.make(stage_two_files(outside, stub=STUB_UNDER), {'pkg/flip.py': FLIP})
        run = self.run_tool(fixture, env={'MC_STUB_LOG': str(self.work / 'stub.log')})
        self.assertEqual(run.report.mutants[FLIP_ID]['status'], 'survived')
        self.assertFalse([item for item in run.report.mutants.values() if item['stage'] == '2'])
        self.assertEqual(len(self.calls()), 3, 'baseline, neutral mutant and the confirmation')

    def real_runner(self, stage_two, other=None):
        """The fixture with the real runner; other is None, 'first' or 'last': a quiet family that logs its runs."""
        files = flip_files(stage_two)
        files['eval/run_suites.py'] = (ROOT / 'eval/run_suites.py').read_text(encoding='utf-8')
        files['eval/check_selection.py'] = (ROOT / 'eval/check_selection.py').read_text(encoding='utf-8')
        files['eval/pinned/test_pinned.py'] = unit(LOGGED, pinned_body('pkg/flip.py', FLIP), depth=2)
        pairs = [('eval/tests/unit', 'test_flip.py', 1), ('eval/stage2', 'test_stage2.py', 1),
                 ('eval/pinned', 'test_pinned.py', 1)]
        families = ['eval/stage2', 'eval/pinned']
        if other:
            files['eval/other/test_other.py'] = unit(LOGGED, ALWAYS, depth=2)
            pairs.insert(1 if other == 'first' else len(pairs), ('eval/other', 'test_other.py', 1))
            families.append('eval/other')
        files['eval/suite-manifest.json'] = manifest(*pairs)
        files['eval/check-selection.json'] = json.dumps({
            'version': 1, 'families': [item[0] for item in pairs],
            'rules': [{'patterns': ['pkg/*.py'], 'families': families, 'reason': 'the package feeds every family'}],
            'global_patterns': [], 'ignored_patterns': [], 'test_source_regressions': []})
        return self.make(files, {'pkg/flip.py': FLIP})

    def test_direct_path_through_the_real_runner(self):
        """A strict family kills through the real runner; a quiet one leaves the pinned family at two runs."""
        log = self.work / 'runs.log'
        killed = self.run_tool(self.real_runner(STAGE_TWO_KILLS), env={'MC_LOG': str(log)})
        item = killed.report.mutants[FLIP_ID]
        self.assertEqual((item['status'], item['stage'], item['by']), ('killed', '2', 'eval/stage2'))
        self.assertEqual((killed.report.lines[-1], killed.code), ('result: complete', 0))
        log.unlink()
        quiet = self.run_tool(self.real_runner(STAGE_TWO_QUIET), env={'MC_LOG': str(log)})
        self.assertEqual(quiet.report.mutants[FLIP_ID]['status'], 'survived')
        self.assertEqual(self.lines_of(log), ['test_pinned.py'] * 2, 'only the two baselines run the pinned family')
        self.assertEqual((quiet.report.lines[-1], quiet.code), ('result: complete', 1))

    def test_a_skipped_test_counts_as_a_failing_family(self):
        """A family that skips under the mutant is not a pass; the real runner confirms the kill."""
        skipping = unit('from pkg.flip import flip', (
            '    def test_flips(self):\n        if flip(True) is not False:\n            self.skipTest("wrong flip")\n'
            '        self.assertFalse(flip(True))\n'), depth=2)
        run = self.run_tool(self.real_runner(skipping))
        item = run.report.mutants[FLIP_ID]
        self.assertEqual((item['status'], item['stage'], item['by']), ('killed', '2', 'eval/stage2'))
        self.assertEqual(run.code, 0)

    def test_families_run_in_registry_order_and_stop_at_the_first_failure(self):
        """The direct screen follows the registry order and ends at the first failing family."""
        log = self.work / 'runs.log'
        for position, expected in (('first', 4), ('last', 3)):
            with self.subTest(position=position):
                if log.exists():
                    log.unlink()
                run = self.run_tool(self.real_runner(STAGE_TWO_KILLS, position), env={'MC_LOG': str(log)})
                self.assertEqual(run.report.mutants[FLIP_ID]['by'], 'eval/stage2')
                self.assertEqual(self.lines_of(log).count('test_other.py'), expected)

    def test_a_direct_family_gets_a_fresh_temporary_directory(self):
        """Each direct family run has an empty directory of its own, and nothing of it stays behind."""
        record = self.work / 'tmpdirs.txt'
        recording = unit('import os\n\nfrom pkg.flip import flip\n\nwith open(os.environ["MC_TMPDIRS"], "a") as handle:\n'
                         '    names = os.listdir(os.environ["TMPDIR"])\n'
                         '    handle.write("%s %d %s\\n" % (os.environ["TMPDIR"], len(names),\n'
                         '                                 ",".join(item for item in names if item.startswith("family-"))))\n',
                         '    def test_flips(self):\n        self.assertFalse(flip(True))\n', depth=2)
        run = self.run_tool(self.make(stage_two_files(recording), {'pkg/flip.py': FLIP}),
                            env={'MC_TMPDIRS': str(record)})
        self.assertEqual(run.report.mutants[FLIP_ID]['by'], 'eval/stage2')
        rows = [item.split(' ') for item in self.lines_of(record)]
        direct = [item for item in rows if os.path.basename(item[0]).startswith('family-')]
        self.assertEqual([item[1] for item in direct], ['0'], 'the family directory was not empty or not used')
        self.assertEqual([item[2] for item in rows if item not in direct], [''] * (len(rows) - 1),
                         'a family directory outlived its run')


class Prepare(FastCase):
    def slow_modules(self, roots):
        slow = ("import os\nimport time\n\nwith open(os.environ['MC_ROOTS'], 'a') as handle:\n"
                "    handle.write('%%s %%s\\n' %% (ROOT, 'clean' if (ROOT / 'pkg/mod.py').read_text().startswith(%r)"
                " else 'mutated'))\ntime.sleep(1)\n" % CLAMP)
        imports = 'from pkg.mod import clamp\n' + slow
        return {UNIT_DIR + 'test_a_weak.py': unit(imports, CLAMP_WEAK.split('class Cases(unittest.TestCase):\n')[1]),
                UNIT_DIR + 'test_b_failing.py': unit(imports, (
                    '    def test_broken(self):\n        self.assertEqual(clamp(5, 0, 10), (6, False))\n')),
                UNIT_DIR + 'test_c_pinned.py': unit(imports, pinned_body('pkg/mod.py', CLAMP))}

    def test_prepare_runs_on_several_workers(self):
        """The baseline and neutral screens spread over the workers and give the report one worker gives."""
        files = {'pkg/__init__.py': '', 'pkg/mod.py': 'def clamp(x, lo, hi):\n    return x, False\n'}
        files.update(self.slow_modules(None))
        fixture = self.make(files, {'pkg/mod.py': CLAMP})
        one_roots, three_roots = self.work / 'one.txt', self.work / 'three.txt'
        one = self.run_tool(fixture, '--keep-copy', env={'MC_ROOTS': str(one_roots)})
        three = self.run_tool(fixture, '--keep-copy', '--workers', '3', env={'MC_ROOTS': str(three_roots)})
        self.assertEqual(self.normalized(three), self.normalized(one))
        self.assertEqual(three.report.lines[0].split()[-1], 'workers=3')
        self.assertEqual(three.report.prefixed('baseline-excluded'), ['baseline-excluded ' + UNIT_DIR + 'test_b_failing.py'])
        self.assertEqual(three.report.prefixed('byte-sensitive-excluded'),
                         ['byte-sensitive-excluded %stest_c_pinned.py pkg/mod.py' % UNIT_DIR])
        clean = {line.split()[0] for line in self.lines_of(three_roots) if line.endswith(' clean')}
        self.assertGreaterEqual(len(clean), 2, 'every screen ran in one copy')

    def test_trust_is_locked_per_path(self):
        """Two paths establish their second-stage baselines at the same time."""
        folder = self.work / 'meet'
        folder.mkdir()
        files = {'pkg/__init__.py': '', 'pkg/one.py': 'def one(x):\n    return 0\n', 'pkg/two.py': 'def two(x):\n    return 0\n',
                 'eval/run_suites.py': STUB_RENDEZVOUS, 'eval/stage2/test_stage2.py': unit('', ALWAYS, depth=2),
                 UNIT_DIR + 'test_one.py': unit('from pkg.one import one', '    def test_calls(self):\n        one(1)\n'),
                 UNIT_DIR + 'test_two.py': unit('from pkg.two import two', '    def test_calls(self):\n        two(1)\n')}
        fixture = self.make(files, {'pkg/one.py': 'def one(x):\n    return x\n', 'pkg/two.py': 'def two(x):\n    return x\n'})
        run = self.run_tool(fixture, '--workers', '2', env={'MC_RENDEZVOUS': str(folder)})
        self.assertFalse((folder / 'rendezvous-missed').exists(), 'one path held the other path back')
        self.assertEqual(sorted(path.name for path in folder.iterdir()), ['one.py.started', 'two.py.started'])
        self.assertEqual((run.report.lines[-1], run.code), ('result: complete', 1))

    def test_failed_build_leaves_nothing(self):
        """When every copy fails to build the run ends with one error and no worker area."""
        failing = self.work / 'failbin'
        failing.mkdir()
        script = failing / 'git'
        script.write_text("#!%s\nimport os\nimport sys\nif 'init' in sys.argv[1:]:\n    sys.exit(1)\n"
                          "os.execv(os.environ['MC_REAL_GIT'], [os.environ['MC_REAL_GIT']] + sys.argv[1:])\n" % sys.executable)
        os.chmod(str(script), 0o755)
        fixture = self.make(CLAMP_FILES, {'pkg/mod.py': CLAMP})
        run = self.run_tool(fixture, '--workers', '3', env={
            'PATH': str(failing) + os.pathsep + os.environ['PATH'], 'MC_REAL_GIT': shutil.which('git')})
        self.assert_one_error(run)
        self.assertEqual(sorted(path.name for path in self.scratch.iterdir()), [])

    def test_prepare_failure_stops_every_child(self):
        """A prepare task that raises ends the run at once: the error, no live child and no worker area."""
        pids = self.work / 'pids.txt'
        self.settle(pids)
        hang = (header(3) + 'import os\nimport subprocess\nimport time\n\nfrom pkg.mod import clamp\n\n'
                "sleeper = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'])\n"
                "with open(os.environ['MC_PIDS'], 'a') as handle:\n    handle.write('%d\\n%d\\n' % (os.getpid(), sleeper.pid))\n"
                "time.sleep(float(os.environ.get('MC_HANG', '300')))\n\n\n"
                'class Cases(unittest.TestCase):\n    def test_in_range(self):\n        self.assertEqual(clamp(5, 0, 10), (5, False))\n')
        drop = unit('import os\nimport shutil\n\nfrom pkg.mod import clamp\n\nshutil.rmtree(os.environ["TMPDIR"])\n', (
            '    def test_in_range(self):\n        self.assertEqual(clamp(5, 0, 10), (5, False))\n'))
        files = dict(CLAMP_FILES)
        files.pop('eval/tests/unit/test_clamp.py')
        files.update({UNIT_DIR + 'test_a_hang.py': hang, UNIT_DIR + 'test_b_drop.py': drop,
                      UNIT_DIR + 'test_c_any.py': CLAMP_WEAK})
        fixture = self.make(files, {'pkg/mod.py': CLAMP})
        process = self.launch(fixture, '--workers', '2', '--timeout', '300', env={'MC_PIDS': str(pids), 'MC_HANG': '120'})
        code, out, err = self.finish(process, 30)
        self.assertEqual((code, out), (2, ''))
        self.assertEqual(len(err.splitlines()), 1, err)
        self.assertTrue(err.startswith('error: '), err)
        self.assert_gone(pids)
        self.assertEqual(sorted(path.name for path in self.scratch.iterdir()), [])


def logged_clamp(strong=False, sleep=None):
    body = (CLAMP_STRONG if strong else CLAMP_WEAK).split('class Cases(unittest.TestCase):\n', 1)[1]
    imports = 'import time\n\nfrom pkg.mod import clamp\n' + note_lines('pkg/mod.py', CLAMP)
    if sleep:
        imports += 'time.sleep(%s)\n' % sleep
    return unit(imports, body)


def clamp_fixture(case, strong=False, sleep=None):
    files = dict(CLAMP_FILES, **{'pkg/note.txt': 'note\n', UNIT_DIR + 'test_clamp.py': logged_clamp(strong, sleep)})
    return case.make(files, {'pkg/mod.py': CLAMP})


class Journal(FastCase):
    def test_a_second_run_reuses_every_result(self):
        """The same tree, tool and limits give the journaled results back without running a mutant."""
        fixture = clamp_fixture(self)
        journal = self.work / 'journal.jsonl'
        first = self.run_tool(fixture, '--journal', journal, env={'MC_LOG': str(self.work / 'one.log')})
        self.assertEqual(first.err, '')
        second = self.run_tool(fixture, '--journal', journal, env={'MC_LOG': str(self.work / 'two.log')})
        self.assertEqual(first.report.prefixed('journal'), ['journal reused=0 ignored=0'])
        self.assertEqual(second.report.prefixed('journal reused'), ['journal reused=10 ignored=0'])
        self.assertEqual(second.report.prefixed('journal-reused'),
                         ['journal-reused ' + name for name in sorted(first.report.mutants)])
        self.assertEqual(second.report.mutants, first.report.mutants)
        self.assertEqual(self.lines_of(self.work / 'two.log'), ['clean', 'clean'], 'only the screens ran')
        self.assertEqual(len(self.journal_records(journal)), 10)
        self.assertEqual(second.code, first.code)

    def test_a_changed_tree_invalidates_the_journal(self):
        """A tracked file elsewhere changes the key, so nothing is reused and every line is counted."""
        fixture = clamp_fixture(self)
        journal = self.work / 'journal.jsonl'
        self.run_tool(fixture, '--journal', journal, env={'MC_LOG': str(self.work / 'one.log')})
        self.restage(fixture, {'pkg/note.txt': 'changed\n'})
        second = self.run_tool(fixture, '--journal', journal, env={'MC_LOG': str(self.work / 'two.log')})
        self.assertEqual(second.report.prefixed('journal reused'), ['journal reused=0 ignored=10'])

    def test_timeouts_are_never_stored(self):
        """A mutant that times out is absent from the journal and times out again."""
        pids = self.work / 'pids.txt'
        self.settle(pids)
        fixture = self.make(LOOP_FILES, {'pkg/loop.py': LOOP})
        journal = self.work / 'journal.jsonl'
        first = self.run_tool(fixture, '--timeout', '3', '--journal', journal, env={'MC_PIDS': str(pids)})
        self.assertEqual(first.err, '')
        self.assertEqual(first.report.mutants[LOOP_HANG]['status'], 'timeout')
        self.assertEqual(sorted(item['mutant'] for item in self.journal_records(journal)),
                         sorted(set(LOOP_IDS) - {LOOP_HANG}))
        second = self.run_tool(fixture, '--timeout', '3', '--journal', journal, env={'MC_PIDS': str(pids)})
        self.assertEqual(second.report.prefixed('journal reused'), ['journal reused=5 ignored=0'])
        self.assertEqual(second.report.mutants[LOOP_HANG]['status'], 'timeout')
        self.assertEqual((second.report.lines[-1], second.code), ('result: incomplete (timeout)', 3))
        self.assert_gone(pids)

    def test_option_paths_are_checked_before_any_copy(self):
        """A file inside the repository or in a missing directory is refused with its own line."""
        fixture = self.make(CLAMP_FILES, {'pkg/mod.py': CLAMP})
        environment, log = self.git_log()
        inside = fixture.root / 'out.jsonl'
        missing = self.work / 'absent' / 'out.jsonl'
        for option in ('--journal', '--timing'):
            for target, expected in ((inside, 'error: %s resolves inside the repository\n' % option), (missing, None)):
                with self.subTest(option=option, target=target.name):
                    run = self.run_tool(fixture, option, target, env=environment)
                    self.assertEqual((run.code, run.out), (2, ''))
                    if expected is not None:
                        self.assertEqual(run.err, expected)
                    else:
                        self.assertEqual(run.err, 'error: cannot open %s: No such file or directory\n' % option)
                    self.assertFalse(inside.exists() or missing.exists())
        self.assertEqual([call for call in self.git_calls(log) if call and 'init' in call], [], 'a copy was started')

    def test_bad_lines_are_ignored_and_counted(self):
        """Lines that fail any check give no reuse and are counted; the last valid line of a mutant wins."""
        fixture = clamp_fixture(self)
        journal = self.work / 'journal.jsonl'
        first = self.run_tool(fixture, '--journal', journal, env={'MC_LOG': str(self.work / 'one.log')})
        self.assertEqual(first.err, '')
        saved = [json.loads(item) for item in self.lines_of(journal)]
        killed = next(item for item in saved if item['status'] == 'killed')
        survivor = next(item for item in saved if item['status'] == 'survived')
        module = UNIT_DIR + 'test_clamp.py::test_in_range'
        wrong = [dict(killed, run='0' * 64), dict(killed, schema='other/1'), dict(killed, digest='f' * 12),
                 dict(killed, start=killed['start'] + 1), dict(killed, end=killed['end'] + 1),
                 dict(killed, replacement='0' * 64), dict(killed, mutant='pkg/mod.py::clamp::compare::99'),
                 dict(killed, status='timeout'), dict(killed, stage=None), dict(killed, by=''),
                 dict(survivor, stage=1), dict(survivor, by='x'), dict(killed, stage=True), dict(killed, by=3),
                 [killed], 'text']
        crafted = [json.dumps(item) for item in wrong] + ['not json', json.dumps(killed)[:20], '', '   ']
        crafted += [json.dumps(dict(killed, status='survived', stage=None, by=None)), json.dumps(killed),
                    json.dumps(survivor), json.dumps(dict(survivor, status='killed', stage=1, by=module))]
        broken = self.work / 'broken.jsonl'
        broken.write_text('\n'.join(crafted))
        second = self.run_tool(fixture, '--journal', broken, env={'MC_LOG': str(self.work / 'two.log')})
        self.assertEqual(second.report.prefixed('journal reused'), ['journal reused=2 ignored=18'])
        self.assertEqual(second.report.prefixed('journal-reused'),
                         ['journal-reused ' + name for name in sorted([killed['mutant'], survivor['mutant']])])
        self.assertEqual(second.report.mutants[killed['mutant']], first.report.mutants[killed['mutant']])
        later = second.report.mutants[survivor['mutant']]
        self.assertEqual((later['status'], later['by']), ('killed', module))
        third = self.run_tool(fixture, '--journal', broken, env={'MC_LOG': str(self.work / 'three.log')})
        self.assertEqual(third.report.prefixed('journal reused'), ['journal reused=10 ignored=18'])

    def test_an_interrupted_run_resumes(self):
        """A terminated run leaves its finished results; the next run reuses them and ends as a fresh run would."""
        fixture = clamp_fixture(self, sleep='0.5')
        journal = self.work / 'journal.jsonl'
        process = self.launch(fixture, '--journal', journal, env={'MC_LOG': str(self.work / 'one.log')})
        self.assertTrue(self.until(lambda: len(self.journal_records(journal)) >= 2, 120, process))
        process.send_signal(signal.SIGTERM)
        self.assertEqual(self.finish(process, 30)[0], 143)
        kept = len(self.journal_records(journal))
        resumed = self.run_tool(fixture, '--journal', journal, env={'MC_LOG': str(self.work / 'two.log')})
        fresh = self.run_tool(fixture, env={'MC_LOG': str(self.work / 'three.log')})
        reused = int(re.search(r'reused=(\d+)', resumed.report.prefixed('journal reused')[0]).group(1))
        self.assertTrue(2 <= reused <= kept, (reused, kept))
        self.assertEqual(resumed.report.mutants, fresh.report.mutants)
        self.assertEqual(resumed.code, fresh.code)

    def test_a_kill_needs_this_runs_screens(self):
        """A journaled kill is not reused when its module fails the unmutated copy in this run."""
        module = unit('import os\n\nfrom pkg.inc import inc', (
            '    def test_inc(self):\n        self.assertFalse(os.environ.get("MC_FAIL"))\n'
            '        self.assertEqual(inc(1), 2)\n'))
        fixture = self.make({'pkg/__init__.py': '', 'pkg/inc.py': INC_BASE, UNIT_DIR + 'test_inc.py': module},
                            {'pkg/inc.py': INC})
        journal = self.work / 'journal.jsonl'
        first = self.run_tool(fixture, '--journal', journal)
        self.assertEqual(first.err, '')
        self.assertEqual(set(first.report.statuses().values()), {'killed'})
        second = self.run_tool(fixture, '--journal', journal, env={'MC_FAIL': '1'})
        self.assertEqual(second.report.prefixed('journal reused'), ['journal reused=0 ignored=0'])
        self.assertEqual(second.report.prefixed('baseline-excluded'), ['baseline-excluded ' + UNIT_DIR + 'test_inc.py'])
        self.assertEqual(set(second.report.statuses().values()), {'survived'})
        self.assertEqual(second.code, 1)

    def test_the_key_covers_the_tool_and_its_helper(self):
        """A changed tool source or a changed helper source gives another key."""
        fixture = clamp_fixture(self)
        for name in ('mutation_check.py', 'changed_functions.py'):
            with self.subTest(name=name):
                journal = self.work / ('journal-' + name)
                self.run_tool(fixture, '--journal', journal, env={'MC_LOG': str(self.work / 'one.log')})
                copy = self.work / ('copy-' + name)
                copy.mkdir()
                for item in ('mutation_check.py', 'changed_functions.py'):
                    shutil.copyfile(str(ROOT / 'maintaining' / item), str(copy / item))
                with open(str(copy / name), 'a') as handle:
                    handle.write('# a trailing note\n')
                run = self.run_other(copy / 'mutation_check.py', fixture, '--journal', journal,
                                     env={'MC_LOG': str(self.work / 'two.log')})
                self.assertEqual(run.report.prefixed('journal reused'), ['journal reused=0 ignored=10'])

    def test_the_key_covers_the_base_and_the_limits(self):
        """Another base commit with the same files, another per-run limit or another stage-two limit gives another key."""
        fixture = clamp_fixture(self)
        journal = self.work / 'journal.jsonl'
        environment = {'MC_LOG': str(self.work / 'one.log')}
        self.run_tool(fixture, '--journal', journal, env=environment)
        again = self.run_tool(fixture, '--journal', journal, env=environment)
        self.assertEqual(again.report.prefixed('journal reused'), ['journal reused=10 ignored=0'])
        other = git(fixture.root, 'commit-tree', 'HEAD^{tree}', '-m', 'same files').strip()
        moved = self.run_tool(Fixture(fixture.root, other), '--journal', journal, env=environment)
        self.assertEqual(sorted(moved.report.mutants), sorted(again.report.mutants))
        slower = self.run_tool(fixture, '--timeout', '121', '--journal', journal, env=environment)
        longer = self.run_tool(fixture, '--stage2-timeout', '1801', '--journal', journal, env=environment)
        for run in (moved, slower, longer):
            self.assertTrue(run.report.prefixed('journal reused')[0].startswith('journal reused=0 '), run.out)

    def test_an_empty_journal_changes_only_its_own_lines(self):
        """The report with a journal equals the report without one, apart from the journal lines."""
        fixture = clamp_fixture(self)
        plain = self.run_tool(fixture, env={'MC_LOG': str(self.work / 'one.log')})
        journaled = self.run_tool(fixture, '--journal', self.work / 'empty.jsonl', env={'MC_LOG': str(self.work / 'two.log')})
        self.assertEqual(self.plain(journaled), plain.report.lines)
        self.assertEqual(journaled.report.prefixed('journal'), ['journal reused=0 ignored=0'])
        self.assertEqual(journaled.code, plain.code)

    def test_a_resumed_run_is_complete_and_lists_what_it_reused(self):
        """Resuming after an interruption ends complete, with every reused result listed."""
        fixture = clamp_fixture(self, strong=True, sleep='0.5')
        journal = self.work / 'journal.jsonl'
        process = self.launch(fixture, '--journal', journal, env={'MC_LOG': str(self.work / 'one.log')})
        self.assertTrue(self.until(lambda: len(self.journal_records(journal)) >= 2, 120, process))
        process.send_signal(signal.SIGTERM)
        self.assertEqual(self.finish(process, 30)[0], 143)
        ids = sorted({item['mutant'] for item in self.journal_records(journal)})
        resumed = self.run_tool(fixture, '--journal', journal, env={'MC_LOG': str(self.work / 'two.log')})
        self.assertEqual(resumed.report.prefixed('journal-reused'), ['journal-reused ' + name for name in ids])
        self.assertEqual(resumed.report.prefixed('journal reused'), ['journal reused=%d ignored=0' % len(ids)])
        self.assertEqual((resumed.report.lines[-1], resumed.code), ('result: complete', 0))

    def test_a_reused_stage_two_kill_skips_the_runner(self):
        """A journaled stage-two kill whose family is still trusted comes back without a family run."""
        fixture = self.make(stage_two_files(STAGE_TWO_KILLS, pinned=False, stub=STUB_SWITCH), {'pkg/flip.py': FLIP})
        journal = self.work / 'journal.jsonl'
        first = self.run_tool(fixture, '--journal', journal, env={'MC_STUB_LOG': str(self.work / 'one.log')})
        self.assertEqual(first.err, '')
        second = self.run_tool(fixture, '--journal', journal, env={'MC_STUB_LOG': str(self.work / 'two.log')})
        self.assertEqual(second.report.mutants, first.report.mutants)
        self.assertIn('journal-reused ' + FLIP_ID, second.report.lines)
        self.assertEqual(len(self.lines_of(self.work / 'one.log')), 3)
        self.assertEqual(len(self.lines_of(self.work / 'two.log')), 2, 'the baseline and the neutral mutant only')

    def test_a_reused_unit_kill_comes_back_with_its_module(self):
        """A journaled kill by a stage-two module is reused while that module passes both screens."""
        fixture = self.make(stage_two_files(STAGE_TWO_KILLS, pinned=False, stub=STUB_SWITCH), {'pkg/flip.py': FLIP})
        journal = self.work / 'journal.jsonl'
        changed = {'MC_NEUTRAL_FAIL': 'eval/stage2'}
        first = self.run_tool(fixture, '--journal', journal, env=changed)
        self.assertEqual(first.err, '')
        self.assertTrue(first.report.mutants[FLIP_ID]['by'].startswith('eval/stage2/test_stage2.py::'))
        second = self.run_tool(fixture, '--journal', journal, env=changed)
        self.assertEqual(second.report.mutants, first.report.mutants)
        self.assertIn('journal-reused ' + FLIP_ID, second.report.lines)

    def test_a_survivor_is_judged_again_when_modules_decide(self):
        """With no trusted family a journaled survivor is not reused, because a module may now decide."""
        fixture = self.make(stage_two_files(STAGE_TWO_QUIET, pinned=False, stub=STUB_SWITCH), {'pkg/flip.py': FLIP})
        journal = self.work / 'journal.jsonl'
        changed = {'MC_NEUTRAL_FAIL': 'eval/stage2'}
        first = self.run_tool(fixture, '--journal', journal, env=changed)
        self.assertEqual(first.err, '')
        self.assertEqual(first.report.mutants[FLIP_ID]['status'], 'survived')
        second = self.run_tool(fixture, '--journal', journal, env=changed)
        self.assertEqual(second.report.mutants, first.report.mutants)
        self.assertNotIn('journal-reused ' + FLIP_ID, second.report.lines)
        self.assertIn('journal-reused pkg/flip.py::flip::return-none::1', second.report.lines)

    def test_a_kill_by_the_whole_run_is_reused(self):
        """A kill that names no family comes back while the runner passes its screens."""
        key = 'pkg/mod.py::flip::negate::1'
        fixture = self.make({'eval/run_suites.py': STUB_MODES, 'pkg/mod.py': BOX_BASE}, {'pkg/mod.py': BOX})
        journal = self.work / 'journal.jsonl'
        first = self.run_tool(fixture, '--journal', journal, env={'MC_STUB_MODE': 'bare'})
        self.assertEqual(first.err, '')
        self.assertEqual(first.report.mutants[key]['by'], 'run_suites')
        second = self.run_tool(fixture, '--journal', journal, env={'MC_STUB_MODE': 'bare'})
        self.assertEqual(second.report.mutants, first.report.mutants)
        self.assertIn('journal-reused ' + key, second.report.lines)

    def test_journal_lines_come_before_the_summary_of_an_empty_run(self):
        """With no mutant the journal line still precedes the stale justifications and the summary."""
        files = {'pkg/__init__.py': '', 'pkg/mod.py': 'def f(x):\n    return x + 1\n'}
        fixture = self.make(files, {'pkg/mod.py': '# a note\ndef f(x):\n    return x + 1\n'})
        stale = [{'mutant': 'pkg/mod.py::f::arith::9', 'digest': digest12(files['pkg/mod.py']),
                  'reason': 'no such mutant'}]
        run = self.run_tool(fixture, '--journal', self.work / 'journal.jsonl',
                            '--justifications', self.justification_file(stale))
        self.assertEqual(run.report.lines[-4:], [
            'journal reused=0 ignored=0', 'stale-justification pkg/mod.py::f::arith::9',
            'summary mutants=0 killed=0 survived=0 justified=0 timeout=0 error=0', 'result: complete'])

    def test_a_reused_survivor_still_sets_up_stage_two(self):
        """A journaled survivor reaches the same stage-two lines and the same incomplete verdict as a fresh run."""
        fixture = self.make(stage_two_files(STAGE_TWO_QUIET, pinned=False, stub=STUB_SWITCH), {'pkg/flip.py': FLIP})
        entry = {'mutant': FLIP_ID, 'digest': digest12(FLIP), 'reason': 'the flip is not observable here'}
        excuse = self.justification_file([entry])
        journal = self.work / 'journal.jsonl'
        first = self.run_tool(fixture, '--journal', journal, '--justifications', excuse)
        self.assertEqual(first.err, '')
        self.assertEqual((first.report.lines[-1], first.code), ('result: complete', 0))
        broken = {'MC_RUNNER_EXIT': '3'}
        resumed = self.run_tool(fixture, '--journal', journal, '--justifications', excuse, env=broken)
        fresh = self.run_tool(fixture, '--justifications', excuse, env=broken)
        self.assertEqual(self.plain(resumed), fresh.report.lines)
        self.assertEqual((resumed.report.lines[-1], resumed.code), ('result: incomplete (stage2-unavailable)', 3))
        self.assertIn(FLIP_ID, ' '.join(resumed.report.prefixed('journal-reused')), 'the survivor was not reused')

    def test_a_reused_stage_two_kill_needs_its_family(self):
        """A journaled stage-two kill is evaluated again when its family fails its screen in this run."""
        fixture = self.make(stage_two_files(STAGE_TWO_KILLS, pinned=False, stub=STUB_SWITCH), {'pkg/flip.py': FLIP})
        journal = self.work / 'journal.jsonl'
        first = self.run_tool(fixture, '--journal', journal)
        self.assertEqual(first.err, '')
        self.assertEqual(first.report.mutants[FLIP_ID]['by'], 'eval/stage2')
        changed = {'MC_NEUTRAL_FAIL': 'eval/stage2'}
        resumed = self.run_tool(fixture, '--journal', journal, env=changed)
        fresh = self.run_tool(fixture, env=changed)
        self.assertEqual(self.plain(resumed), fresh.report.lines)
        self.assertNotIn('journal-reused ' + FLIP_ID, resumed.report.lines)
        self.assertTrue(resumed.report.mutants[FLIP_ID]['by'].startswith('eval/stage2/test_stage2.py'))
        self.assertEqual(resumed.report.lines[-1], fresh.report.lines[-1])


class Checkout(FastCase):
    def toucher(self, body, name='inc'):
        module = (header(3) + 'import os\nimport subprocess\nimport time\n\nfrom pkg.%s import %s\n\n' % (name, name)
                  + "FLAG = os.environ.get('MC_FLAG')\nREAL = os.environ['MC_REAL']\n"
                  + "if FLAG is None or not os.path.exists(FLAG):\n    if FLAG:\n        open(FLAG, 'w').close()\n"
                  + body + '\n\nclass Cases(unittest.TestCase):\n    def test_inc(self):\n'
                  + '        self.assertEqual(inc(1), 2)\n')
        return self.make({'pkg/__init__.py': '', 'pkg/inc.py': INC_BASE, 'pkg/note.txt': 'note\n',
                          UNIT_DIR + 'test_inc.py': module}, {'pkg/inc.py': INC})

    def environment(self, fixture):
        return {'MC_REAL': str(fixture.root), 'MC_FLAG': str(self.work / 'flag')}

    def test_a_stat_refresh_is_not_a_change(self):
        """A refreshed index with the same entries is reported and the run goes on."""
        body = ("    when = time.time() + 60\n    os.utime(os.path.join(REAL, 'pkg/note.txt'), (when, when))\n"
                "    subprocess.run(['git', '-C', REAL, 'update-index', '--refresh'], check=True)\n")
        fixture = self.toucher(body)
        run = self.run_tool(fixture, check=False, env=self.environment(fixture))
        self.assertEqual((run.code, run.err), (0, ''))
        self.assertEqual(run.report.lines[-1], 'result: complete')
        self.assertEqual(run.report.prefixed('index-refreshed'), ['index-refreshed'])
        self.assertEqual(set(run.report.statuses().values()), {'killed'})

    def test_staged_content_is_a_change(self):
        """Staging other bytes while the worktree file is restored is still a change."""
        body = ("    note = os.path.join(REAL, 'pkg/note.txt')\n    original = open(note).read()\n"
                "    open(note, 'w').write(original + 'more\\n')\n"
                "    subprocess.run(['git', '-C', REAL, 'add', 'pkg/note.txt'], check=True)\n"
                "    open(note, 'w').write(original)\n")
        fixture = self.toucher(body)
        run = self.run_tool(fixture, check=False, env=self.environment(fixture))
        self.assertEqual((run.code, run.out, run.err), (2, '', 'error: the checkout changed during the run\n'))

    def test_a_skip_worktree_tag_is_a_change(self):
        """A tag on an index entry changes nothing else, and still counts."""
        body = "    subprocess.run(['git', '-C', REAL, 'update-index', '--skip-worktree', 'pkg/note.txt'], check=True)\n"
        fixture = self.toucher(body)
        run = self.run_tool(fixture, check=False, env=self.environment(fixture))
        self.assertEqual((run.code, run.out, run.err), (2, '', 'error: the checkout changed during the run\n'))

    def test_a_change_during_the_screens_stops_before_any_mutant(self):
        """The first check runs after the screens, so no mutant starts once the checkout moved."""
        log = self.work / 'runs.log'
        module = unit('import os\n\nfrom pkg.mod import clamp\n' + note_lines('pkg/mod.py', CLAMP) + (
            "with open(os.path.join(os.environ['MC_REAL'], 'pkg/note.txt'), 'a') as handle:\n    handle.write('changed\\n')\n"),
            CLAMP_STRONG.split('class Cases(unittest.TestCase):\n', 1)[1])
        files = dict(CLAMP_FILES, **{'pkg/note.txt': 'note\n', UNIT_DIR + 'test_clamp.py': module})
        fixture = self.make(files, {'pkg/mod.py': CLAMP})
        run = self.run_tool(fixture, check=False, env={'MC_REAL': str(fixture.root), 'MC_LOG': str(log)})
        self.assertEqual((run.code, run.out, run.err), (2, '', 'error: the checkout changed during the run\n'))
        self.assertEqual(self.lines_of(log), ['clean', 'clean'], 'a mutant ran after the change')

    def test_the_check_repeats_during_a_long_run(self):
        """A change made by the first mutant run is found by the periodic check, not at the end."""
        log = self.work / 'runs.log'
        body = unit('import os\n\nfrom pkg.many import many\n' + note_lines('pkg/many.py', MANY) + (
            "FLAG = os.environ['MC_FLAG']\nif not os.path.exists(FLAG) and 'mutated' in open(os.environ['MC_LOG']).read():\n"
            "    open(FLAG, 'w').close()\n"
            "    with open(os.path.join(os.environ['MC_REAL'], 'pkg/note.txt'), 'a') as handle:\n        handle.write('changed\\n')\n"),
            '    def test_total(self):\n        self.assertEqual(many(0), 120)\n')
        files = {'pkg/__init__.py': '', 'pkg/many.py': MANY_BASE, 'pkg/note.txt': 'note\n', UNIT_DIR + 'test_many.py': body}
        fixture = self.make(files, {'pkg/many.py': MANY})
        run = self.run_tool(fixture, check=False, env={'MC_REAL': str(fixture.root), 'MC_LOG': str(log),
                                                       'MC_FLAG': str(self.work / 'flag')})
        self.assertEqual((run.code, run.out, run.err), (2, '', 'error: the checkout changed during the run\n'))
        self.assertEqual(self.lines_of(log).count('mutated'), 25)


class Cleanup(FastCase):
    def hanging(self, *extra, count=2):
        pids = self.work / 'pids.txt'
        self.settle(pids)
        fixture = self.make(HANG_FILES, {'pkg/hang.py': HANG})
        process = self.launch(fixture, '--timeout', '300', *extra, env={'MC_PIDS': str(pids), 'MC_HANG': '120'})
        self.assertTrue(self.until(lambda: len(recorded(pids)) >= count, 60, process), 'the hang never started')
        return fixture, process, pids

    def test_killing_the_tool_ends_its_children(self):
        """SIGKILL gives the tool no chance to clean up, and its children still end."""
        _, process, pids = self.hanging()
        os.killpg(process.pid, signal.SIGKILL)
        process.wait()
        self.assert_gone(pids)

    def stop_with(self, number, name, *extra, count=2):
        fixture, process, pids = self.hanging(*extra, count=count)
        before = snapshot(fixture.root)
        process.send_signal(number)
        code, out, err = self.finish(process, 30)
        self.assertEqual((code, out, err), (128 + number, '', 'error: interrupted by %s\n' % name))
        self.assert_gone(pids)
        self.assertEqual(sorted(path.name for path in self.scratch.iterdir()), [])
        self.assertEqual(snapshot(fixture.root), before)

    def test_sigterm_ends_the_run_cleanly(self):
        """SIGTERM prints one line, exits 143 and leaves no child, no worker area and no change."""
        self.stop_with(signal.SIGTERM, 'SIGTERM')

    def test_sigint_ends_the_run_cleanly(self):
        """SIGINT prints one line and exits 130."""
        self.stop_with(signal.SIGINT, 'SIGINT')

    def test_two_workers_end_together(self):
        """Every child of every worker ends."""
        self.stop_with(signal.SIGTERM, 'SIGTERM', '--workers', '2', count=4)

    def test_a_worker_error_ends_the_other_workers(self):
        """An exception in one worker stops the whole run: one error line and no live child or area."""
        pids = self.work / 'pids.txt'
        self.settle(pids)
        files = dict(HANG_FILES, **{'eval/tests/unit/test_hang.py': EDGE_TEST})
        fixture = self.make(files, {'pkg/hang.py': HANG})
        process = self.launch(fixture, '--workers', '2', '--timeout', '300', env={'MC_PIDS': str(pids), 'MC_HANG': '120'})
        code, out, err = self.finish(process, 30)
        self.assertEqual((code, out), (2, ''))
        self.assertEqual(len(err.splitlines()), 1, err)
        self.assertTrue(err.startswith('error: '), err)
        self.assert_gone(pids)
        self.assertEqual(sorted(path.name for path in self.scratch.iterdir()), [])


class Timing(FastCase):
    def test_the_timing_log_leaves_the_report_alone(self):
        """The log holds one line per child, per mutant and per phase, and stdout does not change."""
        fixture = clamp_fixture(self)
        plain = self.run_tool(fixture, env={'MC_LOG': str(self.work / 'one.log')})
        timing = self.work / 'timing.jsonl'
        timed = self.run_tool(fixture, '--timing', timing, env={'MC_LOG': str(self.work / 'two.log')})
        self.assertEqual(timed.out, plain.out)
        records = [json.loads(item) for item in self.lines_of(timing)]
        kinds = [item['kind'] for item in records]
        self.assertEqual(kinds.count('mutant'), len(plain.report.mutants))
        stage_one = [item for item in records if item['kind'] == 'child' and item['phase'] == 'stage1']
        self.assertEqual(len(stage_one), self.lines_of(self.work / 'two.log').count('mutated'))
        self.assertEqual([item['phase'] for item in records if item['kind'] == 'phase'],
                         ['build', 'prepare', 'mutants', 'total'])
        for item in records:
            self.assertIsInstance(item['seconds'], float)
            self.assertGreaterEqual(item['seconds'], 0)
            self.assertEqual(item['seconds'], round(item['seconds'], 3))
        total = next(item['seconds'] for item in records if item['kind'] == 'phase' and item['phase'] == 'total')
        self.assertTrue(all(item['seconds'] <= total for item in records), 'a duration exceeds the whole run')
        screens = [(item['phase'], item['target'], item['path'], item['mutant'], item['result'], item['worker'])
                   for item in records if item['kind'] == 'child' and item['phase'].startswith('prepare')]
        test = UNIT_DIR + 'test_clamp.py'
        self.assertEqual(screens, [('prepare-baseline', test, None, None, 'pass', 1),
                                   ('prepare-neutral', test, 'pkg/mod.py', None, 'pass', 1)])
        self.assertEqual(sorted(item['mutant'] for item in stage_one), sorted(plain.report.mutants))
        done = {item['mutant']: item for item in records if item['kind'] == 'mutant'}
        for item in stage_one:
            killed = plain.report.mutants[item['mutant']]['status'] == 'killed'
            self.assertEqual((item['target'], item['path'], item['worker'], item['result']),
                             (test, 'pkg/mod.py', 1, 'fail' if killed else 'pass'))
        for name, shown in plain.report.mutants.items():
            stage = int(shown['stage']) if shown['stage'] else None
            self.assertEqual((done[name]['status'], done[name]['stage'], done[name]['reused'], done[name]['worker']),
                             (shown['status'], stage, False, 1))

    def test_stage_two_children_are_timed_by_phase(self):
        """Baseline, family, runner and module children carry the phase, target, path and mutant they ran for."""
        timing = self.work / 'timing.jsonl'
        fixture = self.make(stage_two_files(STAGE_TWO_KILLS), {'pkg/flip.py': FLIP})
        self.run_tool(fixture, '--timing', timing)
        shown = [(item['phase'], item['target'], item['path'], item['mutant'], item['result'])
                 for item in map(json.loads, self.lines_of(timing)) if item['kind'] == 'child'
                 and item['phase'].startswith('stage2')]
        self.assertEqual(shown, [('stage2-baseline', 'run_suites', 'pkg/flip.py', None, 'pass'),
                                 ('stage2-neutral', 'run_suites', 'pkg/flip.py', None, 'failed'),
                                 ('stage2-family', 'eval/stage2', 'pkg/flip.py', FLIP_ID, 'fail'),
                                 ('stage2', 'run_suites', 'pkg/flip.py', FLIP_ID, 'failed')])
        modules = self.work / 'modules.jsonl'
        again = self.make(stage_two_files(STAGE_TWO_KILLS, pinned=False, stub=STUB_SWITCH), {'pkg/flip.py': FLIP})
        self.run_tool(again, '--timing', modules, env={'MC_NEUTRAL_FAIL': 'eval/stage2'})
        shown = [(item['phase'], item['target'], item['path'], item['mutant'], item['result'])
                 for item in map(json.loads, self.lines_of(modules)) if item['kind'] == 'child'
                 and item['phase'].startswith('unit')]
        module = 'eval/stage2/test_stage2.py'
        self.assertEqual(shown, [('unit-baseline', module, 'pkg/flip.py', None, 'pass'),
                                 ('unit-neutral', module, 'pkg/flip.py', None, 'pass'),
                                 ('unit', module, 'pkg/flip.py', FLIP_ID, 'fail')])


class FailFast(FastCase):
    def module(self, first, tail=''):
        text = ('import os\nimport time\n\nfrom pkg.go import go\n\n\ndef mutated():\n'
                "    return not (ROOT / 'pkg/go.py').read_text().startswith(%r)\n" % GO)
        body = first + ('\n    def test_b_logs(self):\n        with open(os.environ["MC_LOG"], "a") as handle:\n'
                        '            handle.write("b %s\\n" % ("mutated" if mutated() else "clean"))\n' + tail)
        return unit(text, body)

    def fixture(self, first, tail=''):
        files = {'pkg/__init__.py': '', 'pkg/go.py': GO_BASE, UNIT_DIR + 'test_ff.py': self.module(first, tail)}
        return self.make(files, {'pkg/go.py': GO})

    def test_a_failing_test_ends_the_module_run(self):
        """The killing test is named, and the tests after it do not run under the mutant."""
        log = self.work / 'runs.log'
        fixture = self.fixture('    def test_a_value(self):\n        self.assertEqual(go(3), 3)\n')
        run = self.run_tool(fixture, env={'MC_LOG': str(log)})
        item = run.report.mutants['pkg/go.py::go::return-none::1']
        self.assertEqual((item['status'], item['by']), ('killed', UNIT_DIR + 'test_ff.py::test_a_value'))
        self.assertEqual(self.lines_of(log), ['b clean', 'b clean'], 'a later test ran under the mutant')
        self.assertEqual(run.code, 0)

    def test_a_survivor_runs_every_test(self):
        """A mutant that no test catches still runs all the tests of the module."""
        log = self.work / 'runs.log'
        fixture = self.fixture('    def test_a_call(self):\n        go(3)\n')
        run = self.run_tool(fixture, env={'MC_LOG': str(log)})
        self.assertEqual(run.report.mutants['pkg/go.py::go::return-none::1']['status'], 'survived')
        self.assertIn('b mutated', self.lines_of(log))
        self.assertEqual(run.code, 1)

    def test_a_hang_after_the_failure_is_not_a_timeout(self):
        """The kill rests on the failing test, observed before the later test would have hung."""
        pids = self.work / 'pids.txt'
        self.settle(pids)
        hang = ('        if mutated():\n            with open(os.environ["MC_PIDS"], "a") as handle:\n'
                '                handle.write("%d\\n" % os.getpid())\n'
                '            time.sleep(float(os.environ.get("MC_HANG", "300")))\n')
        fixture = self.fixture('    def test_a_value(self):\n        self.assertEqual(go(3), 3)\n', hang)
        run = self.run_tool(fixture, '--timeout', '10', env={'MC_LOG': str(self.work / 'runs.log'),
                                                              'MC_PIDS': str(pids), 'MC_HANG': '60'})
        item = run.report.mutants['pkg/go.py::go::return-none::1']
        self.assertEqual((item['status'], item['by']), ('killed', UNIT_DIR + 'test_ff.py::test_a_value'))
        self.assertEqual(run.code, 0)
        self.assert_gone(pids)

    def test_a_module_error_stays_an_error(self):
        """A module that breaks in its set-up under the mutant is never a kill."""
        setup = ('\n\ndef setUpModule():\n    if mutated():\n        raise RuntimeError("broken set-up")\n')
        module = self.module('    def test_a_call(self):\n        go(3)\n').replace('\n\nclass Cases', setup + '\n\nclass Cases')
        files = {'pkg/__init__.py': '', 'pkg/go.py': GO_BASE, UNIT_DIR + 'test_ff.py': module}
        run = self.run_tool(self.make(files, {'pkg/go.py': GO}), env={'MC_LOG': str(self.work / 'runs.log')})
        self.assertEqual(run.report.statuses(), {'pkg/go.py::go::return-none::1': 'error'})
        self.assertEqual((run.report.lines[-1], run.code), ('result: incomplete (error)', 3))


if __name__ == '__main__':
    unittest.main()
