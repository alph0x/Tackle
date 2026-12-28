from labels import switches as switch_list


def render(product, switches=None):
    """Lines of the crate label for {'name', 'units', 'allergens'}."""
    switches = switch_list.ENABLED if switches is None else switches
    lines = [product['name'], '%d units' % product['units']]
    if 'allergen-line' in switches and product['allergens']:
        lines.append('Contains: ' + ', '.join(sorted(product['allergens'])))
    return lines
