"""Session bindings: tie one session to its checkout, task, role and brief digest.

Usage: python3 -I <skill>/scripts/binding.py <command> ...   (every path argument is absolute)

  bind     --checkout --session --workspace --task --role --ttl-seconds
  resolve  --checkout --session
  release  --checkout --session
  list     --checkout

A binding is one file, <checkout>/.tackle/bindings/<session>.json, so several sessions can hold
bindings in one checkout. The store writes its own .gitignore holding `*`. Standard library only,
Python 3.10 or later, POSIX locking (no native Windows). The script starts no child process and
writes only inside <checkout>/.tackle/. Times come from this script's own clock.

Standard output is one JSON object (list for `list`):
  bind     {"state": "bound", "reason": null, "binding": {...}}; exit 0. Refusals write nothing:
           {"error": "conflict", "holder": <session>} exit 5 when another session holds a bound
           binding for the same task and role (a stale or unknown binding never blocks; the same
           session may rebind; different roles coexist); {"error": <reason>} exit 6 for
           task-closed, task-missing, brief-outside-workspace, board-unreadable, brief-unreadable,
           invalid-binding or linked-input (a link in the store, board or brief path).
  resolve  {"state", "reason", "binding"}; writes nothing. Exit 0 for bound or unbound, 3 for
           stale, 4 for unknown. First match wins: no file is unbound; an invalid file is unknown
           invalid-binding; another checkout path or identity is stale checkout-changed; at or
           past expires_at is stale expired; a missing board is unknown board-unreadable, a link
           is unknown linked-input, a missing task row is unknown task-missing; a closed task
           (Complete, Skipped, Unverifiable) is stale task-closed; a changed brief cell or digest
           is stale brief-changed, an unreadable brief is unknown brief-unreadable, a linked brief
           is unknown linked-input; otherwise bound. A linked .tackle or bindings directory is
           unknown linked-input.
  release  {"released": true or false, "session": <id>}; exit 0, or 4 {"error": "linked-input"}.
  list     [{"session", "task", "role", "state", "reason"}, ...] sorted by session; exit 0, or 4
           with {"error": "linked-input"} on a linked store.
Usage errors exit 2.

A binding grants nothing by itself; a caller decides what a state permits. A session without a
binding resolves unbound, so planning without one is unaffected. Exclusivity is per checkout:
the conflict scan and the replace run under one exclusive flock on the store's lock file.
"""
import calendar
import argparse
import errno
import fcntl
import hashlib
import json
import os
import re
import stat
import sys
import time

SCHEMA = 'tackle-binding/1'
CLOSED = ('Complete', 'Skipped', 'Unverifiable')
NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,127}')
TIME = re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z')
KEYS = ('schema', 'session', 'checkout', 'checkout_id', 'workspace', 'task', 'role', 'brief', 'brief_sha256',
        'bound_at', 'expires_at', 'ttl_seconds')
DIR = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | getattr(os, 'O_CLOEXEC', 0)
FILE = os.O_RDONLY | os.O_NOFOLLOW | getattr(os, 'O_CLOEXEC', 0)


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


def classify(name, dir_fd):
    """Map a failed no-follow open to Linked, Gone or Unreadable."""
    try:
        mode = os.stat(name, dir_fd=dir_fd, follow_symlinks=False).st_mode
    except FileNotFoundError:
        raise Gone(name)
    except OSError:
        raise Unreadable(name)
    raise (Linked if stat.S_ISLNK(mode) else Unreadable)(name)


def open_dir(parent, name, create):
    """Open a child directory without following links; None when absent and not created."""
    for _ in range(3):
        try:
            return os.open(name, DIR, dir_fd=parent)
        except FileNotFoundError:
            if not create:
                return None
            try:
                os.mkdir(name, 0o777, dir_fd=parent)
            except FileExistsError:
                pass
        except OSError as error:
            if error.errno in (errno.ELOOP, errno.ENOTDIR, errno.EMLINK):
                try:
                    classify(name, parent)
                except Gone:
                    continue
            raise Unreadable(name)
    raise Unreadable(name)


