"""A failed cleanliness check keeps the exact Git status output that decided it.

Guarantee: every cleanliness fact of the release controller and `release_support.require_candidate` run
`git status --porcelain=v1 -z` once, decide from that output and keep that same output (receipt file, fact value
or exception text), so a dirty path is named, a rename keeps both names, and no second query can disagree.
Concrete fault: a check that stores one status output and decides with a second query, or discards the output
and reports only that the tree is not clean.
Consumer: the release controller phases and the six release tools that call `require_candidate`.
Valid alternative: a clean tree passes with an empty receipt, the exception type, message prefix and return
value of `require_candidate` stay as they were, and head drift still reports before any status query.
Each case builds a disposable repository; a stub `git` on PATH counts status calls and passes everything else
to the real Git.
"""
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[5]
_HELPER = importlib.util.spec_from_file_location('release_identity_fixture', Path(__file__).with_name('test_release_identity.py'))
helper = importlib.util.module_from_spec(_HELPER)
_HELPER.loader.exec_module(helper)
_SUPPORT = importlib.util.spec_from_file_location('release_support_under_test', ROOT / 'maintaining/release/release_support.py')
support = importlib.util.module_from_spec(_SUPPORT)
_SUPPORT.loader.exec_module(support)

STUB = '''#!/bin/sh
case " $* " in
  *" status "*)
    echo "$*" >> "$STUB_LOG"
    if [ "$STUB_MODE" = lie ] && [ "$(wc -l < "$STUB_LOG" | tr -d ' ')" = 1 ]; then printf ' M injected.txt\\0'; fi
    if [ "$STUB_MODE" = lie ]; then exit 0; fi;;
esac
exec "$REAL_GIT" "$@"
'''
PREFIX = 'candidate worktree is not clean'


def sealed(case):
    fixture = helper.Fixture(case)
    fixture.commit()
    fixture.seal()
    return fixture


