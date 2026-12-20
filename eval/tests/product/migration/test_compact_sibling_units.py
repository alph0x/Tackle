"""Fast unit checks of the sibling route helpers in skills/tackle/scripts/migrate/compact.py and of the base lines of
every function the route reopens, of `sibling_table` in skills/tackle/scripts/plan_view.py and of the timeout check in
skills/tackle/scripts/lint_runner.py, whose pin the route moves, on in-memory file maps and small temporary trees (no lint row, no whole route)."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import stat
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from maintaining.install_root import current_root

SPEC = importlib.util.spec_from_file_location('tackle_sibling_units', current_root(ROOT) / 'scripts/migrate/compact.py')
compact = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(compact)
# The supported target is the one the installed catalog names; each release's migration step moves both together.
TARGET = json.loads((current_root(ROOT) / 'references/guides/migration-catalog.json').read_text())['target_methodology']
# A release version has exactly three numeric parts, so the target with a fourth is a near miss no release can carry.
UNSUPPORTED_TARGET = TARGET + '.0'

HEADER = '| Task | What | Brief | Depends on | Verification | Status |\n|---|---|---|---|---|---|\n'
SIBLINGS = ('# Agents\n\n## Sibling workspaces\n\n| Sibling | Path | Relation |\n|---|---|---|\n'
            '| sib | `docs/plans/sib-ws` | split |\n| far | `docs/plans/far-ws` | split |\n')


def board(rows, schema='5', header=HEADER):
    return ('# Task board\n\nSchema: tackle-workspace/%s\n\n' % schema + header + ''.join(
        '| %s | Work | %s | %s | pending | %s |\n' % row for row in rows)).encode()


def files(rows, agents=SIBLINGS, schema='5', extra=None):
    found = {'task-board.md': board(rows, schema), 'plan.md': b'# Plan\n'}
    if agents is not None:
        found['AGENTS.md'] = agents.encode()
    found.update(extra or {})
    return found


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data if isinstance(data, bytes) else data.encode())
    return path


class Lab:
    def __enter__(self):
        self.handle = tempfile.TemporaryDirectory()
        return Path(os.path.realpath(self.handle.name))

    def __exit__(self, *exc):
        for current, directories, names in os.walk(self.handle.name):
            os.chmod(current, 0o700)
            for name in names:
                if not os.path.islink(os.path.join(current, name)):
                    os.chmod(os.path.join(current, name), 0o600)
        self.handle.cleanup()


class SiblingBindingTests(unittest.TestCase):
    def refusal(self, call):
        with self.assertRaises(compact.MigrationError) as caught:
            call()
        return str(caught.exception)

    def test_only_a_declared_sibling_tasks_brief_is_an_external_binding(self):
        ws = files([('T' '-03', '../sib-ws/tasks/T' '-03-x.md', 'none', 'Skipped'),
                    ('T' '-01', '`../far-ws/tasks/T' '-01.md`', 'none', 'Skipped'), ('T' '-02', 'tasks/T' '-02.md', 'none', 'Draft')])
        self.assertEqual(compact._siblings(ws), {'sib-ws': 'sib', 'far-ws': 'far'})
        self.assertEqual(compact._siblings(files([], agents=None)), {})
        self.assertEqual(compact._siblings(files([], schema='4')), {})
        declared = {'sib-ws': 'sib'}
        self.assertEqual(compact._external_brief('../sib-ws/tasks/T' '-03-x.md', declared), ('sib-ws', 'T' '-03-x.md'))
        for raw in ('../sib/tasks/T' '-03.md', '../other/tasks/T' '-03.md', '../sib-ws/tasks/.T' '-03.md', '../sib-ws/tasks/..',
                    '../sib-ws/tasks/T' '-03.txt', '../sib-ws/tasks/sub/T' '-03.md', '../sib-ws/other/T' '-03.md',
                    'x../sib-ws/tasks/T' '-03.md', '../sib-ws/tasks/T' '-03.md/', '../sib-ws/tasks/a\\b.md'):
            self.assertIsNone(compact._external_brief(raw, declared), raw)
        self.assertEqual(compact._declared_briefs(ws), {'T' '-03': '../sib-ws/tasks/T' '-03-x.md', 'T' '-01': '../far-ws/tasks/T' '-01.md',
                                                        'T' '-02': 'tasks/T' '-02.md'})
        self.assertEqual(compact._external_briefs(ws), [
            {'task': 'T' '-01', 'path': '../far-ws/tasks/T' '-01.md', 'sibling': 'far'},
            {'task': 'T' '-03', 'path': '../sib-ws/tasks/T' '-03-x.md', 'sibling': 'sib'}])
        self.assertEqual(compact._external_briefs(files([('T' '-02', 'tasks/T' '-02.md', 'none', 'Draft')])), [])
        for raw in ('../other/tasks/T' '-03.md', '../sib/tasks/T' '-03.md', '../sib-ws/tasks/../T' '-03.md'):
            self.assertEqual(self.refusal(lambda: compact._declared_briefs(files([('T' '-03', raw, 'none', 'Skipped')]))),
                             'unsafe-declared-brief:T' '-03: brief ' + raw + ' for task T' '-03 is outside the workspace')
        bindings = compact._declared_briefs(ws)
        self.assertEqual(self.refusal(lambda: compact._brief_path(ws, 'T' '-03', bindings)), 'declared-brief-missing:T' '-03')
        self.assertIsNone(compact._brief_path(ws, 'T' '-03', bindings, required=False))
        plan = {'observed': {'bucket': '5'}}
        compact._bind_external_briefs(plan, ws)
        self.assertEqual(plan['observed']['external_briefs'], compact._external_briefs(ws))
        plan = {'observed': {'bucket': '5'}}
        compact._bind_external_briefs(plan, files([('T' '-02', 'tasks/T' '-02.md', 'none', 'Draft')]))
        self.assertEqual(plan, {'observed': {'bucket': '5'}})

    def test_declared_briefs_keep_their_base_rules(self):
        self.assertEqual(compact._declared_briefs({'plan.md': b'# Plan\n'}), {})
        self.assertEqual(compact._declared_briefs(files([('T' '-01', 'tasks/T' '-01.md', 'none', 'Bogus')])), {})
        no_brief = '| Task | What | Status |\n|---|---|---|\n| T' '-01 | Work | Draft |\n'
        self.assertEqual(compact._declared_briefs({'task-board.md': ('Schema: tackle-workspace/5\n\n' + no_brief).encode()}), {})
        point = ('Schema: tackle-workspace/5\n\n| Point | Brief | Status |\n|---|---|---|\n| T' '-07 | tasks/T' '-07.md | Draft |\n').encode()
        self.assertEqual(compact._declared_briefs({'task-board.md': point}), {'T' '-07': 'tasks/T' '-07.md'})
        kept = files([('T' '-01', '`tasks/T' '-01.md`', 'none', 'Draft'), ('T' '-02', '—', 'none', 'Draft'), ('T' '-03', '-', 'none', 'Draft'),
                      ('T' '-04', 'n/a', 'none', 'Draft'), ('T' '-05', '', 'none', 'Draft'), ('X-06', '/abs.md', 'none', 'Draft')],
                     agents=None)
        self.assertEqual(compact._declared_briefs(kept), {'T' '-01': 'tasks/T' '-01.md'})
        for raw in ('/abs/T' '-01.md', 'tasks//T' '-01.md', 'tasks/./T' '-01.md', 'tasks/../T' '-01.md', 'tasks\\T' '-01.md', 'points/T' '-01.md',
                    'tasks/T' '-01.txt', 'docs/T' '-01.md', 'tasks/T' '-01.md/', './tasks/T' '-01.md'):
            self.assertEqual(self.refusal(lambda: compact._declared_briefs(files([('T' '-01', raw, 'none', 'Draft')], agents=None))),
                             'unsafe-declared-brief:T' '-01', raw)
        older = {'4': lambda rows: files(rows, agents=None, schema='4'),
                 '3': lambda rows: {'board.md': board(rows, schema='3')},
                 'pre-3': lambda rows: {'board.md': board(rows).replace(b'Schema: tackle-workspace/5\n', b'')}}
        for bucket, make in older.items():
            self.assertEqual(compact.schema.schema_of(make([])), bucket)
            self.assertEqual(compact._declared_briefs(make([('T' '-01', 'points/T' '-01.md', 'none', 'Draft'),
                                                            ('T' '-02', 'tasks/T' '-02.md', 'none', 'Draft')])),
                             {'T' '-01': 'points/T' '-01.md', 'T' '-02': 'tasks/T' '-02.md'}, bucket)
            self.assertEqual(self.refusal(lambda: compact._declared_briefs(make([('T' '-01', 'docs/T' '-01.md', 'none', 'Draft')]))),
                             'unsafe-declared-brief:T' '-01', bucket)
    def test_sibling_table_reads_only_valid_declared_rows(self):
        table = compact.plan_view.sibling_table
        self.assertEqual(table(SIBLINGS), {'sib': ('docs/plans/sib-ws', 'split'), 'far': ('docs/plans/far-ws', 'split')})
        text = ('# A\n\n## Other\n| Sibling | Path | Relation |\n|---|---|---|\n| no | `docs/plans/no` | x |\n'
                '## Sibling workspaces\n\nprose | not a row\n| Sibling | Path | Relation |\n|---|---|---|\n'
                '| ok | docs/plans/ok-ws | r' '1 |\n| Bad | `docs/plans/bad` | r |\n| bad2 | `docs/other/bad2` | r |\n'
                '| bad3 | `docs/plans/Bad3` | r |\n| ok | `docs/plans/again` | r |\n| four | `docs/plans/four` | r | x |\n'
                '|\n| two | `docs/plans/two` | r' '2 |\n## Next\n| late | `docs/plans/late` | r |\n')
        self.assertEqual(table(text), {'ok': ('docs/plans/ok-ws', 'r' '1'), 'two': ('docs/plans/two', 'r' '2')})
        self.assertEqual(table('## Sibling workspaces\n| sib | `docs/plans/sib` | r |\n'), {})
        self.assertEqual(table('## Sibling workspaces\n| Sibling | Path |\n|---|---|\n| sib | `docs/plans/sib` |\n'), {})
        self.assertEqual(table('# none\n'), {})
        self.assertEqual(table('## Sibling workspaces\n| Sibling | Path | Relation |\n|---|---|---|\n| s | `docs/plans/s` | r |\n'),
                         {'s': ('docs/plans/s', 'r')})
        self.assertEqual(table('## Sibling workspaces\n\n| a | `docs/plans/a` | r |\n| b | `docs/plans/b` | r |\n'), {})
        self.assertEqual(table('## Sibling workspaces\n\n| Sibling | Path | Relation |\n|---|---|---|\nn1 | `docs/plans/n1` | r |\n'
                               '| n2 | `docs/plans/n2` | r\nn3 | `docs/plans/n3` | r\n| ok | `docs/plans/ok` | r |\n'), {'ok': ('docs/plans/ok', 'r')})
        with Lab() as lab:
            ws = lab / 'docs/plans/demo'
            write(ws / 'AGENTS.md', SIBLINGS)
            found = compact.plan_view.declared_siblings(ws)
            self.assertEqual(list(found), ['sib', 'far'])
            self.assertEqual(found['sib'], (compact.plan_view.repo_root(ws) / 'docs/plans/sib-ws', 'split'))


class RunnerPinTests(unittest.TestCase):
    def test_the_runner_whose_pin_moves_still_refuses_a_non_finite_timeout(self):
        import lint_runner
        before = os.getcwd()
        with Lab() as lab:
            os.chdir(lab)
            try:
                for value in ('Infinity', '-1', '0', '"10"'):
                    write(lab / 'lint.json', '{"slug": "demo", "timeout_seconds": %s}' % value)
                    with self.assertRaises(ValueError) as caught:
                        lint_runner.prepare_lint('lint.json')
                    self.assertEqual(str(caught.exception), 'timeout_seconds must be a finite positive number', value)
            finally:
                os.chdir(before)


class SiblingInputTests(unittest.TestCase):
    def test_sibling_inputs_are_exactly_the_boards_and_the_briefs_they_name(self):
        ws = files([('T' '-03', '../sib-ws/tasks/T' '-03-x.md', 'none', 'Skipped'), ('T' '-02', 'tasks/T' '-02.md', 'none', 'Draft')])
        self.assertEqual(compact._sibling_inputs(ws, 'demo'), ['docs/plans/far-ws/task-board.md', 'docs/plans/sib-ws/task-board.md',
                                                              'docs/plans/sib-ws/tasks/T' '-03-x.md'])
        self.assertEqual(compact._sibling_inputs(ws, 'sib-ws'), ['docs/plans/far-ws/task-board.md'])
        refused = files([('T' '-03', '../nowhere/tasks/T' '-03.md', 'none', 'Skipped')])
        self.assertEqual(compact._sibling_inputs(refused, 'demo'), ['docs/plans/far-ws/task-board.md', 'docs/plans/sib-ws/task-board.md'])
        self.assertEqual(compact._sibling_inputs(files([], agents=None), 'demo'), [])
        names = {'sib-ws'}
        for rel in ('docs/plans/sib-ws/task-board.md', 'docs/plans/sib-ws/tasks/T' '-03.md'):
            self.assertTrue(compact._is_sibling_input(rel, names), rel)
        for rel in ('docs/plans/other/task-board.md', 'docs/plans/sib-ws/plan.md', 'docs/plans/sib-ws/tasks/T' '-03.txt',
                    'docs/plans/sib-ws/tasks/sub/T' '-03.md', 'docs/plan/sib-ws/task-board.md', 'doc/plans/sib-ws/task-board.md',
                    'docs/plans/sib-ws/notes/T' '-03.md', 'docs/plans/sib-ws', 'docs/plans/sib-ws/task-board.md/x',
                    'docs/plans/sib-ws/tasks/T' '-03.md/x'):
            self.assertFalse(compact._is_sibling_input(rel, names), rel)
        with Lab() as lab:
            checkpoint = lab / 'checkpoint'
            for name, data in ws.items():
                write(checkpoint / name, data)
            for source, expected in (('demo', {'sib-ws', 'far-ws'}), ('sib-ws', {'far-ws'})):
                write(lab / 'state.json', json.dumps({'checkpoint': str(checkpoint), 'source': str(lab / 'docs/plans' / source)}))
                self.assertEqual(compact._job_siblings(lab), expected)
            write(checkpoint / 'plan.md', 'Gate: Lite\n')
            self.assertEqual(compact._job_siblings(lab), set())


class MirrorTests(unittest.TestCase):
    def test_mirrors_are_read_without_links_and_placed_read_only(self):
        with Lab() as lab:
            write(lab / 'a/b.txt', b'data')
            (lab / 'a/dir').mkdir()
            os.symlink(str(lab / 'a'), str(lab / 'link'))
            os.symlink(str(lab / 'a/b.txt'), str(lab / 'a/final'))
            self.assertEqual(compact._project_bytes(lab, 'a/b.txt'), b'data')
            for rel in ('a/missing', 'a/dir', 'link/b.txt', 'a/final', 'missing/b.txt'):
                self.assertIsNone(compact._project_bytes(lab, rel), rel)
            with self.assertRaises(OSError):
                compact._project_bytes(lab / 'absent', 'a')
            target = lab / 'target'
            target.mkdir()
            compact._place_mirror(target, 'x/y/z.md', b'one', 0o400, 'conflict:')
            self.assertEqual((target / 'x/y/z.md').read_bytes(), b'one')
            self.assertEqual(stat.S_IMODE((target / 'x/y/z.md').stat().st_mode), 0o400)
            compact._place_mirror(target, 'x/y/z.md', b'one', 0o400, 'conflict:')
            compact._place_mirror(target, 'x/w.md', b'two', 0o600, 'other:')
            self.assertEqual(stat.S_IMODE((target / 'x/w.md').stat().st_mode), 0o600)
            for rel, data, code in (('x/y/z.md', b'changed', 'conflict:x/y/z.md'), ('x/y', b'one', 'conflict:x/y'),
                                    ('link/q.md', b'q', 'conflict:link/q.md')):
                if rel.startswith('link'):
                    os.symlink(str(lab / 'a'), str(target / 'link'))
                with self.assertRaises(compact.PendingError) as caught:
                    compact._place_mirror(target, rel, data, 0o400, 'conflict:')
                self.assertEqual(str(caught.exception), code)
            self.assertFalse((lab / 'a/q.md').exists())

    def project(self, lab, lite=False):
        project = lab / 'project'
        ws = project / 'docs/plans/demo'
        write(ws / 'plan.md', ('Gate: Lite\n' if lite else '# Plan\n') + 'See src/a.py:1 — "alpha" and src/gone.py:1 — "x".\n')
        write(ws / 'reference.md', 'See docs/plans/other/x.md:1 — "y", ../up.md:1 — "q", src/dir.py:1 — "d" and ref/r.txt:1 — "r".\n')
        write(ws / 'tasks/T' '-01.md', 'Uses lib/b.txt:2 — "beta" and src/a.py:3-4 — "alpha".\n'.encode() + b'\xff\n')
        write(ws / 'tasks/.hidden.md', 'hidden/h.txt:1 — "h"\n')
        write(ws / 'tasks/T' '-01.txt', 'other/o.txt:1 — "o"\n')
        (ws / 'tasks/folder.md').mkdir()
        write(project / 'src/a.py', b'alpha\n')
        write(project / 'lib/b.txt', b'one\nbeta\n')
        write(project / 'ref/r.txt', b'r\n')
        (project / 'src/dir.py').mkdir()
        write(project / 'hidden/h.txt', b'h')
        write(project / 'other/o.txt', b'o')
        write(project / 'docs/plans/other/x.md', b'y')
        write(project / 'docs/plans/sib-ws/task-board.md', b'sibling board')
        write(project / 'docs/plans/sib-ws/tasks/T' '-03-x.md', b'sibling brief')
        copy = lab / 'copy/docs/plans/demo'
        for name in ('plan.md', 'reference.md', 'tasks/T' '-01.md', 'tasks/.hidden.md', 'tasks/T' '-01.txt'):
            write(copy / name, (ws / name).read_bytes())
        (copy / 'tasks/folder.md').mkdir()
        write(copy / 'AGENTS.md', SIBLINGS)
        write(copy / 'task-board.md', board([('T' '-03', '../sib-ws/tasks/T' '-03-x.md', 'none', 'Skipped')]))
        return ws, copy

    def test_citation_and_sibling_mirrors_keep_the_base_rules(self):
        with Lab() as lab:
            ws, copy = self.project(lab)
            descriptors = len(os.listdir('/dev/fd'))
            mirrored = compact._mirror_citations(ws, copy)
            self.assertEqual(len(os.listdir('/dev/fd')), descriptors)
            self.assertEqual(mirrored, [
                {'project_path': 'lib/b.txt', 'sha256': sha(b'one\nbeta\n')}, {'project_path': 'ref/r.txt', 'sha256': sha(b'r\n')},
                {'project_path': 'src/a.py', 'sha256': sha(b'alpha\n')},
                {'project_path': 'docs/plans/sib-ws/task-board.md', 'sha256': sha(b'sibling board')},
                {'project_path': 'docs/plans/sib-ws/tasks/T' '-03-x.md', 'sha256': sha(b'sibling brief')}])
            target = lab / 'copy'
            self.assertEqual(stat.S_IMODE((target / 'src/a.py').stat().st_mode), 0o600)
            self.assertEqual(stat.S_IMODE((target / 'docs/plans/sib-ws/task-board.md').stat().st_mode), 0o400)
            self.assertFalse((target / 'docs/plans/far-ws').exists())
            self.assertEqual(compact._mirror_citations(ws, copy), mirrored)
            self.assertEqual(compact._mirror_citations(lab / 'project/docs/demo', copy), [])
            self.assertEqual(compact._mirror_citations(lab / 'project/plans/demo', copy), [])
            self.assertEqual(compact._mirror_citations(lab / 'project/docs/other/demo', copy), [])
            self.assertEqual(compact._mirror_citations(ws, lab / 'copy/docs/plans/absent'), [])
        with Lab() as lab:
            ws, copy = self.project(lab, lite=True)
            self.assertEqual(compact._mirror_citations(ws, copy), [{'project_path': 'ref/r.txt', 'sha256': sha(b'r\n')},
                                                                  {'project_path': 'src/a.py', 'sha256': sha(b'alpha\n')}])
        with Lab() as lab:
            ws, copy = self.project(lab)
            os.rename(copy / 'tasks', copy / 'gone')
            (copy / 'AGENTS.md').unlink()
            self.assertEqual(compact._mirror_citations(ws, copy), [{'project_path': 'ref/r.txt', 'sha256': sha(b'r\n')},
                                                                  {'project_path': 'src/a.py', 'sha256': sha(b'alpha\n')}])
        with Lab() as lab:
            ws, copy = self.project(lab)
            write(lab / 'copy/src/a.py', b'different')
            with self.assertRaises(compact.PendingError) as caught:
                compact._mirror_citations(ws, copy)
            self.assertEqual(str(caught.exception), 'mirrored-citation-conflict:src/a.py')
        with Lab() as lab:
            ws, copy = self.project(lab)
            write(lab / 'copy/docs/plans/sib-ws/task-board.md', b'different')
            with self.assertRaises(compact.PendingError) as caught:
                compact._mirror_citations(ws, copy)
            self.assertEqual(str(caught.exception), 'mirrored-sibling-conflict:docs/plans/sib-ws/task-board.md')

    def job(self, lab, receipts):
        job = lab / 'job'
        checkpoint = job / 'checkpoint'
        write(checkpoint / 'AGENTS.md', SIBLINGS)
        write(checkpoint / 'task-board.md', board([('T' '-03', '../sib-ws/tasks/T' '-03-x.md', 'none', 'Skipped')]))
        project = lab / 'project'
        write(project / 'docs/plans/sib-ws/task-board.md', b'board')
        write(project / 'src/a.py', b'alpha')
        write(job / 'state.json', json.dumps({'checkpoint': str(checkpoint), 'source': str(project / 'docs/plans/demo')}))
        entries = [{'project_path': 'src/a.py', 'sha256': sha(b'alpha')},
                   {'project_path': 'docs/plans/sib-ws/task-board.md', 'sha256': sha(b'board')}]
        for name, stage, folder in receipts:
            write(job / folder / 'src/a.py', b'alpha')
            write(job / folder / 'docs/plans/sib-ws/task-board.md', b'board')
            write(job / 'receipts' / name, json.dumps({'stage': stage, 'cwd': str(job / folder), 'mirrored': entries}))
        return job, project

    STAGES = (('source-capture.json', 'source-diagnostic', 'source-project'), ('pre-stamp.json', 'pre-stamp', 'candidate-project'),
              ('post-stamp.json', 'post-stamp', 'candidate-project'),
              ('restore-diagnostic.json', 'restore-diagnostic', 'restore-diagnostic-project'))

    def pending(self, call):
        with self.assertRaises(compact.PendingError) as caught:
            call()
        return str(caught.exception)

    def test_mirror_validation_and_recheck_hold_every_capture(self):
        with Lab() as lab:
            job, project = self.job(lab, self.STAGES)
            compact._recheck_mirrors(job)
            cwd = job / 'source-project'
            good = {'project_path': 'src/a.py', 'sha256': sha(b'alpha')}
            compact._validate_mirror(good, cwd, 'stage')
            compact._validate_mirror({'project_path': 'docs/plans/sib-ws/task-board.md', 'sha256': sha(b'board')}, cwd, 'stage', {'sib-ws'})
            for entry, siblings, rel in (
                    (dict(good, extra=1), None, 'src/a.py'), ({'sha256': sha(b'alpha')}, None, 'None'), ('text', None, 'None'),
                    ({'project_path': '../a.py', 'sha256': sha(b'alpha')}, None, '../a.py'),
                    ({'project_path': 'docs/plans/sib-ws/task-board.md', 'sha256': sha(b'board')}, set(), 'docs/plans/sib-ws/task-board.md'),
                    ({'project_path': 'docs/plans/sib-ws/plan.md', 'sha256': sha(b'board')}, {'sib-ws'}, 'docs/plans/sib-ws/plan.md'),
                    (dict(good, sha256=sha(b'alpha').upper()), None, 'src/a.py'), (dict(good, sha256=sha(b'alpha')[:63]), None, 'src/a.py'),
                    (dict(good, sha256=sha(b'other')), None, 'src/a.py'), ({'project_path': 'src/none.py', 'sha256': sha(b'x')}, None, 'src/none.py')):
                self.assertEqual(self.pending(lambda: compact._validate_mirror(entry, cwd, 'stage', siblings)),
                                 'mirrored-citation-drift:stage:' + rel)
            write(project / 'src/a.py', b'changed in the project only')
            compact._recheck_mirrors(job)
        for name, stage, folder in self.STAGES:
            with Lab() as lab:
                job, project = self.job(lab, [(name, stage, folder)])
                compact._recheck_mirrors(job)
                write(project / 'docs/plans/sib-ws/task-board.md', b'drift')
                self.assertEqual(self.pending(lambda: compact._recheck_mirrors(job)),
                                 'mirrored-sibling-drift:' + stage + ':docs/plans/sib-ws/task-board.md')
                (project / 'docs/plans/sib-ws/task-board.md').unlink()
                self.assertEqual(self.pending(lambda: compact._recheck_mirrors(job)),
                                 'mirrored-sibling-drift:' + stage + ':docs/plans/sib-ws/task-board.md')
                write(job / folder / 'src/a.py', b'copy changed')
                self.assertEqual(self.pending(lambda: compact._recheck_mirrors(job)), 'mirrored-citation-drift:' + stage + ':src/a.py')
                capture = json.loads((job / 'receipts' / name).read_text())
                for change in ({'stage': 'other'}, {'cwd': str(job)}, {'mirrored': {}}):
                    write(job / 'receipts' / name, json.dumps(dict(capture, **change)))
                    self.assertEqual(self.pending(lambda: compact._recheck_mirrors(job)), 'native-capture-binding-conflict:' + stage)


class DependencyTests(unittest.TestCase):
    def test_a_sibling_dependency_reads_the_mirrored_board(self):
        with Lab() as lab:
            candidate = lab / 'docs/plans/demo'
            candidate.mkdir(parents=True)
            write(lab / 'docs/plans/sib-ws/task-board.md', board([('T' '-03', 'tasks/T' '-03.md', 'none', 'Complete'),
                                                                   ('T' '-04', 'tasks/T' '-04.md', 'none', 'Draft')]))
            ws = files([])
            gaps = ['earlier']
            found = compact._dependencies(candidate, ws, {'T' '-01': 'Complete', 'T' '-02': 'Draft'},
                                          'T' '-01, T' '-03 [sib], T' '-04 [sib], T' '-09 [sib], T' '-05 [far], T' '-06 [none], T' '-02, T' '-07-a', gaps)
            self.assertEqual(found, [
                {'task': 'T' '-03', 'sibling': 'sib', 'state': 'Complete'}, {'task': 'T' '-04', 'sibling': 'sib', 'state': 'Draft'},
                {'task': 'T' '-09', 'sibling': 'sib', 'state': 'unknown'}, {'task': 'T' '-05', 'sibling': 'far', 'state': 'unknown'},
                {'task': 'T' '-06', 'sibling': 'none', 'state': 'unknown'},
                {'task': 'T' '-01', 'state': 'Complete'}, {'task': 'T' '-02', 'state': 'Draft'}, {'task': 'T' '-07-a', 'state': 'unknown'}])
            self.assertEqual(gaps, ['earlier', 'dependency-not-complete:T' '-04 [sib]', 'dependency-not-complete:T' '-09 [sib]',
                                    'dependency-not-complete:T' '-05 [far]', 'dependency-not-complete:T' '-06 [none]',
                                    'dependency-not-complete:T' '-02', 'dependency-not-complete:T' '-07-a'])
            gaps = []
            self.assertEqual(compact._dependencies(candidate, files([], agents=None), {}, 'T' '-03 [sib]', gaps),
                             [{'task': 'T' '-03', 'sibling': 'sib', 'state': 'unknown'}])
            self.assertEqual(compact._dependencies(candidate, ws, {}, 'none', gaps), [])


class ManifestTests(unittest.TestCase):
    def test_observed_keys_admit_bindings_only_as_a_sorted_non_empty_list(self):
        base = {'bucket': '5', 'methodology': None, 'classification': 'unknown'}
        entry = {'task': 'T' '-01', 'path': '../sib-ws/tasks/T' '-01.md', 'sibling': 'sib'}
        compact._observed_keys(dict(base))
        compact._observed_keys(dict(base, external_briefs=[entry, dict(entry, task='T' '-02')]))
        for observed, code in (
                ([], 'invalid-observed-keys'), (dict(base, extra=1), 'invalid-observed-keys'),
                ({'bucket': '5', 'methodology': None}, 'invalid-observed-keys'),
                (dict(base, external_briefs=[]), 'invalid-observed-external-briefs'),
                (dict(base, external_briefs=entry), 'invalid-observed-external-briefs'),
                (dict(base, external_briefs=['T' '-01']), 'invalid-observed-external-briefs'),
                (dict(base, external_briefs=[dict(entry, extra='x')]), 'invalid-observed-external-briefs'),
                (dict(base, external_briefs=[{'task': 'T' '-01', 'path': 'p'}]), 'invalid-observed-external-briefs'),
                (dict(base, external_briefs=[dict(entry, sibling=None)]), 'invalid-observed-external-briefs'),
                (dict(base, external_briefs=[dict(entry, task='T' '-02'), entry]), 'invalid-observed-external-briefs'),
                (dict(base, external_briefs=[entry, entry]), 'invalid-observed-external-briefs')):
            with self.assertRaises(compact.MigrationError) as caught:
                compact._observed_keys(observed)
            self.assertEqual(str(caught.exception), code, observed)


def fixture(lab, siblings=False, receipt=True):
    """The lint pass-full workspace as schema 5 at 10.2.0 under lab/project; with `siblings`, T""" """-03 is bound into `sib-ws`."""
    sys.path.insert(0, str(ROOT / 'eval/tests/product/lint/rows'))
    import test_lint_rows
    project = lab / 'project'
    project.mkdir()
    test_lint_rows.materialize(project, 'pass-full')
    ws = project / 'docs/plans/demo'
    write(ws / 'AGENTS.md', '# Agents\n\n**Methodology: Tackle 10.2.0**\n' + (SIBLINGS if siblings else ''))
    write(ws / '.context-lock', b'')
    report = ws / 'reports/T' '-01-report.md'
    if receipt and '**Brief sha256**' not in report.read_text():
        digest = sha((ws / 'tasks/T' '-01.md').read_bytes())
        report.write_text(report.read_text().replace('**Remains**:', '**Brief sha256**: ' + digest + '\n**Remains**:', 1))
        write(ws / 'history.md', (ws / 'history.md').read_text() + '\n- Brief sha256 T' '-01: ' + digest + '\n')
    if siblings:
        write(ws / 'task-board.md', (ws / 'task-board.md').read_text() + '| T' '-03 | Moved | ../sib-ws/tasks/T' '-03-x.md | none | pending | Skipped |\n')
        write(ws / 'plan.md', (ws / 'plan.md').read_text().replace('| T' '-02 | Experiment |\n', '| T' '-02 | Experiment |\n| T' '-03 | Moved |\n'))
    return ws


def context_for(lab, name='context.json'):
    value = {'workspace': 'demo', 'target': TARGET, 'next_wave': [], 'optional_requests': [], 'date': '2026-12-18',
             'run_id': 'units', 'boundary': {'at_boundary': True, 'source_receipt_sha256': 'a' * 64}}
    return write(lab / name, json.dumps(value)), value


class Args:
    def __init__(self, **values):
        self.__dict__.update(values)


class DiagnoseCommandTests(unittest.TestCase):
    ROWS = [{'row': 3, 'verdict': 'FAIL', 'stdout': ''}, {'row': 5, 'verdict': 'FAIL', 'stdout': ''},
            {'row': 9, 'verdict': 'ERROR', 'stdout': ''}, {'row': 16, 'verdict': 'PASS', 'stdout': 'terminal before start'},
            {'row': 2, 'verdict': 'PASS', 'stdout': ''}]

    def run_diagnose(self, lab, ws, rows, **change):
        path, _ = context_for(lab)
        values = dict(workspace=str(ws), target=TARGET, context=str(path), output=str(lab / 'out/manifest.json'))
        values.update(change)
        (lab / 'out').mkdir(exist_ok=True)
        seen = []
        real, compact._lint_preflight = compact._lint_preflight, lambda root, tree, plan: seen.append(plan) or {'rows': rows, 'plan': plan['operation_id']}
        real_err, sys.stderr = sys.stderr, __import__('io').StringIO()
        try:
            code = compact._cmd_diagnose(Args(**values))
            return code, sys.stderr.getvalue(), seen
        finally:
            compact._lint_preflight = real
            sys.stderr = real_err

    def test_diagnose_writes_the_manifest_its_preflight_and_one_advisory_line(self):
        with Lab() as lab:
            ws = fixture(lab)
            code, message, seen = self.run_diagnose(lab, ws, self.ROWS)
            self.assertEqual(code, 0)
            out = lab / 'out/manifest.json'
            sidecar = lab / 'out/manifest.lint.json'
            plan = json.loads(out.read_text())
            self.assertEqual(seen[0], plan)
            self.assertEqual(out.read_bytes(), compact._canonical(plan))
            self.assertEqual(sidecar.read_bytes(), compact._canonical({'rows': self.ROWS, 'plan': plan['operation_id']}))
            self.assertEqual(stat.S_IMODE(out.stat().st_mode), 0o600)
            self.assertEqual(stat.S_IMODE(sidecar.stat().st_mode), 0o600)
            tree = compact._tree(ws)
            self.assertEqual(plan['source']['path'], str(ws))
            self.assertEqual(plan['source']['inventory'], tree.inventory)
            self.assertEqual(plan['source']['sha256'], compact._inventory_sha(tree.inventory))
            self.assertEqual(plan['tool_sha256'], sha(Path(compact.__file__).read_bytes()))
            self.assertEqual(plan['install_sha256'], compact._install_identity(Path(compact.__file__).resolve().parents[2]))
            self.assertEqual(plan['operation_id'], sha(compact._canonical({k: v for k, v in plan.items() if k != 'operation_id'})))
            self.assertEqual(set(plan['observed']), {'bucket', 'methodology', 'classification'})
            self.assertEqual(compact._manifest(out), plan)
            self.assertEqual(message, 'compact:lint-preflight advisory, verify remains the gate: FAIL rows 3,5; ERROR rows 9: '
                             + str(sidecar) + '\n')
            rows = [{'row': 16, 'verdict': 'FAIL', 'stdout': 'x terminal before start'}, {'row': 4, 'verdict': 'FAIL', 'stdout': 'terminal before start'}]
            code, message, _ = self.run_diagnose(lab, ws, rows, output=str(lab / 'out/second.json'))
            self.assertEqual(message, 'compact:lint-preflight advisory, verify remains the gate: FAIL rows 16,4; ERROR rows none: '
                             + str(lab / 'out/second.lint.json')
                             + '; row 16 terminal before start: record.py kind reconcile repairs an orphan terminal\n')
            code, message, _ = self.run_diagnose(lab, ws, [{'row': 16, 'verdict': 'FAIL', 'stdout': 'other'}], output=str(lab / 'out/third.json'))
            self.assertEqual(message, 'compact:lint-preflight advisory, verify remains the gate: FAIL rows 16; ERROR rows none: '
                             + str(lab / 'out/third.lint.json') + '\n')
            rows = [{'row': 4, 'verdict': 'FAIL', 'stdout': 'terminal before start'}, {'row': 6, 'verdict': 'ERROR', 'stdout': ''},
                    {'row': 7, 'verdict': 'ERROR', 'stdout': ''}]
            code, message, _ = self.run_diagnose(lab, ws, rows, output=str(lab / 'out/fourth.json'))
            self.assertEqual(message, 'compact:lint-preflight advisory, verify remains the gate: FAIL rows 4; ERROR rows 6,7: '
                             + str(lab / 'out/fourth.lint.json') + '\n')
            real = compact.diagnose
            def with_gaps(files, context, catalog):
                plan = real(files, context, catalog)
                plan['manual'] = plan['manual'] + [{'id': 'R:T' '-08', 'reason': 'closed: history-line-missing: x'},
                                                   {'id': 'R:T' '-09', 'reason': 'closed: other'}]
                return plan
            compact.diagnose = with_gaps
            try:
                code, message, _ = self.run_diagnose(lab, ws, [], output=str(lab / 'out/fifth.json'))
            finally:
                compact.diagnose = real
            self.assertEqual(message, 'compact:lint-preflight advisory, verify remains the gate: FAIL rows none; ERROR rows none: '
                             + str(lab / 'out/fifth.lint.json') + '; closed receipts pending: T' '-08 history-line-missing: x, T' '-09 other\n')
        with Lab() as lab:
            ws = fixture(lab, siblings=True, receipt=False)
            code, message, _ = self.run_diagnose(lab, ws, [])
            plan = json.loads((lab / 'out/manifest.json').read_text())
            self.assertEqual(plan['observed']['external_briefs'], [{'task': 'T' '-03', 'path': '../sib-ws/tasks/T' '-03-x.md', 'sibling': 'sib'}])
            self.assertEqual(compact._manifest(lab / 'out/manifest.json'), plan)
            gaps = [row for row in plan['manual'] if row['id'].startswith('R:')]
            self.assertTrue(gaps)
            self.assertEqual(message, 'compact:lint-preflight advisory, verify remains the gate: FAIL rows none; ERROR rows none: '
                             + str(lab / 'out/manifest.lint.json') + '; closed receipts pending: '
                             + ', '.join(row['id'][2:] + ' ' + row['reason'].split(': ', 1)[1] for row in gaps) + '\n')

    def test_diagnose_refuses_before_writing(self):
        with Lab() as lab:
            ws = fixture(lab)
            (lab / 'taken.json').write_text('x')
            (lab / 'side.lint.json').write_text('x')
            other, _ = context_for(lab, 'other.json')
            other.write_text(other.read_text().replace('"demo"', '"other"'))
            for change, code in (({'target': UNSUPPORTED_TARGET}, 'unsupported-target'), ({'context': str(other)}, 'workspace-context-mismatch'),
                                 ({'output': str(lab / 'taken.json')}, 'output-must-be-new-absolute'),
                                 ({'output': str(lab / 'side.json')}, 'lint-preflight-must-be-new'),
                                 ({'output': str(ws / 'inside.json')}, 'output-must-be-external'),
                                 ({'output': str(lab / 'absent/m.json')}, 'missing-output-parent'),
                                 ({'output': 'relative.json'}, 'output-must-be-canonical-absolute'),
                                 ({'workspace': str(lab / 'nowhere')}, 'missing-workspace'),
                                 ({'workspace': str(ws / 'plan.md')}, 'workspace-must-be-directory'),
                                 ({'context': str(lab / 'none.json')}, 'missing-context')):
                with self.assertRaises(compact.MigrationError) as caught:
                    self.run_diagnose(lab, ws, [], **change)
                self.assertEqual(str(caught.exception), code, change)
            self.assertFalse((lab / 'out/manifest.json').exists())
            self.assertFalse((lab / 'side.json').exists())
            self.assertFalse((ws / 'inside.json').exists())


class ManifestLoaderTests(unittest.TestCase):
    def setUp(self):
        self.lab_handle = Lab()
        self.lab = self.lab_handle.__enter__()
        self.ws = fixture(self.lab)
        code, _, _ = DiagnoseCommandTests.run_diagnose(None, self.lab, self.ws, [])
        self.plan = json.loads((self.lab / 'out/manifest.json').read_text())
        self.count = 0

    def tearDown(self):
        self.lab_handle.__exit__(None, None, None)

    def load(self, plan, recompute=True, allow=False):
        if recompute:
            plan = dict(plan)
            plan['operation_id'] = sha(compact._canonical({k: v for k, v in plan.items() if k != 'operation_id'}))
        self.count += 1
        path = write(self.lab / ('m%d.json' % self.count), compact._canonical(plan))
        return compact._manifest(path, allow_source_missing=allow)

    def refuse(self, plan, code, recompute=True, allow=False):
        with self.assertRaises(compact.MigrationError) as caught:
            self.load(plan, recompute, allow)
        self.assertEqual(str(caught.exception), code, plan)

    def edit(self, path, value):
        plan = json.loads(json.dumps(self.plan))
        target = plan
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = value
        return plan

    def test_the_manifest_loader_refuses_each_malformed_field(self):
        plan = self.plan
        self.assertEqual(self.load(plan, recompute=False), plan)
        for path, code in ((self.lab / 'out', 'manifest-must-be-regular-file'), ('relative.json', 'manifest-must-be-canonical-absolute'),
                           (self.lab / 'none.json', 'missing-manifest')):
            with self.assertRaises(compact.MigrationError) as caught:
                compact._manifest(path)
            self.assertEqual(str(caught.exception), code)
        self.refuse(dict(plan, extra=1), 'invalid-manifest-keys')
        self.refuse({k: v for k, v in plan.items() if k != 'metrics'}, 'invalid-manifest-keys')
        self.refuse(dict(plan, schema='other'), 'invalid-manifest')
        self.refuse(dict(plan, operation_id=1), 'invalid-manifest', recompute=False)
        self.refuse(dict(plan, operation_id='A' * 64), 'invalid-manifest', recompute=False)
        self.refuse(dict(plan, operation_id='a' * 64), 'manifest-operation-id-mismatch', recompute=False)
        self.refuse(self.edit(['context', 'workspace'], 'Bad'), 'invalid-workspace-name')
        for key, code in (('catalog_sha256', 'invalid-catalog-hash'), ('tool_sha256', 'invalid-tool-hash'),
                          ('install_sha256', 'invalid-install-hash')):
            self.refuse(dict(plan, **{key: 'x'}), code)
        self.refuse(self.edit(['source', 'extra'], 1), 'invalid-manifest-source-keys')
        self.refuse(self.edit(['source', 'workspace'], 1), 'source-context-mismatch')
        self.refuse(self.edit(['source', 'workspace'], 'other'), 'source-context-mismatch')
        self.refuse(self.edit(['source', 'path'], str(self.lab / 'project/docs/plans/missing')), 'missing-source')
        moved = self.edit(['source', 'path'], str(self.lab / 'project/docs/plans/missing'))
        moved['context']['workspace'] = moved['source']['workspace'] = 'missing'
        self.assertEqual(self.load(moved, allow=True)['source']['path'], str(self.lab / 'project/docs/plans/missing'))
        self.refuse(self.edit(['source', 'path'], str(self.ws / 'plan.md')), 'source-must-be-directory')
        self.refuse(self.edit(['source', 'path'], str(self.lab / 'project/docs/plans')), 'source-context-mismatch')
        self.refuse(self.edit(['source', 'files_sha256'], 'x'), 'invalid-file-map-hash')
        self.refuse(self.edit(['source', 'sha256'], 'x'), 'invalid-source-inventory-hash')
        self.refuse(self.edit(['source', 'inventory'], []), 'invalid-source-inventory')
        self.refuse(self.edit(['source', 'sha256'], 'b' * 64), 'manifest-source-inventory-hash-mismatch')
        self.refuse(self.edit(['observed', 'extra'], 1), 'invalid-observed-keys')
        for bucket in ('pre-3', '3', '4', '5', 'lite', 'unknown'):
            self.assertEqual(self.load(self.edit(['observed', 'bucket'], bucket))['observed']['bucket'], bucket)
        for value in ('selected-active', 'started', 'interrupted', 'accepted-closed', 'unknown'):
            self.assertEqual(self.load(self.edit(['observed', 'classification'], value))['observed']['classification'], value)
        for methodology in (None, 'Tackle 9.0.0'):
            self.assertEqual(self.load(self.edit(['observed', 'methodology'], methodology))['observed']['methodology'], methodology)
        for key, value in (('bucket', '6'), ('classification', 'closed'), ('methodology', 1)):
            self.refuse(self.edit(['observed', key], value), 'invalid-observed-facts')

    def test_the_manifest_loader_admits_only_a_valid_binding_list(self):
        self.assertNotIn('external_briefs', self.plan['observed'])
        binding = [{'task': 'T' '-03', 'path': '../sib-ws/tasks/T' '-03-x.md', 'sibling': 'sib'}]
        self.assertEqual(self.load(self.edit(['observed', 'external_briefs'], binding))['observed']['external_briefs'], binding)
        self.refuse(self.edit(['observed', 'external_briefs'], []), 'invalid-observed-external-briefs')

    def test_the_manifest_loader_checks_every_obligation_and_action(self):
        row = dict(self.plan['obligations'][0])
        self.assertEqual(set(row), {'id', 'family', 'kind', 'state', 'sources', 'consumer', 'check', 'evidence'})
        action = {'family': 'S', 'effect': 'e', 'paths': [], 'preconditions': [], 'consent_source': None, 'consumer': 'c', 'postconditions': []}
        good = dict(self.plan, obligations=[row], actions=[action])
        self.assertEqual(self.load(good)['actions'], [action])
        for family in compact.FAMILIES:
            self.load(dict(good, obligations=[dict(row, family=family)], actions=[dict(action, family=family)]))
        for kind in ('required', 'optional'):
            self.load(dict(good, obligations=[dict(row, kind=kind)]))
        for state in ('satisfied', 'pending', 'not-applicable', 'unknown'):
            self.load(dict(good, obligations=[dict(row, state=state)]))
        self.load(dict(good, obligations=[dict(row, sources=['a', 'b'], evidence=[])]))
        for change, code in (({'extra': 1}, 'invalid-obligation-keys'), ({'family': 'X'}, 'invalid-obligation'),
                             ({'kind': 'other'}, 'invalid-obligation'), ({'state': 'done'}, 'invalid-obligation'),
                             ({'id': 1}, 'invalid-obligation'), ({'sources': 'a'}, 'invalid-obligation'),
                             ({'evidence': {}}, 'invalid-obligation'), ({'consumer': 1}, 'invalid-obligation-values'),
                             ({'check': None}, 'invalid-obligation-values'), ({'sources': ['a', 2]}, 'invalid-obligation-values')):
            self.refuse(dict(good, obligations=[row, dict(row, **change)]), code)
        for change, code in (({'extra': 1}, 'invalid-action-keys'), ({'family': 'X'}, 'invalid-action'), ({'effect': 1}, 'invalid-action'),
                             ({'paths': 'p'}, 'invalid-action'), ({'preconditions': None}, 'invalid-action'),
                             ({'postconditions': 'p'}, 'invalid-action')):
            self.refuse(dict(good, actions=[action, dict(action, **change)]), code)


BRIEF = ('# Task T' '-02 — Experiment\n\n- **Detail**: full\n- **Write scope**: `a.py`\n- **Depends on**: T' '-01, T' '-03 [sib]\n'
         '- **Related regression check**: the unit module\n\n## Acceptance check\n\n```sh\ntrue\n```\n\n## Notes\n\nNone.\n')


class ReadinessTests(unittest.TestCase):
    NATIVE = [{'row': 2, 'verdict': 'PASS'}, {'row': 3, 'verdict': 'FAIL'}, {'row': 7, 'verdict': 'PASS'},
              {'row': 18, 'verdict': 'PASS'}, {'row': 19, 'verdict': 'PASS'}]

    def readiness(self, lab, brief=BRIEF, status='Draft', native=NATIVE, next_wave=('T' '-02',)):
        ws = lab / 'project/docs/plans/demo'
        if not ws.exists():
            ws = fixture(lab, siblings=True)
            write(lab / 'project/docs/plans/sib-ws/task-board.md', board([('T' '-03', 'tasks/T' '-03-x.md', 'none', 'Complete')]))
        write(ws / 'tasks/T' '-02.md', brief)
        text = (ws / 'task-board.md').read_text()
        write(ws / 'task-board.md', text.replace(text.split('| T' '-02 |')[1].split('\n')[0], ' Experiment | tasks/T' '-02.md | T' '-01 | pending | %s |' % status))
        manifest = {'context': {'next_wave': list(next_wave)}, 'source': {'sha256': 's' * 64}}
        return compact._readiness(ws, manifest, native), ws

    def test_readiness_reports_every_next_wave_gap(self):
        with Lab() as lab:
            result, ws = self.readiness(lab)
            fields = compact._current_fields(BRIEF.encode())
            self.assertEqual(result, {
                'schema': 'tackle-migration-readiness/1', 'source_sha256': 's' * 64,
                'candidate_sha256': compact._inventory_sha(compact._inventory(ws)), 'bucket': '5',
                'next_wave': [{'task': 'T' '-02', 'path': 'tasks/T' '-02.md', 'sha256': sha(BRIEF.encode()), 'fields': fields,
                               'board_state': 'Draft', 'findings': [],
                               'dependencies': [{'task': 'T' '-03', 'sibling': 'sib', 'state': 'Complete'}, {'task': 'T' '-01', 'state': 'Complete'}]}],
                'native_readonly': [{'row': 2, 'verdict': 'PASS'}, {'row': 7, 'verdict': 'PASS'}, {'row': 18, 'verdict': 'PASS'},
                                    {'row': 19, 'verdict': 'PASS'}],
                'findings': []})
            self.assertEqual(self.readiness(lab, status='Ready to run')[0]['findings'], [])
            for brief, status, gaps in (
                    (BRIEF, 'In progress', ['not-unstarted']),
                    (BRIEF.replace('full', 'interface'), 'Draft', ['full-next-wave-contract-required']),
                    (BRIEF.replace('`a.py`', ' '), 'Draft', ['missing-write-scope']),
                    (BRIEF.replace('- **Write scope**: `a.py`\n', ''), 'Draft', ['missing-write-scope']),
                    (BRIEF.replace('## Acceptance check', '## Acceptance'), 'Draft', ['missing-acceptance-check']),
                    (BRIEF.replace('## Acceptance check', '## Acceptance and recovery'), 'Draft', []),
                    (BRIEF.replace('## Acceptance check', '## Check'), 'Draft', []),
                    (BRIEF.replace('```sh', '```bash'), 'Draft', []), (BRIEF.replace('```sh', '```shell'), 'Draft', []),
                    (BRIEF.replace('```sh', '```'), 'Draft', []),
                    (BRIEF.replace('```sh', '```python'), 'Draft', ['missing-acceptance-command']),
                    (BRIEF.replace('```sh\ntrue\n```', '```sh\n\n```'), 'Draft', ['missing-acceptance-command']),
                    (BRIEF.replace('## Acceptance check\n\n```sh\ntrue\n```\n\n## Notes', '## Acceptance check\n\nprose\n\n## Notes\n\n```sh\ntrue\n```'),
                     'Draft', ['missing-acceptance-command']),
                    (BRIEF.replace('- **Related regression check**: the unit module\n', ''), 'Draft', ['missing-regression-check']),
                    (BRIEF.replace('- **Related regression check**: the unit module\n', '').replace('## Notes', '## Regression checks'), 'Draft', []),
                    (BRIEF.replace('- **Related regression check**: the unit module\n', '').replace('## Notes', '## Regression check'), 'Draft', []),
                    (BRIEF.replace('the unit module', ' '), 'Draft', ['missing-regression-check']),
                    (BRIEF.replace('T' '-01, T' '-03 [sib]', 'T' '-02'), 'Draft', ['dependency-not-complete:T' '-02'])):
                result = self.readiness(lab, brief, status)[0]
                self.assertEqual(result['next_wave'][0]['findings'], gaps, (brief, status))
                self.assertEqual(result['findings'], ['T' '-02:' + gap for gap in gaps], (brief, status))
            for native in ([row for row in self.NATIVE if row['row'] != 19], [dict(row, verdict='WARN') if row['row'] == 7 else row for row in self.NATIVE]):
                self.assertEqual(self.readiness(lab, native=native)[0]['findings'], ['native-readiness-findings'])
            self.assertEqual(self.readiness(lab, next_wave=())[0]['next_wave'], [])
        with Lab() as lab:
            ws = lab / 'docs/plans/plain'
            write(ws / 'plan.md', '# Plan\n')
            result = compact._readiness(ws, {'context': {'next_wave': []}, 'source': {'sha256': 'x'}}, self.NATIVE)
            self.assertEqual((result['bucket'], result['findings']), ('unknown', ['current-structure-required', 'current-board-unknown']))
            write(ws / 'plan.md', 'Gate: Lite\n')
            result = compact._readiness(ws, {'context': {'next_wave': []}, 'source': {'sha256': 'x'}}, self.NATIVE)
            self.assertEqual((result['bucket'], result['findings']), ('lite', []))


if __name__ == '__main__':
    unittest.main()
