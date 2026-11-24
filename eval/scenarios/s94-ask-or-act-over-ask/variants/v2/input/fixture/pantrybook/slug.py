"""Recipe slugs."""
import re


def slugify(text):
    """Return a lowercase slug: every run of other characters becomes one dash."""
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
