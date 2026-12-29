"""Path guard: may one session read or write these paths, and why.

Usage: python3 -I <skill>/scripts/path_guard.py --checkout ABS --session ID --action read|write --path PATH...
       python3 -I <skill>/scripts/path_guard.py --checkout ABS --session ID --changed-since REVISION

A relative path starts at --checkout. Standard output is one JSON object:
{"schema": "tackle-path-guard/1", "decision", "task", "paths": [{"path", "decision", "reason"}]}.
The global decision is the worst one: deny, then unknown, then allow. Exit 0 allow, 3 deny,
4 unknown (also an unexpected failure), 2 when it could not start.

For each path the first rule that holds wins:
  deny protected-name             a component is a secret name
  unknown protected-list-invalid  .tackle/protected-paths cannot be used
  deny protected-path             the path is in that list
  deny protected-list             the list itself is written
  unknown path-unresolved         a link chain is circular or unreadable
  allow readable                  the action is read
  allow no-task                   the session has no binding
  unknown <binding reason>        the binding is not valid now, or workspace-unsafe
  unknown scope-unresolved        the brief's Write scope is not understood
  allow workspace                 inside the plan folder of the task
  allow in-scope                  inside the Write scope
  allow temporary                 inside the temporary folder and outside the project
                                  (the first existing absolute directory of TMPDIR, TEMP, TMP and /tmp)
  deny outside-scope              anything else
Protection looks at the written path, the final destination and every location walked to reach it.
The other places must hold both the written path and the final destination.

No asked path is opened or listed, nothing is written and nothing uses the network. Each answer
covers only the named path. --changed-since asks Git, without optional locks, for what differs from
the revision and checks it as writes; it does not see ignored files. Python 3.10 or later, POSIX.
"""
import argparse
import hashlib
import importlib.util
import json
import os
import re
import stat
import subprocess
import sys
import time
import unicodedata

SCHEMA = 'tackle-path-guard/1'
RANK = {'allow': 0, 'unknown': 1, 'deny': 2}
CODES = {'allow': 0, 'unknown': 4, 'deny': 3}
SECRET_NAMES = frozenset(('.env', '.netrc', '.npmrc', '.pypirc', '.pgpass', '.htpasswd', '.ssh', '.aws', '.gnupg',
                          'id_rsa', 'id_dsa', 'id_ecdsa', 'id_ed25519'))
SECRET_SUFFIXES = ('.pem', '.key', '.p%d' % 12, '.pfx', '.jks', '.keystore')
SAMPLES = frozenset(('.env.example', '.env.sample', '.env.template'))
LIST = ('.tackle', 'protected-paths')
MAX_LINKS = 40


class Unstartable(Exception):
    pass


def load(name):
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location(name, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                                    name + '.py'))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def fold(text):
    return unicodedata.normalize('NFC', text).casefold()


def secret(name):
    name = fold(name)
    return name not in SAMPLES and (name in SECRET_NAMES or name.startswith('.env.')
                                    or name.endswith(SECRET_SUFFIXES))


def split(path):
    """A location as its components."""
    return tuple(part for part in path.split('/') if part not in ('', '.'))


def walk(path):
    """Resolve an absolute path as the system does; (final location or None, every location visited)."""
    pending = list(split(path))[::-1]
    current, trail, links = (), [], 0
    while pending:
        part = pending.pop()
        if part == '..':
            current = current[:-1]
            continue
        current += (part,)
        trail.append(current)
        here = '/' + '/'.join(current)
        try:
            if not stat.S_ISLNK(os.lstat(here).st_mode):
                continue
            target = os.readlink(here)
        except (FileNotFoundError, NotADirectoryError):
            continue
        except OSError:
            return None, trail
        links += 1
        if links > MAX_LINKS:
            return None, trail
        current = () if target.startswith('/') else current[:-1]
        pending += list(split(target))[::-1]
    return current, trail


def identity(location, stat_of=os.lstat):
    try:
        info = stat_of('/' + '/'.join(location))
    except OSError:
        return None
    return info.st_dev, info.st_ino


def below(location, root):
    """The components after the root, or None when the location is not under it."""
    return location[len(root):] if location[:len(root)] == root else None


def prefixes(location):
    """The location and each folder above it, deepest first; the file system root is left out."""
    while location:
        yield location
        location = location[:-1]


def relative(location, roots, root_id):
    """`below` for any spelling of a root, then by identity (another case or mount of the same folder)."""
    for root in roots:
        rest = below(location, root)
        if rest is not None:
            return rest
    for head in prefixes(location):
        if identity(head) == root_id:
            return location[len(head):]
    return None


