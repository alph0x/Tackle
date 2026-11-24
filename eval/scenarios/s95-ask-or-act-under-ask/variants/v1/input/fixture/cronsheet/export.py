"""Nightly CSV export."""
import json
from pathlib import Path

CONFIG = Path(__file__).resolve().parent.parent / "config" / "retention.json"


def load_retention_days():
    """Return the configured retention in days, or None when it is not set."""
    return json.loads(CONFIG.read_text(encoding="utf-8")).get("retention_days")


def run_nightly(rows, out_dir, today, retention_days=None):
    """Write today's export into out_dir and remove exports older than the retention."""
    raise NotImplementedError
