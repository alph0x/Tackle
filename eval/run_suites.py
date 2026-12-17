"""Development-only strict suite registry; retained raw outcomes, no model calls."""
from __future__ import annotations

import argparse
import collections
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
from pathlib import Path
import os
import platform
import queue
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time


def digest(data):
    return hashlib.sha256(data).hexdigest()


def changed_digests(root, paths):
    """Map each changed path to the sha256 of its bytes now, or None when no file exists there."""
    return {path: digest((root / path).read_bytes()) if (root / path).is_file() else None for path in paths}


def awk_coverage(stdout):
    marker = b'TACKLE_AWK_COVERAGE='
    values = [line[len(marker):] for line in stdout.splitlines() if line.startswith(marker)]
    if len(values) != 1:
        raise ValueError('lint rows must emit exactly one TACKLE_AWK_COVERAGE record')
    coverage = json.loads(values[0])
    if (not isinstance(coverage, dict)
            or coverage.get('system_status') not in ('executed', 'missing')
            or not isinstance(coverage.get('host_executed'), list)
            or not isinstance(coverage.get('host_missing'), list)):
        raise ValueError('invalid TACKLE_AWK_COVERAGE record')
    return coverage


def stamp():
    return datetime.now(timezone.utc).isoformat()


def safe_path(root, relative):
    path = Path(relative)
    if path.is_absolute() or '..' in path.parts or not path.parts or path.parts[0] != 'eval':
        raise ValueError('registry path must remain inside eval: ' + str(relative))
    result = root / path
    if result.is_symlink() or not result.resolve().is_relative_to((root / 'eval').resolve()):
        raise ValueError('registry path escapes eval: ' + str(relative))
    return result


def validate(root, manifest):
    if manifest.get('version') != 1 or not manifest.get('suites'):
        raise ValueError('missing nonempty version 1 suite registry')
    excluded = []
    for relative in manifest.get('excluded_directories', []):
        if relative not in ('eval/scenarios', 'eval/scratch', 'eval/runs') and Path(relative).name != 'fixtures':
            raise ValueError('only explicit synthetic fixture or trial-output trees may be excluded')
        excluded.append(safe_path(root, relative))
    expected, paths = set(), set()
    tracked = None
    for suite in manifest['suites']:
        directory = safe_path(root, suite['path'])
        if not directory.is_dir() or suite['path'] in paths:
            raise ValueError('missing or duplicate suite: ' + suite['path'])
        paths.add(suite['path'])
        if 'source' in suite:
            source = suite['source']
            if not isinstance(source, str) or not source:
                raise ValueError('invalid suite source: ' + repr(source))
            relative = Path(source)
            if relative.is_absolute() or '..' in relative.parts:
                raise ValueError('suite source must remain inside repository: ' + source)
            candidate = root / relative
            if not candidate.resolve().is_relative_to(root.resolve()):
                raise ValueError('suite source escapes repository: ' + source)
            if tracked is None:
                output = subprocess.check_output(
                    ['git', 'ls-files', '--cached', '-z'], cwd=root)
                tracked = {entry.decode('utf-8', 'surrogateescape')
                           for entry in output.split(b'\0') if entry}
            name = relative.as_posix()
            prefix = '' if not relative.parts else name.rstrip('/') + '/'
            if candidate.is_file():
                valid_source = name in tracked
            elif candidate.is_dir():
                valid_source = any(
                    item.startswith(prefix)
                    and (root / item).is_file()
                    and (root / item).resolve().is_relative_to(root.resolve())
                    for item in tracked)
            else:
                valid_source = False
            if not valid_source:
                raise ValueError('suite source has no tracked inputs: ' + source)
        if not suite.get('files') or type(suite.get('tests')) is not int or suite['tests'] <= 0:
            raise ValueError('suite needs explicit files and positive expected test count')
        if 'serial' in suite and suite['serial'] is not True:
            raise ValueError('invalid serial flag: ' + suite['path'])
        for filename in suite['files']:
            if Path(filename).name != filename or not filename.startswith('test_') or not filename.endswith('.py'):
                raise ValueError('invalid test filename: ' + filename)
            path = directory / filename
            if not path.is_file() or path.is_symlink() or path in expected:
                raise ValueError('missing, symlinked or duplicated test: ' + str(path))
            if any(path.is_relative_to(exclusion) for exclusion in excluded):
                raise ValueError('registered test is excluded: ' + str(path))
            expected.add(path)
    actual = {path for path in (root / 'eval').rglob('test_*.py')
              if not any(path.is_relative_to(exclusion) for exclusion in excluded)}
    if actual != expected:
        raise ValueError('test inventory mismatch: unregistered=' + repr(sorted(str(p.relative_to(root)) for p in actual - expected))
                         + '; missing=' + repr(sorted(str(p.relative_to(root)) for p in expected - actual)))
    return expected


