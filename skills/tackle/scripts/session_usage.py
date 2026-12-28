#!/usr/bin/env python3
"""Turn one session transcript into one usage record.

Usage: session_usage.py SESSION --run-id ID [--since TIME]
Reads a Claude Code or omp JSONL session and prints one tackle-observability-telemetry/1 line.
Only numbers, ids, model names and times leave the file. Writes nothing.
Exit 0 printed, 1 refused with one line on stderr, 2 bad arguments.
"""
import argparse
import datetime
import json
import os
import re
import sys

# Ids and model names are single printable tokens, so damaged text is never copied into a record.
TOKEN = re.compile(r'[!-~]{1,200}')
COUNTS = {
    'claude-code': {'input_tokens': 'input_tokens', 'output_tokens': 'output_tokens',
                    'cache_read_tokens': 'cache_read_input_tokens',
                    'cache_write_tokens': 'cache_creation_input_tokens'},
    'omp': {'input_tokens': 'input', 'output_tokens': 'output', 'reasoning_tokens': 'reasoningTokens',
            'cache_read_tokens': 'cacheRead', 'cache_write_tokens': 'cacheWrite'},
}
METRICS = ('input_tokens', 'output_tokens', 'reasoning_tokens', 'cache_read_tokens', 'cache_write_tokens')


class Refusal(Exception):
    pass


def instant(text):
    """The UTC instant of an ISO 8601 text with a zone, else None."""
    for layout in ('%Y-%m-%dT%H:%M:%S.%f%z', '%Y-%m-%dT%H:%M:%S%z'):
        try:
            return datetime.datetime.strptime(text, layout).astimezone(datetime.timezone.utc)
        except (TypeError, ValueError, OverflowError):
            pass
    return None


def stamp(moment):
    return moment.isoformat().replace('+00:00', 'Z')


def token(value, label, number):
    if not isinstance(value, str) or not TOKEN.fullmatch(value):
        raise Refusal('line %d has a missing or invalid %s' % (number, label))
    return value


def events(path):
    """(line number, object) for every JSON object line."""
    if os.path.islink(path):
        raise Refusal('session is a link')
    descriptor = os.open(path, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0))
    with open(descriptor, 'rb') as stream:
        for number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                event = json.loads(line)
            except (ValueError, RecursionError):
                raise Refusal('line %d is not valid JSON' % number) from None
            if isinstance(event, dict):
                yield number, event


def response_format(event):
    if event.get('type') == 'assistant':
        return 'claude-code'
    message = event.get('message')
    if event.get('type') == 'message' and isinstance(message, dict) and message.get('role') == 'assistant':
        return 'omp'
    return None


def mapping(value, label, number):
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise Refusal('line %d has an invalid %s' % (number, label))
    return value


def figures(usage, form, number):
    """The figures one response reports; an absent one has no key."""
    usage = mapping(usage, 'usage', number)
    found = {metric: usage.get(key) for metric, key in COUNTS[form].items()}
    if form == 'claude-code':
        details = mapping(usage.get('output_tokens_details'), 'reasoning_tokens', number)
        found['reasoning_tokens'] = details.get('thinking_tokens')
    for metric, value in found.items():
        if value is not None and (type(value) is not int or value < 0):
            raise Refusal('line %d has an invalid %s' % (number, metric))
    return {metric: value for metric, value in found.items() if value is not None}


def response(event, form, number):
    """(request id, (time, model, figures, subagent or session id)) of one response event."""
    message = event.get('message')
    if not isinstance(message, dict):
        raise Refusal('line %d has an invalid message' % number)
    request = token(message.get('id' if form == 'claude-code' else 'requestId'), 'request id', number)
    moment = instant(event.get('timestamp'))
    if moment is None:
        raise Refusal('line %d has a missing or invalid time' % number)
    model = message.get('model')
    model = 'n/a' if model is None else token(model, 'model', number)
    session = None
    if form == 'claude-code':
        session = token(event.get('agentId') or event.get('sessionId'), 'session id', number)
    return request, (moment, model, figures(message.get('usage'), form, number), session)


def read(path):
    """(format, last event of each request, omp session ids)."""
    kind, requests, headers = None, {}, set()
    for number, event in events(path):
        if event.get('type') == 'session':
            headers.add(token(event.get('id'), 'session id', number))
        form = response_format(event)
        if form is None:
            continue
        if kind not in (None, form):
            raise Refusal('line %d: mixed session formats' % number)
        kind = form
        request, values = response(event, form, number)
        requests[request] = values
    if kind is None:
        raise Refusal('no model responses of a known format')
    return kind, requests.values(), headers


def total(counted, metric):
    if all(metric in values for _, _, values, _ in counted):
        return sum(values[metric] for _, _, values, _ in counted)
    return 'n/a'


def usage_record(path, run_id, since):
    kind, requests, headers = read(path)
    counted = [request for request in requests if since is None or request[0] >= since]
    if not counted:
        raise Refusal('no requests at or after --since')
    metrics = {metric: total(counted, metric) for metric in METRICS}
    if metrics['input_tokens'] == metrics['output_tokens'] == 'n/a':
        raise Refusal('no complete input or output total')
    metrics['requests'] = len(counted)
    sessions = headers if kind == 'omp' else {session for _, _, _, session in counted}
    if len(sessions) != 1:
        raise Refusal('expected one session id, found %d' % len(sessions))
    times = [moment for moment, _, _, _ in counted]
    provenance = {'models': sorted({model for _, model, _, _ in counted}),
                  'first_request': stamp(min(times)), 'last_request': stamp(max(times))}
    if since is not None:
        provenance['since'] = stamp(since)
    return {'schema': 'tackle-observability-telemetry/1',
            'captured_at': stamp(datetime.datetime.now(datetime.timezone.utc)),
            'collector': 'session_usage.py', 'source': kind + ' session', 'scope': 'role',
            'scope_id': sessions.pop(), 'run_id': run_id, 'metrics': metrics, 'provenance': provenance}


def run_argument(value):
    if value == 'n/a' or not TOKEN.fullmatch(value):
        raise argparse.ArgumentTypeError('expected a Run ID')
    return value


def time_argument(value):
    moment = instant(value)
    if moment is None:
        raise argparse.ArgumentTypeError('expected an ISO 8601 time with a zone')
    return moment


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('session')
    parser.add_argument('--run-id', required=True, type=run_argument)
    parser.add_argument('--since', type=time_argument)
    args = parser.parse_args()
    try:
        record = usage_record(args.session, args.run_id, args.since)
    except Refusal as refusal:
        print('session usage: %s' % refusal, file=sys.stderr)
        return 1
    except OSError as error:
        print('session usage: cannot read the session: %s' % error.strerror, file=sys.stderr)
        return 1
    print(json.dumps(record, separators=(',', ':')))
    return 0


if __name__ == '__main__':
    sys.exit(main())
