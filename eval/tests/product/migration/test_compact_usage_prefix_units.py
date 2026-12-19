"""Fast unit checks of the usage-prefix record, its sealing and its command in skills/tackle/scripts/migrate/compact.py,
and of `main`, which registers the command, on in-memory file maps, stubs and one small temporary git repository."""
import contextlib
import hashlib
import importlib.util
import io
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from maintaining.install_root import current_root

SPEC = importlib.util.spec_from_file_location('tackle_usage_prefix_units', current_root(ROOT) / 'scripts/migrate/compact.py')
compact = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(compact)

PREFIX = b'| Run ID | x |\n| a | b |\n'
LEDGER = PREFIX + b'| later | row |\n'
COMMIT = '5f0c1e2d3a4b5c6d7e8f90a1b2c3d4e5f6a7b8c9'
PATH = 'docs/plans/demo/resource-usage.md'


def blob(data):
    return hashlib.sha1(b'blob %d\x00' % len(data) + data).hexdigest()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def values(prefix=PREFIX, commit=COMMIT, path=PATH, decision='D' '-07'):
    return {'Schema': 'tackle-usage-prefix/1', 'Ledger': 'resource-usage.md', 'Bytes': str(len(prefix)), 'SHA-256': sha(prefix),
            'Evidence': commit + ' ' + path, 'Git blob': blob(prefix), 'Decision': decision}


def record(value):
    return ''.join('%s: %s\n' % (key, value[key]) for key, _ in compact._PREFIX_LINES).encode()


def approval(value):
    return 'Approved usage prefix: resource-usage.md %s bytes sha256 %s (adoption commit %s, %s).' % (
        value['Bytes'], value['SHA-256'], *value['Evidence'].split(' '))


def decisions(value, heading='## D' '-07 · Approve the prefix · ✅ active · 2026-12-18', body=None):
    return ('# Decisions\n\n## D' '-06 · Other · active\n\n%s\n\n%s\n\n%s\n\n## D' '-08 · Later · active\n\nNothing.\n'
            % (approval(value), heading, approval(value) if body is None else body)).encode()


def fenced(text, value=None):
    value = value or values()
    return {'resource-usage.md': LEDGER, 'resource-usage.prefix': record(value), 'decisions.md': text.encode()}


def ws(value=None, ledger=LEDGER, **kw):
    value = value or values()
    return {'resource-usage.md': ledger, 'resource-usage.prefix': record(value), 'decisions.md': decisions(value, **kw)}


