"""Session bindings: tie one session to its checkout, task, role and brief digest.

Usage: python3 -I <skill>/scripts/binding.py <command> ...   (every path argument is absolute)

  bind     --checkout --session --workspace --task --role --ttl-seconds
  resolve  --checkout --session
  release  --checkout --session
  list     --checkout

A binding is one file, <checkout>/.tackle/bindings/<session>.json, so several sessions can hold
bindings in one checkout. The store writes its own .gitignore holding `*`. Standard library only,
Python 3.10 or later, POSIX locking (no native Windows). The script starts no child process and
writes only inside <checkout>/.tackle/. Times come from this script's own clock. The task board
is read by its Task, Brief and Status headers outside fenced blocks; a table row ends with a pipe.

Standard output is one JSON object (a list for `list`) on one line:
  bind     {"state": "bound", "reason": null, "binding": {...}}; exit 0. Refusals write nothing:
           {"error": "conflict", "holder": <session>} exit 5 when another session holds a bound
           binding for the same plan, task and role (a plan is its workspace's resolved path; a stale
           or unknown binding never blocks; the same session may rebind; different plans and roles
           coexist); {"error": <reason>} exit 6 for
           task-closed, task-missing, brief-outside-workspace, board-unreadable, brief-unreadable,
           invalid-binding, write-failed or linked-input (a link in the store, board or brief path).
  resolve  {"state", "reason", "binding"}; writes nothing. Exit 0 for bound or unbound, 3 for
           stale, 4 for unknown. First match wins: no file is unbound; an invalid file is unknown
           invalid-binding; another checkout path or identity is stale checkout-changed; at or
           past expires_at is stale expired; a missing board is unknown board-unreadable, a link
           is unknown linked-input, a missing task row is unknown task-missing; a closed task
           (Complete, Skipped, Unverifiable) is stale task-closed; a changed brief cell or digest
           is stale brief-changed, an unreadable brief is unknown brief-unreadable, a linked brief
           is unknown linked-input; otherwise bound. A linked .tackle or bindings directory is
           unknown linked-input.
  release  {"released": true or false, "session": <id>}; exit 0, or 4 {"error": "linked-input"} on a
           linked or unusable store, or 4 {"error": "write-failed"} when the file cannot be removed.
  list     [{"session", "task", "role", "state", "reason"}, ...] sorted by session; exit 0, or 4
           with {"error": "linked-input"} on a linked or unusable store.
Usage errors exit 2. A filesystem error never escapes as a traceback: it maps to the codes above.

A binding grants nothing by itself; a caller decides what a state permits. A session without a
binding resolves unbound, so planning without one is unaffected. Exclusivity is per checkout:
the conflict scan and the replace run under one exclusive flock on the bindings directory.
"""
import argparse
import calendar
import fcntl
import hashlib
import json
import os
import re
import stat
import sys
import time
import uuid

SCHEMA = 'tackle-binding/1'
CLOSED = ('Complete', 'Skipped', 'Unverifiable')
TIME = re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z')
KEYS = ('schema', 'session', 'checkout', 'checkout_id', 'workspace', 'task', 'role', 'brief', 'brief_sha256',
        'bound_at', 'expires_at', 'ttl_seconds')
DIR = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
FILE = os.O_RDONLY | os.O_NOFOLLOW


class Linked(Exception):
    pass


class Gone(Exception):
    pass


class Unreadable(Exception):
    pass


class Refused(Exception):
    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


def refusal_of(name, dir_fd):
    """Linked when a failed no-follow open met a symlink, else Unreadable."""
    try:
        mode = os.stat(name, dir_fd=dir_fd, follow_symlinks=False).st_mode
    except OSError:
        return Unreadable(name)
    return Linked(name) if stat.S_ISLNK(mode) else Unreadable(name)


def enter(parent, name):
    try:
        return os.open(name, DIR, dir_fd=parent)
    except FileNotFoundError:
        raise Gone(name)
    except OSError:
        raise refusal_of(name, parent)