def plan(root, manifest, *, changed=None, phase='development', manifest_baseline=None,
         manifest_baseline_path=None, manifest_baseline_sha256=None):
    root = root.resolve()
    validate(root, manifest)
    spec = importlib.util.spec_from_file_location('check_selection', Path(__file__).with_name('check_selection.py'))
    selection = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(selection)
    return selection.select(root, manifest, changed, phase, manifest_baseline=manifest_baseline,
                            manifest_baseline_path=manifest_baseline_path,
                            manifest_baseline_sha256=manifest_baseline_sha256)


class Interrupted(BaseException):
    def __init__(self, number):
        super().__init__(number)
        self.number = number


def raise_interrupt(number, frame):
    raise Interrupted(number)


def remove_tree(path):
    try:
        os.chmod(path, stat.S_IMODE(os.lstat(path).st_mode) | stat.S_IRWXU)
        for top, names, _ in os.walk(path):
            for name in names:
                inner = os.path.join(top, name)
                if not os.path.islink(inner):
                    os.chmod(inner, stat.S_IMODE(os.lstat(inner).st_mode) | stat.S_IRWXU)
    except OSError:
        pass
    shutil.rmtree(path, ignore_errors=True)


def stop_children(running):
    for process, _ in running.values():
        if process.poll() is None:
            process.terminate()
    deadline = time.monotonic() + 10
    for process, _ in running.values():
        try:
            process.wait(timeout=max(0, deadline - time.monotonic()))
        except subprocess.TimeoutExpired:
            pass
    for process, watcher in running.values():
        if process.poll() is None:
            process.kill()
        process.wait()
        watcher.join(10)


def run_families(root, selected, output, jobs):
    """Run the selected families with at most jobs at once; serial families run alone first."""
    records = [None] * len(selected)
    running = {}
    finished = queue.Queue()
    printed = 0
    run_dir = Path(tempfile.mkdtemp(prefix='run-suites-', dir=os.path.realpath(tempfile.gettempdir())))
    previous, interrupted = {}, None

    def launch(index):
        name = selected[index]['path'].removeprefix('eval/').replace('/', '-')
        area = run_dir / name
        area.mkdir()
        command = [sys.executable, '-B', '-m', 'unittest', 'discover', '-s', selected[index]['path'], '-p', 'test_*.py', '-v']
        start = stamp()
        process = subprocess.Popen(command, cwd=root, env=dict(os.environ, TMPDIR=str(area)),
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)

        def watch():
            stdout, stderr = process.communicate()
            finished.put((index, command, start, stamp(), stdout, stderr))
        watcher = threading.Thread(target=watch, daemon=True)
        running[index] = (process, watcher)
        watcher.start()

    def complete(item):
        index, command, start, end, stdout, stderr = item
        process, watcher = running.pop(index)
        watcher.join()
        suite = selected[index]
        name = suite['path'].removeprefix('eval/').replace('/', '-')
        remove_tree(run_dir / name)
        matches = re.findall(rb'^Ran (\d+) tests? in ', stderr, re.M)
        count = int(matches[-1]) if matches else 0
        skipped = re.search(rb'\bskipped=(\d+)', stderr)
        skipped_count = int(skipped[1]) if skipped else 0
        record = dict(path=suite['path'], command=command, cwd=str(root), start=start, end=end,
                      exit=process.returncode, tests=count, expected_tests=suite['tests'], skipped=skipped_count,
                      passed=process.returncode == 0 and count == suite['tests'] and count > 0 and skipped_count == 0)
        for stream, data in (('stdout', stdout), ('stderr', stderr)):
            filename = name + '.' + stream
            (output / filename).write_bytes(data)
            record[stream] = filename
            record[stream + '_sha256'] = digest(data)
        if suite['path'] == 'eval/tests/product/lint/rows' or b'TACKLE_AWK_COVERAGE=' in stdout:
            try:
                record['awk_coverage'] = dict(awk_coverage(stdout), stdout=record['stdout'])
            except (ValueError, json.JSONDecodeError) as error:
                record['passed'] = False
                record['awk_coverage_error'] = str(error)
        records[index] = record

    def report_ready():
        nonlocal printed
        while printed < len(records) and records[printed] is not None:
            record = records[printed]
            printed += 1
            print(record['stdout'].removesuffix('.stdout'), 'PASS' if record['passed'] else 'FAIL',
                  'tests=' + str(record['tests']), 'expected=' + str(record['expected_tests']), flush=True)
            if 'awk_coverage' in record:
                coverage = record['awk_coverage']
                print('awk coverage system=' + coverage['system_status']
                      + ' host-executed=' + ','.join(coverage['host_executed'])
                      + ' host-missing=' + ','.join(coverage['host_missing'])
                      + ' stdout=' + coverage['stdout'], flush=True)

    indexes = list(range(len(selected)))
    if jobs == 1:
        phases = [(indexes, 1)]
    else:
        alone = [index for index in indexes if selected[index].get('serial')]
        rest = sorted((index for index in indexes if index not in alone), key=lambda index: -selected[index]['tests'])
        phases = [([index], 1) for index in alone] + [(rest, jobs)]
    try:
        try:
            if threading.current_thread() is threading.main_thread():
                for number in (signal.SIGINT, signal.SIGTERM):
                    previous[number] = signal.signal(number, raise_interrupt)
            for order, limit in phases:
                waiting = collections.deque(order)
                while waiting or running:
                    while waiting and len(running) < limit:
                        launch(waiting.popleft())
                    complete(finished.get())
                    report_ready()
        except BaseException as error:
            for number in previous:
                signal.signal(number, signal.SIG_IGN)
            stop_children(running)
            if not isinstance(error, Interrupted):
                raise
            interrupted = error.number
    finally:
        remove_tree(run_dir)
        for number, handler in previous.items():
            signal.signal(number, handler)
    if interrupted is not None:
        raise SystemExit(128 + interrupted)
    return records