class RecordTests(unittest.TestCase):
    def reason(self, files):
        return compact._usage_prefix_record(files)[1]

    def test_a_record_is_valid_only_for_the_sealed_bytes_and_an_active_approving_decision(self):
        value = values()
        self.assertEqual(compact._usage_prefix_record(ws()), (value, None))
        self.assertEqual(compact._usage_prefix_record({'resource-usage.md': LEDGER}), (None, None))
        self.assertEqual(compact._usage_prefix_record(ws(ledger=PREFIX))[1], None)
        good = record(value)
        lines = good.split(b'\n')
        for name, data in (('no final LF', good[:-1]), ('not UTF-8', good.replace(b'Ledger: ', b'Ledger: \xff')), ('extra line', good + b'Extra: x\n'), ('missing line', b'\n'.join(lines[1:])),
                           ('CRLF', good.replace(b'\n', b'\r\n')), ('blank', b'')):
            self.assertEqual(self.reason(dict(ws(), **{'resource-usage.prefix': data})), 'malformed', name)
        for index, wrong in enumerate((b'Schema: tackle-usage-prefix/2', b'Ledger: usage.md', b'Bytes: 012', b'SHA-256: ' + b'A' * 64,
                                       b'Evidence: ' + COMMIT[:39].encode() + b' ' + PATH.encode(), b'Git blob: ' + b'0' * 41,
                                       b'Decision: D-x')):
            broken = b'\n'.join(lines[:index] + [wrong] + lines[index + 1:])
            self.assertEqual(self.reason(dict(ws(), **{'resource-usage.prefix': broken})), 'malformed', wrong)
        self.assertEqual(self.reason(dict(ws(), **{'resource-usage.prefix': good.replace(b'Bytes: ', b'Bytes:  ')})), 'malformed')
        self.assertEqual(self.reason(dict(ws(), **{'resource-usage.prefix': good.replace(b' ' + PATH.encode(), b'')})), 'malformed')
        long_value = dict(value, Bytes='9' * 20)
        self.assertEqual(self.reason(ws(long_value)), 'longer-than-ledger')
        self.assertEqual(self.reason(ws(dict(value, Bytes=str(len(LEDGER) + 1)))), 'longer-than-ledger')
        self.assertEqual(self.reason(ws(dict(value, Bytes=str(len(LEDGER))))), 'sha256-differs')
        self.assertEqual(self.reason(ws(dict(value, Bytes=str(len(PREFIX) - 1)))), 'not-at-line-boundary')
        self.assertEqual(self.reason({'resource-usage.prefix': record(value), 'decisions.md': decisions(value)}), 'longer-than-ledger')
        self.assertEqual(self.reason(ws(dict(value, **{'SHA-256': '0' * 64}))), 'sha256-differs')
        self.assertEqual(self.reason(ws(dict(value, **{'Git blob': '0' * 40}))), 'git-blob-differs')
        self.assertEqual(self.reason(ws(values(prefix=LEDGER), ledger=LEDGER)), None)

    def test_the_approval_needs_an_active_decision_that_holds_its_line(self):
        value = values()
        refused = {
            'no decisions': {'resource-usage.md': LEDGER, 'resource-usage.prefix': record(value)},
            'another id': ws(heading='## D' '-070 · Approve · ✅ active'),
            'superseded': ws(heading='## D' '-07 · Approve · active · Superseded by D' '-09'),
            'arrow': ws(heading='## D' '-07 · Approve · active ⤴'),
            'arrow segment': ws(heading='## D' '-07 · Approve · ⤴ · active'),
            'not active': ws(heading='## D' '-07 · Approve · proposed'),
            'active in title only': ws(heading='## D' '-07 active'),
            'rejecting': ws(body='Not approved: sha256 %s, adoption commit %s.' % (value['SHA-256'], COMMIT)),
            'heading only': ws(heading='## D' '-07 · ' + approval(value) + ' · active', body='See above.'),
            'other commit': ws(values(commit='1' * 40)) | {'decisions.md': decisions(value)},
            'other path': ws(values(path='other.md')) | {'decisions.md': decisions(value)},
            'line inside text': ws(body='Note: ' + approval(value)),
            'next heading': {'resource-usage.md': LEDGER, 'resource-usage.prefix': record(value),
                             'decisions.md': ('## D' '-07 · Approve · active\n\n## D' '-08 · x\n\n' + approval(value) + '\n').encode()},
            'fenced heading': fenced('## D' '-01 · Other · active\n\n```\n## D' '-07 · Approve · active\n\n' + approval(value) + '\n```\n'),
            'tilde fence': fenced('## D' '-01 · Other · active\n\n  ~~~~\n## D' '-07 · Approve · active\n' + approval(value) + '\n~~~~\n'),
            'fenced approval line': ws(body='```text\n' + approval(value) + '\n```'),
            'shorter fence does not close': ws(body='````\n```\n' + approval(value) + '\n````'),
            'fence with text does not close': ws(body='```\n``` x\n' + approval(value) + '\n```'),
            'unclosed fence': ws(body='~~~\n' + approval(value)),
        }
        for name, files in refused.items():
            self.assertEqual(self.reason(files), 'decision-does-not-quote-it', name)
        accepted = {
            'plain active': ws(heading='## D' '-07 · Approve · active'),
            'first segment': ws(heading='## D' '-07 · active · approve the prefix'),
            'tab after id': ws(heading='## D' '-07\t· Approve · active'),
            'spaced segment': ws(heading='## D' '-07 · Approve ·  ✅ active\t'),
            'indented line': ws(body='  ' + approval(value) + ' \t'),
            'CR line end': ws(body=approval(value) + '\r'),
            'second heading': {'resource-usage.md': LEDGER, 'resource-usage.prefix': record(value),
                               'decisions.md': ('## D' '-07 · Old · superseded by D' '-07\n\n## D' '-07 · Approve · active\n\n'
                                                + approval(value) + '\n').encode()},
            'fence closed before': ws(body='```\nexample\n```\n' + approval(value)),
            'longer close': ws(body='~~~\nexample\n~~~~~ \t\n' + approval(value)),
            'four-space indent is no fence': ws(body='    ```\n' + approval(value)),
            'two fence characters are no fence': ws(body='``\n' + approval(value)),
            'inline code is no fence': ws(body='`code` note\n' + approval(value)),
            'mixed marks are no fence': ws(body='`~~ note\n' + approval(value)),
            'a closing run of the other mark does not close': ws(body='~~~\n```\n~~~\n' + approval(value)),
        }
        for name, files in accepted.items():
            self.assertIsNone(self.reason(files), name)
        self.assertEqual(compact._approval_line(value), approval(value))

    def test_verify_checks_the_record_against_the_candidate_ledger(self):
        findings = compact._history_usage_prefix_findings
        expected = {'history.md': b'h\n', 'resource-usage.md': PREFIX}
        self.assertEqual(findings(expected, ws()), ['preserved-byte-prefix-drift:history.md'])
        self.assertEqual(findings(expected, dict(ws(), **{'history.md': b'h\nmore\n'})), [])
        self.assertEqual(findings(expected, {'history.md': b'x\n', 'resource-usage.md': b'other\n'}),
                         ['preserved-byte-prefix-drift:history.md', 'preserved-byte-prefix-drift:resource-usage.md'])
        self.assertEqual(findings({}, {}), [])
        self.assertEqual(findings({'resource-usage.md': PREFIX}, {}), ['preserved-byte-prefix-drift:resource-usage.md'])
        broken = dict(ws(dict(values(), **{'Git blob': '0' * 40})), **{'history.md': b'h\n'})
        self.assertEqual(findings(expected, broken), ['usage-prefix-invalid:git-blob-differs'])
        self.assertEqual(findings(expected, dict(ws(heading='## D' '-07 · x · superseded by D' '-08'), **{'history.md': b'h\n'})),
                         ['usage-prefix-invalid:decision-does-not-quote-it'])


