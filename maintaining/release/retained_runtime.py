"""Turn retained `runtime-bin` link directories into `runtime.json` identity data, recorded and restorable.

`convert` writes an operation record first, then replaces each directory of absolute links with the identity file
the release phases write. `restore` rebuilds the links from the record. `digest` prints the workspace digest.
`pack` writes each given fixture root to one tar file beside it, and `unpack` restores the roots from the record.
Entries named `heldout` are never listed, opened or changed, and the digest ignores `.DS_Store` files.
"""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import stat
import sys
import tarfile
import tempfile

_spec = importlib.util.spec_from_file_location('release_support', Path(__file__).with_name('release_support.py'))
support = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(support)

SCHEMA = 'tackle-retained-runtime/1'
HELD_OUT = ('heldout',)
DIGEST_SKIP = ('heldout', '.DS_Store')
PACK_SCHEMA = 'tackle-retained-pack/1'
SHIM_NAME = re.compile(r'[A-Za-z0-9._-]*runtime-bin')


class Refusal(Exception):
    def __init__(self, code, path):
        super().__init__(code, path)
        self.code, self.path = code, path


def walk(root, skip):
    """Pre-order walk with entries sorted by name bytes; never follows a link and never enters a skipped name."""
    with os.scandir(root) as scan:
        entries = sorted(scan, key=lambda entry: os.fsencode(entry.name))
    for entry in entries:
        if entry.name in skip:
            continue
        mode = entry.stat(follow_symlinks=False).st_mode
        yield entry.path, mode
        if stat.S_ISDIR(mode):
            yield from walk(entry.path, skip)


def digest(root):
    return digest_rows(root)[0]


def digest_rows(root):
    """Return the digest of a tree and the number of entries it covers."""
    rows = []
    for path, mode in walk(root, DIGEST_SKIP):
        if stat.S_ISLNK(mode):
            kind, payload = 'symlink', os.fsencode(os.readlink(path)).hex()
        elif stat.S_ISDIR(mode):
            kind, payload = 'directory', None
        elif stat.S_ISREG(mode):
            kind, payload = 'file', file_hash(path)
        else:
            kind, payload = 'other', None
        rows.append([os.fsencode(os.path.relpath(path, root)).hex(), kind, stat.S_IMODE(mode), payload])
    return hashlib.sha256(json.dumps(rows, separators=(',', ':')).encode()).hexdigest(), len(rows)


def file_hash(path):
    hasher = hashlib.sha256()
    with open(path, 'rb') as handle:
        for block in iter(lambda: handle.read(1 << 20), b''):
            hasher.update(block)
    return hasher.hexdigest()


def workspace_root(workspace):
    """Refuse a link or a non-directory, else return the resolved path."""
    if os.path.islink(workspace) or not os.path.isdir(workspace):
        raise Refusal('workspace-not-directory', workspace)
    return os.path.realpath(workspace)


def resolve(workspace, record):
    """Refuse a link or non-directory workspace and a record inside it, then resolve both."""
    root, out = workspace_root(workspace), os.path.realpath(record)
    if out == root or Path(root) in Path(out).parents:
        raise Refusal('record-inside-workspace', record)
    return root, out


def write_record(out, value):
    os.makedirs(out, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=out, prefix='.operation-')
    with os.fdopen(handle, 'w') as stream:
        stream.write(json.dumps(value, indent=2, sort_keys=True) + '\n')
    os.replace(temporary, os.path.join(out, 'operation.json'))


def load_record(out, root):
    path = os.path.join(out, 'operation.json')
    with open(path, encoding='utf-8') as handle:
        value = json.load(handle)
    if value.get('workspace') != root:
        raise Refusal('record-mismatch', path)
    return value


def identity(name, target):
    if name.startswith('python'):
        return support.probe(target)
    return {'resolved': os.path.realpath(target), 'version': None, 'binary_sha256': None}


