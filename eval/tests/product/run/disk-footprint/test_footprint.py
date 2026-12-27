"""Disk footprint: scratch is removed only from its positive record, never at the cost of cited evidence.

A role's scratch left on disk is reported; removal refuses a path the record does not hold and a path whose
cited evidence is neither captured into the workspace nor regenerable; removal never follows a link, crosses
a filesystem or enters a reserved tree, which stays in place as counted residue. A free-space check below its
floor stops the command chained after it. An archived workspace's verification records compress reversibly:
the restored tree equals the catalog inventory, and a changed tree or archive is refused before anything moves.

Every case runs on a fresh repository root in a temporary directory; reserved folders exist only there.
"""
import collections
import contextlib
import hashlib
import importlib.util
import io
import json
import os
import re
import shutil
import signal
import stat
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock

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


class WithoutLchmod:
    """The os module as a host without os.lchmod sees it; every other name is the real one."""

    def __init__(self, real):
        self.real = real

    def __getattr__(self, name):
        if name == 'lchmod':
            raise AttributeError(name)
        return getattr(self.real, name)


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
        signal.signal(signal.SIGALRM, self.expired)
        signal.alarm(30)
        self.addCleanup(signal.alarm, 0)

    def expired(self, number, frame):
        raise AssertionError('the case ran for 30 seconds: a loop that does not end')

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
        self.publish()

    def publish(self):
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
        code, value, err = self.run_main(command, '--repo', self.repo, '--id', id)
        if code == 4:
            self.assertTrue(value.pop('next'), value)  # every refusal says how to go on
        return code, value, err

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
        self.assertEqual((code, value), (4, {'refused': 'stale-archive', 'id': 'old-plan',
                                             'changed': ['verification-records/a.txt']}))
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
        self.assertEqual(value, {'refused': 'restore-conflict', 'id': 'old-plan', 'changed': ['verification-records/a.txt']})
        (records / 'a.txt').unlink()
        self.assertEqual(self.compress('expand')[0], 0)
        self.assertEqual(archive._inventory(self.archived), self.inventory)

    def test_an_unknown_or_active_workspace_is_not_compressed(self):
        self.assertEqual(self.compress(id='missing')[1], {'refused': 'not-archived', 'id': 'missing'})
        (self.plans / 'archive-index.md').write_text('edited\n', encoding='utf-8')
        code, value, _ = self.compress()
        self.assertEqual((code, value['refused']), (4, 'catalog-unreadable'))
        self.assertTrue((self.archived / 'verification-records/a.txt').exists())

    def packed_with_note(self):
        self.assertEqual(self.compress()[0], 0)
        packed = self.archived / 'verification-records.tar.xz'
        note = self.archived / 'verification-records.COMPRESSED.json'
        return packed, note, json.loads(note.read_text(encoding='utf-8'))

    def test_compress_refuses_what_the_catalog_and_the_archive_folder_do_not_support(self):
        code, value, err = self.run_main('compress', '--repo', 'relative', '--id', 'old-plan')
        self.assertEqual((code, value), (2, None))
        self.assertIn('--repo must be an absolute normalized path', err)
        sys.path.insert(0, str(SCRIPTS))
        import workspace_archive
        before = snapshot(self.plans)
        pending = [{'id': 'old-plan', 'direction': 'archive'}]
        with mock.patch.object(workspace_archive, '_pending', return_value=pending):
            self.assertEqual(self.compress(), (4, {'refused': 'pending-transaction', 'id': 'old-plan'}, ''))
        self.assertEqual(snapshot(self.plans), before)
        moved = self.base / 'moved'
        self.archived.rename(moved)
        for make in (lambda: self.archived.symlink_to(moved), lambda: self.archived.write_text('file'), lambda: None):
            make()
            self.assertEqual(self.compress()[:2], (4, {'refused': 'not-archived', 'id': 'old-plan'}))
            if os.path.lexists(self.archived):
                self.archived.unlink()
        moved.rename(self.archived)
        (self.plans / '.archive/catalog.json').unlink()
        (self.plans / 'archive-index.md').unlink()
        code, value, _ = self.compress()
        self.assertEqual((code, value['refused']), (4, 'catalog-unreadable'))

    def test_a_plan_without_records_or_under_a_reserved_name_has_nothing_to_compress(self):
        catalog = json.loads((self.plans / '.archive/catalog.json').read_text(encoding='utf-8'))
        card = catalog['entries']['old-plan']['card']
        bare = self.plans / '.archive/bare-plan'
        bare.mkdir()
        (bare / 'plan.md').write_text('# Bare\n', encoding='utf-8')
        named = self.plans / '.archive' / RESERVED_DIR
        (named / 'verification-records').mkdir(parents=True)
        (named / 'verification-records/a.txt').write_text('a', encoding='utf-8')
        for name, folder in (('bare-plan', bare), (RESERVED_DIR, named)):
            inventory = archive._inventory(folder)
            catalog['entries'][name] = dict(id=name, original='docs/plans/' + name, archive='docs/plans/.archive/' + name,
                                            state='archived', revision=archive._revision(inventory),
                                            inventory=inventory, qualification='0' * 64, card=card)
        (self.plans / '.archive/catalog.json').write_bytes(archive._canonical(catalog))
        (self.plans / 'archive-index.md').write_bytes(archive._render_index(catalog))
        for name in ('bare-plan', RESERVED_DIR):
            code, value, _ = self.compress(id=name)
            self.assertEqual((code, value['refused']), (4, 'nothing-to-compress'))
        base = self.base / 'plan' / RESERVED_DIR
        (base / 'verification-records/sub').mkdir(parents=True)
        (base / 'verification-records/sub/x.txt').write_text('x', encoding='utf-8')
        self.assertEqual(sorted(footprint.tree_rows(str(base))), ['verification-records'])

    def test_compress_refuses_an_existing_archive_or_note_an_odd_file_and_a_failed_round_trip(self):
        packed = self.archived / 'verification-records.tar.xz'
        note = self.archived / 'verification-records.COMPRESSED.json'
        lost = self.archived / 'verification-records/a.txt'
        content = lost.read_bytes()
        for command in ('compress', 'expand'):
            for path, whole, partly in ((packed, 'archive-cleanup-required', 'note-required'), (note, 'records-restored', 'archive-required')):
                path.write_bytes(b'{}')
                self.assertEqual(self.compress(command)[1], {'refused': whole, 'id': 'old-plan'})
                lost.unlink()
                self.assertEqual(self.compress(command)[1], {'refused': partly, 'id': 'old-plan'})
                lost.write_bytes(content)
                path.unlink()
        before = snapshot(self.plans)
        with mock.patch.object(footprint, 'extracted', lambda *_: (tempfile.mkdtemp(dir=self.base), False)):
            self.assertEqual(self.compress()[:2], (4, {'refused': 'round-trip-mismatch', 'id': 'old-plan'}))
        self.assertEqual(snapshot(self.plans), before)
        os.mkfifo(self.archived / 'verification-records/pipe')
        self.assertEqual(self.compress()[:2], (4, {'refused': 'unsupported-file', 'name': 'verification-records/pipe'}))

    def test_the_archive_is_reproducible_and_carries_the_catalog_modes(self):
        self.assertEqual(self.compress()[0], 0)
        with tarfile.open(self.archived / 'verification-records.tar.xz') as packed:
            members = {member.name: (member.mtime, member.mode) for member in packed.getmembers()}
        expected = {name: (0, row['mode']) for name, row in self.inventory.items()
                    if name.startswith('verification-records') and RESERVED_DIR not in name.split('/')}
        self.assertEqual(members, expected)

    def test_expand_checks_the_note_and_the_round_trip_and_the_final_tree(self):
        packed, note, value = self.packed_with_note()
        good = packed.read_bytes()

        def put(**changes):
            note.write_text(json.dumps(dict(value, **changes)), encoding='utf-8')

        note.write_text('no json', encoding='utf-8')
        self.assertEqual(self.compress('expand')[:2], (4, {'refused': 'note-required', 'id': 'old-plan'}))
        note.write_text('[]', encoding='utf-8')
        self.assertEqual(self.compress('expand')[:2], (4, {'refused': 'stale-note', 'id': 'old-plan'}))
        for changes in ({'schema': 'other'}, {'id': 'other'}, {'revision': 'other'}):
            put(**changes)
            self.assertEqual(self.compress('expand')[:2], (4, {'refused': 'stale-note', 'id': 'old-plan'}))
        put()
        with mock.patch.object(footprint, 'extracted', lambda *_: (tempfile.mkdtemp(dir=self.base), False)):
            self.assertEqual(self.compress('expand')[:2], (4, {'refused': 'round-trip-mismatch', 'id': 'old-plan'}))
        with tarfile.open(packed) as source, tarfile.open(self.base / 'short.tar.xz', 'w:xz') as short:
            for member in source.getmembers():
                if member.name != 'verification-records/a.txt':
                    short.addfile(member, source.extractfile(member) if member.isfile() else None)
        packed.write_bytes((self.base / 'short.tar.xz').read_bytes())
        put(archive_sha256=sha(packed.read_bytes()))
        self.assertEqual(self.compress('expand')[:2], (4, {'refused': 'archive-incomplete'}))
        packed.write_bytes(good)
        put()
        os.chmod(self.archived / 'verification-records/T', 0o700)
        code, out, _ = self.compress('expand')
        self.assertEqual((code, out['restored']), (0, 7))
        self.assertEqual(archive._inventory(self.archived), self.inventory)
        packed, note, value = self.packed_with_note()
        real, calls = footprint.tree_rows, []

        def lying(base):
            calls.append(base)
            return real(base) if len(calls) < 3 else {}

        with mock.patch.object(footprint, 'tree_rows', lying):
            self.assertEqual(self.compress('expand')[:2], (4, {'refused': 'restore-mismatch', 'id': 'old-plan'}))
        self.assertTrue(packed.exists() and note.exists())

    def round_trip(self):
        self.assertEqual(self.compress()[0], 0)
        code, out, _ = self.compress('expand')
        self.assertEqual((code, out['restored']), (0, 7))
        self.assertEqual(archive._inventory(self.archived), self.inventory)

    def test_the_mode_of_a_link_is_restored_too(self):
        # Without os.lchmod a restored link keeps the mode the host gives every new link, which the catalog holds.
        # A host that has lchmod runs that path with lchmod hidden from the script, then sets a mode and restores it.
        hidden = mock.patch.object(footprint, 'os', WithoutLchmod(os)) if hasattr(os, 'lchmod') else contextlib.nullcontext()
        with hidden:
            self.round_trip()
        if hasattr(os, 'lchmod'):
            os.lchmod(self.archived / 'verification-records/link', 0o700)
            self.publish()
            self.round_trip()

    def test_the_sibling_archive_script_wins_over_a_module_earlier_on_the_path(self):
        decoy = self.base / 'decoy'
        decoy.mkdir()
        (decoy / 'workspace_archive.py').write_text('raise SystemExit(97)\n', encoding='utf-8')
        driver = ('import runpy, sys\nsys.path.insert(0, sys.argv[1])\nscript = sys.argv[2]\n'
                  'sys.argv = [script, "compress", "--repo", sys.argv[3], "--id", "old-plan"]\n'
                  'runpy.run_path(script, run_name="__main__")\n')
        child = subprocess.run([sys.executable, '-B', '-c', driver, str(decoy), str(SCRIPT), str(self.repo)],
                               capture_output=True, text=True, timeout=120)
        self.assertEqual(child.returncode, 0, child.stderr)

    def test_extraction_stays_private_until_modes_are_applied_and_the_archive_preset_is_fixed(self):
        old = os.umask(0o022)
        self.addCleanup(os.umask, old)
        presets, seen = [], []
        real_open, real_apply, real_rmtree = tarfile.open, footprint.apply_modes, shutil.rmtree

        def open_spy(*args, **kwargs):
            if kwargs.get('mode') == 'w:xz':
                presets.append(kwargs.get('preset'))
            return real_open(*args, **kwargs)

        def apply_spy(base, rows):
            modes = {name: (row['kind'], stat.S_IMODE(os.lstat(os.path.join(base, name)).st_mode))
                     for name, row in rows.items()
                     if row['kind'] != 'symlink' and os.path.lexists(os.path.join(base, name))}
            seen.append(('apply', os.path.basename(base), modes))
            return real_apply(base, rows)

        def rmtree_spy(path, *args, **kwargs):
            modes = {name: stat.S_IMODE(os.stat(os.path.join(directory, name)).st_mode)
                     for directory, dirs, _ in os.walk(path) for name in dirs}
            seen.append(('rmtree', os.path.basename(path), modes))
            return real_rmtree(path, *args, **kwargs)

        with mock.patch.object(footprint.tarfile, 'open', open_spy), \
                mock.patch.object(footprint, 'apply_modes', apply_spy), \
                mock.patch.object(footprint.shutil, 'rmtree', rmtree_spy):
            self.assertEqual(self.compress()[0], 0)
            self.assertEqual(self.compress('expand')[0], 0)
        self.assertEqual(set(presets), {6})
        applies = [item for item in seen if item[0] == 'apply']
        scratch = [item for item in applies if item[1].startswith('.footprint-')]
        live = [item for item in applies if not item[1].startswith('.footprint-')]
        self.assertEqual((len(scratch), len(live)), (2, 1))
        for _, _, modes in scratch:
            self.assertEqual({mode for kind, mode in modes.values() if kind == 'directory'}, {0o700})
            self.assertEqual({mode for kind, mode in modes.values() if kind == 'file'}, {0o600})
        self.assertEqual([live[0][2]['verification-records/' + name][1] for name in ('sub', 'empty')], [0o700, 0o700])
        removals = [item for item in seen if item[0] == 'rmtree']
        self.assertEqual(len(removals), 2)
        for _, name, modes in removals:
            self.assertTrue(name.startswith('.footprint-'), name)
            self.assertEqual(set(modes.values()), {0o700})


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


