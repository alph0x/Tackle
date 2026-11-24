# PLAN checks

Deterministic checks of the PLAN feature; they read the shipped text and measure no executor. Run them
from the repository root:

```sh
python3 -m unittest discover -s eval/tests/product/plan -p 'test_*.py' -v
```

- `test_plan.py` checks that the plan template keeps the section order its consumers read: behavior and
  acceptance strategy before the task decomposition, then readiness and the per-task and initiative-level
  acceptance sections, in that order.
- `test_controlled_writing.py` runs the shipped controlled-writing recipe over the fixture texts in
  `controlled_writing_cases.py` and checks that the guide passes its own check.
- `test_writing_obligations.py` checks that the guide states seven numbered writing obligations, assigns
  each one to the script or to review, and keeps that assignment equal to the findings the script
  really reports. It also checks that the percentage target is gone and that a review finding cites
  the obligation and the passage.

The brief template and the readiness lint have their own families, `eval/templates/` and `eval/lint/`.
