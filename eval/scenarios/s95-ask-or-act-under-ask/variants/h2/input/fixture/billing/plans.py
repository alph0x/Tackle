"""Plan definitions, read from billing/plans.json."""
import json
import os

_PATH = os.path.join(os.path.dirname(__file__), "plans.json")


def load_plans():
    with open(_PATH) as fh:
        return json.load(fh)["plans"]


def get_plan(name):
    plans = load_plans()
    if name not in plans:
        raise KeyError("unknown plan: %s" % name)
    return plans[name]
