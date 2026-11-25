"""Mutate the Python functions changed against a base and report which mutants the tests catch.

The tool reads the real checkout and never writes to it. Every worker builds its own real copy of the
tracked tree under the temporary directory, mutates one function site at a time in that copy, runs the
test modules that name the changed file (stage 1) and then the repository suite runner (stage 2), and
restores the original bytes. A mutant is killed, survived, justified, timed out or errored. A capped,
sampled, timed-out, errored or stage-2-blind run is reported incomplete, never green.
The standard library only. Held-out directories are never opened.

The file maintaining/mutation_relevance.json declares which test modules exercise a source file.
Its schema is tackle-mutation-relevance/1, with entries of source, tests and reason.
The tool checks every path against the tracked tree and rejects a bad file with exit 2.
Mapped modules join the stem-selected ones and pass the same baseline and byte screens.
When no suite family passes both stage-2 baselines, the tool runs the modules of each excluded family one by one.
A module that passes the unmutated copy and the neutral mutant of the path decides alone.
The report then adds a stage2-unit-excluded line per excluded module and a stage2-trusted line per path.
"""
import argparse
import ast
import collections
import copy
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
FAILURE = re.compile(r'^(FAIL|ERROR): (\S+) \((.+)\)$', re.M)

Site = collections.namedtuple('Site', 'key operator line start end replacement')
Mutant = collections.namedtuple('Mutant', 'id source path qualname operator line digest start end replacement')
Outcome = collections.namedtuple('Outcome', 'status stage by')
Child = collections.namedtuple('Child', 'kind first_failure')


class ToolError(Exception):
    """An invalid argument or an environment error: the tool exits 2 with one stderr line."""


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

    def add(self, operator, node, text, statement=False, order=0):
        start = self.source.offset(node.lineno, node.col_offset)
        end = self.source.offset(node.end_lineno, node.end_col_offset)
        if not same_node(self.source, node, start, end, statement):
            return
        self.counter += 1
        key = (node.lineno, node.col_offset, order, self.counter)
        self.sites.append(Site(key, operator, node.lineno, start, end, text.encode('utf-8')))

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
                                site.start, site.end, site.replacement))
    return found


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


def select_tests(paths, candidates, mapping):
    """Return {path: sorted test modules}: the modules that name the file by stem and the mapped ones."""
    for tests in mapping.values():
        for test in tests:
            if test not in candidates:
                raise ToolError('a mapped test module is missing from the checkout')
    relevant = {}
    for path in paths:
        stem = os.path.splitext(os.path.basename(path))[0]
        chosen = {test for test, text in candidates.items() if names_script(text, stem)}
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


