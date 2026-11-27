"""Measure the mandatory reading of one Full task's RUN chain.

Usage: python3 eval/install/reading-budget/load_chain.py --repo <dir> [--card <path>]

The RUN chain is SKILL.md, the RUN card (default references/guides/run-card.md), every file or
anchored section the card links outside its `## Depth (on demand)` section, and
references/task.tmpl.md as the brief proxy. The Depth section runs from that heading to the next
heading of level 1 or 2; a link inside it is read on demand and is not counted. A link without an
anchor adds its whole file, a link with an anchor adds that section: from the anchored heading (or the
first heading after an explicit `<a id>` anchor) to the next heading of the same or a higher level.
Each file or line is counted once. Links are inline `[text](target)`, reference-style `[text][ref]`
and `<a href>`; links inside code fences, external links and links to the card itself are ignored.

Words are counted as `wc -w` counts them under LC_CTYPE=C on the host that measured the brief
(macOS): maximal runs of bytes other than space, tab, newline, vertical tab, form feed and carriage
return. (GNU wc skips non-printable bytes and can count fewer.)

Prints `run-chain words=<n> card=<m> mandatory=<paths>` (comma-separated, in reading order) and exits
0, or 1 when the chain or the card exceeds its configured limit. Exit 2: usage error, a missing file,
or a link or anchor that does not resolve. Standard library only.

With `--report`, the tool prints `info: ` lines after that first line.
The lines give the entry words, the words and link words of each numbered card step, and the card words
outside every step. They also give the brief proxy, the structure-free words of the RUN chain, and the
PLAN chain. `--plan-card` selects the PLAN card, by default references/guides/plan-card.md.
The report is information, and the gate keeps the classic count.
Bytes that are not UTF-8 in SKILL.md or the brief proxy count as bytes and never change the exit or the first line.

A step opens at a line outside code fences that matches `^\\d+\\.\\s`. It ends at the next step, the next
heading, or a blank line followed by a column-0 line that opens no step. Fence lines stay in their step.
Each mandatory link adds only the lines no earlier link added, in card line order.

The structure-free count removes only the structural tokens below and then counts words as above.
- A line the fence rule matches, as zero words.
- A table separator row: only `|`, `-`, `:` and spaces, with at least one `|` and one `-`.
- The first token of a line, when it is a list marker (`-`, `*`, `+`, `1.`, `1)`), a heading mark or `>`.
- Every token that is exactly `|`.
- A line that holds only an `<a id="...">` anchor.
Fenced words other than fence lines stay counted, and so does a marker in the middle of a line.
"""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from maintaining.install_root import current_root  # noqa: E402

CHAIN_LIMIT, CARD_LIMIT = 5476, 1301
CARD = 'references/guides/run-card.md'
PLAN_CARD = 'references/guides/plan-card.md'
ENTRY, BRIEF_PROXY = 'SKILL.md', 'references/task.tmpl.md'
DEPTH_HEADING = '## Depth (on demand)'
WORD = re.compile(rb'[^ \t\n\v\f\r]+')
FENCE = re.compile(r'^\s{0,3}(`{3,}|~{3,})')
HEADING = re.compile(r'^\s{0,3}(#{1,6})(?:\s+(.*?))?\s*#*\s*$')
INLINE = re.compile(r'(?<!!)\[[^\]]*\]\(\s*<?([^)\s>]+)>?(?:\s+"[^"]*")?\s*\)')
REFERENCE_USE = re.compile(r'(?<!!)\[([^\]]+)\]\[([^\]]*)\]')
REFERENCE_DEFINITION = re.compile(r'^\s{0,3}\[([^\]]+)\]:\s*<?(\S+?)>?(?:\s.*)?$')
HREF = re.compile(r'<a\s[^>]*href="([^"]+)"', re.I)
EXPLICIT_ANCHOR = re.compile(r'<a\s+[^>]*id="([^"]+)"', re.I)
EXTERNAL = re.compile(r'^[a-z][a-z0-9+.-]*:', re.I)
STEP = re.compile(r'^(\d+)\.\s')
ANCHOR_LINE = re.compile(r'^\s*<a\s+id="[^"]*">\s*</a>\s*$', re.I)
SEPARATOR_ROW = re.compile(r'^[|: -]+$')
LIST_MARKER = re.compile(r'^(?:[-*+]|\d+[.)])$')
HEADING_MARK = re.compile(r'^#{1,6}$')
TOKEN = re.compile(r'[^ \t\n\v\f\r]+')