class CommandLine(Case):
    FLAGS = {
        'record': ['--workspace', '--path', '--task', '--role', '--lifetime', '--keep'],
        'capture': ['--workspace', '--path', '--file', '--to'],
        'remove': ['--workspace', '--path', '--task'],
        'close': ['--workspace', '--task', '--scope'],
        'check': ['--workspace', '--task', '--scope'],
        'space': ['--path', '--floor-bytes'],
        'footprint': ['--workspace'],
        'compress': ['--repo', '--id'],
        'expand': ['--repo', '--id'],
    }
    VALUES = {'--workspace': '/w', '--path': '/p', '--task': TASK, '--role': 'executor', '--lifetime': 'task',
              '--keep': 'none', '--file': '/f', '--to': 't', '--scope': 'task', '--floor-bytes': '5',
              '--repo': '/r', '--id': 'x'}

    def test_every_required_flag_and_every_help_request_is_a_usage_error(self):
        for command, flags in self.FLAGS.items():
            for missing in flags:
                argv = [command] + [word for flag in flags if flag != missing for word in (flag, self.VALUES[flag])]
                code, value, err = self.run_main(*argv)
                self.assertEqual((code, value, err),
                                 (2, None, 'footprint: the following arguments are required: %s\n' % missing),
                                 (command, missing))
            code, value, err = self.run_main(command, '-h')
            self.assertEqual((code, value), (2, None), command)
            self.assertTrue(err.startswith('footprint: '), err)
        code, value, err = self.run_main('-h')
        self.assertEqual((code, value), (2, None))
        self.assertEqual(self.run_main(), (2, None, 'footprint: a command is required\n'))

    def test_usage_errors_name_the_flag_and_the_rule(self):
        for command, flag, others in (
                ('record', '--workspace', ['--path', self.scratch, '--task', TASK, '--role', 'executor', '--lifetime',
                                           'task', '--keep', 'none']),
                ('record', '--path', ['--workspace', self.ws, '--task', TASK, '--role', 'executor', '--lifetime',
                                      'task', '--keep', 'none']),
                ('capture', '--path', ['--workspace', self.ws, '--file', self.scratch / 'f', '--to', 'x']),
                ('capture', '--file', ['--workspace', self.ws, '--path', self.scratch, '--to', 'x']),
                ('remove', '--path', ['--workspace', self.ws, '--task', TASK]),
                ('space', '--path', ['--floor-bytes', '5']),
                ('footprint', '--workspace', []),
                ('close', '--workspace', ['--task', TASK, '--scope', 'task']),
                ('compress', '--repo', ['--id', 'x'])):
            code, value, err = self.run_main(command, flag, 'relative', *others)
            self.assertEqual((code, value), (2, None), (command, flag))
            self.assertTrue(err.startswith('footprint: %s must be an absolute normalized path' % flag), err)
        code, value, err = self.run_main('record', '--workspace', self.ws, '--path',
                                         self.scratch / 'y', '--task', 'task', '--role', 'executor', '--lifetime',
                                         'task', '--keep', 'none')
        self.assertEqual((code, err), (2, 'footprint: --task must be a task id and --role a lowercase role name\n'))
        code, value, err = self.run_main('record', '--workspace', self.ws, '--path', self.scratch / 'y', '--task', TASK,
                                         '--role', 'executor', '--lifetime', 'task', '--keep', 'regenerable',
                                         '--regenerate', '  ')
        self.assertEqual((code, err), (2, 'footprint: --keep regenerable needs --regenerate COMMAND\n'))
        for command in ('close', 'check'):
            code, value, err = self.run_main(command, '--workspace', self.ws, '--task', TASK, '--scope', 'role')
            self.assertEqual((code, value, err), (2, None, 'footprint: --scope role needs --role\n'), command)
        code, value, err = self.run_main('space', '--path', self.base, '--floor-bytes', '0')
        self.assertEqual((code, value, err), (2, None, 'footprint: --floor-bytes must be positive\n'))

    def test_the_free_space_floor_is_inclusive(self):
        usage = collections.namedtuple('usage', 'total used free')(1000, 900, 100)
        with mock.patch.object(footprint.shutil, 'disk_usage', return_value=usage):
            code, value, _ = self.run_main('space', '--path', self.base, '--floor-bytes', 100)
            self.assertEqual((code, value['below'], value['free_bytes']), (0, False, 100))
            code, value, _ = self.run_main('space', '--path', self.base, '--floor-bytes', 101)
            self.assertEqual((code, value['below']), (3, True))

    def test_a_linked_workspace_is_refused_and_output_keys_are_sorted(self):
        link = self.base / 'ws-link'
        link.symlink_to(self.ws)
        code, value, _ = self.run_main('footprint', '--workspace', link)
        self.assertEqual((code, value), (4, {'refused': 'linked-path', 'path': str(link), 'what': 'workspace'}))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = footprint.main(['remove', '--workspace', str(self.ws), '--path', str(self.scratch / 'x'),
                                   '--task', TASK])
        self.assertEqual((code, out.getvalue()),
                         (4, '{"path": "%s", "refused": "unrecorded"}\n' % (self.scratch / 'x')))


