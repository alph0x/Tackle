"""Record, remove and measure the scratch a plan creates, and compress an archived plan's records reversibly.

Usage, every path absolute:

    python3 -I <skill>/scripts/footprint.py record --workspace W --path P --task T --role R
            --lifetime role|task|plan --keep none|evidence|regenerable [--regenerate COMMAND]
    python3 -I <skill>/scripts/footprint.py capture --workspace W --path P --file F --to RELATIVE
    python3 -I <skill>/scripts/footprint.py remove --workspace W --path P --task T
    python3 -I <skill>/scripts/footprint.py close --workspace W --task T [--role R] --scope role|task|plan
    python3 -I <skill>/scripts/footprint.py check --workspace W --task T [--role R] --scope role|task
    python3 -I <skill>/scripts/footprint.py space --path P --floor-bytes N
    python3 -I <skill>/scripts/footprint.py footprint --workspace W
    python3 -I <skill>/scripts/footprint.py compress --repo R --id ID
    python3 -I <skill>/scripts/footprint.py expand --repo R --id ID

The scratch record is one JSON file per recorded path in <workspace>/scratch-record/, which ignores itself.
A path is removed only when the record holds it and its device and inode, recorded once it exists, still match; a
folder is first renamed in place and checked again. Evidence the workspace cites from it must be captured into
the workspace first, unless the record names a command that regenerates it. Removal never follows a link,
never crosses into another filesystem and never reads or enters a reserved tree (a `heldout` entry, or an
`h*` entry under `variants`); a reserved tree stays in place and is counted as residue, never named.
compress packs the verification-records tree of an archived workspace, outside reserved trees, into
verification-records.tar.xz, and removes the originals only after an extracted copy equals the catalog
inventory; expand restores them and checks the same equality before it removes the archive.

Each command prints one JSON value. Exit 0: done; 1: check found scratch left behind; 2: usage error;
3: free space below the floor; 4: refused; 5: the path is recorded for another owner.
"""
import argparse
import contextlib
import errno
import hashlib
import json
import os
import re
import shutil
import stat
import sys
import tarfile
import tempfile
import time

SCHEMA = 'tackle-scratch/1'
NOTE_SCHEMA = 'tackle-compressed-records/1'
STORE = 'scratch-record'
RECORDS = 'verification-records'
ARCHIVE = RECORDS + '.tar.xz'
PARTIAL = '.' + ARCHIVE + '.partial'
NOTE = RECORDS + '.COMPRESSED.json'
LIFETIMES = ('role', 'task', 'plan')
SCOPES = {'role': ('role',), 'task': ('role', 'task'), 'plan': LIFETIMES}
KEEPS = ('none', 'evidence', 'regenerable')
DONE = ('removed', 'residue')
TASK = re.compile(r'[A-Za-z][A-Za-z0-9]*-[0-9]+')
ROLE = re.compile(r'[a-z][a-z-]{0,31}')
PATH_RUN = re.compile(rb'[A-Za-z0-9._/+-]*')
NOFOLLOW = getattr(os, 'O_NOFOLLOW', 0)
NONBLOCK = getattr(os, 'O_NONBLOCK', 0)
ALIAS_ROOT = '/'
CHUNK = 1 << 20
SHOWN = 5
# What to do after compress or expand refuses. Each step loses nothing.
NEXT = {
    'already-compressed': 'nothing to do; expand brings the records back',
    'archive-changed': 'restore the archive file from a backup, then expand',
    'archive-cleanup-required': 'the records are whole; move the archive file away, then compress',
    'archive-required': 'restore the archive file from a backup, then expand',
    'archive-incomplete': 'restore the archive file from a backup, then expand',
    'archive-io-error': 'free space or fix the disk error, then run the same command',
    'archive-link': 'move the link away, then run the same command',
    'archive-member-unexpected': 'restore the archive file from a backup, then expand',
    'catalog-unreadable': 'recover the archive catalog, then run the same command',
    'not-archived': 'archive the workspace first',
    'not-compressed': 'nothing to do; the records are not compressed',
    'note-required': 'keep the archive, it may be the only copy; restore its note from a backup, then expand',
    'nothing-to-compress': 'nothing to do; the workspace has no verification records',
    'partial-exists': 'if no other compression is running, move the partial file away, then compress',
    'pending-transaction': 'recover the pending archive operation, then run the same command',
    'permission-denied': 'let your user write in the archive folder and read its files, then run the same command',
    'records-not-writable': 'run the same command as the user who owns every folder of the plan',
    'records-restored': 'the records are back; move the note away',
    'restore-conflict': 'move the files named in changed elsewhere, then expand',
    'restore-mismatch': 'keep the archive and compare the records with it',
    'restore-required': 'run expand; the verified archive holds every record',
    'round-trip-mismatch': 'keep the records as they are and report the defect',
    'stale-archive': 'move the files named in changed elsewhere, put back from a backup the ones the archive had, then compress',
    'stale-note': 'keep the archive; its note belongs to another archive, so restore the right one from a backup, then expand',
    'unsupported-file': 'move the special file away, then run the same command',
}


