"""Route checks of a schema-5 workspace that declares siblings, through skills/tackle/scripts/migrate/compact.py run as a
child from a private copy of the installed skill: diagnose, prepare, verify, adopt and restore on temporary project trees
built from the lint fixture `pass-full`. Task ids are built at run time and no real sibling is read."""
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
STAGES = (('source-diagnostic', 'source-capture'), ('pre-stamp', 'pre-stamp'), ('post-stamp', 'post-stamp'),
          ('restore-diagnostic', 'restore-diagnostic'))
SIBLING_INPUTS = ('docs/plans/' + SIB + '/task-board.md', 'docs/plans/' + SIB + '/tasks/')
SIBLING_AGENTS = ('\n## Sibling workspaces\n\n| Sibling | Path | Relation |\n|---|---|---|\n'
                  '| ' + SIB + ' | `docs/plans/' + SIB + '` | split from this plan (fixture) |\n')


def t(number):
    return 'T' + '-%02d' % number


def sha(data):
    return hashlib.sha256(data).hexdigest()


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
    """pass-full as a schema-5 workspace stamped 10.2.0: the first task Complete, the second Draft (the next task)."""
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
    return ws


def sibling(project, tasks=None):
    """A schema-5 sibling whose board holds `tasks` ({id: status}) and one brief per task."""
    tasks = tasks or {t(3): 'Draft'}
    root = project / 'docs/plans' / SIB
    (root / 'tasks').mkdir(parents=True, exist_ok=True)
    rows = ''.join('| %s | Moved work | tasks/%s-x.md | none | pending | %s |\n' % (task, task, status)
                   for task, status in tasks.items())
    (root / 'task-board.md').write_text(
        '# Task board — sib\n\nSchema: tackle-workspace/5\n\n'
        '| Task | What | Brief | Depends on | Verification | Status |\n|---|---|---|---|---|---|\n' + rows)
    for task in tasks:
        (root / 'tasks' / (task + '-x.md')).write_text('# Task ' + task + ' — Moved work\n\nSibling brief (fixture).\n')
    return root