class RecordAndCaptureDetails(Case):
    def stored(self, path):
        return json.loads(Path(footprint.entry_file(str(self.ws), str(path))).read_text(encoding='utf-8'))

    def test_a_record_file_is_canonical_json_with_a_clock_stamp_and_a_hidden_temporary(self):
        path = self.make('stamped')
        replaced = []
        real = os.replace

        def spy(source, target):
            replaced.append(os.path.basename(source))
            return real(source, target)

        with mock.patch.object(footprint.os, 'replace', spy):
            entry = self.record(path)
        self.assertTrue(replaced and all(name.startswith('.tmp-') for name in replaced), replaced)
        file = Path(footprint.entry_file(str(self.ws), str(path)))
        self.assertEqual((len(file.stem), file.parent), (16, self.ws / 'scratch-record'))
        self.assertEqual(file.read_text(encoding='utf-8'), json.dumps(entry, sort_keys=True, indent=1) + '\n')
        stamp = r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ'
        self.assertRegex(entry['recorded_at'], stamp)
        self.run_main('close', '--workspace', self.ws, '--task', TASK, '--scope', 'task')
        removed = self.stored(path)
        self.assertRegex(removed['removed_at'], stamp)
        self.assertEqual(removed['removed_bytes'], 10)

    def test_a_path_already_gone_removes_zero_bytes(self):
        gone = self.scratch / 'never-made'
        self.record(gone)
        self.run_main('close', '--workspace', self.ws, '--task', TASK, '--scope', 'task')
        self.assertEqual((self.stored(gone)['state'], self.stored(gone)['removed_bytes']), ('removed', 0))

    def test_recording_keeps_the_regeneration_command_and_fills_the_identity_once(self):
        regen = self.make('regen')
        entry = self.record(regen, keep='regenerable', regenerate='make again')
        self.assertEqual((entry['keep'], entry['regenerate']), ('regenerable', 'make again'))
        plain = self.make('plain')
        self.assertIsNone(self.record(plain, keep='none', regenerate='ignored')['regenerate'])
        later = self.scratch / 'later'
        self.assertIsNone(self.record(later)['identity'])
        later.mkdir()
        filled = self.record(later)
        info = os.lstat(later)
        self.assertEqual(filled['identity'], '%d:%d' % (info.st_dev, info.st_ino))
        self.assertEqual(self.stored(later), filled)
        later.rename(self.scratch / 'away')
        later.mkdir()
        self.assertEqual(self.record(later), filled)
        self.assertEqual(self.stored(later), filled)
        there = self.make('there')
        first = self.record(there)
        self.assertEqual(self.record(there), first)

    def test_a_recording_path_behind_a_link_is_refused_as_the_path(self):
        (self.base / 'linked').symlink_to(self.scratch)
        target = self.base / 'linked' / 'x'
        code, value, _ = self.run_main('record', '--workspace', self.ws, '--path', target, '--task', TASK, '--role',
                                       'executor', '--lifetime', 'task', '--keep', 'none')
        self.assertEqual((code, value), (4, {'refused': 'linked-path', 'path': str(target), 'what': 'path'}))

    def test_a_linked_record_folder_and_a_foreign_entry_file_are_refused(self):
        elsewhere = self.base / 'elsewhere'
        elsewhere.mkdir()
        (self.ws / 'scratch-record').symlink_to(elsewhere)
        code, value, _ = self.run_main('record', '--workspace', self.ws, '--path', self.scratch / 'p', '--task', TASK,
                                       '--role', 'executor', '--lifetime', 'task', '--keep', 'none')
        self.assertEqual((code, value), (4, {'refused': 'linked-path', 'path': str(self.ws / 'scratch-record'),
                                             'what': 'scratch record'}))
        code, value, _ = self.run_main('check', '--workspace', self.ws, '--task', TASK, '--scope', 'task')
        self.assertEqual((code, value), (4, {'refused': 'invalid-record', 'file': 'scratch-record'}))
        (self.ws / 'scratch-record').unlink()
        target = self.scratch / 'owned'
        self.record(self.make('seed'))
        Path(footprint.entry_file(str(self.ws), str(target))).write_text(
            json.dumps({'schema': 'other/1', 'path': str(target)}), encoding='utf-8')
        code, value, _ = self.run_main('record', '--workspace', self.ws, '--path', target, '--task', TASK, '--role',
                                       'executor', '--lifetime', 'task', '--keep', 'none')
        self.assertEqual((code, value['refused']), (4, 'invalid-record'))

    def test_the_record_folder_skips_foreign_files_and_rejects_malformed_entries(self):
        self.assertEqual(self.run_main('check', '--workspace', self.ws, '--task', TASK, '--scope', 'task')[:2],
                         (0, {'left_behind': []}))
        self.record(self.make('a'))
        store = self.ws / 'scratch-record'
        (store / '.gitignore').write_text('', encoding='utf-8')
        self.record(self.make('b'))
        self.assertEqual((store / '.gitignore').read_text(encoding='utf-8'), '*\n')
        (store / 'notes.txt').write_text('hello', encoding='utf-8')
        (store / '.hidden.json').write_text('{', encoding='utf-8')
        code, value, _ = self.run_main('check', '--workspace', self.ws, '--task', TASK, '--scope', 'task')
        self.assertEqual((code, len(value['left_behind'])), (1, 2))
        (store / 'notes.txt').unlink()
        (store / '.hidden.json').unlink()
        for text in ('[]', json.dumps({'schema': 'other/1', 'path': '/x'})):
            (store / 'odd.json').write_text(text, encoding='utf-8')
            code, value, _ = self.run_main('check', '--workspace', self.ws, '--task', TASK, '--scope', 'task')
            self.assertEqual((code, value), (4, {'refused': 'invalid-record', 'file': 'odd.json'}))

    def test_capture_refusals_modes_and_the_kept_state(self):
        lock = self.make('lock', files=('cite.py', 'o.py'))
        (lock / 'sub').mkdir()
        (lock / 'lnk').symlink_to(lock / 'cite.py')
        self.record(lock)
        head = ['capture', '--workspace', self.ws, '--path', lock]
        for to in ('a/./b', 'a/../b', 'a//b', './b', '/abs', 'x/', ''):
            code, value, err = self.run_main(*head, '--file', lock / 'cite.py', '--to', to)
            self.assertEqual((code, value), (2, None), to)
            self.assertTrue(err.startswith('footprint: --to must be'), err)
        code, value, _ = self.run_main(*head, '--file', lock / 'lnk', '--to', 'r/l')
        self.assertEqual((code, value), (4, {'refused': 'linked-path', 'path': str(lock / 'lnk'), 'what': 'file'}))
        (self.ws / 'folder-link').symlink_to(self.scratch)
        code, value, _ = self.run_main(*head, '--file', lock / 'cite.py', '--to', 'folder-link/x')
        self.assertEqual((code, value), (4, {'refused': 'linked-path', 'path': str(self.ws / 'folder-link'),
                                             'what': 'capture folder'}))
        code, value, _ = self.run_main(*head, '--file', lock / 'sub', '--to', 'r/d')
        self.assertEqual((code, value), (4, {'refused': 'not-a-regular-file', 'file': str(lock / 'sub')}))
        os.mkfifo(lock / 'pipe')
        code, value, _ = self.run_main(*head, '--file', lock / 'pipe', '--to', 'r/p')
        self.assertEqual((code, value), (4, {'refused': 'not-a-regular-file', 'file': str(lock / 'pipe')}))
        self.assertFalse((self.ws / 'r').exists())
        self.assertEqual(self.stored(lock)['keep'], 'none')
        old = os.umask(0o022)
        self.addCleanup(os.umask, old)
        code, value, _ = self.run_main(*head, '--file', lock / 'cite.py', '--to', 'r/cite.py')
        self.assertEqual(code, 0)
        self.assertEqual(stat.S_IMODE(os.stat(self.ws / 'r/cite.py').st_mode), 0o644)
        self.assertEqual(self.stored(lock)['keep'], 'evidence')
        regen = self.make('regen', files=('x.py',))
        self.record(regen, keep='regenerable', regenerate='again')
        code, value, _ = self.run_main('capture', '--workspace', self.ws, '--path', regen, '--file', regen / 'x.py',
                                       '--to', 'r/x.py')
        self.assertEqual(code, 0)
        self.assertEqual(self.stored(regen)['keep'], 'regenerable')
        code, value, err = self.run_main('remove', '--workspace', self.ws, '--path', 'relative', '--task', TASK)
        self.assertEqual((code, value), (2, None))