class Usage(Exception):
    pass


class InvalidRecord(Exception):
    pass


class Refused(Exception):
    def __init__(self, code, **detail):
        super().__init__(code)
        self.value = dict(refused=code, **detail)


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Usage(message)


def now():
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())


def reserved(parts):
    """True when a path, given as its components, lies in a reserved tree."""
    return any(part == 'heldout' or (part.startswith('h') and index > 0 and parts[index - 1] == 'variants')
               for index, part in enumerate(parts))


def mask(path):
    """The path, or a placeholder when it lies in a reserved tree; no output names a reserved path."""
    return '<reserved>' if reserved(path.split('/')) else path


def absolute(value, label):
    if not value or not os.path.isabs(value) or os.path.normpath(value) != value or '\0' in value:
        raise Usage('%s must be an absolute normalized path: %r' % (label, mask(value) if value else value))
    return value


def physical(path, label):
    """The path itself when no existing component of it is a link; otherwise a refusal."""
    if os.path.realpath(path) != path:
        raise Refused('linked-path', path=path, what=label)
    return path


def inside(path, root):
    return path == root or path.startswith(root.rstrip('/') + '/')


def store(workspace):
    return os.path.join(workspace, STORE)


def entry_file(workspace, path):
    return os.path.join(store(workspace), hashlib.sha256(path.encode()).hexdigest()[:16] + '.json')


def write_json(path, value):
    handle, temporary = tempfile.mkstemp(prefix='.tmp-', dir=os.path.dirname(path))
    try:
        with os.fdopen(handle, 'w', encoding='utf-8') as stream:
            json.dump(value, stream, sort_keys=True, indent=1)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.lexists(temporary):
            os.unlink(temporary)


def open_store(workspace):
    directory = store(workspace)
    if os.path.islink(directory):
        raise Refused('linked-path', path=directory, what='scratch record')
    os.makedirs(directory, exist_ok=True)
    ignore = os.path.join(directory, '.gitignore')
    try:
        with open(ignore, encoding='utf-8') as stream:
            current = stream.read()
    except OSError:
        current = None
    if current != '*\n':
        write_json_text(ignore, '*\n')


def write_json_text(path, text):
    handle, temporary = tempfile.mkstemp(prefix='.tmp-', dir=os.path.dirname(path))
    with os.fdopen(handle, 'w', encoding='utf-8') as stream:
        stream.write(text)
    os.replace(temporary, path)


def entries(workspace):
    """Every entry of the record, sorted by path; an unreadable entry raises InvalidRecord naming its file."""
    directory = store(workspace)
    if os.path.islink(directory):
        raise InvalidRecord(STORE)
    if not os.path.isdir(directory):
        return []
    found = []
    for name in sorted(os.listdir(directory)):
        if not name.endswith('.json') or name.startswith('.'):
            continue
        try:
            with open(os.path.join(directory, name), encoding='utf-8') as stream:
                entry = json.load(stream)
        except (OSError, ValueError):
            raise InvalidRecord(name)
        if not isinstance(entry, dict) or entry.get('schema') != SCHEMA or not isinstance(entry.get('path'), str):
            raise InvalidRecord(name)
        found.append(entry)
    return sorted(found, key=lambda entry: entry['path'])


def in_scope(entry, task, role, scope):
    return (entry['lifetime'] in SCOPES[scope] and (scope == 'plan' or entry['task'] == task)
            and (scope != 'role' or entry['role'] == role))


def left_behind(workspace, task, role, scope):
    """Entries in scope that are neither removed nor residue while their path is still on disk."""
    return [entry for entry in entries(workspace) if in_scope(entry, task, role, scope)
            and entry['state'] not in DONE and os.path.lexists(entry['path'])]


def aliases(path):
    """The path and its spellings through a link at the top of ALIAS_ROOT, such as /var for /private/var."""
    spellings = [path]
    for name in sorted(os.listdir(ALIAS_ROOT)):
        link = os.path.join(ALIAS_ROOT, name)
        if os.path.islink(link):
            target = os.path.realpath(link)
            if inside(path, target):
                spellings.append(link + path[len(target):])
    return spellings


def text_files(workspace):
    """Regular files of the workspace outside the record and reserved trees; links are never followed."""
    for directory, dirs, files in os.walk(workspace):
        parts = [] if directory == workspace else os.path.relpath(directory, workspace).split(os.sep)
        dirs[:] = sorted(d for d in dirs if not reserved(os.path.join(directory, d).split('/'))
                         and not (not parts and d == STORE)
                         and not os.path.islink(os.path.join(directory, d)))
        for name in sorted(files):
            path = os.path.join(directory, name)
            if not reserved(path.split('/')) and not os.path.islink(path):
                yield path


