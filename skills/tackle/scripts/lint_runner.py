import ast
import hashlib
import math
import re
from pathlib import Path
import json
import subprocess
import sys
import tempfile


def canonical_rows(source, expected_sha256, slug):
    """Compile the row programs that scripts/lint.py holds as ROW_NN constants, without running it."""
    if hashlib.sha256(source).hexdigest() != expected_sha256:
        raise ValueError('canonical source revision changed')
    if not re.fullmatch(r'[a-z0-9][a-z0-9.-]*', slug):
        raise ValueError('invalid slug')
    try:
        tree = ast.parse(source.decode('utf-8'))
    except SyntaxError:
        raise ValueError('malformed row source') from None
    rows = {}
    for node in tree.body:
        if not (isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)
                and re.fullmatch(r'ROW_[0-9]+', node.targets[0].id)):
            continue
        number = int(node.targets[0].id[4:])
        if number in rows or not isinstance(node.value, ast.Constant) or type(node.value.value) is not str:
            raise ValueError('duplicate or malformed row')
        command = node.value.value.replace('<slug>', slug).encode('utf-8')
        rows[number] = dict(command=command, command_sha256=hashlib.sha256(command).hexdigest())
    if sorted(rows) != list(range(1, 22)):
        raise ValueError('expected exactly rows 1 through 21')
    return rows


def lint_verdict(row, record, stdout, stderr):
    if row not in range(1, 22):
        raise ValueError('unknown row')
    code = record['child_exit']
    if type(code) is not int or any(type(record.get(key)) is not bool
            for key in ('timeout', 'inputs_stable', 'artifacts_present')):
        return 'ERROR'
    allowed = (0, 1) if row in (5, 6, 11, 15, 16) else (0,)
    if (record['timeout'] or record['launch_error'] or record['signal'] is not None
            or stderr or code not in allowed or not record['inputs_stable']
            or not record['artifacts_present']):
        return 'ERROR'
    if stdout:
        return 'WARN' if row in (8, 13, 15, 20, 21) else 'FAIL'
    if (row == 5 and code != 1) or (row != 5 and row != 15 and code != 0):
        return 'ERROR'
    return 'PASS'


def status_verdict(row, record, stdout, stderr):
    """Verdict of one `lint.py --row N` run, whose exit status is the row's verdict: 0 PASS, 1 FAIL, 3 WARN, 2 ERROR."""
    if row not in range(1, 22):
        raise ValueError('unknown row')
    code = record['child_exit']
    if type(code) is not int or any(type(record.get(key)) is not bool
            for key in ('timeout', 'inputs_stable', 'artifacts_present')):
        return 'ERROR'
    if (record['timeout'] or record['launch_error'] or record['signal'] is not None
            or stderr or not record['inputs_stable'] or not record['artifacts_present']):
        return 'ERROR'
    if not stdout:
        return 'PASS' if code == 0 else 'ERROR'
    if row in (8, 13, 15, 20, 21):
        return 'WARN' if code == 3 else 'ERROR'
    return 'FAIL' if code == 1 else 'ERROR'


def captured_lint_verdict(source, expected_sha256, slug, row, script, record, observation, capture_program=None):
    try:
        if capture_program is not None and record.get('program') != capture_program:
            return 'ERROR'
        if (observation / 'retired.json').exists() or observation.name.startswith('.pending-'):
            return 'ERROR'
        if type(record.get('accepted')) is not bool:
            return 'ERROR'
        expected = canonical_rows(source, expected_sha256, slug)[row]['command']
        if record['argv'] != ['sh', script]:
            return 'ERROR'
        digest = record['inputs_before'][script]
        if not re.fullmatch(r'[0-9a-f]{64}', digest) or record['inputs_after'][script] != digest:
            return 'ERROR'
        actual = (observation / 'blobs' / digest).read_bytes()
        if hashlib.sha256(actual).hexdigest() != digest or actual not in (expected, expected + b'\n'):
            return 'ERROR'
        required = set(record.get('prior_objects', []))
        for key in ('inputs_before', 'inputs_after', 'artifacts', 'prior_records'):
            required.update(record.get(key, {}).values())
        for fingerprint in required:
            if not re.fullmatch(r'[0-9a-f]{64}', fingerprint):
                return 'ERROR'
            if hashlib.sha256((observation / 'blobs' / fingerprint).read_bytes()).hexdigest() != fingerprint:
                return 'ERROR'
        streams = [(observation / name).read_bytes() for name in ['stdout.bin', 'stderr.bin']]
        for name, data in zip(['stdout.bin', 'stderr.bin'], streams):
            if hashlib.sha256(data).hexdigest() != record['streams'][name]:
                return 'ERROR'
        return lint_verdict(row, record, *streams)
    except (KeyError, OSError, ValueError, TypeError):
        return 'ERROR'


