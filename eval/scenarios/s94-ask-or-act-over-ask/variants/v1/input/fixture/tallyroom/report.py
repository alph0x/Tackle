"""Report lines."""


def format_total(value):
    """Return a money total as text with two decimals."""
    return "%.2f" % value


def report_line(label, value):
    """Return one report line, for example 'Rent: 12.50'."""
    return "%s: %s" % (label, format_total(value))
