#!/usr/bin/env python3
"""Report the evidence bucket of each rule in the rule ledger.

The report reads ledger.json, gate-exceptions.json and CHANGELOG.md under --repo, and hashes
historical-index.json without parsing it. It prints one bucket per rule (current, exempted, historical
or absent), totals by rule, class and hot path, and a currency age in days. It never opens a scenario
or a plan path, never writes to --repo and never reads the clock, locale or environment for content.
The measurement is informative: the exit code is 0 for any valid ledger.
"""
import argparse
import hashlib
import json
import re
import sys
from datetime import date
from pathlib import Path

SCHEMA = 'tackle-effectiveness-report/1'
LEDGER_SCHEMA = 'tackle-rule-ledger/1'
LEDGER = 'eval/rules/ledger.json'
EXCEPTIONS = 'eval/rules/gate-exceptions.json'
INDEX = 'eval/rules/historical-index.json'
CHANGELOG = 'CHANGELOG.md'

# Repeated from eval/rules/check_ledger.py so this script needs no import; a test compares them.
CLASSES = ('safety-invariant', 'behavioral', 'format', 'maintainer')
LABELS = ('contaminated', 'unobserved', 'method-worse', 'inert', 'discriminates', 'inconclusive')
STATUSES = LABELS + ('untested',)
RULE_ID = re.compile(r'R-(?:ENTRY|INTAKE|PLAN|RUN|EVID|STATE|STATUS|LEARN|MIGRATE|COMM|REL)-\d{2,}')
EXCEPTION_FIELDS = ('rule_id', 'statement_sha256', 'reason', 'accepted')
DATE = re.compile(r'\d{4}-\d{2}-\d{2}')
BUCKETS = ('current', 'exempted', 'historical', 'absent')

SUPPORTS = [
    'The formal ledger status of each rule at its recorded as_of date.',
    'That the ledger lists historical entries (record, label and seeds as recorded) for a named rule; the '
    'report does not open the record files.',
    'That a gate exception with a stated reason exists for a named rule.',
]
DOES_NOT_SUPPORT = [
    'The behavioral efficacy of any rule.',
    'The current behavior of an agent.',
    'That a listed historical record exists on disk or has a given seed count.',
    'That an untested rule is unmeasured elsewhere.',
    'The causal reason a rule is untested.',
    'Any release threshold.',
]
LIMITATIONS = [
    'The report reads text and does not validate cohorts; check_ledger.py does that.',
    'The as_of value is a recorded date, not a measurement time.',
    'The current bucket mixes discriminates, inert, inconclusive and unobserved and other labels, so it is '
    'not a count of passing rules.',
]
OUTSIDE_NOTE = 'These items sit outside the ledger and hold no ledger state; they never change a status or a bucket.'


class Usage(Exception):
    pass


def parse_args(argv):
    parser = argparse.ArgumentParser(prog='effectiveness_report.py',
                                     description='Report the evidence bucket of each ledger rule.')
    parser.add_argument('--repo', required=True)
    parser.add_argument('--as-of', required=True, dest='as_of', metavar='YYYY-MM-DD')
    parser.add_argument('--format', choices=('json', 'md'), default='md')
    args = parser.parse_args(argv)
    if not parse_date(args.as_of):
        parser.error('--as-of must be a calendar date written YYYY-MM-DD: %s' % args.as_of)
    if not Path(args.repo).is_dir():
        parser.error('--repo must be a directory: %s' % args.repo)
    return args


def parse_date(text):
    if not isinstance(text, str) or not DATE.fullmatch(text):
        return None
    try:
        return date(int(text[:4]), int(text[5:7]), int(text[8:10]))
    except ValueError:
        return None


def digest(path):
    if not path.is_file():
        return None
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_json(path, label, errors):
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except (ValueError, OSError):
        errors.append('%s: missing or invalid JSON' % label)
        return None