def read_at(directory, name, cap=1 << 22):
    try:
        fd = os.open(name, FILE, dir_fd=directory)
    except FileNotFoundError:
        raise Gone(name)
    except OSError:
        classify(name, directory)
        raise Unreadable(name)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise Unreadable(name)
        data = os.read(fd, cap + 1)
        if len(data) > cap:
            raise Unreadable(name)
        return data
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
    temp = '.tmp-%d-%s' % (os.getpid(), os.urandom(6).hex())
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | getattr(os, 'O_CLOEXEC', 0), 0o644,
                 dir_fd=directory)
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
        if read_at(bindings, '.gitignore', 4096).decode('utf-8', 'replace').splitlines() == ['*']:
            return
    except (Gone, Unreadable, Linked):
        pass
    write_atomic(bindings, '.gitignore', b'*\n')


def stamp(epoch):
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(epoch))


def epoch_of(text):
    return calendar.timegm(time.strptime(text, '%Y-%m-%dT%H:%M:%SZ'))


def brief_ok(brief):
    if not isinstance(brief, str) or '\0' in brief or not brief.startswith('tasks/'):
        return False
    parts = brief.split('/')
    return len(parts) >= 2 and all(p not in ('', '.', '..') for p in parts)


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
        cells = [c.strip() for c in line.strip('|').split('|')]
        if 'Task' in cells and 'Brief' in cells and 'Status' in cells:
            columns = (cells.index('Task'), cells.index('Brief'), cells.index('Status'))
            continue
        if columns is None or all(re.fullmatch(r':?-+:?', c) for c in cells) or len(cells) <= max(columns):
            continue
        if cells[columns[0]].replace('`', '').strip() == task:
            return cells[columns[1]].replace('`', '').replace(' ', ''), cells[columns[2]].replace('`', '').replace('*', '').strip()
    return None


def read_board(workspace, task):
    """Return (brief, status); raises Refused with board-unreadable, linked-input or task-missing."""
    try:
        root = os.open(workspace, DIR)
    except OSError:
        raise Refused('board-unreadable')
    try:
        text = read_under(root, ['task-board.md']).decode('utf-8')
    except Linked:
        raise Refused('linked-input')
    except (Gone, Unreadable, ValueError):
        raise Refused('board-unreadable')
    finally:
        os.close(root)
    row = board_row(text, task)
    if row is None:
        raise Refused('task-missing')
    return row


def read_brief(workspace, brief):
    """Return the brief's bytes; raises Refused with brief-unreadable or linked-input."""
    try:
        root = os.open(workspace, DIR)
    except OSError:
        raise Refused('brief-unreadable')
    try:
        return read_under(root, brief.split('/'))
    except Linked:
        raise Refused('linked-input')
    except (Gone, Unreadable):
        raise Refused('brief-unreadable')
    finally:
        os.close(root)


def valid_record(b, session):
    if not isinstance(b, dict) or any(k not in b for k in KEYS) or b['schema'] != SCHEMA or b['session'] != session:
        return False
    if not all(isinstance(b[k], str) for k in KEYS if k != 'ttl_seconds'):
        return False
    ttl = b['ttl_seconds']
    if isinstance(ttl, bool) or not isinstance(ttl, int) or not brief_ok(b['brief']):
        return False
    if not (TIME.fullmatch(b['bound_at']) and TIME.fullmatch(b['expires_at']) and os.path.isabs(b['workspace'])):
        return False
    try:
        return epoch_of(b['expires_at']) - epoch_of(b['bound_at']) == ttl
    except ValueError:
        return False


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
    except ValueError:
        b = None
    if not valid_record(b, session):
        return 'unknown', 'invalid-binding', None
    if b['checkout'] != checkout or b['checkout_id'] != identity:
        return 'stale', 'checkout-changed', b
    if now >= epoch_of(b['expires_at']):
        return 'stale', 'expired', b
    try:
        brief, status = read_board(b['workspace'], b['task'])
    except Refused as refusal:
        return 'unknown', refusal.reason, b
    if status in CLOSED:
        return 'stale', 'task-closed', b
    if brief != b['brief']:
        return 'stale', 'brief-changed', b
    try:
        digest = hashlib.sha256(read_brief(b['workspace'], brief)).hexdigest()
    except Refused as refusal:
        return 'unknown', refusal.reason, b
    if digest != b['brief_sha256']:
        return 'stale', 'brief-changed', b
    return 'bound', None, b


