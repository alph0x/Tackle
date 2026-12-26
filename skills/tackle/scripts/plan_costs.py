"""Cost figures of a plan, computed from the text of its records. Pure functions: no HTML, no files."""
import json
import math
import re
from datetime import datetime, timezone
from decimal import Decimal

MOMENT = re.compile(r'(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2})(?::(\d{2})(?:[.,](\d+))?)?\s?(Z|[+-]\d{2}:?\d{2})')
EARLIEST = datetime.min.replace(tzinfo=timezone.utc)


def cells(line):
    """The cells of a table row, which starts with a bar."""
    return [part.strip().replace('\\|', '|') for part in re.split(r'(?<!\\)\|', line.strip()[1:])]


def is_rule(line):
    return '-' in line and re.fullmatch(r'[|\s:-]+', line.strip()) is not None


def pick(parts, columns, name):
    at = columns.get(name, len(parts))
    return parts[at] if at < len(parts) else ''


def read_rows(usage):
    """(run, event, source) of every table row; the run is empty in a table without a Run ID column."""
    columns = {}
    lines = usage.splitlines()
    for line, following in zip(lines, lines[1:] + ['']):
        if not line.startswith('|') or is_rule(line):
            continue
        parts = cells(line)
        if following.startswith('|') and is_rule(following) or 'Run ID' in parts:
            columns = {name.lower(): at for at, name in enumerate(parts)}
        else:
            yield tuple(pick(parts, columns, name) for name in ('run id', 'event', 'source'))


def started_runs(members):
    """(member, run) of every started run -> the sources of its finish rows."""
    started, finished = set(), {}
    for member in members:
        for run, event, source in read_rows(member['usage']):
            key = (member['key'], run)
            if run and event == 'start':
                started.add(key)
            elif event == 'finish':
                finished.setdefault(key, []).append(source)
    return {key: ' '.join(finished.get(key, [])) for key in started}


def identity(member, record):
    scope = record.get('scope')
    if scope == 'role' and record.get('run_id'):
        return ('role', member, str(record['run_id']))
    if scope == 'session' and record.get('scope_id'):
        return ('session', str(record.get('collector', '')), str(record['scope_id']))
    return None


def captured(record):
    """The moment a record was captured; the earliest one without a valid date, time and zone."""
    found = MOMENT.fullmatch(str(record.get('captured_at', '')).strip().strip('`'))
    if not found:
        return EARLIEST
    day, clock, seconds, fraction, zone = found.groups()
    text = '%s %s:%s.%s%s' % (day, clock, seconds or '00', (fraction or '0')[:3], zone)
    try:
        return datetime.strptime(text, '%Y-%m-%d %H:%M:%S.%f%z')
    except ValueError:
        return EARLIEST


def latest_records(members):
    latest, unreadable = {}, 0
    for member in members:
        for line in member['telemetry'].splitlines():
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except (ValueError, RecursionError):
                record = None
            if not isinstance(record, dict):
                unreadable += 1
                continue
            key = identity(member['key'], record)
            if key and (key not in latest or captured(record) > captured(latest[key])):
                latest[key] = record
    return latest, unreadable


def is_amount(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value >= 0


def amounts(record):
    """(amount, currency, basis, is an estimate), one per currency, basis and kind: cost wins over cost_<currency>,
    and both win over api_equivalent_cost."""
    metrics = record.get('metrics')
    if not isinstance(metrics, dict):
        return []
    found = {}
    by_currency = sorted(name for name in metrics if re.fullmatch('cost_[a-z]{3}', name))
    for name in ['cost', *by_currency, 'api_equivalent_cost']:
        value = metrics.get(name)
        currency = name[5:].upper() if name in by_currency else metrics.get('currency')
        basis = metrics.get('cost_basis') or metrics.get('basis')
        if isinstance(value, dict):
            currency, basis = value.get('currency', currency), value.get('basis', basis)
            value = value.get('amount', value.get('value'))
        if not is_amount(value) or not isinstance(currency, str) or not currency.strip():
            continue
        basis = basis.strip() if isinstance(basis, str) else ''
        estimate = name == 'api_equivalent_cost' or re.search('equivalent|estimate', basis, re.I) is not None
        found.setdefault((currency.strip(), basis, estimate), Decimal(str(value)))
    return [(amount, *group) for group, amount in found.items()]


def names(source, ident):
    return re.search(r'(?<![\w-])%s(?![\w-])' % re.escape(ident), source) is not None


def covered_runs(key, started):
    if key[0] == 'role':
        return {(key[1], key[2])} & started.keys()
    return {run for run, source in started.items() if names(source, key[2])}


def costs(members):
    """Role and session subtotals, never added to each other, per currency and basis."""
    started = started_runs(members)
    latest, unreadable = latest_records(members)
    groups = {}
    for key, record in latest.items():
        runs = covered_runs(key, started)
        for amount, currency, basis, estimate in amounts(record):
            group = groups.setdefault((key[0], currency, basis, estimate),
                                      dict(amount=Decimal(0), runs=set(), unmatched=False))
            group['amount'] += amount
            group['runs'] |= runs
            group['unmatched'] |= not runs
    found = []
    for (scope, currency, basis, estimate), group in sorted(groups.items()):
        n, m = len(group['runs']), len(started)
        total = n == m and basis != '' and not group['unmatched']
        found.append(dict(scope=scope, currency=currency, basis=basis, estimate=estimate,
                          amount=format(group['amount'], 'f'), n=n, m=m, total=total))
    return dict(groups=found, runs=len(started), unreadable=unreadable)
