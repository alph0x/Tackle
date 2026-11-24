"""The retro metric "Attempts over budget" runs from a shipped, read-only script.

Each case builds a disposable workspace from a fixture directory, runs the template's own Attempts command
(which names the shipped script) and compares stdout, stderr and the exit code with a golden captured from the
earlier program-text recipe. The per-task count lines compare as a multiset, because the awk program prints
them in unspecified order; every other line compares byte for byte. Contract expectations are computed from
the published metric definition before the output is read. A text check of the guide or the template shows
wording only; it does not show that an agent follows the guide. Standard library only; no network.
"""
import ast
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from maintaining.install_root import current_root  # noqa: E402

INSTALL = current_root(ROOT)
SCRIPT = INSTALL / 'scripts/attempts_over_budget.py'
TEMPLATE = INSTALL / 'references/retro.tmpl.md'
RETRO_GUIDE = INSTALL / 'references/guides/retro.md'
README = INSTALL / 'scripts/README.md'
FIXTURES = ROOT / 'eval/lessons/fixtures/attempts'

# Fixture files carry placeholders instead of task identifiers; every case renders them the same way.
TASK_A = 'T-' + '01'
TASK_B = 'T-' + '02'
IDS = {'@TASKA@': TASK_A, '@TASKB@': TASK_B, '@TASKC@': 'T-' + '03'}
CASES = {
    'over-budget': {},
    'zero': {},
    'no-history': {},
    'structured-facts': {},
    'journal-forms': {},
    'unattributed': {},
    'history-symlink': {'links': {'history.md': 'real-history.md'}},
    'conflicting-identity': {},
    'failing-awk': {'shim': 3},
    'reordered-sources': {'crlf': ('history-archive.md', 'resource-usage.md')},
}
COUNT_LINE = re.compile(rb'[PT]-[A-Za-z0-9]+ [0-9]+')
USAGE = b'usage: attempts_over_budget.py\n'
CONSENT_SHA256 = 'fa329e2a00a83dc0ba63e96b1b3fe1872b084376a0eaeb0d41d526024d94484b'
INPUT_NAMES = {'history-archive.md', 'history.md', 'resource-usage.md', 'review-report.md'}

DRIVER = '''
import importlib.util, json, os, runpy, sys
events, opened = [], []
WRITE = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC
WATCHED = ('os.mkdir', 'os.rmdir', 'os.remove', 'os.rename', 'os.symlink', 'os.link', 'os.truncate',
           'os.system', 'os.posix_spawn', 'os.exec', 'os.fork', 'tempfile.mkdtemp', 'tempfile.mkstemp',
           'shutil.copyfile', 'shutil.rmtree', 'shutil.move')
stopped = []
def hook(name, args):
    if stopped:
        return
    if name == 'open':
        path, mode, flags = args
        if isinstance(path, int):
            return
        opened.append([str(path), bool(isinstance(flags, int) and flags & os.O_DIRECTORY)])
        if (isinstance(mode, str) and any(c in mode for c in 'wax+')) or (isinstance(flags, int) and flags & WRITE):
            events.append(['write-open', str(path)])
    elif name == 'subprocess.Popen':
        events.append(['spawn', list(args[1])])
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
    code = exc.code if isinstance(exc.code, int) else (0 if exc.code is None else 1)
payload = json.dumps(dict(events=events, opened=opened, has_main=has_main))
stopped.append(True)
with open(events_path, 'w') as stream:
    stream.write(payload)
sys.exit(code)
'''


def render(text):
    for token, task in IDS.items():
        text = text.replace(token, task)
    return text


def materialize(case, top):
    """Build the workspace of a case under top/ws and return (workspace, environment)."""
    options = CASES[case]
    source = FIXTURES / case / 'workspace'
    workspace = Path(top) / 'ws'
    workspace.mkdir()
    for path in sorted(source.rglob('*')):
        if path.is_dir():
            continue
        relative = path.relative_to(source)
        data = render(path.read_bytes().decode('utf-8'))
        if relative.as_posix() in options.get('crlf', ()):
            data = data.replace('\n', '\r\n')
        target = workspace / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data.encode('utf-8'))
    for name, target in options.get('links', {}).items():
        (workspace / name).symlink_to(target)
    environment = dict(os.environ)
    if 'shim' in options:
        shim = Path(top) / 'shim'
        shim.mkdir()
        (shim / 'awk').write_text('#!/bin/sh\nexit %d\n' % options['shim'])
        (shim / 'awk').chmod(0o755)
        environment['PATH'] = str(shim) + os.pathsep + environment.get('PATH', '')
    return workspace, environment


