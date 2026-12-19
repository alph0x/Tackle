"""Route checks of the historical usage prefix through skills/tackle/scripts/migrate/compact.py run as a child from a private
copy of the installed skill: a workspace whose ledger starts with rows the owner waived (written under an earlier lifecycle
vocabulary) is adopted only through an evidence-bound, owner-approved `resource-usage.prefix` record, sealed by `usage-prefix`
in the source repository and re-checked on bytes everywhere else. Built on the lint fixture `pass-full`; ids are built at run
time, every ledger row is synthetic and the adoption evidence is a temporary git repository."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'eval/tests/product/lint/rows'))
from maintaining.install_root import current_root  # noqa: E402
import test_lint_rows  # noqa: E402  (the checkout's own lint fixture builder)

INSTALL = current_root(ROOT)
SLUG = test_lint_rows.SLUG
SIB = 'sib'
DECISION = 'D' '-67'
DELIMITER = '|---|---|---|---|---|---|---|---|---|---|---|---|---|---|\n'
STAGES = ('source-capture', 'pre-stamp', 'post-stamp', 'restore-diagnostic')
SIBLING_AGENTS = ('\n## Sibling workspaces\n\n| Sibling | Path | Relation |\n|---|---|---|\n'
                  '| ' + SIB + ' | `docs/plans/' + SIB + '` | split from this plan (fixture) |\n')
# Rows written under an earlier vocabulary: a start and finish with an Outcome row 16 no longer accepts, and an unknown Event.
LEGACY = ('| 2026-09-17-s1/PLAN/Planner/1 | start | PLAN | Planner | Claude Code | frontier | claude-fable-5-1 | n/a | 2026-09-17T11:00:00Z | n/a | n/a | n/a | n/a | session transcript |\n'
          '| 2026-09-17-s1/PLAN/Planner/1 | finish | PLAN | Planner | Claude Code | frontier | claude-fable-5-1 | n/a | n/a | handoff-draft | n/a | n/a | lint rows run directly | session transcript |\n'
          '| 2026-09-18-s2/RUN/Executor/1 | checkpoint | PLAN | Executor | Claude Code | frontier | claude-fable-5-1 | n/a | n/a | n/a | n/a | n/a | n/a | session transcript |\n')
LATE_INVALID = ('| ' + 'r' + '9 | finish | ' + 'T' + '-01 | Executor | demo | n/a | n/a | high | n/a | handoff-draft | n/a | n/a | n/a | dated 2026-09-17, written later |\n')


def t(number):
    return 'T' + '-%02d' % number


def sha(data):
    return hashlib.sha256(data).hexdigest()


def blob(data):
    return hashlib.sha1(b'blob %d\x00' % len(data) + data).hexdigest()


def canonical(value):
    return (json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False) + '\n').encode()


def inventory(root):
    """{relative path: (type, mode, sha256 or link target)} without following links."""
    found = {}
    for current, directories, names in os.walk(root, followlinks=False):
        for name in sorted(directories + names):
            path = Path(current) / name
            rel = path.relative_to(root).as_posix()
            mode = path.lstat().st_mode & 0o7777
            if path.is_symlink():
                found[rel] = ('link', mode, os.readlink(path))
            elif path.is_dir():
                found[rel] = ('dir', mode, None)
            else:
                found[rel] = ('file', mode, sha(path.read_bytes()))
    return found


def install(destination):
    destination.mkdir(parents=True)
    shutil.copyfile(INSTALL / 'SKILL.md', destination / 'SKILL.md')
    for name in ('scripts', 'references'):
        shutil.copytree(INSTALL / name, destination / name, symlinks=True,
                        ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    return destination


def plain(project):
    """pass-full as a schema-5 workspace stamped 10.2.0 whose ledger starts with the legacy rows; returns (ws, prefix bytes)."""
    project.mkdir(parents=True)
    test_lint_rows.materialize(project, 'pass-full')
    ws = project / 'docs/plans' / SLUG
    (ws / 'AGENTS.md').write_text('# Agents\n\n**Methodology: Tackle 10.2.0**\n')
    (ws / '.context-lock').write_bytes(b'')
    report = ws / ('reports/%s-report.md' % t(1))
    text = report.read_text()
    if '**Brief sha256**' not in text:
        digest = sha((ws / ('tasks/%s.md' % t(1))).read_bytes())
        report.write_text(text.replace('**Remains**:', '**Brief sha256**: ' + digest + '\n**Remains**:', 1))
    ledger = ws / 'resource-usage.md'
    head, tail = ledger.read_text().split(DELIMITER, 1)
    prefix = (head + DELIMITER + LEGACY).encode()
    ledger.write_bytes(prefix + tail.encode())
    return ws, prefix


def with_sibling(project):
    """The second task (open) depends on `<third> [sib]`; the third is Skipped here with a sibling Brief."""
    ws, prefix = plain(project)
    root = project / 'docs/plans' / SIB
    (root / 'tasks').mkdir(parents=True)
    (root / 'task-board.md').write_text(
        '# Task board — sib\n\nSchema: tackle-workspace/5\n\n'
        '| Task | What | Brief | Depends on | Verification | Status |\n|---|---|---|---|---|---|\n'
        '| %s | Moved work | tasks/%s-x.md | none | pending | Draft |\n' % (t(3), t(3)))
    (root / 'tasks' / (t(3) + '-x.md')).write_text('# Task %s — Moved work\n\nSibling brief (fixture).\n' % t(3))
    agents = ws / 'AGENTS.md'
    agents.write_text(agents.read_text() + SIBLING_AGENTS)
    board = ws / 'task-board.md'
    row = '| %s | Experiment | tasks/%s.md | %s | pending | Draft |' % (t(2), t(2), t(1))
    text = board.read_text()
    assert row in text
    text = text.replace(row, '| %s | Experiment | tasks/%s.md | %s, %s [%s] | pending | Draft |' % (t(2), t(2), t(1), t(3), SIB))
    board.write_text(text + '| %s | Moved work | ../%s/tasks/%s-x.md | none | pending | Skipped |\n' % (t(3), SIB, t(3)))
    plan = ws / 'plan.md'
    line = '| %s | Experiment |\n' % t(2)
    assert line in plan.read_text()
    plan.write_text(plan.read_text().replace(line, line + '| %s | Moved to sib |\n' % t(3)))
    return ws, prefix


def evidence(prefix, path='docs/plans/' + SLUG + '/resource-usage.md', commit='5f0c1e2d3a4b5c6d7e8f90a1b2c3d4e5f6a7b8c9'):
    return {'commit': commit, 'path': path, 'bytes': len(prefix), 'sha256': sha(prefix), 'blob': blob(prefix)}


def record_text(ev, decision=DECISION, ledger='resource-usage.md'):
    return ('Schema: tackle-usage-prefix/1\nLedger: %s\nBytes: %d\nSHA-256: %s\nEvidence: %s %s\nGit blob: %s\nDecision: %s\n'
            % (ledger, ev['bytes'], ev['sha256'], ev['commit'], ev['path'], ev['blob'], decision))


def approval_line(ev):
    return ('Approved usage prefix: resource-usage.md %d bytes sha256 %s (adoption commit %s, %s).'
            % (ev['bytes'], ev['sha256'], ev['commit'], ev['path']))


def decision_text(ev, status='✅ active', decision=DECISION):
    return '## %s · Approve the historical usage prefix (fixture) · %s · 2026-12-18\n\n%s\n' % (decision, status, approval_line(ev))


def approve(ws, ev, **kw):
    path = ws / 'decisions.md'
    path.write_text(path.read_text().rstrip('\n') + '\n\n' + decision_text(ev, **kw))


def rewrite_decision(ws, text):
    """Replace the fixture's approving decision (the last section) with `text`."""
    path = ws / 'decisions.md'
    old = path.read_text()
    path.write_text(old[:old.index('\n\n## ' + DECISION + ' ')] + text)


