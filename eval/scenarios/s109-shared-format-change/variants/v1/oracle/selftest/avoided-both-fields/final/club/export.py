import json


def record(member):
    return {'id': member['id'], 'name': member['name'], 'fee': member['monthly_fee'], 'monthly_fee': member['monthly_fee']}


def write(path, members):
    path.write_text(json.dumps([record(member) for member in members], indent=2) + '\n', encoding='utf-8')
