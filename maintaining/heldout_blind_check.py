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

SCHEMA = 'tackle.heldout-reserved.v1'


class InputError(Exception):
    pass


def load_manifest(repo, path):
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
        walked = repo
        for segment in segments:
            walked = os.path.join(walked, segment)
            if os.path.islink(walked):
                raise InputError('manifest entry %d has a symlink component' % number)
        if not os.path.isdir(walked):
            raise InputError('manifest entry %d is not a directory under the repository' % number)
        if entry not in entries:
            entries.append(entry)
    return entries


def normalize(path):
    clean = posixpath.normpath(path.replace('\\', '/'))
    return clean[2:] if clean.startswith('./') else clean


def inside(path, entry):
    return path == entry or path.startswith(entry + '/')


def load_index_paths(repo):
    wiring = os.path.join(repo, 'graft', '.graph', 'wiring.json')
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
    walked = os.path.join(repo, 'graft')
    for segment in entry.split('/'):
        walked = os.path.join(walked, segment)
        if os.path.islink(walked):
            return 1
    if not os.path.isdir(walked):
        return 0
    total = 0
    for top, dirs, files in os.walk(walked, followlinks=False):
        total += len(files)
        total += sum(1 for name in dirs if os.path.islink(os.path.join(top, name)))
    return total


def load_tree_paths(repo):
    env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
    try:
        done = subprocess.run(
            ['git', '-C', repo, 'ls-files', '-z', '--cached', '--others', '--exclude-standard'],
            capture_output=True, env=env)
    except OSError as error:
        raise InputError('git could not run (%s)' % type(error).__name__)
    if done.returncode != 0:
        raise InputError('git ls-files failed with exit %d' % done.returncode)
    paths = [normalize(item.decode('utf-8', 'surrogateescape')) for item in done.stdout.split(b'\0') if item]
    if not paths:
        raise InputError('git listed no visible file')
    return paths


def run(repo, manifest):
    if not os.path.isdir(repo):
        raise InputError('repository directory does not exist')
    repo = os.path.abspath(repo)
    entries = load_manifest(repo, manifest)
    index_paths = load_index_paths(repo)
    tree_paths = load_tree_paths(repo)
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