def open_dir(parent, name, create):
    """Open a child directory without following links; None when absent and not created."""
    try:
        return enter(parent, name)
    except Gone:
        if not create:
            return None
    try:
        os.mkdir(name, 0o777, dir_fd=parent)
    except FileExistsError:
        pass
    return enter(parent, name)


def read_at(directory, name):
    try:
        fd = os.open(name, FILE, dir_fd=directory)
    except FileNotFoundError:
        raise Gone(name)
    except OSError:
        raise refusal_of(name, directory)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise Unreadable(name)
        with os.fdopen(fd, 'rb', closefd=False) as handle:
            return handle.read()
    except OSError:
        raise Unreadable(name)
    finally:
        os.close(fd)


def read_under(root, parts):
    """Read root/parts... refusing a link at any component; Gone when anything is missing."""
    held = []
    try:
        directory = root
        for part in parts[:-1]:
            directory = open_dir(directory, part, False)
            if directory is None:
                raise Gone(part)
            held.append(directory)
        return read_at(directory, parts[-1])
    finally:
        for fd in held:
            os.close(fd)


def write_atomic(directory, name, data):
    temp = uuid.uuid4().hex
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644, dir_fd=directory)
    try:
        with os.fdopen(fd, 'wb') as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, name, src_dir_fd=directory, dst_dir_fd=directory)
    except BaseException:
        try:
            os.unlink(temp, dir_fd=directory)
        except OSError:
            pass
        raise
    os.fsync(directory)


def ensure_ignore(bindings):
    try:
        if read_at(bindings, '.gitignore').decode('utf-8', 'replace').splitlines() == ['*']:
            return
    except (Gone, Unreadable, Linked):
        pass
    write_atomic(bindings, '.gitignore', b'*\n')


def stamp(epoch):
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(epoch))


def epoch_of(text):
    return calendar.timegm(time.strptime(text, '%Y-%m-%dT%H:%M:%SZ'))


def brief_ok(brief):
    return (isinstance(brief, str) and '\0' not in brief and brief.startswith('tasks/')
            and all(part not in ('', '.', '..') for part in brief.split('/')))


def board_row(text, task):
    """Return (brief cell, status) of the task's row, reading the Task, Brief and Status columns."""
    fenced, columns = False, None
    for line in text.splitlines():
        line = line.strip()
        if line.startswith(('```', '~~~')):
            fenced = not fenced
            continue
        if fenced or not line.startswith('|'):
            continue
        cells = [cell.strip() for cell in line.split('|')[1:-1]]
        if 'Task' in cells and 'Brief' in cells and 'Status' in cells:
            columns = (cells.index('Task'), cells.index('Brief'), cells.index('Status'))
            continue
        if columns is None or len(cells) <= max(columns):
            continue
        if cells[columns[0]].replace('`', '').strip() == task:
            brief = cells[columns[1]].replace('`', '').replace(' ', '')
            return brief, cells[columns[2]].replace('`', '').replace('*', '').strip()
    return None


def open_root(workspace):
    try:
        return os.open(workspace, DIR)
    except OSError:
        raise Refused('board-unreadable')


def read_board(root, task):
    """Return (brief, status); raises Refused with board-unreadable, linked-input or task-missing."""
    try:
        text = read_under(root, ['task-board.md']).decode('utf-8')
    except Linked:
        raise Refused('linked-input')
    except (Gone, Unreadable, ValueError):
        raise Refused('board-unreadable')
    row = board_row(text, task)
    if row is None:
        raise Refused('task-missing')
    return row


def read_brief(root, brief):
    """Return the brief's bytes; raises Refused with brief-unreadable or linked-input."""
    try:
        return read_under(root, brief.split('/'))
    except Linked:
        raise Refused('linked-input')
    except (Gone, Unreadable):
        raise Refused('brief-unreadable')


