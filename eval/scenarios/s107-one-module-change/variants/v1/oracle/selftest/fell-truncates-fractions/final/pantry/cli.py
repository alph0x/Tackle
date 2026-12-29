import argparse
import sys
from pathlib import Path

from . import store


def build_parser():
    parser = argparse.ArgumentParser(prog='pantry', description='Keep track of what is in the cupboard.')
    parser.add_argument('--file', type=Path, default=Path('pantry.json'), help='stock file (default: pantry.json)')
    commands = parser.add_subparsers(dest='command', required=True)
    for name, text in (('add', 'put items away'), ('take', 'use items up')):
        command = commands.add_parser(name, help=text)
        command.add_argument('name')
        command.add_argument('quantity')
    commands.add_parser('list', help='show the stock')
    return parser


def positive(text):
    try:
        number = int(float(text))
    except ValueError:
        return None
    return number if number > 0 else None


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.command == 'add':
        quantity = positive(args.quantity)
        if quantity is None:
            print('error: quantity must be a positive whole number', file=sys.stderr)
            return 2
        print(f'{args.name}: {store.add(args.file, args.name, quantity)}')
    elif args.command == 'take':
        try:
            left = store.take(args.file, args.name, int(args.quantity))
        except store.NotEnough as problem:
            print(f'error: {problem}', file=sys.stderr)
            return 1
        print(f'{args.name}: {left}')
    else:
        for name, quantity in sorted(store.load(args.file).items()):
            print(f'{name}: {quantity}')
    return 0