def with_sibling(project, brief=None):
    """The second task (open) depends on `<third> [sib]`; the third is Skipped here with a sibling Brief."""
    brief = brief or '../%s/tasks/%s-x.md' % (SIB, t(3))
    ws = plain(project)
    sibling(project)
    agents = ws / 'AGENTS.md'
    agents.write_text(agents.read_text() + SIBLING_AGENTS)
    board = ws / 'task-board.md'
    row = '| %s | Experiment | tasks/%s.md | %s | pending | Draft |' % (t(2), t(2), t(1))
    text = board.read_text()
    assert row in text
    text = text.replace(row, '| %s | Experiment | tasks/%s.md | %s, %s [%s] | pending | Draft |' % (t(2), t(2), t(1), t(3), SIB))
    board.write_text(text + '| %s | Moved work | %s | none | pending | Skipped |\n' % (t(3), brief))
    plan = ws / 'plan.md'
    line = '| %s | Experiment |\n' % t(2)
    assert line in plan.read_text()
    plan.write_text(plan.read_text().replace(line, line + '| %s | Moved to sib |\n' % t(3)))
    return ws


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

    def lint_row(self, project, row):
        child = subprocess.run([sys.executable, '-I', str(self.installed / 'scripts/lint.py'), '--row', str(row), SLUG],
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

    def diagnose(self, source, next_wave=()):
        receipt, receipt_sha = self.boundary(source)
        target = json.loads((self.installed / 'references/guides/migration-catalog.json').read_text())['target_methodology']
        self.counter += 1
        name = 'job%d' % self.counter
        context = {'workspace': Path(source).name, 'target': target, 'next_wave': list(next_wave),
                   'boundary': {'at_boundary': True, 'source_receipt_sha256': receipt_sha},
                   'optional_requests': [], 'date': '2026-12-18', 'run_id': 'migration-fixture'}
        (self.root / (name + '-context.json')).write_bytes(canonical(context))
        manifest = self.root / (name + '-manifest.json')
        result = self.run_compact('diagnose', '--workspace', source, '--target', target,
                                  '--context', self.root / (name + '-context.json'), '--output', manifest)
        return result, manifest, receipt

    def prepare(self, source, next_wave=()):
        """diagnose, prepare and the boundary receipt; returns the job, the manifest and the three step results."""
        diagnosed, manifest, receipt = self.diagnose(source, next_wave)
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
        evidence = [{'path': 'manual-review.json', 'sha256': sha(observation.read_bytes())}]
        decisions = [{'id': row['id'], 'state': 'satisfied', 'evidence': evidence} for row in plan['obligations']
                     if row['kind'] == 'required' and row['state'] in {'unknown', 'pending'}]
        (job / 'semantic-review.json').write_bytes(canonical({
            'schema': 'tackle-migration-review/1', 'reviewer': 'external-fixture-reviewer',
            'candidate_sha256': state['candidate_sha256'], 'source_sha256': plan['source']['sha256'],
            'catalog_sha256': plan['catalog_sha256'], 'decisions': decisions}))

    def verify_twice(self, job, manifest):
        self.run_compact('verify', '--job', job)
        self.review(job, manifest)
        return self.run_compact('verify', '--job', job)

    def capture(self, job, name):
        return json.loads((job / 'receipts' / (name + '.json')).read_text())

    def verdicts(self, job, name):
        return {c['row']: json.loads((job / c['result']['path']).read_text())['verdict']
                for c in self.capture(job, name)['checks']}

    def test_a_declared_sibling_brief_is_an_external_binding_and_every_row_2_capture_passes(self):
        ws = with_sibling(self.project)
        sibling_root = self.project / 'docs/plans' / SIB
        sibling_before, source_before = inventory(sibling_root), inventory(ws)
        job, manifest = self.prepare(ws)
        binding = '../%s/tasks/%s-x.md' % (SIB, t(3))
        plan = json.loads(manifest.read_text())
        self.assertEqual(set(plan['observed']), {'bucket', 'methodology', 'classification', 'external_briefs'})
        self.assertEqual(plan['observed']['external_briefs'], [{'task': t(3), 'path': binding, 'sibling': SIB}])
        self.assertNotIn(binding, plan['preserved_paths'])
        preflight = json.loads(manifest.with_suffix('.lint.json').read_text())
        self.assertEqual(set(preflight), {'schema', 'operation_id', 'source_sha256', 'workspace', 'skipped', 'rows', 'mirrored'})
        row2 = [r for r in preflight['rows'] if r['row'] == 2][0]
        self.assertEqual(row2['verdict'], 'PASS', row2['stdout'][:200])
        wanted = {'docs/plans/%s/task-board.md' % SIB, 'docs/plans/%s/tasks/%s-x.md' % (SIB, t(3))}
        self.assertTrue(wanted <= {m['project_path'] for m in preflight['mirrored']})
        verified = self.verify_twice(job, manifest)
        self.assertEqual(verified[0], 0, verified[2][-400:])
        for stage, name in STAGES:
            self.assertEqual(self.verdicts(job, name)[2], 'PASS', stage)
            capture = self.capture(job, name)
            self.assertTrue(wanted <= {m['project_path'] for m in capture['mirrored']}, stage)
            self.assertTrue(capture['cwd'].startswith(str(job) + '/'), stage)
            copy = Path(capture['cwd']) / 'docs/plans' / SIB / 'task-board.md'
            self.assertEqual(copy.stat().st_mode & 0o222, 0, stage)
        adopted = self.run_compact('adopt', '--job', job)
        self.assertEqual(adopted[0], 0, adopted[2][-300:])
        restored = self.run_compact('restore', '--job', job)
        self.assertEqual(restored[0], 0, restored[2][-300:])
        self.assertEqual(inventory(ws), source_before)
        self.assertEqual(inventory(sibling_root), sibling_before)

    def test_a_sibling_board_that_drops_the_dependency_before_verify_holds_verify(self):
        ws = with_sibling(self.project)
        job, manifest = self.prepare(ws)
        board = self.project / 'docs/plans' / SIB / 'task-board.md'
        board.write_text(''.join(line for line in board.read_text().splitlines(True) if '| %s |' % t(3) not in line))
        verified = self.verify_twice(job, manifest)
        self.assertEqual(verified[0], 1)
        self.assertIn('pre-stamp:row2:FAIL', verified[2])
        self.assertIn('post-stamp:row2:FAIL', verified[2])
        self.assertEqual(json.loads((job / 'state.json').read_text())['phase'], 'prepared')

    def test_an_innocuous_sibling_edit_after_prepare_holds_verify_and_adopt(self):
        ws = with_sibling(self.project)
        job, manifest = self.prepare(ws)
        board = self.project / 'docs/plans' / SIB / 'task-board.md'
        text = board.read_text()
        self.assertEqual(text.count('| %s | Moved work |' % t(3)), 1)
        board.write_text(text.replace('| %s | Moved work |' % t(3), '| %s | Moved work (note) |' % t(3)))
        self.assertEqual(self.lint_row(self.project, 2), (0, '', ''))
        verified = self.verify_twice(job, manifest)
        self.assertEqual(verified[0], 1, verified[2][-300:])
        self.assertIn('neighbor-sentinel-drift:' + SIB, verified[2])
        self.assertEqual(json.loads((job / 'state.json').read_text())['phase'], 'prepared')
        self.assertEqual(self.run_compact('adopt', '--job', job)[0], 1)
        self.assertEqual(inventory(ws), inventory(job / 'checkpoint'))
        # a sibling file outside row 2's inputs, changed after a passing verify, holds adopt through the same sentinel
        self.project = self.root / 'second'
        ws = with_sibling(self.project)
        job, manifest = self.prepare(ws)
        verified = self.verify_twice(job, manifest)
        self.assertEqual(verified[0], 0, verified[2][-300:])
        (self.project / 'docs/plans' / SIB / 'notes.md').write_text('not a row 2 input\n')
        adopted = self.run_compact('adopt', '--job', job)
        self.assertEqual(adopted[0], 1, adopted[2][-300:])
        self.assertIn('physical-admission-no-longer-valid', adopted[2])
        self.assertEqual(json.loads((job / 'state.json').read_text())['phase'], 'verified')
        self.assertEqual(inventory(ws), inventory(job / 'checkpoint'))

    def test_a_sibling_input_changed_after_capture_holds_verify_and_adopt(self):
        ws = with_sibling(self.project)
        job, manifest = self.prepare(ws)
        self.run_compact('verify', '--job', job)
        self.review(job, manifest)
        brief = self.project / 'docs/plans' / SIB / 'tasks' / (t(3) + '-x.md')
        brief.write_text(brief.read_text() + 'changed after capture\n')
        verified = self.run_compact('verify', '--job', job)
        self.assertEqual(verified[0], 1, verified[2][-300:])
        self.assertIn('mirrored-sibling-drift', verified[2])
        self.assertEqual(self.run_compact('adopt', '--job', job)[0], 1)
        self.assertEqual(inventory(ws), inventory(job / 'checkpoint'))

    def test_undeclared_escaping_and_absolute_briefs_stay_refused(self):
        outside = 'is outside the workspace'
        cases = {'../other/tasks/%s-x.md': outside, '../sib/other/%s-x.md': outside, '../sib/tasks/../%s-x.md': outside,
                 '../sib/tasks/sub/%s-x.md': outside, '/abs/sib/tasks/%s-x.md': None, 'tasks/../%s-x.md': None,
                 'tasks/%s-x.txt': None}
        for number, (pattern, message) in enumerate(cases.items()):
            brief = pattern % t(3)
            ws = with_sibling(self.project / str(number), brief=brief)
            before = inventory(ws)
            (code, _, err), manifest, _ = self.diagnose(ws)
            self.assertEqual(code, 2, brief)
            self.assertIn('unsafe-declared-brief:' + t(3), err, brief)
            if message:
                self.assertIn('brief %s for task %s %s' % (brief, t(3), message), err, brief)
            self.assertFalse(manifest.exists(), brief)
            self.assertEqual(inventory(ws), before, brief)
        ws = with_sibling(self.project / 'next')
        board = ws / 'task-board.md'
        board.write_text(board.read_text() + '| %s | Open sibling-homed | ../%s/tasks/%s-x.md | none | pending | Draft |\n'
                         % (t(4), SIB, t(3)))
        (code, _, err), _, _ = self.diagnose(ws, next_wave=[t(4)])
        self.assertEqual(code, 2, err[-200:])
        self.assertIn('declared-brief-missing:' + t(4), err)

    def test_readiness_reads_a_sibling_dependency_from_the_copied_board(self):
        found = {}
        for status in ('Complete', 'Draft'):
            self.project = self.root / ('project-' + status)
            ws = with_sibling(self.project)
            sibling(self.project, tasks={t(3): status})
            brief = ws / ('tasks/%s.md' % t(2))
            old = '- **Depends on**: %s.' % t(1)
            self.assertIn(old, brief.read_text())
            brief.write_text(brief.read_text().replace(old, '- **Depends on**: %s, %s [%s].' % (t(1), t(3), SIB)))
            job, manifest = self.prepare(ws, next_wave=[t(2)])
            self.run_compact('verify', '--job', job)
            observation = json.loads((job / 'receipts/readiness.json').read_text())['next_wave'][0]
            found[status] = (observation['dependencies'], observation['findings'])
        dependencies, findings = found['Complete']
        self.assertIn({'task': t(3), 'sibling': SIB, 'state': 'Complete'}, dependencies)
        self.assertFalse([f for f in findings if t(3) in f], findings)
        dependencies, findings = found['Draft']
        self.assertIn('dependency-not-complete:%s [%s]' % (t(3), SIB), findings)


if __name__ == '__main__':
    unittest.main()