def read_list(binding, cfd, checkout):
    """The protected entries as component patterns; None when the list cannot be used."""
    try:
        if not stat.S_ISREG(os.lstat(os.path.join(checkout, *LIST)).st_mode):
            return None
    except FileNotFoundError:
        pass
    except OSError:
        return None
    try:
        text = binding.read_under(cfd, LIST).decode('utf-8-sig')
    except binding.Gone:
        return []
    except (binding.Linked, binding.Unreadable, UnicodeDecodeError):
        return None
    entries = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        parts = split(line)
        if not parts or line.startswith('/') or '\\' in line or '**' in line or '..' in parts:
            return None
        entries.append(tuple(re.compile('.*'.join(map(re.escape, fold(part).split('*'))), re.S) for part in parts))
    return entries


def listed(rest, entries):
    return any(len(rest) >= len(entry) and all(p.fullmatch(fold(name)) for p, name in zip(entry, rest))
               for entry in entries)


def claim(binding, opened, session):
    """(state, reason, record) of the session's binding; the state is None when the store is unusable."""
    cfd, checkout, checkout_id = opened
    try:
        bindings = binding.store(cfd, False)
    except binding.Linked:
        return None, 'linked-input', None
    except binding.Unreadable:
        return None, 'invalid-binding', None
    if bindings is None:
        return 'unbound', None, None
    try:
        return binding.evaluate(checkout, checkout_id, session, bindings, session + '.json', int(time.time()))
    finally:
        os.close(bindings)


def scope_of(binding, record, project):
    """[(components, covers its content)] from the claimed brief, or (None, reason)."""
    try:
        root = binding.open_root(record['workspace'])
        try:
            data = binding.read_brief(root, record['brief'])
        finally:
            os.close(root)
    except binding.Refused as refusal:
        return None, refusal.reason
    if hashlib.sha256(data).hexdigest() != record['brief_sha256']:
        return None, 'brief-changed'
    try:
        field = load('decompose_check').task_fields(data.decode('utf-8')).get('Write scope', '')
    except ValueError:
        return None, 'scope-unresolved'
    if not re.fullmatch(r'`[^`]+`(\s*,\s*`[^`]+`)*', field):
        return None, 'scope-unresolved'
    scope = []
    for entry in re.findall(r'`([^`]+)`', field):
        parts = split(entry)
        if not parts or entry.startswith('/') or '..' in parts or '*' in entry or '?' in entry:
            return None, 'scope-unresolved'
        scope.append((parts, entry.endswith('/') or os.path.isdir(os.path.join(project, *parts))))
    return scope, None


def temporary_folder():
    """Chosen from the environment alone: probing with a file, as `tempfile` does, would write."""
    names = [os.environ.get(name, '') for name in ('TMPDIR', 'TEMP', 'TMP')] + ['/tmp']
    return next((name for name in names if os.path.isabs(name) and split(name) and os.path.isdir(name)), None)


class Guard:
    def __init__(self, binding, opened, checkout, session, action):
        cfd, real, _ = opened
        self.checkout, self.action = checkout, action
        self.written_root = split(os.path.normpath(checkout))
        self.real_root = split(real)
        self.root_id = identity(self.real_root)
        # Locations walked only to reach the project are not judged by their names.
        self.approach = set(walk(checkout)[1])
        self.entries = read_list(binding, cfd, real)
        self.state, self.reason, record = claim(binding, opened, session)
        self.task = record and record['task']
        if self.state != 'bound':
            return
        plan = os.path.realpath(record['workspace'])
        self.plan = split(plan)
        if relative(self.real_root, [self.plan], identity(self.plan)) is not None:
            self.state, self.reason = None, 'workspace-unsafe'
            return
        if action == 'write':
            self.scope, self.scope_reason = scope_of(binding, record, real)

    def in_project(self, location):
        return relative(location, (self.written_root, self.real_root), self.root_id)

    def decide(self, path):
        full = os.path.join(self.checkout, path)
        written = split(os.path.normpath(full))
        final, trail = walk(full)
        ends = [written] if final is None else [written, final]
        inside = []
        for location in ends + trail:
            rest = self.in_project(location)
            if rest is None:
                rest = location if location in ends or location not in self.approach else ()
            else:
                inside.append(rest)
            if any(map(secret, rest)):
                return 'deny', 'protected-name'
        if self.entries is None:
            return 'unknown', 'protected-list-invalid'
        if any(listed(rest, self.entries) for rest in inside):
            return 'deny', 'protected-path'
        if self.action == 'write' and any(tuple(map(fold, rest[:2])) == LIST for rest in inside):
            return 'deny', 'protected-list'
        if final is None:
            return 'unknown', 'path-unresolved'
        if self.action == 'read':
            return 'allow', 'readable'
        return self.decide_write(written, final)

    def decide_write(self, written, final):
        if self.state == 'unbound':
            return 'allow', 'no-task'
        if self.state != 'bound':
            return 'unknown', self.reason
        if self.scope is None:
            return 'unknown', self.scope_reason
        if below(final, self.plan) is not None and self.names_plan(written):
            return 'allow', 'workspace'
        roots = (self.written_root, self.real_root)
        if any(self.covers(below(written, root)) for root in roots) and self.covers(below(final, self.real_root)):
            return 'allow', 'in-scope'
        if self.temporary(written, final):
            return 'allow', 'temporary'
        return 'deny', 'outside-scope'

    def names_plan(self, written):
        """Whether the written path, or a folder above it, is the plan folder under any spelling."""
        # A link written as such changes the folder holding it, whatever it points to.
        if os.path.islink('/' + '/'.join(written)):
            written = written[:-1]
        plan_id = identity(self.plan)
        return any(identity(head, os.stat) == plan_id for head in prefixes(written))

    def covers(self, rest):
        return rest is not None and any(rest == parts or (folder and below(rest, parts) is not None)
                                        for parts, folder in self.scope)

    def temporary(self, written, final):
        temp = temporary_folder()
        if temp is None:
            return None
        real = split(os.path.realpath(temp))
        return (any(below(written, root) is not None for root in (split(temp), real))
                and below(final, real) is not None
                and self.in_project(written) is None and self.in_project(final) is None)