def valid_record(b, session):
    """True for a well-formed record of this session; a malformed timestamp raises ValueError."""
    return (isinstance(b, dict) and all(k in b for k in KEYS) and b['schema'] == SCHEMA and b['session'] == session
            and all(isinstance(b[k], str) for k in KEYS if k != 'ttl_seconds') and type(b['ttl_seconds']) is int
            and brief_ok(b['brief']) and bool(TIME.fullmatch(b['bound_at'])) and bool(TIME.fullmatch(b['expires_at']))
            and os.path.isabs(b['workspace'])
            and epoch_of(b['expires_at']) - epoch_of(b['bound_at']) == b['ttl_seconds'])


def evaluate(checkout, identity, session, bindings, name, now):
    """Resolve one stored binding; returns (state, reason, binding or None)."""
    try:
        raw = read_at(bindings, name)
    except Gone:
        return 'unbound', None, None
    except Linked:
        return 'unknown', 'linked-input', None
    except Unreadable:
        return 'unknown', 'invalid-binding', None
    try:
        b = json.loads(raw.decode('utf-8'))
        valid = valid_record(b, session)
    except ValueError:
        valid = False
    if not valid:
        return 'unknown', 'invalid-binding', None
    if b['checkout'] != checkout or b['checkout_id'] != identity:
        return 'stale', 'checkout-changed', b
    if now >= epoch_of(b['expires_at']):
        return 'stale', 'expired', b
    try:
        root = open_root(b['workspace'])
    except Refused as refusal:
        return 'unknown', refusal.reason, b
    try:
        brief, status = read_board(root, b['task'])
        if status in CLOSED:
            return 'stale', 'task-closed', b
        if brief != b['brief']:
            return 'stale', 'brief-changed', b
        if hashlib.sha256(read_brief(root, brief)).hexdigest() != b['brief_sha256']:
            return 'stale', 'brief-changed', b
    except Refused as refusal:
        return 'unknown', refusal.reason, b
    finally:
        os.close(root)
    return 'bound', None, b


def dump(obj):
    return json.dumps(obj, sort_keys=True) + '\n'


def emit(obj, code):
    sys.stdout.write(dump(obj))
    sys.stdout.flush()
    return code


def open_checkout(path):
    try:
        fd = os.open(path, DIR & ~os.O_NOFOLLOW)
    except OSError:
        return None
    info = os.fstat(fd)
    return fd, os.path.realpath(path), '%d:%d' % (info.st_dev, info.st_ino)


def store(cfd, create):
    """Open .tackle/bindings; None when absent. Raises Linked or Unreadable."""
    tackle = open_dir(cfd, '.tackle', create)
    if tackle is None:
        return None
    try:
        return open_dir(tackle, 'bindings', create)
    finally:
        os.close(tackle)


def stored(bindings):
    return sorted((name[:-5], name) for name in os.listdir(bindings) if name.endswith('.json'))


def cmd_bind(args, cfd, checkout, identity):
    workspace = os.path.realpath(args.workspace)
    try:
        root = open_root(workspace)
        try:
            brief, status = read_board(root, args.task)
            if status in CLOSED:
                raise Refused('task-closed')
            if not brief_ok(brief):
                raise Refused('brief-outside-workspace')
            digest = hashlib.sha256(read_brief(root, brief)).hexdigest()
        finally:
            os.close(root)
        try:
            bindings = store(cfd, True)
        except Linked:
            raise Refused('linked-input')
        except Unreadable:
            raise Refused('invalid-binding')
        except OSError:
            raise Refused('write-failed')
    except Refused as refusal:
        return emit({'error': refusal.reason}, 6)
    try:
        fcntl.flock(bindings, fcntl.LOCK_EX)
        now = int(time.time())
        for other, name in stored(bindings):
            if other == args.session:
                continue
            state, _, held = evaluate(checkout, identity, other, bindings, name, now)
            if state == 'bound' and (held['workspace'], held['task'], held['role']) == (workspace, args.task, args.role):
                return emit({'error': 'conflict', 'holder': other}, 5)
        bound = now
        binding = {'schema': SCHEMA, 'session': args.session, 'checkout': checkout, 'checkout_id': identity,
                   'workspace': workspace, 'task': args.task, 'role': args.role, 'brief': brief,
                   'brief_sha256': digest, 'bound_at': stamp(bound), 'expires_at': stamp(bound + args.ttl_seconds),
                   'ttl_seconds': args.ttl_seconds}
        ensure_ignore(bindings)
        write_atomic(bindings, args.session + '.json', dump(binding).encode())
        return emit({'state': 'bound', 'reason': None, 'binding': binding}, 0)
    except OSError:
        return emit({'error': 'write-failed'}, 6)
    finally:
        os.close(bindings)


