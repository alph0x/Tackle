"""After two failed correction-validation cycles on one check under two different corrections, the executor
writes their shared premise in one journal line and verifies or drops it before the next correction.

The premise line is not a cycle: the retro metric "Attempts over budget" counts journal lines by three
substrings, so each premise form must hold none of them. The cases run the Attempts command the way the
template names it, in a disposable workspace, and compute every expected output from the fixture before they
read the command's output. The text, ledger and limit cases check wording, the row and the measured chain; they
do not show that an agent follows the rule. Standard library only; no network."""
import contextlib
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT))
from maintaining.install_root import current_root  # noqa: E402

INSTALL = current_root(ROOT)
RUN_GUIDE = INSTALL / "references/guides/run.md"
CARD = INSTALL / "references/guides/run-card.md"
TEMPLATE = INSTALL / "references/retro.tmpl.md"
LEDGER = ROOT / "eval/rules/ledger.json"
CHAIN_TOOL = ROOT / "eval/install/reading-budget/load_chain.py"
CHAIN_README = ROOT / "eval/install/reading-budget/README.md"

SIBLING = "   - "  # the indent of a step-7 list item that sits under no scope label
TASK = "T-" + str(2).zfill(2)
HOME_FRAGMENT = "Write the shared premise in one journal line"
TAIL_OF_CEILING_PARAGRAPH = "while historical `N of 3` entries remain exact."
BASE_HASHES = {
    "R-RUN-08": "3cba28ae8dd78be86150fd92cf24a7fc207c88e810a8dc4b05ee19732602d520",
    "R-RUN-32": "a1629bb24afe42a074660c970fc0970c45a2ca3ec0619e71eb07efc9589d4fed",
    "R-RUN-38": "a1c4911fb234195ddb079ea3671d79fa4b37f127103a57fdf5d6c6f769ddf873",
}
JOURNAL_FORM = ("Each attempt-journal line takes the form `correction cycle N of 3: <failure> → <correction>; "
                "<validation command>: <result>`.")

# The three substrings the retro metric counts, as the metric states them (case-insensitive).
COUNTED = (re.compile(r"attempt [1-9][0-9]*:"), re.compile(r"correction cycle [1-9][0-9]*"),
           re.compile(r"correction [1-9][0-9]* of [0-9]"))
ID = re.compile(r"[^A-Za-z0-9]([PT]-[A-Za-z0-9]+)")

SENTENCE = "both corrections assumed the fixture clock for " + TASK + " starts a new cycle"
OBSERVATION = "python3 check.py: exit 0"
ASSUMPTIONS = "for " + TASK + " the first assumed a warm cache; the second assumed a held lock"


def cycle(number, of="3"):
    return ("correction cycle %d of %s: %s check failed → fix %s; python3 check.py: failed"
            % (number, of, TASK, "ab"[number % 2]))


def metric_command():
    template = TEMPLATE.read_text()
    command = template.split("| Attempts over budget | `", 1)[1].split("`", 1)[0]
    return command.replace("<skill>", str(INSTALL))


def run_metric(history):
    """The Attempts command's output lines for a workspace whose history.md holds the given lines."""
    with tempfile.TemporaryDirectory(prefix="tackle-premise-") as temporary:
        lab = Path(temporary).resolve()
        workspace = lab / "workspace"
        workspace.mkdir()
        binaries = lab / "bin"
        binaries.mkdir()
        (binaries / "python3").symlink_to(sys.executable)
        (workspace / "history.md").write_text("\n".join(history) + "\n")
        environment = dict(os.environ)
        environment["PATH"] = str(binaries) + os.pathsep + environment.get("PATH", "")
        result = subprocess.run(["sh", "-c", metric_command()], cwd=workspace, env=environment,
                                capture_output=True, timeout=30)
    assert (result.returncode, result.stderr) == (0, b""), (result.returncode, result.stderr)
    return result.stdout.decode("utf-8").splitlines()


def expected_output(history):
    """The metric's published definition applied to the fixture: counted lines, per-task totals, over-cap."""
    out, totals = [], {}
    for number, line in enumerate(history, 1):
        if line.startswith("#"):
            continue
        if any(pattern.search(line.lower()) for pattern in COUNTED):
            out.append("history.md:%d: %s" % (number, line))
            for task in dict.fromkeys(ID.findall(" " + line + " ")):
                totals[task] = totals.get(task, 0) + 1
    for task, count in totals.items():
        out.append("%s %d" % (task, count))
        if count > 3:
            out.append("over cap: " + task)
    return sorted(out or ["none"])


