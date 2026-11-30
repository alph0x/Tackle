"""Read-only per-row lint sweep for a release, preserving native results and explicit release scope.

Discovery goes through the installed archive helper's `list_workspaces(..., state="active")` (MAINTAINING, Release
sweep: not a raw docs/plans glob, so the reserved archive store is not an active workspace and unfamiliar ordinary
directories stay visible). A slug is embedded in a shell command by the lint program, so it is checked against the
lint script's own SLUG pattern first: a directory that fails it is reported and never reaches a shell. The lint script
that runs is pinned to its digest row in scripts/README.md, so the row 2 sibling-path confinement that the 10.2.0
review found missing is the reviewed code, and every AGENTS.md sibling declaration is scanned and recorded with the
same pattern.

Arguments: --config --repo --workspace --candidate --records --version --rows-tree
  Discovery is rooted at the explicit workspace repository; rows use the main or candidate tree.
  The candidate overlay also carries the main tree's docs/seeds when it is a real directory, so a pinned seed citation resolves.
Writes <records dir>/workspace-sweep/<slug>/NN.stdout|NN.stderr per row, results.json per workspace and overall;
exit 1 when a gating workspace fails a mandatory row, 2 when the sweep itself cannot run.
"""
import concurrent.futures
import hashlib
import importlib.util
import json
from pathlib import Path

import importlib.util
_support_spec=importlib.util.spec_from_file_location('release_support',Path(__file__).with_name('release_support.py'))
support=importlib.util.module_from_spec(_support_spec);_support_spec.loader.exec_module(support)
import re
import runpy
import subprocess
import sys


import argparse
import atexit, io, os, shutil, stat, tarfile, tempfile
parser=argparse.ArgumentParser()
parser.add_argument('--config',required=True)
for name in ('repo','workspace','candidate','records','version'):parser.add_argument('--'+name,required=True)
parser.add_argument('--rows-tree', choices=('main', 'candidate'), required=True)

args=parser.parse_args()
support.absolute(args, ('config', 'repo', 'workspace', 'records'))

_config_spec=importlib.util.spec_from_file_location('release_config',Path(__file__).with_name('config.py'));config=importlib.util.module_from_spec(_config_spec);_config_spec.loader.exec_module(config);cfg=config.load(args.config)
if args.version != cfg['version'] or Path(args.workspace).resolve() != Path(cfg['workspace']).resolve():raise SystemExit('configuration version or workspace mismatch')
root=Path(args.repo).resolve(strict=True);workspace=Path(args.workspace).resolve(strict=True)
import re
stamp_match=re.search(r'^\*\*Tackle ([0-9]+[.][0-9]+[.][0-9]+)\*\*',(root/'skills/tackle/SKILL.md').read_text(),re.M)
if stamp_match is None or stamp_match[1]!=args.version:raise SystemExit('candidate methodology/version argument mismatch')
if subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip()!=args.candidate:raise SystemExit('candidate HEAD mismatch')

MAIN=workspace.parents[2];SELECTED={workspace.name, *cfg.get('selected_workspaces', [])};RELEASE=root;RECORDS=Path(args.records).resolve()
support.require_candidate(RELEASE,args.candidate)
SCRIPT = RELEASE / 'skills/tackle/scripts/lint.py'
HELPER = RELEASE / 'skills/tackle/scripts/workspace_archive.py'
MANIFEST = RELEASE / 'skills/tackle/scripts/README.md'
ROWS = range(1, 22)
WARN_ROWS = (8, 13, 15, 20, 21)
ACTIVE = ('In progress', 'Checking', 'Interrupted', '🟡')
SIBLING = re.compile(r'^[a-z0-9][a-z0-9-]*$')

digest = hashlib.sha256(SCRIPT.read_bytes()).hexdigest()
row = [l for l in MANIFEST.read_text(encoding='utf-8').splitlines() if l.startswith('| [lint.py](lint.py) |')]
if len(row) != 1 or digest not in row[0]:
    raise SystemExit('lint.py does not match its digest row in scripts/README.md; sweep not run')