class Lab:
    def __enter__(self):
        self.handle = tempfile.TemporaryDirectory()
        return Path(os.path.realpath(self.handle.name))

    def __exit__(self, *exc):
        self.handle.cleanup()


GIT_ENV = {'PATH': os.environ.get('PATH', '/usr/bin:/bin'), 'GIT_CONFIG_NOSYSTEM': '1', 'GIT_CONFIG_GLOBAL': os.devnull,
           'GIT_AUTHOR_NAME': 'fixture', 'GIT_AUTHOR_EMAIL': 'fixture@example.invalid', 'GIT_AUTHOR_DATE': '2026-10-01T00:00:00Z',
           'GIT_COMMITTER_NAME': 'fixture', 'GIT_COMMITTER_EMAIL': 'fixture@example.invalid', 'GIT_COMMITTER_DATE': '2026-10-01T00:00:00Z'}


def git(repo, *args):
    return subprocess.run(['git', '--no-optional-locks', '-C', str(repo), *args], capture_output=True, env=GIT_ENV, check=True).stdout


def repository(lab, data=PREFIX):
    repo = lab / 'repo'
    (repo / 'docs/plans/demo').mkdir(parents=True)
    (repo / PATH).write_bytes(data)
    (repo / 'docs/plans/demo/tail.md').write_bytes(b'no newline')
    git(repo, 'init', '-q')
    git(repo, 'add', '-A')
    git(repo, 'commit', '-q', '-m', 'adoption')
    return repo, git(repo, 'rev-parse', 'HEAD').decode().strip()


