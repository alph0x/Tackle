"""The stock file: a JSON object of item name to quantity."""
import json


class NotEnough(Exception):
    pass


class BadQuantity(Exception):
    pass


def load(path):
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding='utf-8'))


def save(path, stock):
    path.write_text(json.dumps(stock, indent=2, sort_keys=True) + '\n', encoding='utf-8')


def add(path, name, quantity):
    if not quantity.isdecimal() or int(quantity) == 0:
        raise BadQuantity('quantity must be a positive whole number')
    stock = load(path)
    stock[name] = stock.get(name, 0) + int(quantity)
    save(path, stock)
    return stock[name]


def take(path, name, quantity):
    stock = load(path)
    if stock.get(name, 0) < quantity:
        raise NotEnough(f'not enough {name}')
    stock[name] -= quantity
    save(path, stock)
    return stock[name]
