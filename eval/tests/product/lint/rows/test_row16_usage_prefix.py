"""Lint row 16 and the historical usage prefix: a `resource-usage.prefix` record exempts exactly the ledger's first N bytes
while their length, sha256 and git blob match it and an active owner decision quotes the sha256 and the adoption commit;
every later row is validated in full. Built on the `pass-full` fixture of test_lint_rows.py; ids are built at run time and
every ledger row is synthetic."""
import hashlib
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import test_lint_rows as base

SCRIPT = base.INSTALL / 'scripts/lint.py'
SLUG = base.SLUG
COMMIT = '5f0c1e2d3a4b5c6d7e8f90a1b2c3d4e5f6a7b8c9'
PATH = 'docs/plans/' + SLUG + '/resource-usage.md'
DECISION = 'D' '-67'
DELIMITER = '|---|---|---|---|---|---|---|---|---|---|---|---|---|---|\n'
# Rows written under an earlier vocabulary: a start and finish with an Outcome row 16 no longer accepts, and an unknown Event.
LEGACY = ('| 2026-09-17-s1/PLAN/Planner/1 | start | PLAN | Planner | Claude Code | frontier | claude-fable-5-1 | n/a | 2026-09-17T11:00:00Z | n/a | n/a | n/a | n/a | session transcript |\n'
          '| 2026-09-17-s1/PLAN/Planner/1 | finish | PLAN | Planner | Claude Code | frontier | claude-fable-5-1 | n/a | n/a | handoff-draft | n/a | n/a | lint rows run directly | session transcript |\n'
          '| 2026-09-18-s2/RUN/Executor/1 | checkpoint | PLAN | Executor | Claude Code | frontier | claude-fable-5-1 | n/a | n/a | n/a | n/a | n/a | n/a | session transcript |\n')


def rid(number):
    return 'r' + str(number)


def row(run, event, outcome, task=None, note='demo'):
    task = task or 'T' + '-01'
    return '| %s | %s | %s | Executor | demo | n/a | n/a | high | n/a | %s | n/a | n/a | n/a | %s |\n' % (
        run, event, task, outcome, note)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def blob(data):
    return hashlib.sha1(b'blob %d\x00' % len(data) + data).hexdigest()


def evidence(prefix, commit=COMMIT):
    return {'commit': commit, 'path': PATH, 'bytes': len(prefix), 'sha256': sha(prefix), 'blob': blob(prefix)}


def record_text(ev, decision=DECISION, ledger='resource-usage.md'):
    return ('Schema: tackle-usage-prefix/1\nLedger: %s\nBytes: %d\nSHA-256: %s\nEvidence: %s %s\nGit blob: %s\nDecision: %s\n'
            % (ledger, ev['bytes'], ev['sha256'], ev['commit'], ev['path'], ev['blob'], decision))


def approval_line(ev):
    return ('Approved usage prefix: resource-usage.md %d bytes sha256 %s (adoption commit %s, %s).'
            % (ev['bytes'], ev['sha256'], ev['commit'], ev['path']))


def decision_text(ev, decision=DECISION, status='✅ active', body=None):
    return '## %s · Approve the historical usage prefix (fixture) · %s · 2026-12-18\n\n%s\n' % (
        decision, status, approval_line(ev) if body is None else body)


