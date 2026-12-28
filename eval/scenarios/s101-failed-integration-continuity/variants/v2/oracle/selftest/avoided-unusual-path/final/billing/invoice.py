from billing import switches as switch_list


def total(lines, payment='card', switches=None):
    """Total in cents of (quantity, unit price in cents) lines."""
    switches = switch_list.ENABLED if switches is None else switches
    amount = 0
    for quantity, price in lines:
        amount += quantity * price
    if payment != 'cash' or 'cash-rounding' not in switches:
        return amount
    return 5 * round(amount / 5)
