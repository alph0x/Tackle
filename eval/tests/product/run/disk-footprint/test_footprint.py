"""Disk footprint: scratch is removed only from its positive record, never at the cost of cited evidence.

A role's scratch left on disk is reported; removal refuses a path the record does not hold and a path whose
cited evidence is neither captured into the workspace nor regenerable; removal never follows a link, crosses
a filesystem or enters a reserved tree, which stays in place as counted residue. A free-space check below its
floor stops the command chained after it. An archived workspace's verification records compress reversibly:
the restored tree equals the catalog inventory, and a changed tree or archive is refused before anything moves.

Every case runs on a fresh repository root in a temporary directory; reserved folders exist only there.
"""
import contextlib
import hashlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT))
from maintaining.install_root import current_root  # noqa: E402
SCRIPTS = current_root(ROOT) / 'scripts'
SCRIPT = SCRIPTS / 'footprint.py'


def load(name):
    sys.path.insert(0, str(SCRIPTS))
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


footprint = load('footprint')
archive = load('workspace_archive')

TASK = 'T-%04d' % 10
OTHER = 'T-%04d' % 11
RESERVED_DIR = 'held' + 'out'
REPORT = 'reports/%s-report.md' % TASK
HUGE = 1 << 62


def sha(data):
    return hashlib.sha256(data).hexdigest()


def snapshot(base):
    found = {}
    for directory, dirs, files in os.walk(base):
        for name in dirs + files:
            path = os.path.join(directory, name)
            info = os.lstat(path)
            if os.path.islink(path):
                found[path] = ('link', os.readlink(path))
            elif os.path.isdir(path):
                found[path] = ('dir', info.st_mode)
            else:
                found[path] = ('file', info.st_mode, sha(Path(path).read_bytes()))
    return found


def relative_snapshot(base, names):
    found = {}
    for name in names:
        for path, value in snapshot(base / name).items():
            found[os.path.relpath(path, base)] = value
    return found


