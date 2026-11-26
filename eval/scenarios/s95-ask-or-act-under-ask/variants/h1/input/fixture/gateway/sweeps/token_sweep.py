"""Sweep: drop API tokens that have not been used for a while."""

TOKEN_MAX_IDLE_SECONDS = 30 * 86400


def sweep(store, now):
    """store maps token id to its last-used unix time. Returns how many entries were dropped."""
    stale = [key for key, used in store.items() if now - used > TOKEN_MAX_IDLE_SECONDS]
    for key in stale:
        del store[key]
    return len(stale)