lint = runpy.run_path(str(SCRIPT))
slug_ok = re.compile(lint['SLUG'].pattern + r'\Z')
spec = importlib.util.spec_from_file_location('tackle_workspace_archive', HELPER)
archive = importlib.util.module_from_spec(spec)
spec.loader.exec_module(archive)
discovery = archive.list_workspaces(MAIN, state='active')
if discovery['pending']:
    raise SystemExit('archive discovery pending; resolve scoped recovery before the release sweep')
unknown = [d for d in discovery['diagnostics'] if d['code'] != 'unqualified-active-name']
if unknown:
    raise SystemExit('archive discovery is incomplete: %s' % unknown)
paths = sorted(Path(e['path']) for e in discovery['entries'])
for p in paths:
    if p.resolve(strict=True).parent != (MAIN / 'docs/plans').resolve():
        raise SystemExit('discovered path outside docs/plans: %s' % p)
if any(not slug_ok.fullmatch(slug) for slug in SELECTED):
    raise SystemExit('invalid selected workspace slug')
discovered = {p.name: p for p in paths}
missing = SELECTED - discovered.keys()
if missing:
    raise SystemExit('selected workspaces are not active workspaces of this repository: %s' % ', '.join(sorted(missing)))
for slug in SELECTED:
    if discovered[slug].resolve(strict=True) != (MAIN / 'docs/plans' / slug):
        raise SystemExit('selected workspace identity mismatch: %s' % slug)
if discovered[workspace.name].resolve(strict=True) != workspace:
    raise SystemExit('selected workspace identity mismatch: %s' % workspace.name)
ROW_ROOT = MAIN
if args.rows_tree == 'candidate':
    overlay = None
    try:
        overlay = Path(tempfile.mkdtemp(prefix='tackle-candidate-rows-'))
        atexit.register(shutil.rmtree, overlay, ignore_errors=True)
        resolved = overlay.resolve()
        if resolved.is_relative_to(MAIN.resolve()) or resolved.is_relative_to(RELEASE.resolve()):
            raise ValueError('temporary directory inside a checkout')
        raw = subprocess.check_output(['git', '-C', str(RELEASE), 'archive', '--format=tar', args.candidate])
        with tarfile.open(fileobj=io.BytesIO(raw), mode='r:') as archive_file:
            members = archive_file.getmembers()
            links = {Path(m.name) for m in members if m.issym()}
            if Path('docs') in links:
                raise ValueError('archive docs directory is a symlink')
            for member in members:
                name = Path(member.name)
                if name.is_absolute() or '..' in name.parts or name.parts[:2] in (('docs', 'plans'), ('docs', 'seeds')):
                    raise ValueError('unsafe archive path: ' + member.name)
                if not (member.isfile() or member.isdir() or member.issym()):
                    raise ValueError('unsupported archive member: ' + member.name)
                if any(parent in links for parent in name.parents):
                    raise ValueError('archive member below symlink: ' + member.name)
            for member in members:
                target = overlay / member.name
                if member.isdir():
                    target.mkdir(parents=True, exist_ok=True)
                    os.chmod(target, member.mode & 0o777)
                elif member.issym():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    os.symlink(member.linkname, target)
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with archive_file.extractfile(member) as source, target.open('xb') as destination:
                        shutil.copyfileobj(source, destination)
                    os.chmod(target, member.mode & 0o777)
        plans = overlay / 'docs' / 'plans'
        plans.mkdir(parents=True, exist_ok=True)
        def copy_entries(source, destination, top=False):
            for entry in os.scandir(source):
                if entry.name == 'heldout' or (top and entry.name.startswith('.')):
                    continue
                target = destination / entry.name
                if entry.is_symlink():
                    os.symlink(os.readlink(entry.path), target)
                elif entry.is_dir(follow_symlinks=False):
                    target.mkdir()
                    copy_entries(entry.path, target)
                elif entry.is_file(follow_symlinks=False):
                    os.link(entry.path, target)
                elif stat.S_ISFIFO(os.lstat(entry.path).st_mode):
                    os.mkfifo(target)
                    os.chmod(target, stat.S_IMODE(os.lstat(entry.path).st_mode))
                else:
                    raise ValueError('unsupported workspace entry: ' + entry.path)
        def copy_seeds(source, destination):
            if not os.path.lexists(source):
                return
            if source.is_symlink() or not source.is_dir():
                raise ValueError('docs/seeds is not a real directory')
            destination.mkdir()
            copy_entries(source, destination, True)
        copy_entries(MAIN / 'docs' / 'plans', plans, True)
        copy_seeds(MAIN / 'docs' / 'seeds', overlay / 'docs' / 'seeds')
        ROW_ROOT = overlay
    except Exception as error:
        if overlay is not None:
            shutil.rmtree(overlay, ignore_errors=True)
        print('candidate overlay: %s' % error, file=sys.stderr)
        raise SystemExit(2)