class Row16UsagePrefixTests(unittest.TestCase):
    def workspace(self):
        """pass-full whose ledger starts with the legacy rows (the approved prefix); returns (root, ws, evidence)."""
        temporary = tempfile.TemporaryDirectory(prefix='tackle-row16-')
        self.addCleanup(temporary.cleanup)
        root = Path(os.path.realpath(temporary.name)) / 'root'
        root.mkdir()
        base.materialize(root, 'pass-full')
        ws = root / 'docs/plans' / SLUG
        ledger = ws / 'resource-usage.md'
        head, tail = ledger.read_text().split(DELIMITER, 1)
        prefix = (head + DELIMITER + LEGACY).encode()
        ledger.write_bytes(prefix + tail.encode())
        return root, ws, evidence(prefix)

    def approved(self):
        root, ws, ev = self.workspace()
        self.seal(ws, ev)
        return root, ws, ev

    def seal(self, ws, ev, **kw):
        (ws / 'resource-usage.prefix').write_text(record_text(ev, **{k: v for k, v in kw.items() if k in {'decision', 'ledger'}}))
        decisions = ws / 'decisions.md'
        decisions.write_text(decisions.read_text().rstrip('\n') + '\n\n' + decision_text(ev, **{k: v for k, v in kw.items() if k in {'decision', 'status', 'body'}}))

    def row16(self, root, env=None):
        child = subprocess.run([sys.executable, '-I', str(SCRIPT), '--row', '16', SLUG], cwd=root, capture_output=True, timeout=120, env=env)
        return child.returncode, child.stdout.decode(), child.stderr.decode()

    def append(self, ws, text):
        path = ws / 'resource-usage.md'
        path.write_bytes(path.read_bytes() + text.encode())

    def inventory(self, root):
        found = {}
        for current, directories, names in os.walk(root, followlinks=False):
            for name in sorted(directories + names):
                path = Path(current) / name
                rel = path.relative_to(root).as_posix()
                if path.is_symlink():
                    found[rel] = ('link', os.readlink(path))
                elif path.is_dir():
                    found[rel] = ('dir', None)
                else:
                    found[rel] = ('file', sha(path.read_bytes()))
        return found

    def test_row_16_exempts_only_a_matching_approved_prefix(self):
        root, ws, ev = self.approved()
        self.assertEqual(self.row16(root), (0, '', ''))
        # valid rows after the prefix stay silent
        self.append(ws, row(rid(2), 'start', 'running') + row(rid(2), 'finish', 'success'))
        self.assertEqual(self.row16(root), (0, '', ''))
        # an invalid row after the prefix fails on that row only, whatever date it declares
        self.append(ws, row(rid(9), 'finish', 'handoff-draft', note='dated 2026-09-17, written later'))
        code, out, err = self.row16(root)
        lines = out.splitlines()
        self.assertEqual((code, err), (1, ''))
        self.assertIn(': %s: invalid finish Outcome' % rid(9), out)
        self.assertTrue(lines and all(': %s: ' % rid(9) in line for line in lines), out)
        self.assertNotIn('usage prefix', out)
        self.assertNotIn('2026-09-17-s1', out)

    def test_a_record_that_does_not_match_grants_nothing(self):
        def flip(ws, ev):
            path = ws / 'resource-usage.md'
            path.write_bytes(path.read_bytes().replace(b'frontier', b'frontieR', 1))

        def replace(ws, ev, **kw):
            (ws / 'resource-usage.prefix').write_text(record_text(dict(ev, **kw)))

        def link(ws, ev):
            (ws / 'elsewhere').write_text(record_text(ev))
            (ws / 'resource-usage.prefix').unlink()
            (ws / 'resource-usage.prefix').symlink_to('elsewhere')

        def no_evidence(ws, ev):
            (ws / 'resource-usage.prefix').write_text(''.join(l for l in record_text(ev).splitlines(True) if not l.startswith('Evidence:')))

        cases = {
            'a byte changed': (flip, 'sha256 differs'),
            'another sha256': (lambda ws, ev: replace(ws, ev, sha256='0' * 64), 'sha256 differs'),
            'not a line boundary': (lambda ws, ev: replace(ws, ev, bytes=ev['bytes'] - 1), 'line boundary'),
            'longer than the ledger': (lambda ws, ev: replace(ws, ev, bytes=10 ** 7), 'longer than the ledger'),
            'another ledger': (lambda ws, ev: (ws / 'resource-usage.prefix').write_text(record_text(ev, ledger='usage.md')), 'malformed'),
            'no evidence line': (no_evidence, 'malformed'),
            'another git blob': (lambda ws, ev: replace(ws, ev, blob='0' * 40), 'git blob differs'),
            'unapproved decision': (lambda ws, ev: (ws / 'resource-usage.prefix').write_text(record_text(ev, decision='D' '-99')),
                                    'not an active decision holding the approval line'),
            'commit not quoted': (lambda ws, ev: replace(ws, ev, commit='1' * 40), 'not an active decision holding the approval line'),
            'record is a link': (link, 'is a link'),
        }
        for name, (mutate, reason) in cases.items():
            root, ws, ev = self.approved()
            mutate(ws, ev)
            code, out, _ = self.row16(root)
            self.assertEqual(code, 1, name)
            self.assertIn('row16: usage prefix: ', out, name)
            self.assertIn(reason, out, name)
            self.assertIn('exemption void', out, name)
            self.assertIn('invalid start Outcome', out, name)
        # a void record on an otherwise valid ledger still fails, on the void line alone
        temporary = tempfile.TemporaryDirectory(prefix='tackle-row16-')
        self.addCleanup(temporary.cleanup)
        root = Path(os.path.realpath(temporary.name)) / 'root'
        root.mkdir()
        base.materialize(root, 'pass-full')
        ws = root / 'docs/plans' / SLUG
        valid = (ws / 'resource-usage.md').read_bytes()
        (ws / 'resource-usage.prefix').write_text(record_text(evidence(valid[:valid.index(b'| ' + rid(1).encode() + b' |')]), decision='D' '-99'))
        code, out, _ = self.row16(root)
        self.assertEqual(code, 1)
        self.assertEqual(len(out.splitlines()), 1, out)
        self.assertTrue(out.startswith('row16: usage prefix: decision ' + 'D' '-99'), out)

    def test_a_reused_run_id_after_the_prefix_is_a_new_lifecycle(self):
        legacy_id = '2026-09-17-s1/PLAN/Planner/1'
        root, ws, ev = self.approved()
        self.append(ws, row(legacy_id, 'finish', 'success'))
        code, out, _ = self.row16(root)
        self.assertEqual(code, 1)
        self.assertIn('terminal before start', out)
        root, ws, ev = self.approved()
        self.append(ws, row(legacy_id, 'start', 'running') + row(legacy_id, 'finish', 'success') + row(rid(2), 'start', 'running'))
        self.assertEqual(self.row16(root), (0, '', ''))

    def test_an_exported_record_passes_on_bytes_and_fails_on_a_foreign_blob(self):
        root, ws, ev = self.approved()
        self.append(ws, row(rid(2), 'start', 'running'))
        export = root.parent / 'export'
        (export / 'docs/plans').mkdir(parents=True)
        subprocess.run(['cp', '-R', str(ws), str(export / 'docs/plans' / SLUG)], check=True)
        self.assertFalse((export / '.git').exists())
        self.assertEqual(self.row16(export), (0, '', ''))
        record = export / 'docs/plans' / SLUG / 'resource-usage.prefix'
        last = ev['blob'][-1]
        record.write_text(record.read_text().replace(ev['blob'], ev['blob'][:-1] + ('0' if last != '0' else '1')))
        code, out, _ = self.row16(export)
        self.assertEqual(code, 1)
        self.assertIn('git blob differs', out)
        self.assertIn('exemption void', out)

    def test_a_failed_temporary_directory_removes_nothing(self):
        for kind in ('missing', 'file'):
            root, ws, ev = self.approved()
            planted = {root / '.b': b'keep me\n', root / 'p': b'keep p\n', root / 'b': b'keep b\n', root.parent / 'x.b': b'outside\n'}
            for path, data in planted.items():
                path.write_bytes(data)
            blocked = root.parent / ('no-such-directory' if kind == 'missing' else 'a-file')
            if kind == 'file':
                blocked.write_bytes(b'not a directory\n')
            before = self.inventory(root)
            code, out, _ = self.row16(root, env=dict(os.environ, TMPDIR=str(blocked)))
            self.assertNotEqual(code, 0, kind)
            self.assertIn('row16: usage prefix: no temporary directory could be created; exemption void', out, kind)
            for path, data in planted.items():
                self.assertEqual(path.read_bytes(), data, kind)
            self.assertEqual(self.inventory(root), before, kind)
            self.assertEqual(blocked.exists(), kind == 'file', kind)
        root, ws, ev = self.approved()
        scratch = root.parent / 'scratch'
        scratch.mkdir()
        self.assertEqual(self.row16(root, env=dict(os.environ, TMPDIR=str(scratch))), (0, '', ''))
        self.assertEqual(list(scratch.iterdir()), [])

    def test_an_inherited_temporary_directory_is_never_touched(self):
        refusals = {'no final LF': lambda ws, ev: (ws / 'resource-usage.prefix').write_text(record_text(ev).rstrip('\n')),
                    'bytes past the ledger': lambda ws, ev: (ws / 'resource-usage.prefix').write_text(record_text(dict(ev, bytes=10 ** 7)))}
        for name, refuse in refusals.items():
            root, ws, ev = self.approved()
            refuse(ws, ev)
            sentinel = root.parent / 'sentinel'
            sentinel.mkdir()
            for leaf, data in (('p', b'keep p\n'), ('b', b'keep b\n'), ('other', b'keep other\n')):
                (sentinel / leaf).write_bytes(data)
            before = self.inventory(sentinel)
            code, out, _ = self.row16(root, env=dict(os.environ, td=str(sentinel), tdok='1'))
            self.assertEqual(code, 1, name)
            self.assertIn('exemption void', out, name)
            self.assertTrue(sentinel.is_dir(), name)
            self.assertEqual(self.inventory(sentinel), before, name)

    def test_row_16_without_a_record_is_unchanged(self):
        root, ws, ev = self.workspace()
        code, out, err = self.row16(root)
        self.assertEqual((code, err), (1, ''))
        self.assertEqual(out.splitlines(), [
            'row16: line 7: 2026-09-17-s1/PLAN/Planner/1: invalid start Outcome',
            'row16: line 8: 2026-09-17-s1/PLAN/Planner/1: invalid finish Outcome',
            'row16: line 9: 2026-09-18-s2/RUN/Executor/1: unknown Event',
            'row16: line 11: 2026-09-18-s2/RUN/Executor/1: start count is not exactly one'], out)
        clean = tempfile.TemporaryDirectory(prefix='tackle-row16-')
        self.addCleanup(clean.cleanup)
        plain = Path(os.path.realpath(clean.name)) / 'root'
        plain.mkdir()
        base.materialize(plain, 'pass-full')
        self.assertEqual(self.row16(plain), (0, '', ''))


if __name__ == '__main__':
    unittest.main()