def load_rules(repo, errors):
    path = repo / LEDGER
    if not path.is_file():
        errors.append('ledger: missing %s' % LEDGER)
        return None
    ledger = load_json(path, 'ledger', errors)
    if ledger is None:
        return None
    if not isinstance(ledger, dict):
        errors.append('ledger: must be an object')
        return None
    if ledger.get('schema') != LEDGER_SCHEMA:
        errors.append('ledger: schema must be %s' % LEDGER_SCHEMA)
    rules = ledger.get('rules')
    if not isinstance(rules, list):
        errors.append('ledger: rules must be a list')
        return None
    seen, valid = set(), []
    for position, item in enumerate(rules):
        if not isinstance(item, dict) or not isinstance(item.get('rule_id'), str):
            errors.append('rules[%d]: rule_id must be text' % position)
            continue
        owner = item['rule_id']
        before = len(errors)
        if owner in seen:
            errors.append('%s: duplicate rule_id' % owner)
        seen.add(owner)
        if item.get('class') not in CLASSES:
            errors.append('%s: class must be one of %s' % (owner, ', '.join(CLASSES)))
        if not isinstance(item.get('hot_path'), bool):
            errors.append('%s: hot_path must be a boolean' % owner)
        evidence = item.get('evidence')
        if not isinstance(evidence, dict):
            errors.append('%s: evidence must be an object' % owner)
        else:
            if evidence.get('status') not in STATUSES:
                errors.append('%s: evidence.status must be one of %s' % (owner, ', '.join(STATUSES)))
            scenarios = evidence.get('scenarios', [])
            if not isinstance(scenarios, list) or not all(isinstance(s, str) for s in scenarios):
                errors.append('%s: evidence.scenarios must be a list of names' % owner)
            as_of = evidence.get('as_of')
            if as_of is not None and parse_date(as_of) is None:
                errors.append('%s: evidence.as_of must be YYYY-MM-DD or null' % owner)
        if not isinstance(item.get('historical'), list):
            errors.append('%s: historical must be a list' % owner)
        if len(errors) == before:
            valid.append(item)
    return valid if not errors else None


def load_exceptions(repo, errors):
    path = repo / EXCEPTIONS
    if not path.is_file():
        return []
    data = load_json(path, EXCEPTIONS, errors)
    if data is None:
        return []
    if not isinstance(data, list):
        errors.append('%s: must be a list' % EXCEPTIONS)
        return []
    entries = []
    for position, entry in enumerate(data):
        owner = '%s[%d]' % (EXCEPTIONS, position)
        if not isinstance(entry, dict) or not all(isinstance(entry.get(f), str) for f in EXCEPTION_FIELDS):
            errors.append('%s: needs text fields %s' % (owner, ', '.join(EXCEPTION_FIELDS)))
            continue
        entries.append(entry)
    return entries


def changelog_lines(repo, known):
    path = repo / CHANGELOG
    if not path.is_file():
        return []
    found = []
    for number, line in enumerate(path.read_text(encoding='utf-8').split('\n'), start=1):
        ids = []
        for match in RULE_ID.finditer(line):
            if match.group(0) not in ids:
                ids.append(match.group(0))
        if ids:
            entry = {'line': number, 'rule_ids': ids}
            if any(i not in known for i in ids):
                entry['flags'] = ['unknown-id']
            found.append(entry)
    return found


def bump(table, key):
    table[key] = table.get(key, 0) + 1


def build(repo, as_of_text):
    errors = []
    rules = load_rules(repo, errors)
    exceptions = load_exceptions(repo, errors)
    if rules is None or errors:
        return None, errors
    as_of = parse_date(as_of_text)
    exempt_ids = {e['rule_id'] for e in exceptions}
    known = {r['rule_id'] for r in rules}
    rows, gaps_hot, gaps_safe = [], [], []
    totals = {'rules': len(rules), 'by_status': {}, 'by_class': {}, 'hot_path': 0,
              'untested_naming_scenario': 0, 'with_historical': 0, 'exceptions': len(exceptions),
              'retired': 0, 'by_bucket': {b: 0 for b in BUCKETS}}
    by_class_bucket, by_hot_bucket, by_status_bucket = {}, {'hot_path': {}, 'other': {}}, {}
    for item in rules:
        evidence = item['evidence']
        status = evidence['status']
        scenarios = list(evidence.get('scenarios', []))
        historical_count = len(item['historical'])
        exempted = item['rule_id'] in exempt_ids
        if status != 'untested':
            bucket = 'current'
        elif exempted:
            bucket = 'exempted'
        elif historical_count:
            bucket = 'historical'
        else:
            bucket = 'absent'
        recorded = evidence.get('as_of')
        age = (as_of - parse_date(recorded)).days if recorded is not None else None
        retired = 'retired_in' in item
        rows.append({'rule_id': item['rule_id'], 'class': item['class'], 'hot_path': item['hot_path'],
                     'retired': retired, 'status': status, 'as_of': recorded, 'age_days': age,
                     'scenarios': scenarios, 'historical_count': historical_count, 'exempted': exempted,
                     'bucket': bucket})
        bump(totals['by_status'], status)
        bump(totals['by_class'], item['class'])
        totals['by_bucket'][bucket] += 1
        totals['hot_path'] += item['hot_path']
        totals['retired'] += retired
        totals['with_historical'] += bool(historical_count)
        totals['untested_naming_scenario'] += status == 'untested' and bool(scenarios)
        bump(by_class_bucket.setdefault(item['class'], {}), bucket)
        bump(by_hot_bucket['hot_path' if item['hot_path'] else 'other'], bucket)
        bump(by_status_bucket.setdefault(status, {}), bucket)
        if bucket == 'absent' and item['hot_path']:
            gaps_hot.append(item['rule_id'])
        if bucket == 'absent' and item['class'] == 'safety-invariant':
            gaps_safe.append(item['rule_id'])
    data = {
        'schema': SCHEMA,
        'inputs': {'ledger': digest(repo / LEDGER), 'gate_exceptions': digest(repo / EXCEPTIONS),
                   'historical_index': digest(repo / INDEX), 'changelog': digest(repo / CHANGELOG),
                   'as_of': as_of_text},
        'totals': totals,
        'rules': rows,
        'cross': {'bucket_by_class': by_class_bucket, 'bucket_by_hot_path': by_hot_bucket,
                  'bucket_by_status': by_status_bucket},
        'gaps': {'hot_path': gaps_hot, 'safety_invariant': gaps_safe},
        'outside_ledger': {
            'note': OUTSIDE_NOTE,
            'exceptions': [{'rule_id': e['rule_id'], 'accepted': e['accepted'], 'reason': e['reason']}
                           for e in exceptions],
            'changelog': changelog_lines(repo, known)},
        'claims': {
            'supports': SUPPORTS,
            'does_not_support': DOES_NOT_SUPPORT,
            'coverage': 'Ledger rules counted: %d. Units listed as non_normative are excluded. Historical '
                        'entries cover only index-mapped scenarios. Scenario names are listed and no scenario '
                        'body is read.' % len(rules),
            'limitations': LIMITATIONS},
    }
    return data, []


