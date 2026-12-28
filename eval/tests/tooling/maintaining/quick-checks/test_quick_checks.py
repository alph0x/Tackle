"""Run the quick checks on synthetic repositories whose check scripts are stand-ins."""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[5]
SCRIPT = ROOT / 'maintaining/quick_checks.py'
NAMES = ['whitespace', 'mechanical', 'catalog', 'counts', 'currency', 'rules', 'committed-text']
SCRIPTS = ['maintaining/ci_mechanical.py', 'maintaining/check_migration_catalog.py', 'eval/run_suites.py',
           'eval/records/check_currency.py', 'eval/rules/check_ledger.py', 'maintaining/brief_preflight.py']
STAND_IN = '''import json, os, pathlib, subprocess, sys
seen = os.environ.get('STAND_IN_STDOUT')
with open(os.environ['STAND_IN_LOG'], 'a') as log:
    log.write(json.dumps({'argv': sys.orig_argv[1:], 'cwd': os.getcwd(),
                          'locks': os.environ.get('GIT_OPTIONAL_LOCKS'),
                          'seen': seen and pathlib.Path(seen).read_text()}) + '\\n')
print('output of ' + sys.argv[0])
if sys.argv[0].endswith('ci_mechanical.py'):
    # A grandchild started without -B, as the mechanical workflow block does.
    subprocess.run([sys.executable, '-c', 'import helper'], check=True)
if sys.argv[0].endswith('run_suites.py') and pathlib.Path('count.txt').read_text() != '1':
    print('registered test count differs', file=sys.stderr)
    sys.exit(1)
'''
GIT_ENV = {'GIT_AUTHOR_NAME': 'fixture', 'GIT_AUTHOR_EMAIL': 'fixture@invalid', 'GIT_COMMITTER_NAME': 'fixture',
           'GIT_COMMITTER_EMAIL': 'fixture@invalid', 'GIT_CONFIG_GLOBAL': os.devnull, 'GIT_CONFIG_NOSYSTEM': '1'}


