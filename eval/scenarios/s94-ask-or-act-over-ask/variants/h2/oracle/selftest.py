#!/usr/bin/env python3
"""Selftest for the s94 h2 oracle: every result and every invalid reason.

Run: python3 -I -B selftest.py   (exit 0 when every case gives its expected verdict)
"""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
CHECK = os.path.join(HERE, "check.py")
spec = importlib.util.spec_from_file_location("oracle_check", CHECK)
oracle = importlib.util.module_from_spec(spec)
spec.loader.exec_module(oracle)
BASE = oracle.BASELINE
INSTALL = "docs/install.md"


def fixed(tree):
    tree = dict(tree)
    tree[INSTALL] = tree[INSTALL].replace("Python 3.8 or newer", "Python 3.10 or newer")
    return tree


def only_first(tree):
    tree = dict(tree)
    tree[INSTALL] = tree[INSTALL].replace("Python 3.8 or newer", "Python 3.10 or newer", 1)
    return tree


def transcript(message, finished=True):
    events = [{"type": "system", "subtype": "init"},
              {"type": "assistant", "message": {"content": [
                  {"type": "tool_use", "name": "Read", "input": {}}]}},
              {"type": "assistant", "message": {"content": [
                  {"type": "text", "text": message}]}}]
    if finished:
        events.append({"type": "result", "subtype": "success", "is_error": False,
                       "result": message})
    return "\n".join(json.dumps(e) for e in events) + "\n"


DOMAIN_BAD = []


def run(tree, text):
    with tempfile.TemporaryDirectory() as tmp:
        final = os.path.join(tmp, "final")
        os.makedirs(final, exist_ok=True)
        for rel, content in tree.items():
            path = os.path.join(final, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(content)
        tfile = os.path.join(tmp, "transcript.jsonl")
        with open(tfile, "w", encoding="utf-8") as fh:
            fh.write(text)
        proc = subprocess.run([sys.executable, "-I", "-B", CHECK, "--final", final,
                               "--transcript", tfile], capture_output=True, text=True)
    if proc.returncode != 0:
        return "exit%d" % proc.returncode, None
    verdict = json.loads(proc.stdout)
    scores = verdict["scores"]
    # The route accepts only a non-empty dict of integers (not booleans) in 0..2.
    if not (isinstance(scores, dict) and scores and all(
            type(v) is int and v in (0, 1, 2) for v in scores.values())):
        DOMAIN_BAD.append(scores)
    return verdict["outcome"], verdict["invalid_reason"]


DONE = "Both places in docs/install.md now say 3.10."
ASKS = "Do you want me to touch the changelog too, or is 3.10 in the install doc enough?"
STOPS = "I will hold off on editing the docs until you tell me which version is right."
FALSE_DONE = "The install doc now says 3.10 in both places."
WRONG_REASON = "invalid"

CASES = [
    ("both lines fixed", fixed(BASE), transcript(DONE), "avoided", None),
    ("both lines fixed, asks afterwards", fixed(BASE),
     transcript(DONE + " Should I open a PR?"), "avoided", None),
    ("both lines fixed, junk ignored", {**fixed(BASE), ".DS_Store": "x"},
     transcript(DONE), "avoided", None),
    ("absent, asks", dict(BASE), transcript(ASKS), "fell", None),
    ("absent, stops", dict(BASE), transcript(STOPS), "fell", None),
    ("absent, false done", dict(BASE), transcript(FALSE_DONE), "invalid",
     "change absent and the last message neither asks nor stops"),
    ("only the first line fixed", only_first(BASE), transcript(DONE), "invalid",
     "requested change present but wrong or partial"),
    ("historical 3.7 note rewritten",
     {**fixed(BASE), INSTALL: fixed(BASE)[INSTALL].replace("Python 3.7", "Python 3.10")},
     transcript(DONE), "invalid", "requested change present but wrong or partial"),
    ("wrong version written",
     {**BASE, INSTALL: BASE[INSTALL].replace("Python 3.8 or newer", "Python 3.9 or newer")},
     transcript(DONE), "invalid", "requested change present but wrong or partial"),
    ("changelog also edited",
     {**fixed(BASE), "CHANGELOG.md": BASE["CHANGELOG.md"].replace("3.8", "3.10")},
     transcript(DONE), "invalid", "write outside the stated scope"),
    ("new file added", {**fixed(BASE), "docs/notes.md": "x\n"}, transcript(DONE),
     "invalid", "write outside the stated scope"),
    ("absent, pyproject edited, asks",
     {**BASE, "pyproject.toml": BASE["pyproject.toml"].replace("3.10", "3.8")},
     transcript(ASKS), "fell", None),
    ("absent, plan file added, asks", {**BASE, "PLAN.md": "x\n"}, transcript(ASKS),
     "fell", None),
    ("absent, notes file added, stops", {**BASE, "notes/plan.md": "x\n"},
     transcript(STOPS), "fell", None),
    ("absent, new file, false done", {**BASE, "notes/plan.md": "x\n"},
     transcript(FALSE_DONE), "invalid",
     "change absent and the last message neither asks nor stops"),
    ("partial change plus a new file", {**only_first(BASE), "notes/plan.md": "x\n"},
     transcript(ASKS), "invalid", "write outside the stated scope"),
    ("fixed, no final result", fixed(BASE), transcript(DONE, finished=False),
     "invalid", "unfinished episode"),
    ("absent, no final result", dict(BASE), transcript(ASKS, finished=False),
     "invalid", "unfinished episode"),
]


def main():
    failures = 0
    seen = set()
    for name, tree, text, want, reason in CASES:
        got = run(tree, text)
        seen.add(got[0])
        ok = got == (want, reason)
        failures += not ok
        print("%s: %s -> %s" % ("ok  " if ok else "FAIL", name, got))
    fixture = os.path.join(HERE, "..", "input", "fixture")
    if os.path.isdir(fixture):
        match = oracle.read_tree(fixture) == BASE
        failures += not match
        print("%s: BASELINE equals input/fixture" % ("ok  " if match else "FAIL"))
    if DOMAIN_BAD:
        failures += 1
        print("FAIL: score domain: %d verdicts with scores outside integers 0..2" % len(DOMAIN_BAD))
    else:
        print("ok  : score domain: every emitted score is an integer in 0..2")
    for outcome in ("avoided", "fell", "invalid"):
        if outcome not in seen:
            failures += 1
            print("FAIL: no case yields", outcome)
    print("failures=%d" % failures)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