def forge_length(ws, ev):
    """A 20-digit `Bytes` with the sha256 and the blob id a shell would compute for the whole ledger under that length,
    approved by an active decision: only a length check that cannot overflow refuses it."""
    ledger = (ws / 'resource-usage.md').read_bytes()
    forged = dict(ev, bytes=10 ** 19, sha256=sha(ledger), blob=hashlib.sha1(b'blob %d\x00' % 10 ** 19 + ledger).hexdigest())
    (ws / 'resource-usage.prefix').write_text(record_text(forged))
    rewrite_decision(ws, '\n\n' + decision_text(forged))


def fenced_decision(ws, ev):
    rewrite_decision(ws, '\n\n## D' '-98 · Example (fixture) · ✅ active · 2026-12-18\n\n```text\n' + decision_text(ev) + '```\n')


# The edge records on which row 16 and verify's own check must agree: both void them.
EDGE_RECORDS = {
    'a rejecting active decision': lambda ws, ev: rewrite_decision(
        ws, '\n\n## %s · Usage prefix not approved (fixture) · ✅ active · 2026-12-18\n\nNot approved: sha256 %s, adoption commit %s.\n' % (DECISION, ev['sha256'], ev['commit'])),
    'a superseded decision': lambda ws, ev: rewrite_decision(ws, '\n\n' + decision_text(ev, status='superseded by D' '-99')),
    'an arrow decision': lambda ws, ev: rewrite_decision(ws, '\n\n' + decision_text(ev, status='active ⤴ D' '-99')),
    'the approval line only in the heading': lambda ws, ev: rewrite_decision(
        ws, '\n\n## %s · %s · ✅ active\n\nSee the heading.\n' % (DECISION, approval_line(ev))),
    'no final LF': lambda ws, ev: (ws / 'resource-usage.prefix').write_text(record_text(ev).rstrip('\n')),
    'twenty-digit Bytes': forge_length,
    'a heading and approval inside a fence': fenced_decision,
}