class SealingTests(unittest.TestCase):
    def pending(self, call):
        with self.assertRaises(compact.MigrationError) as caught:
            call()
        return type(caught.exception).__name__, str(caught.exception)

    def test_sealing_reads_only_the_git_object(self):
        with Lab() as lab:
            repo, commit = repository(lab)
            os.environ['GIT_DIR'] = str(lab / 'nowhere')
            try:
                self.assertEqual(compact._git(repo, 'rev-parse', 'HEAD'), (0, (commit + '\n').encode()))
                self.assertEqual(compact._git(repo, 'cat-file', '-t', 'f' * 40)[0] != 0, True)
                self.assertEqual(compact._sealed_prefix(repo, commit, PATH, LEDGER), (len(PREFIX), sha(PREFIX), blob(PREFIX)))
            finally:
                del os.environ['GIT_DIR']
            self.assertEqual(compact.GIT_TIMEOUT, 60)
            fake = lab / 'bin'
            fake.mkdir()
            (fake / 'git').write_text('#!/bin/sh\necho fake "$@"\n')
            (fake / 'git').chmod(0o755)
            path = os.environ['PATH']
            os.environ['PATH'] = str(fake) + os.pathsep + path
            try:
                self.assertEqual(compact._git(repo, 'status'), (0, ('fake --no-optional-locks -C %s status\n' % repo).encode()))
            finally:
                os.environ['PATH'] = path
            for args, expected in (
                    ((lab, commit, PATH, LEDGER), ('MigrationError', 'usage-prefix-needs-source-repository')),
                    ((repo, 'a' * 40, PATH, LEDGER), ('PendingError', 'usage-prefix-refused:commit-not-found')),
                    ((repo, 'HEAD', PATH, LEDGER), ('PendingError', 'usage-prefix-refused:commit-not-found')),
                    ((repo, blob(PREFIX), PATH, LEDGER), ('PendingError', 'usage-prefix-refused:commit-not-found')),
                    ((repo, commit, 'docs/plans/demo/none.md', LEDGER), ('PendingError', 'usage-prefix-refused:not-a-blob-at-commit')),
                    ((repo, commit, 'docs/plans/demo', LEDGER), ('PendingError', 'usage-prefix-refused:not-a-blob-at-commit')),
                    ((repo, commit, PATH, b'other' + LEDGER), ('PendingError', 'usage-prefix-refused:not-a-prefix')),
                    ((repo, commit, 'docs/plans/demo/tail.md', b'no newline and more'), ('PendingError', 'usage-prefix-refused:not-at-line-boundary'))):
                self.assertEqual(self.pending(lambda: compact._sealed_prefix(*args)), expected, args[1:3])
        with Lab() as lab:
            repo, commit = repository(lab, data=b'')
            self.assertEqual(self.pending(lambda: compact._sealed_prefix(repo, commit, PATH, LEDGER)),
                             ('PendingError', 'usage-prefix-refused:not-a-prefix'))
            real = compact._git
            target = blob(PREFIX)
            answers = {('rev-parse', '--verify', '--quiet', COMMIT + '^{commit}'): (0, (COMMIT + '\n').encode()),
                       ('rev-parse', '--verify', '--quiet', COMMIT + ':' + PATH): (0, (target + '\n').encode()),
                       ('cat-file', '-t', target): (0, b'blob\n'), ('cat-file', 'blob', target): (0, PREFIX)}
            for key, wrong, code in ((('cat-file', 'blob', target), (0, PREFIX + b'x'), 'blob-id-differs'),
                                     (('rev-parse', '--verify', '--quiet', COMMIT + '^{commit}'), (0, b'\xff\n'), 'commit-not-found'),
                                     (('rev-parse', '--verify', '--quiet', COMMIT + ':' + PATH), (0, b'\xff\n'), 'not-a-blob-at-commit'),
                                     (('cat-file', 'blob', target), (1, PREFIX), 'blob-id-differs'),
                                     (('cat-file', '-t', target), (0, b'tree\n'), 'not-a-blob-at-commit'),
                                     (('cat-file', '-t', target), (1, b'blob\n'), 'not-a-blob-at-commit'),
                                     (('rev-parse', '--verify', '--quiet', COMMIT + ':' + PATH), (1, (target + '\n').encode()), 'not-a-blob-at-commit'),
                                     (('rev-parse', '--verify', '--quiet', COMMIT + '^{commit}'), (1, (COMMIT + '\n').encode()), 'commit-not-found'),
                                     (None, None, None)):
                table = dict(answers)
                if key is not None:
                    table[key] = wrong
                compact._git = lambda repo, *arguments: table.get(arguments, (1, b''))
                try:
                    if key is None:
                        self.assertEqual(compact._sealed_prefix(repo, COMMIT, PATH, LEDGER), (len(PREFIX), sha(PREFIX), target))
                    else:
                        self.assertEqual(self.pending(lambda: compact._sealed_prefix(repo, COMMIT, PATH, LEDGER)),
                                         ('PendingError', 'usage-prefix-refused:' + code), key)
                finally:
                    compact._git = real