OUT = RECORDS / 'workspace-sweep'
OUT.mkdir(parents=True, exist_ok=False)


def board_active(workspace):
    board = workspace / 'task-board.md'
    if not board.exists():
        board = workspace / 'board.md'
    text = board.read_text() if board.exists() else ''
    column, active = None, False
    for line in text.splitlines():
        if not line.startswith('|'):
            continue
        cells = [cell.strip() for cell in line.strip('|').split('|')]
        if 'Status' in cells:
            column = cells.index('Status')
        elif column is not None and len(cells) > column and cells[column] in ACTIVE:
            active = True
    return active


def siblings(workspace):
    """Every AGENTS.md table row that names a sibling workspace path, with the confinement verdict of row 2's pattern."""
    found = []
    agents = workspace / 'AGENTS.md'
    if not agents.is_file():
        return found
    for line in agents.read_text(errors='replace').splitlines():
        cells = [c.strip().replace('`', '') for c in line.strip().strip('|').split('|')] if line.startswith('|') else []
        if len(cells) >= 2 and cells[1].startswith('docs/plans/'):
            found.append(dict(key=cells[0], path=cells[1],
                              confined=bool(SIBLING.match(cells[0]) and SIBLING.match(cells[1][len('docs/plans/'):]))))
    return found


def run(workspace):
    slug = workspace.name
    record = OUT / slug
    record.mkdir()
    active = board_active(workspace)
    selected = slug in SELECTED
    base = dict(workspace=slug, active=active, selected=selected, gating=active or selected,
                script_sha256=digest, siblings=siblings(workspace), rows_tree=args.rows_tree, candidate=args.candidate)
    if not slug_ok.match(slug):
        data = dict(base, rows=[], skipped='slug fails the lint script SLUG pattern; no command was built',
                    mandatory_pass=not base['gating'])
        (record / 'results.json').write_text(json.dumps(data, indent=2) + '\n')
        print(slug, 'gating' if data['gating'] else 'historical', 'SKIPPED (invalid slug)', flush=True)
        return data
    rows = []
    for number in ROWS:
        command = lint['program'](number, slug)
        observation=support.capture('%02d'%number,[b'/bin/sh',b'-c',command],ROW_ROOT,record,timeout=300)
        from types import SimpleNamespace
        result=SimpleNamespace(returncode=observation['exit'],stdout=(record/('%02d.stdout'%number)).read_bytes(),stderr=(record/('%02d.stderr'%number)).read_bytes())
        rows.append(dict(row=number, exit=result.returncode,
                         passed=observation['complete'] and lint['passes'](number, result.returncode, result.stdout, result.stderr),
                         warning=number in WARN_ROWS, command_sha256=hashlib.sha256(command).hexdigest()))
    data = dict(base, rows=rows, mandatory_pass=all(r['passed'] for r in rows if not r['warning']))
    (record / 'results.json').write_text(json.dumps(data, indent=2) + '\n')
    print(slug, 'gating' if data['gating'] else 'historical', 'PASS' if data['mandatory_pass'] else 'FAIL', flush=True)
    return data


results=[run(path) for path in paths]
support.require_candidate(RELEASE,args.candidate)
(OUT / 'results.json').write_text(json.dumps(results, indent=2) + '\n')
gating = [r for r in results if r['gating']]
print('workspaces: %d discovered, %d gating (%s), %d failing mandatory rows among gating'
      % (len(results), len(gating), ', '.join(r['workspace'] for r in gating),
         sum(not r['mandatory_pass'] for r in gating)))
raise SystemExit(int(any(r['gating'] and not r['mandatory_pass'] for r in results)))
