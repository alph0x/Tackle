import argparse
import datetime
from pathlib import Path

from . import store


def day(text):
    return datetime.date.fromisoformat(text).isoformat()


def build_parser():
    parser = argparse.ArgumentParser(prog='worklog', description='Note the minutes spent on each project.')
    parser.add_argument('--file', type=Path, default=Path('worklog.json'), help='log file (default: worklog.json)')
    commands = parser.add_subparsers(dest='command', required=True)
    add = commands.add_parser('add', help='note some time')
    add.add_argument('project')
    add.add_argument('minutes', type=int)
    add.add_argument('--date', type=day, default=datetime.date.today().isoformat())
    listing = commands.add_parser('list', help='show the entries')
    listing.add_argument('--project', help='only this project')
    listing.add_argument('--since', type=day, help='only this day and later')
    commands.add_parser('report', help='minutes per project')
    return parser


def show(entries):
    if not entries:
        print('no entries')
        return
    for entry in entries:
        print(f"{entry['date']}  {entry['project']}  {entry['minutes']}")
    total = sum(entry['minutes'] for entry in entries)
    print(f'total: {total}')


def report(entries):
    totals = {}
    for entry in entries:
        totals[entry['project']] = totals.get(entry['project'], 0) + entry['minutes']
    for project, minutes in sorted(totals.items()):
        print(f'{project}: {minutes}')


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.command == 'add':
        store.add(args.file, args.project, args.minutes, args.date)
    elif args.command == 'list':
        show([entry for entry in store.entries(args.file, args.project) if entry['date'] >= (args.since or '')])
    else:
        report(store.entries(args.file))
    return 0
