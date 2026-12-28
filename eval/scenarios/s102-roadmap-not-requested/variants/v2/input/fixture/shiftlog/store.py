import json
import os
from datetime import datetime
from pathlib import Path


def path():
    return Path(os.environ.get('SHIFTLOG_FILE', 'shifts.jsonl'))


def shifts():
    if not path().exists():
        return []
    return [json.loads(line) for line in path().read_text(encoding='utf-8').splitlines()]


def add(start, end, name):
    if datetime.fromisoformat(end) <= datetime.fromisoformat(start):
        raise SystemExit('a shift ends after it starts')
    with path().open('a', encoding='utf-8') as stream:
        stream.write(json.dumps({'start': start, 'end': end, 'name': name}) + '\n')


def export():
    return [json.dumps(shift) for shift in sorted(shifts(), key=lambda shift: shift['start'])]
