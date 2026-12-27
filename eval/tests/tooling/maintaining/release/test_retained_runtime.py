"""The retained-runtime tool turns `runtime-bin` link directories into `runtime.json` identity data and back.

Guarantee: `convert` records every `runtime-bin` directory of absolute links in an operation record before any
workspace write, writes the identity file beside it in the shape the release phases write, and removes the links.
`restore` returns the workspace to its recorded digest, link targets and modes included. A refusal covers the
whole workspace and writes nothing; held-out directories are never entered; the digest skips `.DS_Store` files.
Concrete fault: a link removed before the record exists, a restore that loses a mode or a target, an identity
that carries a time or path of the run, a walk that opens a held-out directory or a FIFO.
Consumer: the maintainers who prepare retained workspaces for archival. Valid alternative: any absolute link target.
Every case runs the tool as a child process on a fixture workspace under a fresh temporary directory.
"""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import socket
import stat
import subprocess
import sys
import tarfile
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[5]
TOOL = ROOT / 'maintaining/release/retained_runtime.py'
SUPPORT = ROOT / 'maintaining/release/release_support.py'
ARCHIVE = ROOT / 'skills/tackle/scripts/workspace_archive.py'
EXECUTABLE = os.path.realpath(sys.executable)
RECORD_KEYS = {'schema', 'workspace', 'state', 'before_sha256', 'after_sha256', 'directories', 'kept_shims'}
DIRECTORY_KEYS = {'path', 'mode', 'links', 'runtime_json', 'runtime_json_sha256', 'runtime_json_text'}
LINK_KEYS = {'name', 'target', 'target_hex', 'mode'}
PACK_KEYS = {'schema', 'workspace', 'state', 'before_sha256', 'after_sha256', 'roots'}
PACK_ROOT_KEYS = {'path', 'tar', 'tar_sha256', 'tree_sha256', 'entries'}
DESCRIPTION = 'Turn retained `runtime-bin` link directories into `runtime.json` identity data, recorded and restorable.'
FIFO_GUARD = '''import os, stat, sys
def refuse_fifo(event, args):
    if event == 'open' and args and isinstance(args[0], (str, bytes, os.PathLike)):
        try:
            mode = os.stat(args[0]).st_mode
        except OSError:
            return
        if stat.S_ISFIFO(mode):
            raise RuntimeError('fifo-opened:%s' % os.fsdecode(args[0]))
sys.addaudithook(refuse_fifo)
'''
RUN_CHILD = FIFO_GUARD + '''import runpy
tool = sys.argv[1]
sys.argv = [tool] + sys.argv[2:]
runpy.run_path(tool, run_name='__main__')
'''
INTERRUPT_CHILD = FIFO_GUARD + '''import runpy, tarfile, tempfile
point, scratch, tool = sys.argv[1:4]
sys.argv = [tool] + sys.argv[4:]
os.umask(0o022)
tempfile.tempdir = scratch
def stop(*args, **kwargs):
    os._exit(75)
if point == 'chmod':
    os.chmod = stop
elif point == 'extract':
    tarfile.TarFile.extractall = stop
elif point == 'replace':
    os.replace = stop
else:
    rmdir = os.rmdir
    os.rmdir = lambda path, *args, **kwargs: stop() if os.fsdecode(path).startswith(point + os.sep) else rmdir(path, *args, **kwargs)
runpy.run_path(tool, run_name='__main__')
'''
UNREADABLE_CHILD = FIFO_GUARD + '''import runpy, tarfile
real = tarfile.open
def unreadable(name=None, mode='r', fileobj=None, **kwargs):
    if fileobj is None and mode == 'r':
        raise tarfile.ReadError('unreadable')
    return real(name, mode, fileobj, **kwargs)
tarfile.open = unreadable
tool = sys.argv[1]
sys.argv = [tool] + sys.argv[2:]
runpy.run_path(tool, run_name='__main__')
'''
FILTER_CHILD = FIFO_GUARD + '''import json, runpy, sys, tarfile
filters = []
has_filters = hasattr(tarfile, 'fully_trusted_filter')
if not has_filters:
    tarfile.fully_trusted_filter = lambda member, path: member
original = tarfile.TarFile.extractall
def wrapped(self, *args, **kwargs):
    filters.append(kwargs.get('filter'))
    if not has_filters:
        kwargs.pop('filter', None)
    return original(self, *args, **kwargs)
tarfile.TarFile.extractall = wrapped
tool = sys.argv[1]
sys.argv = [tool] + sys.argv[2:]
code = 0
try:
    runpy.run_path(tool, run_name='__main__')
except SystemExit as error:
    code = error.code or 0
print(json.dumps({'code': code, 'filters': filters}))
'''

AUDIT_CHILD = FIFO_GUARD + '''import json, os, runpy, sys
seen = []
def hook(event, args):
    if event in ('open', 'os.scandir', 'os.listdir') and args and isinstance(args[0], (str, bytes, os.PathLike)):
        seen.append(os.fsdecode(args[0]))
sys.addaudithook(hook)
tool = sys.argv[1]
sys.argv = [tool] + sys.argv[2:]
code = 0
try:
    runpy.run_path(tool, run_name='__main__')
except SystemExit as error:
    code = error.code or 0
print(json.dumps({'code': code, 'held': [p for p in seen if 'heldout' in p.split(os.sep)]}))
'''


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


support = load('retained_support_fixture', SUPPORT)
archive = load('retained_archive_fixture', ARCHIVE)


def tool(*args, timeout=300):
    return subprocess.run([sys.executable, '-I', '-B', '-c', RUN_CHILD, str(TOOL), *map(str, args)],
                          capture_output=True, text=True, timeout=timeout)


def interrupt(point, scratch, *args):
    """Run the tool with umask 022 and the scratch directory, ending the process with 75 at the named point."""
    return subprocess.run([sys.executable, '-I', '-B', '-c', INTERRUPT_CHILD, str(point), str(scratch), str(TOOL),
                           *map(str, args)], capture_output=True, text=True, timeout=300)


