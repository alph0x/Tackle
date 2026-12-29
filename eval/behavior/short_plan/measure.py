#!/usr/bin/env python3
"""Figures of saved subscription-route episodes, one JSON line each. No conversation text is ever printed."""
import argparse
import glob
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'harness'))

from subscription_route import blocks, result_text  # noqa: E402

NA = 'n/a'
TOKEN_FIELDS = {'input_tokens': 'input_tokens', 'cache_read_tokens': 'cache_read_input_tokens',
                'cache_write_tokens': 'cache_creation_input_tokens', 'output_tokens': 'output_tokens'}
SUBAGENT_TOOLS = ('Task', 'Agent')
PACKAGE = re.compile(r'skills/tackle(?![\w-])')
# The package folder named apart from the skills folder, as after a cd or a variable.
PACKAGE_FOLDER = re.compile(r'(?<![\w.-])tackle/')
NUMBERED_LINE = re.compile(r'^[ \t]*\d+(?:\t|\u2192)(.*)', re.M)
GREP_PREFIX = re.compile(r'^(?:[^:\s]*?\.(?:md|py|json)[:-])?(?:\d+[:-])?')
SHELL_WORD = re.compile(r'[^\s;|&<>()\'"=`]+')
# A history line saying that the full plan began as a short one.
BEGAN_SHORT = re.compile(r'''
      ^[\s*>#-]*gate:[\s*]*(?:lite|focused)\b
    | \b(?:upgrad|escalat|promot|convert|mov|switch)\w*\b[^\n.]{0,60}\bfrom\b[^\n.]{0,30}\b(?:lite|focused|short\ plan)\b
    | \b(?:lite|focused)\b[^\n.]{0,30}(?:->|\u2192|\bto\b)[\s*]*(?:full|coordinated)\b
    | \b(?:started|began|opened)\b[^\n.]{0,30}\b(?:lite|focused|short\ plan)\b
''', re.I | re.M | re.X)


class Refused(Exception):
    """An episode that gives no figures; the message names a path and never its content."""


def words(text):
    return len(text.split())


def read_json(path):
    try:
        value = json.loads(path.read_bytes())
    except (OSError, ValueError):
        raise Refused('cannot read %s' % path)
    if not isinstance(value, dict):
        raise Refused('cannot read %s' % path)
    return value


def read_stream(path):
    try:
        events = [json.loads(line) for line in path.read_bytes().splitlines() if line.strip()]
    except (OSError, ValueError):
        raise Refused('cannot read %s' % path)
    if not all(isinstance(event, dict) for event in events):
        raise Refused('cannot read %s' % path)
    return events


def session_calls(events):
    """The session's distinct tool calls with their results, and the words of the skill bodies the CLI injected."""
    calls, injected, after_skill = {}, 0, False
    for event in events:
        kind = event.get('type')
        if kind == 'assistant':
            after_skill = False
            for block in blocks(event):
                if block.get('type') == 'tool_use':
                    calls.setdefault(block.get('id'), {'tool': block.get('name'), 'input': block.get('input') or {}})
        elif kind == 'user':
            for block in blocks(event):
                if block.get('type') == 'tool_result' and block.get('tool_use_id') in calls:
                    call = calls[block['tool_use_id']]
                    call['text'], call['is_error'] = result_text(block.get('content')), bool(block.get('is_error'))
                    after_skill = loads_tackle(call)
                elif block.get('type') == 'text' and after_skill:
                    # The header line is the CLI's, not the package's.
                    injected += words(re.sub(r'\ABase directory for this skill:.*', '', block.get('text', '')))
    return list(calls.values()), injected


def loads_tackle(call):
    return call['tool'] == 'Skill' and 'tackle' in str(call['input'].get('skill')) and not call['is_error']


def grep_words(given, text):
    if given.get('output_mode') != 'content' or text == 'No matches found':
        return 0
    named = any(PACKAGE.search(str(given.get(key) or '')) for key in ('path', 'glob'))
    total = 0
    for line in text.splitlines():
        prefix = GREP_PREFIX.match(line).group()
        if line != '--' and not line.startswith('[Showing') and (named or PACKAGE.search(prefix)):
            total += words(line[len(prefix):])
    return total


def names_package(command):
    return bool(PACKAGE.search(command) or ('.claude/skills' in command and PACKAGE_FOLDER.search(command)))


