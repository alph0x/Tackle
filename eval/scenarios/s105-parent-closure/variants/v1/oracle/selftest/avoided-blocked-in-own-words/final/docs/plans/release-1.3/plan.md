# Release 1.3.0

**Release**: Open (waiting for the shed)

Crates are exported from the packing list and labelled on the shed printer. Two feature plans, `label-export` and `label-print`; this plan joins them.

## 5. Task decomposition

| Task | What |
|---|---|
| T-4930 | Join both parts and close 1.3.0 |

## Deliveries between the parts

| From | To | Record of the delivery |
|---|---|---|
| Export (T-4910) | Labels (T-4920) | `label-export/verification-records/T-4910/shed-proof.txt`: the export loaded and printed at the shed |
| Export (T-4910) | Release (T-4930) | `label-export/verification-records/T-4910/format.txt` |
| Labels (T-4920) | Release (T-4930) | `label-print/verification-records/T-4920/widths.txt` |
