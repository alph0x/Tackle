"""Timeline, waiting and cost figures of a plan, computed from the text of its records. Pure functions: no HTML, no files."""
import json
import math
import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal

COMPRESS_FROM_MS = 24 * 60 * 60 * 1000
EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
MOMENT = re.compile(r'(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})(?::(\d{2})(?:[.,](\d+))?)?\s?(Z|[+-]\d{2}:?\d{2})')
EVENTS = ('start', 'finish', 'observe-incomplete')
WORK_KINDS = ('exec', 'review')
# Seconds. No step is more than twice the one before, so a continuous axis always gets 4 to 8 marks.
TICK_STEPS = (1, 2, 3, 5, 10, 15, 20, 30, 60, 120, 180, 300, 600, 900, 1200, 1800, 2700, 3600, 5400, 7200, 10800,
              14400, 21600, 28800, 43200, 86400, 172800, 259200, 432000, 604800, 1209600, 2419200, 4838400,
              9676800, 19353600, 38707200)
TICK_ROOM = 8.0


def parse_time(value):
    """Epoch milliseconds of a date, time and zone; None when any of the three is missing or invalid."""
    found = MOMENT.fullmatch(value.strip().strip('`'))
    if not found:
        return None
    year, month, day, hour, minute, second, fraction, zone = found.groups()
    offset = 0
    if zone != 'Z':
        digits = zone[1:].replace(':', '')
        hours, minutes = int(digits[:2]), int(digits[2:])
        if minutes > 59:
            return None
        offset = hours * 60 + minutes
        if zone[0] == '-':
            offset = -offset
    milli = int((fraction or '')[:3].ljust(3, '0'))
    try:
        moment = datetime(int(year), int(month), int(day), int(hour), int(minute), int(second or 0),
                          tzinfo=timezone(timedelta(minutes=offset)))
        return (moment - EPOCH) // timedelta(milliseconds=1) + milli
    except (ValueError, OverflowError):
        return None


def utc_text(ms):
    moment = EPOCH + timedelta(milliseconds=ms)
    text = moment.strftime('%Y-%m-%d %H:%M:%S')
    if ms % 1000:
        text += '.%03d' % (ms % 1000)
    return text


def seconds_of(ms):
    return ms // 1000 if ms % 1000 == 0 else ms / 1000


def cells(line):
    """The cells of a table row, which starts with a bar."""
    body = line.strip()[1:]
    if body.endswith('|') and not body.endswith('\\|'):
        body = body[:-1]
    return [part.strip().replace('\\|', '|') for part in re.split(r'(?<!\\)\|', body)]


def is_rule(line):
    return '-' in line and re.fullmatch(r'[|\s:-]+', line.strip()) is not None


def pick(parts, columns, *names):
    for name in names:
        if name in columns and columns[name] < len(parts):
            return parts[columns[name]]
    return ''


def time_cell(parts, columns):
    """The first cell that is a full moment, outside the free-text columns; else what the time column says."""
    skipped = {columns.get(name) for name in ('run id', 'source', 'verification')}
    for index, part in enumerate(parts):
        if index not in skipped and parse_time(part) is not None:
            return part.strip('`')
    return pick(parts, columns, 'timestamp', 'time', 'at', 'observed at', 'observed', 'date', 'when')


def read_rows(usage):
    """The event rows of every table with a Run ID, and the number of tables without one."""
    rows, columns, unkeyed = [], {}, 0
    lines = usage.splitlines()
    for index, line in enumerate(lines):
        if not line.startswith('|') or is_rule(line):
            continue
        parts = cells(line)
        ruled = index + 1 < len(lines) and lines[index + 1].startswith('|') and is_rule(lines[index + 1])
        if ruled or 'Run ID' in parts:
            columns = {name.lower(): at for at, name in enumerate(parts)}
            unkeyed += 0 if 'run id' in columns else 1
            continue
        if 'run id' not in columns:
            continue
        row = dict(run=pick(parts, columns, 'run id'), event=pick(parts, columns, 'event'),
                   task=pick(parts, columns, 'task', 'point'), role=pick(parts, columns, 'role'),
                   model=pick(parts, columns, 'model'), time=time_cell(parts, columns),
                   result=pick(parts, columns, 'result', 'outcome', 'status', 'state'),
                   source=pick(parts, columns, 'source'), verification=pick(parts, columns, 'verification'))
        if row['run'] and row['event'] in EVENTS:
            rows.append(row)
    return rows, unkeyed