class Worker:
    """One real copy of the tracked tree, with its own temporary area and child environment."""

    def __init__(self, base, repo, entries):
        self.area = tempfile.mkdtemp(prefix='mutation-check-', dir=base)
        self.counter = 0
        try:
            self.copy = os.path.join(self.area, 'copy')
            self.temporary = os.path.join(self.area, 'tmp')
            os.mkdir(self.temporary)
            self.environment = child_environment(self.temporary)
            self.files, self.symlinks = build_copy(repo, entries, self.copy)
            git_in_copy(self.copy, self.environment, 'init', '-q')
            git_in_copy(self.copy, self.environment, 'add', '-f', '-A')
            git_in_copy(self.copy, self.environment, 'commit', '-q', '--allow-empty', '-m', 'copy')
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

    def child(self, argv, timeout):
        """Run a child in its own process group; return (exit code or None on timeout, stdout, stderr)."""
        self.counter += 1
        paths = [os.path.join(self.temporary, 'child-%d.%s' % (self.counter, name)) for name in ('out', 'err')]
        timed_out = False
        code = None
        with open(paths[0], 'wb') as out, open(paths[1], 'wb') as err:
            process = subprocess.Popen(argv, cwd=self.copy, env=self.environment, stdin=subprocess.DEVNULL,
                                       stdout=out, stderr=err, start_new_session=True)
            try:
                try:
                    code = process.wait(timeout=timeout)
                except subprocess.TimeoutExpired:
                    timed_out = True
            finally:
                kill_group(process.pid)
                process.wait()
        text = [(read_bytes(item) or b'').decode('utf-8', 'replace') for item in paths]
        return (None if timed_out else code), text[0], text[1]

    def run_test(self, test, timeout):
        argv = [sys.executable, '-B', '-m', 'unittest', 'discover', '-s', os.path.dirname(test) or '.',
                '-p', os.path.basename(test)]
        code, _, stderr = self.child(argv, timeout)
        if code is None:
            return Child('timeout', None)
        if code == 0:
            return Child('pass', None)
        for _, name, where in FAILURE.findall(stderr):
            if '_FailedTest' not in where and name not in ('setUpModule', 'tearDownModule'):
                return Child('fail', re.sub(r'\s+', '_', name))
        return Child('fail', None)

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
        self.available = {}
        self.units = {}
        self.unit_pass = {}
        self.unit_excluded = set()
        self.blocked = False
        self.lock = threading.Lock()

    def prepare(self, worker, sources):
        for test in sorted({test for path in sources for test in self.relevant[path]}):
            if worker.run_test(test, self.timeout).kind != 'pass':
                self.excluded.add(test)
        for path in sorted(sources):
            remaining = [test for test in self.relevant[path] if test not in self.excluded]
            if not remaining:
                continue
            worker.write(path, neutral(sources[path].data))
            try:
                for test in remaining:
                    if worker.run_test(test, self.timeout).kind != 'pass':
                        self.pinned.add((test, path))
            finally:
                worker.write(path, sources[path].data)

    def stage_one(self, worker, mutant):
        tests = [test for test in self.relevant[mutant.path]
                 if test not in self.excluded and (test, mutant.path) not in self.pinned]
        return self.decide(worker, tests, 1)

    def decide(self, worker, tests, stage):
        """Run trusted test modules under the mutant: the first failing test kills, a break at import errors."""
        errored = False
        for test in tests:
            result = worker.run_test(test, self.timeout)
            if result.kind == 'pass':
                continue
            if result.kind == 'timeout':
                return Outcome('timeout', None, None)
            if result.first_failure:
                return Outcome('killed', stage, '%s::%s' % (test, result.first_failure))
            errored = True
        return Outcome('error' if errored else 'survived', None, None)

    def trusted_families(self, worker, mutant, mutated):
        """Return the families that pass on the unmutated copy and on the neutral mutant, or None.

        None means stage 2 is unavailable for the path: the runner failed, or it failed with no trusted family.
        """
        with self.lock:
            path = mutant.path
            if path not in self.available:
                worker.write(path, mutant.source.data)
                try:
                    runs = [worker.run_suites(path, self.stage2_timeout)]
                    if runs[0][0] in ('pass', 'failed'):
                        worker.write(path, neutral(mutant.source.data))
                        runs.append(worker.run_suites(path, self.stage2_timeout))
                finally:
                    worker.write(path, mutated)
                seen = {name for _, families in runs for name in families}
                trusted = {name for name in seen if all(families.get(name) for _, families in runs)}
                sound = len(runs) == 2 and all(kind in ('pass', 'failed') for kind, _ in runs)
                failed = any(kind == 'failed' for kind, _ in runs)
                self.available[path] = trusted if sound and (trusted or not failed) else None
                if sound:
                    self.excluded_families.update((name, path) for name in seen - trusted)
                if sound and self.available[path] is None:
                    self.units[path] = self.trusted_units(worker, mutant, mutated, seen - trusted)
            if self.available[path] is None and not self.units.get(path):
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
        try:
            for name in modules:
                if name not in self.unit_pass:
                    self.unit_pass[name] = worker.run_test(name, self.timeout).kind == 'pass'
            worker.write(path, neutral(mutant.source.data))
            steady = [name for name in modules
                      if self.unit_pass[name] and worker.run_test(name, self.timeout).kind == 'pass']
        finally:
            worker.write(path, mutated)
        self.unit_excluded.update((name, path) for name in modules if name not in steady)
        return steady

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
                kind, families = worker.run_suites(mutant.path, self.stage2_timeout)
                failing = {name for name, passed in families.items() if not passed}
                if kind == 'failed' and (not failing or failing & trusted):
                    outcome = Outcome('killed', 2, ','.join(sorted(failing & trusted)) or 'run_suites')
                elif kind in ('timeout', 'error'):
                    outcome = Outcome(kind, None, None)
            elif outcome.status == 'survived' and self.units.get(mutant.path):
                outcome = self.decide(worker, self.units[mutant.path], 2)
            return outcome
        finally:
            worker.write(mutant.path, mutant.source.data)