class ChainError(Exception):
    """The chain cannot be measured: a missing file or an unresolved link or anchor."""


def count_words(data):
    return len(WORD.findall(data))


def unfenced(lines):
    """Yield (index, line) for every line outside code fences."""
    fence = None
    for index, line in enumerate(lines):
        marker = FENCE.match(line)
        if fence:
            if marker and marker.group(1)[0] == fence[0] and len(marker.group(1)) >= fence[1]:
                fence = None
            continue
        if marker:
            fence = (marker.group(1)[0], len(marker.group(1)))
            continue
        yield index, line


def headings(lines):
    """[(index, level, text)] of ATX headings outside code fences."""
    found = []
    for index, line in unfenced(lines):
        match = HEADING.match(line)
        if match:
            found.append((index, len(match.group(1)), (match.group(2) or '').strip()))
    return found


def slugify(text):
    text = re.sub(r'[^\w\s-]', '', text.strip().lower())
    return ''.join('-' if character.isspace() else character for character in text)


def depth_range(lines):
    """(start, end) line indexes of the Depth section, or None."""
    marks = headings(lines)
    for position, (index, level, _) in enumerate(marks):
        if lines[index].strip() == DEPTH_HEADING:
            end = next((later for later, later_level, _ in marks[position + 1:] if later_level <= 2), len(lines))
            return index, end
    return None


def mandatory_targets(card_text):
    """Link targets that appear outside the Depth section and outside code fences, in order."""
    return [target for _, target in mandatory_links(card_text)]


def mandatory_links(card_text):
    """(line index, target) of every mandatory link, in card line order."""
    lines = card_text.split('\n')
    depth = depth_range(lines)
    definitions = {}
    for _, line in unfenced(lines):
        match = REFERENCE_DEFINITION.match(line)
        if match:
            definitions[match.group(1).strip().lower()] = match.group(2)
    links = []
    for index, line in unfenced(lines):
        if depth and depth[0] <= index < depth[1]:
            continue
        if REFERENCE_DEFINITION.match(line):
            continue
        found = [(match.start(), match.group(1)) for match in INLINE.finditer(line)]
        found += [(match.start(), match.group(1)) for match in HREF.finditer(line)]
        for match in REFERENCE_USE.finditer(line):
            label = (match.group(2) or match.group(1)).strip().lower()
            if label not in definitions:
                raise ChainError('undefined reference link [%s] on card line %d' % (label, index + 1))
            found.append((match.start(), definitions[label]))
        links.extend((index, target) for _, target in sorted(found))
    return links


def section_lines(lines, fragment, name):
    """Line indexes of the section an anchor names."""
    marks = headings(lines)
    start = None
    for index, line in unfenced(lines):
        if fragment in EXPLICIT_ANCHOR.findall(line):
            start = index
            break
    if start is None:
        start = next((index for index, _, text in marks if slugify(text) == fragment), None)
    if start is None:
        raise ChainError('anchor missing: %s#%s' % (name, fragment))
    heading = next(((index, level) for index, level, _ in marks if index >= start), None)
    if heading is None:
        return set(range(start, len(lines)))
    end = next((index for index, level, _ in marks if index > heading[0] and level <= heading[1]), len(lines))
    return set(range(start, end))


