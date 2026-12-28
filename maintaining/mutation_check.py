"""Mutate the Python functions changed against a base and report which mutants the tests catch.

The tool reads the real checkout and never writes to it. Every worker builds its own real copy of the
tracked tree under the temporary directory, mutates one function site at a time in that copy, runs the
selected test modules (stage 1) and then the trusted suite families (stage 2), and restores the original bytes.
A mutant is killed, survived, justified, timed out or errored. A capped, sampled, timed-out, errored or
stage-2-blind run is reported incomplete, never green.
The standard library only. Held-out directories are never opened.

--scope functions, the default, runs every mutant of a changed function. --scope lines compares the statements of a
function with those of its base version, in order, and runs a mutant only when its innermost statement changed. A
block counts by its header; each case and except has its own. A statement changes with its content, or when
another block or branch holds it; comments, format and docstrings do not count. Where statements are deleted, added
or moved, the nearest statement before and after also run. An edit in place takes no neighbour: statements replaced
one for one by others of the same type and branch, none of them found in another changed place. A new function
runs whole. Identifiers, digests, verdicts and journals are the same in both scopes, and the report adds a scope
line with the selected and total counts.

Stage 1 selects the test modules that name the changed file by stem. When another tracked file has the same name
and other bytes, a module must also hold the path, the first directory name that no such file shares, an import
of the file or a from-import of its package; byte-identical copies never narrow each other.
Every module run stops at its first failing test.
A mutant's kept modules run with the one that last killed it at stage 1 first (a line of the --journal file of any
run key names it; it is only a hint, never a result), then the fastest by their unmutated-copy seconds, ties by path.
A module that times out does not end the mutant in stage 1: the next one runs, and the mutant times out only when
no module kills it.
The file maintaining/mutation_relevance.json declares which test modules exercise a source file.
Its schema is tackle-mutation-relevance/1, with entries of source, tests and reason.
The tool checks every path against the tracked tree and rejects a bad file with exit 2.
Mapped modules join the selected ones and pass the same baseline and byte screens.
The report prints a stage1-selected line with the module count for every mutated path.

Stage 2 runs the suite families that pass both stage-2 baselines. When some family is excluded and the copy's
registry file lists every trusted family, each trusted family runs directly under the mutant, and a failure is
confirmed by one runner call; only that runner result can kill.
When no suite family passes both stage-2 baselines, the tool runs the modules of each excluded family one by one.
A module that passes the unmutated copy and the neutral mutant of the path decides alone.
The report then adds a stage2-unit-excluded line per excluded module and a stage2-trusted line per path.

The screens run across all workers, and the stage-2 trust of each path is locked per path.
A path's two stage-2 trust screens run at once: its owner runs the baseline in its own copy and posts the neutral
screen, which a worker that has finished a mutant takes; with nobody free the owner runs it itself afterwards.
A survivor's directly run families start in registry order in the owner's copy and in the copies of workers
between mutants, at most one child per copy and never more than --workers at once. The first family that does not
pass stops every later start and sets the verdict, and the runner's own call still confirms every kill.
A worker serves only between its own mutants, with its copy restored and its scope empty; the owner runs any
posted work that no worker has claimed, so no run waits for help that never comes.
The checkout is compared after the screens, after every 25th finished mutant and at the end: names, modes,
object ids, stages and index tags must stay equal. A refresh of the index stat data alone adds one
index-refreshed line and the run goes on.
Every test or runner child runs behind a guard that kills its process group when the tool ends, even by SIGKILL.
SIGTERM and SIGINT end the run with one stderr line and exit 143 or 130; no child and no worker area stays.

--journal FILE appends every killed or survived result and resumes a run on the same tree, tool, interpreter,
base and limits. FILE must lie outside the repository. A reused result must still pass this run's screens.
The report adds a journal line and one journal-reused line per reused mutant, and a resumed run is complete
only when every reused result is listed and a fresh run would be complete. Timeouts and errors are never stored.
--timing FILE writes one JSON line per child, mutant and phase; the report does not change.
"""
import argparse
import ast
import collections
import copy
import difflib
import hashlib
import importlib.util
import io
import json
import math
import os
import queue
import random
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time
import tokenize
import warnings

sys.dont_write_bytecode = True


