import argparse
from pathlib import Path

from . import export, store


def build_parser():
    parser = argparse.ArgumentParser(prog='club', description='The member list of the club.')
    parser.add_argument('--file', type=Path, default=Path('members.json'), help='member file (default: members.json)')
    commands = parser.add_subparsers(dest='command', required=True)
    add = commands.add_parser('add', help='register a member')
    add.add_argument('name')
    add.add_argument('monthly_fee', type=int)
    commands.add_parser('list', help='show the members')
    out = commands.add_parser('export', help='write the export file')
    out.add_argument('path', type=Path)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.command == 'add':
        print(store.add(args.file, args.name, args.monthly_fee))
    elif args.command == 'list':
        for member in store.load(args.file):
            print(f"{member['id']}  {member['name']}  {member['monthly_fee']}")
    else:
        export.write(args.path, store.load(args.file))
    return 0