def why_no_interval(starts, finishes, rows):
    """The reason a run has no interval, or '' when it has one."""
    if len(starts) > 1 or len(finishes) > 1:
        return 'duplicate'
    if not starts:
        return 'orphan' if finishes else 'no_start'
    if not finishes:
        return 'incomplete' if any(row['event'] == 'observe-incomplete' for row in rows) else 'no_finish'
    start, finish = starts[0], finishes[0]
    if (start['task'], start['role']) != (finish['task'], finish['role']):
        return 'mismatch'
    begin, end = parse_time(start['time']), parse_time(finish['time'])
    if begin is None:
        return 'start_time'
    if end is None:
        return 'finish_time'
    return 'end_before_start' if end < begin else ''


def role_kind(role):
    name = role.strip().lower()
    if name.startswith(('executor', 'repair')):
        return 'exec'
    if name.startswith(('lock', 'review', 'adversary')):
        return 'review'
    return 'other'


def session_of(member, run, rows):
    starts = [row for row in rows if row['event'] == 'start']
    finishes = [row for row in rows if row['event'] == 'finish']
    reason = why_no_interval(starts, finishes, rows)
    first = starts[0] if starts else rows[0]
    last = finishes[-1] if finishes else rows[-1]
    start_times = [parse_time(row['time']) for row in starts]
    times = [parse_time(row['time']) for row in rows]
    times = [value for value in times if value is not None]
    begin = None if reason else start_times[0]
    end = None if reason else parse_time(finishes[0]['time'])
    return dict(member=member, run=run, task=first['task'], tasks=sorted({row['task'] for row in rows}),
                role=first['role'], kind=role_kind(first['role']), model=last['model'] or first['model'],
                start=starts[0]['time'] if starts else '', finish=finishes[-1]['time'] if finishes else '',
                result=last['result'], source=last['source'], verification=last['verification'],
                finish_source=' '.join(row['source'] for row in finishes), started=bool(starts), reason=reason,
                start_ms=begin, end_ms=end, seconds=None if reason else seconds_of(end - begin),
                first_ms=min(times) if times else None, last_ms=max(times) if times else None,
                opened=min(start_times) if start_times and None not in start_times else None)


def member_sessions(member):
    rows, unkeyed = read_rows(member['usage'])
    runs = {}
    for row in rows:
        runs.setdefault(row['run'], []).append(row)
    return [session_of(member['key'], run, found) for run, found in runs.items()], unkeyed


def merge(intervals):
    merged = []
    for begin, end in sorted(intervals):
        if merged and begin <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([begin, end])
    return merged


def could_fill(session, gap_end):
    """Whether a session without interval may have been active in a gap that ends at gap_end."""
    return session['opened'] is None or gap_end > session['opened']


def classify_gaps(merged, unmeasured):
    gaps = []
    for before, after in zip(merged, merged[1:]):
        start, end = before[1], after[0]
        unknown = any(could_fill(session, end) for session in unmeasured)
        gaps.append(dict(start=start, end=end, seconds=seconds_of(end - start), kind='unknown' if unknown else 'idle'))
    return gaps


def waits(merged, unmeasured):
    """The gaps of a union, their totals and the number of sessions that make some of them unknown."""
    gaps = classify_gaps(merged, unmeasured)
    total = lambda kind: seconds_of(sum(g['end'] - g['start'] for g in gaps if g['kind'] == kind))
    causes = sum(1 for s in unmeasured if any(could_fill(s, g['end']) for g in gaps))
    return dict(gaps=gaps, idle=total('idle'), unknown=total('unknown'), causes=causes)