class StatusDiagnostics(unittest.TestCase):
    def receipt(self, fixture, name='status-clean-checkout.txt'):
        return (fixture.out('preflight') / name).read_bytes()

    def dirty_preflight(self, fixture, expected_raw, shown):
        result = fixture.run('preflight')
        self.assertEqual(result.returncode, 1, helper.output(result))
        fact = fixture.facts('preflight')['clean checkout']
        self.assertIs(fact['met'], False)
        self.assertEqual(self.receipt(fixture), expected_raw)
        for text in shown:
            self.assertIn(text, fact['value'])
        self.assertTrue(all(item['met'] for name, item in fixture.facts('preflight').items() if name != 'clean checkout'))

    def test_clean_tree(self):
        fixture = sealed(self)
        result = fixture.run('preflight')
        self.assertEqual(result.returncode, 0, helper.output(result))
        self.assertTrue(fixture.facts('preflight')['clean checkout']['met'])
        self.assertEqual(self.receipt(fixture), b'')

    def test_modified(self):
        fixture = sealed(self)
        (fixture.repo / 'CHANGELOG.md').write_text('changed\n')
        self.dirty_preflight(fixture, b' M CHANGELOG.md\0', [' M CHANGELOG.md'])

    def test_new_path(self):
        fixture = sealed(self)
        (fixture.repo / 'xcrun_db').write_text('x\n')
        self.dirty_preflight(fixture, b'?? xcrun_db\0', ['?? xcrun_db'])

    def test_renamed_both_names(self):
        fixture = sealed(self)
        fixture.git('mv', 'README.md', 'README-moved.md')
        self.dirty_preflight(fixture, b'R  README-moved.md\0README.md\0', ['README-moved.md', 'README.md'])

    def stub_environment(self, root, mode):
        bin_dir = root / 'bin'
        bin_dir.mkdir(exist_ok=True)
        stub = bin_dir / 'git'
        stub.write_text(STUB)
        stub.chmod(0o755)
        log = root / 'status-calls.log'
        log.write_text('')
        return log, {'PATH': str(bin_dir) + os.pathsep + os.environ['PATH'], 'STUB_LOG': str(log),
                     'STUB_MODE': mode, 'REAL_GIT': shutil.which('git')}

    def test_single_query(self):
        """The stub reports a dirty tree on its first status call and a clean one afterwards.

        A check that stores one output and decides with a second query would disagree with itself.
        """
        fixture = sealed(self)
        log, env = self.stub_environment(fixture.root, 'lie')
        result = fixture.run('preflight', env=env)
        self.assertEqual(result.returncode, 1, helper.output(result))
        self.assertEqual(len(log.read_text().splitlines()), 1)
        fact = fixture.facts('preflight')['clean checkout']
        self.assertIs(fact['met'], False)
        self.assertEqual(self.receipt(fixture), b' M injected.txt\0')
        self.assertIn(' M injected.txt', fact['value'])

    def call(self, fixture, candidate=None, receipt=None, mode='count'):
        log, env = self.stub_environment(fixture.root, mode)
        with mock.patch.dict(os.environ, {**fixture.env, **env}):
            try:
                value = support.require_candidate(fixture.repo, candidate or fixture.git('rev-parse', 'HEAD'),
                                                  receipt=receipt)
                error = None
            except ValueError as raised:
                value, error = None, raised
        return value, error, len(log.read_text().splitlines())

    def test_require_candidate_clean(self):
        fixture = sealed(self)
        receipt = fixture.root / 'receipt-clean'
        value, error, calls = self.call(fixture, receipt=receipt)
        self.assertIsNone(error)
        self.assertEqual(value, fixture.repo.resolve())
        self.assertEqual(calls, 1)
        self.assertEqual((receipt / 'git-status.txt').read_bytes(), b'')
        value, error, _ = self.call(fixture)
        self.assertEqual(value, fixture.repo.resolve())

    def test_require_candidate_dirty(self):
        cases = {
            'modified': (lambda f: (f.repo / 'CHANGELOG.md').write_text('changed\n'), b' M CHANGELOG.md\0', [' M CHANGELOG.md']),
            'new': (lambda f: (f.repo / 'xcrun_db').write_text('x\n'), b'?? xcrun_db\0', ['?? xcrun_db']),
            'renamed': (lambda f: f.git('mv', 'README.md', 'README-moved.md'), b'R  README-moved.md\0README.md\0',
                        ['README-moved.md', 'README.md']),
        }
        for name, (dirty, raw, shown) in cases.items():
            with self.subTest(name):
                fixture = sealed(self)
                dirty(fixture)
                receipt = fixture.root / 'receipt-dirty'
                value, error, calls = self.call(fixture, receipt=receipt)
                self.assertIsInstance(error, ValueError)
                self.assertTrue(str(error).startswith(PREFIX), str(error))
                for text in shown:
                    self.assertIn(text, str(error))
                self.assertEqual((receipt / 'git-status.txt').read_bytes(), raw)
                self.assertEqual(calls, 1)
                _, without, _ = self.call(fixture)
                self.assertTrue(str(without).startswith(PREFIX))
                for text in shown:
                    self.assertIn(text, str(without))

    def test_require_candidate_drift(self):
        fixture = sealed(self)
        receipt = fixture.root / 'receipt-drift'
        (fixture.repo / 'xcrun_db').write_text('x\n')
        value, error, calls = self.call(fixture, candidate='0' * 40, receipt=receipt)
        self.assertEqual(str(error), 'candidate HEAD drift')
        self.assertEqual(calls, 0)
        self.assertFalse(receipt.exists())

    def test_require_candidate_caller(self):
        fixture = sealed(self)
        (fixture.repo / 'CHANGELOG.md').write_text('changed\n')
        result = subprocess.run(
            [sys.executable, '-I', '-B', str(ROOT / 'maintaining/release/verify_release_notes.py'), '--config', str(fixture.config),
             '--repo', str(fixture.repo), '--workspace', str(fixture.workspace), '--candidate', fixture.git('rev-parse', 'HEAD'),
             '--records', str(fixture.root / 'notes-out'), '--version', '2.3.4'],
            cwd=fixture.root, env=fixture.env, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(PREFIX, result.stderr)
        self.assertIn(' M CHANGELOG.md', result.stderr)


if __name__ == '__main__':
    unittest.main()
