"""Check the closure evidence of one task before its board row is set to Complete.

Usage, from the repository root:

    python3 -I <skill>/scripts/closure_check.py --task <task id> [--results <results.json> [--changed <path> ...]] <slug>

It reads docs/plans/<slug>/ and the files named by --changed, writes nothing there, and prints one line per finding:

    closure_check:refused:<code>:<detail>    the closure is not ready
    closure_check:note:<code>:<detail>       a lifecycle gap; advisory, never refuses
    closure_check:ready:<task>               last line, only when nothing was refused

Refusals come in four groups, in this order: the task's report (a receipt line, a brief hash equal to the
brief), the suite results (bound to the bytes of the changed files, covering every selected family; only
with --results, else a `no-results` note says they were not checked), lint
rows 14 and 17 run on a disposable copy whose board shows the task Complete, and the task's role and task
scratch that the workspace's scratch record still shows on disk. Exit 0 when ready, 1 when refused,
2 on a usage error (one `closure_check: ` line on stderr).
"""
import argparse
import functools
import hashlib
import json
import os
import posixpath
import re
import shutil
import signal
import subprocess
import sys
import tempfile

SLUG = re.compile(r'[a-z0-9][a-z0-9.-]*')
TASK = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]*')
SCRATCH_RECORD = 'scratch-record'
SCRATCH_SCHEMA = 'tackle-scratch/1'
SCRATCH_LIFETIMES = ('role', 'task')
SCRATCH_DONE = ('removed', 'residue')
HASH = r'([0-9a-f]{64})'
BRIEF_LINE = re.compile(r'\*\*Brief sha256\*\*: ' + HASH)
ERRATUM_LINE = re.compile(r'\*\*Brief erratum\*\*: D-[0-9]+ · sha256 ' + HASH)
REMAINS_LINE = '**Remains**:'
FENCE_CHARACTERS = '`~'
FENCE_LENGTH = 3
CELL_SPLIT = re.compile(r'(?<!\\)\|')
INNER = slice(1, -1)
WORKSPACE_FILES = ('plan.md', 'AGENTS.md', 'task-board.md', 'decisions.md', 'history.md', 'history-archive.md')
WORKSPACE_DIRECTORIES = ('reports', 'tasks')
LINT_ROWS = (14, 17)
LINT_TIMEOUT = 300
READ = dict(encoding='utf-8', errors='replace')
POPEN = dict(stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
COPY = dict(symlinks=True, ignore=shutil.ignore_patterns('heldout'))
REMOVE = functools.partial(shutil.rmtree, ignore_errors=True)
TEMP_PREFIX = 'closure-check-'
USAGE_PREFIX = 'closure_check: '
NO_HASH = 'the report has no **Brief sha256** line'
NO_REMAINS = 'the report has no **Remains**: line'
NO_BRIEF_CELL = 'the board names no brief file under tasks/'
NOT_JSON = 'the results file is not JSON'
NO_SELECTION = 'the results have no selection.changed and selection.selected'
NOT_BOUND = 'the results have no changed_sha256; rerun the selection'
NOT_PASSED = 'the results say passed is not true'
BAD_TASK = '--task is required and must be a task id'
BAD_RESULTS = '--results needs a file, and --changed needs --results'
NO_RESULTS = 'no --results; suite results were not checked, so check them in the task records'
BAD_SLUG = 'invalid slug %r'
BAD_PATH = 'invalid changed path: %r'
NO_BOARD = 'no board at %s/task-board.md'
NO_ROW = 'no-board-row: %s is not on the board'


class UsageError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise UsageError(message)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def fence_marker(line):
    """The run of backticks or tildes that starts the stripped line, when it is at least three long; else ''."""
    text = line.lstrip()
    character = text[:1]
    if not character or character not in FENCE_CHARACTERS:
        return ''
    run = len(text) - len(text.lstrip(character))
    return text[:run] if run >= FENCE_LENGTH else ''


def unfenced(lines):
    """Pair each line with whether it lies outside every fenced code block.

    A marker opens a block. Inside it only a marker of the opener's character and at least the opener's length
    closes it, as lint rows 14 and 17 close one; both marker lines count as fenced.
    """
    opener = ''
    for line in lines:
        marker = fence_marker(line)
        if opener:
            if marker[:1] == opener[:1] and len(marker) >= len(opener):
                opener = ''
            yield line, False
        elif marker:
            opener = marker
            yield line, False
        else:
            yield line, True


def outside_fences(text):
    """The lines of text that are not inside a fenced code block."""
    return (line for line, outside in unfenced(text.splitlines()) if outside)


def cells_of(line):
    return [cell.strip() for cell in CELL_SPLIT.split(line)[INNER]]


def tables(text):
    """Group rows by their header: a new header starts after any non-table line."""
    header = None
    for line in outside_fences(text):
        if not line.startswith('|'):
            header = None
            continue
        cells = cells_of(line)
        if header is None:
            header = cells
        else:
            yield header, cells


def bare(cell):
    return re.sub(r'[`*\s]', '', cell)


def board_row(text, task):
    """The (brief cell, status column index, raw line index) of the task's board row, or None."""
    header = None
    for index, (line, outside) in enumerate(unfenced(text.split('\n'))):
        if not outside or not line.startswith('|'):
            continue
        cells = cells_of(line)
        if header is None:
            if 'Task' in cells and 'Brief' in cells and 'Status' in cells:
                header = cells
            continue
        if len(cells) == len(header) and bare(cells[header.index('Task')]) == task:
            return bare(cells[header.index('Brief')]), header.index('Status'), index
    return None


def complete_copy(text, status_column, index):
    """The board text with the Status cell of line `index` set to Complete."""
    lines = text.split('\n')
    parts = CELL_SPLIT.split(lines[index])
    parts[status_column + 1] = ' Complete '
    lines[index] = '|'.join(parts)
    return '\n'.join(lines)


def check_report(workspace, task, brief):
    """Refusals of group C-a."""
    refusals = []
    path = os.path.join(workspace, 'reports', task + '-report.md')
    try:
        with open(path, **READ) as handle:
            lines = list(outside_fences(handle.read()))
    except OSError:
        return [('no-report', path)]
    recorded = erratum = None
    remains = False
    for line in lines:
        match = BRIEF_LINE.fullmatch(line)
        if match:
            recorded = match[1]
        match = ERRATUM_LINE.fullmatch(line)
        if match:
            erratum = match[1]
        if line.startswith(REMAINS_LINE):
            remains = True
    expected = erratum or recorded
    if expected is None:
        refusals.append(('no-brief-sha256', NO_HASH))
    elif brief is None:
        refusals.append(('no-brief', NO_BRIEF_CELL))
    else:
        try:
            with open(os.path.join(workspace, brief), 'rb') as handle:
                actual = sha256(handle.read())
        except OSError:
            refusals.append(('no-brief', brief))
        else:
            if actual != expected:
                refusals.append(('brief-sha256-mismatch', 'report %s, brief %s' % (expected, actual)))
    if not remains:
        refusals.append(('no-remains', NO_REMAINS))
    return refusals


def current_digest(path):
    if not os.path.isfile(path):
        return None
    with open(path, 'rb') as handle:
        return sha256(handle.read())


def check_results(results_path, changed, own_report):
    """Refusals of group C-b."""
    try:
        with open(results_path, encoding='utf-8') as handle:
            text = handle.read()
    except OSError:
        return [('results-missing', results_path)]
    try:
        results = json.loads(text)
    except ValueError:
        return [('results-invalid', NOT_JSON)]
    selection = results.get('selection') if isinstance(results, dict) else None
    if not (isinstance(selection, dict) and isinstance(selection.get('changed'), list)
            and isinstance(selection.get('selected'), list)):
        return [('results-invalid', NO_SELECTION)]
    selected = selection['selected']
    scope = results.get('scope')
    if scope == 'dry-run' or (not selected and scope != 'no affected suites'):
        return [('results-scope', str(scope))]
    bound = results.get('changed_sha256')
    if not isinstance(bound, dict):
        return [('results-unbound', NOT_BOUND)]
    refusals = [('results-change-set', path) for path in changed if path not in selection['changed']]
    refusals += [('results-stale', path) for path, value in bound.items()
                 if path != own_report and current_digest(path) != value]
    suites = results.get('suites')
    records = {item.get('path'): item for item in suites if isinstance(item, dict)} if isinstance(suites, list) else {}
    for family in selected:
        if family not in records:
            refusals.append(('suite-missing', str(family)))
        elif records[family].get('passed') is not True:
            refusals.append(('suite-failed', str(family)))
    if selected and results.get('passed') is not True:
        refusals.append(('results-failed', NOT_PASSED))
    return refusals


def run_row(number, directory, slug, lint):
    """Run lint row `number` in `directory`; return its first output line, 'timeout', or None when silent."""
    process = subprocess.Popen([sys.executable, '-I', lint, '--row', str(number), slug], cwd=directory, **POPEN)
    try:
        out, err = process.communicate(timeout=LINT_TIMEOUT)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        process.communicate()
        return 'timeout'
    if process.returncode == 0 and not out and not err:
        return None
    text = (out or err).decode(**READ).strip()
    return text.splitlines()[0] if text else 'exit %d' % process.returncode


def check_lint(workspace, slug, board_text, status_column, index):
    """Refusals of group C-c: rows 14 and 17 on a copy whose board shows the task Complete."""
    lint = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'lint.py')
    root = tempfile.mkdtemp(prefix=TEMP_PREFIX)
    try:
        copy = os.path.join(root, 'docs', 'plans', slug)
        os.makedirs(copy)
        for name in WORKSPACE_FILES:
            if os.path.isfile(os.path.join(workspace, name)):
                shutil.copy2(os.path.join(workspace, name), os.path.join(copy, name))
        for name in WORKSPACE_DIRECTORIES:
            if os.path.isdir(os.path.join(workspace, name)):
                shutil.copytree(os.path.join(workspace, name), os.path.join(copy, name), **COPY)
        with open(os.path.join(copy, 'task-board.md'), 'w', encoding='utf-8', newline='') as handle:
            handle.write(complete_copy(board_text, status_column, index))
        refusals = []
        for number in LINT_ROWS:
            finding = run_row(number, root, slug, lint)
            if finding is not None:
                refusals.append(('lint-row-%d' % number, finding))
        return refusals
    finally:
        REMOVE(root)