def plan(root, names):
    directories, kept = [], []
    for path, mode in walk(root, HELD_OUT):
        if os.path.basename(path) not in names:
            continue
        rel = os.path.relpath(path, root)
        if not stat.S_ISDIR(mode):
            raise Refusal('shim-not-directory', rel)
        with os.scandir(path) as scan:
            entries = sorted(scan, key=lambda entry: os.fsencode(entry.name))
        kinds = [entry.is_symlink() for entry in entries]
        if not any(kinds):
            kept.append(rel)
            continue
        if not all(kinds):
            raise Refusal('mixed-shim', rel)
        links, identities = [], {}
        for entry in entries:
            target = os.readlink(entry.path)
            if not os.path.isabs(target) or not os.path.isfile(target):
                raise Refusal('unexpected-target', os.path.relpath(entry.path, root))
            links.append({'name': entry.name, 'target': target, 'target_hex': os.fsencode(target).hex(),
                          'mode': stat.S_IMODE(entry.stat(follow_symlinks=False).st_mode)})
            identities[entry.name] = target
        beside = os.path.join(os.path.dirname(path), os.path.basename(path)[:-len('-bin')] + '.json')
        if os.path.lexists(beside):
            raise Refusal('identity-exists', os.path.relpath(beside, root))
        directories.append({'path': rel, 'mode': stat.S_IMODE(mode), 'links': links,
                            'runtime_json': os.path.relpath(beside, root), 'identities': identities})
    for entry in directories:
        identities = {name: identity(name, target) for name, target in entry.pop('identities').items()}
        text = json.dumps({'links': identities}, indent=2, sort_keys=True) + '\n'
        entry['runtime_json_text'] = text
        entry['runtime_json_sha256'] = hashlib.sha256(text.encode()).hexdigest()
    return directories, kept