def emit(obj, code):
    sys.stdout.write(json.dumps(obj, sort_keys=True) + '\n')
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


def open_lock(bindings):
    """Open the store's lock file. Concurrent first creation can fail with ENOENT on macOS; retry."""
    flags = os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | getattr(os, 'O_CLOEXEC', 0)
    for _ in range(50):
        try:
            return os.open('.lock', flags, 0o644, dir_fd=bindings)
        except FileNotFoundError:
            time.sleep(0.01)
    return os.open('.lock', flags, 0o644, dir_fd=bindings)


def cmd_bind(args, cfd, checkout, identity):
    workspace = os.path.realpath(args.workspace)
    try:
        # Refuse before any write: links in the store, then the board and brief.
        try:
            probe = store(cfd, False)
        except Linked:
            raise Refused('linked-input')
        except Unreadable:
            raise Refused('invalid-binding')
        if probe is not None:
            os.close(probe)
        brief, status = read_board(workspace, args.task)
        if status in CLOSED:
            raise Refused('task-closed')
        if not brief_ok(brief):
            raise Refused('brief-outside-workspace')
        digest = hashlib.sha256(read_brief(workspace, brief)).hexdigest()
        try:
            bindings = store(cfd, True)
        except Linked:
            raise Refused('linked-input')
        except Unreadable:
            raise Refused('invalid-binding')
    except Refused as refusal:
        return emit({'error': refusal.reason}, 6)
    try:
        lock = open_lock(bindings)
    except OSError:
        os.close(bindings)
        return emit({'error': 'linked-input'}, 6)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX)
        now = time.time()
        for name in sorted(os.listdir(bindings)):
            other = name[:-5]
            if not name.endswith('.json') or other == args.session:
                continue
            state, _, held = evaluate(checkout, identity, other, bindings, name, now)
            if state == 'bound' and held['task'] == args.task and held['role'] == args.role:
                return emit({'error': 'conflict', 'holder': other}, 5)
        bound = int(now)
        binding = {'schema': SCHEMA, 'session': args.session, 'checkout': checkout, 'checkout_id': identity,
                   'workspace': workspace, 'task': args.task, 'role': args.role, 'brief': brief,
                   'brief_sha256': digest, 'bound_at': stamp(bound), 'expires_at': stamp(bound + args.ttl_seconds),
                   'ttl_seconds': args.ttl_seconds}
        ensure_ignore(bindings)
        write_atomic(bindings, args.session + '.json', (json.dumps(binding, sort_keys=True, indent=2) + '\n').encode())
        return emit({'state': 'bound', 'reason': None, 'binding': binding}, 0)
    except OSError:
        return emit({'error': 'invalid-binding'}, 6)
    finally:
        os.close(lock)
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
                                          time.time())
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
            now = time.time()
            for name in sorted(os.listdir(bindings)):
                if not name.endswith('.json'):
                    continue
                session = name[:-5]
                state, reason, held = evaluate(checkout, identity, session, bindings, name, now)
                if state == 'unbound':
                    continue
                rows.append({'session': session, 'task': held and held['task'], 'role': held and held['role'],
                             'state': state, 'reason': reason})
        finally:
            os.close(bindings)
    return emit(rows, 0)


def absolute(text):
    if not os.path.isabs(text) or '\0' in text:
        raise argparse.ArgumentTypeError('path must be absolute')
    return text


def pattern(regex):
    def check(text):
        if not re.fullmatch(regex, text):
            raise argparse.ArgumentTypeError('invalid value %r' % text)
        return text
    return check


def ttl(text):
    if not re.fullmatch(r'[0-9]{1,7}', text) or not 1 <= int(text) <= 604800:
        raise argparse.ArgumentTypeError('ttl must be 1 to 604800 seconds')
    return int(text)


def parser():
    top = argparse.ArgumentParser(prog='binding.py', description='Bind sessions to a checkout, task and role.')
    commands = top.add_subparsers(dest='command', required=True)
    for name in ('bind', 'resolve', 'release', 'list'):
        sub = commands.add_parser(name)
        sub.add_argument('--checkout', required=True, type=absolute)
        if name != 'list':
            sub.add_argument('--session', required=True, type=pattern(NAME.pattern))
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