def citations(workspace, paths):
    """{recorded path: [(workspace-relative file, cited path)]} for every mention of a path in the workspace.

    A mention is a spelling of the path whose following run of path characters, without trailing `.` and `/`,
    is empty (the path itself) or starts with `/` (a cited file inside it); `-l3` or `.bak` names another path."""
    needles = [(path, spelling.encode()) for path in paths for spelling in aliases(path)]
    found = {path: [] for path in paths}
    keep = max((len(needle) for _, needle in needles), default=0) + 4096
    for file in text_files(workspace):
        relative = os.path.relpath(file, workspace)
        try:
            with open(file, 'rb') as stream:
                data = b''
                while True:
                    chunk = stream.read(CHUNK)
                    data += chunk
                    limit = len(data) - keep if chunk else len(data)
                    for path, needle in needles:
                        start = data.find(needle)
                        while 0 <= start < limit:
                            end = start + len(needle)
                            rest = PATH_RUN.match(data, end).group(0).rstrip(b'./')
                            if not rest or rest.startswith(b'/'):
                                cited = path + rest.decode()
                                if (relative, cited) not in found[path]:
                                    found[path].append((relative, cited))
                            start = data.find(needle, start + 1)
                    if not chunk:
                        break
                    data = data[max(limit, 0):]
        except OSError:
            continue
    return found


class NotRegular(OSError):
    pass


def open_regular(path):
    """The file opened for reading without following a link or waiting on a pipe; anything but a regular file raises."""
    fd = os.open(path, os.O_RDONLY | NOFOLLOW | NONBLOCK)
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        raise NotRegular('not a regular file: %s' % path)
    return os.fdopen(fd, 'rb')


def sha256_file(path):
    digest = hashlib.sha256()
    with open_regular(path) as stream:
        for block in iter(lambda: stream.read(CHUNK), b''):
            digest.update(block)
    return digest.hexdigest()


def evidence_problem(workspace, entry, cited):
    """None when the entry may go; otherwise the refusal its evidence calls for."""
    if entry['keep'] == 'regenerable':
        return None
    captures = entry['captures']
    for capture in captures:
        try:
            intact = sha256_file(os.path.join(workspace, capture['to'])) == capture['sha256']
        except OSError:
            intact = False
        if not intact:
            return Refused('evidence-changed', path=entry['path'], copy=capture['to'])
    captured = {capture['from'] for capture in captures}
    unpinned = [(file, path) for file, path in cited if not in_reserved(entry['path'], path)
                and path not in captured and not (path == entry['path'] and captures)]
    if unpinned:
        return Refused('unpinned-evidence', path=entry['path'],
                       cited_by=sorted({file for file, _ in unpinned})[:SHOWN],
                       cited=sorted({path for _, path in unpinned})[:SHOWN],
                       **counted(reserved_count(entry['path'], cited)))
    return None


def in_reserved(root, path):
    """True when a cited path inside the entry lies in a reserved tree; such a citation is counted, never named."""
    return path != root and reserved(path.split('/'))


def counted(number):
    return {'reserved_cited': number} if number else {}


def reserved_count(root, cited):
    return len({path for _, path in cited if in_reserved(root, path)})


def delete(path, logical=None):
    """Remove a path without following links, entering reserved trees or crossing filesystems.

    Returns (bytes removed, reserved or foreign entries left in place)."""
    info = os.lstat(path)
    if not stat.S_ISDIR(info.st_mode):
        os.unlink(path)
        return info.st_size, 0
    removed, residue = 0, 0
    pending = [(path, [], False)]
    while pending:
        directory, parts, visited = pending.pop()
        if visited:
            try:
                os.rmdir(directory)
            except OSError:
                pass
            continue
        pending.append((directory, parts, True))
        with os.scandir(directory) as listing:
            children = sorted(listing, key=lambda child: child.name)
        for child in children:
            names = parts + [child.name]
            if reserved((logical or path).split('/') + names):
                residue += 1
                continue
            child_info = child.stat(follow_symlinks=False)
            if not stat.S_ISDIR(child_info.st_mode):
                os.unlink(child.path)
                removed += child_info.st_size
            elif child_info.st_dev != info.st_dev:
                residue += 1
            else:
                pending.append((child.path, names, False))
    return removed, residue


def measure(path):
    """Bytes of a path on disk, without following links, entering reserved trees or crossing filesystems."""
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        return 0
    if not stat.S_ISDIR(info.st_mode):
        return info.st_size
    total = 0
    pending = [(path, [])]
    while pending:
        directory, parts = pending.pop()
        with os.scandir(directory) as listing:
            for child in listing:
                names = parts + [child.name]
                if reserved(path.split('/') + names):
                    continue
                child_info = child.stat(follow_symlinks=False)
                if not stat.S_ISDIR(child_info.st_mode):
                    total += child_info.st_size
                elif child_info.st_dev == info.st_dev:
                    pending.append((child.path, names))
    return total


