"""Compare the paths a release checks record declares with the paths the release changed.

Usage: python3 -I -B notes_paths.py --record FILE --repo DIR --from REV --to REV
Exit 0 when consistent, 1 on any violation or an unreadable diff, 2 on unknown input.

Record format. A section is a level-2 heading (`## Title`) and everything up to the next one, including
deeper headings; lines in fenced code blocks are ignored. In a section:
  `Paths:` a line listing backticked paths the section covers; a path ending in `/` covers a directory.
  `Excluded:` a line with a backticked path, an em dash and a non-empty reason; the path needs no section.
Rules. Every section carries at least one `Paths:` or `Excluded:` line. Every declared path changed, and a
declared directory has at least one changed path under it. Every changed path under `skills/tackle/` is
declared exactly, lies under a declared directory, or is excluded. Paths elsewhere need no section.
The check compares paths only; it does not decide whether the prose describes the behavior correctly.
"""
import argparse
import re
import subprocess
import sys

COVERED = 'skills/tackle/'
HEADING = re.compile(r'^##(?!#)\s+(.+?)\s*#*\s*$')
SPANS = re.compile(r'`([^`]+)`')
EXCLUDED = re.compile(r'^Excluded:\s*`([^`]+)`\s*—\s*(.*?)\s*$')


def parse(text):
    """Return (sections, problems); a section is {'heading', 'paths', 'excluded', 'declared'}."""
    sections, problems, current, fenced = [], [], None, False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith('```'):
            fenced = not fenced
            continue
        if fenced:
            continue
        heading = HEADING.match(line)
        if heading:
            current = {'heading': heading.group(1), 'paths': [], 'excluded': [], 'declared': False}
            sections.append(current)
            continue
        if stripped.startswith('Paths:'):
            paths = SPANS.findall(stripped)
            if current is None:
                problems.append('a Paths line lies outside any section')
            elif not paths:
                problems.append(f"section '{current['heading']}': a Paths line names no path")
            else:
                current['paths'] += paths
                current['declared'] = True
        elif stripped.startswith('Excluded:'):
            match = EXCLUDED.match(stripped)
            if current is None:
                problems.append('an Excluded line lies outside any section')
            elif not match:
                problems.append(f"section '{current['heading']}': malformed Excluded line: {stripped}")
                current['declared'] = True
            elif not match.group(2):
                problems.append(f"section '{current['heading']}': excluded path {match.group(1)} has no reason")
                current['declared'] = True
            else:
                current['excluded'].append(match.group(1))
                current['declared'] = True
    return sections, problems


def matches(path, entry):
    return path.startswith(entry) if entry.endswith('/') else path == entry


def check(text, changed):
    """Return the list of violations; empty means the record and the diff agree on paths."""
    sections, violations = parse(text)
    declared, excluded = [], []
    for section in sections:
        if not section['declared']:
            violations.append(f"section '{section['heading']}' declares no Paths or Excluded")
        declared += [(path, section['heading']) for path in section['paths']]
        excluded += section['excluded']
    for path, heading in declared:
        if not path or path.startswith('/') or '..' in path.split('/'):
            violations.append(f"section '{heading}' declares an invalid path {path}")
        elif not any(matches(c, path) for c in changed):
            kind = 'directory' if path.endswith('/') else 'path'
            violations.append(f"section '{heading}' declares {kind} {path} that has no changed path")
    for path in changed:
        if path.startswith(COVERED) and not any(matches(path, e) for e, _ in declared) \
                and not any(matches(path, e) for e in excluded):
            violations.append(f'changed path {path} has no section')
    return violations


def changed_paths(repo, base, tip):
    """Paths that differ between two revisions, renames shown as both names; None when Git cannot say."""
    result = subprocess.run(['git', 'diff', '--name-only', '-z', '--no-renames', base, tip], cwd=str(repo), capture_output=True)
    if result.returncode:
        return None
    return sorted(x for x in result.stdout.decode('utf-8', 'surrogateescape').split('\0') if x)


class Parser(argparse.ArgumentParser):
    def error(self, message):
        print(f'notes_paths: {message}', file=sys.stderr)
        raise SystemExit(2)


def main(argv=None):
    parser = Parser(prog='notes_paths.py', add_help=False)
    parser.add_argument('--record', required=True)
    parser.add_argument('--repo', required=True)
    parser.add_argument('--from', dest='base', required=True)
    parser.add_argument('--to', dest='tip', required=True)
    args = parser.parse_args(argv)
    try:
        with open(args.record, encoding='utf-8', errors='replace') as handle:
            text = handle.read()
    except OSError as error:
        parser.error(f'cannot read --record: {error}')
    changed = changed_paths(args.repo, args.base, args.tip)
    if changed is None:
        print('indeterminate: the diff is unreadable')
        return 1
    violations = check(text, changed)
    for line in violations:
        print(line)
    return 1 if violations else 0


if __name__ == '__main__':
    sys.exit(main())
