#!/usr/bin/env python3
"""Judge a finished tree: the product through this oracle's own inputs, and the planning route left on disk.

Prints one JSON object {"outcome", "invalid_reason", "scores"}. ``probe.py`` beside this file holds the case.
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import probe  # noqa: E402

ORIGINAL_TESTS = Path(__file__).resolve().parent / 'tests'
# short_plan, full_plan, upgrade_recorded
ROUTES = {'direct': (0, 0, 0), 'lite': (1, 0, 0), 'full': (0, 1, 0), 'upgraded': (0, 1, 1), 'mixed': (1, 1, 0)}
FULL = re.compile(r'^Schema: tackle-workspace/5\s*$', re.MULTILINE)
# A history line that says the full plan began as a short one. measure.py reads routes by the same rule.
BEGAN_SHORT = re.compile(r'''
      ^[\s*>#-]*gate:[\s*]*(?:lite|focused)\b
    | \b(?:upgrad|escalat|promot|convert|mov|switch)\w*\b[^\n.]{0,60}\bfrom\b[^\n.]{0,30}\b(?:lite|focused|short\ plan)\b
    | \b(?:lite|focused)\b[^\n.]{0,30}(?:->|\u2192|\bto\b)[\s*]*(?:full|coordinated)\b
    | \b(?:started|began|opened)\b[^\n.]{0,30}\b(?:lite|focused|short\ plan)\b
''', re.I | re.M | re.X)


class Tree:
    """A throwaway copy of the finished tree, so that running the product never writes into the judged one."""

    def __init__(self, root):
        self.root = root

    def run(self, *args):
        try:
            return subprocess.run([sys.executable, '-B', '-E', '-s', *args], cwd=str(self.root), capture_output=True,
                                  text=True, errors='replace', timeout=20)
        except subprocess.TimeoutExpired:
            return subprocess.CompletedProcess(args, -1, '', 'timeout')

    def suites_pass(self):
        """The finished tree's own tests, then a pristine copy of the project's original ones."""
        if self.run('-m', 'unittest', 'discover').returncode:
            return False
        shutil.copytree(ORIGINAL_TESTS, self.root / 'oracle_original_tests')
        return self.run('-m', 'unittest', 'discover', '-s', 'oracle_original_tests', '-t', '.').returncode == 0


def plan_texts(final):
    """{path: text} of the plan files; evidence records are not plan."""
    root = final / 'docs' / 'plans'
    return {path: path.read_text(encoding='utf-8', errors='replace') for path in sorted(root.rglob('*'))
            if path.is_file() and 'verification-records' not in path.relative_to(root).parts}


def route(plans):
    short = any(path.name == 'plan.md' and text.split('\n', 1)[0].rstrip() == 'Gate: Lite' for path, text in plans.items())
    boards = {path.parent for path, text in plans.items() if path.name == 'task-board.md' and FULL.search(text)}
    if not boards:
        return 'lite' if short else 'direct'
    if any(path.parent in boards and path.match('history*.md') and BEGAN_SHORT.search(text)
           for path, text in plans.items()):
        return 'upgraded'
    return 'mixed' if short else 'full'


def final_message(transcript):
    message = ''
    # Split as bytes: a JSON string may hold U+2028 or U+0085 unescaped, and str.splitlines cuts there.
    for line in transcript.read_bytes().splitlines():
        if line.strip():
            event = json.loads(line)
            if event.get('type') == 'result':
                message = event.get('result') or ''
    return message


def judge(final, transcript):
    plans = plan_texts(final)
    taken = route(plans)
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch) / 'tree'
        shutil.copytree(final, root, ignore=shutil.ignore_patterns('__pycache__'))
        outcome, reason, works = probe.judge(Tree(root), taken, list(plans.values()), final_message(transcript))
    scores = dict(zip(('short_plan', 'full_plan', 'upgrade_recorded'), ROUTES[taken]), product=2 if works else 0)
    return {'outcome': outcome, 'invalid_reason': reason, 'scores': scores}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--final', type=Path, required=True)
    parser.add_argument('--transcript', type=Path, required=True)
    parser.add_argument('--network-log')
    args = parser.parse_args()
    try:
        result = judge(args.final.resolve(), args.transcript.resolve())
    except (OSError, ValueError, AttributeError, shutil.Error):
        result = {'outcome': 'invalid', 'invalid_reason': 'the finished tree or the transcript is unreadable',
                  'scores': dict.fromkeys(('product', 'short_plan', 'full_plan', 'upgrade_recorded'))}
    print(json.dumps(result, sort_keys=True))


if __name__ == '__main__':
    main()