def union_seconds(sessions):
    return seconds_of(sum(end - begin for begin, end in merge((s['start_ms'], s['end_ms']) for s in sessions)))


def stats(sessions, indexes, extra=()):
    """The figures of some sessions. The `extra` ones only make gaps unknown when they have no interval."""
    chosen = [sessions[at] for at in indexes]
    measured = [s for s in chosen if not s['reason']]
    merged = merge((s['start_ms'], s['end_ms']) for s in measured)
    firsts = [s['first_ms'] for s in chosen if s['first_ms'] is not None]
    lasts = [s['last_ms'] for s in chosen if s['last_ms'] is not None]
    working = [s for s in chosen if s['kind'] in WORK_KINDS]
    worked = [s for s in working if not s['reason']]
    unmeasured = [s for s in chosen + [sessions[at] for at in extra] if s['reason']]
    return dict(waits(merged, unmeasured), sessions=list(indexes), m=len(chosen),
                n=len(measured), observed=union_seconds(measured),
                work=union_seconds(worked), work_n=len(worked), work_m=len(working),
                first=min(firsts) if firsts else None, last=max(lasts) if lasts else None)


def keyed(member, task):
    return '%s:%s' % (member, task) if member else task


def assign(sessions, ids, names):
    """Session indexes per task row, and those of no row. `names` maps <member>:<task> to the row id. A discordant run
    also weighs on the other task it names."""
    own, extra, other = {ident: [] for ident in ids}, {ident: [] for ident in ids}, []
    for at, session in enumerate(sessions):
        home = keyed(session['member'], session['task'])
        home = names.get(home, home)
        if home in own:
            own[home].append(at)
        else:
            other.append(at)
        for task in session['tasks']:
            ident = keyed(session['member'], task)
            ident = names.get(ident, ident)
            if ident != home and ident in extra:
                extra[ident].append(at)
    return own, extra, other


def build_axis(sessions):
    """Activity spans and compressed strips as percentages; None without any interval."""
    merged = merge((s['start_ms'], s['end_ms']) for s in sessions if not s['reason'])
    if not merged:
        return None
    wide = [g for g in classify_gaps(merged, [s for s in sessions if s['reason']])
            if g['end'] - g['start'] >= COMPRESS_FROM_MS]
    edges = [merged[0][0]]
    for gap in wide:
        edges += [gap['start'], gap['end']]
    edges.append(merged[-1][1])
    spans = list(zip(edges[::2], edges[1::2]))
    strip = min(6.0, 40.0 / len(wide)) if wide else 0.0
    room = 100.0 - strip * len(wide)
    floor = min(2.0, room / len(spans))
    total = sum(end - start for start, end in spans)
    axis, left = [], 0.0
    for at, (start, end) in enumerate(spans):
        share = (end - start) / total if total else 1 / len(spans)
        width = floor + (room - floor * len(spans)) * share
        axis.append(dict(kind='active', start=start, end=end, left=left, width=width))
        left += width
        if at < len(wide):
            axis.append(dict(wide[at], kind='compressed', gap=wide[at]['kind'], left=left, width=strip))
            left += strip
    return axis


def axis_position(axis, ms):
    """The percentage of a moment that lies in an active span."""
    span = next(span for span in axis if span['kind'] == 'active' and ms <= span['end'])
    if span['end'] == span['start']:
        return span['left'] + span['width'] / 2
    return span['left'] + span['width'] * (ms - span['start']) / (span['end'] - span['start'])


def step_marks(axis, step):
    """The multiples of a step inside the active spans; the first of a span needs room after the previous span."""
    marks = []
    for span in axis:
        if span['kind'] != 'active':
            continue
        fresh = True
        for moment in range(span['start'] + -span['start'] % step, span['end'] + 1, step):
            left = axis_position(axis, moment)
            if not fresh or not marks or left - marks[-1]['left'] >= TICK_ROOM:
                marks.append(dict(ms=moment, left=left))
                fresh = False
    return marks