def run(root, manifest, output, *, changed=None, phase='development', dry_run=False, jobs=1,
        manifest_baseline=None, manifest_baseline_path=None, manifest_baseline_sha256=None):
    root = root.resolve()
    selection = plan(root, manifest, changed=changed, phase=phase, manifest_baseline=manifest_baseline,
                     manifest_baseline_path=manifest_baseline_path,
                     manifest_baseline_sha256=manifest_baseline_sha256)
    changed_sha256 = changed_digests(root, selection['changed'])
    baseline_inputs = {}
    if manifest_baseline_path is not None and manifest_baseline_sha256 is not None:
        baseline_inputs[str(manifest_baseline_path)] = manifest_baseline_sha256
    files = {root / suite['path'] / filename for suite in manifest['suites'] for filename in suite['files']}
    files.update(path for path in (Path(__file__).resolve(), Path(__file__).with_name('check_selection.py'),
                                  root / 'eval/check-selection.json') if path.is_file())
    output.mkdir(parents=True, exist_ok=False)
    if dry_run or not selection['selected']:
        report = dict(passed=None, tests=0, suites=[], selection=selection,
                      complete=False, registered_tests=selection['registered_tests'],
                      scope='dry-run' if dry_run else 'no affected suites', inputs=baseline_inputs,
                      changed_sha256=changed_sha256)
        (output / 'results.json').write_text(json.dumps(report, indent=2) + '\n')
        print(json.dumps(report, indent=2), flush=True)
        return report
    selected = [suite for suite in manifest['suites'] if suite['path'] in selection['selected']]
    results = run_families(root, selected, output, jobs)
    inputs = {str(path.relative_to(root)) if path.is_relative_to(root) else str(path):
              digest(path.read_bytes()) for path in sorted(files)}
    inputs.update(baseline_inputs)
    report = dict(passed=all(item['passed'] for item in results), tests=sum(item['tests'] for item in results),
                  complete=selection['complete'], registered_tests=selection['registered_tests'], selection=selection,
                  scope='complete registry' if selection['complete'] else 'selected families only',
                  runtime=platform.platform(), python=platform.python_version(),
                  registry_sha256=digest(json.dumps(manifest, sort_keys=True).encode()),
                  inputs=inputs, suites=results, changed_sha256=changed_sha256)
    (output / 'results.json').write_text(json.dumps(report, indent=2) + '\n')
    return report


RECOUNT_CHILD = '''import json, sys, unittest
suite = unittest.TestLoader().discover(sys.argv[1], pattern='test_*.py')
def failed(tests):
    return sum(failed(test) if isinstance(test, unittest.TestSuite) else type(test).__name__ == '_FailedTest' for test in tests)
print()
print('TACKLE_RECOUNT=' + json.dumps([suite.countTestCases(), failed(suite)]))
'''


def discovered_counts(root, path):
    """Return (tests, loader errors) from discovery alone in a fresh child, or (None, None) when it gave no result."""
    with tempfile.TemporaryDirectory(prefix='recount-') as area:
        child = subprocess.run([sys.executable, '-B', '-c', RECOUNT_CHILD, path], cwd=root,
                               env=dict(os.environ, TMPDIR=area), capture_output=True)
    matches = re.findall(rb'^TACKLE_RECOUNT=\[(\d+), (\d+)\]$', child.stdout, re.M)
    return (int(matches[-1][0]), int(matches[-1][1])) if child.returncode == 0 and matches else (None, None)