def attempts_cell(template_path):
    template = Path(template_path).read_text(encoding='utf-8')
    return template.split('| Attempts over budget | `', 1)[1].split('`', 1)[0]


def run_cell(workspace, environment, skill=INSTALL):
    """Run the template's own Attempts command, as an agent would, with the skill root filled in."""
    cell = attempts_cell(Path(skill) / 'references/retro.tmpl.md')
    if 'scripts/attempts_over_budget.py' not in cell:
        raise AssertionError('the Attempts command does not name the shipped script: ' + cell[:80])
    return subprocess.run(['sh', '-c', cell.replace('<skill>', str(skill))], cwd=str(workspace), env=environment,
                          capture_output=True, timeout=60, stdin=subprocess.DEVNULL)


def golden(case):
    folder = FIXTURES / case
    return (render((folder / 'expected.stdout').read_bytes().decode('utf-8')).encode('utf-8'),
            render((folder / 'expected.stderr').read_bytes().decode('utf-8')).encode('utf-8'),
            int((folder / 'expected.exit').read_text().strip()))


def split_counts(stdout):
    """Return (the lines other than count lines, in order; the count lines as a sorted list)."""
    lines = stdout.split(b'\n')
    counts = [line for line in lines if COUNT_LINE.fullmatch(line) or line.startswith(b'over cap: ')]
    rest = [line for line in lines if line not in counts]
    return rest, sorted(counts)


