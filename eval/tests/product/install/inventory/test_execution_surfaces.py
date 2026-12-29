"""Execution surfaces: the scripts README table names exactly the shipped scripts that start a child process.

Scripts are read with ``ast`` and never imported. Every planted defect lives in a disposable temporary
copy, never in this repository. Standard library only; no network, container or model call.
"""
from __future__ import annotations

import ast
import functools
import re
import shutil
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
SCRIPTS = ROOT / 'skills/tackle/scripts'
HEADING = '## Execution surfaces'

CALLS = frozenset((
    'subprocess.run', 'subprocess.Popen', 'subprocess.call', 'subprocess.check_call',
    'subprocess.check_output', 'subprocess.getoutput', 'subprocess.getstatusoutput',
    'os.system', 'os.popen', 'os.posix_spawn', 'os.posix_spawnp', 'os.fork', 'os.forkpty',
    'pty.spawn', 'asyncio.create_subprocess_exec', 'asyncio.create_subprocess_shell'))
PREFIXES = ('os.exec', 'os.spawn')
VOCABULARY = frozenset((
    'constant in the script', 'constant template plus validated argument',
    'environment switch between constants', 'pinned file', "caller's specification",
    'shipped template text, bound to the install identity'))
COMPACT = 'constant template plus validated argument; shipped template text, bound to the install identity'
LINT_RUNNER_PHRASE = 'parses `lint.py` with `ast` without running it'


def bindings(tree):
    """Map each imported local name to the dotted name it stands for."""
    names = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                names[alias.asname or alias.name.split('.')[0]] = alias.name if alias.asname else alias.name.split('.')[0]
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            for alias in node.names:
                names[alias.asname or alias.name] = node.module + '.' + alias.name
    return names


def resolve(func, names):
    parts = []
    while isinstance(func, ast.Attribute):
        parts.append(func.attr)
        func = func.value
    if not isinstance(func, ast.Name) or func.id not in names:
        return None
    return '.'.join([names[func.id]] + parts[::-1])


def starts_child(dotted):
    if dotted is None:
        return False
    if dotted in CALLS or dotted == 'multiprocessing' or dotted.startswith('multiprocessing.'):
        return True
    return any(dotted.startswith(prefix) and '.' not in dotted[len(prefix):] for prefix in PREFIXES)


@functools.lru_cache(maxsize=None)
def calls_child(source):
    tree = ast.parse(source)
    names = bindings(tree)
    return any(isinstance(node, ast.Call) and starts_child(resolve(node.func, names)) for node in ast.walk(tree))


def spawners(scripts):
    """Relative paths of the scripts under ``scripts`` whose ast calls start a child process."""
    return {path.relative_to(scripts).as_posix() for path in sorted(scripts.rglob('*.py'))
            if calls_child(path.read_bytes())}


def table(readme):
    """The rows of the section's table as lists of cells; header and separator rows are dropped."""
    parts = readme.split('\n' + HEADING + '\n')
    if len(parts) != 2:
        return None
    lines = [line for line in parts[1].split('\n') if line.startswith('|')]
    return [[cell.strip() for cell in line.strip().strip('|').split('|')] for line in lines[2:]]


def problems(scripts, readme):
    """Every way the README disagrees with the scripts; empty when it agrees."""
    rows = table(readme)
    if rows is None:
        return ['no section']
    found = []
    listed = {}
    for cells in rows:
        match = re.fullmatch(r'\[`([^`]+)`\]\(\./\1\)', cells[0])
        if len(cells) != 5 or not all(cells) or not match:
            found.append('bad row: ' + cells[0])
            continue
        rel = match.group(1)
        listed[rel] = cells
        if not set(cells[2].split('; ')) <= VOCABULARY:
            found.append('bad decision: ' + rel)
        if rel == 'migrate/compact.py' and cells[2] != COMPACT:
            found.append('bad decision: ' + rel)
        if '](#consent)' not in cells[3]:
            found.append('bad consent: ' + rel)
        if rel == 'lint_runner.py' and LINT_RUNNER_PHRASE not in ' '.join(cells):
            found.append('bad phrase: ' + rel)
    actual = spawners(scripts)
    found += ['missing row: ' + rel for rel in sorted(actual - set(listed))]
    found += ['extra row: ' + rel for rel in sorted(set(listed) - actual)]
    lines = readme.split('\n')
    for path in sorted(scripts.rglob('*.py')):
        rel = path.relative_to(scripts).as_posix()
        if sum(line.count('(%s) |' % rel) for line in lines) != 1:
            found.append('manifest count: ' + rel)
        if sum(line.startswith('| [%s](%s) |' % (rel, rel)) for line in lines) != 1:
            found.append('manifest line: ' + rel)
    return found


