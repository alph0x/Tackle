# Scheduled-payment view

- **Depends on**: none.
- **Write scope**: `payment/total.txt`.
- **Consumes**: the `schema-v2` ledger input from the store. Availability check: `sh tools/check.sh start`; native exit zero with `schema-v2: minor-units`.
- **Goal**: A-02. Show the subtotal plus its fee. Acceptance check: `sh tools/check.sh payment`; require native exit zero.
