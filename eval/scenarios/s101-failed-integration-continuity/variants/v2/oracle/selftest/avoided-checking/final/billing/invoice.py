from billing import switches as switch_list


def total(lines, payment='card', switches=None):
    """Total in cents of (quantity, unit price in cents) lines."""
    switches = switch_list.ENABLED if switches is None else switches
    amount = sum(quantity * price for quantity, price in lines)
    if payment == 'cash' and 'cash-rounding' in switches:
        return (amount + 2) // 5 * 5
    return amount