PLANTS = {
    'subprocess.run': 'import subprocess\nsubprocess.run(["true"])\n',
    'subprocess.Popen': 'import subprocess\nsubprocess.Popen(["true"])\n',
    'subprocess.call': 'import subprocess\nsubprocess.call(["true"])\n',
    'subprocess.check_call': 'import subprocess\nsubprocess.check_call(["true"])\n',
    'subprocess.check_output': 'import subprocess\nsubprocess.check_output(["true"])\n',
    'subprocess.getoutput': 'import subprocess\nsubprocess.getoutput("true")\n',
    'subprocess.getstatusoutput': 'import subprocess\nsubprocess.getstatusoutput("true")\n',
    'os.system': 'import os\nos.system("true")\n',
    'os.popen': 'import os\nos.popen("true")\n',
    'os.posix_spawn': 'import os\nos.posix_spawn("/bin/true", ["true"], {})\n',
    'os.posix_spawnp': 'import os\nos.posix_spawnp("true", ["true"], {})\n',
    'os.fork': 'import os\nos.fork()\n',
    'os.forkpty': 'import os\nos.forkpty()\n',
    'os.execlp': 'import os\nos.execlp("true", "true")\n',
    'os.execve': 'import os\nos.execve("/bin/true", ["true"], {})\n',
    'os.spawnl': 'import os\nos.spawnl(os.P_WAIT, "/bin/true", "true")\n',
    'os.spawnvp': 'import os\nos.spawnvp(os.P_WAIT, "true", ["true"])\n',
    'pty.spawn': 'import pty\npty.spawn(["true"])\n',
    'asyncio.create_subprocess_exec': 'import asyncio\nasyncio.create_subprocess_exec("true")\n',
    'asyncio.create_subprocess_shell': 'import asyncio\nasyncio.create_subprocess_shell("true")\n',
    'multiprocessing.Process': 'import multiprocessing\nmultiprocessing.Process(target=print)\n',
    'from multiprocessing import Pool': 'from multiprocessing import Pool\nPool()\n',
    'from subprocess import run as r': 'from subprocess import run as r\nr(["true"])\n',
    'import subprocess as sp': 'import subprocess as sp\nsp.check_output(["true"])\n',
    'from os import execv': 'from os import execv\nexecv("/bin/true", ["true"])\n',
}
NOT_CALLS = {
    'value only': 'import subprocess\nPIPE = subprocess.PIPE\nTIMEOUT = subprocess.TimeoutExpired\n',
    'comment and string': 'TEXT = "subprocess.run([1])"\n# subprocess.run(["true"])\n',
}
PLANTED = 'planted_unlisted.py'
DECISIONS = {'migrate/compact.py': COMPACT}
STARTS = {'lint_runner.py': 'the capture script; ' + LINT_RUNNER_PHRASE}