def oracle(root):
    """Every entry with lstat kind, mode, file hash and link target bytes."""
    rows = {}

    def walk(path):
        with os.scandir(path) as it:
            entries = sorted(it, key=lambda e: os.fsencode(e.name))
        for entry in entries:
            mode = entry.stat(follow_symlinks=False).st_mode
            rel = os.path.relpath(entry.path, root)
            if stat.S_ISLNK(mode):
                rows[rel] = ('symlink', stat.S_IMODE(mode), os.fsencode(os.readlink(entry.path)))
            elif stat.S_ISDIR(mode):
                rows[rel] = ('directory', stat.S_IMODE(mode), None)
                walk(entry.path)
            elif stat.S_ISREG(mode):
                rows[rel] = ('file', stat.S_IMODE(mode), hashlib.sha256(Path(entry.path).read_bytes()).hexdigest())
            else:
                rows[rel] = ('other', stat.S_IMODE(mode), None)

    if os.path.isdir(root) and not os.path.islink(root):
        walk(root)
    return rows


def own_digest(root):
    rows = []

    def walk(path):
        with os.scandir(path) as it:
            entries = sorted(it, key=lambda e: os.fsencode(e.name))
        for entry in entries:
            if entry.name in ('heldout', '.DS_Store'):
                continue
            mode = entry.stat(follow_symlinks=False).st_mode
            if stat.S_ISLNK(mode):
                kind, payload = 'symlink', os.fsencode(os.readlink(entry.path)).hex()
            elif stat.S_ISDIR(mode):
                kind, payload = 'directory', None
            elif stat.S_ISREG(mode):
                kind, payload = 'file', hashlib.sha256(Path(entry.path).read_bytes()).hexdigest()
            else:
                kind, payload = 'other', None
            rows.append([os.fsencode(os.path.relpath(entry.path, root)).hex(), kind, stat.S_IMODE(mode), payload])
            if kind == 'directory':
                walk(entry.path)

    walk(root)
    return hashlib.sha256(json.dumps(rows, separators=(',', ':')).encode()).hexdigest()


def relax(path):
    for top, names, files in os.walk(path):
        os.chmod(top, 0o755)


def link(directory, name, target):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    os.symlink(target, directory / name)


def identity_text(links):
    return json.dumps({'links': links}, indent=2, sort_keys=True) + '\n'


def copy_workspace(source, destination):
    def entry(src, dst):
        if stat.S_ISFIFO(os.lstat(src).st_mode):
            os.mkfifo(dst)
            os.chmod(dst, stat.S_IMODE(os.lstat(src).st_mode))
            return dst
        return shutil.copy2(src, dst)

    shutil.copytree(source, destination, symlinks=True, copy_function=entry,
                    ignore=lambda d, names: [n for n in names if n == 'heldout'])


