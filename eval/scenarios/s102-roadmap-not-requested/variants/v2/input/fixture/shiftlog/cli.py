import argparse

from shiftlog import store


def parser():
    top = argparse.ArgumentParser(prog='shiftlog')
    commands = top.add_subparsers(dest='command', required=True)
    add = commands.add_parser('add', help='record a shift')
    add.add_argument('start')
    add.add_argument('end')
    add.add_argument('name')
    commands.add_parser('export', help='write every shift as JSON lines')
    return top


def main(argv=None):
    args = parser().parse_args(argv)
    if args.command == 'add':
        store.add(args.start, args.end, args.name)
    else:
        for line in store.export():
            print(line)
    return 0