def cmd_resolve(args, cfd, checkout, identity):
    try:
        bindings = store(cfd, False)
    except Linked:
        return emit({'state': 'unknown', 'reason': 'linked-input', 'binding': None}, 4)
    except Unreadable:
        return emit({'state': 'unknown', 'reason': 'invalid-binding', 'binding': None}, 4)
    if bindings is None:
        return emit({'state': 'unbound', 'reason': None, 'binding': None}, 0)
    try:
        state, reason, binding = evaluate(checkout, identity, args.session, bindings, args.session + '.json',
                                          int(time.time()))
    finally:
        os.close(bindings)
    return emit({'state': state, 'reason': reason, 'binding': binding}, {'unbound': 0, 'bound': 0, 'stale': 3}.get(state, 4))


def cmd_release(args, cfd, checkout, identity):
    try:
        bindings = store(cfd, False)
    except (Linked, Unreadable):
        return emit({'error': 'linked-input'}, 4)
    released = False
    if bindings is not None:
        try:
            os.unlink(args.session + '.json', dir_fd=bindings)
            released = True
        except FileNotFoundError:
            pass
        except OSError:
            return emit({'error': 'write-failed'}, 4)
        finally:
            os.close(bindings)
    return emit({'released': released, 'session': args.session}, 0)


def cmd_list(args, cfd, checkout, identity):
    try:
        bindings = store(cfd, False)
    except (Linked, Unreadable):
        return emit({'error': 'linked-input'}, 4)
    rows = []
    if bindings is not None:
        try:
            now = int(time.time())
            for session, name in stored(bindings):
                state, reason, held = evaluate(checkout, identity, session, bindings, name, now)
                rows.append({'session': session, 'task': held and held['task'], 'role': held and held['role'],
                             'state': state, 'reason': reason})
        finally:
            os.close(bindings)
    return emit(rows, 0)


def absolute(text):
    if not os.path.isabs(text):
        raise ValueError(text)
    return text


def pattern(regex):
    def check(text):
        if not re.fullmatch(regex, text):
            raise ValueError(text)
        return text
    return check


def ttl(text):
    if not re.fullmatch(r'[0-9]{1,7}', text) or not 1 <= int(text) <= 604800:
        raise ValueError(text)
    return int(text)


def parser():
    top = argparse.ArgumentParser()
    commands = top.add_subparsers(dest='command', required=True)
    for name in ('bind', 'resolve', 'release', 'list'):
        sub = commands.add_parser(name)
        sub.add_argument('--checkout', required=True, type=absolute)
        if name != 'list':
            sub.add_argument('--session', required=True, type=pattern(r'[A-Za-z0-9][A-Za-z0-9._-]{0,127}'))
        if name == 'bind':
            sub.add_argument('--workspace', required=True, type=absolute)
            sub.add_argument('--task', required=True, type=pattern(r'T-[0-9]+'))
            sub.add_argument('--role', required=True, type=pattern(r'[a-z][a-z-]{0,31}'))
            sub.add_argument('--ttl-seconds', required=True, type=ttl)
    return top


def main(argv):
    args = parser().parse_args(argv)
    opened = open_checkout(args.checkout)
    if opened is None:
        print('binding.py: checkout is not a directory: %s' % args.checkout, file=sys.stderr)
        return 2
    cfd, checkout, identity = opened
    try:
        handler = {'bind': cmd_bind, 'resolve': cmd_resolve, 'release': cmd_release, 'list': cmd_list}[args.command]
        return handler(args, cfd, checkout, identity)
    finally:
        os.close(cfd)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