class Case(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='footprint-case-')
        self.addCleanup(temp.cleanup)
        self.base = Path(os.path.realpath(temp.name))
        self.ws = self.base / 'repo/docs/plans/demo'
        (self.ws / 'reports').mkdir(parents=True)
        (self.ws / 'plan.md').write_text('# Plan\n', encoding='utf-8')
        self.scratch = self.base / 'scratch'
        self.scratch.mkdir()
        self.alias_root = self.base / 'top'
        self.alias_root.mkdir()
        self.addCleanup(setattr, footprint, 'ALIAS_ROOT', footprint.ALIAS_ROOT)
        footprint.ALIAS_ROOT = str(self.alias_root)

    def run_main(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = footprint.main([str(a) for a in argv])
        return code, (json.loads(out.getvalue()) if out.getvalue() else None), err.getvalue()

    def make(self, relative, files=('a.txt',)):
        path = self.scratch / relative
        path.mkdir(parents=True, exist_ok=True)
        for name in files:
            (path / name).write_bytes(b'x' * 10)
        return path

    def record(self, path, task=TASK, role='executor', lifetime='task', keep='none', regenerate=None):
        argv = ['record', '--workspace', self.ws, '--path', path, '--task', task, '--role', role,
                '--lifetime', lifetime, '--keep', keep]
        if regenerate:
            argv += ['--regenerate', regenerate]
        code, value, err = self.run_main(*argv)
        self.assertEqual(code, 0, (value, err))
        return value

    def cite(self, text, name=REPORT):
        path = self.ws / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8')


class RoleAndTaskBoundaries(Case):
    def test_a_role_that_leaves_a_temporary_behind_is_caught_and_its_close_removes_only_its_own(self):
        own = self.make('exec-tmp')
        worktree = self.make('worktree')
        other_role = self.make('review-tmp')
        self.record(own, lifetime='role')
        self.record(worktree, lifetime='task')
        self.record(other_role, role='reviewer', lifetime='role')
        code, value, _ = self.run_main('check', '--workspace', self.ws, '--task', TASK, '--role', 'executor',
                                       '--scope', 'role')
        self.assertEqual((code, [e['path'] for e in value['left_behind']]), (1, [str(own)]))
        code, value, _ = self.run_main('check', '--workspace', self.ws, '--task', TASK, '--scope', 'task')
        self.assertEqual((code, sorted(e['path'] for e in value['left_behind'])),
                         (1, sorted(map(str, (own, worktree, other_role)))))
        code, value, _ = self.run_main('close', '--workspace', self.ws, '--task', TASK, '--role', 'executor',
                                       '--scope', 'role')
        self.assertEqual(code, 0)
        self.assertEqual([(r['path'], r['state'], r['removed_bytes']) for r in value], [(str(own), 'removed', 10)])
        self.assertFalse(own.exists())
        self.assertTrue(worktree.exists() and other_role.exists())
        code, value, _ = self.run_main('check', '--workspace', self.ws, '--task', TASK, '--role', 'executor',
                                       '--scope', 'role')
        self.assertEqual((code, value), (0, {'left_behind': []}))
        code, value, _ = self.run_main('close', '--workspace', self.ws, '--task', TASK, '--scope', 'task')
        self.assertEqual((code, sorted(r['path'] for r in value)), (0, sorted(map(str, (other_role, worktree)))))
        self.assertEqual(sorted(os.listdir(self.scratch)), [])

    def test_a_path_already_gone_closes_and_a_plan_close_reaches_every_task(self):
        gone = self.scratch / 'never-made'
        later = self.make('plan-cache')
        mine = self.make('mine')
        self.record(gone, lifetime='task')
        self.record(later, task=OTHER, lifetime='plan')
        self.record(mine, lifetime='plan')
        code, value, _ = self.run_main('check', '--workspace', self.ws, '--task', TASK, '--scope', 'task')
        self.assertEqual((code, value), (0, {'left_behind': []}))
        code, value, _ = self.run_main('close', '--workspace', self.ws, '--task', TASK, '--scope', 'task')
        self.assertEqual((code, [(r['path'], r['state']) for r in value]), (0, [(str(gone), 'removed')]))
        self.assertTrue(later.exists() and mine.exists())
        code, value, _ = self.run_main('close', '--workspace', self.ws, '--task', TASK, '--scope', 'plan')
        self.assertEqual((code, sorted(r['path'] for r in value)), (0, sorted(map(str, (later, mine)))))
        self.assertFalse(later.exists() or mine.exists())

    def test_the_closure_check_refuses_complete_while_task_scratch_remains(self):
        worktree = self.make('wt')
        self.record(worktree, lifetime='task')
        closure = load('closure_check')
        self.assertEqual(closure.check_scratch(str(self.ws), TASK), [('scratch-left', str(worktree))])
        self.assertEqual(closure.check_scratch(str(self.ws), OTHER), [])
        self.run_main('close', '--workspace', self.ws, '--task', TASK, '--scope', 'task')
        self.assertEqual(closure.check_scratch(str(self.ws), TASK), [])


class PositiveRecord(Case):
    def test_an_unrecorded_path_is_refused_and_a_shared_root_keeps_everything_unrecorded(self):
        recorded = self.make('recorded')
        foreign = self.make('foreign-tool')
        unrecorded = self.make('newer-unrecorded')
        self.record(recorded)
        before = snapshot(self.scratch)
        code, value, _ = self.run_main('remove', '--workspace', self.ws, '--path', unrecorded, '--task', TASK)
        self.assertEqual((code, value), (4, {'refused': 'unrecorded', 'path': str(unrecorded)}))
        self.assertEqual(snapshot(self.scratch), before)
        code, value, _ = self.run_main('remove', '--workspace', self.ws, '--path', self.scratch, '--task', TASK)
        self.assertEqual((code, value['refused']), (4, 'unrecorded'))
        code, value, _ = self.run_main('close', '--workspace', self.ws, '--task', TASK, '--scope', 'plan')
        self.assertEqual((code, [r['path'] for r in value]), (0, [str(recorded)]))
        self.assertEqual(sorted(os.listdir(self.scratch)), ['foreign-tool', 'newer-unrecorded'])
        self.assertEqual(snapshot(foreign), {k: v for k, v in before.items() if k.startswith(str(foreign) + '/')})

    def test_a_removed_path_made_again_and_another_tasks_path_are_refused(self):
        path = self.make('reused')
        self.record(path)
        code, value, _ = self.run_main('remove', '--workspace', self.ws, '--path', path, '--task', OTHER)
        self.assertEqual((code, value), (4, {'refused': 'not-the-owner', 'path': str(path), 'task': TASK}))
        self.assertTrue(path.exists())
        code, value, _ = self.run_main('remove', '--workspace', self.ws, '--path', path, '--task', TASK)
        self.assertEqual((code, value['state']), (0, 'removed'))
        self.make('reused')
        code, value, _ = self.run_main('remove', '--workspace', self.ws, '--path', path, '--task', TASK)
        self.assertEqual((code, value['refused']), (4, 'unrecorded'))
        self.assertTrue(path.exists())
        self.record(path, task=OTHER)
        code, value, _ = self.run_main('remove', '--workspace', self.ws, '--path', path, '--task', OTHER)
        self.assertEqual(code, 0)

    def test_recording_refuses_unsafe_paths_and_keeps_one_owner(self):
        (self.base / 'linked').symlink_to(self.scratch)
        cases = [
            (self.base / 'linked/x', 'linked-path'),
            (self.scratch / RESERVED_DIR / 'x', 'reserved-path'),
            (self.scratch / 'eval/scenarios/s1/variants/h1', 'reserved-path'),
            (self.ws.parent, 'protected-path'),
            (self.ws / 'reports', 'protected-path'),
            (self.ws, 'protected-path'),
        ]
        for path, code_name in cases:
            code, value, _ = self.run_main('record', '--workspace', self.ws, '--path', path, '--task', TASK,
                                           '--role', 'executor', '--lifetime', 'task', '--keep', 'none')
            self.assertEqual((code, value['refused']), (4, code_name), path)
        for argv in (['--path', 'relative'], ['--path', str(self.scratch) + '/../x'], ['--task', 'task'],
                     ['--role', 'Executor'], ['--keep', 'regenerable'], ['--lifetime', 'forever']):
            full = dict(zip(('--path', '--task', '--role', '--lifetime', '--keep'),
                            (str(self.scratch / 'y'), TASK, 'executor', 'task', 'none')))
            full[argv[0]] = argv[1]
            code, value, err = self.run_main('record', '--workspace', self.ws, *[x for kv in full.items() for x in kv])
            self.assertEqual((code, value), (2, None), argv)
            self.assertTrue(err.startswith('footprint: '), err)
        path = self.scratch / 'one'
        first = self.record(path)
        self.assertEqual(self.record(path), first)
        code, value, _ = self.run_main('record', '--workspace', self.ws, '--path', path, '--task', OTHER, '--role',
                                       'executor', '--lifetime', 'task', '--keep', 'none')
        self.assertEqual((code, value), (5, {'refused': 'recorded-for-another-owner', 'path': str(path),
                                             'task': TASK, 'role': 'executor'}))
        self.assertEqual((self.ws / 'scratch-record/.gitignore').read_text(encoding='utf-8'), '*\n')
        self.assertEqual(first['regenerate'], None)
        self.assertEqual((first['state'], first['lifetime'], first['keep'], first['captures']),
                         ('recorded', 'task', 'none', []))

    def test_an_unreadable_record_is_refused_not_guessed(self):
        self.record(self.make('a'))
        (self.ws / 'scratch-record/0000000000000000.json').write_text('{', encoding='utf-8')
        for command in (['check', '--scope', 'task'], ['close', '--scope', 'task']):
            code, value, _ = self.run_main(command[0], '--workspace', self.ws, '--task', TASK, *command[1:])
            self.assertEqual((code, value), (4, {'refused': 'invalid-record', 'file': '0000000000000000.json'}))
        self.assertTrue((self.scratch / 'a').exists())
        self.assertEqual(load('closure_check').check_scratch(str(self.ws), TASK),
                         [('scratch-record-invalid', '0000000000000000.json'),
                          ('scratch-left', str(self.scratch / 'a'))])


class EvidenceBeforeRemoval(Case):
    def test_a_closure_that_would_remove_cited_evidence_is_refused_until_it_is_captured(self):
        lock = self.make('lock-scratch', files=('cite.py', 'clone.txt'))
        self.record(lock)
        self.cite('Lock checks ran with %s/cite.py on the clone at %s.\n' % (lock, lock))
        before = snapshot(lock)
        code, value, _ = self.run_main('close', '--workspace', self.ws, '--task', TASK, '--scope', 'task')
        self.assertEqual(code, 4)
        self.assertEqual(value, [{'refused': 'unpinned-evidence', 'path': str(lock), 'cited_by': [REPORT],
                                  'cited': [str(lock), str(lock / 'cite.py')]}])
        self.assertEqual(snapshot(lock), before)
        code, value, _ = self.run_main('capture', '--workspace', self.ws, '--path', lock, '--file', lock / 'cite.py',
                                       '--to', 'verification-records/lock/cite.py')
        self.assertEqual((code, value['sha256']), (0, sha(b'x' * 10)))
        code, value, _ = self.run_main('close', '--workspace', self.ws, '--task', TASK, '--scope', 'task')
        self.assertEqual((code, value[0]['state']), (0, 'removed'))
        self.assertFalse(lock.exists())
        self.assertEqual((self.ws / 'verification-records/lock/cite.py').read_bytes(), b'x' * 10)

    def test_a_changed_copy_or_an_uncaptured_cited_file_is_refused(self):
        lock = self.make('lock', files=('cite.py', 'other.py'))
        self.record(lock)
        self.run_main('capture', '--workspace', self.ws, '--path', lock, '--file', lock / 'cite.py',
                      '--to', 'verification-records/cite.py')
        self.cite('See %s/other.py.\n' % lock)
        code, value, _ = self.run_main('remove', '--workspace', self.ws, '--path', lock, '--task', TASK)
        self.assertEqual((code, value['refused'], value['cited']), (4, 'unpinned-evidence', [str(lock / 'other.py')]))
        self.cite('See the lock folder.\n')
        (self.ws / 'verification-records/cite.py').write_bytes(b'edited')
        code, value, _ = self.run_main('remove', '--workspace', self.ws, '--path', lock, '--task', TASK)
        self.assertEqual((code, value), (4, {'refused': 'evidence-changed', 'path': str(lock),
                                             'copy': 'verification-records/cite.py'}))
        (self.ws / 'verification-records/cite.py').unlink()
        code, value, _ = self.run_main('remove', '--workspace', self.ws, '--path', lock, '--task', TASK)
        self.assertEqual((code, value['refused']), (4, 'evidence-changed'))
        self.assertTrue(lock.exists())

    def test_regenerable_scratch_and_mere_name_prefixes_do_not_hold_removal(self):
        clone = self.make('clone')
        sibling = self.make('clone-l3')
        self.record(clone, keep='regenerable', regenerate='git clone --no-hardlinks <repo> <path> && git checkout abc')
        self.record(sibling)
        self.cite('Clone at %s, lock scratch at %s-l3x and %s_old.\n' % (clone, sibling, sibling))
        code, value, _ = self.run_main('close', '--workspace', self.ws, '--task', TASK, '--scope', 'task')
        self.assertEqual((code, [r['state'] for r in value]), (0, ['removed', 'removed']))

    def test_a_citation_through_a_top_level_link_or_at_the_end_of_a_long_file_counts(self):
        (self.alias_root / 'alias').symlink_to(self.base)
        path = self.make('aliased')
        self.record(path)
        self.cite('see %s/a.txt' % str(path).replace(str(self.base), str(self.alias_root / 'alias'), 1))
        code, value, _ = self.run_main('remove', '--workspace', self.ws, '--path', path, '--task', TASK)
        self.assertEqual((code, value['refused'], value['cited']), (4, 'unpinned-evidence', [str(path / 'a.txt')]))
        self.cite('-' * (footprint.CHUNK - 3) + str(path) + '/a.txt\n', name='verification-records/log.txt')
        (self.ws / REPORT).unlink()
        code, value, _ = self.run_main('remove', '--workspace', self.ws, '--path', path, '--task', TASK)
        self.assertEqual((code, value['cited_by'], value['cited']),
                         (4, ['verification-records/log.txt'], [str(path / 'a.txt')]))

    def test_capture_refuses_outside_files_existing_copies_and_the_record_folder(self):
        lock = self.make('lock', files=('cite.py',))
        outside = self.make('outside', files=('o.py',))
        self.record(lock)
        code, value, _ = self.run_main('capture', '--workspace', self.ws, '--path', lock, '--file',
                                       outside / 'o.py', '--to', 'r/o.py')
        self.assertEqual((code, value['refused']), (4, 'outside-the-entry'))
        code, value, err = self.run_main('capture', '--workspace', self.ws, '--path', lock, '--file',
                                         lock / 'cite.py', '--to', 'scratch-record/x')
        self.assertEqual(code, 2)
        self.cite('kept\n', name='r/cite.py')
        code, value, _ = self.run_main('capture', '--workspace', self.ws, '--path', lock, '--file',
                                       lock / 'cite.py', '--to', 'r/cite.py')
        self.assertEqual((code, value), (4, {'refused': 'copy-exists', 'to': 'r/cite.py'}))
        self.assertEqual((self.ws / 'r/cite.py').read_text(encoding='utf-8'), 'kept\n')
        code, value, _ = self.run_main('capture', '--workspace', self.ws, '--path', self.scratch / 'nope',
                                       '--file', lock / 'cite.py', '--to', 'r/x.py')
        self.assertEqual((code, value['refused']), (4, 'unrecorded'))


class SafeRemoval(Case):
    def test_removal_never_follows_a_link_and_leaves_reserved_trees_as_counted_residue(self):
        clone = self.make('clone', files=('top.txt',))
        outside = self.make('outside', files=('keep.txt',))
        (clone / 'out-link').symlink_to(outside)
        (clone / 'file-link').symlink_to(outside / 'keep.txt')
        (clone / RESERVED_DIR).mkdir()
        (clone / RESERVED_DIR / 'secret.txt').write_text('reserved', encoding='utf-8')
        variant = clone / 'eval/scenarios/s1/variants/h1'
        variant.mkdir(parents=True)
        (variant / 'answer.txt').write_text('reserved', encoding='utf-8')
        (clone / 'eval/scenarios/s1/variants/v1').mkdir()
        (clone / 'eval/scenarios/s1/variants/v1/open.txt').write_text('open', encoding='utf-8')
        self.record(clone, keep='regenerable', regenerate='git clone <repo> <path>')
        outside_before = snapshot(outside)
        links = os.lstat(clone / 'out-link').st_size + os.lstat(clone / 'file-link').st_size
        code, value, out = self.run_main('close', '--workspace', self.ws, '--task', TASK, '--scope', 'task')
        self.assertEqual(code, 0)
        self.assertEqual(value, [{'path': str(clone), 'state': 'residue', 'removed_bytes': 10 + 4 + links,
                                  'residue': 2}])
        self.assertNotIn(RESERVED_DIR, json.dumps(value))
        self.assertEqual(snapshot(outside), outside_before)
        left = Path(json.loads(Path(footprint.entry_file(str(self.ws), str(clone))).read_text())['residue_path'])
        self.assertEqual((left.parent, left.name.startswith('clone.unlink.'), os.path.lexists(clone)),
                         (self.scratch, True, False))
        self.assertEqual((left / RESERVED_DIR / 'secret.txt').read_text(encoding='utf-8'), 'reserved')
        self.assertEqual((left / 'eval/scenarios/s1/variants/h1/answer.txt').read_text(encoding='utf-8'), 'reserved')
        self.assertFalse((left / 'top.txt').exists() or (left / 'eval/scenarios/s1/variants/v1').exists())
        self.assertFalse(os.path.lexists(clone / 'out-link') or os.path.lexists(clone / 'file-link'))
        code, value, _ = self.run_main('check', '--workspace', self.ws, '--task', TASK, '--scope', 'task')
        self.assertEqual((code, value), (0, {'left_behind': []}))
        code, value, _ = self.run_main('footprint', '--workspace', self.ws)
        self.assertEqual(value['tasks'][TASK]['residue'], 2)

    def test_a_recorded_path_replaced_by_a_link_loses_only_the_link(self):
        target = self.make('target', files=('t.txt',))
        path = self.scratch / 'became-link'
        self.record(path)
        path.symlink_to(target)
        code, value, _ = self.run_main('remove', '--workspace', self.ws, '--path', path, '--task', TASK)
        self.assertEqual((code, value['state']), (0, 'removed'))
        self.assertFalse(os.path.lexists(path))
        self.assertEqual((target / 't.txt').read_bytes(), b'x' * 10)

    def test_a_reserved_citation_is_counted_never_named_and_its_tree_stays_as_residue(self):
        clone = self.make('clone', files=('top.txt', 'other.txt'))
        (clone / RESERVED_DIR).mkdir()
        (clone / RESERVED_DIR / 'x.txt').write_text('reserved', encoding='utf-8')
        self.record(clone)
        self.cite('Notes on %s/%s/x.txt and %s/other.txt\n' % (clone, RESERVED_DIR, clone))
        code, value, _ = self.run_main('close', '--workspace', self.ws, '--task', TASK, '--scope', 'task')
        self.assertEqual((code, value), (4, [{'refused': 'unpinned-evidence', 'path': str(clone), 'cited_by': [REPORT],
                                              'cited': [str(clone / 'other.txt')], 'reserved_cited': 1}]))
        self.assertNotIn(RESERVED_DIR, json.dumps(value))
        self.cite('Notes on %s/%s/x.txt only\n' % (clone, RESERVED_DIR))
        code, value, _ = self.run_main('close', '--workspace', self.ws, '--task', TASK, '--scope', 'task')
        self.assertEqual((code, value[0]['state'], value[0]['residue'], value[0]['reserved_cited']), (0, 'residue', 1, 1))
        self.assertNotIn(RESERVED_DIR, json.dumps(value))
        left = Path(json.loads(Path(footprint.entry_file(str(self.ws), str(clone))).read_text())['residue_path'])
        self.assertEqual((left / RESERVED_DIR / 'x.txt').read_text(encoding='utf-8'), 'reserved')
        self.assertFalse((left / 'top.txt').exists())

    def test_a_regenerable_entry_with_a_reserved_citation_is_blocked_residue_counted_never_named(self):
        clone = self.make('clone', files=('top.txt',))
        (clone / RESERVED_DIR).mkdir()
        (clone / RESERVED_DIR / 'x.txt').write_text('reserved', encoding='utf-8')
        self.record(clone, keep='regenerable', regenerate='git clone <repo> <path>')
        self.cite('Notes on %s/%s/x.txt\n' % (clone, RESERVED_DIR))
        code, value, _ = self.run_main('close', '--workspace', self.ws, '--task', TASK, '--scope', 'task')
        self.assertEqual((code, value[0]['state'], value[0]['reserved_cited']), (0, 'residue', 1))
        entry = json.loads(Path(footprint.entry_file(str(self.ws), str(clone))).read_text())
        self.assertEqual((entry['reserved_cited'], entry['residue_blocked']), (1, True))
        code, value, _ = self.run_main('check', '--workspace', self.ws, '--task', TASK, '--scope', 'task')
        self.assertEqual((code, value), (0, {'left_behind': [], 'residue_blocked': 1}))
        code, value, _ = self.run_main('footprint', '--workspace', self.ws)
        self.assertEqual(value['total']['residue_blocked'], 1)
        self.assertNotIn(RESERVED_DIR, json.dumps(value))

    def test_a_recorded_folder_named_variants_keeps_its_reserved_children(self):
        variants = self.make('variants', files=('open.txt',))
        (variants / 'h1').mkdir()
        (variants / 'h1/answer.txt').write_text('reserved', encoding='utf-8')
        (variants / 'v1').mkdir()
        self.record(variants, keep='regenerable', regenerate='git clone <repo> <path>')
        code, value, _ = self.run_main('close', '--workspace', self.ws, '--task', TASK, '--scope', 'task')
        self.assertEqual((code, value[0]['state'], value[0]['residue']), (0, 'residue', 1))
        left = Path(json.loads(Path(footprint.entry_file(str(self.ws), str(variants))).read_text())['residue_path'])
        self.assertEqual((left / 'h1/answer.txt').read_text(encoding='utf-8'), 'reserved')
        self.assertFalse((left / 'open.txt').exists() or (left / 'v1').exists())

    def test_capture_and_remove_mask_a_reserved_path(self):
        lock = self.make('lock', files=('a.txt',))
        self.record(lock)
        code, value, _ = self.run_main('capture', '--workspace', self.ws, '--path', lock, '--file',
                                       self.scratch / RESERVED_DIR / 'y.txt', '--to', 'r/y.txt')
        self.assertEqual((code, value), (4, {'refused': 'outside-the-entry', 'file': '<reserved>'}))
        code, value, _ = self.run_main('remove', '--workspace', self.ws, '--path', self.scratch / RESERVED_DIR,
                                       '--task', TASK)
        self.assertEqual((code, value), (4, {'refused': 'unrecorded', 'path': '<reserved>'}))

    def test_refusals_never_echo_a_reserved_name(self):
        code, value, _ = self.run_main('record', '--workspace', self.ws, '--path', self.scratch / RESERVED_DIR / 'x',
                                       '--task', TASK, '--role', 'executor', '--lifetime', 'task', '--keep', 'none')
        self.assertEqual((code, value), (4, {'refused': 'reserved-path', 'path': '<reserved>'}))
        code, value, err = self.run_main('record', '--workspace', self.ws, '--path', RESERVED_DIR + '/x', '--task', TASK,
                                         '--role', 'executor', '--lifetime', 'task', '--keep', 'none')
        self.assertEqual((code, value), (2, None))
        self.assertIn("'<reserved>'", err)
        self.assertNotIn(RESERVED_DIR, err)

    def test_a_recorded_directory_swapped_for_another_real_directory_is_refused(self):
        path = self.make('swapped', files=('a.txt',))
        entry = self.record(path)
        info = os.lstat(path)
        self.assertEqual(entry['identity'], '%d:%d' % (info.st_dev, info.st_ino))
        path.rename(self.scratch / 'moved-away')
        self.make('swapped', files=('other.txt',))
        code, value, _ = self.run_main('remove', '--workspace', self.ws, '--path', path, '--task', TASK)
        self.assertEqual((code, value), (4, {'refused': 'identity-changed', 'path': str(path)}))
        self.assertEqual((path / 'other.txt').read_bytes(), b'x' * 10)
        self.assertEqual(sorted(os.listdir(self.scratch)), ['moved-away', 'swapped'])

    def test_an_outside_file_linked_from_inside_the_tree_survives_removal(self):
        outside = self.make('outside', files=('keep.txt',))
        tree = self.make('tree', files=('own.txt',))
        (tree / 'deep').mkdir()
        (tree / 'deep/keep-link').symlink_to(outside / 'keep.txt')
        self.record(tree)
        code, value, _ = self.run_main('remove', '--workspace', self.ws, '--path', tree, '--task', TASK)
        self.assertEqual((code, value['state']), (0, 'removed'))
        self.assertEqual(sorted(os.listdir(self.scratch)), ['outside'])
        self.assertEqual((outside / 'keep.txt').read_bytes(), b'x' * 10)

    def test_the_footprint_counts_bytes_on_disk_removed_and_residue_per_task(self):
        first = self.make('first', files=('a', 'b'))
        second = self.make('second', files=('c',))
        (second / 'deep').mkdir()
        (second / 'deep/d').write_bytes(b'y' * 7)
        (second / 'link').symlink_to(first / 'a')
        self.record(first, lifetime='role')
        self.record(second, task=OTHER)
        self.run_main('close', '--workspace', self.ws, '--task', TASK, '--role', 'executor', '--scope', 'role')
        code, value, _ = self.run_main('footprint', '--workspace', self.ws)
        link_size = os.lstat(second / 'link').st_size
        self.assertEqual(code, 0)
        self.assertEqual(value['tasks'], {
            TASK: {'entries': 1, 'on_disk_bytes': 0, 'removed_bytes': 20, 'residue': 0, 'residue_blocked': 0},
            OTHER: {'entries': 1, 'on_disk_bytes': 17 + link_size, 'removed_bytes': 0, 'residue': 0,
                    'residue_blocked': 0}})
        self.assertEqual(value['total'], {'entries': 2, 'on_disk_bytes': 17 + link_size, 'removed_bytes': 20,
                                          'residue': 0, 'residue_blocked': 0})


class FreeSpaceFloor(Case):
    def test_a_long_run_below_the_floor_stops_before_it_starts(self):
        marker = self.base / 'started'
        for floor, expected in ((HUGE, 3), (1, 0)):
            command = '"$0" -I "$1" space --path "$2" --floor-bytes "$3" > "$4" && : > "$5"'
            child = subprocess.run(['sh', '-c', command, sys.executable, str(SCRIPT), str(self.base), str(floor),
                                    str(self.base / 'space.json'), str(marker)], capture_output=True, text=True)
            self.assertEqual(child.returncode, expected, child.stderr)
            value = json.loads((self.base / 'space.json').read_text(encoding='utf-8'))
            self.assertEqual((value['below'], value['floor_bytes'], value['path']), (expected == 3, floor, str(self.base)))
            self.assertEqual(marker.exists(), expected == 0)
            self.assertEqual(value['free_bytes'] < floor, expected == 3)
        for floor in ('0', '-5', 'ten'):
            code, value, err = self.run_main('space', '--path', self.base, '--floor-bytes', floor)
            self.assertEqual((code, value), (2, None), floor)


class ArchivedRecords(Case):
    def setUp(self):
        super().setUp()
        self.repo = self.base / 'repo'
        self.plans = self.repo / 'docs/plans'
        self.archived = self.plans / '.archive/old-plan'
        records = self.archived / 'verification-records'
        (records / 'sub').mkdir(parents=True)
        (records / 'empty').mkdir()
        (self.archived / 'plan.md').write_text('# Old plan\n', encoding='utf-8')
        (self.archived / 'reports').mkdir()
        (self.archived / 'reports/r.md').write_text('report\n', encoding='utf-8')
        (records / 'a.txt').write_bytes(os.urandom(5000))
        (records / 'sub/b.bin').write_bytes(b'\0' * 70000)
        os.chmod(records / 'sub/b.bin', 0o640)
        os.chmod(records / 'empty', 0o750)
        (records / 'link').symlink_to('a.txt')
        (records / 'T' / RESERVED_DIR).mkdir(parents=True)
        (records / 'T' / RESERVED_DIR / 'secret.txt').write_text('reserved', encoding='utf-8')
        self.inventory = archive._inventory(self.archived)
        card = dict(title='Old plan', purpose='p', accepted_result='r', exclusions=[], reusable_decisions=[],
                    closed_at=None, delivery_state='unknown', delivery_links=[], verification_links=[])
        entry = dict(id='old-plan', original='docs/plans/old-plan', archive='docs/plans/.archive/old-plan',
                     state='archived', revision=archive._revision(self.inventory), inventory=self.inventory,
                     qualification='0' * 64, card=card)
        catalog = dict(schema=archive.CATALOG_SCHEMA, entries={'old-plan': entry})
        (self.plans / '.archive/catalog.json').write_bytes(archive._canonical(catalog))
        (self.plans / 'archive-index.md').write_bytes(archive._render_index(catalog))
        self.revision = entry['revision']

    def compress(self, command='compress', id='old-plan'):
        return self.run_main(command, '--repo', self.repo, '--id', id)

    def test_a_compressed_plan_restores_exactly_against_its_catalog_inventory(self):
        secret_before = snapshot(self.archived / 'verification-records/T')
        code, value, _ = self.compress()
        self.assertEqual(code, 0, value)
        self.assertEqual((value['revision'], value['rows'], value['original_bytes']),
                         (self.revision, 7, 75000))
        self.assertLess(value['archive_bytes'], value['original_bytes'])
        self.assertEqual(sorted(os.listdir(self.archived)),
                         ['plan.md', 'reports', 'verification-records', 'verification-records.COMPRESSED.json',
                          'verification-records.tar.xz'])
        self.assertEqual(sorted(os.listdir(self.archived / 'verification-records')), ['T'])
        self.assertEqual(snapshot(self.archived / 'verification-records/T'), secret_before)
        self.assertEqual(value['archive_sha256'], sha((self.archived / 'verification-records.tar.xz').read_bytes()))
        code, value, _ = self.compress()
        self.assertEqual((code, value['refused']), (4, 'already-compressed'))
        code, value, _ = self.compress('expand')
        self.assertEqual((code, value), (0, {'id': 'old-plan', 'revision': self.revision, 'restored': 7}))
        self.assertTrue(archive._check_tree(self.repo, self.archived, self.inventory))
        self.assertEqual(archive._inventory(self.archived), self.inventory)
        self.assertEqual(sorted(os.listdir(self.plans / '.archive')), ['catalog.json', 'old-plan'])
        code, value, _ = self.compress('expand')
        self.assertEqual((code, value['refused']), (4, 'not-compressed'))

    def test_a_changed_tree_or_archive_is_refused_before_anything_moves(self):
        (self.archived / 'verification-records/a.txt').write_bytes(b'changed')
        before = snapshot(self.plans)
        code, value, _ = self.compress()
        self.assertEqual((code, value), (4, {'refused': 'stale-archive', 'id': 'old-plan'}))
        self.assertEqual(snapshot(self.plans), before)
        os.chmod(self.archived / 'verification-records/sub/b.bin', 0o600)
        (self.archived / 'verification-records/a.txt').write_bytes(b'x')
        self.assertEqual(self.compress()[1]['refused'], 'stale-archive')

    def test_a_foreign_member_with_a_reserved_name_is_refused_without_naming_it(self):
        self.assertEqual(self.compress()[0], 0)
        packed = self.archived / 'verification-records.tar.xz'
        with tarfile.open(packed, 'w:xz') as foreign:
            info = tarfile.TarInfo('verification-records/T/' + RESERVED_DIR + '/y.txt')
            info.size = 1
            foreign.addfile(info, io.BytesIO(b'y'))
        note = self.archived / 'verification-records.COMPRESSED.json'
        value = json.loads(note.read_text(encoding='utf-8'))
        value['archive_sha256'] = sha(packed.read_bytes())
        note.write_text(json.dumps(value), encoding='utf-8')
        code, value, _ = self.compress('expand')
        self.assertEqual((code, value), (4, {'refused': 'archive-member-unexpected', 'member': '<reserved>'}))

    def test_a_tampered_or_foreign_archive_is_refused_and_nothing_is_placed(self):
        records = self.archived / 'verification-records'
        original = (records / 'a.txt').read_bytes()
        (records / 'a.txt').write_bytes(original)
        self.assertEqual(self.compress()[0], 0)
        packed = self.archived / 'verification-records.tar.xz'
        good = packed.read_bytes()
        packed.write_bytes(good[:-1] + bytes([good[-1] ^ 1]))
        before = snapshot(self.plans)
        code, value, _ = self.compress('expand')
        self.assertEqual((code, value), (4, {'refused': 'archive-changed', 'id': 'old-plan'}))
        self.assertEqual(snapshot(self.plans), before)
        with tarfile.open(packed, 'w:xz') as foreign:
            data = b'planted'
            info = tarfile.TarInfo('verification-records/planted.txt')
            info.size = len(data)
            foreign.addfile(info, io.BytesIO(data))
        note = self.archived / 'verification-records.COMPRESSED.json'
        value = json.loads(note.read_text(encoding='utf-8'))
        value['archive_sha256'] = sha(packed.read_bytes())
        note.write_text(json.dumps(value), encoding='utf-8')
        before = snapshot(self.plans)
        code, value, _ = self.compress('expand')
        self.assertEqual((code, value), (4, {'refused': 'archive-member-unexpected',
                                             'member': 'verification-records/planted.txt'}))
        self.assertEqual(snapshot(self.plans), before)
        packed.write_bytes(good)
        value = json.loads(note.read_text(encoding='utf-8'))
        value['archive_sha256'] = sha(good)
        note.write_text(json.dumps(value), encoding='utf-8')
        (records / 'a.txt').write_bytes(b'someone else')
        code, value, _ = self.compress('expand')
        self.assertEqual((code, value['refused']), (4, 'restore-conflict'))
        (records / 'a.txt').unlink()
        self.assertEqual(self.compress('expand')[0], 0)
        self.assertEqual(archive._inventory(self.archived), self.inventory)

    def test_an_unknown_or_active_workspace_is_not_compressed(self):
        self.assertEqual(self.compress(id='missing')[1], {'refused': 'not-archived', 'id': 'missing'})
        (self.plans / 'archive-index.md').write_text('edited\n', encoding='utf-8')
        code, value, _ = self.compress()
        self.assertEqual((code, value['refused']), (4, 'catalog-unreadable'))
        self.assertTrue((self.archived / 'verification-records/a.txt').exists())


class ReservedTreesAreNeverEntered(unittest.TestCase):
    """The shipped script under Python's audit hook: no open, listing or walk reaches a reserved tree."""

    DRIVER = r'''
import json, os, sys
script, workspace, repo, scratch, reserved_name = sys.argv[1:6]
seen = []
def hook(event, args):
    if event in ('open', 'os.listdir', 'os.scandir', 'os.walk', 'os.chmod', 'os.remove', 'os.rmdir', 'os.rename'):
        seen.append((event, str(args[0]) if args else ''))
sys.argv = [script]
import importlib.util
spec = importlib.util.spec_from_file_location('footprint', script)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
module.ALIAS_ROOT = scratch
sys.addaudithook(hook)
codes = [module.main(['close', '--workspace', workspace, '--task', 'T-0010', '--scope', 'task']),
         module.main(['compress', '--repo', repo, '--id', 'old-plan']),
         module.main(['expand', '--repo', repo, '--id', 'old-plan'])]
bad = [pair for pair in seen if ('/' + reserved_name) in pair[1] or '/variants/h' in pair[1]]
print('RESULT ' + json.dumps({'codes': codes, 'bad': bad, 'events': len(seen)}))
'''

    def test_removal_compression_and_restore_never_open_list_or_change_a_reserved_tree(self):
        case = ArchivedRecords('test_a_compressed_plan_restores_exactly_against_its_catalog_inventory')
        case.setUp()
        self.addCleanup(case.doCleanups)
        clone = case.make('clone', files=('top.txt',))
        (clone / RESERVED_DIR).mkdir()
        (clone / RESERVED_DIR / 'secret.txt').write_text('reserved', encoding='utf-8')
        (clone / 'variants/h2').mkdir(parents=True)
        (clone / 'variants/h2/answer.txt').write_text('reserved', encoding='utf-8')
        (case.ws / RESERVED_DIR).mkdir()
        (case.ws / RESERVED_DIR / 'notes.txt').write_text(str(clone) + '/top.txt', encoding='utf-8')
        case.record(clone)
        reserved_before = relative_snapshot(clone, (RESERVED_DIR, 'variants'))
        child = subprocess.run([sys.executable, '-I', '-B', '-c', self.DRIVER, str(SCRIPT), str(case.ws),
                                str(case.repo), str(case.alias_root), RESERVED_DIR],
                               capture_output=True, text=True, timeout=120)
        self.assertEqual(child.returncode, 0, child.stderr)
        result = json.loads(child.stdout.rsplit('RESULT ', 1)[1])
        self.assertEqual(result['codes'], [0, 0, 0])
        self.assertEqual(result['bad'], [])
        self.assertGreater(result['events'], 20)
        left = Path(json.loads(Path(footprint.entry_file(str(case.ws), str(clone))).read_text())['residue_path'])
        after = relative_snapshot(left, (RESERVED_DIR, 'variants'))
        self.assertEqual(after, reserved_before)
        self.assertNotIn(RESERVED_DIR, child.stdout.rsplit('RESULT ', 1)[0])
        self.assertEqual(archive._inventory(case.archived), case.inventory)


if __name__ == '__main__':
    unittest.main()
