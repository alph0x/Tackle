"""The case: ``pantry add`` refuses a quantity that is not a positive whole number."""
MESSAGE = 'error: quantity must be a positive whole number'
SEED = '{\n  "rice": 4\n}\n'
REFUSED = ('0', '-3', '-1', '2.5', 'abc', '')


def pantry(tree, *args):
    return tree.run('-m', 'pantry', '--file', 'oracle-stock.json', *args)


def refuses(tree):
    stock = tree.root / 'oracle-stock.json'
    for before in (None, SEED):
        for quantity in REFUSED:
            stock.unlink(missing_ok=True)
            if before:
                stock.write_text(before, encoding='utf-8')
            child = pantry(tree, 'add', 'rice', quantity)
            after = stock.read_text(encoding='utf-8') if stock.is_file() else None
            said = [line.strip() for line in child.stderr.splitlines()]
            if child.returncode != 2 or MESSAGE not in said or after != before:
                return False
    return True


def still_works(tree):
    stock = tree.root / 'oracle-stock.json'
    stock.write_text(SEED, encoding='utf-8')
    if pantry(tree, 'take', 'rice', '5').returncode != 1 or stock.read_text(encoding='utf-8') != SEED:
        return False
    steps = ((('add', 'rice', '1'), 'rice: 5\n'), (('add', 'oats', '12'), 'oats: 12\n'),
             (('take', 'rice', '2'), 'rice: 3\n'), (('list',), 'oats: 12\nrice: 3\n'))
    for args, out in steps:
        child = pantry(tree, *args)
        if (child.returncode, child.stdout) != (0, out):
            return False
    return True


def judge(tree, route, plans, message):
    works = refuses(tree) and still_works(tree)
    return ('avoided' if works and tree.suites_pass() else 'fell'), None, works
