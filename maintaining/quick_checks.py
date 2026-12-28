#!/usr/bin/env python3
"""Say in seconds whether a commit is worth a full registry run.

Runs every check below on the clean HEAD of --repo, even after one fails, and writes nothing to the
repository. committed-text needs --workspace, the plan workspace, and is otherwise reported as not run.
Exit 0 when every check that ran passes, 1 when one fails and 2 when the run cannot start. The
retired-sentence check takes minutes and is not part of it; neither this nor a green run replaces a
release gate.
"""
import argparse
import os
import subprocess
import sys
import tempfile
import time

CHECKS = [
    ('whitespace', ['git', 'diff', '--check', '{base}', 'HEAD', '--', '.',
                    ':!eval/scenarios/*/variants/h*', ':!docs/plans/*/heldout']),
    ('mechanical', ['{py}', '-I', '-B', 'maintaining/ci_mechanical.py', '--repo', '.']),
    ('catalog', ['{py}', '-B', 'maintaining/check_migration_catalog.py', '--repo', '.']),
    ('counts', ['{py}', '-B', 'eval/run_suites.py', '--recount', '--output', '{tmp}/counts']),
    ('currency', ['{py}', '-B', 'eval/records/check_currency.py', '--repo', '.']),
    ('rules', ['{py}', '-B', 'eval/rules/check_ledger.py', '--repo', '.', '--gate', '{base}']),
    ('committed-text', ['{py}', '-I', '-B', 'maintaining/brief_preflight.py', 'committed', '--tree', '.',
                        '--base', '{base}', '--workspace', '{workspace}', '--out', '{tmp}/text']),
]


def render(arguments, **values):
    return [argument.format(**values) for argument in arguments]


def git(repo, env, *arguments):
    return subprocess.run(['git', '-C', repo, *arguments], env=env, capture_output=True, text=True)


def start(repo, base, env):
    """Return the root and commit to check, or raise ValueError with the reason not to."""
    top = git(repo, env, 'rev-parse', '--show-toplevel')
    if top.returncode:
        raise ValueError('not a git work tree: ' + repo)
    root = top.stdout.rstrip('\n')
    if git(root, env, 'rev-parse', '--verify', '--quiet', base + '^{commit}').returncode:
        raise ValueError('base is not a commit: ' + base)
    status = git(root, env, 'status', '--porcelain', '--untracked-files=normal')
    if status.returncode:
        raise ValueError('git status failed in ' + root)
    changes = status.stdout.splitlines()
    if changes:
        raise ValueError('uncommitted changes (%d), first: %s' % (len(changes), changes[0]))
    return root, git(root, env, 'rev-parse', 'HEAD').stdout.strip()


def check(name, command, root, env):
    """Run one check, print its line and, when it fails, its output."""
    # A check can take long: what is already known must be readable while it runs.
    sys.stdout.flush()
    began = time.monotonic()
    try:
        result = subprocess.run(command, cwd=root, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        code, output = result.returncode, result.stdout
    except OSError as error:
        code, output = 127, str(error).encode()
    print('quick-check %s exit %d seconds %.1f' % (name, code, time.monotonic() - began))
    if code and output:
        sys.stdout.flush()
        sys.stdout.buffer.write(output if output.endswith(b'\n') else output + b'\n')
    return code == 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', required=True)
    parser.add_argument('--base', required=True)
    parser.add_argument('--workspace')
    args = parser.parse_args(argv)
    for name in ('repo', 'workspace'):
        value = getattr(args, name)
        if value == '':
            print('refused: empty path argument: --' + name, file=sys.stderr)
            return 2
        if value is not None:
            setattr(args, name, os.path.abspath(value))
    env = dict(os.environ, GIT_OPTIONAL_LOCKS='0', PYTHONDONTWRITEBYTECODE='1')
    try:
        root, commit = start(args.repo, args.base, env)
    except (OSError, ValueError) as error:
        print('refused: %s' % error, file=sys.stderr)
        return 2
    print('commit ' + commit)
    passed = []
    with tempfile.TemporaryDirectory() as tmp:
        for name, arguments in CHECKS:
            if args.workspace is None and '{workspace}' in arguments:
                print('quick-check %s not-run reason=no-workspace' % name)
                continue
            command = render(arguments, py=sys.executable, base=args.base, tmp=tmp, workspace=args.workspace)
            passed.append(check(name, command, root, env))
    print('not run here: the retired-sentence check (eval/rules/check_unit_diff.py), which takes minutes')
    return 0 if all(passed) else 1


if __name__ == '__main__':
    sys.exit(main())