def convert(workspace, record, names):
    for name in names:
        if not SHIM_NAME.fullmatch(name):
            raise Refusal('invalid-shim-name', name)
    root, out = resolve(workspace, record)
    if os.path.lexists(os.path.join(out, 'operation.json')):
        value = load_record(out, root)
        if value.get('state') == 'complete' and digest(root) == value.get('after_sha256'):
            print('already converted')
            return 0
        raise Refusal('record-mismatch', os.path.join(out, 'operation.json'))
    before = digest(root)
    directories, kept = plan(root, names)
    value = {'schema': SCHEMA, 'workspace': root, 'state': 'planned', 'before_sha256': before,
             'after_sha256': None, 'directories': directories, 'kept_shims': kept}
    try:
        write_record(out, value)
        for entry in directories:
            path = os.path.join(root, entry['path'])
            beside = os.path.join(root, entry['runtime_json'])
            handle = os.open(beside, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
            with os.fdopen(handle, 'w') as stream:
                stream.write(entry['runtime_json_text'])
            os.chmod(beside, 0o644)
            for item in entry['links']:
                os.unlink(os.path.join(path, item['name']))
            os.rmdir(path)
        value['state'], value['after_sha256'] = 'complete', digest(root)
        write_record(out, value)
    except OSError as error:
        print('retained_runtime:error:%s' % error, file=sys.stderr)
        return 1
    print('converted %d directories, %d links' % (len(directories), sum(len(entry['links']) for entry in directories)))
    return 0


def check_restorable(root, entry):
    beside = os.path.join(root, entry['runtime_json'])
    if os.path.lexists(beside):
        recorded = entry['runtime_json_text'].encode()
        if not stat.S_ISREG(os.lstat(beside).st_mode):
            raise Refusal('identity-changed', entry['runtime_json'])
        with open(beside, 'rb') as handle:
            if not recorded.startswith(handle.read()):
                raise Refusal('identity-changed', entry['runtime_json'])
    path = os.path.join(root, entry['path'])
    if os.path.lexists(path) and (os.path.islink(path) or not os.path.isdir(path)):
        raise Refusal('restore-conflict', entry['path'])
    for item in entry['links']:
        member = os.path.join(path, item['name'])
        if os.path.lexists(member) and not (os.path.islink(member) and os.fsencode(os.readlink(member)) == bytes.fromhex(item['target_hex'])):
            raise Refusal('restore-conflict', entry['path'] + '/' + item['name'])


def restore(workspace, record):
    root, out = resolve(workspace, record)
    if not os.path.lexists(os.path.join(out, 'operation.json')):
        raise Refusal('no-record', os.path.join(out, 'operation.json'))
    value = load_record(out, root)
    if digest(root) == value['before_sha256']:
        print('already restored')
        return 0
    for entry in value['directories']:
        check_restorable(root, entry)
    try:
        for entry in value['directories']:
            beside = os.path.join(root, entry['runtime_json'])
            path = os.path.join(root, entry['path'])
            if os.path.lexists(beside):
                os.unlink(beside)
            if not os.path.lexists(path):
                os.mkdir(path)
            for item in entry['links']:
                member = os.path.join(path, item['name'])
                if not os.path.lexists(member):
                    os.symlink(os.fsdecode(bytes.fromhex(item['target_hex'])), member)
                if hasattr(os, 'lchmod'):
                    os.lchmod(member, item['mode'])
            os.chmod(path, entry['mode'])
    except OSError as error:
        print('retained_runtime:error:%s' % error, file=sys.stderr)
        return 1
    if digest(root) != value['before_sha256']:
        print('retained_runtime:restore-mismatch', file=sys.stderr)
        return 1
    print('restored %d directories' % len(value['directories']))
    return 0


def remove_tree(path):
    """Remove a tree without following a link; each directory gains owner rwx before it is listed."""
    os.chmod(path, stat.S_IMODE(os.lstat(path).st_mode) | 0o700)
    with os.scandir(path) as scan:
        entries = list(scan)
    for entry in entries:
        if entry.is_dir(follow_symlinks=False):
            remove_tree(entry.path)
        else:
            os.unlink(entry.path)
    os.rmdir(path)


def remove_any(path):
    if os.path.islink(path) or not os.path.isdir(path):
        os.unlink(path)
    else:
        remove_tree(path)


def extract(tar_path, destination):
    """Extract a tar with the fully trusted filter where it exists, then apply every link member's mode."""
    options = {'filter': 'fully_trusted'} if hasattr(tarfile, 'fully_trusted_filter') else {}
    with tarfile.open(tar_path) as handle:
        members = handle.getmembers()
        handle.extractall(destination, **options)
    if hasattr(os, 'lchmod'):
        for member in members:
            if member.issym():
                os.lchmod(os.path.join(destination, member.name), member.mode)


def scratch():
    return tempfile.mkdtemp(prefix='retained-pack-', dir=os.path.realpath(tempfile.gettempdir()))


def load_pack_record(out, root):
    path = os.path.join(out, 'operation.json')
    try:
        with open(path, encoding='utf-8') as handle:
            value = json.load(handle)
    except ValueError:
        raise Refusal('record-mismatch', path)
    if not isinstance(value, dict) or value.get('workspace') != root or value.get('schema') != PACK_SCHEMA:
        raise Refusal('record-mismatch', path)
    return value


def staging_of(tree):
    return os.path.join(os.path.dirname(tree), '.' + os.path.basename(tree) + '.unpack')


def check_no_heldout(path, rel):
    with os.scandir(path) as scan:
        entries = sorted(scan, key=lambda entry: os.fsencode(entry.name))
    if any(entry.name in HELD_OUT for entry in entries):
        raise Refusal('heldout-inside-root', rel)
    for entry in entries:
        if entry.is_dir(follow_symlinks=False):
            check_no_heldout(entry.path, rel)


def plan_root(root, rel):
    parts = rel.split('/')
    if rel.startswith('/') or any(part in ('', '.', '..') or part in HELD_OUT for part in parts):
        raise Refusal('invalid-root', rel)
    tree = os.path.join(root, rel)
    if os.path.islink(tree) or not os.path.isdir(tree) or os.path.realpath(tree) != tree:
        raise Refusal('root-not-directory', rel)
    if os.path.lexists(tree + '.tar') or os.path.lexists(staging_of(tree)):
        raise Refusal('pack-target-exists', rel)
    check_no_heldout(tree, rel)
    tree_sha256, entries = digest_rows(tree)
    return {'path': rel, 'tar': rel + '.tar', 'tar_sha256': None, 'tree_sha256': tree_sha256, 'entries': entries}


def write_tar(tree, tar_path):
    handle = os.open(tar_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    with os.fdopen(handle, 'wb') as stream:
        with tarfile.open(fileobj=stream, mode='w', format=tarfile.GNU_FORMAT) as archive:
            archive.add(tree, arcname=os.path.basename(tree), recursive=True)
        stream.flush()
        os.fsync(stream.fileno())
    os.chmod(tar_path, 0o644)


def verified(tar_path, row):
    """Extract the tar into a scratch directory and compare the tree digest with the recorded one."""
    stage = scratch()
    try:
        extract(tar_path, stage)
        return digest_rows(os.path.join(stage, os.path.basename(row['path']))) == (row['tree_sha256'], row['entries'])
    except (tarfile.TarError, FileNotFoundError):
        return False
    finally:
        remove_tree(stage)


def pack(workspace, record, roots):
    root, out = resolve(workspace, record)
    path = os.path.join(out, 'operation.json')
    if os.path.lexists(path):
        value = load_pack_record(out, root)
        if value.get('state') == 'complete' and digest(root) == value.get('after_sha256'):
            print('already packed')
            return 0
        raise Refusal('record-mismatch', path)
    parts = [rel.split('/') for rel in roots]
    for index, first in enumerate(parts):
        for second, rel in zip(parts[index + 1:], roots[index + 1:]):
            size = min(len(first), len(second))
            if first[:size] == second[:size]:
                raise Refusal('nested-roots', rel)
    before = digest(root)
    rows = [plan_root(root, rel) for rel in roots]
    value = {'schema': PACK_SCHEMA, 'workspace': root, 'state': 'planned', 'before_sha256': before,
             'after_sha256': None, 'roots': rows}
    try:
        write_record(out, value)
        for row in rows:
            tree, tar_path = os.path.join(root, row['path']), os.path.join(root, row['tar'])
            write_tar(tree, tar_path)
            if not verified(tar_path, row):
                print('retained_runtime:pack-verify-mismatch:%s' % row['path'], file=sys.stderr)
                return 1
            row['tar_sha256'] = file_hash(tar_path)
            write_record(out, value)
            remove_tree(tree)
        value['state'], value['after_sha256'] = 'complete', digest(root)
        write_record(out, value)
    except OSError as error:
        print('retained_runtime:error:%s' % error, file=sys.stderr)
        return 1
    print('packed %d roots, %d entries' % (len(rows), sum(row['entries'] for row in rows)))
    return 0


def decide(root, row, state):
    """Choose the unpack action for one root, or refuse."""
    tree, tar_path = os.path.join(root, row['path']), os.path.join(root, row['tar'])
    tree_exists, tar_exists = os.path.lexists(tree), os.path.lexists(tar_path)
    tree_matches = False
    if tree_exists and not os.path.islink(tree) and os.path.isdir(tree):
        tree_matches = digest(tree) == row['tree_sha256']
    tar_sha = file_hash(tar_path) if tar_exists and stat.S_ISREG(os.lstat(tar_path).st_mode) else None
    recorded = row['tar_sha256']
    is_recorded = recorded is not None and tar_sha == recorded
    is_partial = recorded is None and state == 'planned' and tar_sha is not None
    if tree_matches and (not tar_exists or is_recorded or is_partial):
        return 'drop'
    if is_recorded and not tree_matches:
        return 'replace' if tree_exists else 'extract'
    raise Refusal('identity-changed' if tar_exists else 'restore-conflict', row['tar'] if tar_exists else row['path'])


def unpack(workspace, record):
    root, out = resolve(workspace, record)
    path = os.path.join(out, 'operation.json')
    if not os.path.lexists(path):
        raise Refusal('no-record', path)
    value = load_pack_record(out, root)
    if digest(root) == value['before_sha256']:
        print('already unpacked')
        return 0
    plans = [(row, decide(root, row, value['state'])) for row in reversed(value['roots'])]
    try:
        for row, action in plans:
            tree, tar_path = os.path.join(root, row['path']), os.path.join(root, row['tar'])
            staging = staging_of(tree)
            if os.path.lexists(staging):
                remove_any(staging)
            if action != 'drop':
                os.mkdir(staging)
                extract(tar_path, staging)
                staged = os.path.join(staging, os.path.basename(tree))
                if digest(staged) != row['tree_sha256']:
                    remove_tree(staging)
                    print('retained_runtime:unpack-verify-mismatch:%s' % row['path'], file=sys.stderr)
                    return 1
                if action == 'replace':
                    remove_any(tree)
                os.rename(staged, tree)
                remove_tree(staging)
            if os.path.lexists(tar_path):
                os.unlink(tar_path)
    except OSError as error:
        print('retained_runtime:error:%s' % error, file=sys.stderr)
        return 1
    if digest(root) != value['before_sha256']:
        print('retained_runtime:restore-mismatch', file=sys.stderr)
        return 1
    print('unpacked %d roots' % len(plans))
    return 0


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('command', choices=('convert', 'restore', 'digest', 'pack', 'unpack'))
    parser.add_argument('--workspace', required=True)
    parser.add_argument('--record')
    parser.add_argument('--root', action='append', dest='roots')
    parser.add_argument('--shim-name', action='append', dest='shim_names')
    args = parser.parse_args(argv)
    try:
        if args.command == 'digest':
            print(digest(workspace_root(args.workspace)))
            return 0
        if not args.record:
            parser.error('--record is required')
        if args.command == 'pack':
            if not args.roots:
                parser.error('--root is required')
            return pack(args.workspace, args.record, args.roots)
        if args.command == 'unpack':
            return unpack(args.workspace, args.record)
        if args.command == 'convert':
            return convert(args.workspace, args.record, args.shim_names or ['runtime-bin'])
        return restore(args.workspace, args.record)
    except Refusal as refusal:
        print('retained_runtime:refused:%s:%s' % (refusal.code, refusal.path), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