def check_scratch(workspace, task):
    """Refusals of group C-e: role or task scratch of the task that the scratch record still shows on disk."""
    directory = os.path.join(workspace, SCRATCH_RECORD)
    if not os.path.lexists(directory):
        return []
    if os.path.islink(directory) or not os.path.isdir(directory):
        return [('scratch-record-invalid', SCRATCH_RECORD)]
    left, refusals = [], []
    for name in sorted(os.listdir(directory)):
        if name.startswith('.') or not name.endswith('.json'):
            continue
        try:
            with open(os.path.join(directory, name), encoding='utf-8') as handle:
                entry = json.load(handle)
            if entry['schema'] != SCRATCH_SCHEMA or not isinstance(entry['path'], str):
                raise ValueError(name)
            path, state = entry['path'], entry['state']
            mine = entry['task'] == task and entry['lifetime'] in SCRATCH_LIFETIMES
        except (OSError, ValueError, KeyError, TypeError):
            refusals.append(('scratch-record-invalid', name))
            continue
        if mine and state not in SCRATCH_DONE and os.path.lexists(path):
            left.append(('scratch-left', path))
    return refusals + sorted(left)


def check_usage(workspace, task):
    """Advisory notes of group C-d; the usage policy never gates closure."""
    try:
        with open(os.path.join(workspace, 'resource-usage.md'), **READ) as handle:
            text = handle.read()
    except OSError:
        return [('no-ledger', workspace)]
    started, closed, finished = [], set(), False
    for header, cells in tables(text):
        if 'Run ID' not in header or 'Event' not in header or 'Task' not in header or len(cells) != len(header):
            continue
        row = dict(zip(header, cells))
        if row['Task'] != task:
            continue
        if row['Event'] == 'start':
            started.append(row['Run ID'])
        elif row['Event'] in ('finish', 'observe-incomplete'):
            closed.add(row['Run ID'])
            finished = finished or row['Event'] == 'finish'
    notes = [] if finished else [('no-finish-row', task)]
    return notes + [('open-run', run) for run in started if run not in closed]


