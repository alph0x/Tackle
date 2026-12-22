"""Check that a manifest-named reserved set is absent from the graft index, graft cards and Git-visible tree.

Matching is by path only. The check never opens a reserved file, never prints file
content, file names or node names, writes nothing and makes no network call.
Exit 0: no exposure. Exit 1: exposure. Exit 2: tool or input error.
"""
import argparse
import json
import os
import posixpath
import subprocess
import sys
from pathlib import Path

SCHEMA = 'tackle.heldout-reserved.v1'


class InputError(Exception):
    pass


def check_path_components(path, diagnostic):
    """Reject symlinks in a path, except macOS's three system aliases."""
    path = Path(path)
    for component in (*reversed(path.parents), path):
        try:
            if component.is_symlink():
                name = str(component)
                allowed = (
                    sys.platform == 'darwin'
                    and name in ('/var', '/tmp', '/etc')
                    and os.path.abspath(os.path.join('/', os.readlink(name)))
                    == '/private' + name
                )
                if not allowed:
                    raise InputError(diagnostic)
        except OSError:
            raise InputError(diagnostic)


def reject_plan_aliases(segments):
    """Reject alternate casing of reserved plan directory prefixes."""
    entry = '/'.join(segments) + '/'
    for prefix in ('docs/plans/', 'docs/plans/.archive/'):
        if entry.casefold().startswith(prefix) and not entry.startswith(prefix):
            raise InputError('archive path is ambiguous')


def plan_directory(repo, entry, number):
    walked = repo
    parts = entry.split('/')
    for segment in parts:
        walked = os.path.join(walked, segment)
        if os.path.islink(walked):
            raise InputError('manifest entry %d has a symlink component' % number)
        if not os.path.lexists(walked):
            return False
        if not os.path.isdir(walked):
            raise InputError('manifest entry %d is not a directory under the repository' % number)
    return True


def resolve_plan(repo, entry, segments, number):
    physical_spelling = len(segments) >= 4 and segments[2] == '.archive'
    id_index = 3 if physical_spelling else 2
    if len(segments) <= id_index:
        return None

    import workspace_archive

    plan_id = segments[id_index]
    if not workspace_archive.ID_RE.fullmatch(plan_id) or plan_id in workspace_archive.RESERVED:
        if physical_spelling:
            raise InputError('archive path is ambiguous')
        return None

    original = 'docs/plans/' + plan_id
    archived = 'docs/plans/.archive/' + plan_id
    suffix = segments[id_index + 1:]

    # Check every ancestor before the archive helpers inspect metadata.
    if not plan_directory(repo, 'docs/plans', number):
        raise InputError('manifest entry %d is not a directory under the repository' % number)
    archive_parent = plan_directory(repo, 'docs/plans/.archive', number)
    original_exists = plan_directory(repo, original, number)
    archive_exists = plan_directory(repo, archived, number) if archive_parent else False
    if original_exists and archive_exists:
        raise InputError('archive path is ambiguous')

    try:
        root = Path(repo)
        catalog, _, _ = workspace_archive._read_catalog(root)
        if workspace_archive._pending(root):
            raise InputError('archive transaction is pending')
    except (OSError, ValueError) as error:
        raise InputError('archive metadata error (%s)' % type(error).__name__)

    record = catalog['entries'].get(plan_id)
    if record is None or record['state'] == 'active':
        if physical_spelling or archive_exists:
            raise InputError('archive path is ambiguous')
        if not plan_directory(repo, entry, number):
            raise InputError('manifest entry %d is not a directory under the repository' % number)
        return [entry]

    if original_exists or not archive_exists:
        raise InputError('archive path is ambiguous')
    if suffix:
        row = record['inventory'].get('/'.join(suffix))
        if row is None or row['kind'] != 'directory':
            raise InputError('archive inventory does not identify a directory')
    tail = '/' + '/'.join(suffix) if suffix else ''
    historical = original + tail
    physical = archived + tail
    if not plan_directory(repo, physical, number):
        raise InputError('manifest entry %d is not a directory under the repository' % number)
    return [historical, physical]


def load_manifest(repo, path):
    path = os.path.abspath(path)
    check_path_components(path, 'manifest unreadable (symlink or inaccessible path)')
    try:
        with open(path, encoding='utf-8') as handle:
            data = json.load(handle)
    except (OSError, ValueError) as error:
        raise InputError('manifest unreadable (%s)' % type(error).__name__)
    if not isinstance(data, dict) or data.get('schema') != SCHEMA:
        raise InputError('manifest schema is not ' + SCHEMA)
    reserved = data.get('reserved')
    if not isinstance(reserved, list) or not reserved:
        raise InputError('manifest reserved list is missing or empty')
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'skills/tackle/scripts'))
    entries = []
    for number, raw in enumerate(reserved, 1):
        if not isinstance(raw, str) or not raw:
            raise InputError('manifest entry %d is not a non-empty string' % number)
        if raw.startswith('/') or os.path.isabs(raw) or '\\' in raw or '\0' in raw:
            raise InputError('manifest entry %d is absolute or not POSIX' % number)
        entry = raw[:-1] if raw.endswith('/') else raw
        segments = entry.split('/')
        if any(segment in ('', '.', '..') for segment in segments):
            raise InputError('manifest entry %d has an empty, . or .. segment' % number)
        reject_plan_aliases(segments)
        is_plan = (len(segments) >= 3 and segments[:2] == ['docs', 'plans']
                   and (segments[2] != '.archive' or len(segments) >= 4))
        resolved = resolve_plan(repo, entry, segments, number) if is_plan else None
        if resolved is None:
            if not plan_directory(repo, entry, number):
                raise InputError('manifest entry %d is not a directory under the repository' % number)
            resolved = [entry]
        for candidate in resolved:
            if candidate not in entries:
                entries.append(candidate)
    return entries


