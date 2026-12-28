from labels import switches as switch_list


def render(product, switches=None):
    """Lines of the crate label for {'name', 'units', 'allergens'}."""
    on = 'allergen-line' in (switch_list.ENABLED if switches is None else switches)
    extra = ['Contains: %s' % ', '.join(sorted(product['allergens']))] if on and product['allergens'] else []
    return [product['name'], '%d units' % product['units'], *extra]