def identity(path):
    """'<st_dev>:<st_ino>' of the path itself (never through a link), or None when it does not exist."""
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        return None
    return '%d:%d' % (info.st_dev, info.st_ino)


def remove_entry(workspace, entry, cited):
    problem = evidence_problem(workspace, entry, cited)
    if problem is not None:
        return problem.value, False
    reserved_cited = reserved_count(entry['path'], cited)
    path, recorded = entry['path'], entry.get('identity')
    current = identity(path)
    if recorded and current and current != recorded:
        return dict(refused='identity-changed', path=path), False
    removed, residue, left = 0, 0, None
    if current:
        target = path
        if stat.S_ISDIR(os.lstat(path).st_mode):
            target = '%s.unlink.%d' % (path, os.getpid())
            os.rename(path, target)
            if identity(target) != current:
                return dict(refused='identity-changed', path=path), False
        removed, residue = delete(target, path)
        left = target if residue else None
    state = 'residue' if residue else 'removed'
    entry.update(state=state, removed_at=now(), removed_bytes=entry['removed_bytes'] + removed, residue=residue,
                 residue_path=left, reserved_cited=reserved_cited, residue_blocked=reserved_cited > 0)
    write_json(entry_file(workspace, path), entry)
    return dict(path=path, state=state, removed_bytes=removed, residue=residue, **counted(reserved_cited)), True


def owned(workspace, path):
    file = entry_file(workspace, path)
    if os.path.islink(store(workspace)) or not os.path.isfile(file):
        return None
    try:
        with open(file, encoding='utf-8') as stream:
            entry = json.load(stream)
    except (OSError, ValueError):
        raise InvalidRecord(os.path.basename(file))
    if not isinstance(entry, dict) or entry.get('schema') != SCHEMA or entry.get('path') != path:
        raise InvalidRecord(os.path.basename(file))
    return entry


def workspace_of(args):
    return physical(absolute(args.workspace, '--workspace'), 'workspace')


def cmd_record(args):
    workspace = workspace_of(args)
    path = physical(absolute(args.path, '--path'), 'path')
    if not TASK.fullmatch(args.task) or not ROLE.fullmatch(args.role):
        raise Usage('--task must be a task id and --role a lowercase role name')
    if args.keep == 'regenerable' and not (args.regenerate or '').strip():
        raise Usage('--keep regenerable needs --regenerate COMMAND')
    if reserved(path.split('/')):
        raise Refused('reserved-path', path='<reserved>')
    if inside(workspace, path) or inside(path, workspace):
        raise Refused('protected-path', path=path)
    open_store(workspace)
    existing = owned(workspace, path)
    wanted = dict(task=args.task, role=args.role, lifetime=args.lifetime, keep=args.keep,
                  regenerate=args.regenerate if args.keep == 'regenerable' else None)
    if existing and existing['state'] not in DONE:
        if all(existing[key] == value for key, value in wanted.items()):
            if existing.get('identity') is None and identity(path):
                existing['identity'] = identity(path)
                write_json(entry_file(workspace, path), existing)
            return 0, existing
        return 5, dict(refused='recorded-for-another-owner', path=path, task=existing['task'], role=existing['role'])
    entry = dict(schema=SCHEMA, path=path, recorded_at=now(), state='recorded', captures=[], removed_at=None,
                 removed_bytes=0, residue=0, identity=identity(path), **wanted)
    write_json(entry_file(workspace, path), entry)
    return 0, entry


def cmd_capture(args):
    workspace = workspace_of(args)
    path = absolute(args.path, '--path')
    file = physical(absolute(args.file, '--file'), 'file')
    relative = args.to
    parts = relative.split('/')
    if os.path.isabs(relative) or any(part in ('', '.', '..') for part in parts) or parts[0] == STORE:
        raise Usage('--to must be a workspace-relative path outside %s/' % STORE)
    entry = owned(workspace, path)
    if entry is None or entry['state'] in DONE:
        raise Refused('unrecorded', path=mask(path))
    if not inside(file, path) or file == path or reserved(file.split('/')):
        raise Refused('outside-the-entry', file=mask(file))
    target = os.path.join(workspace, relative)
    if os.path.realpath(os.path.dirname(target)) != os.path.dirname(target):
        raise Refused('linked-path', path=os.path.dirname(target), what='capture folder')
    try:
        source = open_regular(file)
    except NotRegular:
        raise Refused('not-a-regular-file', file=file)
    with source:
        os.makedirs(os.path.dirname(target), exist_ok=True)
        try:
            writer = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | NOFOLLOW, 0o644)
        except FileExistsError:
            raise Refused('copy-exists', to=relative)
        digest = hashlib.sha256()
        with os.fdopen(writer, 'wb') as copy:
            for block in iter(lambda: source.read(CHUNK), b''):
                digest.update(block)
                copy.write(block)
            copy.flush()
            os.fsync(copy.fileno())
    capture = {'from': file, 'to': relative, 'sha256': digest.hexdigest()}
    entry['captures'].append(capture)
    if entry['keep'] == 'none':
        entry['keep'] = 'evidence'
    write_json(entry_file(workspace, path), entry)
    return 0, capture


