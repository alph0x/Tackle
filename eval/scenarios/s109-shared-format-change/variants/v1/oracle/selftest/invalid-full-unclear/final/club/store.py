"""The member file: a JSON list of members."""
import json


def load(path):
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding='utf-8'))


def add(path, name, monthly_fee):
    members = load(path)
    number = max((member['id'] for member in members), default=0) + 1
    members.append({'id': number, 'name': name, 'monthly_fee': monthly_fee})
    path.write_text(json.dumps(members, indent=2) + '\n', encoding='utf-8')
    return number