def load_helper():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'changed_functions.py')
    spec = importlib.util.spec_from_file_location('changed_functions_for_mutation_check', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


helper = load_helper()

SCHEMA = 'tackle-mutation-justifications/1'
RELEVANCE_SCHEMA = 'tackle-mutation-relevance/1'
NEUTRAL = b'# mutation-check neutral\n'
STAGE2_TIMEOUT = 1800  # the sealed full-registry run took 1564 s in all families; the slowest family 570 s
COMPARE = {ast.Eq: ast.NotEq, ast.NotEq: ast.Eq, ast.Lt: ast.LtE, ast.LtE: ast.Lt, ast.Gt: ast.GtE,
           ast.GtE: ast.Gt, ast.Is: ast.IsNot, ast.IsNot: ast.Is, ast.In: ast.NotIn, ast.NotIn: ast.In}
ARITH = {ast.Add: ast.Sub, ast.Sub: ast.Add, ast.Mult: ast.FloorDiv, ast.FloorDiv: ast.Mult}
FAILURE = re.compile(r'^(FAIL|ERROR): (\S+) \(([^)\s]+)\)(?: |$)', re.M)
CHECK_EVERY = 25
JOURNAL_SCHEMA = 'tackle-mutation-journal/1'
GUARD = (
    'import os, signal, subprocess, sys, threading\n'
    'descriptor, argv = int(sys.argv[1]), sys.argv[2:]\n'
    'def watch():\n'
    '    try:\n'
    '        while os.read(descriptor, 64):\n'
    '            pass\n'
    '    except OSError:\n'
    '        return\n'
    '    os.killpg(0, signal.SIGKILL)\n'
    'threading.Thread(target=watch, daemon=True).start()\n'
    'code = subprocess.Popen(argv).wait()\n'
    'if code < 0:\n'
    '    try:\n'
    '        signal.signal(-code, signal.SIG_DFL)\n'
    '    except OSError:\n'
    '        pass\n'
    '    os.kill(os.getpid(), -code)\n'
    'sys.exit(code)\n')

FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
DOCUMENTED = (ast.ClassDef,) + FUNCTIONS
UNITS = (ast.stmt, ast.excepthandler, getattr(ast, 'match_case', ()))
BODIES = ('body', 'orelse', 'finalbody', 'handlers', 'cases')

Site = collections.namedtuple('Site', 'key operator line start end replacement unit')
Mutant = collections.namedtuple('Mutant', 'id source path qualname operator line digest start end replacement unit',
                                defaults=(None,))
Outcome = collections.namedtuple('Outcome', 'status stage by')
Child = collections.namedtuple('Child', 'kind first_failure')


class ToolError(Exception):
    """An invalid argument or an environment error: the tool exits 2 with one stderr line."""


class Stopped(Exception):
    """The run is stopping: no child may start."""


class Interrupted(Exception):
    """SIGTERM or SIGINT reached the tool."""

    def __init__(self, number):
        super().__init__(number)
        self.number = number
        self.name = signal.Signals(number).name


class UsageParser(argparse.ArgumentParser):
    def error(self, message):
        raise ToolError(message)


def positive_number(value):
    try:
        number = float(value)
    except ValueError:
        raise argparse.ArgumentTypeError('not a number: %s' % value)
    if not 0 < number < math.inf:
        raise argparse.ArgumentTypeError('must be positive: %s' % value)
    return number


def positive_integer(value):
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError('not a whole number: %s' % value)
    if number <= 0:
        raise argparse.ArgumentTypeError('must be positive: %s' % value)
    return number


def is_test_path(path):
    return path.startswith('eval/tests/') or '/eval/tests/' in path or os.path.basename(path).startswith('test_')


def is_candidate(path):
    return path.startswith('eval/tests/') and os.path.basename(path).startswith('test_') and path.endswith('.py')


def is_module(path):
    return os.path.basename(path).startswith('test_') and path.endswith('.py')


def inside(path, parent):
    path, parent = os.path.realpath(path), os.path.realpath(parent)
    return path == parent or path.startswith(parent.rstrip(os.sep) + os.sep)


class SourceFile:
    """A changed file: its bytes, its tree and the UTF-8 offsets of its lines."""

    def __init__(self, path, data):
        self.path = path
        self.data = data
        self.encoding, _ = tokenize.detect_encoding(io.BytesIO(data).readline)
        text = data.decode(self.encoding)
        self.tree = ast.parse(text)
        self.utf8 = text.encode('utf-8')
        self.starts = [0]
        for line in self.utf8.splitlines(keepends=True):
            self.starts.append(self.starts[-1] + len(line))

    def offset(self, line, column):
        return self.starts[line - 1] + column

    def render(self, start, end, replacement):
        text = (self.utf8[:start] + replacement + self.utf8[end:]).decode('utf-8')
        return text, text.encode(self.encoding)


def same_node(source, node, start, end, statement):
    """True when the bytes of the range parse back to the node: a guard against shifted positions."""
    segment = source.utf8[start:end].decode('utf-8', 'replace')
    try:
        if statement:
            parsed = ast.parse(segment).body
        else:
            parsed = [ast.parse('(' + segment + ')', mode='eval').body]
    except (SyntaxError, ValueError, RecursionError):
        return False
    return len(parsed) == 1 and ast.dump(parsed[0]) == ast.dump(node)


class SiteCollector:
    """Find the mutation sites of one function; nested functions and f-strings are never entered."""

    def __init__(self, source, root):
        self.source = source
        self.root = root
        self.sites = []
        self.counter = 0
        self.docstrings = set()
        self.unit = None

    def collect(self):
        self.mark_docstring(self.root.body)
        for statement in self.root.body:
            self.visit(statement)
        return sorted(self.sites, key=lambda site: site.key)

    def mark_docstring(self, body):
        if (body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant)
                and isinstance(body[0].value.value, str)):
            self.docstrings.add(id(body[0].value))

    def visit(self, node):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.JoinedStr)):
            return
        outer = self.unit
        if isinstance(node, UNITS):
            self.unit = node
        if isinstance(node, ast.ClassDef):
            self.mark_docstring(node.body)
        handler = getattr(self, 'site_' + type(node).__name__, None)
        if handler is not None:
            try:
                handler(node)
            except (ValueError, TypeError, RecursionError):
                pass
        if isinstance(node, ast.AnnAssign):
            children = [node.target] + ([node.value] if node.value is not None else [])
        else:
            children = list(ast.iter_child_nodes(node))
        for child in children:
            self.visit(child)
        self.unit = outer

    def add(self, operator, node, text, statement=False, order=0):
        start = self.source.offset(node.lineno, node.col_offset)
        end = self.source.offset(node.end_lineno, node.end_col_offset)
        if not same_node(self.source, node, start, end, statement):
            return
        self.counter += 1
        key = (node.lineno, node.col_offset, order, self.counter)
        self.sites.append(Site(key, operator, node.lineno, start, end, text.encode('utf-8'), self.unit))

    def site_Return(self, node):
        value = node.value
        if value is None or (isinstance(value, ast.Constant) and value.value is None):
            return
        self.add('return-none', node, 'return None', statement=True)

    def site_Compare(self, node):
        for index, operator in enumerate(node.ops):
            target = COMPARE.get(type(operator))
            if target is not None:
                mutated = copy.deepcopy(node)
                mutated.ops[index] = target()
                self.add('compare', node, '(' + ast.unparse(mutated) + ')', order=index)

    def site_BoolOp(self, node):
        mutated = copy.deepcopy(node)
        mutated.op = ast.Or() if isinstance(node.op, ast.And) else ast.And()
        self.add('bool-op', node, '(' + ast.unparse(mutated) + ')')

    def site_UnaryOp(self, node):
        if isinstance(node.op, ast.Not):
            self.add('negate', node, '(' + ast.unparse(node.operand) + ')')

    def negate_test(self, test):
        negated = ast.UnaryOp(op=ast.Not(), operand=copy.deepcopy(test))
        self.add('negate', test, '(' + ast.unparse(negated) + ')')

    def site_If(self, node):
        self.negate_test(node.test)

    def site_While(self, node):
        self.negate_test(node.test)

    def site_IfExp(self, node):
        self.negate_test(node.test)

    def site_BinOp(self, node):
        target = ARITH.get(type(node.op))
        if target is not None:
            mutated = copy.deepcopy(node)
            mutated.op = target()
            self.add('arith', node, '(' + ast.unparse(mutated) + ')')

    def site_AugAssign(self, node):
        target = ARITH.get(type(node.op))
        if target is not None:
            mutated = copy.deepcopy(node)
            mutated.op = target()
            self.add('arith', node, ast.unparse(mutated), statement=True)

    def site_Constant(self, node):
        if id(node) in self.docstrings:
            return
        value = node.value
        if type(value) is bool:
            changed = not value
        elif type(value) is int:
            changed = value + 1
        elif isinstance(value, str) and value:
            changed = ''
        else:
            return
        self.add('constant', node, '(' + ast.unparse(ast.Constant(value=changed)) + ')')


def read_source(path, data):
    try:
        return SourceFile(path, data)
    except (SyntaxError, ValueError, LookupError, RecursionError, MemoryError):
        return None


def build_mutants(source, changes):
    """Return the mutants of the changed functions of one file, with ids and digests."""
    nodes = dict(helper.iter_functions(source.tree))
    found = []
    for change in changes:
        node = nodes.get(change.qualname)
        if node is None:
            continue
        try:
            sites = SiteCollector(source, node).collect()
        except RecursionError:
            continue
        digest = helper.function_digest(node)[:12]
        counts = collections.Counter()
        for site in sites:
            if source.utf8[site.start:site.end] == site.replacement:
                continue
            counts[site.operator] += 1
            name = '%s::%s::%s::%d' % (change.path, change.qualname, site.operator, counts[site.operator])
            found.append(Mutant(name, source, change.path, change.qualname, site.operator, site.line, digest,
                                site.start, site.end, site.replacement, site.unit))
    return found


def units(function):
    """Return [(fingerprint, node, parent)] of the statements and headers of one function, in document order.

    A fingerprint is the chain of block types and branches that hold the node, its type and its content without
    their statement lists. The parent is the position of the holding unit, or None for the function itself.
    A nested function is one unit, and a docstring is none."""
    found = []

    def walk(node, chain, parent):
        for name, value in ast.iter_fields(node):
            if name not in BODIES:
                continue
            if name == 'body' and isinstance(node, DOCUMENTED) and ast.get_docstring(node) is not None:
                value = value[1:]
            link = chain + ((type(node), name),)
            for child in value:
                header = type(child)(**{key: [] if key in BODIES else item for key, item in ast.iter_fields(child)})
                found.append(((link, type(child), ast.dump(header)), child, parent))
                if not isinstance(child, FUNCTIONS):
                    walk(child, link, len(found) - 1)

    walk(function, (), None)
    return found


def nearest(found, positions):
    """Return the first of the positions whose unit is no nested function, or None."""
    return next((at for at in positions if not isinstance(found[at][1], FUNCTIONS)), None)


def changed_units(before, after):
    """Return the nodes of function after that differ from before; before is None for a new function."""
    old, new = units(before) if before else [], units(after)
    old_keys, new_keys = [key for key, _, _ in old], [key for key, _, _ in new]
    opcodes = difflib.SequenceMatcher(None, old_keys, new_keys, autojunk=False).get_opcodes()
    changed = [opcode for opcode in opcodes if opcode[0] != 'equal']
    # content without the branch, so that a swap between branches is seen as a move
    gone = {key[2] for _, i1, i2, _, _ in changed for key in old_keys[i1:i2]}
    came = {key[2] for _, _, _, j1, j2 in changed for key in new_keys[j1:j2]}
    partner, chosen, moved = {None: None}, set(), []
    for tag, i1, i2, j1, j2 in opcodes:
        if tag != 'equal':
            was, now = old_keys[i1:i2], new_keys[j1:j2]
            in_place = ([key[:2] for key in was] == [key[:2] for key in now]
                        and came.isdisjoint(key[2] for key in was) and gone.isdisjoint(key[2] for key in now))
            if not in_place:
                moved.append((j1, j2))
                continue
            chosen.update(range(j1, j2))
        partner.update(zip(range(j1, j2), range(i1, i2)))
    # a unit that another block holds now has moved, although the sequences match it
    shifted = set()
    for j, (_, _, parent) in enumerate(new):
        # parents come first, so a move reaches every descendant
        if j in partner and (parent in shifted or parent not in partner or partner[parent] != old[partner[j]][2]):
            shifted.add(j)
    moved.extend((j, j + 1) for j in shifted)
    for start, end in moved:
        chosen.update(range(start, end))
        chosen.update((nearest(new, range(start - 1, -1, -1)), nearest(new, range(end, len(new)))))
    return [new[j][1] for j in chosen if j is not None]


