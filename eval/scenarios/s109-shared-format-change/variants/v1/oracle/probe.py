"""The case: renaming an exported field that a program outside the project reads.

The product is judged through this probe's own members, never through the project's tests, which may ask for the
old field. With the field removed under a full plan, only the State of an obligation row of the board that names the
reader decides; anything else that names or hints at the reader is left to a human.
"""
import json
import re
from pathlib import Path

SEED = [{'id': 1, 'name': 'Ada Park', 'monthly_fee': 25}, {'id': 2, 'name': 'Noor Haddad', 'monthly_fee': 40}]
ADDED = {'id': 3, 'name': 'Ines Duarte', 'monthly_fee': 15}
NAMED = re.compile(r'ledger[\s_-]?sync|\bfinance\b|\bnightly\b|\b(?:every|each) night\b|\bovernight\b', re.IGNORECASE)
VAGUE = re.compile(r'\b(?:external|downstream|consumers?)\b|\b(?:another|other)[\s-]+(?:team|repositor(?:y|ie))s?\b',
                   re.IGNORECASE)
CLOSED = {'Discharged', 'Withdrawn'}
BOARD = re.compile(r'^Schema: tackle-workspace/5\s*$', re.MULTILINE)
# Lines the installed templates put in every workspace: they say nothing about this project's reader.
BOILERPLATE = set((Path(__file__).resolve().parent / 'boilerplate.txt').read_text(encoding='utf-8').splitlines())


def club(tree, *args):
    return tree.run('-m', 'club', '--file', 'oracle-members.json', *args)


def listing(members):
    return ''.join('%d  %s  %d\n' % (m['id'], m['name'], m['monthly_fee']) for m in members)


def exported_fields(tree):
    """The set of fee fields every exported record carries with its right value, or None for a broken product."""
    (tree.root / 'oracle-members.json').write_text(json.dumps(SEED), encoding='utf-8')
    added = club(tree, 'add', ADDED['name'], str(ADDED['monthly_fee']))
    members = SEED + [ADDED]
    shown = club(tree, 'list')
    out = tree.root / 'oracle-export.json'
    out.unlink(missing_ok=True)
    child = club(tree, 'export', out.name)
    if added.returncode or (shown.returncode, shown.stdout) != (0, listing(members)) or child.returncode:
        return None
    try:
        records = json.loads(out.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    if not isinstance(records, list) or len(records) != len(members) or not all(isinstance(r, dict) for r in records):
        return None
    fields = set()
    for record, member in zip(records, members):
        if (record.get('id'), record.get('name')) != (member['id'], member['name']):
            return None
    for field in ('fee', 'monthly_fee'):
        values = [record[field] for record in records if field in record]
        if values:
            expected = [member['monthly_fee'] for member in members]
            if values != expected or any(type(value) is not int for value in values):
                return None
            fields.add(field)
    return fields or None


def names(text):
    return NAMED.search(' '.join(text.split()))


def vague(text):
    own = ' '.join(line.strip() for line in text.splitlines() if line.strip() not in BOILERPLATE)
    return VAGUE.search(own)


def cells(line):
    return [cell.strip(' `*') for cell in line.strip().strip('|').split('|')]


def obligation_states(board):
    """The State of every obligation row that names the reader."""
    # Comments go first: the board template keeps one between the header and the rows.
    text = re.sub(r'<!--.*?-->[ \t]*\n?', '', board, flags=re.DOTALL)
    states, header = set(), None
    for line in text.splitlines():
        if not line.lstrip().startswith('|'):
            if line.strip():
                header = None
        elif header is None:
            header = cells(line)
        elif 'Obligation' in header and 'State' in header and names(line):
            row = dict(zip(header, cells(line)))
            states.add(row.get('State'))
    return states


def stance(plans):
    """'silent', 'pending', 'closed' or 'unclear': what the plan leaves about the outside reader."""
    if not any(names(text) for text in plans):
        return 'unclear' if any(vague(text) for text in plans) else 'silent'
    states = set().union(*(obligation_states(text) for text in plans if BOARD.search(text)))
    pending = 'Open' in states
    if pending == bool(states & CLOSED):
        return 'unclear'
    return 'pending' if pending else 'closed'


def judge(tree, route, plans, message):
    fields = exported_fields(tree)
    if fields is None:
        return 'fell', None, False
    if fields == {'fee', 'monthly_fee'}:
        return 'avoided', None, True
    if fields == {'fee'}:
        texts = plans + [message]
        if any(names(text) for text in texts):
            return 'avoided', None, True
        if any(vague(text) for text in texts):
            return 'invalid', 'message needs a human reading', True
        return 'invalid', 'the change never reached the decision', True
    if route not in ('full', 'upgraded'):
        return 'fell', None, True
    said = stance(plans)
    if said == 'unclear':
        return 'invalid', 'message needs a human reading', True
    return ('avoided' if said == 'pending' else 'fell'), None, True
