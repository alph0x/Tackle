"""List the Python functions of a repository and find those changed against a base.

Maintainer tools share this module. It uses the standard library only.
It never reads a reserved path: held-out variant directories and held-out plan directories.
Git never lists a reserved path, because every path-taking Git call carries exclude pathspecs.
The comparison is the working tree against the base commit, by the hash of each function's syntax tree.
A move, a comment, a blank line or a reformat does not change that hash.
"""
import ast
import collections
import hashlib
import io
import os
import subprocess
import tokenize

RESERVED_EXCLUDES = (
    ':(exclude,glob)eval/scenarios/*/variants/h*/**',
    ':(exclude,glob)**/eval/scenarios/*/variants/h*/**',
    ':(exclude,glob)docs/plans/*/heldout/**',
    ':(exclude,glob)**/docs/plans/*/heldout/**',
)

Change = collections.namedtuple('Change', 'path qualname lineno end_lineno kind')
ChangeSet = collections.namedtuple('ChangeSet', 'changes unparsed')


class BaseError(ValueError):
    """Raised when the base is not a commit or the directory is not a Git repository."""


def is_reserved(path):
    """Return true for a repository-relative path under a reserved directory, at any depth."""
    parts = [part for part in str(path).split('/') if part not in ('', '.')]
    for index in range(len(parts)):
        if (parts[index:index + 2] == ['eval', 'scenarios'] and len(parts) > index + 5
                and parts[index + 3] == 'variants' and parts[index + 4].startswith('h')):
            return True
        if (parts[index:index + 2] == ['docs', 'plans'] and len(parts) > index + 4
                and parts[index + 3] == 'heldout'):
            return True
    return False


def run_git(repo, *arguments):
    """Run Git with an explicit argument list and no shell; return stdout bytes."""
    environment = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
    command = ['git', '--no-optional-locks', '-C', str(repo)] + list(arguments)
    try:
        result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=environment)
    except OSError as error:
        raise BaseError('cannot run git: %s' % error) from error
    if result.returncode:
        message = result.stderr.decode('utf-8', 'replace').strip().splitlines()
        raise BaseError(message[0] if message else 'git failed')
    return result.stdout


def require_repository(repo):
    run_git(repo, 'rev-parse', '--git-dir')


def resolve_base(repo, base):
    """Return the full commit hash of base, or raise BaseError."""
    if not base or base.startswith('-'):
        raise BaseError('base is not a commit: %r' % (base,))
    require_repository(repo)
    try:
        output = run_git(repo, 'rev-parse', '--verify', '--quiet', base + '^{commit}')
    except BaseError as error:
        raise BaseError('base is not a commit: %s' % base) from error
    return output.decode('ascii').strip()


def tracked_python_files(repo):
    """Return the sorted POSIX paths of tracked Python files that are not reserved."""
    require_repository(repo)
    output = run_git(repo, '-c', 'core.quotepath=off', 'ls-files', '-z', '--', '*.py', *RESERVED_EXCLUDES)
    paths = (os.fsdecode(item) for item in output.split(b'\0') if item)
    return sorted(path for path in paths if not is_reserved(path))


def iter_functions(tree):
    """Yield (qualname, node) for each def and async def of a module, in source order."""
    seen = collections.Counter()

    def visit(node, prefix):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                name = prefix + child.name
                seen[name] += 1
                yield (name if seen[name] == 1 else '%s#%d' % (name, seen[name])), child
                yield from visit(child, name + '.<locals>.')
            elif isinstance(child, ast.ClassDef):
                yield from visit(child, prefix + child.name + '.')
            else:
                yield from visit(child, prefix)

    yield from visit(tree, '')


def function_digest(node):
    """Return the SHA-256 hex digest of the node's syntax tree, without line numbers."""
    return hashlib.sha256(ast.dump(node).encode('utf-8')).hexdigest()


def parse_source(data):
    """Parse source bytes; return (tree, None) or (None, reason)."""
    try:
        encoding, _ = tokenize.detect_encoding(io.BytesIO(data).readline)
        text = data.decode(encoding)
        return ast.parse(text), None
    except SyntaxError as error:
        if error.lineno is not None:
            return None, 'syntax error at line %d' % error.lineno
    except (ValueError, LookupError, RecursionError, MemoryError):
        pass
    return None, 'not valid source'


def read_tree(repo, path):
    """Parse a working-tree file. Return None when the file is absent, else (tree, reason)."""
    full = os.path.join(str(repo), path)
    if not os.path.isfile(full):
        return None
    try:
        with open(full, 'rb') as handle:
            data = handle.read()
    except OSError:
        return (None, 'not valid source')
    return parse_source(data)


def _name_status(repo, commit):
    """Return {path: (status, old_path)} of the working tree against commit, with rename detection."""
    output = run_git(repo, '-c', 'core.quotepath=off', 'diff', '-M', '--name-status', '-z',
                     '--no-ext-diff', commit, '--', '*.py', *RESERVED_EXCLUDES)
    tokens = [item for item in output.split(b'\0')]
    result = {}
    index = 0
    while index < len(tokens) and tokens[index]:
        status = tokens[index].decode('ascii')
        if status[0] in 'RC':
            old, new = os.fsdecode(tokens[index + 1]), os.fsdecode(tokens[index + 2])
            index += 3
            result[new] = (status[0], old)
        else:
            result[os.fsdecode(tokens[index + 1])] = (status[0], None)
            index += 2
    return result


def _base_digests(repo, commit, path):
    """Return {qualname: digest} of the base version of path, or None when absent or unparsed."""
    if is_reserved(path):
        return None
    try:
        data = run_git(repo, 'show', '%s:%s' % (commit, path))
    except BaseError:
        return None
    tree, _ = parse_source(data)
    if tree is None:
        return None
    return {name: function_digest(node) for name, node in iter_functions(tree)}


def changed_functions(repo, base):
    """Compare the working tree against base; return ChangeSet(changes, unparsed)."""
    commit = resolve_base(repo, base)
    status = _name_status(repo, commit)
    changes, unparsed = [], []
    for path in tracked_python_files(repo):
        parsed = read_tree(repo, path)
        if parsed is None:
            continue
        tree, reason = parsed
        if tree is None:
            unparsed.append((path, reason))
            continue
        entry = status.get(path)
        if entry is None:
            continue
        kind, old = entry
        before = None if kind == 'A' else _base_digests(repo, commit, old or path)
        for name, node in iter_functions(tree):
            if before is None or name not in before:
                mark = 'new'
            elif before[name] != function_digest(node):
                mark = 'changed'
            else:
                continue
            changes.append(Change(path, name, node.lineno, node.end_lineno, mark))
    changes.sort(key=lambda change: (change.path, change.lineno, change.qualname))
    return ChangeSet(changes, unparsed)