def normalize(path):
    clean = posixpath.normpath(path.replace('\\', '/'))
    return clean[2:] if clean.startswith('./') else clean


def inside(path, entry):
    return path == entry or path.startswith(entry + '/')


def load_index_paths(repo):
    wiring = repo
    for component in ('graft', '.graph', 'wiring.json'):
        wiring = os.path.join(wiring, component)
        if os.path.islink(wiring):
            raise InputError('graft index contains a symlink')
    try:
        with open(wiring, encoding='utf-8') as handle:
            data = json.load(handle)
    except (OSError, ValueError) as error:
        raise InputError('graft index unreadable (%s)' % type(error).__name__)
    nodes = data.get('nodes') if isinstance(data, dict) else None
    if not isinstance(nodes, list) or not nodes:
        raise InputError('graft index has no node list or zero nodes')
    paths = []
    for node in nodes:
        value = node.get('path') if isinstance(node, dict) else None
        if not isinstance(value, str) or not value:
            raise InputError('graft index holds a node without a usable path')
        paths.append(normalize(value))
    return paths


def count_cards(repo, entry):
    """Count files under graft/<entry>/ without following links; a linked path counts as one."""
    import stat

    walked = repo
    exact = os.path.join(repo, 'graft', entry)
    try:
        for segment in ['graft'] + entry.split('/'):
            walked = os.path.join(walked, segment)
            try:
                mode = os.lstat(walked).st_mode
            except (FileNotFoundError, NotADirectoryError):
                return 0
            if stat.S_ISLNK(mode):
                return 1
            if not stat.S_ISDIR(mode):
                return int(walked == exact)

        total = 0
        pending = [walked]
        while pending:
            with os.scandir(pending.pop()) as children:
                for child in children:
                    if child.is_dir(follow_symlinks=False):
                        pending.append(child.path)
                    else:
                        total += 1
        return total
    except OSError as error:
        raise InputError('cards unreadable (%s)' % type(error).__name__)


def load_tree_paths(repo, entries):
    env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')

    def git_ls_files(args):
        try:
            done = subprocess.run(
                ['git', '-C', repo, 'ls-files', '-z'] + args,
                capture_output=True, env=env)
        except OSError as error:
            raise InputError('git could not run (%s)' % type(error).__name__)
        if done.returncode != 0:
            raise InputError('git ls-files failed with exit %d' % done.returncode)
        return done.stdout

    pathspecs = [':(literal)' + entry for entry in entries]
    candidates = git_ls_files(['--cached', '--others', '--'] + pathspecs)
    if any(item.rsplit(b'/', 1)[-1].lower() == b'.gitignore'
           for item in candidates.split(b'\0')):
        raise InputError('reserved ignore file found')

    output = git_ls_files(['--cached', '--others', '--exclude-standard'])
    paths = [normalize(item.decode('utf-8', 'surrogateescape')) for item in output.split(b'\0') if item]
    if not paths:
        raise InputError('git listed no visible file')
    return paths


def run(repo, manifest):
    repo = os.path.abspath(repo)
    check_path_components(repo, 'repository directory does not exist or is a symlink')
    if not os.path.isdir(repo):
        raise InputError('repository directory does not exist or is a symlink')
    entries = load_manifest(repo, manifest)
    index_paths = load_index_paths(repo)
    tree_paths = load_tree_paths(repo, entries)
    exposed = []
    for entry in entries:
        found = (
            sum(1 for path in index_paths if inside(path, entry)),
            count_cards(repo, entry),
            sum(1 for path in tree_paths if inside(path, entry)))
        if any(found):
            exposed.append((entry, found))
    for entry, (index, cards, tree) in exposed:
        print('EXPOSED %s index=%d cards=%d tree=%d' % (entry, index, cards, tree))
    if exposed:
        return 1
    print('PASS no reserved path in the index, cards or visible tree (entries=%d)' % len(entries))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--repo', required=True)
    parser.add_argument('--manifest', required=True)
    args = parser.parse_args(argv)
    try:
        return run(args.repo, args.manifest)
    except InputError as error:
        print('ERROR: %s' % error, file=sys.stderr)
    except Exception as error:  # an unexpected failure is never a pass
        print('ERROR: unexpected %s' % type(error).__name__, file=sys.stderr)
    return 2


if __name__ == '__main__':
    sys.exit(main())