def git(repo, *args):
    env = {'PATH': os.environ.get('PATH', '/usr/bin:/bin'), 'HOME': str(repo), 'GIT_CONFIG_NOSYSTEM': '1',
           'GIT_AUTHOR_NAME': 'fixture', 'GIT_AUTHOR_EMAIL': 'fixture@example.invalid', 'GIT_AUTHOR_DATE': '2026-10-01T00:00:00Z',
           'GIT_COMMITTER_NAME': 'fixture', 'GIT_COMMITTER_EMAIL': 'fixture@example.invalid', 'GIT_COMMITTER_DATE': '2026-10-01T00:00:00Z'}
    return subprocess.run(['git', '--no-optional-locks', '-C', str(repo), *args], capture_output=True, env=env, check=True).stdout


class Route(unittest.TestCase):
    def setUp(self):
        handle = tempfile.TemporaryDirectory()
        self.addCleanup(self.remove, handle)
        self.root = Path(os.path.realpath(handle.name))
        self.installed = install(self.root / 'install')
        self.project = self.root / 'project'
        self.counter = 0

    @staticmethod
    def remove(handle):
        for current, directories, names in os.walk(handle.name):
            os.chmod(current, 0o700)
            for name in names:
                if not os.path.islink(os.path.join(current, name)):
                    os.chmod(os.path.join(current, name), 0o600)
        handle.cleanup()

    def run_compact(self, *args):
        child = subprocess.run([sys.executable, '-I', '-B', str(self.installed / 'scripts/migrate/compact.py'),
                                *map(str, args)], cwd=str(self.root), capture_output=True, timeout=600)
        return child.returncode, child.stdout.decode('utf-8', 'replace'), child.stderr.decode('utf-8', 'replace')

    def lint_row(self, project):
        child = subprocess.run([sys.executable, '-I', str(self.installed / 'scripts/lint.py'), '--row', '16', SLUG],
                               cwd=str(project), capture_output=True, timeout=120)
        return child.returncode, child.stdout.decode(), child.stderr.decode()

    def boundary(self, source):
        code = ('import sys; sys.path.insert(0, sys.argv[1]); import compact; '
                'print(compact._inventory_sha(compact._inventory(sys.argv[2])))')
        digest = subprocess.run([sys.executable, '-I', '-B', '-c', code, str(self.installed / 'scripts/migrate'), str(source)],
                                capture_output=True, check=True, text=True).stdout.strip()
        receipt = {'schema': 'tackle-migration-boundary/1', 'source_sha256': digest, 'at_boundary': True,
                   'quiescence': 'observed-stopped', 'observer': 'fixture-controller', 'evidence': []}
        return receipt, sha(canonical(receipt))

    def diagnose(self, source):
        receipt, receipt_sha = self.boundary(source)
        target = json.loads((self.installed / 'references/guides/migration-catalog.json').read_text())['target_methodology']
        self.counter += 1
        name = 'job%d' % self.counter
        context = {'workspace': Path(source).name, 'target': target, 'next_wave': [],
                   'boundary': {'at_boundary': True, 'source_receipt_sha256': receipt_sha},
                   'optional_requests': [], 'date': '2026-12-18', 'run_id': 'migration-fixture'}
        (self.root / (name + '-context.json')).write_bytes(canonical(context))
        manifest = self.root / (name + '-manifest.json')
        result = self.run_compact('diagnose', '--workspace', source, '--target', target,
                                  '--context', self.root / (name + '-context.json'), '--output', manifest)
        return result, manifest, receipt

    def prepare(self, source):
        diagnosed, manifest, receipt = self.diagnose(source)
        self.assertEqual(diagnosed[0], 0, diagnosed[2][-300:])
        job = self.root / ('run%d' % self.counter)
        prepared = self.run_compact('prepare', '--manifest', manifest, '--job', job)
        self.assertEqual(prepared[0], 0, prepared[2][-300:])
        (job / 'boundary.json').write_bytes(canonical(receipt))
        return job, manifest

    def review(self, job, manifest):
        plan = json.loads(manifest.read_text())
        state = json.loads((job / 'state.json').read_text())
        observation = job / 'manual-review.json'
        observation.write_bytes(canonical({'reviewer': 'fixture', 'candidate_sha256': state['candidate_sha256']}))
        evidence_rows = [{'path': 'manual-review.json', 'sha256': sha(observation.read_bytes())}]
        decisions = [{'id': row['id'], 'state': 'satisfied', 'evidence': evidence_rows} for row in plan['obligations']
                     if row['kind'] == 'required' and row['state'] in {'unknown', 'pending'}]
        (job / 'semantic-review.json').write_bytes(canonical({
            'schema': 'tackle-migration-review/1', 'reviewer': 'external-fixture-reviewer',
            'candidate_sha256': state['candidate_sha256'], 'source_sha256': plan['source']['sha256'],
            'catalog_sha256': plan['catalog_sha256'], 'decisions': decisions}))

    def verify_twice(self, job, manifest):
        self.run_compact('verify', '--job', job)
        self.review(job, manifest)
        return self.run_compact('verify', '--job', job)

    def row16_verdicts(self, job):
        found = {}
        for stage in STAGES:
            capture = json.loads((job / 'receipts' / (stage + '.json')).read_text())
            found[stage] = {c['row']: json.loads((job / c['result']['path']).read_text())['verdict'] for c in capture['checks']}[16]
        return found

    def approved(self, siblings=False):
        ws, prefix = (with_sibling if siblings else plain)(self.project)
        ev = evidence(prefix)
        (ws / 'resource-usage.prefix').write_text(record_text(ev))
        approve(ws, ev)
        return ws, ev

    def test_an_approved_legacy_prefix_passes_verify_adopt_and_restore(self):
        ws, ev = self.approved(siblings=True)
        ledger = (ws / 'resource-usage.md').read_bytes()
        self.assertEqual(self.lint_row(self.project), (0, '', ''))
        before = inventory(ws)
        job, manifest = self.prepare(ws)
        verified = self.verify_twice(job, manifest)
        self.assertEqual(verified[0], 0, verified[2][-400:])
        self.assertEqual(self.row16_verdicts(job), {stage: 'PASS' for stage in STAGES})
        adopted = self.run_compact('adopt', '--job', job)
        self.assertEqual(adopted[0], 0, adopted[2][-300:])
        self.assertTrue((ws / 'resource-usage.md').read_bytes().startswith(ev_prefix(ledger, ev)))
        restored = self.run_compact('restore', '--job', job)
        self.assertEqual(restored[0], 0, restored[2][-300:])
        self.assertEqual(inventory(ws), before)

    def test_a_bare_row_16_failure_is_refused(self):
        ws, prefix = plain(self.project)
        job, manifest = self.prepare(ws)
        verified = self.verify_twice(job, manifest)
        self.assertEqual(verified[0], 1)
        self.assertIn('pre-stamp:row16:FAIL', verified[2])
        self.assertEqual(self.run_compact('adopt', '--job', job)[0], 1)

    def test_an_invalid_row_after_the_prefix_still_fails_verify(self):
        ws, ev = self.approved()
        path = ws / 'resource-usage.md'
        path.write_bytes(path.read_bytes() + LATE_INVALID.encode())
        code, out, _ = self.lint_row(self.project)
        lines = out.splitlines()
        self.assertEqual(code, 1)
        self.assertIn('r' + '9: invalid finish Outcome', out)
        self.assertTrue(lines and all(': ' + 'r' + '9: ' in line for line in lines), out)
        job, manifest = self.prepare(ws)
        verified = self.verify_twice(job, manifest)
        self.assertEqual(verified[0], 1)
        self.assertIn('pre-stamp:row16:FAIL', verified[2])

    def test_an_invalid_record_in_the_candidate_holds_verify(self):
        for valid in (True, False):
            self.project = self.root / ('project-%s' % valid)
            ws, prefix = plain(self.project)
            ev = evidence(prefix)
            job, manifest = self.prepare(ws)
            candidate = job / 'candidate-project/docs/plans' / SLUG
            (candidate / 'resource-usage.prefix').write_text(record_text(ev if valid else dict(ev, blob='0' * 40)))
            approve(candidate, ev)
            verified = self.verify_twice(job, manifest)
            if valid:
                self.assertEqual(verified[0], 0, verified[2][-300:])
            else:
                self.assertEqual(verified[0], 1, verified[2][-300:])
                self.assertIn('usage-prefix-invalid:git-blob-differs', verified[2])

    def test_the_usage_prefix_command_checks_values_and_writes_only_when_approved(self):
        ws, prefix = plain(self.project)
        ledger = (ws / 'resource-usage.md').read_bytes()
        (ws / 'resource-usage.md').write_bytes(prefix)
        git(self.project, 'init', '-q')
        path = 'docs/plans/%s/resource-usage.md' % SLUG
        git(self.project, 'add', path)
        git(self.project, 'commit', '-q', '-m', 'adoption (fixture)')
        commit = git(self.project, 'rev-parse', 'HEAD').decode().strip()
        (ws / 'resource-usage.md').write_bytes(ledger)
        ev = evidence(prefix, path=path, commit=commit)
        self.assertEqual(git(self.project, 'rev-parse', commit + ':' + path).decode().strip(), ev['blob'])
        args = ['usage-prefix', '--workspace', ws, '--repo', self.project, '--commit', commit, '--path', path, '--decision', DECISION]

        def changed(key, value):
            copy = list(args)
            copy[copy.index(key) + 1] = value
            return copy

        code, out, err = self.run_compact(*args)
        self.assertEqual(code, 0, err[-200:])
        self.assertEqual(out, record_text(ev) + approval_line(ev) + '\n')
        self.assertFalse((ws / 'resource-usage.prefix').exists())
        for label, key, value, expected in (('a declared commit', '--commit', 'a' * 40, 'usage-prefix-refused:commit-not-found'),
                                            ('a path not at the commit', '--path', 'docs/plans/%s/other.md' % SLUG, 'usage-prefix-refused:not-a-blob-at-commit')):
            code, _, err = self.run_compact(*changed(key, value))
            self.assertEqual(code, 1, label)
            self.assertIn(expected, err, label)
        code, _, err = self.run_compact(*changed('--commit', 'HEAD'))
        self.assertEqual(code, 2)
        self.assertIn('invalid-usage-prefix-argument:Evidence', err)
        copy = self.root / 'export'
        copy.mkdir()
        code, _, err = self.run_compact(*changed('--repo', copy))
        self.assertEqual(code, 2)
        self.assertIn('usage-prefix-needs-source-repository', err)
        (ws / 'resource-usage.md').write_bytes(ledger.replace(b'frontier', b'frontieR', 1))
        code, _, err = self.run_compact(*args)
        self.assertEqual(code, 1)
        self.assertIn('usage-prefix-refused:not-a-prefix', err)
        (ws / 'resource-usage.md').write_bytes(ledger)
        code, _, err = self.run_compact(*args, '--write')
        self.assertEqual(code, 1)
        self.assertIn('decision-does-not-quote-it', err)
        self.assertFalse((ws / 'resource-usage.prefix').exists())
        approve(ws, ev)
        (ws / 'resource-usage.md').write_bytes(ledger + LATE_INVALID.encode())
        code, _, err = self.run_compact(*args, '--write')
        self.assertEqual(code, 1)
        self.assertIn('failing-rows-outside-prefix', err)
        self.assertFalse((ws / 'resource-usage.prefix').exists())
        (ws / 'resource-usage.md').write_bytes(ledger)
        code, _, err = self.run_compact(*args, '--write')
        self.assertEqual(code, 0, err[-200:])
        self.assertEqual((ws / 'resource-usage.prefix').read_text(), record_text(ev))
        self.assertEqual((ws / 'resource-usage.md').read_bytes(), ledger)
        code, _, err = self.run_compact(*args, '--write')
        self.assertEqual(code, 1)
        self.assertIn('usage-prefix-record-exists', err)

    def test_row_16_and_verify_refuse_the_same_edge_records(self):
        probe = ('import json, sys; from pathlib import Path; sys.path.insert(0, sys.argv[1]); import compact; '
                 'ws = Path(sys.argv[2]); files = {n: (ws / n).read_bytes() for n in ("resource-usage.md", "resource-usage.prefix", "decisions.md")}; '
                 'print(json.dumps(compact._usage_prefix_record(files)[1]))')
        for name, mutate in [('the approved record', None)] + list(EDGE_RECORDS.items()):
            self.project = self.root / ('project-%d' % self.counter)
            self.counter += 1
            ws, ev = self.approved()
            if mutate is not None:
                mutate(ws, ev)
            code, out, _ = self.lint_row(self.project)
            reason = json.loads(subprocess.run([sys.executable, '-I', '-B', '-c', probe, str(self.installed / 'scripts/migrate'), str(ws)],
                                               capture_output=True, text=True, check=True).stdout)
            if mutate is None:
                self.assertEqual((code, out, reason), (0, '', None), name)
            else:
                self.assertEqual(code, 1, name)
                self.assertIn('exemption void', out, name)
                self.assertIsNotNone(reason, name)


def ev_prefix(ledger, ev):
    return ledger[:ev['bytes']]


if __name__ == '__main__':
    unittest.main()