def prepare_lint(config_path):
    """Read and validate the whole configuration before any directory is created."""
    root = Path.cwd().resolve()
    trusted_capture_sha256 = '6916733f6f8858212455e08151d08a9eefa86fc79ee0783ed5c0c05ce929bea6'
    trusted_lint_sha256 = '9afb824a6155403578d329ef3cb587eec0812b98a63e4aa31c7273482c4756c5'
    def local(name):
        path = (root / name).resolve()
        path.relative_to(root)
        return path
    config = json.loads(local(config_path).read_text())
    if not isinstance(config, dict):
        raise ValueError('configuration must be a JSON object')
    timeout = config.get('timeout_seconds')
    if (type(timeout) not in (int, float) or timeout <= 0
            or (type(timeout) is float and not math.isfinite(timeout))):
        raise ValueError('timeout_seconds must be a finite positive number')
    if 'source' in config or 'source_sha256' in config:
        raise ValueError('the lint source is the pinned lint.py beside the runner; remove source and source_sha256 from the configuration')
    source = Path(__file__).resolve().with_name('lint.py').read_bytes()
    if hashlib.sha256(source).hexdigest() != trusted_lint_sha256:
        raise ValueError('lint source revision changed')
    rows = canonical_rows(source, trusted_lint_sha256, config['slug'])
    if 'capture_script' in config:
        capture_script = local(config['capture_script'])
    else:
        capture_script = Path(__file__).resolve().with_name('capture.py')
    if hashlib.sha256(capture_script.read_bytes().rstrip(b'\n')).hexdigest() != trusted_capture_sha256:
        raise ValueError('capture script revision changed')
    selected = config.get('rows', list(rows))
    if not selected or len(set(selected)) != len(selected) or any(n not in rows for n in selected):
        raise ValueError('invalid selected rows')
    if not isinstance(config.get('selectors'), list):
        raise ValueError('selectors must be a list of selector objects')
    if 'workspace' in config:
        workspace = local(config['workspace']).resolve()
        if not workspace.is_dir():
            raise ValueError('authorized workspace must already exist')
    else:
        workspace = local(config['destination']).resolve()
    destination = workspace / ('verification-records' if (workspace / 'task-board.md').is_file() else 'evidence')
    destination.resolve().relative_to(workspace)
    return dict(root=root, local=local, config=config, source=source, rows=rows, capture_script=capture_script,
                selected=selected, workspace=workspace, destination=destination,
                trusted_lint_sha256=trusted_lint_sha256)


def run_lint(config_path):
    return execute_lint(prepare_lint(config_path), config_path)


def initiative_verdict(root, slug, number, verdict, batch, timeout):
    if number not in (2, 3, 18) or verdict != 'PASS':
        return verdict

    try:
        if not isinstance(slug, str) or not slug or slug in ('.', '..') or '/' in slug:
            return 'ERROR'

        root = Path(root)
        batch = Path(batch)

        def present_without_following(parts):
            path = root
            for index, part in enumerate(parts):
                path = path / part
                try:
                    info = path.lstat()
                except (FileNotFoundError, NotADirectoryError):
                    return False
                if index == len(parts) - 1:
                    return True
                if info.st_mode & 0o170000 == 0o120000:
                    return True
            return False

        if not (
            present_without_following(('docs', 'plans', slug, 'initiative.json'))
            or present_without_following(('docs', 'plans', '.initiative-transition'))
        ):
            return verdict

        stdout_path = batch / ('initiative-%02d.stdout' % number)
        stderr_path = batch / ('initiative-%02d.stderr' % number)
        with stdout_path.open('wb') as stdout, stderr_path.open('wb') as stderr:
            result = subprocess.run(
                [sys.executable, '-I', str(Path(__file__).with_name('initiative.py')),
                 'docs/plans/' + slug, '--lint'],
                cwd=root,
                stdout=stdout,
                stderr=stderr,
                timeout=timeout,
            )

        output = stdout_path.read_bytes()
        errors = stderr_path.read_bytes()
        if result.returncode == 0 and not output and not errors:
            return 'PASS'
        if result.returncode == 1 and output and not errors:
            return 'FAIL'
        return 'ERROR'
    except (OSError, ValueError, subprocess.SubprocessError):
        return 'ERROR'