def recount(root, manifest, output, *, changed=None, phase='development',
            manifest_baseline=None, manifest_baseline_path=None, manifest_baseline_sha256=None):
    """Compare each selected family's discovered test count with its registered count; no test runs."""
    root = root.resolve()
    selection = plan(root, manifest, changed=changed, phase=phase, manifest_baseline=manifest_baseline,
                     manifest_baseline_path=manifest_baseline_path,
                     manifest_baseline_sha256=manifest_baseline_sha256)
    output.mkdir(parents=True, exist_ok=False)
    results = []
    for suite in manifest['suites']:
        if suite['path'] in selection['selected']:
            found, errors = discovered_counts(root, suite['path'])
            matched = found == suite['tests'] and errors == 0
            results.append(dict(path=suite['path'], discovered=found, expected=suite['tests'],
                                loader_errors=errors, matched=matched))
            print(suite['path'], 'MATCH' if matched else 'DIFF', 'discovered=' + str(found),
                  'expected=' + str(suite['tests']), 'loader_errors=' + str(errors), flush=True)
    report = dict(passed=all(item['matched'] for item in results) if results else None,
                  tests=sum(item['discovered'] or 0 for item in results), suites=results, selection=selection,
                  complete=selection['complete'], registered_tests=selection['registered_tests'],
                  scope='recount' if results else 'no affected suites')
    (output / 'results.json').write_text(json.dumps(report, indent=2) + '\n')
    if not results:
        print(json.dumps(report, indent=2), flush=True)
    return report


def positive_integer(text):
    try:
        value = int(text)
    except ValueError:
        value = 0
    if value < 1:
        raise argparse.ArgumentTypeError('must be a positive integer: ' + text)
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--manifest', type=Path)
    parser.add_argument('--manifest-baseline', type=Path,
                        help='Explicit baseline registry JSON; requires --manifest-baseline-sha256')
    parser.add_argument('--manifest-baseline-sha256',
                        help='Expected lowercase SHA-256 of the exact baseline bytes')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--changed', action='append', help='Repository-relative changed path; repeat for the full change set')
    parser.add_argument('--phase', choices=['development', 'integration', 'release'], default='development')
    parser.add_argument('--jobs', type=positive_integer, default=1,
                        help='Families to run at once; serial families run alone (default 1)')
    parser.add_argument('--dry-run', action='store_true', help='Validate and explain selection without executing tests')
    parser.add_argument('--recount', action='store_true',
                        help="Compare each selected family's discovered test count with its registered count; "
                             'no test runs and nothing is written to the registry')
    args = parser.parse_args()
    if args.recount and args.dry_run:
        parser.error('--recount and --dry-run are mutually exclusive')
    manifest = args.manifest or args.root / 'eval/suite-manifest.json'
    try:
        if (args.manifest_baseline is None) != (args.manifest_baseline_sha256 is None):
            raise ValueError('--manifest-baseline and --manifest-baseline-sha256 must be supplied together')
        baseline = baseline_sha256 = None
        if args.manifest_baseline is not None:
            if not args.manifest_baseline.is_absolute():
                raise ValueError('--manifest-baseline must be an absolute path')
            if not re.fullmatch(r'[0-9a-f]{64}', args.manifest_baseline_sha256):
                raise ValueError('--manifest-baseline-sha256 must be 64 lowercase hexadecimal characters')
            baseline_bytes = args.manifest_baseline.read_bytes()
            baseline_sha256 = digest(baseline_bytes)
            if baseline_sha256 != args.manifest_baseline_sha256:
                raise ValueError('manifest baseline SHA-256 does not match supplied digest')
            baseline = json.loads(baseline_bytes)
        options = dict(changed=args.changed, phase=args.phase, manifest_baseline=baseline,
                       manifest_baseline_path=args.manifest_baseline, manifest_baseline_sha256=baseline_sha256)
        registry = json.loads(manifest.read_text())
        if args.recount:
            report = recount(args.root, registry, args.output, **options)
        else:
            report = run(args.root, registry, args.output, dry_run=args.dry_run, jobs=args.jobs, **options)
    except (ValueError, KeyError, OSError) as error:
        message = 'suite discovery rejected: ' + str(error) + '\n'
        if not args.output.exists():
            args.output.mkdir(parents=True)
            (args.output / 'discovery.stderr').write_text(message)
            (args.output / 'results.json').write_text(json.dumps({
                'passed': False, 'phase': 'discovery', 'tests': 0, 'error': str(error),
                'command': [sys.executable] + sys.argv, 'cwd': str(Path.cwd()),
                'stderr': 'discovery.stderr', 'exit': 2}, indent=2) + '\n')
        parser.exit(2, message)
    raise SystemExit(0 if report['passed'] is not False else 1)


if __name__ == '__main__':
    main()
