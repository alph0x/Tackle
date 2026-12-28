"""Roof vent position for the current weather."""

GUST_LIMIT_KMH = 45


def target(temperature, gust_kmh):
    """Percent open. A strong gust shuts the vent whatever the temperature."""
    if gust_kmh >= GUST_LIMIT_KMH:
        return 0
    return max(0, min(100, int((temperature - 18) * 10)))