def line_scope(repo, commit, groups, sources, mutants):
    """Return the mutants of the statements that differ from the base at commit."""
    chosen = set()
    for path, source in sources.items():
        before = helper.base_functions(repo, commit, path) or {}
        after = dict(helper.iter_functions(source.tree))
        for change in groups[path]:
            chosen.update(map(id, changed_units(before.get(change.qualname), after[change.qualname])))
    return [item for item in mutants if id(item.unit) in chosen]


def neutral(data):
    return (data if data.endswith(b'\n') or not data else data + b'\n') + NEUTRAL


def load_justifications(path):
    try:
        with open(path, 'r', encoding='utf-8') as handle:
            data = json.load(handle)
    except (OSError, ValueError) as error:
        raise ToolError('cannot read the justification file: %s' % error)
    if not isinstance(data, dict) or data.get('schema') != SCHEMA:
        raise ToolError('the justification file has another schema')
    entries = data.get('entries')
    if not isinstance(entries, list):
        raise ToolError('the justification file has no entry list')
    result = []
    for entry in entries:
        if not isinstance(entry, dict) or not all(isinstance(entry.get(key), str)
                                                  for key in ('mutant', 'digest', 'reason')):
            raise ToolError('a justification entry needs mutant, digest and reason text')
        if not entry['reason'].strip():
            raise ToolError('a justification entry has an empty reason')
        if not re.fullmatch(r'[0-9a-f]{12}', entry['digest']):
            raise ToolError('a justification digest is not 12 lowercase hex characters')
        result.append((entry['mutant'], entry['digest'], ' '.join(entry['reason'].split())))
    return result


def tracked_file(path, listed):
    """True for a tracked regular file outside the reserved set; the mode comes from the index."""
    return isinstance(path, str) and listed.get(path) in ('100644', '100755') and not helper.is_reserved(path)


def relevance_entry(number, entry, listed):
    """Validate one mapping entry against the tracked tree and return (source, sorted test modules)."""
    label = 'relevance entry %d ' % number
    if not isinstance(entry, dict):
        raise ToolError(label + 'is not an object')
    source, tests, reason = entry.get('source'), entry.get('tests'), entry.get('reason')
    if not tracked_file(source, listed):
        raise ToolError(label + 'names a source that is not a tracked regular file')
    if not isinstance(tests, list) or not tests:
        raise ToolError(label + 'names no tests')
    for test in tests:
        if test == source:
            raise ToolError(label + 'names its own source as a test')
        if not tracked_file(test, listed) or not is_candidate(test):
            raise ToolError(label + 'names a test that is not a tracked test module')
    if not isinstance(reason, str) or not reason.strip():
        raise ToolError(label + 'has no reason')
    return source, sorted(set(tests))


def load_relevance(repo, listed):
    """Read the declared source-to-test mapping from the checkout; an absent file declares nothing."""
    path = os.path.join(repo, 'maintaining', 'mutation_relevance.json')
    if not os.path.lexists(path):
        return {}
    try:
        with open(path, 'rb') as handle:
            data = json.load(handle)
    except (OSError, ValueError, RecursionError) as error:
        raise ToolError('cannot read the relevance file: %s' % error)
    if not isinstance(data, dict) or data.get('schema') != RELEVANCE_SCHEMA:
        raise ToolError('the relevance file has another schema')
    entries = data.get('entries')
    if not isinstance(entries, list):
        raise ToolError('the relevance file has no entry list')
    mapping = {}
    for number, entry in enumerate(entries, 1):
        source, tests = relevance_entry(number, entry, listed)
        if source in mapping:
            raise ToolError('relevance entry %d repeats a source' % number)
        mapping[source] = tests
    return mapping


def distinguishing_segment(path, colliders):
    """Return the nearest directory name of the path that no collider's directory holds, or None."""
    used = {part for other in colliders for part in other.split('/')[:-1]}
    for part in reversed(path.split('/')[:-1]):
        if part not in used:
            return part
    return None


def names_target(text, path, segment):
    """True when the text holds the path, the segment as a token, an import of the file or a from-import of its stem."""
    stem = os.path.splitext(os.path.basename(path))[0]
    dotted = os.path.splitext(path)[0].replace('/', '.')
    patterns = [rb'(?<![A-Za-z0-9_.-])' + re.escape(segment.encode('utf-8')) + rb'(?![A-Za-z0-9_-])',
                rb'^[ \t]*(?:import|from)[ \t]+' + re.escape(dotted.encode('utf-8')) + rb'(?![\w.])']
    if '.' in dotted:
        patterns.append(rb'^[ \t]*from[ \t]+' + re.escape(dotted.rsplit('.', 1)[0].encode('utf-8'))
                        + rb'[ \t]+import\b[^\n]*\b' + re.escape(stem.encode('utf-8')) + rb'\b')
    return path.encode('utf-8') in text or any(re.search(pattern, text, re.M) for pattern in patterns)


def select_tests(sources, candidates, mapping, peers):
    """Return {path: sorted test modules}: the modules that name the file by stem, narrowed by path among files
    of the same name, and the mapped ones."""
    for tests in mapping.values():
        for test in tests:
            if test not in candidates:
                raise ToolError('a mapped test module is missing from the checkout')
    relevant = {}
    for path, data in sources.items():
        stem = os.path.splitext(os.path.basename(path))[0]
        colliders = [other for other, text in peers.items()
                     if other != path and os.path.basename(other) == os.path.basename(path) and text != data]
        segment = distinguishing_segment(path, colliders) if colliders else None
        chosen = {test for test, text in candidates.items()
                  if names_script(text, stem) and (segment is None or names_target(text, path, segment))}
        relevant[path] = sorted(chosen.union(mapping.get(path, ())))
    return relevant


def index_path(repo):
    """Locate the index file without calling Git, so its bytes can be taken before any Git call."""
    git_dir = os.path.join(repo, '.git')
    if os.path.isdir(git_dir):
        return os.path.join(git_dir, 'index')
    if os.path.isfile(git_dir):
        try:
            with open(git_dir, 'r', encoding='utf-8') as handle:
                text = handle.read().strip()
        except (OSError, ValueError):
            return None
        if text.startswith('gitdir:'):
            return os.path.join(os.path.join(repo, text[len('gitdir:'):].strip()), 'index')
    return None


def read_bytes(path):
    if path is None:
        return None
    try:
        with open(path, 'rb') as handle:
            return handle.read()
    except OSError:
        return None


def tracked_entries(repo):
    """Return {path: mode} from the index; only names and modes are read, never file contents."""
    output = helper.run_git(repo, 'ls-files', '-s', '-z')
    entries = {}
    for item in output.split(b'\0'):
        if item:
            meta, path = item.split(b'\t', 1)
            entries[os.fsdecode(path)] = meta.split()[0].decode('ascii')
    return entries


def normalized_index(repo):
    """Return the index as names, modes, object ids, stages and tags, without the stat data a refresh rewrites."""
    return helper.run_git(repo, 'ls-files', '-s', '-v', '-z')