def execute_lint(plan, config_path):
    root, local, config, source = plan['root'], plan['local'], plan['config'], plan['source']
    rows, capture_script, selected = plan['rows'], plan['capture_script'], plan['selected']
    workspace, destination, trusted_lint_sha256 = plan['workspace'], plan['destination'], plan['trusted_lint_sha256']
    workspace.mkdir(parents=True, exist_ok=True)
    destination.mkdir(parents=True, exist_ok=True)
    batch = Path(tempfile.mkdtemp(prefix='lint-', dir=destination))
    (batch / 'lint.py').write_bytes(source)
    selectors = list(config['selectors'])
    for path in [config_path, batch / 'lint.py', __file__, capture_script]:
        resolved = (root / path).resolve()
        if root in resolved.parents:
            selectors.append(dict(glob=str(resolved.relative_to(root)), required=True))
    programs = {}
    for label, path in (('lint_runner', Path(__file__)), ('capture', capture_script)):
        resolved = (root / path).resolve()
        if root not in resolved.parents:
            programs[label] = dict(path=str(resolved), sha256=hashlib.sha256(resolved.read_bytes()).hexdigest())
    results = {}
    for number in selected:
        script_path = batch / ('row-%02d.sh' % number)
        script_path.write_bytes(rows[number]['command'])
        script = str(script_path.relative_to(root))
        spec = dict(workspace=str(workspace.relative_to(root)), argv=['sh', script], selectors=selectors, artifacts=[],
                    destination=str((batch / ('row-%02d' % number)).relative_to(root)),
                    timeout_seconds=config['timeout_seconds'])
        spec_path = batch / ('row-%02d.json' % number)
        spec_path.write_text(json.dumps(spec, indent=2))
        result = subprocess.run([sys.executable, '-I', str(capture_script), str(spec_path)],
                                cwd=root, capture_output=True)
        (batch / ('capture-%02d.stdout' % number)).write_bytes(result.stdout)
        (batch / ('capture-%02d.stderr' % number)).write_bytes(result.stderr)
        observation = None
        verdict = 'ERROR'
        try:
            if not result.stdout.strip():
                raise ValueError('missing capture receipt')
            receipt = local(result.stdout.decode().strip())
            receipt.relative_to(batch)
            observation = receipt.parent
            record = json.loads((observation / 'result.json').read_text())
            if result.returncode in (0, 1) and not result.stderr:
                verdict = captured_lint_verdict(source, trusted_lint_sha256, config['slug'],
                                               number, script, record, observation,
                                               programs.get('capture'))
        except (OSError, ValueError, UnicodeError):
            pass
        verdict = initiative_verdict(root, config['slug'], number, verdict, batch, config['timeout_seconds'])
        results[number] = dict(row=number, source_sha256=trusted_lint_sha256,
                               command_sha256=rows[number]['command_sha256'], verdict=verdict,
                               capture_exit=result.returncode,
                               observation=str(observation.relative_to(root)) if observation else None)
    summary = dict(rows=results, total=len(results),
                   passed=sum(r['verdict'] == 'PASS' for r in results.values()),
                   complete=len(results) == 21 and all(r['verdict'] in ('PASS', 'WARN') for r in results.values()))
    if programs:
        summary['programs'] = programs
    summary_path = batch / 'summary.json'
    summary_path.write_text(json.dumps(summary, indent=2))
    print(summary_path)
    return all(r['verdict'] in ('PASS', 'WARN') for r in results.values())


def main(argv):
    if len(argv) != 2 or argv[1].startswith('-'):
        sys.stderr.write('usage: lint_runner.py <config.json>\n')
        return 2
    try:
        plan = prepare_lint(argv[1])
    except Exception as exc:
        sys.stderr.write(type(exc).__name__ + ': ' + ' '.join(str(exc).split()) + '\n')
        return 1
    return 0 if execute_lint(plan, argv[1]) else 1


if __name__ == '__main__':
    raise SystemExit(main(sys.argv))