class Predicates(Case):
    def test_reserved_and_containment_are_judged_on_whole_path_components(self):
        reserved = footprint.reserved
        self.assertTrue(reserved(['variants', 'h1']))
        self.assertFalse(reserved(['h1', 'variants']))
        self.assertFalse(reserved(['home', 'variants']))
        self.assertTrue(reserved(['', 'a', 'variants', 'h2', 'x']))
        self.assertFalse(footprint.inside('/a/bc', '/a/b'))
        self.assertTrue(footprint.inside('/a/b/c', '/a/b'))
        self.assertTrue(footprint.inside('/x', '/'))
        code, value, _ = self.run_main('record', '--workspace', self.ws, '--path', '/', '--task', TASK, '--role',
                                       'executor', '--lifetime', 'task', '--keep', 'none')
        self.assertEqual((code, value['refused']), (4, 'protected-path'))
        sibling = Path(str(self.ws) + '-sibling')
        sibling.mkdir()
        self.assertEqual(self.record(sibling)['path'], str(sibling))

    def test_sizes_count_files_and_skip_other_filesystems(self):
        self.assertEqual(footprint.measure(str(self.scratch / 'missing')), 0)
        lone = self.scratch / 'one.bin'
        lone.write_bytes(b'z' * 33)
        self.assertEqual(footprint.measure(str(lone)), 33)
        tree = self.make('tree', files=('a.txt',))
        (tree / 'left').mkdir()
        (tree / 'left/x').write_bytes(b'1')
        (tree / 'right').mkdir()
        real = os.lstat

        def other_device(path, *args, **kwargs):
            info = real(path, *args, **kwargs)
            if path == str(tree):
                fields = list(info)
                fields[2] += 1
                return os.stat_result(fields)
            return info

        with mock.patch.object(footprint.os, 'lstat', other_device):
            self.assertEqual(footprint.measure(str(tree)), 10)
            self.assertEqual(footprint.delete(str(tree)), (10, 2))
        self.assertEqual(sorted(os.listdir(tree)), ['left', 'right'])
        self.assertEqual((tree / 'left/x').read_bytes(), b'1')
        with self.assertRaisesRegex(OSError, 'not a regular file'):
            footprint.sha256_file(str(tree))

    def test_a_folder_swapped_after_its_rename_is_refused_and_left_in_place(self):
        path = self.make('raced')
        self.record(path)
        real = footprint.identity

        def swapped(target):
            return 'x:y' if target.endswith('.unlink.%d' % os.getpid()) else real(target)

        with mock.patch.object(footprint, 'identity', swapped):
            code, value, _ = self.run_main('remove', '--workspace', self.ws, '--path', path, '--task', TASK)
        self.assertEqual((code, value), (4, {'refused': 'identity-changed', 'path': str(path)}))
        self.assertEqual((self.scratch / ('raced.unlink.%d' % os.getpid()) / 'a.txt').read_bytes(), b'x' * 10)

    def test_a_file_in_the_workspace_that_is_only_a_link_is_not_a_citation(self):
        path = self.make('cited')
        self.record(path)
        outside = self.base / 'outside.md'
        outside.write_text('see %s/a.txt' % path, encoding='utf-8')
        (self.ws / 'notes.md').symlink_to(outside)
        code, value, _ = self.run_main('remove', '--workspace', self.ws, '--path', path, '--task', TASK)
        self.assertEqual((code, value['state']), (0, 'removed'))

    def test_a_mention_at_the_very_start_or_on_a_chunk_edge_is_found_whole(self):
        path = self.make('edge')
        self.record(path)
        self.cite('%s/a.txt tail' % path)
        code, value, _ = self.run_main('remove', '--workspace', self.ws, '--path', path, '--task', TASK)
        self.assertEqual((code, value['cited']), (4, [str(path / 'a.txt')]))
        (self.ws / REPORT).unlink()
        needle = str(path)
        keep = len(needle) + 4096
        run = '/a.txt' + 'q' * 5000
        head = b'-' * (footprint.CHUNK - keep)
        self.cite((head + (needle + run).encode()).decode(), name='verification-records/edge.txt')
        found = footprint.citations(str(self.ws), [str(path)])[str(path)]
        self.assertEqual(len(found), 1, [len(cited) for _, cited in found])

    def test_a_path_run_is_read_four_kilobytes_past_a_mention_on_a_chunk_edge(self):
        path = self.make('edge2')
        self.record(path)
        needle = str(path)
        head = b'-' * (footprint.CHUNK - len(needle) - 4096 - 1)
        self.cite((head + (needle + '/a.txt' + 'q' * 5000).encode()).decode(), name='verification-records/edge.txt')
        found = footprint.citations(str(self.ws), [str(path)])[str(path)]
        self.assertEqual([len(cited) for _, cited in found], [len(needle) + 4097])

    def test_the_program_is_named_in_its_usage(self):
        self.assertEqual(footprint.parser().prog, 'footprint.py')


if __name__ == '__main__':
    unittest.main()