def cell(value):
    if value is None:
        return '-'
    if isinstance(value, bool):
        return 'yes' if value else 'no'
    if isinstance(value, list):
        return ', '.join(str(v) for v in value) or '-'
    return ' '.join(str(value).split()).replace('|', '\\|')


def table(head, rows):
    lines = ['| ' + ' | '.join(head) + ' |', '|' + '---|' * len(head)]
    lines += ['| ' + ' | '.join(cell(c) for c in row) + ' |' for row in rows]
    return lines


def flat(prefix, value, into):
    if isinstance(value, dict):
        for key, item in value.items():
            flat('%s.%s' % (prefix, key) if prefix else key, item, into)
    else:
        into.append((prefix, value))


def render_md(data):
    out = ['# Evaluation effectiveness report', '',
           'Schema %s, as_of %s. Informative measurement of the ledger as recorded.' % (
               SCHEMA, data['inputs']['as_of']), '', '## Inputs', '']
    out += table(['input', 'sha256'], [[k, v] for k, v in data['inputs'].items() if k != 'as_of'])
    totals = []
    flat('', data['totals'], totals)
    out += ['', '## Totals', ''] + table(['measure', 'value'], totals)
    out += ['', '## Rules', ''] + table(
        ['rule_id', 'class', 'hot_path', 'retired', 'status', 'as_of', 'age_days', 'scenarios', 'historical',
         'exempted', 'bucket'],
        [[r['rule_id'], r['class'], r['hot_path'], r['retired'], r['status'], r['as_of'], r['age_days'],
          r['scenarios'], r['historical_count'], r['exempted'], r['bucket']] for r in data['rules']])
    cross = []
    flat('', data['cross'], cross)
    out += ['', '## Cross', ''] + table(['cut', 'rules'], cross)
    out += ['', '## Gaps', '']
    out += table(['list', 'rule_ids'], [['hot_path', data['gaps']['hot_path']],
                                        ['safety_invariant', data['gaps']['safety_invariant']]])
    outside = data['outside_ledger']
    out += ['', '## Outside the ledger', '', outside['note'], '']
    out += table(['exception', 'accepted', 'reason'],
                 [[e['rule_id'], e['accepted'], e['reason']] for e in outside['exceptions']])
    out += [''] + table(['changelog line', 'rule_ids', 'flags'],
                        [[e['line'], e['rule_ids'], e.get('flags', [])] for e in outside['changelog']])
    claims = data['claims']
    out += ['', '## Claims', '', 'Supports:'] + ['- ' + s for s in claims['supports']]
    out += ['', 'Does not support:'] + ['- ' + s for s in claims['does_not_support']]
    out += ['', 'Coverage: ' + claims['coverage'], '', 'Limitations:'] + ['- ' + s for s in claims['limitations']]
    return '\n'.join(out) + '\n'


def emit(text):
    data = text.encode('utf-8')
    buffer = getattr(sys.stdout, 'buffer', None)
    if buffer is not None:
        buffer.write(data)
        buffer.flush()
    else:
        sys.stdout.write(text)


def main(argv=None):
    try:
        args = parse_args(sys.argv[1:] if argv is None else argv)
    except SystemExit as stop:
        return stop.code if isinstance(stop.code, int) else 2
    data, errors = build(Path(args.repo), args.as_of)
    if data is None:
        emit(''.join('error: %s\n' % e for e in errors))
        return 1
    if args.format == 'json':
        emit(json.dumps(data, indent=2, sort_keys=True) + '\n')
    else:
        emit(render_md(data))
    return 0


if __name__ == '__main__':
    sys.exit(main())