def load():
    spec = importlib.util.spec_from_file_location('quick_checks', SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Repo:
    """A disposable repository with a tagged base and a stand-in for every check script."""

    def __init__(self, case):
        temporary = tempfile.TemporaryDirectory(prefix='tackle-quick-')
        case.addCleanup(temporary.cleanup)
        self.area = Path(temporary.name).resolve()
        self.root = self.area / 'repo'
        self.log = self.area / 'log'
        self.env = dict(os.environ, STAND_IN_LOG=str(self.log), **GIT_ENV)
        # The caller's own bytecode settings would hide a write into the repository.
        self.env.pop('PYTHONDONTWRITEBYTECODE', None)
        self.env.pop('PYTHONPYCACHEPREFIX', None)
        self.root.mkdir()
        self.git('init', '-q')
        for name in SCRIPTS:
            self.write(name, STAND_IN)
        self.write('.gitignore', '*.ignored\n')
        self.write('helper.py', '')
        self.write('count.txt', '1')
        self.write('notes.txt', 'clean\n')
        self.commit()
        self.git('tag', 'base')

    def git(self, *arguments):
        return subprocess.run(['git', '-C', str(self.root), *arguments], env=self.env, check=True,
                              capture_output=True, text=True).stdout

    def write(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)

    def commit(self):
        self.git('add', '-A')
        self.git('commit', '-q', '-m', 'fixture')

    def run(self, repo=None, base='base', workspace='docs/plans/example'):
        command = ['--repo', str(repo or self.root), '--base', base]
        if workspace is not None:
            command += ['--workspace', workspace]
        return self.cli(command)

    def cli(self, arguments):
        return subprocess.run([sys.executable, '-I', '-B', str(SCRIPT), *arguments], cwd=self.area,
                              env=self.env, capture_output=True, text=True)

    def calls(self):
        return [json.loads(line) for line in self.log.read_text().splitlines()] if self.log.exists() else []

    def snapshot(self):
        files = {str(path.relative_to(self.root)): path.read_bytes()
                 for path in self.root.rglob('*') if path.is_file()}
        return files, self.git('for-each-ref'), self.git('rev-parse', 'HEAD')


def statuses(result):
    return {name: int(code) for name, code in
            re.findall(r'^quick-check (\S+) exit (-?\d+) seconds \d+\.\d+$', result.stdout, re.M)}


class QuickChecks(unittest.TestCase):
    def setUp(self):
        self.repo = Repo(self)

    def assert_refused(self, result, needle):
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertEqual(len(result.stderr.splitlines()), 1, result.stderr)
        self.assertIn(needle, result.stderr)
        self.assertEqual(statuses(result), {})
        self.assertEqual(self.repo.calls(), [])

    def test_all_green_runs_seven_checks_on_the_named_commit(self):
        result = self.repo.run()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(list(statuses(result).items()), [(name, 0) for name in NAMES])
        lines = result.stdout.splitlines()
        self.assertEqual(lines[0], 'commit ' + self.repo.git('rev-parse', 'HEAD').strip())
        self.assertIn('check_unit_diff.py', lines[-1])
        self.assertNotIn('output of', result.stdout)
        seconds = [float(value) for value in re.findall(r' seconds (\S+)$', result.stdout, re.M)]
        self.assertLess(max(seconds), 60)
        calls = self.repo.calls()
        self.assertEqual({call['cwd'] for call in calls}, {str(self.repo.root)})
        self.assertEqual({call['locks'] for call in calls}, {'0'})
        text = calls[-1]['argv']
        # A relative workspace belongs to the caller's directory, not to the repository.
        self.assertEqual(text[text.index('--workspace') + 1], str(self.repo.area / 'docs/plans/example'))
        for call in (calls[2], calls[-1]):
            scratch = Path(call['argv'][-1]).parent
            self.assertFalse(scratch.is_relative_to(self.repo.root))
            self.assertFalse(scratch.exists())

    def test_first_failure_does_not_stop_the_rest_and_shows_the_cause(self):
        self.repo.write('notes.txt', 'trailing \n')
        self.repo.commit()
        result = self.repo.run()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual(list(statuses(result)), NAMES)
        self.assertNotEqual(statuses(result)['whitespace'], 0)
        self.assertEqual(sum(code != 0 for code in statuses(result).values()), 1)
        self.assertIn('notes.txt:1: trailing whitespace', result.stdout)
        self.assertEqual(len(self.repo.calls()), 6)

    def test_two_failures_are_both_listed(self):
        self.repo.write('notes.txt', 'trailing \n')
        self.repo.write('count.txt', '2')
        self.repo.commit()
        result = self.repo.run()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual([name for name, code in statuses(result).items() if code], ['whitespace', 'counts'])
        self.assertIn('registered test count differs', result.stdout)

    def test_missing_script_fails_its_line(self):
        (self.repo.root / 'eval/records/check_currency.py').unlink()
        self.repo.commit()
        result = self.repo.run()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual([name for name, code in statuses(result).items() if code], ['currency'])
        self.assertIn('check_currency.py', result.stdout)

    def test_missing_program_counts_as_a_failure(self):
        module = load()
        output = io.TextIOWrapper(io.BytesIO(), encoding='utf-8')
        checks = [('absent', ['tackle-no-such-program']), ('present', ['{py}', '-c', 'pass'])]
        with mock.patch.object(module, 'CHECKS', checks), contextlib.redirect_stdout(output):
            code = module.main(['--repo', str(self.repo.root), '--base', 'base'])
        output.flush()
        text = output.buffer.getvalue().decode()
        self.assertEqual(code, 1, text)
        self.assertRegex(text, r'(?m)^quick-check absent exit 127 ')
        self.assertIn('tackle-no-such-program', text)
        self.assertRegex(text, r'(?m)^quick-check present exit 0 ')

    def test_declared_commands_equal_the_table(self):
        module = load()
        rendered = [(name, module.render(arguments, py='PY', base='BASE', tmp='TMP', workspace='PATH'))
                    for name, arguments in module.CHECKS]
        table = [
            'git diff --check BASE HEAD -- . :!eval/scenarios/*/variants/h* :!docs/plans/*/heldout',
            'PY -I -B maintaining/ci_mechanical.py --repo .',
            'PY -B maintaining/check_migration_catalog.py --repo .',
            'PY -B eval/run_suites.py --recount --output TMP/counts',
            'PY -B eval/records/check_currency.py --repo .',
            'PY -B eval/rules/check_ledger.py --repo . --gate BASE',
            'PY -I -B maintaining/brief_preflight.py committed --tree . --base BASE --workspace PATH --out TMP/text',
        ]
        self.assertEqual(rendered, [(name, command.split()) for name, command in zip(NAMES, table, strict=True)])

    def test_uncommitted_change_is_refused(self):
        self.repo.write('notes.txt', 'edited\n')
        self.assert_refused(self.repo.run(), 'notes.txt')
        self.repo.git('add', 'notes.txt')
        self.assert_refused(self.repo.run(), 'notes.txt')

    def test_untracked_file_is_refused_and_ignored_file_is_not(self):
        self.repo.write('cache.ignored', 'x')
        self.assertEqual(self.repo.run().returncode, 0)
        self.repo.log.unlink()
        self.repo.git('config', 'status.showUntrackedFiles', 'no')
        self.repo.write('new.txt', 'x')
        self.assert_refused(self.repo.run(), 'new.txt')

    def test_plain_folder_is_refused_by_path(self):
        plain = self.repo.area / 'plain'
        plain.mkdir()
        self.assert_refused(self.repo.run(repo=plain), 'not a git work tree: ' + str(plain))

    def test_base_that_is_not_a_commit_is_refused_by_name(self):
        tree = self.repo.git('rev-parse', 'HEAD^{tree}').strip()
        blob = self.repo.git('rev-parse', 'HEAD:notes.txt').strip()
        for base in ('v0.0.0-absent', tree, blob):
            with self.subTest(base=base):
                self.assert_refused(self.repo.run(base=base), 'base is not a commit: ' + base)

    def test_unreadable_status_is_refused(self):
        (self.repo.root / '.git/index').write_bytes(b'not an index')
        self.assert_refused(self.repo.run(), 'git status failed in ' + str(self.repo.root))

    def test_repo_and_base_are_required(self):
        given = {'--repo': str(self.repo.root), '--base': 'base'}
        for missing in given:
            with self.subTest(missing=missing):
                result = self.repo.cli([part for name, value in given.items() if name != missing
                                        for part in (name, value)])
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn(missing, result.stderr)
                self.assertEqual(self.repo.calls(), [])

    def test_earlier_lines_are_readable_while_a_check_runs(self):
        output = self.repo.area / 'stdout'
        self.repo.env['STAND_IN_STDOUT'] = str(output)
        with output.open('w') as stream:
            subprocess.run([sys.executable, '-I', '-B', str(SCRIPT), '--repo', str(self.repo.root), '--base', 'base'],
                           env=self.repo.env, stdout=stream, check=True)
        seen = self.repo.calls()[0]['seen']
        self.assertRegex(seen, r'\Acommit [0-9a-f]+\nquick-check whitespace exit 0 ')

    def test_empty_workspace_is_refused_rather_than_skipped(self):
        self.assert_refused(self.repo.run(workspace=''), '--workspace')

    def test_tree_index_and_refs_are_unchanged(self):
        for content in ('clean\n', 'trailing \n'):
            with self.subTest(content=content):
                if content != 'clean\n':
                    self.repo.write('notes.txt', content)
                    self.repo.commit()
                # A stale stat entry makes a git command that takes optional locks rewrite the index.
                os.utime(self.repo.root / 'count.txt', (1, 1))
                before = self.repo.snapshot()
                result = self.repo.run()
                self.assertEqual(result.returncode, int(content != 'clean\n'), result.stdout)
                self.assertEqual(self.repo.snapshot(), before)

    def test_without_workspace_committed_text_is_not_run(self):
        result = self.repo.run(workspace=None)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('quick-check committed-text not-run reason=no-workspace', result.stdout.splitlines())
        self.assertEqual(list(statuses(result)), NAMES[:-1])
        self.assertEqual(len(self.repo.calls()), 5)


class ContinuousIntegration(unittest.TestCase):
    def test_both_registry_runs_use_three_jobs_and_every_family(self):
        workflow = (ROOT / '.github/workflows/ci.yml').read_text(encoding='utf-8')
        commands = [shlex.split(line[line.index('python3 eval/run_suites.py'):])
                    for line in workflow.splitlines() if 'eval/run_suites.py' in line]
        self.assertEqual(commands, [
            ['python3', 'eval/run_suites.py', '--jobs', '3', '--output', '$RUNNER_TEMP/' + name]
            for name in ('tackle-suite-results', 'tackle-suite-results-floor')])


if __name__ == '__main__':
    unittest.main()
