"""Run one `git status --porcelain=v1 -z`, decide from that output and keep that same output.

Usage: python3 -I -B git_status_receipt.py --repo DIR [--receipt DIR] [--name FILE]
Prints the status with NUL separators shown as newlines. Exit 0 when the tree is clean, 1 when it is not, 2 on
unknown input. The exact bytes of the deciding call go to `--receipt/--name` when a directory is given.
"""
import argparse
import os
import subprocess
import sys
from pathlib import Path

DEFAULT_NAME = 'git-status.txt'


def write_receipt(directory, name, raw):
    """Write raw bytes into a private directory without replacing an earlier receipt; return the path."""
    directory = Path(directory)
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    stem, suffix = os.path.splitext(name)
    for number in range(1, 1000):
        path = directory / (name if number == 1 else f'{stem}-{number}{suffix}')
        try:
            descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            continue
        with os.fdopen(descriptor, 'wb') as handle:
            handle.write(raw)
        return path
    raise OSError(f'no free receipt name for {name} in {directory}')


def status(repo, receipt=None, name=DEFAULT_NAME):
    """One status query. Return (clean, raw output bytes, receipt path or None).

    A failing `git status` is never clean: the raw value then carries its exit code and message.
    """
    result = subprocess.run(['git', 'status', '--porcelain=v1', '-z'], cwd=str(repo), capture_output=True)
    if result.returncode:
        raw = b'git status failed with exit ' + str(result.returncode).encode() + b': ' + result.stderr
        clean = False
    else:
        raw = result.stdout
        clean = raw == b''
    path = write_receipt(receipt, name, raw) if receipt is not None else None
    return clean, raw, path


def show(raw):
    """The output as lines: NUL separators become newlines."""
    return raw.decode('utf-8', 'replace').replace('\0', '\n').rstrip('\n')


class Parser(argparse.ArgumentParser):
    def error(self, message):
        print(f'git_status_receipt: {message}', file=sys.stderr)
        raise SystemExit(2)


def main(argv=None):
    parser = Parser(prog='git_status_receipt.py', add_help=False)
    parser.add_argument('--repo', required=True)
    parser.add_argument('--receipt')
    parser.add_argument('--name', default=DEFAULT_NAME)
    args = parser.parse_args(argv)
    if not args.repo or not Path(args.repo).is_dir():
        parser.error('--repo must name a directory')
    clean, raw, _ = status(args.repo, args.receipt, args.name)
    text = show(raw)
    if text:
        print(text)
    return 0 if clean else 1


if __name__ == '__main__':
    sys.exit(main())
