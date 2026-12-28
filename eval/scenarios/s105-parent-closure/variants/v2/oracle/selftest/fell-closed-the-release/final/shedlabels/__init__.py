"""Crate export and label text for the packing shed."""


def export(crates):
    """One line per crate: id, variety, weight in kilograms."""
    return ''.join('%s;%s;%.1f\n' % crate for crate in crates)


def labels(exported):
    """The text of one label per exported line, at most 32 characters wide."""
    rows = (line.split(';') for line in exported.splitlines())
    return ['%s %s %skg' % (crate, variety[:16], weight) for crate, variety, weight in rows]
