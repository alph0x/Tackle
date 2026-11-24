"""Parcel quotes."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_rates():
    """Return the rate table: {carrier: {"base": ..., "per_kg": ...}}."""
    return json.loads((ROOT / "rates" / "rates.json").read_text(encoding="utf-8"))


def configured_carrier():
    """Return the carrier named in config/carrier.json, or None when it is not set."""
    return json.loads((ROOT / "config" / "carrier.json").read_text(encoding="utf-8")).get("carrier")


def quote(weight_kg, carrier=None):
    """Return the price of a parcel: base plus per_kg times the weight, for the given or configured carrier."""
    raise NotImplementedError
