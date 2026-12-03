"""Turn retained `runtime-bin` link directories into `runtime.json` identity data, recorded and restorable.

`convert` writes an operation record first, then replaces each directory of absolute links with the identity file
the release phases write. `restore` rebuilds the links from the record. `digest` prints the workspace digest.
Entries named `heldout` are never listed, opened or changed, and the digest ignores `.DS_Store` files.
"""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import stat
import sys
import tempfile

_spec = importlib.util.spec_from_file_location('release_support', Path(__file__).with_name('release_support.py'))
support = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(support)

SCHEMA = 'tackle-retained-runtime/1'
HELD_OUT = ('heldout',)
DIGEST_SKIP = ('heldout', '.DS_Store')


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
    return hashlib.sha256(json.dumps(rows, separators=(',', ':')).encode()).hexdigest()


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


def plan(root):
    directories, kept = [], []
    for path, mode in walk(root, HELD_OUT):
        if os.path.basename(path) != 'runtime-bin':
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
        beside = os.path.join(os.path.dirname(path), 'runtime.json')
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


def convert(workspace, record):
    root, out = resolve(workspace, record)
    if os.path.lexists(os.path.join(out, 'operation.json')):
        value = load_record(out, root)
        if value.get('state') == 'complete' and digest(root) == value.get('after_sha256'):
            print('already converted')
            return 0
        raise Refusal('record-mismatch', os.path.join(out, 'operation.json'))
    before = digest(root)
    directories, kept = plan(root)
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


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('command', choices=('convert', 'restore', 'digest'))
    parser.add_argument('--workspace', required=True)
    parser.add_argument('--record')
    args = parser.parse_args(argv)
    try:
        if args.command == 'digest':
            print(digest(workspace_root(args.workspace)))
            return 0
        if not args.record:
            parser.error('--record is required')
        return (convert if args.command == 'convert' else restore)(args.workspace, args.record)
    except Refusal as refusal:
        print('retained_runtime:refused:%s:%s' % (refusal.code, refusal.path), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