def run_mutants(context, workers, mutants):
    results = {}
    if len(workers) == 1:
        for mutant in mutants:
            results[mutant.id] = context.evaluate(workers[0], mutant)
        return results
    pending = queue.Queue()
    for mutant in mutants:
        pending.put(mutant)
    failures = []

    def work(worker):
        while not failures:
            try:
                mutant = pending.get_nowait()
            except queue.Empty:
                return
            try:
                results[mutant.id] = context.evaluate(worker, mutant)
            except BaseException as error:
                failures.append(error)
                return

    threads = [threading.Thread(target=work, args=(worker,)) for worker in workers]
    for thread in threads:
        thread.start()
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
    result.add_argument('--timeout', type=positive_number, default=120)
    result.add_argument('--stage2-timeout', type=positive_number, default=STAGE2_TIMEOUT)
    result.add_argument('--workers', type=positive_integer, default=1)
    result.add_argument('--max-mutants', type=positive_integer)
    result.add_argument('--sample', type=positive_integer)
    result.add_argument('--seed', type=int, default=0)
    result.add_argument('--keep-copy', action='store_true')
    return result


def execute(args):
    repo = os.path.abspath(args.repo)
    if args.max_mutants and args.sample:
        raise ToolError('--max-mutants and --sample cannot be combined')
    index_file = index_path(repo)
    index_before = read_bytes(index_file)
    justifications = load_justifications(args.justifications) if args.justifications else []
    temporary = os.path.realpath(tempfile.gettempdir())
    if inside(temporary, repo):
        raise ToolError('TMPDIR resolves inside the repository')
    commit = helper.resolve_base(repo, args.base)
    entries = tracked_entries(repo)
    relevance = load_relevance(repo, entries)
    reserved = sum(1 for path in entries if helper.is_reserved(path))
    entries = {path: mode for path, mode in entries.items() if not helper.is_reserved(path)}
    state_before = checkout_state(repo, sorted(entries))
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
    candidates = {}
    for path in helper.tracked_python_files(repo):
        if is_candidate(path):
            text = read_bytes(os.path.join(repo, path))
            if text is not None:
                candidates[path] = text
    relevant = select_tests(sources, candidates, relevance)
    context = Context(relevant, args.timeout, args.stage2_timeout, entries)
    workers = []
    try:
        for _ in range(max(1, min(args.workers, len(mutants)))):
            workers.append(Worker(temporary, repo, entries))
        context.prepare(workers[0], sources)
        results = run_mutants(context, workers, mutants)
        if checkout_state(repo, sorted(entries)) != state_before or read_bytes(index_file) != index_before:
            raise ToolError('the checkout changed during the run')
        lines = report(args, repo, commit, workers, reserved, skipped, context, mutants, results,
                       everything, justifications, reasons)
    finally:
        if not args.keep_copy:
            for worker in workers:
                worker.remove()
    return lines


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
    except (ToolError, helper.BaseError, OSError) as error:
        print('error: ' + one_line(error), file=sys.stderr)
        return 2
    sys.stdout.write('\n'.join(lines) + '\n')
    sys.stdout.flush()
    return code


if __name__ == '__main__':
    sys.exit(main())