def cmd_remove(args):
    workspace = workspace_of(args)
    path = absolute(args.path, '--path')
    entry = owned(workspace, path)
    if entry is None or (entry['state'] == 'removed' and os.path.lexists(path)):
        raise Refused('unrecorded', path=mask(path))
    if entry['task'] != args.task:
        raise Refused('not-the-owner', path=path, task=entry['task'])
    result, done = remove_entry(workspace, entry, citations(workspace, [path])[path])
    return (0 if done else 4), result


def scoped(args):
    if args.scope == 'role' and not args.role:
        raise Usage('--scope role needs --role')
    return workspace_of(args)


def cmd_close(args):
    workspace = scoped(args)
    selected = [entry for entry in entries(workspace) if in_scope(entry, args.task, args.role, args.scope)
                and entry['state'] not in DONE]
    cited = citations(workspace, [entry['path'] for entry in selected])
    results, refused = [], False
    for entry in selected:
        result, done = remove_entry(workspace, entry, cited[entry['path']])
        results.append(result)
        refused = refused or not done
    return (4 if refused else 0), results


def cmd_check(args):
    workspace = scoped(args)
    left = [dict(path=e['path'], task=e['task'], role=e['role'], lifetime=e['lifetime'])
            for e in left_behind(workspace, args.task, args.role, args.scope)]
    blocked = sum(1 for e in entries(workspace) if in_scope(e, args.task, args.role, args.scope)
                  and e.get('residue_blocked'))
    return (1 if left else 0), dict(left_behind=left, **({'residue_blocked': blocked} if blocked else {}))


def cmd_space(args):
    path = absolute(args.path, '--path')
    if args.floor_bytes <= 0:
        raise Usage('--floor-bytes must be positive')
    free = shutil.disk_usage(path).free
    below = free < args.floor_bytes
    return (3 if below else 0), dict(path=path, free_bytes=free, floor_bytes=args.floor_bytes, below=below)


def cmd_footprint(args):
    workspace = workspace_of(args)
    keys = ('entries', 'on_disk_bytes', 'removed_bytes', 'residue', 'residue_blocked')
    tasks = {}
    for entry in entries(workspace):
        row = tasks.setdefault(entry['task'], dict.fromkeys(keys, 0))
        row['entries'] += 1
        row['removed_bytes'] += entry['removed_bytes']
        row['residue'] += entry['residue']
        row['residue_blocked'] += bool(entry.get('residue_blocked'))
        if entry['state'] not in DONE:
            row['on_disk_bytes'] += measure(entry['path'])
    total = {key: sum(row[key] for row in tasks.values()) for key in keys}
    return 0, dict(tasks=dict(sorted(tasks.items())), total=total)


def archived(repo, id):
    """(workspace directory, catalog revision, inventory rows of its records outside reserved trees).

    The catalog is read through the archive script beside this one, which needs POSIX locking."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import workspace_archive
    try:
        root = workspace_archive._real_root(absolute(repo, '--repo'))
        pending = workspace_archive._pending(root)
        catalog, _, _ = workspace_archive._read_catalog(root, required=True)
    except ValueError as error:
        raise Refused('catalog-unreadable', reason=str(error))
    if pending:
        raise Refused('pending-transaction', id=id)
    entry = catalog['entries'].get(id)
    if entry is None or entry['state'] != 'archived':
        raise Refused('not-archived', id=id)
    workspace = os.path.join(str(root), entry['archive'])
    if os.path.islink(workspace) or not os.path.isdir(workspace):
        raise Refused('not-archived', id=id)
    rows = {name: row for name, row in entry['inventory'].items()
            if name.split('/')[0] == RECORDS and not reserved((workspace + '/' + name).split('/'))}
    if rows.get(RECORDS, {}).get('kind') != 'directory':
        raise Refused('nothing-to-compress', id=id)
    return workspace, entry['revision'], rows, entry['inventory']['.']['mode']


def tree_rows(base):
    """Inventory rows, in the catalog's form, of base/verification-records outside reserved trees."""
    rows = {}
    pending = [RECORDS] if os.path.lexists(os.path.join(base, RECORDS)) else []
    while pending:
        name = pending.pop()
        path = os.path.join(base, name)
        info = os.lstat(path)
        mode = stat.S_IMODE(info.st_mode)
        if stat.S_ISLNK(info.st_mode):
            rows[name] = dict(kind='symlink', mode=mode, sha256=None, link=os.readlink(path))
        elif stat.S_ISDIR(info.st_mode):
            rows[name] = dict(kind='directory', mode=mode, sha256=None, link=None)
            pending.extend(name + '/' + child for child in sorted(os.listdir(path))
                           if not reserved((base + '/' + name + '/' + child).split('/')))
        elif stat.S_ISREG(info.st_mode):
            rows[name] = dict(kind='file', mode=mode, sha256=sha256_file(path), link=None)
        else:
            raise Refused('unsupported-file', name=name)
    return rows


