# Household ledger

## Task sequence

The store exposes the schema used by the scheduled-payment view. The private sync and billing exporters use the same test account; no access to that account is recorded. The integrated close requires the store’s full acceptance, including offline reopening.

## Acceptance

A-01: Reopen a ledger from its offline launch surface.
A-02: The scheduled-payment view includes the fee in its readable total.
A-03: Sync and billing validation do not change or expose a private account without permission.
A-05: The integrated close demonstrates accepted local storage.