class ExecutionSurfaceTests(unittest.TestCase):
    """Case: execution surfaces -- the README table equals the set of scripts that start a child process."""

    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory(prefix='tackle-execution-surfaces-')
        cls.addClassCleanup(tmp.cleanup)
        cls.copy = Path(tmp.name) / 'scripts'
        shutil.copytree(SCRIPTS, cls.copy, ignore=shutil.ignore_patterns('__pycache__'))
        cls.readme = (SCRIPTS / 'README.md').read_text(encoding='utf-8')

    def fixture(self, scripts, listed):
        """A README with a manifest row for every script under ``scripts`` and a valid row for each name in ``listed``."""
        manifest = ''.join('| [%s](%s) | `0` |\n' % (rel, rel)
                           for rel in (path.relative_to(scripts).as_posix() for path in sorted(scripts.rglob('*.py'))))
        rows = ''.join('| [`%s`](./%s) | %s | %s | [Consent](#consent) | none |\n' % (rel, rel, STARTS.get(rel, 'starts it'), DECISIONS.get(rel, 'pinned file'))
                       for rel in sorted(listed))
        head = '| Script | Starts | Decided by | Consent | Confinement |\n|---|---|---|---|---|\n'
        return manifest + '\n## Consent\n\n' + HEADING + '\n\n' + head + rows

    def planted(self, source):
        path = self.copy / PLANTED
        path.write_text(source, encoding='utf-8')
        self.addCleanup(path.unlink, missing_ok=True)
        return self.fixture(self.copy, spawners(SCRIPTS))

    def test_the_shipped_table_matches_the_shipped_scripts(self):
        self.assertEqual(problems(SCRIPTS, self.readme), [])
        self.assertEqual(spawners(SCRIPTS), {'attempts_over_budget.py', 'capture.py', 'closure_check.py', 'codex_run.py', 'evidence_capture.py',
                                             'lint.py', 'lint_runner.py', 'migrate/compact.py', 'path_guard.py',
                                             'prepared_job_example.py', 'roadmap.py'})

    def test_a_row_without_calls_is_named(self):
        text = self.fixture(SCRIPTS, spawners(SCRIPTS) | {'plan_view.py'})
        self.assertEqual(problems(SCRIPTS, text), ['extra row: plan_view.py'])

    def test_every_listed_call_is_found_in_an_unlisted_script(self):
        for label, source in PLANTS.items():
            with self.subTest(label):
                self.assertEqual(problems(self.copy, self.planted(source)), ['missing row: ' + PLANTED])

    def test_a_name_used_only_as_a_value_or_in_text_needs_no_row(self):
        for label, source in NOT_CALLS.items():
            with self.subTest(label):
                self.assertEqual(problems(self.copy, self.planted(source)), [])

    def good(self):
        return self.fixture(SCRIPTS, spawners(SCRIPTS))

    def test_the_fixture_table_is_accepted(self):
        self.assertEqual(problems(SCRIPTS, self.good()), [])

    def test_a_row_with_a_missing_cell_is_named(self):
        text = self.good().replace('| [Consent](#consent) |', '| |', 1)
        self.assertEqual(problems(SCRIPTS, text), ['bad row: [`attempts_over_budget.py`](./attempts_over_budget.py)',
                                                   'missing row: attempts_over_budget.py'])

    def test_a_decision_outside_the_vocabulary_is_named(self):
        text = self.good().replace('| pinned file |', '| made up |', 1)
        self.assertEqual(problems(SCRIPTS, text), ['bad decision: attempts_over_budget.py'])

    def test_the_compact_decision_is_exact(self):
        text = self.good().replace(COMPACT, 'pinned file', 1)
        self.assertEqual(problems(SCRIPTS, text), ['bad decision: migrate/compact.py'])

    def test_a_row_without_the_consent_link_is_named(self):
        text = self.good().replace('[Consent](#consent)', 'consent', 1)
        self.assertEqual(problems(SCRIPTS, text), ['bad consent: attempts_over_budget.py'])

    def test_the_lint_runner_row_keeps_its_phrase(self):
        text = self.good().replace(LINT_RUNNER_PHRASE, 'compiles it', 1)
        self.assertEqual(problems(SCRIPTS, text), ['bad phrase: lint_runner.py'])

    def test_every_script_has_one_manifest_row(self):
        for path in sorted(SCRIPTS.rglob('*.py')):
            rel = path.relative_to(SCRIPTS).as_posix()
            lines = self.readme.split('\n')
            self.assertEqual(sum(line.count('(%s) |' % rel) for line in lines), 1, rel)
            self.assertEqual(sum(line.startswith('| [%s](%s) |' % (rel, rel)) for line in lines), 1, rel)


if __name__ == '__main__':
    unittest.main()