def normalise(path):
    parts = path.replace('\\', '/').split('/')
    if not path or path.startswith(('/', '\\')) or '..' in parts or '\0' in path:
        raise UsageError(BAD_PATH % path)
    return posixpath.normpath(path.replace('\\', '/'))


def parse(argv):
    parser = Parser(add_help=False)
    parser.add_argument('--task')
    parser.add_argument('--results')
    parser.add_argument('--changed', nargs='*', action='append', default=[])
    parser.add_argument('slug', nargs='?')
    args = parser.parse_args(argv)
    changed = [path for group in args.changed for path in group]
    slug = args.slug
    if slug is None and changed:
        slug = changed.pop()
    if not args.task or not TASK.fullmatch(args.task):
        raise UsageError(BAD_TASK)
    if args.results == '' or (changed and args.results is None):
        raise UsageError(BAD_RESULTS)
    if not slug or not SLUG.fullmatch(slug):
        raise UsageError(BAD_SLUG % slug)
    return args.task, args.results, list(dict.fromkeys(normalise(path) for path in changed)), slug


def main(argv):
    try:
        task, results, changed, slug = parse(argv)
        workspace = os.path.join('docs', 'plans', slug)
        try:
            with open(os.path.join(workspace, 'task-board.md'), encoding='utf-8', newline='') as handle:
                board_text = handle.read()
        except OSError:
            raise UsageError(NO_BOARD % workspace)
        row = board_row(board_text, task)
        if row is None:
            raise UsageError(NO_ROW % task)
    except UsageError as error:
        print('%s%s' % (USAGE_PREFIX, error), file=sys.stderr)
        return 2
    brief, status_column, index = row
    own_report = '%s/reports/%s-report.md' % (workspace.replace(os.sep, '/'), task)
    refusals = check_report(workspace, task, brief if re.fullmatch(r'tasks/[^/]+\.md', brief) else None)
    notes = []
    if results is None:
        notes.append(('no-results', NO_RESULTS))
    else:
        refusals += check_results(results, changed, own_report)
    refusals += check_lint(workspace, slug, board_text, status_column, index)
    refusals += check_scratch(workspace, task)
    for code, detail in refusals:
        print('closure_check:refused:%s:%s' % (code, detail))
    for code, detail in notes + check_usage(workspace, task):
        print('closure_check:note:%s:%s' % (code, detail))
    if not refusals:
        print('closure_check:ready:%s' % task)
    return int(bool(refusals))


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