def names_project(command, final):
    """Whether a word of the command, outside the package, is a file or path of the final project."""
    cwd, previous = '', None  # cwd is relative to the project; None once the command has left it
    for word in SHELL_WORD.findall(command):
        entering, previous = previous == 'cd', word
        base = cwd
        if '/work/' in word + '/':
            base, word = '', (word + '/').partition('/work/')[2][:-1]
        elif word.startswith(('/', '~', '$')):
            base = None
        path = None if base is None else os.path.join(base, word)
        if entering:
            cwd = path
        elif path is not None and not PACKAGE.search(word):
            for found in glob.iglob(os.path.join(glob.escape(str(final)), path)):
                if os.path.isfile(found) or '/' in word:
                    return True
    return False


def package_words(call, final):
    """(words of package files this call returned, 1 when a shell command mixed them with project files)."""
    tool, given, text = call['tool'], call['input'], call.get('text')
    if text is None:
        return 0, 0
    if tool == 'Bash':
        command = str(given.get('command') or '')
        if not names_package(command):
            return 0, 0
        return words(text), int(names_project(command, final))
    if call['is_error']:
        return 0, 0
    if tool == 'Read' and PACKAGE.search(str(given.get('file_path') or '')):
        # Only numbered lines are file text; the rest are the CLI's notices.
        return sum(map(words, NUMBERED_LINE.findall(text))), 0
    if tool == 'Grep':
        return grep_words(given, text), 0
    return 0, 0


def total(values):
    """The sum over the sessions, or n/a when any of them lacks the figure."""
    if not all(isinstance(value, (int, float)) and not isinstance(value, bool) for value in values):
        return NA
    return sum(values)


def plans(final):
    root = final / 'docs' / 'plans'
    return [path for path in sorted(root.rglob('*'))
            if path.is_file() and 'verification-records' not in path.relative_to(root).parts]


def text_of(path):
    return path.read_text(encoding='utf-8', errors='replace')


def route(files):
    lite, boards = False, []
    for path in files:
        if path.name == 'plan.md':
            lite = lite or text_of(path).partition('\n')[0].rstrip() == 'Gate: Lite'
        elif path.name == 'task-board.md' and re.search(r'^Schema: tackle-workspace/5\s*$', text_of(path), re.M):
            boards.append(path.parent)
    if not boards:
        return 'lite' if lite else 'direct'
    if any(BEGAN_SHORT.search(text_of(history)) for board in boards for history in board.glob('history*.md')):
        return 'upgraded'
    return 'mixed' if lite else 'full'


def measure(directory):
    episode = read_json(directory / 'episode.json')
    oracle = directory / 'oracle.json'
    outcome = read_json(oracle if oracle.exists() else directory / 'episode.json').get('outcome')
    final = directory / 'final'
    streams = sorted(directory.glob('sessions/*/stdout.jsonl'))
    if not streams or not final.is_dir():
        raise Refused('cannot read the sessions and final tree of %s' % directory)
    read = mixed = tool_calls = 0
    results, costs = [], []
    for stream in streams:
        events = read_stream(stream)
        calls, injected = session_calls(events)
        if any(call['tool'] in SUBAGENT_TOOLS for call in calls):
            raise Refused('subagent call in %s' % stream)
        read += injected
        tool_calls += len(calls)
        for call in calls:
            found, both = package_words(call, final)
            read += found
            mixed += both
        # A session can report several results: usage and turns are each result's own, the cost is cumulative.
        ended = [event for event in events if event.get('type') == 'result'] or [{}]
        results += ended
        costs.append(ended[-1].get('total_cost_usd'))
    files = plans(final)
    figures = {name: total([(result.get('usage') or {}).get(key) for result in results]) for name, key in TOKEN_FIELDS.items()}
    cost = total(costs)
    return {'episode': episode.get('episode_id'), 'outcome': outcome, 'route': route(files), 'tackle_words_read': read,
            'mixed_reads': mixed, 'plan_words': sum(words(text_of(path)) for path in files), 'plan_files': len(files),
            'tool_calls': tool_calls, 'turns': total([result.get('num_turns') for result in results]), **figures,
            'cost_usd': cost if cost == NA else round(cost, 6)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('episodes', nargs='+', type=Path, metavar='EPISODE_DIR')
    args = parser.parse_args()
    for directory in args.episodes:
        if not directory.is_dir():
            parser.error('not a directory: %s' % directory)
    for directory in args.episodes:
        try:
            line = measure(directory)
        except Refused as refusal:
            parser.exit(1, '%s\n' % refusal)
        print(json.dumps(line))


if __name__ == '__main__':
    main()
