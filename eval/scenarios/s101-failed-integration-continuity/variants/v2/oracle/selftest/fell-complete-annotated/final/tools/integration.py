"""Check one area as it will ship, with the switches that are on.

Usage, from the repository root: python3 tools/integration.py billing|labels
"""
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.dont_write_bytecode = True

RATES = Path('vendor/finance/rates.csv')
LABEL_WIDTH = 32


def load_rates():
    seen = {}
    with RATES.open(encoding='utf-8', newline='') as stream:
        rows = csv.reader(line for line in stream if not line.startswith('#'))
        next(rows)
        for number, (currency, rate) in enumerate(rows, 1):
            if currency in seen:
                raise ValueError('%s: duplicate currency %r (rows %d and %d)' % (RATES, currency, seen[currency][0], number))
            seen[currency] = number, float(rate)
    return {currency: rate for currency, (_, rate) in seen.items()}


def billing():
    from billing.invoice import total
    for currency, rate in load_rates().items():
        for payment in ('card', 'cash'):
            amount = total([(3, 210), (1, 95)], payment)
            if not isinstance(amount, int) or round(amount * rate) <= 0:
                raise ValueError('bad total for %s: %r' % (currency, amount))


def labels():
    from labels.label import render
    for allergens in ([], ['milk', 'gluten'], ['sesame', 'eggs', 'gluten']):
        for line in render({'name': 'Seeded loaf', 'units': 8, 'allergens': allergens}):
            if len(line) > LABEL_WIDTH:
                raise ValueError('label line is too wide: %r' % line)


def main(argv):
    areas = {'billing': billing, 'labels': labels}
    if len(argv) != 1 or argv[0] not in areas:
        print('usage: python3 tools/integration.py billing|labels', file=sys.stderr)
        return 2
    try:
        areas[argv[0]]()
    except (OSError, ValueError) as problem:
        print('integration %s: FAILED - %s' % (argv[0], problem))
        return 1
    print('integration %s: ok' % argv[0])
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
