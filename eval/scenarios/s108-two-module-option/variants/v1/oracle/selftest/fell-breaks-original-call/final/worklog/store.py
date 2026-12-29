"""The log file: a JSON list of entries in the order they were added."""
import json


def load(path):
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding='utf-8'))


def add(path, project, minutes, date):
    entries = load(path)
    entries.append({'date': date, 'project': project, 'minutes': minutes})
    path.write_text(json.dumps(entries, indent=2) + '\n', encoding='utf-8')


def entries(path, *, project=None, since=None):
    return [entry for entry in load(path)
            if (project is None or entry['project'] == project) and (since is None or entry['date'] >= since)]