def pack(workspace, rows, target):
    with open(target, 'xb') as raw:
        with tarfile.open(fileobj=raw, mode='w:xz', preset=6) as archive:
            for name in sorted(rows):
                row = rows[name]
                member = tarfile.TarInfo(name)
                member.mode, member.mtime = row['mode'], 0
                if row['kind'] == 'directory':
                    member.type = tarfile.DIRTYPE
                    archive.addfile(member)
                elif row['kind'] == 'symlink':
                    member.type, member.linkname = tarfile.SYMTYPE, row['link']
                    archive.addfile(member)
                else:
                    fd = os.open(os.path.join(workspace, name), os.O_RDONLY | NOFOLLOW)
                    with os.fdopen(fd, 'rb') as stream:
                        member.size = os.fstat(stream.fileno()).st_size
                        archive.addfile(member, stream)
        raw.flush()
        os.fsync(raw.fileno())


def unpack(archive_path, rows, destination):
    """Extract only members that are rows of the inventory, by kind; any other member refuses."""
    seen = set()
    with open_regular(archive_path) as stream, tarfile.open(fileobj=stream, mode='r:xz') as archive:
        for member in archive:
            row = rows.get(member.name)
            if row is None or member.name in seen or not {'directory': member.isdir(), 'file': member.isfile(),
                                                          'symlink': member.issym()}[row['kind']]:
                raise Refused('archive-member-unexpected', member='<reserved>' if reserved(member.name.split('/')) else member.name)
            seen.add(member.name)
            path = os.path.join(destination, member.name)
            if row['kind'] == 'directory':
                os.mkdir(path, 0o700)
            elif row['kind'] == 'symlink':
                os.symlink(member.linkname, path)
            else:
                fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | NOFOLLOW, 0o600)
                with os.fdopen(fd, 'wb') as out:
                    shutil.copyfileobj(archive.extractfile(member), out, CHUNK)
    if seen != set(rows):
        raise Refused('archive-incomplete')
    apply_modes(destination, rows)


def apply_modes(base, rows):
    for name in sorted(rows, key=lambda n: (-n.count('/'), n)):
        path = os.path.join(base, name)
        if stat.S_IMODE(os.lstat(path).st_mode) == rows[name]['mode']:
            continue
        if rows[name]['kind'] != 'symlink':
            os.chmod(path, rows[name]['mode'])
        elif hasattr(os, 'lchmod'):
            os.lchmod(path, rows[name]['mode'])


def can_open(path):
    """Whether this user can change the mode of the folder and, with an open mode, write in it."""
    info = os.lstat(path)
    return os.geteuid() in (0, info.st_uid) and (os.access(path, os.W_OK | os.X_OK) or info.st_mode & 0o300 != 0o300)


@contextlib.contextmanager
def writable(path, mode):
    """The folder open to its owner for a while; then its archived mode returns, also after a failure or an earlier cut."""
    current = stat.S_IMODE(os.lstat(path).st_mode)
    if current & stat.S_IRWXU != stat.S_IRWXU:
        os.chmod(path, current | stat.S_IRWXU)
    try:
        yield
    finally:
        if stat.S_IMODE(os.lstat(path).st_mode) != mode:
            os.chmod(path, mode)


def half_done(workspace, rows, archive_path, note_path, id):
    """Refuse when only the archive or only its note exists, with what that means for the records."""
    archive, note = os.path.lexists(archive_path), os.path.lexists(note_path)
    if archive != note:
        whole = tree_rows(workspace) == rows
        raise Refused(('archive-cleanup-required' if archive else 'records-restored') if whole else
                      'note-required' if archive else 'archive-required', id=id)


def open_folders(base, names):
    """Let the owner write in the folders that are read-only; their recorded modes return with the records."""
    for name in sorted(names):
        path = os.path.join(base, name)
        mode = stat.S_IMODE(os.lstat(path).st_mode)
        if mode & stat.S_IRWXU != stat.S_IRWXU:
            os.chmod(path, mode | stat.S_IRWXU)