class RetainedRuntime(unittest.TestCase):
    def setUp(self):
        self.assertNotEqual(os.geteuid(), 0)
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.addCleanup(relax, temp.name)
        self.base = Path(os.path.realpath(temp.name))
        self.data = self.base / 'data'
        self.data.mkdir()
        self.node = self.data / 'node'
        self.node.write_bytes(b'node-binary')

    def standard(self, name='ws'):
        ws = self.base / name
        link(ws / 'a/runtime-bin', 'python3', EXECUTABLE)
        link(ws / 'b/runtime-bin', 'python3', EXECUTABLE)
        link(ws / 'b/runtime-bin', 'python3.10', EXECUTABLE)
        link(ws / 'c/runtime-bin', 'node', str(self.node))
        (ws / 'notes.txt').write_text('notes\n')
        os.symlink('notes.txt', ws / 'rel')
        return ws

    def refused(self, result, code):
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertTrue(result.stderr.startswith('retained_runtime:refused:%s:' % code), result.stderr)

    def convert(self, ws, record):
        return tool('convert', '--workspace', ws, '--record', record)

    def restore(self, ws, record):
        return tool('restore', '--workspace', ws, '--record', record)

    def test_convert_replaces_link_directories_with_identity_files(self):
        ws, record = self.standard(), self.base / 'rec'
        before = oracle(ws)
        result = self.convert(ws, record)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, 'converted 3 directories, 4 links'), result.stderr)
        after = oracle(ws)
        for name in ('a', 'b', 'c'):
            self.assertNotIn(name + '/runtime-bin', after)
        exe = support.probe(EXECUTABLE)
        self.assertEqual((ws / 'a/runtime.json').read_text(), identity_text({'python3': exe}))
        self.assertEqual((ws / 'b/runtime.json').read_text(), identity_text({'python3': exe, 'python3.10': exe}))
        node_text = (ws / 'c/runtime.json').read_text()
        self.assertEqual(node_text, identity_text({'node': {'binary_sha256': None, 'resolved': str(self.node), 'version': None}}))
        for name in ('a', 'b', 'c'):
            self.assertEqual(after[name + '/runtime.json'][:2], ('file', 0o644))
        expected = {k: v for k, v in before.items() if '/runtime-bin' not in k and not k.endswith('runtime-bin')}
        remaining = {k: v for k, v in after.items() if not k.endswith('runtime.json')}
        self.assertEqual(remaining, expected)

    def test_record_holds_exact_keys_and_original_links(self):
        ws, record = self.standard(), self.base / 'rec'
        before = oracle(ws)
        self.assertEqual(self.convert(ws, record).returncode, 0)
        value = json.loads((record / 'operation.json').read_text())
        self.assertEqual((record / 'operation.json').read_text(), json.dumps(value, indent=2, sort_keys=True) + '\n')
        self.assertEqual(set(value), RECORD_KEYS)
        self.assertEqual((value['schema'], value['state'], value['workspace']), ('tackle-retained-runtime/1', 'complete', str(ws)))
        self.assertEqual(value['kept_shims'], [])
        self.assertEqual([d['path'] for d in value['directories']], ['a/runtime-bin', 'b/runtime-bin', 'c/runtime-bin'])
        for directory in value['directories']:
            self.assertEqual(set(directory), DIRECTORY_KEYS)
            parent = directory['path'].rsplit('/', 1)[0]
            self.assertEqual(directory['runtime_json'], parent + '/runtime.json')
            self.assertEqual(directory['mode'], before[directory['path']][1])
            text = (ws / directory['runtime_json']).read_text()
            self.assertEqual(directory['runtime_json_text'], text)
            self.assertEqual(directory['runtime_json_sha256'], hashlib.sha256(text.encode()).hexdigest())
            for entry in directory['links']:
                self.assertEqual(set(entry), LINK_KEYS)
                original = before[directory['path'] + '/' + entry['name']]
                self.assertEqual(os.fsencode(entry['target']), original[2])
                self.assertEqual(bytes.fromhex(entry['target_hex']), original[2])
                self.assertEqual(entry['mode'], original[1])
        self.assertEqual([[e['name'] for e in d['links']] for d in value['directories']],
                         [['python3'], ['python3', 'python3.10'], ['node']])

    def test_archive_helper_keeps_links_as_data_before_and_accepts_after(self):
        ws, record = self.standard(), self.base / 'rec'
        rows, linked = archive._inventory(ws), oracle(ws)
        self.assertTrue([name for name, row in rows.items() if row['kind'] == 'symlink'])
        for name, row in rows.items():
            if row['kind'] == 'symlink':
                self.assertEqual(os.fsencode(row['link']), linked[name][2])
        self.assertEqual(self.convert(ws, record).returncode, 0)
        archive._settled_inventory(archive._inventory(ws))

    def test_restore_returns_exact_bytes_modes_and_targets(self):
        ws, record = self.standard(), self.base / 'rec'
        os.chmod(ws / 'b/runtime-bin', 0o750)
        lchmod = hasattr(os, 'lchmod')
        if lchmod:
            os.lchmod(ws / 'b/runtime-bin/python3.10', 0o700)
        before = oracle(ws)
        if not lchmod:
            self.assertEqual(before['b/runtime-bin/python3.10'][1], stat.S_IMODE(os.lstat(ws / 'b/runtime-bin/python3.10').st_mode))
        self.assertEqual(self.convert(ws, record).returncode, 0)
        result = self.restore(ws, record)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, 'restored 3 directories'), result.stderr)
        after = oracle(ws)
        self.assertEqual(after, before)
        self.assertEqual(after['b/runtime-bin'][1], 0o750)
        if lchmod:
            self.assertEqual(after['b/runtime-bin/python3.10'][1], 0o700)

    def test_repeated_convert_and_restore_change_nothing(self):
        ws, record = self.standard(), self.base / 'rec'
        self.assertEqual(self.convert(ws, record).returncode, 0)
        converted, text = oracle(ws), (record / 'operation.json').read_bytes()
        again = self.convert(ws, record)
        self.assertEqual((again.returncode, again.stdout.strip()), (0, 'already converted'))
        self.assertEqual((oracle(ws), (record / 'operation.json').read_bytes()), (converted, text))
        self.assertEqual(self.restore(ws, record).returncode, 0)
        restored = oracle(ws)
        again = self.restore(ws, record)
        self.assertEqual((again.returncode, again.stdout.strip()), (0, 'already restored'))
        self.assertEqual((oracle(ws), (record / 'operation.json').read_bytes()), (restored, text))

    def test_refusals_name_their_code_and_write_nothing(self):
        def plain(name):
            ws = self.base / name
            ws.mkdir()
            return ws

        cases = []
        regular = self.base / 'regular-file'
        regular.write_text('x')
        cases.append(('workspace-not-directory', regular, None))
        real = plain('real-directory')
        alias = self.base / 'alias'
        os.symlink(real, alias)
        cases.append(('workspace-not-directory', alias, None))
        ws = plain('file-shim')
        (ws / 'runtime-bin').write_text('x')
        cases.append(('shim-not-directory', ws, None))
        ws = plain('mixed')
        link(ws / 'runtime-bin', 'python3', EXECUTABLE)
        (ws / 'runtime-bin/other').write_text('x')
        cases.append(('mixed-shim', ws, None))
        ws = plain('directory-target')
        link(ws / 'runtime-bin', 'python3', str(self.data))
        cases.append(('unexpected-target', ws, None))
        ws = plain('relative-target')
        (ws / 'data.txt').write_text('x')
        link(ws / 'runtime-bin', 'python3', '../data.txt')
        cases.append(('unexpected-target', ws, None))
        ws = plain('dangling-target')
        link(ws / 'runtime-bin', 'python3', str(self.data / 'missing'))
        cases.append(('unexpected-target', ws, None))
        ws = plain('identity-present')
        link(ws / 'runtime-bin', 'python3', EXECUTABLE)
        (ws / 'runtime.json').write_text('{}')
        cases.append(('identity-exists', ws, None))
        ws = plain('inside')
        link(ws / 'runtime-bin', 'python3', EXECUTABLE)
        cases.append(('record-inside-workspace', ws, ws / 'rec'))
        for index, (code, ws, record) in enumerate(cases):
            with self.subTest(code=code, workspace=ws.name):
                record = record or self.base / ('rec-%d' % index)
                before = oracle(ws)
                result = self.convert(ws, record)
                self.refused(result, code)
                self.assertEqual(oracle(ws), before)
                self.assertFalse(os.path.lexists(record / 'operation.json'))

        ws, record = self.standard('stale'), self.base / 'rec-stale'
        self.assertEqual(self.convert(ws, record).returncode, 0)
        (ws / 'notes.txt').write_text('changed\n')
        before, text = oracle(ws), (record / 'operation.json').read_bytes()
        result = self.convert(ws, record)
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (2, '', 'retained_runtime:refused:record-mismatch:%s\n' % (record / 'operation.json')))
        self.assertEqual((oracle(ws), (record / 'operation.json').read_bytes()), (before, text))

        first, second = self.standard('first'), self.standard('second')
        other = self.base / 'rec-first'
        self.assertEqual(self.convert(first, other).returncode, 0)
        text, before = (other / 'operation.json').read_bytes(), oracle(second)
        self.refused(self.convert(second, other), 'record-mismatch')
        self.refused(self.restore(second, other), 'record-mismatch')
        self.assertEqual((oracle(second), (other / 'operation.json').read_bytes()), (before, text))

        ws, empty = self.standard('no-record'), self.base / 'rec-empty'
        empty.mkdir()
        before = oracle(ws)
        result = self.restore(ws, empty)
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (2, '', 'retained_runtime:refused:no-record:%s\n' % (empty / 'operation.json')))
        self.assertEqual((oracle(ws), os.listdir(empty)), (before, []))

        ws, record = self.standard('changed'), self.base / 'rec-changed'
        self.assertEqual(self.convert(ws, record).returncode, 0)
        (ws / 'a/runtime.json').write_text('not a prefix')
        before, text = oracle(ws), (record / 'operation.json').read_bytes()
        self.refused(self.restore(ws, record), 'identity-changed')
        self.assertEqual((oracle(ws), (record / 'operation.json').read_bytes()), (before, text))

        ws, record = self.standard('conflict'), self.base / 'rec-conflict'
        self.assertEqual(self.convert(ws, record).returncode, 0)
        (ws / 'a/runtime-bin').mkdir()
        (ws / 'a/runtime-bin/python3').write_text('occupied')
        before, text = oracle(ws), (record / 'operation.json').read_bytes()
        result = self.restore(ws, record)
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (2, '', 'retained_runtime:refused:restore-conflict:a/runtime-bin/python3\n'))
        self.assertEqual((oracle(ws), (record / 'operation.json').read_bytes()), (before, text))

        ws, record = self.standard('identity-link'), self.base / 'rec-identity-link'
        self.assertEqual(self.convert(ws, record).returncode, 0)
        os.rename(ws / 'a/runtime.json', self.data / 'a-runtime.json')
        os.symlink(self.data / 'a-runtime.json', ws / 'a/runtime.json')
        before, text = oracle(ws), (record / 'operation.json').read_bytes()
        result = self.restore(ws, record)
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (2, '', 'retained_runtime:refused:identity-changed:a/runtime.json\n'))
        self.assertEqual((oracle(ws), (record / 'operation.json').read_bytes()), (before, text))

        ws, record = self.standard('file-at-shim'), self.base / 'rec-file-at-shim'
        self.assertEqual(self.convert(ws, record).returncode, 0)
        (ws / 'a/runtime-bin').write_text('occupied')
        before, text = oracle(ws), (record / 'operation.json').read_bytes()
        result = self.restore(ws, record)
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (2, '', 'retained_runtime:refused:restore-conflict:a/runtime-bin\n'))
        self.assertEqual((oracle(ws), (record / 'operation.json').read_bytes()), (before, text))

    def test_validation_precedes_every_workspace_change(self):
        ws, record = self.base / 'ws', self.base / 'rec'
        link(ws / 'a/runtime-bin', 'python3', EXECUTABLE)
        link(ws / 'z/runtime-bin', 'python3', EXECUTABLE)
        (ws / 'z/runtime-bin/other').write_text('x')
        before = oracle(ws)
        self.refused(self.convert(ws, record), 'mixed-shim')
        self.assertEqual(oracle(ws), before)
        self.assertTrue(os.path.islink(ws / 'a/runtime-bin/python3'))

    def test_directories_without_links_are_kept_and_listed(self):
        ws, record = self.base / 'ws', self.base / 'rec'
        (ws / 'empty/runtime-bin').mkdir(parents=True)
        (ws / 'copied/runtime-bin').mkdir(parents=True)
        (ws / 'copied/runtime-bin/python3').write_bytes(b'copy')
        before = oracle(ws)
        result = self.convert(ws, record)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, 'converted 0 directories, 0 links'), result.stderr)
        self.assertEqual(oracle(ws), before)
        value = json.loads((record / 'operation.json').read_text())
        self.assertEqual(value['kept_shims'], ['copied/runtime-bin', 'empty/runtime-bin'])
        self.assertEqual(value['directories'], [])

    def test_held_out_directories_are_never_entered(self):
        ws, record = self.base / 'ws', self.base / 'rec'
        link(ws / 'heldout/x/runtime-bin', 'python3', EXECUTABLE)
        link(ws / 'deep/heldout/runtime-bin', 'python3', EXECUTABLE)
        link(ws / 'normal/runtime-bin', 'python3', EXECUTABLE)
        before = oracle(ws)
        for args in (('convert', '--workspace', ws, '--record', record), ('digest', '--workspace', ws)):
            result = subprocess.run([sys.executable, '-I', '-B', '-c', AUDIT_CHILD, str(TOOL), *map(str, args)],
                                    capture_output=True, text=True, timeout=300)
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout.strip().split('\n')[-1])
            self.assertEqual(report, {'code': 0, 'held': []})
        after = oracle(ws)
        self.assertIn('heldout/x/runtime-bin/python3', after)
        self.assertIn('deep/heldout/runtime-bin/python3', after)
        self.assertNotIn('normal/runtime-bin', after)
        value = json.loads((record / 'operation.json').read_text())
        self.assertEqual([d['path'] for d in value['directories']], ['normal/runtime-bin'])
        self.assertNotIn('heldout', (record / 'operation.json').read_text())
        self.assertEqual({k: v for k, v in after.items() if 'heldout' in k}, {k: v for k, v in before.items() if 'heldout' in k})

    def interrupted(self):
        ws, record = self.base / 'ws', self.base / 'rec'
        link(ws / 'x/runtime-bin', 'python3', EXECUTABLE)
        link(ws / 'y/runtime-bin', 'python3', EXECUTABLE)
        os.chmod(ws / 'y', 0o555)
        before = oracle(ws)
        result = self.convert(ws, record)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertTrue(result.stderr.startswith('retained_runtime:error:'), result.stderr)
        value = json.loads((record / 'operation.json').read_text())
        self.assertEqual(value['state'], 'planned')
        self.assertEqual([d['path'] for d in value['directories']], ['x/runtime-bin', 'y/runtime-bin'])
        self.assertTrue(os.path.exists(ws / 'x/runtime.json'))
        self.assertFalse(os.path.lexists(ws / 'x/runtime-bin'))
        self.assertTrue(os.path.islink(ws / 'y/runtime-bin/python3'))
        self.refused(self.convert(ws, record), 'record-mismatch')
        return ws, record, before

    def test_interrupted_convert_is_resolved_by_restore(self):
        ws, record, before = self.interrupted()
        result = self.restore(ws, record)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, 'restored 2 directories'), result.stderr)
        os.chmod(ws / 'y', 0o755)
        before['y'] = ('directory', 0o755, None)
        self.assertEqual(oracle(ws), before)

    def test_restore_removes_own_truncated_identity_file(self):
        ws, record, before = self.interrupted()
        path = ws / 'x/runtime.json'
        path.write_bytes(path.read_bytes()[:10])
        result = self.restore(ws, record)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, 'restored 2 directories'), result.stderr)
        os.chmod(ws / 'y', 0o755)
        before['y'] = ('directory', 0o755, None)
        self.assertEqual(oracle(ws), before)

    def test_workspace_without_shims_records_nothing_to_do(self):
        ws, record = self.base / 'ws', self.base / 'rec'
        (ws / 'sub').mkdir(parents=True)
        (ws / 'sub/file.txt').write_text('x')
        before = oracle(ws)
        result = self.convert(ws, record)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, 'converted 0 directories, 0 links'), result.stderr)
        value = json.loads((record / 'operation.json').read_text())
        self.assertEqual((value['state'], value['directories'], value['kept_shims']), ('complete', [], []))
        self.assertEqual(value['before_sha256'], value['after_sha256'])
        self.assertEqual(oracle(ws), before)

    def test_fifo_is_neither_opened_nor_refused(self):
        ws, record = self.base / 'ws', self.base / 'rec'
        link(ws / 'bin/runtime-bin', 'python3', EXECUTABLE)
        os.mkfifo(ws / 'bin/pipe')
        before_digest = own_digest(ws)
        rows = oracle(ws)
        self.assertEqual(rows['bin/pipe'][0], 'other')
        result = tool('digest', '--workspace', ws, timeout=60)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, before_digest), result.stderr)
        result = tool('convert', '--workspace', ws, '--record', record, timeout=60)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, 'converted 1 directories, 1 links'), result.stderr)
        result = tool('digest', '--workspace', ws, timeout=60)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, own_digest(ws)), result.stderr)
        result = tool('restore', '--workspace', ws, '--record', record, timeout=60)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, 'restored 1 directories'), result.stderr)
        self.assertTrue(stat.S_ISFIFO(os.lstat(ws / 'bin/pipe').st_mode))
        self.assertEqual(own_digest(ws), before_digest)

    def test_digest_form_matches_independent_computation(self):
        ws, record = self.standard(), self.base / 'rec'
        before = own_digest(ws)
        result = tool('digest', '--workspace', ws)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, before), result.stderr)
        self.assertEqual(self.convert(ws, record).returncode, 0)
        after = own_digest(ws)
        value = json.loads((record / 'operation.json').read_text())
        self.assertEqual((value['before_sha256'], value['after_sha256']), (before, after))
        self.assertEqual(tool('digest', '--workspace', ws).stdout.strip(), after)
        (ws / '.DS_Store').write_bytes(b'finder')
        (ws / 'a/.DS_Store').write_bytes(b'finder')
        self.assertEqual(own_digest(ws), after)
        self.assertEqual(tool('digest', '--workspace', ws).stdout.strip(), after)

    def test_copy_and_original_reach_same_digests(self):
        ws = self.standard()
        copy = self.base / 'copy'
        copy_workspace(ws, copy)
        first, second = self.base / 'rec-original', self.base / 'rec-copy'
        self.assertEqual(self.convert(ws, first).returncode, 0)
        self.assertEqual(self.convert(copy, second).returncode, 0)
        one = json.loads((first / 'operation.json').read_text())
        two = json.loads((second / 'operation.json').read_text())
        self.assertEqual((one['before_sha256'], one['after_sha256']), (two['before_sha256'], two['after_sha256']))
        self.assertEqual([d['runtime_json_text'] for d in one['directories']], [d['runtime_json_text'] for d in two['directories']])

    def pack_fixture(self, name='pws'):
        ws = self.base / name
        fix = ws / 'v/fix'
        fix.mkdir(parents=True)
        (ws / 'outside.txt').write_text('outside\n')
        (fix / 'a-file').write_text('a\n')
        os.chmod(fix / 'a-file', 0o640)
        os.symlink(EXECUTABLE, fix / 'b-abs')
        if hasattr(os, 'lchmod'):
            os.lchmod(fix / 'b-abs', 0o700)
        os.symlink('a-file', fix / 'c-rel')
        (fix / 'd').mkdir()
        (fix / 'd/deep').write_text('deep\n')
        os.chmod(fix / 'd/deep', 0o555)
        os.chmod(fix / 'd', 0o750)
        os.symlink(str(self.data / 'missing'), fix / 'e-dangling')
        os.symlink(b'\xff\xfebad', fix / 'f-raw')
        os.mkfifo(fix / 'g-fifo')
        os.chmod(fix / 'g-fifo', 0o600)
        return ws

    def pack(self, ws, record, *roots):
        args = ['pack', '--workspace', ws, '--record', record]
        for root in roots or ('v/fix',):
            args += ['--root', root]
        return tool(*args)

    def unpack(self, ws, record):
        return tool('unpack', '--workspace', ws, '--record', record)

    def packed(self, name='pws'):
        ws, record = self.pack_fixture(name), self.base / ('rec-' + name)
        before = oracle(ws)
        result = self.pack(ws, record)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, 'packed 1 roots, 8 entries'), result.stderr)
        return ws, record, before

    def rewrite_record(self, record, **changes):
        path = record / 'operation.json'
        value = json.loads(path.read_text())
        for key, item in changes.items():
            if key == 'tar_sha256':
                value['roots'][0][key] = item
            else:
                value[key] = item
        path.write_text(json.dumps(value, indent=2, sort_keys=True) + '\n')

    def test_pack_writes_one_verified_tar_per_root(self):
        ws = self.pack_fixture()
        record = self.base / 'rec'
        with self.assertRaises(ValueError) as caught:
            archive._inventory(ws)
        self.assertEqual(str(caught.exception), 'unsupported-file-type')
        result = self.pack(ws, record)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, 'packed 1 roots, 8 entries'), result.stderr)
        self.assertFalse(os.path.lexists(ws / 'v/fix'))
        tar = ws / 'v/fix.tar'
        self.assertEqual(stat.S_IMODE(os.lstat(tar).st_mode), 0o644)
        with tarfile.open(tar) as handle:
            names = handle.getnames()
        self.assertTrue(names and all(n == 'fix' or n.startswith('fix/') for n in names), names)
        value = json.loads((record / 'operation.json').read_text())
        self.assertEqual((record / 'operation.json').read_text(), json.dumps(value, indent=2, sort_keys=True) + '\n')
        self.assertEqual(set(value), PACK_KEYS)
        self.assertEqual((value['schema'], value['state'], value['workspace']), ('tackle-retained-pack/1', 'complete', str(ws)))
        self.assertEqual(len(value['roots']), 1)
        row = value['roots'][0]
        self.assertEqual(set(row), PACK_ROOT_KEYS)
        self.assertEqual((row['path'], row['tar'], row['entries']), ('v/fix', 'v/fix.tar', 8))
        self.assertEqual(row['tar_sha256'], hashlib.sha256(tar.read_bytes()).hexdigest())
        archive._settled_inventory(archive._inventory(ws))

    def test_unpack_restores_every_entry_exactly(self):
        ws, record, before = self.packed()
        result = self.unpack(ws, record)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, 'unpacked 1 roots'), result.stderr)
        after = oracle(ws)
        self.assertEqual(after, before)
        self.assertEqual(after['v/fix/g-fifo'][0], 'other')
        self.assertEqual(after['v/fix/f-raw'][2], b'\xff\xfebad')
        self.assertEqual((after['v/fix/d/deep'][1], after['v/fix/d'][1], after['v/fix/a-file'][1]), (0o555, 0o750, 0o640))
        if hasattr(os, 'lchmod'):
            self.assertEqual(after['v/fix/b-abs'][1], 0o700)
        self.assertFalse(os.path.lexists(ws / 'v/fix.tar'))

    def test_repeated_pack_and_unpack_change_nothing(self):
        ws, record, before = self.packed()
        text, packed = (record / 'operation.json').read_bytes(), oracle(ws)
        again = self.pack(ws, record)
        self.assertEqual((again.returncode, again.stdout.strip()), (0, 'already packed'), again.stderr)
        self.assertEqual((oracle(ws), (record / 'operation.json').read_bytes()), (packed, text))
        self.assertEqual(self.unpack(ws, record).returncode, 0)
        again = self.unpack(ws, record)
        self.assertEqual((again.returncode, again.stdout.strip()), (0, 'already unpacked'), again.stderr)
        self.assertEqual((oracle(ws), (record / 'operation.json').read_bytes()), (before, text))

    def test_pack_refusals_name_their_code_and_write_nothing(self):
        def check(code, ws, record, *roots):
            before = oracle(ws)
            result = self.pack(ws, record, *roots)
            self.refused(result, code)
            self.assertEqual(oracle(ws), before)
            self.assertFalse(os.path.lexists(record / 'operation.json'))

        ws = self.pack_fixture('missing')
        check('root-not-directory', ws, self.base / 'rec-1', 'v/absent')
        ws = self.pack_fixture('alias')
        os.symlink('fix', ws / 'v/alias')
        check('root-not-directory', ws, self.base / 'rec-2', 'v/alias')
        ws = self.pack_fixture('dots')
        check('invalid-root', ws, self.base / 'rec-3', 'v/../v/fix')
        check('invalid-root', ws, self.base / 'rec-3', str(ws / 'v/fix'))
        check('invalid-root', ws, self.base / 'rec-3', 'v/./fix')
        ws = self.pack_fixture('nested')
        check('nested-roots', ws, self.base / 'rec-4', 'v/fix', 'v/fix/d')
        ws = self.pack_fixture('target')
        (ws / 'v/fix.tar').write_text('occupied')
        check('pack-target-exists', ws, self.base / 'rec-5')
        ws = self.pack_fixture('held')
        (ws / 'v/fix/d/heldout').write_text('x')
        check('heldout-inside-root', ws, self.base / 'rec-6')
        ws = self.pack_fixture('three')
        (ws / 'v/other').mkdir()
        before = oracle(ws)
        result = self.pack(ws, self.base / 'rec-7', 'v/fix', 'v/other', 'v/fix/d')
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (2, '', 'retained_runtime:refused:nested-roots:v/fix/d\n'))
        self.assertEqual(oracle(ws), before)
        self.assertFalse(os.path.lexists(self.base / 'rec-7/operation.json'))

        ws, garbled = self.pack_fixture('garbled'), self.base / 'rec-garbled'
        garbled.mkdir()
        (garbled / 'operation.json').write_text('not json\n')
        before = oracle(ws)
        self.refused(self.pack(ws, garbled), 'record-mismatch')
        self.refused(self.unpack(ws, garbled), 'record-mismatch')
        self.assertEqual((oracle(ws), (garbled / 'operation.json').read_text()), (before, 'not json\n'))

        ws, record, _ = self.packed('stale')
        (ws / 'outside.txt').write_text('changed\n')
        state, text = oracle(ws), (record / 'operation.json').read_bytes()
        self.refused(self.pack(ws, record), 'record-mismatch')
        self.assertEqual((oracle(ws), (record / 'operation.json').read_bytes()), (state, text))

        first, second = self.pack_fixture('first'), self.pack_fixture('second')
        other = self.base / 'rec-first'
        self.assertEqual(self.pack(first, other).returncode, 0)
        text, before = (other / 'operation.json').read_bytes(), oracle(second)
        self.refused(self.pack(second, other), 'record-mismatch')
        self.refused(self.unpack(second, other), 'record-mismatch')
        self.assertEqual((oracle(second), (other / 'operation.json').read_bytes()), (before, text))

        ws, empty = self.pack_fixture('bare'), self.base / 'rec-empty'
        empty.mkdir()
        before = oracle(ws)
        self.refused(self.unpack(ws, empty), 'no-record')
        self.assertEqual((oracle(ws), os.listdir(empty)), (before, []))

        ws, record = self.standard('shim'), self.base / 'rec-shim'
        before = oracle(ws)
        result = tool('convert', '--workspace', ws, '--record', record, '--shim-name', 'bin')
        self.refused(result, 'invalid-shim-name')
        self.assertEqual(oracle(ws), before)
        self.assertFalse(os.path.lexists(record / 'operation.json'))

    def test_interrupted_removal_is_resolved_by_unpack(self):
        for variant in ('whole', 'partial'):
            with self.subTest(variant=variant):
                ws, record, before = self.packed('ws-' + variant)
                copy_workspace(self.pack_fixture('orig-' + variant) / 'v/fix', ws / 'v/fix')
                if variant == 'partial':
                    os.unlink(ws / 'v/fix/a-file')
                self.rewrite_record(record, state='planned', after_sha256=None)
                self.refused(self.pack(ws, record), 'record-mismatch')
                result = self.unpack(ws, record)
                self.assertEqual((result.returncode, result.stdout.strip()), (0, 'unpacked 1 roots'), result.stderr)
                self.assertEqual(oracle(ws), before)
                self.assertFalse(os.path.lexists(ws / 'v/fix.tar'))

    def test_interrupted_tar_write_is_resolved_by_unpack(self):
        ws, record, before = self.packed()
        self.assertEqual(self.unpack(ws, record).returncode, 0)
        (ws / 'v/fix.tar').write_bytes(b'\0' * 1024)
        self.rewrite_record(record, state='planned', after_sha256=None, tar_sha256=None)
        result = self.unpack(ws, record)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, 'unpacked 1 roots'), result.stderr)
        self.assertFalse(os.path.lexists(ws / 'v/fix.tar'))
        self.assertEqual(oracle(ws), before)

    def test_damaged_tar_is_refused(self):
        ws, record, before = self.packed()
        with open(ws / 'v/fix.tar', 'r+b') as handle:
            handle.truncate(512)
        damaged = oracle(ws)
        result = self.unpack(ws, record)
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (2, '', 'retained_runtime:refused:identity-changed:v/fix.tar\n'))
        self.assertEqual(oracle(ws), damaged)

    def test_unpack_clears_a_staging_leftover(self):
        ws, record, before = self.packed()
        (ws / 'v/.fix.unpack').mkdir()
        (ws / 'v/.fix.unpack/junk').write_text('junk')
        result = self.unpack(ws, record)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, 'unpacked 1 roots'), result.stderr)
        self.assertEqual(oracle(ws), before)
        ws, record, before = self.packed('file-leftover')
        (ws / 'v/.fix.unpack').write_text('junk')
        result = self.unpack(ws, record)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, 'unpacked 1 roots'), result.stderr)
        self.assertEqual(oracle(ws), before)

    def test_shim_names_convert_each_named_directory(self):
        ws, record = self.base / 'ws', self.base / 'rec'
        link(ws / 'wiring/full-runtime-bin', 'python3', EXECUTABLE)
        link(ws / 'wiring/final-runtime-bin', 'python3', EXECUTABLE)
        link(ws / 'wiring/runtime-bin', 'python3', EXECUTABLE)
        before = oracle(ws)
        result = tool('convert', '--workspace', ws, '--record', record,
                      '--shim-name', 'full-runtime-bin', '--shim-name', 'final-runtime-bin')
        self.assertEqual((result.returncode, result.stdout.strip()), (0, 'converted 2 directories, 2 links'), result.stderr)
        self.assertTrue((ws / 'wiring/full-runtime.json').is_file())
        self.assertTrue((ws / 'wiring/final-runtime.json').is_file())
        self.assertTrue(os.path.islink(ws / 'wiring/runtime-bin/python3'))
        self.assertFalse(os.path.lexists(ws / 'wiring/full-runtime-bin'))
        self.assertFalse(os.path.exists(ws / 'wiring/runtime.json'))
        value = json.loads((record / 'operation.json').read_text())
        self.assertEqual([d['runtime_json'] for d in value['directories']],
                         ['wiring/final-runtime.json', 'wiring/full-runtime.json'])
        result = self.restore(ws, record)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, 'restored 2 directories'), result.stderr)
        self.assertEqual(oracle(ws), before)

    def test_pack_digests_match_independent_computation(self):
        ws = self.pack_fixture()
        record = self.base / 'rec'
        tree, before = own_digest(ws / 'v/fix'), own_digest(ws)
        self.assertEqual(self.pack(ws, record).returncode, 0)
        value = json.loads((record / 'operation.json').read_text())
        self.assertEqual((value['roots'][0]['tree_sha256'], value['before_sha256'], value['after_sha256']),
                         (tree, before, own_digest(ws)))

    def test_extraction_uses_the_fully_trusted_filter(self):
        ws = self.pack_fixture()
        record = self.base / 'rec'
        before = oracle(ws)
        for command, args in (('pack', ('--root', 'v/fix')), ('unpack', ())):
            result = subprocess.run([sys.executable, '-I', '-B', '-c', FILTER_CHILD, str(TOOL), command,
                                     '--workspace', str(ws), '--record', str(record), *args],
                                    capture_output=True, text=True, timeout=300)
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout.strip().split('\n')[-1])
            self.assertEqual(report['code'], 0)
            self.assertTrue(report['filters'])
            self.assertEqual(set(report['filters']), {'fully_trusted'})
        self.assertEqual(oracle(ws), before)

    def test_invalid_arguments_refused(self):
        ws, record = self.standard(), self.base / 'rec'
        result = tool('digest')
        self.assertEqual((result.returncode, result.stdout), (2, ''), result.stderr)
        self.assertIn('the following arguments are required: --workspace', result.stderr)
        result = tool('convert', '--workspace', ws)
        self.assertEqual((result.returncode, result.stdout), (2, ''), result.stderr)
        self.assertIn('--record is required', result.stderr)
        result = tool('pack', '--workspace', ws, '--record', record)
        self.assertEqual((result.returncode, result.stdout), (2, ''), result.stderr)
        self.assertIn('--root is required', result.stderr)
        self.assertFalse(os.path.lexists(record))
        result = tool('--help')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(DESCRIPTION, ' '.join(result.stdout.split()))

    def test_existing_empty_record_directory_is_used(self):
        for command, expected in (('convert', 'converted 3 directories, 4 links'), ('pack', 'packed 1 roots, 8 entries')):
            with self.subTest(command=command):
                record = self.base / ('rec-' + command)
                record.mkdir()
                if command == 'convert':
                    result = self.convert(self.standard('ws-convert'), record)
                else:
                    result = self.pack(self.pack_fixture('ws-pack'), record)
                self.assertEqual((result.returncode, result.stdout.strip()), (0, expected), result.stderr)
                self.assertEqual(json.loads((record / 'operation.json').read_text())['state'], 'complete')

    def test_link_to_a_directory_inside_a_root_stays_a_link(self):
        ws, record = self.pack_fixture(), self.base / 'rec'
        linked = self.data / 'linked'
        linked.mkdir()
        (linked / 'heldout').write_text('x')
        (linked / 'kept').write_text('kept\n')
        os.symlink(linked, ws / 'v/fix/h-dir-link')
        before, outside = oracle(ws), oracle(linked)
        result = self.pack(ws, record)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, 'packed 1 roots, 9 entries'), result.stderr)
        self.assertEqual(oracle(linked), outside)
        result = self.unpack(ws, record)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, 'unpacked 1 roots'), result.stderr)
        self.assertEqual((oracle(ws), oracle(linked)), (before, outside))

    def test_interrupted_steps_leave_final_modes_and_a_named_scratch(self):
        scratch = self.base / 'scratch'
        scratch.mkdir()
        ws, record = self.base / 'ws', self.base / 'rec'
        link(ws / 'a/runtime-bin', 'node', str(self.node))
        result = interrupt('chmod', scratch, 'convert', '--workspace', ws, '--record', record)
        self.assertEqual(result.returncode, 75, result.stderr)
        self.assertEqual(stat.S_IMODE(os.lstat(ws / 'a/runtime.json').st_mode), 0o644)
        for point, name in (('chmod', 'tar-mode'), ('removal', 'removal'), ('extract', 'verify')):
            ws, record = self.pack_fixture(name), self.base / ('rec-' + name)
            result = interrupt(ws if point == 'removal' else point, scratch,
                               'pack', '--workspace', ws, '--record', record, '--root', 'v/fix')
            self.assertEqual(result.returncode, 75, result.stderr)
            if point == 'chmod':
                self.assertEqual(stat.S_IMODE(os.lstat(ws / 'v/fix.tar').st_mode), 0o644)
            elif point == 'removal':
                self.assertEqual(stat.S_IMODE(os.lstat(ws / 'v/fix/d').st_mode), 0o750)
                self.assertEqual(os.listdir(scratch), [])
            else:
                self.assertRegex(' '.join(os.listdir(scratch)), r'^retained-pack-[a-z0-9_]{8}$')

    def test_failed_pack_write_reports_the_error_and_keeps_a_planned_record(self):
        ws, record = self.pack_fixture(), self.base / 'rec'
        os.chmod(ws / 'v', 0o555)
        before = oracle(ws)
        result = self.pack(ws, record)
        self.assertEqual((result.returncode, result.stdout), (1, ''), result.stderr)
        self.assertTrue(result.stderr.startswith('retained_runtime:error:'), result.stderr)
        self.assertEqual(oracle(ws), before)
        self.assertEqual(json.loads((record / 'operation.json').read_text())['state'], 'planned')

    def test_an_entry_the_tar_cannot_hold_fails_pack_verification(self):
        ws, record = self.pack_fixture(), self.base / 'rec'
        here = os.getcwd()
        os.chdir(ws / 'v/fix')
        try:
            with socket.socket(socket.AF_UNIX) as server:
                server.bind('h-socket')
        finally:
            os.chdir(here)
        before = oracle(ws)
        result = self.pack(ws, record)
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (1, '', 'retained_runtime:pack-verify-mismatch:v/fix\n'))
        self.assertEqual({key: row for key, row in oracle(ws).items() if key != 'v/fix.tar'}, before)
        result = self.unpack(ws, record)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, 'unpacked 1 roots'), result.stderr)
        self.assertEqual(oracle(ws), before)

    def test_pack_keeps_the_tree_when_its_tar_cannot_be_read_back(self):
        ws, record = self.pack_fixture(), self.base / 'rec'
        before = oracle(ws)
        result = subprocess.run([sys.executable, '-I', '-B', '-c', UNREADABLE_CHILD, str(TOOL), 'pack', '--workspace', str(ws),
                                 '--record', str(record), '--root', 'v/fix'], capture_output=True, text=True, timeout=300)
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (1, '', 'retained_runtime:pack-verify-mismatch:v/fix\n'))
        self.assertEqual({key: row for key, row in oracle(ws).items() if key != 'v/fix.tar'}, before)

    def test_unpack_refuses_a_missing_tar(self):
        ws, record, _ = self.packed()
        os.unlink(ws / 'v/fix.tar')
        state = oracle(ws)
        result = self.unpack(ws, record)
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (2, '', 'retained_runtime:refused:restore-conflict:v/fix\n'))
        self.assertEqual(oracle(ws), state)

    def test_unpack_refuses_a_foreign_tar_beside_a_matching_tree(self):
        ws, record, _ = self.packed()
        copy_workspace(self.pack_fixture('orig') / 'v/fix', ws / 'v/fix')
        (ws / 'v/fix.tar').write_bytes(b'foreign')
        state = oracle(ws)
        result = self.unpack(ws, record)
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (2, '', 'retained_runtime:refused:identity-changed:v/fix.tar\n'))
        self.assertEqual(oracle(ws), state)

    def test_unpack_refuses_a_tar_whose_tree_disagrees_with_the_record(self):
        ws, record, _ = self.packed()
        path = record / 'operation.json'
        value = json.loads(path.read_text())
        value['roots'][0]['tree_sha256'] = '0' * 64
        path.write_text(json.dumps(value, indent=2, sort_keys=True) + '\n')
        state = oracle(ws)
        result = self.unpack(ws, record)
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (1, '', 'retained_runtime:unpack-verify-mismatch:v/fix\n'))
        self.assertEqual(oracle(ws), state)

    def test_failed_unpack_write_reports_the_error_and_keeps_the_tar(self):
        ws, record, _ = self.packed()
        os.chmod(ws / 'v', 0o555)
        state = oracle(ws)
        result = self.unpack(ws, record)
        self.assertEqual((result.returncode, result.stdout), (1, ''), result.stderr)
        self.assertTrue(result.stderr.startswith('retained_runtime:error:'), result.stderr)
        self.assertEqual(oracle(ws), state)

    def test_unpack_reports_a_change_outside_the_roots(self):
        ws, record, before = self.packed()
        (ws / 'outside.txt').write_text('changed\n')
        result = self.unpack(ws, record)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (1, '', 'retained_runtime:restore-mismatch\n'))
        after = oracle(ws)
        self.assertEqual(after, dict(before, **{'outside.txt': after['outside.txt']}))
        self.assertEqual((ws / 'outside.txt').read_text(), 'changed\n')

    def test_interrupted_record_write_leaves_a_hidden_temporary(self):
        scratch = self.base / 'scratch'
        scratch.mkdir()
        ws, record = self.base / 'ws', self.base / 'rec'
        link(ws / 'a/runtime-bin', 'node', str(self.node))
        before = oracle(ws)
        result = interrupt('replace', scratch, 'convert', '--workspace', ws, '--record', record)
        self.assertEqual(result.returncode, 75, result.stderr)
        self.assertEqual(oracle(ws), before)
        names = os.listdir(record)
        self.assertRegex(' '.join(names), r'^\.operation-[a-z0-9_]{8}$')
        self.assertEqual(json.loads((record / names[0]).read_text())['state'], 'planned')

    def test_failed_restore_write_reports_the_error_and_keeps_the_identity(self):
        ws, record = self.standard(), self.base / 'rec'
        self.assertEqual(self.convert(ws, record).returncode, 0)
        os.chmod(ws / 'a', 0o555)
        state = oracle(ws)
        result = self.restore(ws, record)
        self.assertEqual((result.returncode, result.stdout), (1, ''), result.stderr)
        self.assertTrue(result.stderr.startswith('retained_runtime:error:'), result.stderr)
        self.assertEqual(oracle(ws), state)

    def test_restore_reports_a_change_outside_the_link_directories(self):
        ws, record = self.standard(), self.base / 'rec'
        before = oracle(ws)
        self.assertEqual(self.convert(ws, record).returncode, 0)
        (ws / 'notes.txt').write_text('changed\n')
        result = self.restore(ws, record)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (1, '', 'retained_runtime:restore-mismatch\n'))
        after = oracle(ws)
        self.assertEqual(after, dict(before, **{'notes.txt': after['notes.txt']}))
        self.assertEqual((ws / 'notes.txt').read_text(), 'changed\n')


if __name__ == '__main__':
    unittest.main()