class Base(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.top = Path(self.temp.name).resolve()

    def run_case(self, case, top=None, skill=INSTALL):
        base = Path(top or tempfile.mkdtemp(dir=str(self.top)))
        workspace, environment = materialize(case, base)
        return run_cell(workspace, environment, skill)

    def assert_golden(self, case, process=None):
        process = process or self.run_case(case)
        stdout, stderr, code = golden(case)
        self.assertEqual(process.returncode, code, (case, process.stderr))
        self.assertEqual(process.stderr, stderr, case)
        self.assertEqual(split_counts(process.stdout), split_counts(stdout), (case, process.stdout, stdout))
        return process.stdout.decode('utf-8')

    def audited(self, mode, workspace, *args):
        events = self.top / 'audit-events.json'
        if events.exists():
            events.unlink()
        environment = {'PATH': os.environ.get('PATH', '/usr/bin:/bin'), 'PYTHONDONTWRITEBYTECODE': '1'}
        process = subprocess.run([sys.executable, '-I', '-B', '-c', DRIVER, mode, str(events), str(SCRIPT)]
                                 + list(args), cwd=str(workspace), env=environment, capture_output=True,
                                 timeout=60, stdin=subprocess.DEVNULL)
        return process, json.loads(events.read_text())

    def tree(self, workspace):
        seen = {}
        for path in sorted(Path(workspace).rglob('*')):
            if path.is_symlink():
                seen[str(path)] = ('link', os.readlink(path))
            elif path.is_dir():
                seen[str(path)] = ('dir',)
            else:
                seen[str(path)] = ('file', hashlib.sha256(path.read_bytes()).hexdigest())
        return seen


class OutputParityTests(Base):
    def test_four_attempt_lines_for_one_task_are_flagged_over_the_cap(self):
        output = self.assert_golden('over-budget')
        lines = output.splitlines()
        # Contract: a line naming two tasks counts for each, so the first task has five and the second has two.
        self.assertIn(TASK_A + ' 5', lines)
        self.assertIn(TASK_B + ' 2', lines)
        self.assertIn('over cap: ' + TASK_A, lines)
        self.assertNotIn('over cap: ' + TASK_B, lines)
        self.assertEqual(len([line for line in lines if line.startswith('history.md:')]), 6)

    def test_a_history_with_no_matching_line_prints_none(self):
        process = self.run_case('zero')
        self.assertEqual((process.stdout, process.stderr, process.returncode), (b'none\n', b'', 0))
        self.assert_golden('zero', process)

    def test_a_missing_history_reports_the_note_and_the_final_not_available_line(self):
        process = self.run_case('no-history')
        self.assert_golden('no-history', process)
        lines = process.stdout.decode('utf-8').splitlines()
        self.assertEqual(lines[0], 'n/a: history.md: missing file')
        self.assertTrue(lines[-1].startswith('Attempts over budget: n/a;'), lines)
        self.assertEqual(process.returncode, 0)

    def test_structured_facts_from_cited_sources_and_reports_match_the_golden(self):
        output = self.assert_golden('structured-facts')
        lines = output.splitlines()
        candidates = [json.loads(line[len('structured candidate: '):]) for line in lines
                      if line.startswith('structured candidate: ')]
        # Contract: one candidate per distinct event block; the report event is incomplete.
        self.assertEqual(sorted(item['id'] for item in candidates), [TASK_A + '-1', TASK_B + '-1'])
        self.assertEqual({item['id']: item['fact_completeness'] for item in candidates},
                         {TASK_A + '-1': 'complete', TASK_B + '-1': 'partial'})
        self.assertTrue(lines[-1].startswith('Attempts over budget: n/a;'), lines)

    def test_every_journal_form_is_counted_and_a_state_snapshot_is_skipped(self):
        output = self.assert_golden('journal-forms')
        lines = output.splitlines()
        # Contract: attempt N:, correction cycle N and correction N of M count; N below one and snapshot lines do not.
        self.assertIn(TASK_A + ' 5', lines)
        self.assertIn(TASK_B + ' 1', lines)
        self.assertIn('over cap: ' + TASK_A, lines)
        self.assertFalse([line for line in lines if 'inside a snapshot' in line or 'this one too' in line], lines)
        self.assertFalse([line for line in lines if 'correction cycle 0' in line.lower()], lines)
        self.assertEqual([line for line in lines if line.startswith('unattributed ')], ['unattributed history.md:17'])

    def test_unattributed_lines_a_symbolic_link_and_conflicting_identities_match_the_golden(self):
        unattributed = self.assert_golden('unattributed')
        self.assertIn(TASK_A + ' 2', unattributed.splitlines())
        link = self.assert_golden('history-symlink')
        self.assertIn('n/a: history.md: symbolic link', link.splitlines())
        conflict = self.assert_golden('conflicting-identity')
        self.assertIn('conflicting event identity: ' + TASK_A + '-1', conflict)
        self.assertTrue(conflict.splitlines()[-1].startswith('Attempts over budget: n/a;'), conflict)

    def test_a_failing_awk_ends_with_its_exit_code_and_no_output(self):
        process = self.run_case('failing-awk')
        self.assertEqual((process.returncode, process.stdout), (3, b''))
        self.assert_golden('failing-awk', process)

    def test_reordered_tables_and_windows_line_endings_give_the_old_output(self):
        output = self.assert_golden('reordered-sources')
        candidates = [line for line in output.splitlines() if line.startswith('structured candidate: ')]
        self.assertEqual(len(candidates), 2, output)
        self.assertNotIn('\r', output)


class ScriptContractTests(Base):
    def workspace(self, case='structured-facts', agents=True):
        workspace, _ = materialize(case, tempfile.mkdtemp(dir=str(self.top)))
        if agents:
            (workspace / 'AGENTS.md').write_text('Default loop budget: 3 attempts\n')
        return workspace

    def test_an_argument_ends_in_one_usage_line_before_any_read(self):
        workspace = self.workspace()
        for arguments in (('--help',), ('x',), ('x', 'y')):
            before = self.tree(workspace)
            process, record = self.audited('run', workspace, *arguments)
            self.assertEqual(process.returncode, 2, arguments)
            self.assertEqual((process.stdout, process.stderr), (b'', USAGE), arguments)
            self.assertEqual([path for path, _ in record['opened'] if not Path(path).is_absolute()], [], arguments)
            self.assertEqual(record['events'], [], arguments)
            self.assertEqual(self.tree(workspace), before)

    def test_a_run_reads_only_the_input_set_and_spawns_only_awk(self):
        workspace = self.workspace()
        before = self.tree(workspace)
        process, record = self.audited('run', workspace)
        self.assertEqual((process.returncode, process.stderr), (0, b''))
        self.assertEqual([event for event in record['events'] if event[0] != 'spawn'], [])
        spawns = [event[1] for event in record['events'] if event[0] == 'spawn']
        self.assertEqual(len(spawns), 1, spawns)
        self.assertEqual(spawns[0][0], 'awk')
        self.assertEqual(set(spawns[0][2:]), {'history-archive.md', 'history.md'})
        for path, directory in record['opened']:
            if Path(path).is_absolute():
                self.assertFalse(path.startswith(str(workspace)), path)
            elif directory:
                self.assertIn(path, ('.', 'reports'), path)
            else:
                self.assertIn(path, INPUT_NAMES, path)
        self.assertNotIn('AGENTS.md', [path for path, _ in record['opened']])
        self.assertEqual(self.tree(workspace), before)

    def test_a_run_over_a_workspace_without_inputs_writes_nothing(self):
        workspace = self.workspace('no-history')
        before = self.tree(workspace)
        process, record = self.audited('run', workspace)
        self.assertEqual(process.returncode, 0)
        self.assertEqual([event for event in record['events'] if event[0] != 'spawn'], [])
        self.assertEqual(self.tree(workspace), before)

    def test_importing_the_script_has_no_effect(self):
        workspace = self.workspace()
        before = self.tree(workspace)
        process, record = self.audited('import', workspace)
        self.assertEqual((process.returncode, process.stdout, process.stderr), (0, b'', b''))
        self.assertEqual(record['events'], [])
        self.assertTrue(record['has_main'])
        self.assertEqual([path for path, _ in record['opened'] if not Path(path).is_absolute()], [])
        self.assertEqual(self.tree(workspace), before)

    def test_the_script_never_executes_program_text(self):
        tree = ast.parse(SCRIPT.read_text(encoding='utf-8'))
        calls = [node.func.id for node in ast.walk(tree)
                 if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                 and node.func.id in ('exec', 'eval', 'compile', '__import__')]
        self.assertEqual(calls, [])
        builtins_calls = [node for node in ast.walk(tree) if isinstance(node, ast.Attribute)
                          and isinstance(node.value, ast.Name) and node.value.id == 'builtins']
        self.assertEqual(builtins_calls, [])

    def test_no_shipped_document_passes_program_text_to_exec(self):
        documents = [INSTALL / 'SKILL.md'] + sorted((INSTALL / 'references').rglob('*.md'))
        self.assertGreater(len(documents), 20)
        for document in documents:
            text = document.read_text(encoding='utf-8')
            for found in re.finditer(r"(?<![.\w])exec\(|python3 -I -c 'exec", text):
                self.fail('%s holds program text passed to exec near %r' % (
                    document.relative_to(INSTALL), text[max(0, found.start() - 40):found.end() + 20]))

    def test_an_install_holding_only_the_skill_files_runs_the_same_command(self):
        reference = self.run_case('structured-facts')
        installed = self.top / 'installed'
        installed.mkdir()
        shutil.copy2(INSTALL / 'SKILL.md', installed / 'SKILL.md')
        for name in ('references', 'scripts'):
            shutil.copytree(INSTALL / name, installed / name, ignore=shutil.ignore_patterns('__pycache__'))
        self.assertEqual(sorted(path.name for path in installed.iterdir()), ['SKILL.md', 'references', 'scripts'])
        again = self.run_case('structured-facts', skill=installed)
        self.assertEqual((again.returncode, again.stderr, again.stdout), (reference.returncode, reference.stderr,
                                                                        reference.stdout))
        self.assertEqual(again.returncode, 0)


class ManifestAndConsentTests(unittest.TestCase):
    def test_the_manifest_row_holds_the_digest_of_the_script(self):
        digest = hashlib.sha256(SCRIPT.read_bytes()).hexdigest()
        self.assertIn('| [attempts_over_budget.py](attempts_over_budget.py) | `%s` |' % digest,
                      README.read_text(encoding='utf-8'))

    def test_the_consent_section_is_unchanged(self):
        text = README.read_text(encoding='utf-8')
        section = text[text.index('## Consent'):text.index('## Python version')]
        self.assertEqual(hashlib.sha256(section.encode('utf-8')).hexdigest(), CONSENT_SHA256)

    def test_the_guide_states_the_consent_and_the_three_unavailable_reasons(self):
        guide = RETRO_GUIDE.read_text(encoding='utf-8')
        bullet = next(line for line in guide.splitlines() if line.startswith('- **Attempts over budget**'))
        for phrase in ('attempts_over_budget.py', 'no arguments', 'script consent', 'sha256', 'manifest row',
                       'n/a: script not authorized', 'n/a: script missing',
                       'n/a: script hash differs from the manifest'):
            self.assertIn(phrase, bullet, phrase)
        self.assertNotIn('AGENTS.md', bullet)

    def test_the_template_row_names_the_script_and_keeps_one_table_row(self):
        template = TEMPLATE.read_text(encoding='utf-8')
        rows = [line for line in template.splitlines() if line.startswith('| Attempts over budget |')]
        self.assertEqual(len(rows), 1)
        self.assertEqual(len(re.split(r'(?<!\\)\|', rows[0])), 5)
        cell = attempts_cell(TEMPLATE)
        self.assertEqual(cell, 'python3 -I <skill>/scripts/attempts_over_budget.py')
        self.assertEqual(template.count('| **Lifecycle coverage** | `'), 1)
        self.assertIn('script consent', rows[0])


if __name__ == '__main__':
    unittest.main()