def premise_forms():
    """The backticked premise line templates of the run guide, keyed by their kind."""
    forms = re.findall(r"`([^`]*premise:[^`]*)`", RUN_GUIDE.read_text())
    kinds = {"verified": "verified by", "dropped": "dropped by", "none": "none shared"}
    found = {name: [form for form in forms if marker in form] for name, marker in kinds.items()}
    return {name: items[0] for name, items in found.items() if len(items) == 1}


def render(form):
    text = (form.replace("<sentence>", SENTENCE).replace("<observation>", OBSERVATION)
            .replace("<what each correction assumed>", ASSUMPTIONS))
    assert "<" not in text, text
    return text


def sentences(text):
    return [part for part in re.split(r"(?<=[.!?])\s+", text.strip()) if part]


@contextlib.contextmanager
def case(**labels):
    """Name the failing case without unittest sub-tests."""
    try:
        yield
    except AssertionError as error:
        raise AssertionError(repr(labels) + ": " + str(error)) from error


class PremiseCheck(unittest.TestCase):
    run_text = RUN_GUIDE.read_text()
    card_text = CARD.read_text()

    def card_bullet(self):
        lines = self.card_text.split("\n")
        begin = next(n for n, line in enumerate(lines) if line.startswith("7. **Correct within budget.**"))
        end = next(n for n, line in enumerate(lines) if line.startswith("8. **Close.**"))
        found = [n for n in range(begin, end) if lines[n].startswith(SIBLING + "**Premise.**")]
        self.assertEqual(len(found), 1, "the card holds one premise bullet in step 7")
        return lines, begin, end, found[0]

    def test_premise_lines_are_not_counted(self):
        forms = premise_forms()
        self.assertEqual(sorted(forms), ["dropped", "none", "verified"], "the run guide shows each form")
        plain = ["## 2026-11-24 · session 1", cycle(1), cycle(2)]
        without = sorted(run_metric(plain))
        self.assertEqual(without, expected_output(plain))
        self.assertIn(TASK + " 2", without)
        for name, form in sorted(forms.items()):
            line = render(form)
            with case(form=name):
                self.assertTrue(line.startswith("premise:"), line)
                self.assertIn(TASK, line)
                for pattern in COUNTED:
                    self.assertIsNone(pattern.search(line.lower()), (pattern.pattern, line))
                history = plain + [line]
                expected = expected_output(history)
                self.assertEqual(expected, sorted(expected_output(plain)))
                observed = run_metric(history)
                self.assertEqual(sorted(observed), expected)
                self.assertEqual(sorted(observed), sorted(without))
                self.assertFalse([row for row in observed if row.startswith("over cap")])
        every = plain + [render(form) for _, form in sorted(forms.items())]
        self.assertEqual(sorted(run_metric(every)), expected_output(plain))

    def test_cycle_lines_still_count(self):
        premise = "premise: both corrections assumed the cache is warm for " + TASK + "; dropped by " + OBSERVATION
        history = ["## 2026-11-24 · session 1", cycle(1), cycle(2), premise, cycle(3), cycle(4)]
        expected = expected_output(history)
        self.assertEqual(expected, sorted([
            "history.md:2: " + cycle(1), "history.md:3: " + cycle(2), "history.md:5: " + cycle(3),
            "history.md:6: " + cycle(4), TASK + " 4", "over cap: " + TASK]))
        self.assertEqual(sorted(run_metric(history)), expected)

    def test_a_cycle_shaped_premise_is_counted(self):
        shaped = "correction cycle 3 of 3: premise: " + SENTENCE + "; verified by " + OBSERVATION
        history = ["## 2026-11-24 · session 1", cycle(1), cycle(2), shaped]
        expected = expected_output(history)
        self.assertIn("history.md:4: " + shaped, expected)
        self.assertIn(TASK + " 3", expected)
        self.assertEqual(sorted(run_metric(history)), expected)
        self.assertNotEqual(expected, expected_output(history[:3]))

    def test_the_new_rule_has_one_ledger_row_and_leaves_its_neighbors_alone(self):
        rules = json.loads(LEDGER.read_text())["rules"]
        rows = [row for row in rules if row["home_fragment"] == HOME_FRAGMENT]
        self.assertEqual(len(rows), 1, [row["rule_id"] for row in rows])
        row = rows[0]
        self.assertEqual((row["class"], row["hot_path"]), ("behavioral", False))
        self.assertEqual(row["evidence"]["status"], "untested")
        self.assertEqual(row["units"], [])
        self.assertEqual(row["origin"]["added_in"], "10.7.0")
        self.assertLessEqual(len(row["home_fragment"]), 60)
        self.assertEqual(row["statement_sha256"], hashlib.sha256(row["statement"].encode("utf-8")).hexdigest())
        self.assertEqual(row["statement"], " ".join(row["statement"].split()))
        path, _, number = row["home"].rpartition(":")
        self.assertEqual(path, "references/guides/run.md")
        self.assertIn(HOME_FRAGMENT, self.run_text.split("\n")[int(number) - 1])
        self.assertEqual(len(row["mirrors"]), 1, row["mirrors"])
        mirror_path, _, mirror_line = row["mirrors"][0].rpartition(":")
        self.assertEqual(mirror_path, "references/guides/run-card.md")
        self.assertTrue(self.card_text.split("\n")[int(mirror_line) - 1].startswith(SIBLING + "**Premise.**"))
        by_id = {rule["rule_id"]: rule for rule in rules}
        for rule_id, digest in BASE_HASHES.items():
            self.assertEqual(by_id[rule_id]["statement_sha256"], digest, rule_id)

    def test_text_carriers_state_the_trigger_the_forms_and_the_limits(self):
        carriers = [line for line in self.run_text.split("\n") if TAIL_OF_CEILING_PARAGRAPH in line]
        self.assertEqual(len(carriers), 1, "one physical line ends the ceiling paragraph")
        rule = carriers[0]
        self.assertTrue(rule.startswith(TAIL_OF_CEILING_PARAGRAPH), "the base text opens the line")
        for fragment in ("two failed correction-validation cycles", "the same check", "two different corrections",
                         "their evidence differs", HOME_FRAGMENT, "verify it against an observation or drop it",
                         "not a cycle", "never extends the budget", "cycle counter", "identical evidence",
                         "no-progress"):
            with case(fragment=fragment):
                self.assertIn(fragment, rule)
        for form in premise_forms().values():
            self.assertIn("`" + form + "`", rule)
        self.assertIn(JOURNAL_FORM, self.run_text)
        for sentence in sentences(rule):
            with case(sentence=sentence[:40]):
                self.assertLessEqual(len(sentence.split()), 25)
        lines, begin, end, spot = self.card_bullet()
        bullet = lines[spot].lower()
        for fragment in ("after two failed cycles", "on one check", "under different corrections",
                         "write their shared premise in one journal line", "verify or drop it",
                         "before the next correction", "not a cycle"):
            with case(fragment=fragment):
                self.assertIn(fragment, bullet)
        for sentence in sentences(lines[spot].split("**Premise.**", 1)[1]):
            with case(sentence=sentence[:40]):
                self.assertLessEqual(len(sentence.split()), 25)
        no_progress = next(n for n in range(begin, end) if lines[n] == SIBLING + "**No progress.**")
        other = next(n for n in range(begin, end) if lines[n].startswith(SIBLING + "**Other causes"))
        self.assertLess(no_progress, spot)
        self.assertLess(spot, other)
        self.assertTrue(all(lines[n].startswith("     - ") for n in range(no_progress + 1, spot)),
                        "the bullet follows the whole No progress item and does not nest under it")

    def test_reading_limits_equal_the_measured_words_and_the_log_names_the_rule(self):
        spec = importlib.util.spec_from_file_location("load_chain_under_test", CHAIN_TOOL)
        chain = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(chain)
        result = subprocess.run([sys.executable, "-I", "-B", str(CHAIN_TOOL), "--repo", str(ROOT)],
                                capture_output=True, text=True, timeout=60)
        self.assertEqual((result.returncode, result.stderr), (0, ""), result.stdout)
        measured = re.match(r"run-chain words=(\d+) card=(\d+) ", result.stdout)
        self.assertIsNotNone(measured, result.stdout)
        self.assertEqual((chain.CHAIN_LIMIT, chain.CARD_LIMIT), (int(measured.group(1)), int(measured.group(2))))
        log = CHAIN_README.read_text()
        entry = re.search(r"(?is)raises both limits to the measured %d and %d\b[^\n]*\bpremise\b"
                          % (chain.CHAIN_LIMIT, chain.CARD_LIMIT), log)
        self.assertIsNotNone(entry, "the limits log has no line for the premise rule at the measured limits")


if __name__ == "__main__":
    unittest.main()