class Args:
    def __init__(self, **values):
        self.__dict__.update(values)


class CommandTests(unittest.TestCase):
    def workspace(self, lab, decision=True, ledger=LEDGER):
        root = lab / 'docs/plans/demo'
        root.mkdir(parents=True)
        (root / 'task-board.md').write_bytes(b'# Board\n\nSchema: tackle-workspace/5\n\n| Task | Status |\n|---|---|\n')
        (root / 'resource-usage.md').write_bytes(ledger)
        (root / 'decisions.md').write_bytes(decisions(values()) if decision else b'# Decisions\n')
        return root

    def run_main(self, argv, verdict='PASS'):
        out, err = io.StringIO(), io.StringIO()
        seen = []
        real_seal, real_row = compact._sealed_prefix, compact._run_lint_row
        compact._sealed_prefix = lambda repo, commit, path, ledger: seen.append((str(repo), commit, path, ledger)) or (len(PREFIX), sha(PREFIX), blob(PREFIX))
        outputs = {'PASS': (b'', 0), 'FAIL': (b'row16: x\n', 1), 'EXIT': (b'', 1)}
        compact._run_lint_row = lambda argv, cwd: (seen.append((argv, (Path(cwd) / 'docs/plans/demo/resource-usage.prefix').read_bytes()))
                                                   or (outputs[verdict][0], b'', outputs[verdict][1], None, False, None, 0, 0, 0))
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = compact.main(argv)
        finally:
            compact._sealed_prefix, compact._run_lint_row = real_seal, real_row
        return code, out.getvalue(), err.getvalue(), seen

    def args(self, root, repo, **change):
        values_ = {'--workspace': str(root), '--repo': str(repo), '--commit': COMMIT, '--path': PATH, '--decision': 'D' '-07'}
        values_.update(change)
        return ['usage-prefix'] + [part for item in values_.items() for part in item]

    def test_the_command_refuses_bad_arguments_and_writes_only_when_approved(self):
        with Lab() as lab:
            root, repo = self.workspace(lab), lab / 'repo'
            repo.mkdir()
            ledger = (root / 'resource-usage.md').read_bytes()
            code, out, err, seen = self.run_main(self.args(root, repo))
            text = record(values()).decode()
            self.assertEqual((code, out, err), (0, text + approval(values()) + '\n', ''))
            self.assertEqual(seen, [(str(repo), COMMIT, PATH, LEDGER)])
            self.assertFalse((root / 'resource-usage.prefix').exists())
            for change, message in (({'--commit': 'HEAD'}, 'invalid-usage-prefix-argument:Evidence'),
                                    ({'--commit': COMMIT.upper()}, 'invalid-usage-prefix-argument:Evidence'),
                                    ({'--commit': COMMIT[:39]}, 'invalid-usage-prefix-argument:Evidence'),
                                    ({'--path': '/abs.md'}, 'invalid-usage-prefix-argument:Evidence'),
                                    ({'--path': 'a b.md'}, 'invalid-usage-prefix-argument:Evidence'),
                                    ({'--path': ' a.md'}, 'invalid-usage-prefix-argument:Evidence'),
                                    ({'--path': 'docs/../x.md'}, 'invalid-usage-prefix-argument:Evidence'),
                                    ({'--path': '../x.md'}, 'invalid-usage-prefix-argument:Evidence'),
                                    ({'--decision': 'D-x'}, 'invalid-usage-prefix-argument:Decision'),
                                    ({'--decision': 'd' '-7'}, 'invalid-usage-prefix-argument:Decision'),
                                    ({'--workspace': str(lab / 'none')}, 'missing-workspace'),
                                    ({'--repo': str(lab / 'none')}, 'missing-repository'),
                                    ({'--repo': str(root / 'decisions.md')}, 'repository-must-be-directory'),
                                    ({'--workspace': str(root / 'decisions.md')}, 'workspace-must-be-directory')):
                code, out, err, seen = self.run_main(self.args(root, repo, **change))
                self.assertEqual((code, out, err, seen), (2, '', 'compact:' + message + '\n', []), change)
            self.assertEqual(self.run_main(self.args(root, repo, **{'--path': 'a..b.md'}))[0], 0)
            code, out, err, _ = self.run_main(self.args(root, repo, **{'--write': ''})[:-1])
            self.assertEqual((code, err), (0, ''))
            self.assertEqual((root / 'resource-usage.prefix').read_bytes(), record(values()))
            self.assertEqual(stat.S_IMODE((root / 'resource-usage.prefix').stat().st_mode), 0o644)
            self.assertEqual((root / 'resource-usage.md').read_bytes(), ledger)
            code, out, err, seen = self.run_main(self.args(root, repo, **{'--write': ''})[:-1])
            self.assertEqual((code, out, err, seen), (1, '', 'compact:usage-prefix-record-exists\n', []))
            self.assertEqual(self.run_main(self.args(root, repo))[0], 0)
        with Lab() as lab:
            root, repo = self.workspace(lab, decision=False), lab
            code, out, err, seen = self.run_main(self.args(root, repo))
            self.assertEqual((code, out), (0, record(values()).decode() + approval(values()) + '\n'))
            code, out, err, seen = self.run_main(self.args(root, repo, **{'--write': ''})[:-1])
            self.assertEqual((code, err, len(seen)), (1, 'compact:usage-prefix-refused:decision-does-not-quote-it\n', 1))
            self.assertFalse((root / 'resource-usage.prefix').exists())
        with Lab() as lab:
            root, repo = self.workspace(lab), lab
            for verdict in ('FAIL', 'EXIT'):
                code, out, err, seen = self.run_main(self.args(root, repo, **{'--write': ''})[:-1], verdict=verdict)
                self.assertEqual((code, err), (1, 'compact:failing-rows-outside-prefix\n'), verdict)
            install = Path(compact.__file__).resolve().parents[2]
            self.assertEqual(seen[1], ([sys.executable, '-I', str(install / 'scripts' / 'lint.py'), '--row', '16', 'demo'], record(values())))
            self.assertFalse((root / 'resource-usage.prefix').exists())
        with Lab() as lab:
            root, repo = self.workspace(lab, ledger=LEDGER.replace(b'| a |', b'| c |')), lab
            code, out, err, _ = self.run_main(self.args(root, repo))
            self.assertEqual((code, out, err), (1, '', 'compact:usage-prefix-refused:sha256-differs\n'))
        with Lab() as lab:
            root = lab / 'docs/plans/demo'
            root.mkdir(parents=True)
            (root / 'board.md').write_bytes(b'Schema: tackle-workspace/3\n')
            code, out, err, _ = self.run_main(self.args(root, lab))
            self.assertEqual((code, err), (2, 'compact:usage-prefix-requires-current-structure\n'))
            (root / 'board.md').unlink()
            (root / 'plan.md').write_bytes(b'Gate: Lite\n')
            (root / 'resource-usage.md').write_bytes(LEDGER)
            self.assertEqual(self.run_main(self.args(root, lab))[0], 0)