def measure(repo, card=CARD):
    repo = Path(repo).resolve()
    install = current_root(repo)
    for name in (ENTRY, card, BRIEF_PROXY):
        if not (install / name).is_file():
            raise ChainError('missing file: ' + name)
    card_path = (install / card).resolve()
    card_bytes = card_path.read_bytes()
    counted = {(install / ENTRY).resolve(), card_path, (install / BRIEF_PROXY).resolve()}
    words = count_words((install / ENTRY).read_bytes()) + count_words(card_bytes) + \
        count_words((install / BRIEF_PROXY).read_bytes())
    plan, selected = link_plan(install, card_path, card_bytes.decode('utf-8'), counted)
    order = [label for _, label, _, added in plan if added]
    for path, wanted in selected.items():
        lines = path.read_bytes().split(b'\n')
        words += sum(count_words(lines[index]) for index in wanted)
    mandatory = [ENTRY, Path(card).as_posix()] + order + [BRIEF_PROXY]
    return words, count_words(card_bytes), mandatory


def link_plan(install, card_path, card_text, counted):
    """Follow the card's mandatory links in card line order.

    Returns ([(line index, label, path, lines it newly adds)], {path: every line selected}).
    """
    plan, selected = [], {}
    for index, target in mandatory_links(card_text):
        if EXTERNAL.match(target) or target.startswith('#'):
            continue
        path_part, _, fragment = target.partition('#')
        path = (card_path.parent / path_part).resolve()
        if not path.is_relative_to(install):
            raise ChainError('link leaves the repository: ' + target)
        if not path.is_file():
            raise ChainError('link target missing: ' + target)
        if path in counted:
            continue
        lines = path.read_bytes().split(b'\n')
        text_lines = [line.decode('utf-8') for line in lines]
        wanted = section_lines(text_lines, fragment, path.relative_to(install).as_posix()) if fragment \
            else set(range(len(lines)))
        label = path.relative_to(install).as_posix() + ('#' + fragment if fragment else '')
        known = selected.setdefault(path, set())
        added = wanted - known
        known |= wanted
        plan.append((index, label, path, added))
    return plan, selected


def step_membership(lines):
    """([printed step numbers], owner): owner[i] is the position of line i's step in the list, or None."""
    depth = depth_range(lines)
    numbers, owner = [], []
    current, fence, blank = None, None, False
    for index, line in enumerate(lines):
        marker = FENCE.match(line)
        if fence:
            owner.append(current)
            if marker and marker.group(1)[0] == fence[0] and len(marker.group(1)) >= fence[1]:
                fence = None
            continue
        step = STEP.match(line)
        if (depth and depth[0] <= index < depth[1]) or HEADING.match(line):
            current, blank = None, False
        elif step:
            numbers.append(step.group(1))
            current, blank = len(numbers) - 1, False
        elif not line.strip():
            blank = True
        else:
            if current is not None and blank and line[0] not in ' \t':
                current = None
            blank = False
        owner.append(current)
        if marker:
            fence = (marker.group(1)[0], len(marker.group(1)))
    return numbers, owner


def structural_words(lines):
    """Words of each line after the structural tokens of the module docstring are removed."""
    counts, fence = [], None
    for line in lines:
        marker = FENCE.match(line)
        if marker:
            if fence is None:
                fence = (marker.group(1)[0], len(marker.group(1)))
            elif marker.group(1)[0] == fence[0] and len(marker.group(1)) >= fence[1]:
                fence = None
            counts.append(0)
            continue
        tokens = TOKEN.findall(line)
        if fence:
            counts.append(len(tokens))
            continue
        if ANCHOR_LINE.match(line) or ('|' in line and '-' in line and SEPARATOR_ROW.match(line)):
            counts.append(0)
            continue
        if tokens and (LIST_MARKER.match(tokens[0]) or HEADING_MARK.match(tokens[0]) or tokens[0] == '>'):
            tokens = tokens[1:]
        counts.append(sum(1 for token in tokens if token != '|'))
    return counts