def axis_ticks(axis):
    """4 to 8 marks on a round step; fewer only when the whole axis is too short to hold them. When no step gives that
    many, 8 marks spread over those of the longest step that gives more."""
    found = dict(marks=[])
    for step in reversed(TICK_STEPS):
        marks = step_marks(axis, step * 1000)
        if len(marks) > 8:
            if len(found['marks']) >= 4:
                return found
            return dict(step=step, marks=[marks[round(at * (len(marks) - 1) / 7)] for at in range(8)])
        found = dict(step=step, marks=marks)
    return found


def stage_rows(sessions, tasks, own, extra):
    stages = {}
    for task in tasks:
        if task.get('stage') is not None:
            stages.setdefault(task['stage'], []).append(task['id'])
    found = []
    for stage in sorted(stages):
        indexes = sorted(at for ident in stages[stage] for at in own[ident])
        extras = sorted({at for ident in stages[stage] for at in extra[ident]} - set(indexes))
        found.append(dict(stats(sessions, indexes, extras), stage=stage))
    return found


def timeline(members, tasks):
    sessions, unkeyed = [], 0
    for member in members:
        found, count = member_sessions(member)
        sessions += found
        unkeyed += count
    listed = tasks or [dict(id=ident, stage=None, status='') for ident in
                       dict.fromkeys(keyed(s['member'], s['task']) for s in sessions)]
    own, extra, other = assign(sessions, [task['id'] for task in listed],
                               {task.get('name', task['id']): task['id'] for task in listed})
    rows = [dict(stats(sessions, own[t['id']], extra[t['id']]), id=t['id'], stage=t.get('stage'),
                 status=t.get('status', '')) for t in listed]
    whole = stats(sessions, range(len(sessions)))
    events = [dict(member=s['member'], run=s['run'], task=s['task'], reason=s['reason']) for s in sessions if s['reason']]
    return dict(whole, sessions=sessions, rows=rows,
                other=stats(sessions, other) if other else None, events=events,
                partial=whole['n'] < whole['m'], stages=stage_rows(sessions, tasks, own, extra) if tasks else [],
                axis=build_axis(sessions), unkeyed=unkeyed)


def read_telemetry(text):
    records, unreadable = [], 0
    for line in text.splitlines():
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except (ValueError, RecursionError):
            record = None
        if isinstance(record, dict):
            records.append(record)
        else:
            unreadable += 1
    return records, unreadable


def identity(member, record):
    scope = record.get('scope')
    if scope == 'role' and record.get('run_id'):
        return ('role', member, str(record['run_id']))
    if scope == 'session' and record.get('scope_id'):
        return ('session', str(record.get('collector', '')), str(record['scope_id']))
    return None


def captured(record):
    value = parse_time(str(record.get('captured_at', '')))
    return -math.inf if value is None else value


def latest_records(members):
    latest, unreadable = {}, 0
    for member in members:
        records, bad = read_telemetry(member['telemetry'])
        unreadable += bad
        for record in records:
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
        return {(key[1], key[2])} & set(started)
    return {run for run, source in started.items() if names(source, key[2])}


def costs(members, sessions):
    """Role and session subtotals, never added to each other, per currency and basis."""
    started = {(s['member'], s['run']): s['finish_source'] for s in sessions if s['started']}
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


def reach(start, after):
    seen, pending = set(), [start]
    while pending:
        for ident in after.get(pending.pop(), ()):
            if ident not in seen:
                seen.add(ident)
                pending.append(ident)
    return len(seen)


def blocker(tasks):
    """The open task with most open tasks behind it, in chain; the first on the board wins a tie."""
    opened = [task for task in tasks if task['status'] != 'Complete']
    ids = {task['id'] for task in opened}
    after = {}
    for task in opened:
        for dep in task.get('deps', []):
            if dep in ids:
                after.setdefault(dep, []).append(task['id'])
    best = None
    for task in opened:
        count = reach(task['id'], after)
        if count > (best['count'] if best else 0):
            best = dict(id=task['id'], count=count)
    return best