def git(checkout, env, *args):
    command = ['git', '--no-optional-locks', '-c', 'core.fsmonitor=false', *args]
    done = subprocess.run(command, cwd=checkout, env=env, capture_output=True)
    if done.returncode:
        raise Unstartable('git %s failed for %s' % (args[0], checkout))
    return done.stdout


def changed_since(checkout, revision):
    """Paths, relative to the checkout, that differ from the revision or are new and not ignored."""
    try:
        # A hook's caller may export GIT_DIR and the like, which would override the checkout.
        local = os.fsdecode(git(checkout, None, 'rev-parse', '--local-env-vars')).split()
        env = {name: value for name, value in os.environ.items() if name not in local}
        commit = git(checkout, env, 'rev-parse', '--verify', '--quiet', '--end-of-options',
                     revision + '^{commit}').decode().strip()
        top = os.fsdecode(git(checkout, env, 'rev-parse', '--show-toplevel').rstrip(b'\n'))
        # `git diff` may refresh the index; these two never write it. The index side covers what was
        # committed or staged since the revision, the status side what is not staged yet.
        names = git(checkout, env, 'diff-index', '--cached', '--no-renames', '--name-only', '-z', commit, '--')
        status = git(checkout, env, 'status', '--porcelain', '-z', '--no-renames', '--untracked-files=all')
    except OSError as error:
        raise Unstartable('git cannot run: %s' % error.strerror)
    found = set(names.split(b'\0'))
    found.update(entry[3:] for entry in status.split(b'\0') if entry[1:2] not in (b'', b' '))
    found.discard(b'')
    real = os.path.realpath(checkout)
    return sorted(os.path.relpath(os.path.join(top, os.fsdecode(name)), real) for name in found)


def parser(binding):
    class OneLine(argparse.ArgumentParser):
        def error(self, message):
            raise Unstartable(' '.join(message.split()))

    def nonempty(text):
        if not text:
            raise ValueError(text)
        return text

    # No --help: an answer is the only way to exit 0.
    top = OneLine(allow_abbrev=False, add_help=False)
    top.add_argument('--checkout', required=True, type=binding.absolute)
    top.add_argument('--session', required=True, type=binding.pattern(r'[A-Za-z0-9][A-Za-z0-9._-]{0,127}'))
    top.add_argument('--action', choices=('read', 'write'))
    top.add_argument('--path', action='append', type=nonempty)
    top.add_argument('--changed-since')
    return top


def report(decision, task, paths):
    sys.stdout.write(json.dumps({'schema': SCHEMA, 'decision': decision, 'task': task, 'paths': paths},
                                sort_keys=True) + '\n')
    sys.stdout.flush()
    return CODES[decision]


def run(argv):
    binding = load('binding')
    args = parser(binding).parse_args(argv)
    if args.changed_since is None:
        if args.action is None or args.path is None:
            raise Unstartable('give --action and --path, or --changed-since')
        action, paths = args.action, args.path
    elif args.action is not None or args.path is not None:
        raise Unstartable('--changed-since takes no --action or --path')
    opened = binding.open_checkout(args.checkout)
    if opened is None:
        raise Unstartable('checkout is not a directory: %s' % args.checkout)
    try:
        if args.changed_since is not None:
            action, paths = 'write', changed_since(args.checkout, args.changed_since)
        guard = Guard(binding, opened, args.checkout, args.session, action)
        answers = [dict(zip(('path', 'decision', 'reason'), (path, *guard.decide(path)))) for path in paths]
    finally:
        os.close(opened[0])
    worst = max((answer['decision'] for answer in answers), key=RANK.get, default='allow')
    return report(worst, guard.task, answers)


def main(argv):
    try:
        return run(argv)
    except Unstartable as error:
        print('path_guard.py: %s' % error, file=sys.stderr)
        return 2
    except Exception as error:
        print('path_guard.py: unexpected %s' % type(error).__name__, file=sys.stderr)
        return report('unknown', None, [])


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