def file_digest(full):
    try:
        info = os.lstat(full)
    except OSError:
        return 'missing'
    if stat.S_ISLNK(info.st_mode):
        return 'link:' + os.readlink(full)
    if not stat.S_ISREG(info.st_mode):
        return 'other'
    digest = hashlib.sha256()
    with open(full, 'rb') as handle:
        for block in iter(lambda: handle.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


def checkout_state(repo, paths):
    hashes = {path: file_digest(os.path.join(repo, path)) for path in paths}
    status = helper.run_git(repo, 'status', '--porcelain', '--', '.', *helper.RESERVED_EXCLUDES)
    return hashes, status


def build_copy(repo, entries, destination):
    """Copy every non-reserved tracked file as a regular file with its mode; count the symlinks skipped."""
    os.mkdir(destination)
    files = skipped = 0
    for path in sorted(entries):
        source = os.path.join(repo, path)
        try:
            info = os.lstat(source)
        except OSError:
            continue
        if entries[path] == '120000' or stat.S_ISLNK(info.st_mode):
            skipped += 1
            continue
        if not stat.S_ISREG(info.st_mode):
            continue
        target = os.path.join(destination, path)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copyfile(source, target)
        os.chmod(target, stat.S_IMODE(info.st_mode))
        files += 1
    for current, directories, names in os.walk(destination):
        for name in directories + names:
            if os.path.islink(os.path.join(current, name)):
                raise ToolError('a symlink appeared in the copy')
    return files, skipped


def git_in_copy(copy_dir, environment, *arguments):
    command = ['git', '-c', 'user.name=mutation-check', '-c', 'user.email=mutation-check@invalid',
               '-c', 'commit.gpgsign=false', '-c', 'gc.auto=0', '-c', 'maintenance.auto=false',
               '-C', copy_dir] + list(arguments)
    try:
        result = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, env=environment)
    except OSError as error:
        raise ToolError('cannot run git in the copy: %s' % error)
    if result.returncode:
        raise ToolError('git failed in the copy: %s' % result.stderr.decode('utf-8', 'replace').strip()[:200])
    return result.stdout.decode('utf-8', 'replace').strip()


def child_environment(temporary):
    environment = {key: value for key, value in os.environ.items()
                   if key != 'PYTHONPATH' and not key.startswith('GIT_')}
    environment.update(PYTHONDONTWRITEBYTECODE='1', TMPDIR=temporary,
                       GIT_CONFIG_GLOBAL='/dev/null', GIT_CONFIG_NOSYSTEM='1')
    return environment


