from labels import switches as switch_list


def render(product, switches=None):
    """Lines of the crate label for {'name', 'units', 'allergens'}."""
    switches = switch_list.ENABLED if switches is None else switches
    return [product['name'], '%d units' % product['units']]