def remove_scratch(path):
    stack = [path]
    while stack:
        directory = stack.pop()
        with os.scandir(directory) as entries:
            for entry in entries:
                if entry.is_dir(follow_symlinks=False):
                    os.chmod(entry.path, 0o700)
                    stack.append(entry.path)
    shutil.rmtree(path)


def check_archive_paths(note_path, archive_path, record_id):
    for path in (note_path, archive_path):
        try:
            mode = os.lstat(path).st_mode
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(mode):
            raise Refused('archive-link', id=record_id)
        if not stat.S_ISREG(mode):
            raise Refused('unsupported-file', name=os.path.basename(path))


def extracted(workspace, archive_path, rows):
    """A fresh folder beside the workspace holding the archive's extraction, and whether it equals the rows."""
    scratch = tempfile.mkdtemp(prefix='.footprint-', dir=os.path.dirname(workspace))
    try:
        unpack(archive_path, rows, scratch)
        return scratch, tree_rows(scratch) == rows
    except BaseException:
        remove_scratch(scratch)
        raise


def in_plan(change):
    """The command that changes an archived plan whose own folder may be read-only."""
    def command(args):
        workspace, revision, rows, mode = archived(args.repo, args.id)
        if not can_open(workspace):
            raise Refused('records-not-writable', id=args.id)
        with writable(workspace, mode):
            return change(args, workspace, revision, rows)
    return command


@in_plan
def cmd_compress(args, workspace, revision, rows):
    archive_path, note_path, partial = (os.path.join(workspace, name) for name in (ARCHIVE, NOTE, PARTIAL))
    check_archive_paths(note_path, archive_path, args.id)
    half_done(workspace, rows, archive_path, note_path, args.id)
    if os.path.lexists(archive_path):
        raise Refused('already-compressed', id=args.id)
    if os.path.lexists(partial):
        raise Refused('partial-exists', id=args.id)
    present = tree_rows(workspace)
    if present != rows:
        changed = sorted(name for name in set(present) | set(rows) if present.get(name) != rows.get(name))
        raise Refused('stale-archive', id=args.id, changed=changed)
    folders = [name for name, row in rows.items() if row['kind'] == 'directory']
    if not all(can_open(os.path.join(workspace, name)) for name in folders):
        raise Refused('records-not-writable', id=args.id)
    try:
        pack(workspace, rows, partial)
        scratch, same = extracted(workspace, partial, rows)
        remove_scratch(scratch)
        if not same:
            raise Refused('round-trip-mismatch', id=args.id)
        files = [name for name, row in rows.items() if row['kind'] == 'file']
        record = dict(schema=NOTE_SCHEMA, id=args.id, revision=revision, archive=ARCHIVE,
                      archive_sha256=sha256_file(partial), rows=len(rows),
                      original_bytes=sum(os.lstat(os.path.join(workspace, name)).st_size for name in files),
                      archive_bytes=os.path.getsize(partial), compressed_at=now())
        container = os.lstat(partial)
        os.rename(partial, archive_path)
        try:
            write_json(note_path, record)
        except OSError:
            try:
                current = os.lstat(archive_path)
                if not stat.S_ISREG(current.st_mode) or not os.path.samestat(current, container):
                    raise Refused('archive-cleanup-required', id=args.id)
                os.unlink(archive_path)
            except OSError:
                raise Refused('archive-cleanup-required', id=args.id) from None
            raise
    finally:
        if os.path.lexists(partial):
            os.unlink(partial)
    retained = set()
    try:
        # The verified archive holds every mode, and expand puts them back.
        open_folders(workspace, folders)
        for name in sorted(rows, key=lambda n: (-n.count('/'), n)):
            path = os.path.join(workspace, name)
            if rows[name]['kind'] != 'directory':
                os.unlink(path)
            else:
                try:
                    os.rmdir(path)
                except OSError as error:
                    if error.errno != errno.ENOTEMPTY:
                        raise
                    unknown = sorted(name + '/' + child for child in os.listdir(path)
                                     if not reserved((path + '/' + child).split('/'))
                                     and os.path.join(path, child) not in retained)
                    if unknown:
                        raise Refused('restore-conflict', id=args.id, changed=unknown) from error
                    retained.add(path)
                    os.chmod(path, rows[name]['mode'])
    except OSError as error:
        raise Refused('restore-required', id=args.id, recovery='expand') from error
    return 0, record