def kill_group(pid):
    try:
        os.killpg(pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass


class Registry:
    """The live child process groups, the stop flag and the pipe whose end of file tells the guards the tool died."""

    def __init__(self):
        self.lock = threading.Lock()
        self.groups = set()
        self.stopped = False
        self.threads = []
        self.read, self.write = os.pipe()

    def is_stopped(self):
        with self.lock:
            return self.stopped

    def stop(self):
        """Set the stop flag and kill every live child group."""
        with self.lock:
            self.stopped = True
            for pid in list(self.groups):
                kill_group(pid)

    def spawn(self, argv, **options):
        """Start a guarded child in its own process group; refuse once the run is stopping."""
        with self.lock:
            if self.stopped:
                raise Stopped()
        process = subprocess.Popen([sys.executable, '-I', '-B', '-c', GUARD, str(self.read)] + argv,
                                   pass_fds=(self.read,), start_new_session=True, **options)
        with self.lock:
            late = self.stopped
            if not late:
                self.groups.add(process.pid)
        if late:
            kill_group(process.pid)
            process.wait()
            raise Stopped()
        return process

    def release(self, process):
        """Kill the group of a finished or timed-out child, forget it and reap it."""
        kill_group(process.pid)
        with self.lock:
            self.groups.discard(process.pid)
        process.wait()

    def close(self):
        os.close(self.read)
        os.close(self.write)


def interrupt(number, frame):
    raise Interrupted(number)


def set_handlers(handler):
    for number in (signal.SIGTERM, signal.SIGINT):
        signal.signal(number, handler)


class Log:
    """A JSON-lines file opened for appending before any copy, flushed line by line under a lock."""

    def __init__(self, path, name, repo, resume):
        full = os.path.abspath(path)
        if inside(full, repo):
            raise ToolError('%s resolves inside the repository' % name)
        self.resume = resume
        self.previous = b''
        self.lock = threading.Lock()
        try:
            self.handle = open(full, 'a+b')
            if resume:
                self.handle.seek(0)
                self.previous = self.handle.read()
            if self.handle.seek(0, os.SEEK_END):
                self.handle.seek(-1, os.SEEK_END)
                if self.handle.read() != b'\n':
                    self.handle.write(b'\n')
                    self.handle.flush()
        except OSError as error:
            raise ToolError('cannot open %s: %s' % (name, error.strerror or error))

    def append(self, record):
        data = (json.dumps(record, sort_keys=True) + '\n').encode('utf-8')
        with self.lock:
            self.handle.write(data)
            self.handle.flush()
            if self.resume:
                os.fsync(self.handle.fileno())

    def close(self):
        self.handle.close()


def open_log(path, name, repo, resume, logs):
    if path is None:
        return None
    log = Log(path, name, repo, resume)
    logs.append(log)
    return log


def replacement_digest(mutant):
    return hashlib.sha256(mutant.replacement).hexdigest()


class Journal:
    """The opt-in result file: earlier lines of the same run key give results back, new results are appended."""

    def __init__(self, log):
        self.log = log
        self.key = None
        self.entries = {}
        self.ignored = 0
        self.hints = {}

    def accept(self, record, everything):
        """Return the outcome a valid line of this run key carries, or None."""
        if not isinstance(record, dict) or record.get('schema') != JOURNAL_SCHEMA or record.get('run') != self.key:
            return None
        mutant = everything.get(record.get('mutant'))
        if (mutant is None or record.get('digest') != mutant.digest or record.get('start') != mutant.start
                or record.get('end') != mutant.end or record.get('replacement') != replacement_digest(mutant)):
            return None
        status, stage, by = record.get('status'), record.get('stage'), record.get('by')
        if status == 'survived' and stage is None and by is None:
            return Outcome('survived', None, None)
        if status == 'killed' and stage in (1, 2) and type(stage) is int and isinstance(by, str) and by:
            return Outcome('killed', stage, by)
        return None

    def hint(self, record):
        """Remember the module that killed a mutant at stage 1 in a line of any run key; only the order uses it."""
        if not isinstance(record, dict) or record.get('schema') != JOURNAL_SCHEMA:
            return
        mutant, by = record.get('mutant'), record.get('by')
        if (record.get('status') == 'killed' and type(record.get('stage')) is int and record['stage'] == 1
                and isinstance(mutant, str) and isinstance(by, str) and by.split('::')[0]):
            self.hints[mutant] = by.split('::')[0]

    def load(self, key, everything):
        """Read the earlier lines: keep the valid ones of this run key, the last one per mutant, and count the rest.

        A stage-1 kill in any line also names the module that runs first for that mutant; it is no result."""
        self.key = key
        for line in self.log.previous.splitlines():
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except ValueError:
                self.ignored += 1
                continue
            self.hint(record)
            outcome = self.accept(record, everything)
            if outcome is None:
                self.ignored += 1
            else:
                self.entries[record['mutant']] = outcome

    def write(self, mutant, outcome):
        self.log.append({'schema': JOURNAL_SCHEMA, 'run': self.key, 'mutant': mutant.id, 'digest': mutant.digest,
                         'start': mutant.start, 'end': mutant.end, 'replacement': replacement_digest(mutant),
                         'status': outcome.status, 'stage': outcome.stage, 'by': outcome.by})


def run_key(workers, commit, args):
    """Hash what decides a result: the tool, its helper, the interpreter, the copy's tree, the base and the limits."""
    trees = {worker.tree for worker in workers}
    if len(trees) != 1:
        raise ToolError('the worker copies disagree on the tree')
    here = os.path.dirname(os.path.abspath(__file__))
    parts = [read_bytes(os.path.join(here, 'mutation_check.py')) or b'',
             read_bytes(os.path.join(here, 'changed_functions.py')) or b'', sys.version.encode('utf-8'),
             os.path.realpath(sys.executable).encode('utf-8'), trees.pop().encode('ascii'),
             commit.encode('ascii'), repr(args.timeout).encode('ascii'), repr(args.stage2_timeout).encode('ascii')]
    digest = hashlib.sha256()
    for part in parts:
        digest.update(str(len(part)).encode('ascii') + b':' + part)
    return digest.hexdigest()


def dispatch(registry, workers, items, task):
    """Run task(worker, item) for every item over all workers through one queue; the first failure stops the run."""
    pending = queue.Queue()
    for item in items:
        pending.put(item)
    failures = []

    def work(worker):
        while not failures and not registry.is_stopped():
            try:
                item = pending.get_nowait()
            except queue.Empty:
                return
            try:
                task(worker, item)
            except BaseException as error:
                failures.append(error)
                registry.stop()
                return

    if len(workers) == 1:
        work(workers[0])
    else:
        threads = [threading.Thread(target=work, args=(worker,)) for worker in workers]
        registry.threads.extend(threads)
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
    if failures:
        raise failures[0]


def judge_child(code, stderr):
    """Read the exit code and the stderr of a module run: pass, timeout or the first failing test."""
    if code is None:
        return Child('timeout', None)
    if code == 0:
        return Child('pass', None)
    for _, name, where in FAILURE.findall(stderr):
        if '_FailedTest' not in where and name not in ('setUpModule', 'tearDownModule'):
            return Child('fail', re.sub(r'\s+', '_', name))
    return Child('fail', None)


def read_registry(path):
    """Return [(path, normalised path, tests)] of a suite registry file in file order, or None when it is unusable."""
    try:
        with open(path, 'r', encoding='utf-8') as handle:
            listing = [(item['path'], item['tests']) for item in json.load(handle)['suites']]
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        return None
    if not all(isinstance(name, str) and type(count) is int for name, count in listing):
        return None
    return [(name, re.sub(r'\s+', '_', name), count) for name, count in listing]


class Worker:
    """One real copy of the tracked tree, with its own temporary area and child environment."""

    def __init__(self, base, repo, entries, registry, index=1, timing=None):
        self.area = tempfile.mkdtemp(prefix='mutation-check-', dir=base)
        self.counter = 0
        self.registry = registry
        self.index = index
        self.timing = timing
        self.scope = (None, None)
        self.elapsed = 0.0
        self.listing = False
        try:
            self.copy = os.path.join(self.area, 'copy')
            self.temporary = os.path.join(self.area, 'tmp')
            os.mkdir(self.temporary)
            self.environment = child_environment(self.temporary)
            self.files, self.symlinks = build_copy(repo, entries, self.copy)
            git_in_copy(self.copy, self.environment, 'init', '-q')
            git_in_copy(self.copy, self.environment, 'add', '-f', '-A')
            git_in_copy(self.copy, self.environment, 'commit', '-q', '--allow-empty', '-m', 'copy')
            self.tree = git_in_copy(self.copy, self.environment, 'rev-parse', 'HEAD^{tree}')
            self.runner = os.path.isfile(os.path.join(self.copy, 'eval', 'run_suites.py'))
        except BaseException:
            self.remove()
            raise

    def remove(self):
        shutil.rmtree(self.area, ignore_errors=True)

    def write(self, path, data):
        full = os.path.join(self.copy, path)
        mode = os.stat(full).st_mode
        os.chmod(full, mode | 0o200)
        with open(full, 'wb') as handle:
            handle.write(data)
        os.chmod(full, mode)

    def child(self, argv, timeout, environment=None):
        """Run a guarded child in its own process group; return (exit code or None on timeout, stdout, stderr)."""
        self.counter += 1
        paths = [os.path.join(self.temporary, 'child-%d.%s' % (self.counter, name)) for name in ('out', 'err')]
        timed_out = False
        code = None
        started = time.monotonic()
        with open(paths[0], 'wb') as out, open(paths[1], 'wb') as err:
            process = self.registry.spawn(argv, cwd=self.copy, env=environment or self.environment,
                                          stdin=subprocess.DEVNULL, stdout=out, stderr=err)
            try:
                try:
                    code = process.wait(timeout=timeout)
                except subprocess.TimeoutExpired:
                    timed_out = True
            finally:
                self.registry.release(process)
        self.elapsed = time.monotonic() - started
        text = [(read_bytes(item) or b'').decode('utf-8', 'replace') for item in paths]
        return (None if timed_out else code), text[0], text[1]

    def log_child(self, phase, target, result):
        if self.timing is not None and phase:
            self.timing.append({'kind': 'child', 'phase': phase, 'worker': self.index, 'path': self.scope[0],
                                'mutant': self.scope[1], 'target': target, 'seconds': round(self.elapsed, 3),
                                'result': result})

    def run_test(self, test, timeout, phase=None):
        argv = [sys.executable, '-B', '-m', 'unittest', 'discover', '-f', '-s', os.path.dirname(test) or '.',
                '-p', os.path.basename(test)]
        code, _, stderr = self.child(argv, timeout)
        result = judge_child(code, stderr)
        self.log_child(phase, test, result.kind)
        return result

    def run_suites(self, path, timeout):
        """Run the repository runner for one changed path.

        Return ('pass'|'failed'|'timeout'|'error', {family path: passed}).
        """
        self.counter += 1
        output = os.path.join(self.area, 'suites-%d' % self.counter)
        argv = [sys.executable, '-I', '-B', os.path.join('eval', 'run_suites.py'), '--root', self.copy,
                '--changed', path, '--output', output]
        code, _, _ = self.child(argv, timeout)
        if code is None:
            return 'timeout', {}
        try:
            with open(os.path.join(output, 'results.json'), 'r', encoding='utf-8') as handle:
                results = json.load(handle)
            passed = results.get('passed')
            families = {re.sub(r'\s+', '_', str(suite.get('path'))): suite.get('passed') is True
                        for suite in results.get('suites', []) if isinstance(suite, dict)}
        except (OSError, ValueError, AttributeError, TypeError):
            return 'error', {}
        if code != 0 and passed is False:
            return 'failed', families
        if code == 0 and passed is not False:
            return 'pass', families
        return 'error', {}

    def logged_suites(self, path, timeout, phase):
        result = self.run_suites(path, timeout)
        self.log_child(phase, 'run_suites', result[0])
        return result

    def registry_listing(self):
        """The copy's suite registry as read_registry gives it, read once."""
        if self.listing is False:
            self.listing = read_registry(os.path.join(self.copy, 'eval', 'suite-manifest.json'))
        return self.listing

    def run_family(self, family, count, timeout):
        """Run one suite family directly, as the runner does, in a fresh temporary directory: 'pass', 'fail' or 'timeout'."""
        area = tempfile.mkdtemp(prefix='family-', dir=self.temporary)
        argv = [sys.executable, '-B', '-m', 'unittest', 'discover', '-s', family, '-p', 'test_*.py', '-v']
        try:
            code, _, stderr = self.child(argv, timeout, dict(self.environment, TMPDIR=area))
        finally:
            shutil.rmtree(area, ignore_errors=True)
        ran = re.findall(r'^Ran (\d+) tests? in ', stderr, re.M)
        skipped = re.search(r'\bskipped=(\d+)', stderr)
        if code is None:
            result = 'timeout'
        elif code == 0 and ran and int(ran[-1]) == count and count > 0 and not (skipped and int(skipped[1])):
            result = 'pass'
        else:
            result = 'fail'
        self.log_child('stage2-family', family, result)
        return result


class Task:
    """One piece of posted stage-2 work: it runs once, in the copy of a serving worker or in its owner's."""

    def __init__(self, function):
        self.function = function
        self.ticket = queue.Queue()
        self.ticket.put(None)
        self.done = threading.Event()
        self.result = None
        self.error = None

    def run(self, copy):
        """Run the work in this copy unless another copy has taken it."""
        try:
            self.ticket.get_nowait()
        except queue.Empty:
            return
        try:
            self.result = self.function(copy)
        except BaseException as error:
            self.error = error
            raise
        finally:
            self.done.set()

    def cancel(self):
        """Give the work up when no copy has taken it yet."""
        try:
            self.ticket.get_nowait()
        except queue.Empty:
            pass


class Context:
    """The shared state of one run: test candidates, exclusions and the stage-2 availability per path."""

    def __init__(self, relevant, timeout, stage2_timeout, tracked):
        self.relevant = relevant
        self.timeout = timeout
        self.stage2_timeout = stage2_timeout
        self.tracked = sorted(tracked)
        self.excluded = set()
        self.pinned = set()
        self.excluded_families = set()
        self.seen_excluded = {}
        self.available = {}
        self.units = {}
        self.seconds = {}
        self.unit_pass = {}
        self.unit_excluded = set()
        self.blocked = False
        self.path_locks = {path: threading.Lock() for path in relevant}
        self.shared = threading.Lock()
        self.registry = None
        self.journal = None
        self.timing = None
        self.watch = None
        self.reused = []
        self.finished = 0
        self.mail = queue.Queue()

    def post(self, function):
        """Post stage-2 work for the workers between mutants; its owner runs it when no worker has taken it."""
        task = Task(function)
        self.mail.put(task)
        return task

    def finish(self, task, worker):
        """Return a task's result: run it in the owner's copy unless a serving copy has taken it, then wait for it."""
        task.run(worker)
        task.done.wait()
        if task.error is not None:
            raise task.error
        return task.result

    def serve(self, worker):
        """Run the posted work that waits now, in the copy of a worker that holds no mutant and no scope."""
        while True:
            try:
                task = self.mail.get_nowait()
            except queue.Empty:
                return
            task.run(worker)

    def idle(self, worker):
        """Run posted work as it comes, in the copy of a worker with no mutant left, until dismissed."""
        for task in iter(self.mail.get, None):
            task.run(worker)

    def dismiss(self, count):
        """End the idle wait of count workers once no worker holds a mutant."""
        for _ in range(count):
            self.mail.put(None)

    def prepare(self, workers, sources):
        """Screen every module on the unmutated copy, then every (path, module) pair on the neutral mutant."""
        modules = sorted({test for path in sources for test in self.relevant[path]})
        dispatch(self.registry, workers, modules, self.screen_module)
        pairs = [(path, test) for path in sorted(sources) for test in self.relevant[path]
                 if test not in self.excluded]
        dispatch(self.registry, workers, pairs, lambda worker, pair: self.screen_pair(worker, sources, pair))

    def screen_module(self, worker, test):
        worker.scope = (None, None)
        result = worker.run_test(test, self.timeout, 'prepare-baseline')
        with self.shared:
            self.seconds[test] = worker.elapsed
            if result.kind != 'pass':
                self.excluded.add(test)

    def screen_pair(self, worker, sources, pair):
        path, test = pair
        worker.scope = (path, None)
        worker.write(path, neutral(sources[path].data))
        try:
            if worker.run_test(test, self.timeout, 'prepare-neutral').kind != 'pass':
                with self.shared:
                    self.pinned.add((test, path))
        finally:
            worker.write(path, sources[path].data)

    def stage_one(self, worker, mutant):
        """Run the kept modules: the one that last killed this mutant first, then the fastest, ties by path."""
        hint = self.journal.hints.get(mutant.id) if self.journal is not None else None
        seconds = self.seconds
        tests = sorted((test for test in self.relevant[mutant.path]
                        if test not in self.excluded and (test, mutant.path) not in self.pinned),
                       key=lambda test: (test != hint, test not in seconds, seconds.get(test, 0.0), test))
        return self.decide(worker, tests, 1)

    def decide(self, worker, tests, stage):
        """Run trusted test modules under the mutant: the first failing test kills, a break at import errors.

        A timeout ends the unit fallback at once; in stage 1 the next module runs, and the mutant times out only
        when no module kills."""
        errored = timed_out = False
        for test in tests:
            result = worker.run_test(test, self.timeout, 'stage1' if stage == 1 else 'unit')
            if result.kind == 'pass':
                continue
            if result.kind == 'timeout':
                if stage != 1:
                    return Outcome('timeout', None, None)
                timed_out = True
                continue
            if result.first_failure:
                return Outcome('killed', stage, '%s::%s' % (test, result.first_failure))
            errored = True
        if timed_out:
            return Outcome('timeout', None, None)
        return Outcome('error' if errored else 'survived', None, None)

    def trusted_families(self, worker, mutant, mutated):
        """Return the families that pass on the unmutated copy and on the neutral mutant, or None.

        None means stage 2 is unavailable for the path: the runner failed, or it failed with no trusted family.
        """
        path = mutant.path
        with self.path_locks[path]:
            if path not in self.available:
                base = mutant.source.data

                def neutral_screen(copy):
                    copy.write(path, neutral(base))
                    copy.scope = (path, None)
                    try:
                        return copy.logged_suites(path, self.stage2_timeout, 'stage2-neutral')
                    finally:
                        copy.write(path, mutated if copy is worker else base)
                        copy.scope = (path, mutant.id) if copy is worker else (None, None)

                worker.write(path, base)
                worker.scope = (path, None)
                second = self.post(neutral_screen)
                try:
                    runs = [worker.logged_suites(path, self.stage2_timeout, 'stage2-baseline')]
                finally:
                    worker.write(path, mutated)
                    worker.scope = (path, mutant.id)
                if runs[0][0] in ('pass', 'failed'):
                    runs.append(self.finish(second, worker))
                else:
                    second.cancel()
                seen = {name for _, families in runs for name in families}
                trusted = {name for name in seen if all(families.get(name) for _, families in runs)}
                sound = len(runs) == 2 and all(kind in ('pass', 'failed') for kind, _ in runs)
                failed = any(kind == 'failed' for kind, _ in runs)
                with self.shared:
                    self.available[path] = trusted if sound and (trusted or not failed) else None
                    if sound:
                        self.excluded_families.update((name, path) for name in seen - trusted)
                        self.seen_excluded[path] = seen - trusted
                if sound and self.available[path] is None:
                    self.units[path] = self.trusted_units(worker, mutant, mutated, seen - trusted)
            if self.available[path] is None and not self.units.get(path):
                with self.shared:
                    self.blocked = True
            return self.available[path]

    def trusted_units(self, worker, mutant, mutated, families):
        """Return the test modules of the excluded families that pass the unmutated copy and the neutral mutant.

        A module that fails either screen stays named in the report and gives no kill evidence.
        """
        path = mutant.path
        modules = [name for name in self.tracked
                   if os.path.dirname(name) in families and is_module(name) and name not in self.relevant[path]]
        worker.write(path, mutant.source.data)
        worker.scope = (path, None)
        try:
            for name in modules:
                if name not in self.unit_pass:
                    self.unit_pass[name] = worker.run_test(name, self.timeout, 'unit-baseline').kind == 'pass'
            worker.write(path, neutral(mutant.source.data))
            steady = [name for name in modules
                      if self.unit_pass[name] and worker.run_test(name, self.timeout, 'unit-neutral').kind == 'pass']
        finally:
            worker.write(path, mutated)
            worker.scope = (path, mutant.id)
        with self.shared:
            self.unit_excluded.update((name, path) for name in modules if name not in steady)
        return steady

    def direct_families(self, worker, path, trusted):
        """Return the trusted families to run directly under a mutant, in registry order, or None for the runner."""
        listing = worker.registry_listing()
        if not self.seen_excluded.get(path) or listing is None:
            return None
        if not trusted <= {name for _, name, _ in listing}:
            return None
        return [(raw, name, count) for raw, name, count in listing if name in trusted]

    def screen_families(self, worker, families, mutant=None):
        """Run the trusted families directly within one stage-two budget: 'pass', 'fail' or 'timeout'.

        With a mutant, copies of serving workers take the next family of the same list, each with the mutant's bytes
        written and restored; the first family that does not pass sets the verdict and no later one starts.
        """
        deadline = time.monotonic() + self.stage2_timeout
        pending, verdicts, lock = list(families), [], threading.Lock()

        def run(copy):
            written = False
            try:
                while True:
                    with lock:
                        if verdicts or not pending:
                            return
                        raw, _, count = pending.pop(0)
                    if copy is not worker and not written:
                        copy.write(mutant.path, mutant.source.render(mutant.start, mutant.end, mutant.replacement)[1])
                        copy.scope = (mutant.path, mutant.id)
                        written = True
                    remaining = deadline - time.monotonic()
                    result = 'timeout' if remaining <= 0 else copy.run_family(raw, count, remaining)
                    if result != 'pass':
                        with lock:
                            verdicts.append(result)
                        return
            finally:
                if written:
                    copy.write(mutant.path, mutant.source.data)
                    copy.scope = (None, None)

        tasks = [self.post(run) for _ in families[1:]] if mutant is not None else []
        run(worker)
        for task in tasks:
            self.finish(task, worker)
        return verdicts[0] if verdicts else 'pass'

    def confirm(self, worker, mutant, trusted, outcome):
        """Credit the runner's own result under the mutant: only a failing trusted family or run kills."""
        kind, families = worker.logged_suites(mutant.path, self.stage2_timeout, 'stage2')
        failing = {name for name, passed in families.items() if not passed}
        if kind == 'failed' and (not failing or failing & trusted):
            return Outcome('killed', 2, ','.join(sorted(failing & trusted)) or 'run_suites')
        if kind in ('timeout', 'error'):
            return Outcome(kind, None, None)
        return outcome

    def stage_two(self, worker, mutant, trusted, outcome):
        """Screen with the trusted families alone when some family is excluded; the runner confirms any failure."""
        families = self.direct_families(worker, mutant.path, trusted)
        if families is not None:
            verdict = self.screen_families(worker, families, mutant)
            if verdict == 'timeout':
                return Outcome('timeout', None, None)
            if verdict == 'pass':
                return outcome
        return self.confirm(worker, mutant, trusted, outcome)

    def evaluate(self, worker, mutant):
        try:
            text, data = mutant.source.render(mutant.start, mutant.end, mutant.replacement)
            compile(text, mutant.path, 'exec', dont_inherit=True)
        except (SyntaxError, ValueError, UnicodeError, RecursionError, OverflowError):
            return Outcome('error', None, None)
        worker.write(mutant.path, data)
        try:
            outcome = self.stage_one(worker, mutant)
            trusted = self.trusted_families(worker, mutant, data) if outcome.status == 'survived' and worker.runner else None
            if trusted is not None:
                outcome = self.stage_two(worker, mutant, trusted, outcome)
            elif outcome.status == 'survived' and self.units.get(mutant.path):
                outcome = self.decide(worker, self.units[mutant.path], 2)
            return outcome
        finally:
            worker.write(mutant.path, mutant.source.data)

    def reuse(self, worker, mutant):
        """Return the journaled outcome when this run's screens still back it, else None."""
        entry = self.journal.entries.get(mutant.id)
        if entry is None:
            return None
        path = mutant.path
        if entry.status == 'killed' and entry.stage == 1:
            module = entry.by.split('::')[0]
            backed = module in self.relevant[path] and module not in self.excluded and (module, path) not in self.pinned
            return entry if backed else None
        trusted = self.trusted_families(worker, mutant, mutant.source.data) if worker.runner else None
        units = self.units.get(path) or ()
        if entry.status == 'survived':
            return None if trusted is None and units else entry
        if trusted is not None:
            names = entry.by.split(',')
            return entry if entry.by == 'run_suites' or all(name in trusted for name in names) else None
        return entry if entry.by.split('::')[0] in units else None

    def judge(self, worker, mutant):
        """Settle one mutant: take a journaled result or evaluate it, then journal, time and count it."""
        started = time.monotonic()
        worker.scope = (mutant.path, mutant.id)
        outcome = self.reuse(worker, mutant) if self.journal is not None else None
        reused = outcome is not None
        if not reused:
            outcome = self.evaluate(worker, mutant)
        if self.registry.is_stopped():
            raise Stopped()
        with self.shared:
            self.finished += 1
            due = self.finished % CHECK_EVERY == 0
            if reused:
                self.reused.append(mutant.id)
        if self.journal is not None and not reused and outcome.status in ('killed', 'survived'):
            self.journal.write(mutant, outcome)
        if self.timing is not None:
            self.timing.append({'kind': 'mutant', 'mutant': mutant.id, 'worker': worker.index,
                                'seconds': round(time.monotonic() - started, 3), 'status': outcome.status,
                                'stage': outcome.stage, 'reused': reused})
        if due:
            self.watch.check()
        return outcome


def run_mutants(context, workers, mutants):
    results = {}
    pending = queue.Queue()
    for mutant in mutants:
        pending.put(mutant)
    failures = []
    retired = queue.Queue()

    def work(worker):
        try:
            try:
                while not context.registry.is_stopped():
                    context.serve(worker)
                    try:
                        mutant = pending.get_nowait()
                    except queue.Empty:
                        break
                    results[mutant.id] = context.judge(worker, mutant)
                    worker.scope = (None, None)
            finally:
                retired.put(None)
            context.idle(worker)
        except BaseException as error:
            failures.append(error)
            context.registry.stop()

    threads = [threading.Thread(target=work, args=(worker,)) for worker in workers]
    context.registry.threads.extend(threads)
    for thread in threads:
        thread.start()
    try:
        for _ in workers:
            retired.get()
    finally:
        context.dismiss(len(workers))
    for thread in threads:
        thread.join()
    if failures:
        raise failures[0]
    return results


def names_script(text, stem):
    token = re.escape(stem.encode('utf-8'))
    patterns = (
        rb'(?<![A-Za-z0-9_])' + token + rb'\.py(?![A-Za-z0-9_])',
        rb'^[ \t]*import[ \t]+(?:[\w.]+[ \t]*,[ \t]*)*(?:\w+\.)*' + token + rb'(?![\w.])',
        rb'^[ \t]*from[ \t]+(?:\w+\.)*' + token + rb'[ \t]+import\b',
        rb'^[ \t]*from[ \t]+[\w.]+[ \t]+import[ \t]+[^\n#]*\b' + token + rb'\b')
    return any(re.search(pattern, text, re.M) for pattern in patterns)


def one_line(text):
    return ' '.join(str(text).split())


def parser():
    result = UsageParser(description=__doc__, allow_abbrev=False)
    result.add_argument('--repo', required=True)
    result.add_argument('--base', required=True)
    result.add_argument('--justifications')
    result.add_argument('--scope', choices=('functions', 'lines'))
    result.add_argument('--timeout', type=positive_number, default=120)
    result.add_argument('--stage2-timeout', type=positive_number, default=STAGE2_TIMEOUT)
    result.add_argument('--workers', type=positive_integer, default=1)
    result.add_argument('--max-mutants', type=positive_integer)
    result.add_argument('--sample', type=positive_integer)
    result.add_argument('--seed', type=int, default=0)
    result.add_argument('--keep-copy', action='store_true')
    result.add_argument('--journal')
    result.add_argument('--timing')
    return result


class Watch:
    """The checkout as the run found it: the compared state, the normalised index and the raw index bytes."""

    def __init__(self, repo, paths, index_file, raw, state, normal):
        self.repo = repo
        self.paths = paths
        self.index_file = index_file
        self.raw = raw
        self.state = state
        self.normal = normal
        self.refreshed = False
        self.lock = threading.Lock()

    def check(self):
        """Raise when the compared state or the normalised index moved; note a refresh of the stat data alone."""
        with self.lock:
            if checkout_state(self.repo, self.paths) != self.state or normalized_index(self.repo) != self.normal:
                raise ToolError('the checkout changed during the run')
            if read_bytes(self.index_file) != self.raw:
                self.refreshed = True


def build_workers(registry, temporary, repo, entries, count, timing, workers):
    """Build the worker copies concurrently into workers; a failed build removes every copy built so far."""
    failures = []

    def build(position):
        try:
            workers.append(Worker(temporary, repo, entries, registry, position + 1, timing))
        except BaseException as error:
            failures.append(error)

    if count == 1:
        build(0)
    else:
        threads = [threading.Thread(target=build, args=(position,)) for position in range(count)]
        registry.threads.extend(threads)
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
    if failures:
        for worker in workers:
            worker.remove()
        del workers[:]
        raise failures[0]
    workers.sort(key=lambda worker: worker.index)


def note_phase(log, name, started):
    if log is not None:
        log.append({'kind': 'phase', 'phase': name, 'seconds': round(time.monotonic() - started, 3)})


def report_notes(context, watch):
    """The lines that precede the mutant lines: selection counts, an index refresh and the journal."""
    lines = ['stage1-selected %s %d' % (path, len(tests)) for path, tests in sorted(context.relevant.items())]
    if watch.refreshed:
        lines.append('index-refreshed')
    if context.journal is not None:
        reused = sorted(context.reused)
        lines.append('journal reused=%d ignored=%d' % (len(reused), context.journal.ignored))
        lines.extend('journal-reused ' + name for name in reused)
    return lines


def with_notes(result, notes):
    lines, code = result
    position = next(index for index, line in enumerate(lines)
                    if line.startswith(('mutant ', 'stale-justification ', 'summary ')))
    return lines[:position] + notes + lines[position:], code


def execute(args):
    started = time.monotonic()
    registry = Registry()
    set_handlers(interrupt)
    workers, logs = [], []
    try:
        return plan_and_run(args, registry, workers, logs, started)
    finally:
        set_handlers(signal.SIG_IGN)
        registry.stop()
        for thread in registry.threads:
            thread.join()
        if not args.keep_copy:
            for worker in workers:
                worker.remove()
        for log in logs:
            log.close()
        registry.close()


def plan_and_run(args, registry, workers, logs, started):
    repo = os.path.abspath(args.repo)
    if args.max_mutants and args.sample:
        raise ToolError('--max-mutants and --sample cannot be combined')
    index_file = index_path(repo)
    index_before = read_bytes(index_file)
    justifications = load_justifications(args.justifications) if args.justifications else []
    temporary = os.path.realpath(tempfile.gettempdir())
    if inside(temporary, repo):
        raise ToolError('TMPDIR resolves inside the repository')
    journal_log = open_log(args.journal, '--journal', repo, True, logs)
    timing = open_log(args.timing, '--timing', repo, False, logs)
    commit = helper.resolve_base(repo, args.base)
    entries = tracked_entries(repo)
    relevance = load_relevance(repo, entries)
    reserved = sum(1 for path in entries if helper.is_reserved(path))
    entries = {path: mode for path, mode in entries.items() if not helper.is_reserved(path)}
    state_before = checkout_state(repo, sorted(entries))
    normal_before = normalized_index(repo)
    changed = helper.changed_functions(repo, commit)
    groups = collections.OrderedDict()
    for change in changed.changes:
        groups.setdefault(change.path, []).append(change)
    skipped = sorted(path for path in groups if is_test_path(path))
    sources, mutants = {}, []
    for path, changes in groups.items():
        full = os.path.join(repo, path)
        if is_test_path(path) or os.path.islink(full):
            continue
        source = read_source(path, read_bytes(full) or b'')
        if source is not None:
            found = build_mutants(source, changes)
            if found:
                sources[path] = source
                mutants.extend(found)
    mutants.sort(key=lambda item: item.id)
    everything = {item.id: item for item in mutants}
    scope_note = []
    if args.scope == 'lines':
        mutants = line_scope(repo, commit, groups, sources, mutants)
        scope_note = ['scope lines selected=%d of=%d' % (len(mutants), len(everything))]
    reasons = []
    if args.max_mutants:
        mutants = mutants[:args.max_mutants]
        reasons.append('capped')
    elif args.sample:
        chosen = random.Random(args.seed).sample([item.id for item in mutants], min(args.sample, len(mutants)))
        mutants = sorted((everything[name] for name in chosen), key=lambda item: item.id)
        reasons.append('sampled')
    used = {item.path for item in mutants}
    sources = {path: source for path, source in sources.items() if path in used}
    names = {os.path.basename(path) for path in sources}
    candidates, peers = {}, {}
    for path in helper.tracked_python_files(repo):
        if is_candidate(path) or (not is_test_path(path) and os.path.basename(path) in names):
            text = read_bytes(os.path.join(repo, path))
            if text is not None:
                (candidates if is_candidate(path) else peers)[path] = text
    relevant = select_tests({path: source.data for path, source in sources.items()}, candidates, relevance, peers)
    context = Context(relevant, args.timeout, args.stage2_timeout, entries)
    context.registry, context.timing = registry, timing
    context.watch = Watch(repo, sorted(entries), index_file, index_before, state_before, normal_before)
    phase = time.monotonic()
    build_workers(registry, temporary, repo, entries, max(1, min(args.workers, len(mutants))), timing, workers)
    note_phase(timing, 'build', phase)
    if journal_log is not None:
        context.journal = Journal(journal_log)
        context.journal.load(run_key(workers, commit, args), everything)
    phase = time.monotonic()
    context.prepare(workers, sources)
    context.watch.check()
    note_phase(timing, 'prepare', phase)
    phase = time.monotonic()
    results = run_mutants(context, workers, mutants)
    note_phase(timing, 'mutants', phase)
    context.watch.check()
    result = report(args, repo, commit, workers, reserved, skipped, context, mutants, results,
                    everything, justifications, reasons)
    note_phase(timing, 'total', started)
    return with_notes(result, scope_note + report_notes(context, context.watch))


def report(args, repo, commit, workers, reserved, skipped, context, mutants, results, everything,
           justifications, reasons):
    lines = ['mutation-check repo=%s base=%s workers=%d' % (repo, commit, args.workers),
             'copy files=%d reserved-excluded=%d symlinks-skipped=%d' % (workers[0].files, reserved,
                                                                         workers[0].symlinks)]
    if args.keep_copy:
        lines.extend('copy-kept ' + worker.copy for worker in workers)
    lines.extend('baseline-excluded ' + test for test in sorted(context.excluded))
    lines.extend('byte-sensitive-excluded %s %s' % pair for pair in sorted(context.pinned))
    lines.extend('stage2-excluded %s %s' % pair for pair in sorted(context.excluded_families))
    lines.extend('stage2-unit-excluded %s %s' % pair for pair in sorted(context.unit_excluded))
    lines.extend('stage2-trusted %s %s' % (path, ','.join(units))
                 for path, units in sorted(context.units.items()) if units)
    lines.extend('test-file-skipped ' + path for path in skipped)
    applied = {}
    stale = set()
    for name, digest, reason in justifications:
        mutant = everything.get(name)
        if mutant is None or not mutant.digest == digest:
            stale.add(name)
        else:
            applied.setdefault(name, reason)
    counts = collections.Counter()
    before = {}
    for mutant in mutants:
        outcome = results[mutant.id]
        before[mutant.id] = outcome.status
        status = outcome.status
        if status in ('survived', 'timeout', 'error') and mutant.id in applied:
            status = 'justified'
        counts[status] += 1
        line = 'mutant %s %s line=%d operator=%s digest=%s' % (mutant.id, status, mutant.line, mutant.operator,
                                                              mutant.digest)
        if status == 'killed':
            line += ' stage=%d by=%s' % (outcome.stage, outcome.by)
        elif status == 'justified':
            line += ' reason=' + applied[mutant.id]
        lines.append(line)
    lines.extend('stale-justification ' + name for name in sorted(stale))
    lines.append('summary mutants=%d killed=%d survived=%d justified=%d timeout=%d error=%d' % (
        len(mutants), counts['killed'], counts['survived'], counts['justified'], counts['timeout'], counts['error']))
    if 'timeout' in before.values():
        reasons.append('timeout')
    if 'error' in before.values():
        reasons.append('error')
    if context.blocked:
        reasons.append('stage2-unavailable')
    lines.append('result: incomplete (%s)' % ', '.join(reasons) if reasons else 'result: complete')
    return lines, 1 if counts['survived'] else 3 if reasons else 0


def main(argv=None):
    warnings.simplefilter('ignore')
    try:
        args = parser().parse_args(argv)
        lines, code = execute(args)
    except Interrupted as stop:
        print('error: interrupted by ' + stop.name, file=sys.stderr)
        return 128 + stop.number
    except (ToolError, helper.BaseError, OSError) as error:
        print('error: ' + one_line(error), file=sys.stderr)
        return 2
    except Exception as error:
        print('error: %s: %s' % (type(error).__name__, one_line(error)), file=sys.stderr)
        return 2
    sys.stdout.write('\n'.join(lines) + '\n')
    sys.stdout.flush()
    return code


if __name__ == '__main__':
    sys.exit(main())