class MainTests(unittest.TestCase):
    COMMANDS = {'diagnose': ['--workspace', '--target', '--context', '--output'], 'prepare': ['--manifest', '--job'],
                'usage-prefix': ['--workspace', '--repo', '--commit', '--path', '--decision'],
                'verify': ['--job'], 'adopt': ['--job'], 'restore': ['--job']}
    FUNCTIONS = {'diagnose': '_cmd_diagnose', 'prepare': '_cmd_prepare', 'usage-prefix': '_cmd_usage_prefix',
                 'verify': '_cmd_verify', 'adopt': '_cmd_adopt', 'restore': '_cmd_restore'}

    def call(self, argv, behaviour):
        seen = []
        saved = {name: getattr(compact, name) for name in self.FUNCTIONS.values()}

        def stub(name):
            def run(args):
                seen.append((name, dict(vars(args))))
                return behaviour()
            return run
        for name in self.FUNCTIONS.values():
            setattr(compact, name, stub(name))
        err = io.StringIO()
        try:
            with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
                code = compact.main(argv)
        except SystemExit as exc:
            code = ('exit', exc.code)
            self.assertTrue(err.getvalue().startswith('usage: compact.py '), err.getvalue()[:80])
        finally:
            for name, value in saved.items():
                setattr(compact, name, value)
        return code, err.getvalue(), seen

    def test_main_dispatches_each_command_and_maps_its_errors_to_exits(self):
        with Lab() as lab:
            for command, options in self.COMMANDS.items():
                argv = [command] + [part for option in options for part in (option, str(lab))]
                code, err, seen = self.call(argv, lambda: 7)
                self.assertEqual((code, err), (7, ''), command)
                self.assertEqual(seen[0][0], self.FUNCTIONS[command])
                self.assertEqual({k: v for k, v in seen[0][1].items() if k not in {'run', 'command', 'write'}},
                                 {option[2:]: str(lab) for option in options}, command)
                self.assertEqual(seen[0][1]['command'], command)
                for missing in options:
                    short = [part for option in options if option != missing for part in (option, str(lab))]
                    self.assertEqual(self.call([command] + short, lambda: 7)[0], ('exit', 2), (command, missing))
            self.assertEqual(self.call(['usage-prefix'] + [p for o in self.COMMANDS['usage-prefix'] for p in (o, str(lab))] + ['--write'],
                                       lambda: 7)[2][0][1]['write'], True)
            self.assertEqual(self.call(['usage-prefix'] + [p for o in self.COMMANDS['usage-prefix'] for p in (o, str(lab))],
                                       lambda: 7)[2][0][1]['write'], False)
            self.assertEqual(self.call([], lambda: 7)[0], ('exit', 2))

            def raise_(exc):
                def run():
                    raise exc
                return run
            for command in ('diagnose', 'prepare', 'usage-prefix'):
                argv = [command] + [part for option in self.COMMANDS[command] for part in (option, str(lab))]
                self.assertEqual(self.call(argv, raise_(compact.PendingError('held')))[:2], (1, 'compact:held\n'))
                for exc in (compact.MigrationError('bad'), OSError('bad'), ValueError('bad'), KeyError('bad'), TypeError('bad'),
                            RuntimeError('bad')):
                    self.assertEqual(self.call(argv, raise_(exc))[:2], (2, 'compact:' + str(exc) + '\n'), (command, exc))
                with self.assertRaises(LookupError):
                    self.call(argv, raise_(LookupError('other')))
            for command in ('verify', 'adopt', 'restore'):
                argv = [command, '--job', str(lab)]
                self.assertEqual(self.call(argv, raise_(compact.PendingError('held')))[:2], (1, 'compact:existing-operation-conflict:held\n'))
                for exc in (compact.MigrationError('bad'), OSError('bad'), ValueError('bad'), KeyError('bad'), TypeError('bad'),
                            RuntimeError('bad')):
                    self.assertEqual(self.call(argv, raise_(exc))[:2], (1, 'compact:existing-operation-conflict:' + str(exc) + '\n'),
                                     (command, exc))
                with self.assertRaises(LookupError):
                    self.call(argv, raise_(LookupError('other')))
                for job, message in ((str(lab / 'none'), 'missing-job'), ('relative', 'job-must-be-canonical-absolute')):
                    code, err, seen = self.call([command, '--job', job], lambda: 7)
                    self.assertEqual((code, err, seen), (2, 'compact:' + message + '\n', []), (command, job))


if __name__ == '__main__':
    unittest.main()
