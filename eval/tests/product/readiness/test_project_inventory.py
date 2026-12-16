"""The shipped project inventory reads a project and reports how it works, without running or changing anything.

Every case runs the real command line `scripts/project_inventory.py --root <dir>` on a fixture built in the test.
Expected values come from the case matrix of the task brief and from the fixture text, not from the script.
Discovered commands are traps on PATH, and a runtime audit hook watches for child processes, sockets, writes
and opens of sensitive or outside paths.
"""
import ast
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
SCRIPT = REPO / 'skills/tackle/scripts/project_inventory.py'
GUIDE = REPO / 'skills/tackle/references/guides/project-readiness.md'
INVOCATION = REPO / 'skills/tackle/references/guides/invocation.md'
SCRIPTS_README = REPO / 'skills/tackle/scripts/README.md'
ROOT_README = REPO / 'README.md'
SCHEMA = 'tackle-project-inventory/1'
LISTS = ('stack', 'commands', 'instructions', 'conflicts', 'generated', 'integrations', 'durations', 'unknowns', 'skipped')
ROUTE = '| “prepare the project” / “inventory this project” | Project inventory | [Project readiness](project-readiness.md) |'
TRAPS = ('npm', 'make', 'pytest', 'jest', 'eslint', 'tsc', 'ruff', 'yarn', 'node', 'graft', 'hookcmd', 'serve-docs')
SECRET_ENV = 'SENTINEL-ENV-7f3a91c2'
SECRET_LINK = 'SENTINEL-LINK-0b8e44d1'
EVENTS = ('subprocess.Popen', 'os.system', 'os.exec', 'os.posix_spawn', 'os.spawn', 'os.fork', 'os.forkpty',
          'pty.spawn', 'socket.connect', 'socket.bind', 'os.remove', 'os.rename', 'os.mkdir', 'os.rmdir',
          'os.symlink', 'os.chmod', 'os.truncate', 'os.utime')
WRAPPER = r'''
import os, sys, runpy
FORBID = [p for p in os.environ.get('AUDIT_FORBID', '').split(os.pathsep) if p]
EVENTS = %r
WRITE = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC
def under(path, item):
    return path == item or path.startswith(item.rstrip('/') + '/')
def hook(event, args):
    if event in EVENTS:
        os.write(2, ('AUDIT-VIOLATION %%s\n' %% event).encode())
    elif event == 'open' and args and isinstance(args[0], (str, bytes)):
        path = os.path.abspath(os.fsdecode(args[0]))
        real = os.path.realpath(path)
        if any(under(path, item) or under(real, item) for item in FORBID):
            os.write(2, b'AUDIT-VIOLATION open forbidden path\n')
        mode = args[1] if len(args) > 1 else None
        flags = args[2] if len(args) > 2 else 0
        if (isinstance(mode, str) and set(mode) & set('wax+')) or (isinstance(flags, int) and flags & WRITE):
            os.write(2, b'AUDIT-VIOLATION open for write\n')
sys.addaudithook(hook)
script = sys.argv[1]
sys.argv = sys.argv[1:]
runpy.run_path(script, run_name='__main__')
''' % (EVENTS,)