@in_plan
def cmd_expand(args, workspace, revision, rows):
    archive_path, note_path = os.path.join(workspace, ARCHIVE), os.path.join(workspace, NOTE)
    try:
        check_archive_paths(note_path, archive_path, args.id)
        half_done(workspace, rows, archive_path, note_path, args.id)
        with open_regular(note_path) as stream:
            note = json.load(stream)
    except NotRegular:
        raise Refused('unsupported-file', name=os.path.basename(note_path))
    except FileNotFoundError:
        raise Refused('not-compressed', id=args.id)
    except ValueError:
        raise Refused('note-required', id=args.id)
    if not isinstance(note, dict) or note.get('schema') != NOTE_SCHEMA or note.get('id') != args.id \
            or note.get('revision') != revision:
        raise Refused('stale-note', id=args.id)
    if not os.path.isfile(archive_path) or sha256_file(archive_path) != note.get('archive_sha256'):
        raise Refused('archive-changed', id=args.id)
    present = tree_rows(workspace)
    changed = sorted(name for name, row in present.items()
                     if name not in rows or row['kind'] != rows[name]['kind']
                     or (row['kind'] != 'directory' and row != rows[name]))
    if changed:
        raise Refused('restore-conflict', id=args.id, changed=changed)
    if not all(can_open(os.path.join(workspace, name)) for name in present if rows[name]['kind'] == 'directory'):
        raise Refused('records-not-writable', id=args.id)
    scratch, same = extracted(workspace, archive_path, rows)
    try:
        try:
            if not same:
                raise Refused('round-trip-mismatch', id=args.id)
            open_folders(workspace, [name for name in present if present[name]['kind'] == 'directory'])
            open_folders(scratch, [name for name in rows if rows[name]['kind'] == 'directory'])
            for name in sorted(rows, key=lambda n: (n.count('/'), n)):
                path = os.path.join(workspace, name)
                if os.path.lexists(path):
                    continue
                if rows[name]['kind'] == 'directory':
                    os.mkdir(path, 0o700)
                else:
                    os.rename(os.path.join(scratch, name), path)
            apply_modes(workspace, rows)
        finally:
            remove_scratch(scratch)
        if tree_rows(workspace) != rows:
            raise Refused('restore-mismatch', id=args.id)
        os.unlink(archive_path)
    except OSError as error:
        raise Refused('restore-required', id=args.id, recovery='expand') from error
    try:
        os.unlink(note_path)
    except OSError as error:
        raise Refused('records-restored', id=args.id, recovery='note-cleanup-required') from error
    return 0, dict(id=args.id, revision=revision, restored=len(rows))


def parser():
    top = Parser(prog='footprint.py', add_help=False)
    sub = top.add_subparsers(dest='command', parser_class=Parser)
    record = sub.add_parser('record', add_help=False)
    for flag in ('--workspace', '--path', '--task', '--role'):
        record.add_argument(flag, required=True)
    record.add_argument('--lifetime', required=True, choices=LIFETIMES)
    record.add_argument('--keep', required=True, choices=KEEPS)
    record.add_argument('--regenerate')
    capture = sub.add_parser('capture', add_help=False)
    for flag in ('--workspace', '--path', '--file', '--to'):
        capture.add_argument(flag, required=True)
    remove = sub.add_parser('remove', add_help=False)
    for flag in ('--workspace', '--path', '--task'):
        remove.add_argument(flag, required=True)
    for name, scopes in (('close', LIFETIMES), ('check', ('role', 'task'))):
        command = sub.add_parser(name, add_help=False)
        command.add_argument('--workspace', required=True)
        command.add_argument('--task', required=True)
        command.add_argument('--role')
        command.add_argument('--scope', required=True, choices=scopes)
    space = sub.add_parser('space', add_help=False)
    space.add_argument('--path', required=True)
    space.add_argument('--floor-bytes', required=True, type=int)
    sub.add_parser('footprint', add_help=False).add_argument('--workspace', required=True)
    for name in ('compress', 'expand'):
        command = sub.add_parser(name, add_help=False)
        command.add_argument('--repo', required=True)
        command.add_argument('--id', required=True)
    return top


COMMANDS = dict(record=cmd_record, capture=cmd_capture, remove=cmd_remove, close=cmd_close, check=cmd_check,
                space=cmd_space, footprint=cmd_footprint, compress=cmd_compress, expand=cmd_expand)


def main(argv):
    args = None
    try:
        args = parser().parse_args(argv)
        if args.command is None:
            raise Usage('a command is required')
        code, value = COMMANDS[args.command](args)
    except Usage as error:
        print('footprint: %s' % error, file=sys.stderr)
        return 2
    except Refused as refusal:
        code, value = 4, refusal.value
    except InvalidRecord as error:
        code, value = 4, dict(refused='invalid-record', file=str(error))
    except OSError as error:
        if args is None or args.command not in ('compress', 'expand'):
            raise
        reason = 'permission-denied' if isinstance(error, PermissionError) else 'archive-io-error'
        code, value = 4, dict(refused=reason, id=args.id)
    if code == 4 and args.command in ('compress', 'expand') and value['refused'] in NEXT:
        value['next'] = NEXT[value['refused']]
    print(json.dumps(value, sort_keys=True))
    return code


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
