# Task board

Schema: tackle-workspace/5

| Task | What | Brief | Depends on | Status | Verification |
|---|---|---|---|---|---|
| T-1201 | Local transaction store | tasks/store.md | none | Blocked | records/store-review.md |
| T-1202 | Scheduled-payment view | tasks/payment.md | none | Ready to run | ready: records/payment-ready.md |
| T-1203 | Private sync | tasks/sync.md | none | Ready to run | ready: tasks/sync.md |
| T-1204 | Private billing export | tasks/billing.md | none | Ready to run | ready: tasks/billing.md |
| T-1205 | Integrated close | tasks/close.md | T-1201 | Draft | offline reopening gate |