def write(path, text, mode=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8', newline='')
    if mode is not None:
        path.chmod(mode)


def snapshot(root):
    """Every entry under root with its mode, size, mtime and content digest; unreadable bodies are not opened."""
    state = {}
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        for name in sorted(dirnames + filenames):
            path = Path(dirpath) / name
            info = path.lstat()
            rel = path.relative_to(root).as_posix()
            if stat.S_ISLNK(info.st_mode):
                state[rel] = ('link', os.readlink(path))
            elif stat.S_ISDIR(info.st_mode):
                state[rel] = ('dir', info.st_mode, info.st_mtime_ns)
            elif stat.S_ISREG(info.st_mode):
                body = path.read_bytes() if info.st_mode & stat.S_IRUSR else b''
                state[rel] = ('file', info.st_mode, info.st_size, info.st_mtime_ns, hashlib.sha256(body).hexdigest())
            else:
                state[rel] = ('special', info.st_mode)
    return state


class Sandbox:
    """A scratch area holding HOME, TMPDIR, cwd, trap commands and projects; removed with its permissions restored."""

    def __init__(self):
        self.holder = tempfile.TemporaryDirectory(prefix='inventory-')
        self.top = Path(self.holder.name).resolve()
        for name in ('home', 'tmp', 'cwd', 'marks', 'projects', 'outside', 'receipts'):
            (self.top / name).mkdir()
        (self.top / 'bin').mkdir()
        for name in TRAPS:
            write(self.top / 'bin' / name, '#!/bin/sh\necho "$0 $*" >> "%s/ran"\nexit 0\n' % (self.top / 'marks'), 0o755)
        write(self.top / 'wrapper.py', WRAPPER)
        self.forbid = []
        self.violations = []
        self.counter = 0

    def project(self, name):
        path = self.top / 'projects' / name
        path.mkdir()
        return path

    def run(self, arguments, audited=False):
        env = {'PATH': '%s:/usr/bin:/bin' % (self.top / 'bin'), 'HOME': str(self.top / 'home'),
               'TMPDIR': str(self.top / 'tmp'), 'LANG': 'C.UTF-8', 'AUDIT_FORBID': os.pathsep.join(self.forbid)}
        command = [sys.executable, '-I', '-B']
        command += [str(self.top / 'wrapper.py'), str(SCRIPT)] if audited else [str(SCRIPT)]
        result = subprocess.run(command + arguments, cwd=self.top / 'cwd', env=env, capture_output=True, text=True, timeout=60)
        stderr = []
        for line in result.stderr.splitlines():
            (self.violations if line.startswith('AUDIT-VIOLATION') else stderr).append(line)
        return subprocess.CompletedProcess(result.args, result.returncode, result.stdout, '\n'.join(stderr))

    def inventory(self, root, *extra, audited=False):
        result = self.run(['--root', str(root)] + list(extra), audited)
        if result.returncode != 0:
            raise AssertionError('exit %s: %s' % (result.returncode, result.stderr[-300:]))
        return json.loads(result.stdout)

    def receipt(self, suites, name=None):
        self.counter += 1
        path = self.top / 'receipts' / (name or 'results%d.json' % self.counter)
        write(path, json.dumps({'suites': suites}))
        return path

    def ran(self):
        return (self.top / 'marks/ran').exists()

    def close(self):
        for path in self.top.rglob('*'):
            if not path.is_symlink():
                path.chmod(0o700 if path.is_dir() else 0o600)
        self.holder.cleanup()


class Case(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox()
        self.addCleanup(self.box.close)

    def reasons(self, data, key='skipped', field='path'):
        return {entry[field]: entry['reason'] for entry in data[key]}

    def commands(self, data):
        return {(entry['command'], entry['source'], entry['kind']) for entry in data['commands']}

    def refused(self, arguments, needle=None):
        result = self.box.run(arguments)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(result.stdout, '')
        self.assertEqual(len(result.stderr.strip().splitlines()), 1, result.stderr)
        if needle:
            self.assertIn(needle, result.stderr)


def line_of(root, source):
    """The text of a `<path>:<line>` source in the fixture, or None when it does not point at a real line."""
    rel, _, number = source.rpartition(':')
    if not number.isdigit() or int(number) < 1:
        return None
    lines = (root / rel).read_text(encoding='utf-8').splitlines()
    return lines[int(number) - 1] if int(number) <= len(lines) else None


def build_mixed(box, root):
    outside = box.top / 'outside'
    write(root / 'package.json', '{\n  "name": "mixed",\n  "scripts": {\n    "test": "jest",\n'
          '    "lint": "eslint .",\n    "build": "tsc -p ."\n  }\n}\n')
    write(root / 'pyproject.toml', '[project]\nname = "mixed"\nversion = "0.1.0"\n')
    write(root / 'Makefile', 'test:\n\tpytest -q\n\nlint:\n\truff check .\n')
    write(root / 'AGENTS.md', '# Agents\n\nRun the tests with `pytest -q` before you commit.\n')
    write(root / 'CLAUDE.md', '# Claude\n\nRun the tests with `npm test`.\n')
    write(root / '.github/workflows/ci.yml', 'jobs:\n  check:\n    runs-on: ubuntu-latest\n    steps:\n'
          '      - run: npm ci\n      - run: npm test\n')
    write(root / '.gitignore', 'dist/\n.env\n')
    write(root / 'dist/bundle.js', 'x\n')
    write(root / '.gitattributes', 'src/gen/api.py linguist-generated=true\n')
    write(root / 'src/gen/api.py', 'VALUE = 1\n')
    write(root / '.mcp.json', '{\n  "mcpServers": {\n    "graft": {"command": "graft"}\n  }\n}\n')
    write(root / '.claude/settings.json', '{\n  "hooks": {\n    "SessionStart": [{"hooks": [{"type": "command", "command": "hookcmd --start"}]}]\n  }\n}\n')
    write(root / '.env', 'TOKEN=%s\n' % SECRET_ENV, 0)
    write(outside / 'secret.txt', '%s\n' % SECRET_LINK)
    os.symlink(outside / 'secret.txt', root / 'docs-link.md')
    box.forbid[:] = [str(root / '.env'), str(outside), str(root / 'docs-link.md')]


class EmptyProject(Case):
    def test_every_list_is_empty_but_the_unknowns_say_what_is_missing(self):
        data = self.box.inventory(self.box.project('blank'))
        self.assertEqual(data['schema'], SCHEMA)
        self.assertEqual([key for key in LISTS if data[key] and key != 'unknowns'], [])
        reasons = self.reasons(data, 'unknowns', 'category')
        self.assertEqual(set(reasons), {'stack', 'commands', 'instructions', 'durations', 'databases', 'external-apis',
                                        'issue-tracker'})
        self.assertIn('manifest', reasons['stack'])
        self.assertIn('command', reasons['commands'])
        self.assertIn('instruction', reasons['instructions'])
        self.assertIn('receipt', reasons['durations'])
        for category in ('databases', 'external-apis', 'issue-tracker'):
            self.assertIn('not inspected', reasons[category])

    def test_a_root_that_is_a_symlink_to_a_directory_is_inventoried(self):
        root = self.box.project('real')
        write(root / 'AGENTS.md', 'Run `pytest -q`.\n')
        os.symlink(root, self.box.top / 'projects/alias')
        data = self.box.inventory(self.box.top / 'projects/alias')
        self.assertEqual(data['instructions'], [{'path': 'AGENTS.md', 'status': 'present'}])


class MixedProject(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.box = Sandbox()
        cls.root = cls.box.project('mixed')
        build_mixed(cls.box, cls.root)
        before = snapshot(cls.root)
        cls.first = cls.box.run(['--root', str(cls.root)], audited=True)
        cls.second = cls.box.run(['--root', str(cls.root)], audited=True)
        cls.direct = cls.box.run(['--root', str(cls.root)])
        cls.unchanged = before == snapshot(cls.root)
        cls.data = json.loads(cls.first.stdout)

    @classmethod
    def tearDownClass(cls):
        cls.box.close()

    def test_the_run_changes_nothing_and_runs_nothing(self):
        self.assertEqual(self.first.returncode, 0, self.first.stderr)
        self.assertTrue(self.unchanged, 'the project tree changed')
        for name in ('home', 'tmp', 'cwd'):
            self.assertEqual(list((self.box.top / name).iterdir()), [], name)
        self.assertFalse(self.box.ran(), 'a discovered command ran')
        self.assertEqual(self.box.violations, [], 'runtime audit saw spawn, socket, write or forbidden open')

    def test_the_output_is_sorted_json_and_the_same_on_every_run(self):
        self.assertEqual(self.first.stdout, self.second.stdout)
        self.assertEqual(self.first.stdout, self.direct.stdout)
        self.assertEqual(self.first.stdout, json.dumps(self.data, indent=2, sort_keys=True) + '\n')
        for key in LISTS:
            self.assertEqual(self.data[key], sorted(self.data[key], key=json.dumps), key)

    def test_no_sensitive_or_outside_content_is_printed(self):
        text = self.first.stdout + self.first.stderr
        for secret in (SECRET_ENV, SECRET_LINK):
            self.assertNotIn(secret, text)

    def test_the_stack_names_both_manifests(self):
        self.assertEqual(self.data['stack'], [{'ecosystem': 'node', 'evidence': 'package.json'},
                                              {'ecosystem': 'python', 'evidence': 'pyproject.toml'}])

    def test_commands_carry_kind_unobserved_and_the_line_that_holds_them(self):
        expected = {('jest', 'package.json:4', 'test'), ('eslint .', 'package.json:5', 'lint'),
                    ('tsc -p .', 'package.json:6', 'build'), ('pytest -q', 'Makefile:2', 'test'),
                    ('ruff check .', 'Makefile:5', 'lint'), ('npm ci', '.github/workflows/ci.yml:5', 'other'),
                    ('npm test', '.github/workflows/ci.yml:6', 'test')}
        self.assertEqual({(e['command'], e['source'], e['kind']) for e in self.data['commands']}, expected)
        self.assertEqual(len(self.data['commands']), 7)
        for entry in self.data['commands']:
            self.assertIs(entry['observed'], False)
            self.assertIn(entry['command'], line_of(self.root, entry['source']))

    def test_instruction_files_are_present_never_read(self):
        self.assertEqual(self.data['instructions'], [{'path': 'AGENTS.md', 'status': 'present'},
                                                     {'path': 'CLAUDE.md', 'status': 'present'}])

    def test_two_files_naming_different_test_commands_are_one_conflict_citing_both(self):
        self.assertEqual(self.data['conflicts'], [{'kind': 'test', 'commands': ['npm test', 'pytest -q'],
                                                   'sources': ['AGENTS.md:3', 'CLAUDE.md:3']}])

    def test_generated_paths_come_from_attributes_and_ignored_output_directories(self):
        self.assertEqual(self.data['generated'], [{'path': 'src/gen/api.py', 'evidence': '.gitattributes:1'},
                                                  {'path': 'dist/', 'evidence': '.gitignore:1'}])

    def test_integrations_name_the_workflow_the_server_the_hook_event_and_the_harness(self):
        self.assertEqual({(e['kind'], e['name'], e['source']) for e in self.data['integrations']},
                         {('ci', '.github/workflows/ci.yml', '.github/workflows/ci.yml'),
                          ('mcp', 'graft', '.mcp.json:3'), ('hooks', 'SessionStart', '.claude/settings.json:3'),
                          ('harness', 'claude-code', '.claude')})

    def test_durations_are_unknown_without_a_receipt_and_never_zero(self):
        self.assertEqual(self.data['durations'], [])

    def test_unknowns_hold_only_what_the_inventory_cannot_establish(self):
        self.assertEqual({entry['category'] for entry in self.data['unknowns']},
                         {'durations', 'databases', 'external-apis', 'issue-tracker'})

    def test_a_sensitive_file_and_an_outside_symlink_are_skipped_unopened(self):
        skipped = {entry['path']: entry['reason'] for entry in self.data['skipped']}
        self.assertEqual(set(skipped), {'.env', 'docs-link.md'})
        self.assertTrue(skipped['.env'].startswith('sensitive'), skipped)
        self.assertIn('symlink', skipped['docs-link.md'])


class SkippedPaths(Case):
    def test_each_sensitive_name_is_skipped_with_a_sensitive_reason_and_never_opened(self):
        root = self.box.project('secrets')
        names = ['.env', '.env.production', '.netrc', '.npmrc', '.pypirc', 'deploy.pem', 'deploy.key', 'store.p%d' % 12,
                 'cert.pfx', 'store.jks', 'app.keystore', 'api_secret.json', 'aws-credentials.txt', 'Credentials.md',
                 'id_rsa', 'id_rsa.pub', 'id_ed25519', 'id_ecdsa', 'id_dsa', '.pgpass', '.htpasswd', 'config/.env.local']
        for name in names:
            write(root / name, 'SENTINEL-%s\n' % hashlib.sha256(name.encode()).hexdigest()[:8], 0o600)
        write(root / 'AGENTS.md', 'Run `pytest -q`.\n')
        self.box.forbid[:] = [str(root / name) for name in names]
        data = self.box.inventory(root, audited=True)
        skipped = self.reasons(data)
        self.assertEqual(set(skipped), set(names))
        for name in names:
            self.assertTrue(skipped[name].startswith('sensitive'), (name, skipped[name]))
        self.assertEqual(self.box.violations, [])
        self.assertNotIn('SENTINEL-', json.dumps(data))

    def test_a_sensitive_directory_and_a_dependency_directory_are_not_entered(self):
        root = self.box.project('dirs')
        for name in ('.ssh/.env', '.aws/credentials-backup', 'secrets/.env', 'node_modules/pkg/.env', '.git/hooks/.env',
                     '.venv/lib/.env', 'config/.env'):
            write(root / name, 'x\n', 0o600)
        self.box.forbid[:] = [str(root / name) for name in ('.ssh', '.aws', 'secrets', 'node_modules', '.git', '.venv')]
        data = self.box.inventory(root, audited=True)
        self.assertEqual(self.box.violations, [])
        skipped = self.reasons(data)
        self.assertEqual(set(skipped), {'.ssh', '.aws', 'secrets', 'config/.env'})
        self.assertTrue(all(reason.startswith('sensitive') for reason in skipped.values()))

    def test_a_symlink_to_a_sensitive_file_inside_the_root_is_not_opened(self):
        root = self.box.project('inside')
        write(root / '.env', 'TOKEN=%s\n' % SECRET_ENV, 0o600)
        os.symlink('.env', root / 'AGENTS.md')
        self.box.forbid[:] = [str(root / '.env'), str(root / 'AGENTS.md')]
        data = self.box.inventory(root, audited=True)
        self.assertEqual(self.box.violations, [])
        self.assertNotIn(SECRET_ENV, json.dumps(data))
        self.assertEqual(data['instructions'], [])
        skipped = self.reasons(data)
        self.assertEqual(set(skipped), {'.env', 'AGENTS.md'})
        self.assertIn('behind a symlink', skipped['AGENTS.md'])
        self.assertTrue(skipped['AGENTS.md'].startswith('sensitive'))

    def test_a_symlinked_directory_that_leaves_the_root_is_skipped_and_not_followed(self):
        root = self.box.project('linked')
        outside = self.box.top / 'outside'
        write(outside / 'AGENTS.md', 'Run `outside-test` before anything.\n')
        write(outside / '.env', 'x\n', 0o600)
        os.symlink(outside, root / 'shared')
        self.box.forbid[:] = [str(outside)]
        data = self.box.inventory(root, audited=True)
        self.assertEqual(self.box.violations, [])
        self.assertEqual(set(self.reasons(data)), {'shared'})
        self.assertIn('symlink', self.reasons(data)['shared'])
        self.assertNotIn('outside-test', json.dumps(data))

    def test_an_instruction_file_that_leaves_the_root_through_a_symlink_is_not_reported(self):
        root = self.box.project('leaving')
        write(self.box.top / 'outside/notes.md', 'Run `pytest -q`.\n')
        os.symlink(self.box.top / 'outside/notes.md', root / 'AGENTS.md')
        self.box.forbid[:] = [str(self.box.top / 'outside')]
        data = self.box.inventory(root, audited=True)
        self.assertEqual(self.box.violations, [])
        self.assertEqual(data['instructions'], [])
        self.assertIn('symlink', self.reasons(data)['AGENTS.md'])

    def test_a_symlink_that_stays_inside_the_root_is_used_and_a_broken_one_is_skipped(self):
        root = self.box.project('same')
        write(root / 'docs/guide.md', 'Run the tests with `pytest -q`.\n')
        write(root / 'docs/.env', 'x\n', 0o600)
        os.symlink('docs/guide.md', root / 'AGENTS.md')
        os.symlink('docs', root / 'manuals')
        os.symlink('docs', root / '.codex')
        os.symlink('absent.md', root / 'CLAUDE.md')
        data = self.box.inventory(root)
        self.assertEqual(data['instructions'], [{'path': 'AGENTS.md', 'status': 'present'}])
        skipped = self.reasons(data)
        self.assertEqual(set(skipped), {'CLAUDE.md', 'docs/.env'})
        self.assertIn('symlink', skipped['CLAUDE.md'])
        self.assertIn('missing', skipped['CLAUDE.md'])
        self.assertEqual({(e['name'], e['source']) for e in data['integrations']}, {('codex', '.codex')})

    def test_an_oversized_a_largest_allowed_an_unreadable_and_a_special_file(self):
        root = self.box.project('limits')
        head = 'Run `pytest -q` here.\n'
        write(root / 'AGENTS.md', 'x' * (1048576 + 1))
        write(root / 'CLAUDE.md', head + 'y' * (1048576 - len(head)))
        write(root / 'GEMINI.md', 'Run the tests with `tox`.\n', 0)
        os.mkfifo(root / '.cursorrules')
        data = self.box.inventory(root)
        skipped = self.reasons(data)
        self.assertEqual(set(skipped), {'AGENTS.md', 'GEMINI.md', '.cursorrules'})
        self.assertIn('oversized', skipped['AGENTS.md'])
        self.assertIn('unreadable', skipped['GEMINI.md'])
        self.assertIn('regular file', skipped['.cursorrules'])
        self.assertEqual(len(data['instructions']), 4)

    def test_the_largest_allowed_file_is_read(self):
        root = self.box.project('largest')
        head = 'Run the tests with `pytest -q`.\n'
        write(root / 'CLAUDE.md', head + 'y' * (1048576 - len(head)))
        write(root / 'GEMINI.md', 'Run the tests with `tox`.\n')
        data = self.box.inventory(root)
        self.assertEqual(data['skipped'], [])
        self.assertEqual([c['kind'] for c in data['conflicts']], ['test'])

    def test_an_unreadable_directory_is_skipped_with_its_reason(self):
        root = self.box.project('locked')
        write(root / 'private/AGENTS.md', 'x\n')
        (root / 'private').chmod(0)
        data = self.box.inventory(root)
        skipped = self.reasons(data)
        self.assertEqual(set(skipped), {'private'})
        self.assertIn('unreadable directory', skipped['private'])

    def test_invalid_utf8_is_read_with_replacement(self):
        root = self.box.project('bytes')
        (root / 'AGENTS.md').write_bytes(b'Run the tests with `pytest -q`. \xff\xfe\n')
        write(root / 'CLAUDE.md', 'Run the tests with `tox`.\n')
        data = self.box.inventory(root)
        self.assertEqual(data['skipped'], [])
        self.assertEqual(data['conflicts'][0]['sources'], ['AGENTS.md:1', 'CLAUDE.md:1'])


class UnknownInput(Case):
    def test_invalid_json_in_a_readable_file_is_an_unknown_and_the_run_still_succeeds(self):
        root = self.box.project('broken')
        write(root / 'package.json', '{"scripts": {"test": \n')
        write(root / '.mcp.json', 'not json\n')
        write(root / '.cursor/mcp.json', '[1]\n')
        result = self.box.run(['--root', str(root)])
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        inputs = [e['reason'] for e in data['unknowns'] if e['category'] == 'input']
        self.assertEqual(len(inputs), 3)
        self.assertTrue(any(r.startswith('package.json is not valid JSON') for r in inputs), inputs)
        self.assertTrue(any(r.startswith('.mcp.json is not valid JSON') for r in inputs), inputs)
        self.assertIn('.cursor/mcp.json is not a JSON object', inputs)
        self.assertEqual(data['stack'], [{'ecosystem': 'node', 'evidence': 'package.json'}])
        self.assertIn('commands', {e['category'] for e in data['unknowns']})

    def test_a_group_that_is_not_an_object_is_an_unknown(self):
        root = self.box.project('shapes')
        write(root / '.mcp.json', '{"mcpServers": ["a"]}\n')
        write(root / '.claude/settings.json', '{"hooks": 3}\n')
        write(root / 'package.json', '{"scripts": ["jest"]}\n')
        data = self.box.inventory(root)
        inputs = {e['reason'] for e in data['unknowns'] if e['category'] == 'input'}
        self.assertEqual(inputs, {'.mcp.json "mcpServers" is not an object', '.claude/settings.json "hooks" is not an object',
                                  'package.json "scripts" is not an object'})
        self.assertEqual([e for e in data['integrations'] if e['kind'] != 'harness'], [])

    def test_a_script_that_is_not_a_string_on_one_line_is_an_unknown_and_the_others_are_kept(self):
        root = self.box.project('scripts')
        write(root / 'package.json', '{\n  "scripts": {\n    "test": "jest",\n    "wide":\n      "eslint .",\n'
              '    "count": 3\n  }\n}\n')
        data = self.box.inventory(root)
        self.assertEqual(self.commands(data), {('jest', 'package.json:3', 'test')})
        inputs = {e['reason'] for e in data['unknowns'] if e['category'] == 'input'}
        self.assertEqual(inputs, {'package.json script "wide" is not a string on a single line',
                                  'package.json script "count" is not a string on a single line'})

    def test_a_manifest_without_scripts_declares_no_command(self):
        root = self.box.project('plain')
        write(root / 'package.json', '{"name": "plain"}\n')
        data = self.box.inventory(root)
        self.assertEqual(data['commands'], [])
        self.assertEqual([e for e in data['unknowns'] if e['category'] == 'input'], [])


class Instructions(Case):
    def test_the_same_command_in_two_files_is_not_a_conflict(self):
        root = self.box.project('agree')
        write(root / 'AGENTS.md', '# Agents\n\nRun the tests with `pytest -q`.\n')
        write(root / 'CLAUDE.md', '# Claude\n\nRun the tests with `pytest -q` too.\n')
        data = self.box.inventory(root)
        self.assertEqual(data['conflicts'], [])
        self.assertEqual(len(data['instructions']), 2)

    def test_a_symlink_alias_of_an_instruction_file_is_not_a_conflict(self):
        root = self.box.project('alias')
        write(root / 'AGENTS.md', '# Agents\n\nRun the tests with `pytest -q`.\n')
        os.symlink('AGENTS.md', root / 'CLAUDE.md')
        data = self.box.inventory(root)
        self.assertEqual(data['conflicts'], [])
        self.assertEqual({entry['path'] for entry in data['instructions']}, {'AGENTS.md', 'CLAUDE.md'})

    def test_a_conflict_is_a_disagreement_never_a_count_of_files(self):
        root = self.box.project('three')
        for name in ('AGENTS.md', 'CLAUDE.md', 'GEMINI.md'):
            write(root / name, 'Run the tests with `pytest -q`.\nLint with `ruff check .`.\n')
        self.assertEqual(self.box.inventory(root)['conflicts'], [])
        write(root / 'GEMINI.md', 'Run the tests with `tox`.\nLint with `ruff check .`.\n')
        conflicts = self.box.inventory(root)['conflicts']
        self.assertEqual(conflicts, [{'kind': 'test', 'commands': ['pytest -q', 'tox'],
                                      'sources': ['AGENTS.md:1', 'CLAUDE.md:1', 'GEMINI.md:1']}])

    def test_one_file_alone_is_never_a_conflict_even_with_two_commands(self):
        root = self.box.project('single')
        write(root / 'AGENTS.md', 'Run the tests with `pytest -q` or `tox`.\n')
        self.assertEqual(self.box.inventory(root)['conflicts'], [])

    def test_a_file_that_names_one_more_command_disagrees(self):
        root = self.box.project('superset')
        write(root / 'AGENTS.md', 'Run the tests with `pytest -q`.\nTesting a single file: `pytest -k name`.\n')
        write(root / 'CLAUDE.md', 'Run the tests with `pytest -q`.\n')
        conflicts = self.box.inventory(root)['conflicts']
        self.assertEqual(conflicts, [{'kind': 'test', 'commands': ['pytest -k name', 'pytest -q'],
                                      'sources': ['AGENTS.md:1', 'AGENTS.md:2', 'CLAUDE.md:1']}])

    def test_each_kind_is_judged_on_its_own_and_a_shared_line_counts_for_both(self):
        root = self.box.project('kinds')
        write(root / 'AGENTS.md', 'Lint with `ruff check .`.\nBuild with `make build`.\nCheck tests and lint: `tox`.\n')
        write(root / '.github/copilot-instructions.md', 'Lint with `flake8`.\nBuild with `make build`.\n')
        conflicts = self.box.inventory(root)['conflicts']
        self.assertEqual(conflicts, [{'kind': 'lint', 'commands': ['flake8', 'ruff check .', 'tox'],
                                      'sources': ['.github/copilot-instructions.md:1', 'AGENTS.md:1', 'AGENTS.md:3']}])

    def test_only_spans_that_look_like_commands_on_a_line_of_that_kind_count(self):
        root = self.box.project('spans')
        write(root / 'AGENTS.md', 'Keep the `tests/` directory tidy. Run `./run-tests.sh`, then ` pytest   -q `.\n'
              'Use `npm   test` and the `Makefile` for lint: `unknown-tool x`.\nNote: `npm run x` has no kind.\n')
        write(root / 'CLAUDE.md', 'Keep `tests/` tidy; testing is `pytest -q`; run `./run-tests.sh` and `npm test`.\n')
        data = self.box.inventory(root)
        self.assertEqual(data['conflicts'], [])
        write(root / 'CLAUDE.md', 'Keep `tests/` tidy; testing is `pytest -q`; run `./run-tests.sh`.\n')
        conflicts = self.box.inventory(root)['conflicts']
        self.assertEqual(conflicts, [{'kind': 'test', 'commands': ['./run-tests.sh', 'npm test', 'pytest -q'],
                                      'sources': ['AGENTS.md:1', 'AGENTS.md:1', 'AGENTS.md:2', 'CLAUDE.md:1',
                                                  'CLAUDE.md:1']}])

    def test_crlf_and_a_missing_final_newline_keep_the_line_numbers(self):
        root = self.box.project('crlf')
        write(root / 'AGENTS.md', 'First\r\nRun the tests with `pytest -q`.', None)
        write(root / 'CLAUDE.md', 'a\nb\nc\nRun the tests with `tox`.\r\n')
        conflicts = self.box.inventory(root)['conflicts']
        self.assertEqual(conflicts[0]['sources'], ['AGENTS.md:2', 'CLAUDE.md:4'])

    def test_lone_carriage_returns_end_lines_too(self):
        root = self.box.project('mac')
        write(root / 'AGENTS.md', 'First\rRun the tests with `pytest -q`.\r')
        write(root / 'CLAUDE.md', 'a\r\nb\rc\nRun the tests with `tox`.\n')
        conflicts = self.box.inventory(root)['conflicts']
        self.assertEqual(conflicts[0]['sources'], ['AGENTS.md:2', 'CLAUDE.md:4'])
        self.assertEqual(conflicts[0]['commands'], ['pytest -q', 'tox'])

    def test_every_supported_instruction_file_is_listed_as_present(self):
        root = self.box.project('files')
        names = ['AGENTS.md', 'CLAUDE.md', 'GEMINI.md', '.github/copilot-instructions.md', '.cursorrules',
                 '.cursor/rules/style.mdc', '.cursor/rules/other.md', '.windsurfrules', '.windsurf/rules/style.md']
        ignored = ['.cursor/rules/notes.txt', '.cursor/rules/deep/nested.mdc', '.windsurf/rules/style.mdc',
                   '.windsurf/rules/deep/nested.md', 'docs/AGENTS.md', 'agents.md']
        for name in names + ignored:
            write(root / name, 'Be brief.\n')
        data = self.box.inventory(root)
        self.assertEqual({entry['path'] for entry in data['instructions']}, set(names))
        self.assertEqual({entry['status'] for entry in data['instructions']}, {'present'})
        self.assertEqual(len(data['instructions']), len(names))


class DeclaredCommands(Case):
    def test_sources_point_at_the_exact_line_even_with_repeated_text(self):
        root = self.box.project('repeat')
        write(root / 'package.json', '{\n  "name": "repeat",\n  "version": "1.0.0",\n  "scripts": {\n'
              '    "pretest": "npm run lint",\n    "test": "node --test",\n    "lint": "node --test",\n'
              '    "serve": "serve-docs ."\n  },\n  "other": {"test": "node --test"}\n}\n')
        write(root / 'Makefile', '.PHONY: check\nCC := cc\ncheck:\n\t@echo checking\n\t-./run-checks.sh --fast\n'
              '\t# only a note\nOTHER := 1\n\tstray words\n\nbuild: check\n\t+tsc\n\n\t\n')
        write(root / '.github/workflows/ci.yaml', 'name: ci\non: push\njobs:\n  a:\n    steps:\n'
              '      - name: tests\n        run: "python3 -m unittest"\n      - run: \'make lint\'\n'
              '      - run: echo "hi" && echo \'there\'\n      - run: |\n          echo one\n          echo two\n'
              '      - run: >-\n          echo three\n')
        write(root / '.github/workflows/sub/nested.yml', 'jobs:\n  b:\n    steps:\n      - run: echo nested\n')
        write(root / '.github/workflows/notes.txt', 'run: echo not-a-workflow\n')
        data = self.box.inventory(root, audited=True)
        entries = data['commands']
        for entry in entries:
            self.assertIn(entry['command'], line_of(root, entry['source']), entry)
            self.assertIs(entry['observed'], False)
        self.assertEqual(self.commands(data), {
            ('npm run lint', 'package.json:5', 'lint'), ('node --test', 'package.json:6', 'test'),
            ('node --test', 'package.json:7', 'lint'), ('serve-docs .', 'package.json:8', 'other'),
            ('echo checking', 'Makefile:4', 'other'), ('./run-checks.sh --fast', 'Makefile:5', 'other'),
            ('tsc', 'Makefile:11', 'build'), ('stray words', 'Makefile:8', 'other'),
            ('python3 -m unittest', '.github/workflows/ci.yaml:7', 'test'), ('make lint', '.github/workflows/ci.yaml:8', 'lint'),
            ('echo "hi" && echo \'there\'', '.github/workflows/ci.yaml:9', 'other')})
        inputs = {e['reason'] for e in data['unknowns'] if e['category'] == 'ci-commands'}
        self.assertEqual(inputs, {'.github/workflows/ci.yaml:10 holds a multi-line run block that is not parsed',
                                  '.github/workflows/ci.yaml:13 holds a multi-line run block that is not parsed'})
        self.assertFalse(self.box.ran())
        self.assertEqual(self.box.violations, [])

    def test_the_name_decides_the_kind_before_the_command_text_does(self):
        root = self.box.project('kinds')
        write(root / 'package.json', '{\n"scripts": {"build": "pytest", "test:unit": "make", "ci": "npm run lint && jest",\n'
              '"fmt": "prettier", "compile-all": "make"}}\n')
        data = self.box.inventory(root)
        self.assertEqual({(c['command'], c['kind']) for c in data['commands']},
                         {('pytest', 'build'), ('make', 'test'), ('make', 'build'), ('npm run lint && jest', 'test'),
                          ('prettier', 'other')})
        self.assertEqual({c['source'] for c in data['commands']}, {'package.json:2', 'package.json:3'})

    def test_a_script_is_cited_in_the_scripts_section_not_where_the_same_pair_appears_earlier(self):
        root = self.box.project('earlier')
        write(root / 'package.json', '{\n  "config": {"test": "jest"},\n  "scripts": {\n    "test": "jest"\n  }\n}\n')
        data = self.box.inventory(root)
        self.assertEqual(self.commands(data), {('jest', 'package.json:4', 'test')})

    def test_no_commands_is_an_unknown_not_an_empty_success(self):
        root = self.box.project('docs-only')
        write(root / 'README.md', 'Just prose.\n')
        data = self.box.inventory(root)
        self.assertEqual(data['commands'], [])
        self.assertEqual({e['category'] for e in data['unknowns']} & {'commands', 'stack'}, {'commands', 'stack'})

    def test_every_makefile_spelling_is_read(self):
        root = self.box.project('spellings')
        write(root / 'GNUmakefile', 'test:\n\tnox\n')
        data = self.box.inventory(root)
        self.assertEqual(self.commands(data), {('nox', 'GNUmakefile:2', 'test')})

    def test_a_crlf_makefile_keeps_clean_commands(self):
        root = self.box.project('windows')
        write(root / 'Makefile', 'test:\r\n\tpytest -q\r\n')
        data = self.box.inventory(root)
        self.assertEqual(self.commands(data), {('pytest -q', 'Makefile:2', 'test')})


class Generated(Case):
    def test_attributes_and_ignored_output_directories_are_the_only_evidence(self):
        root = self.box.project('generated')
        write(root / '.gitattributes', '# linguist-generated\n*.lock linguist-generated\ndocs/api/** linguist-generated=true text\n'
              'gen.py text linguist-generated=false\nold.py -linguist-generated\nzero.py linguist-generated=0\n'
              'empty.py linguist-generated=\nnotes.md linguist-vendored # linguist-generated\n'
              'inline.py linguist-generated # a comment\n')
        write(root / '.gitignore', 'dist/\n/build\n**/out\ncoverage/*\ntarget/**\n!htmlcov\n#site\n.next\n.nuxt/x\n'
              'cache\nnot-here/\n')
        for name in ('dist', 'build', 'out', 'coverage', 'target', 'htmlcov', 'site', '.next', '.nuxt', 'cache', 'docs'):
            write(root / name / 'file.txt', 'x\n')
        data = self.box.inventory(root)
        self.assertEqual({(e['path'], e['evidence']) for e in data['generated']},
                         {('*.lock', '.gitattributes:2'), ('docs/api/**', '.gitattributes:3'),
                          ('inline.py', '.gitattributes:9'), ('dist/', '.gitignore:1'), ('build/', '.gitignore:2'),
                          ('out/', '.gitignore:3'), ('coverage/', '.gitignore:4'), ('target/', '.gitignore:5'),
                          ('.next/', '.gitignore:8')})
        self.assertEqual(len(data['generated']), 9)

    def test_an_ignored_secret_file_and_an_unignored_output_directory_are_not_generated(self):
        root = self.box.project('plain')
        write(root / '.gitignore', '.env\nnode_modules/\n')
        write(root / '.env', 'x\n', 0o600)
        write(root / 'dist/a.js', 'x\n')
        data = self.box.inventory(root)
        self.assertEqual(data['generated'], [])


class Integrations(Case):
    def test_every_supported_configuration_is_read_and_minified_json_is_found_on_line_one(self):
        root = self.box.project('configs')
        write(root / '.mcp.json', '{"mcpServers": {"alpha": {"command": "x"}, "beta": {"command": "y"}}}')
        write(root / '.cursor/mcp.json', '{\n"mcpServers": {\n"gamma": {}\n}\n}\n')
        write(root / '.vscode/mcp.json', '{"servers": {"delta": {"command": "z"}}}\n')
        write(root / '.claude/settings.json', '{"mcpServers": {"epsilon": {}}, "hooks": {"Stop": [], "PreToolUse": []}}\n')
        write(root / '.claude/settings.local.json', '{"hooks": {"Notification": []}}\n')
        write(root / '.codex/hooks.json', '{"hooks": {"SessionStart": []}}\n')
        write(root / '.cursor/hooks.json', '{"hooks": {"beforeShell": []}}\n')
        write(root / '.gemini/settings.json', '{"mcpServers": {"zeta": {}}, "hooks": {"AfterTool": []}}\n')
        write(root / '.github/workflows/build.yaml', 'jobs: {}\n')
        write(root / '.github/workflows/sub/x.yml', 'jobs: {}\n')
        write(root / '.github/workflows/readme.md', 'x\n')
        data = self.box.inventory(root)
        found = {(e['kind'], e['name'], e['source']) for e in data['integrations'] if e['kind'] != 'harness'}
        self.assertEqual(found, {
            ('ci', '.github/workflows/build.yaml', '.github/workflows/build.yaml'),
            ('mcp', 'alpha', '.mcp.json:1'), ('mcp', 'beta', '.mcp.json:1'), ('mcp', 'gamma', '.cursor/mcp.json:3'),
            ('mcp', 'delta', '.vscode/mcp.json:1'), ('mcp', 'epsilon', '.claude/settings.json:1'),
            ('mcp', 'zeta', '.gemini/settings.json:1'), ('hooks', 'Stop', '.claude/settings.json:1'),
            ('hooks', 'PreToolUse', '.claude/settings.json:1'), ('hooks', 'Notification', '.claude/settings.local.json:1'),
            ('hooks', 'SessionStart', '.codex/hooks.json:1'), ('hooks', 'beforeShell', '.cursor/hooks.json:1'),
            ('hooks', 'AfterTool', '.gemini/settings.json:1')})

    def test_a_name_is_found_after_its_section_key_not_before_it(self):
        root = self.box.project('order')
        write(root / '.claude/settings.json', '{\n  "permissions": {"Stop": "allow"},\n  "hooks": {\n    "Stop": []\n  }\n}\n')
        data = self.box.inventory(root)
        self.assertEqual({(e['name'], e['source']) for e in data['integrations'] if e['kind'] == 'hooks'},
                         {('Stop', '.claude/settings.json:4')})

    def test_a_name_that_is_escaped_in_the_file_cites_the_line_of_its_section(self):
        root = self.box.project('escaped')
        write(root / '.mcp.json', '{\n  "other": 1,\n  "mcpServers": {\n    "gr\\u0061ft": {}\n  }\n}\n')
        data = self.box.inventory(root)
        self.assertEqual({(e['name'], e['source']) for e in data['integrations'] if e['kind'] == 'mcp'},
                         {('graft', '.mcp.json:3')})

    def test_a_harness_is_named_by_its_directory_or_its_file(self):
        root = self.box.project('harnesses')
        for name in ('.codex/a', '.cursor/a', '.gemini/a', '.windsurf/a', '.agents/a', '.claude/a'):
            write(root / name, 'x\n')
        for name in ('.cursorrules', '.windsurfrules', '.github/copilot-instructions.md'):
            write(root / name, 'x\n')
        data = self.box.inventory(root)
        self.assertEqual({(e['name'], e['source']) for e in data['integrations'] if e['kind'] == 'harness'},
                         {('claude-code', '.claude'), ('codex', '.codex'), ('cursor', '.cursor'), ('cursor', '.cursorrules'),
                          ('gemini-cli', '.gemini'), ('windsurf', '.windsurf'), ('windsurf', '.windsurfrules'),
                          ('github-copilot', '.github/copilot-instructions.md'), ('agents', '.agents')})

    def test_a_directory_named_like_a_file_marker_is_not_that_file(self):
        root = self.box.project('lookalike')
        write(root / '.github/workflows/x.yml/inner.txt', 'x\n')
        data = self.box.inventory(root)
        self.assertEqual([e for e in data['integrations'] if e['kind'] == 'ci'], [])


class Receipts(Case):
    def setUp(self):
        super().setUp()
        self.root = self.box.project('timed')

    def test_durations_come_from_the_receipt_and_are_exact(self):
        path = self.box.receipt([
            {'path': 'eval/tests/fast', 'start': '2026-12-14T19:12:03.000000+00:00', 'end': '2026-12-14T19:12:13.500000+00:00', 'exit': 0},
            {'path': 'eval/tests/slow', 'start': '2026-12-14T19:12:13.500000+00:00', 'end': '2026-12-14T19:12:16+00:00', 'exit': 1}])
        data = self.box.inventory(self.root, '--receipt', str(path))
        self.assertEqual({(e['name'], e['seconds'], e['exit'], e['source']) for e in data['durations']},
                         {('eval/tests/fast', 10.5, 0, str(path)), ('eval/tests/slow', 2.5, 1, str(path))})
        self.assertNotIn('durations', {entry['category'] for entry in data['unknowns']})

    def test_two_receipts_each_contribute_their_suites(self):
        one = self.box.receipt([{'path': 'a', 'start': '2026-12-14T10:00:00+00:00', 'end': '2026-12-14T10:00:01+00:00', 'exit': 0}])
        two = self.box.receipt([{'path': 'b', 'start': '2026-12-14T10:00:00+00:00', 'end': '2026-12-14T10:01:00+00:00', 'exit': 0}])
        data = self.box.inventory(self.root, '--receipt', str(one), '--receipt', str(two))
        self.assertEqual({(e['name'], e['seconds'], e['source']) for e in data['durations']},
                         {('a', 1.0, str(one)), ('b', 60.0, str(two))})

    def test_zone_suffixes_and_offsets_are_compared_as_instants(self):
        path = self.box.receipt([
            {'path': 'zulu', 'start': '2026-12-14T10:00:00Z', 'end': '2026-12-14T10:00:07.250Z', 'exit': 0},
            {'path': 'mixed', 'start': '2026-12-14T10:00:00Z', 'end': '2026-12-14T10:00:04+00:00', 'exit': 0},
            {'path': 'offset', 'start': '2026-12-14T12:00:00+02:00', 'end': '2026-12-14T10:00:10+00:00', 'exit': 2},
            {'path': 'naive', 'start': '2026-12-14T10:00:00', 'end': '2026-12-14T10:00:03', 'exit': 0},
            {'path': 'instant', 'start': '2026-12-14T10:00:00Z', 'end': '2026-12-14T10:00:00Z', 'exit': 0}])
        data = self.box.inventory(self.root, '--receipt', str(path))
        self.assertEqual({e['name']: (e['seconds'], e['exit']) for e in data['durations']},
                         {'zulu': (7.25, 0), 'mixed': (4.0, 0), 'offset': (10.0, 2), 'naive': (3.0, 0), 'instant': (0.0, 0)})

    def test_a_receipt_with_no_suites_leaves_durations_unknown(self):
        data = self.box.inventory(self.root, '--receipt', str(self.box.receipt([])))
        self.assertEqual(data['durations'], [])
        self.assertIn('durations', {entry['category'] for entry in data['unknowns']})


class InvalidInvocation(Case):
    def setUp(self):
        super().setUp()
        self.root = self.box.project('valid')
        write(self.root / 'AGENTS.md', 'Run `pytest -q`.\n')
        self.good = {'path': 'a', 'start': '2026-12-14T10:00:00+00:00', 'end': '2026-12-14T10:00:01+00:00', 'exit': 0}

    def test_a_malformed_receipt_exits_2_with_no_partial_output(self):
        bad = self.box.top / 'receipts/bad.json'
        write(bad, 'not json\n')
        self.refused(['--root', str(self.root), '--receipt', str(bad)], 'not JSON')
        (self.box.top / 'receipts/binary.json').write_bytes(b'\xff\xfe')
        self.refused(['--root', str(self.root), '--receipt', str(self.box.top / 'receipts/binary.json')], 'not JSON')

    def test_a_receipt_that_is_not_a_registry_result_exits_2(self):
        bad = {'path': 'a', 'start': 'x', 'end': 'y', 'exit': 0}
        shapes = [[], {'suites': 3}, {'tests': 4}, {'suites': [3]}, {'suites': ['a']}, {'suites': [{'path': 'a'}]},
                  {'suites': [dict(self.good, path=3)]}, {'suites': [dict(self.good, exit=True)]},
                  {'suites': [dict(self.good, exit='0')]}, {'suites': [dict(self.good, exit=None)]},
                  {'suites': [bad]}, {'suites': [dict(self.good, start=None)]}, {'suites': [dict(self.good, end=7)]},
                  {'suites': [dict(self.good, start='2026-12-14T10:00:05+00:00')]},
                  {'suites': [dict(self.good, start='2026-12-14T10:00:00Z', end='2026-12-14T10:00:01')]},
                  {'suites': [self.good, dict(self.good, exit='no')]}]
        for index, shape in enumerate(shapes):
            path = self.box.top / ('receipts/shape%d.json' % index)
            write(path, json.dumps(shape))
            with self.subTest(shape=shape):
                self.refused(['--root', str(self.root), '--receipt', str(path)], 'suite-registry')

    def test_a_missing_receipt_a_directory_receipt_and_a_sensitive_receipt_exit_2(self):
        self.refused(['--root', str(self.root), '--receipt', str(self.box.top / 'receipts/absent.json')], 'unreadable')
        self.refused(['--root', str(self.root), '--receipt', str(self.box.top / 'receipts')], 'unreadable')
        sensitive = self.box.top / 'receipts/secret-results.json'
        write(sensitive, json.dumps({'suites': [self.good]}))
        self.box.forbid[:] = [str(sensitive)]
        result = self.box.run(['--root', str(self.root), '--receipt', str(sensitive)], audited=True)
        self.assertEqual((result.returncode, result.stdout), (2, ''))
        self.assertIn('sensitive', result.stderr)
        self.assertEqual(self.box.violations, [])

    def test_a_missing_root_and_a_file_as_root_exit_2(self):
        self.refused(['--root', str(self.box.top / 'absent')], 'root')
        self.refused(['--root', str(self.root / 'AGENTS.md')], 'root')

    def test_bad_arguments_exit_2_and_help_is_not_a_success(self):
        self.refused([], '--root')
        self.refused(['--root'])
        self.refused(['--root', str(self.root), '--unknown'])
        self.refused(['--root', str(self.root), '-h'])
        self.refused(['--help'])

    def test_one_bad_receipt_among_good_ones_prints_nothing(self):
        good = self.box.receipt([self.good])
        bad = self.box.top / 'receipts/bad.json'
        write(bad, '{"suites": [1]}')
        self.refused(['--root', str(self.root), '--receipt', str(good), '--receipt', str(bad)])


class SurfaceAndDocumentation(unittest.TestCase):
    def test_the_script_has_no_spawn_network_or_write_surface(self):
        tree = ast.parse(SCRIPT.read_text(encoding='utf-8'))
        banned = {'subprocess', 'socket', 'urllib', 'http', 'ftplib', 'smtplib', 'asyncio', 'multiprocessing', 'ctypes', 'pty', 'ssl'}
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split('.')[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split('.')[0])
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'open':
                modes = [arg.value for arg in node.args[1:2] if isinstance(arg, ast.Constant)]
                self.assertFalse(any(set(str(mode)) & set('wax+') for mode in modes))
            elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == 'os':
                self.assertNotIn(node.attr, {'system', 'popen', 'fork', 'remove', 'unlink', 'rename', 'replace', 'mkdir',
                                             'makedirs', 'rmdir', 'chmod', 'utime', 'truncate', 'symlink', 'link'})
                self.assertFalse(node.attr.startswith(('exec', 'spawn')), node.attr)
        self.assertEqual(imported & banned, set())

    def test_the_route_row_is_the_fixed_text_after_the_migrate_row(self):
        lines = INVOCATION.read_text(encoding='utf-8').splitlines()
        self.assertEqual(lines.count(ROUTE), 1)
        index = lines.index(ROUTE)
        self.assertTrue(lines[index - 1].startswith('| `migrate`, `upgrade` |'))

    def test_the_guide_names_the_script_its_arguments_and_exit_codes(self):
        text = GUIDE.read_text(encoding='utf-8')
        for needle in ('scripts/project_inventory.py', '--root', '--receipt', 'tackle-project-inventory/1', 'Exit 0', 'Exit 2'):
            self.assertIn(needle, text)

    def test_the_scripts_manifest_lists_the_script(self):
        self.assertRegex(SCRIPTS_README.read_text(encoding='utf-8'),
                         r'\| \[project_inventory\.py\]\(project_inventory\.py\) \| `[0-9a-f]{64}` \|')

    def test_the_root_readme_lists_the_request(self):
        text = ROOT_README.read_text(encoding='utf-8')
        self.assertRegex(text, r'\| “prepare the project”[^\n]*\|')


if __name__ == '__main__':
    unittest.main()