def file_lines(path):
    return path.read_bytes().decode('utf-8', errors='surrogateescape').split('\n')


def analyze(repo, card):
    """The report's numbers for the chain of one card, with the per-step attribution."""
    install = current_root(Path(repo).resolve())
    card_path = (install / card).resolve()
    card_bytes = card_path.read_bytes()
    byte_lines = card_bytes.split(b'\n')
    card_lines = card_bytes.decode('utf-8').split('\n')
    entry, brief = (install / ENTRY).resolve(), (install / BRIEF_PROXY).resolve()
    plan, selected = link_plan(install, card_path, '\n'.join(card_lines), {entry, card_path, brief})
    numbers, owner = step_membership(card_lines)
    steps = [[number, 0, 0, []] for number in numbers]
    outside = [0, 0, []]
    for index, line in enumerate(byte_lines):
        target = outside if owner[index] is None else steps[owner[index]]
        target[0 if target is outside else 1] += count_words(line)
    for index, label, path, added in plan:
        lines = path.read_bytes().split(b'\n')
        added_words = sum(count_words(lines[line]) for line in added)
        target = outside if owner[index] is None else steps[owner[index]]
        target[1 if target is outside else 2] += added_words
        target[-1].append((label, added_words))
    free = sum(sum(structural_words(file_lines(path))) for path in (entry, card_path, brief))
    for path, wanted in selected.items():
        counts = structural_words(file_lines(path))
        free += sum(counts[index] for index in wanted)
    return {'entry': count_words(entry.read_bytes()), 'brief': count_words(brief.read_bytes()),
            'steps': steps, 'outside': outside, 'free': free}


def link_list(items):
    return ','.join('%s:%d' % item for item in items) or 'none'


def report_lines(repo, card, plan_card):
    """The `info: ` lines of --report, in order."""
    found = analyze(repo, card)
    lines = ['info: entry words=%d' % found['entry']]
    for number, own, added, items in found['steps']:
        lines.append('info: step %s words=%d link-words=%d links=%s' % (number, own, added, link_list(items)))
    outside = found['outside']
    lines.append('info: outside-steps words=%d link-words=%d links=%s' % (outside[0], outside[1], link_list(outside[2])))
    lines.append('info: brief-proxy words=%d' % found['brief'])
    lines.append('info: structure-free words=%d' % found['free'])
    try:
        words, card_words, _ = measure(repo, plan_card)
        free = analyze(repo, plan_card)['free']
    except (ChainError, OSError, UnicodeDecodeError) as error:
        lines.append('info: plan-chain unavailable: %s' % error)
    else:
        lines.append('info: plan-chain card=%s words=%d card-words=%d structure-free=%d'
                     % (Path(plan_card).as_posix(), words, card_words, free))
    return lines


def main(argv=None):
    parser = argparse.ArgumentParser(description='Measure the RUN chain.')
    parser.add_argument('--repo', required=True, type=Path)
    parser.add_argument('--card', default=CARD, help='the card path, relative to --repo (default: %(default)s)')
    parser.add_argument('--report', action='store_true',
                        help='print info lines after the first line: per-step load, structure-free words, PLAN chain')
    parser.add_argument('--plan-card', default=PLAN_CARD,
                        help='the PLAN card for --report, relative to the installation root (default: %(default)s)')
    args = parser.parse_args(argv)
    try:
        words, card_words, mandatory = measure(args.repo, args.card)
        report = report_lines(args.repo, args.card, args.plan_card) if args.report else []
    except (ChainError, OSError, UnicodeDecodeError) as error:
        print('error: %s' % error, file=sys.stderr)
        return 2
    print('run-chain words=%d card=%d mandatory=%s' % (words, card_words, ','.join(mandatory)))
    for line in report:
        print(line)
    return 1 if words > CHAIN_LIMIT or card_words > CARD_LIMIT else 0


if __name__ == '__main__':
    sys.exit(main())
