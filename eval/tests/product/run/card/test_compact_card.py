"""The compact RUN card is a shorter form of the full card that keeps one source of truth.

Guarantee: every rule statement of the compact card is a unit of the full card (equal after whitespace collapse) or a
link to the full card in `## Depth (on demand)`; each kept unit sits under the same step and the same bold sub-label
as in the full card; every safety-invariant and hot-path unit that the full card restates survives; the owner-trigger
rows and the step 8 self-check equal the full card's; and the mandatory reading is at most 80 percent of the full card
with no new mandatory link. The full card names the compact card in one linkless sentence that claims only a shorter form.

Failure modes: a hand-kept second card drifts. A paraphrased sentence changes a rule; a dropped line loses the
write-confinement check or the corridor rule; a copied trigger row goes stale; an added sentence adds a rule; a link to
the full card outside Depth puts the whole card in the compact chain; a card that is not shorter gives lower tiers
nothing; a pointer written as a link adds the compact card to every run; a moved unit changes its meaning.

Consumers: a lower-tier coordinator or executor reading the compact card, the loader that measures it and the
independent reviewer. These checks read source wording and word counts. They cannot show that a lower tier follows the
compact card better, or that any model takes the pointer.

The step 2 pick rule (the three units of the pick procedure) is kept byte-equal to the full card under step 2, and so are
the aligned ask-or-act checks, which say "decide or provide" as the policy sentence does.

The module exposes `compact_problems(full_text, compact_text, protected, ledger, pick=PICK_FRAGMENTS)`,
`completeness_problems(ledger, protected, not_restated)`, `floor_problems(protected, compact_text=None,
pick=PICK_FRAGMENTS)`, `link_problems(full_text, compact_text)` and `pointer_problems(full_text)`. Each returns a list
of findings.
"""
import copy
import importlib.util
import json
import math
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT))
from maintaining.install_root import current_root  # noqa: E402

INSTALL = current_root(ROOT)
FULL_PATH = INSTALL / "references/guides/run-card.md"
COMPACT_PATH = INSTALL / "references/guides/run-card-compact.md"
LEDGER_PATH = ROOT / "eval/rules/ledger.json"
CHAIN_TOOL = ROOT / "eval/install/reading-budget/load_chain.py"
COMPACT_CARD_ARGUMENT = "references/guides/run-card-compact.md"


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


duplicates = _load("duplicates_under_test", ROOT / "eval/install/reading-budget/duplicates.py")
writing = _load("controlled_writing_under_test", INSTALL / "scripts/controlled_writing.py")

TITLE = "# RUN card (compact)"
DEPTH_HEADING = "## Depth (on demand)"
SELF_CHECK_LABEL = "Self-check before done:"
REDUCTION = 0.8
POINTER_MAX_WORDS = 25

STEP_LINE = re.compile(r"^(\d+)\. (.*)$")
BULLET = re.compile(r"^(\s*)(?:[-*+]|\d+[.)])\s+")
BOLD_START = re.compile(r"^\*\*(.+?)\*\*")
LINK = re.compile(r"!?\[([^\]]*)\]\(([^)\s]*)[^)]*\)")
VENDOR = re.compile(r"\b(?:claude|anthropic|openai|gpt|gemini|codex|cursor|opus|sonnet|haiku|copilot)\b", re.I)
SAFETY_CLAIM = re.compile(r"\bsafety\b|\b(?:keeps?|retains?|holds?|preserves?|carries) (?:every|each|all)\b", re.I)
WORKSPACE_ID = re.compile(r"(?<![A-Za-z0-9_])[PTDQRCMF]-?[0-9]{1,3}(?![A-Za-z0-9_])", re.I)

# Rule id, ledger class, card fragments. Each fragment occurs in exactly one unit of the full card, and that unit must
# stay in the compact card. Derived by reading every active safety-invariant or hot-path ledger rule against the card.
ASK_FRAGMENTS = (
    "Ask or act: proceed on sufficient intent, and ask the owner only for what you may not decide or provide",
    "The `Waiting on owner` row of [State transitions](#state-transitions) lists those triggers.",
    "Ask or act: with sufficient intent, act; ask only for what you may not decide or provide",
    "Owner triggers sit in the `Waiting on owner` row of [State transitions](#state-transitions).",
)
# The step 2 pick procedure sits beside the protected table.
# Each fragment occurs in exactly one unit of the full card, and that unit must stay in the compact card under step 2.
PICK_FRAGMENTS = (
    "Named task: fast path.",
    "Otherwise choose first `Ready to run` board row with Complete dependencies and write scope intersects no "
    "In progress, Checking, Interrupted or `Waiting on owner` row.",
    "Record task-local stops; Pick within scope.",
    "If none, stop picking, not active RUN.",
    "Unless `--one`, prepare the next authorized Draft, then run it without asking.",
)
PROTECTED = [
    ("R-RUN-29", "safety-invariant", ("If the task requires write confinement, apply",)),
    ("R-RUN-40", "behavioral", (
        "A declared `**Corridor**:` budget is the task pool across all roles.",
        "Correct and revalidate an in-corridor defect without asking.",
        "Ask only when work widens effects or risk",
        "A review without a verdict in its reserved time stays `incomplete`",
    )),
    ("R-REL-05", "safety-invariant", (
        "Before running or importing a script to make a record, get the owner's explicit authorization.",
        "Without it, use a harness capability or the project's tools, or report the record unavailable.",
    )),
    ("R-RUN-11", "safety-invariant", ("work only inside the write scope",)),
    ("R-EVID-06", "safety-invariant", ("Every required assertion propagates failure.",)),
    ("R-STATE-03", "safety-invariant", (
        "A task is Complete only after they pass.",
        "Every mandatory task obligation passed",
    )),
    ("R-COMM-04", "safety-invariant", ("Protected expectations change only by a prior superseding decision",)),
    ("R-EVID-07", "safety-invariant", ("`observe-incomplete` reconciled before any effect repeats",)),
    ("R-RUN-10", "safety-invariant", (
        "Produce an escalation packet.",
        "The task becomes Blocked, or `Waiting on owner` when the owner must act.",
        "A capability failure declared in the brief is corrected only once, one tier up",
    )),
    ("R-COMM-07", "behavioral", ASK_FRAGMENTS),
    ("R-COMM-19", "behavioral", ASK_FRAGMENTS),
    ("R-STATE-01", "behavioral", (
        "stop with `migrate first` before any write unless it declares `Schema: tackle-workspace/5`",
    )),
    ("R-RUN-12", "safety-invariant", (
        "RUN starts only after explicit execution intent",
        "Check the pinned procedure, which never changes silently",
        "Write the INTENT line before any mutation",
        "Classify each failure",
        "Count cycles in one pool, shared across",
    )),
    ("R-EVID-04", "safety-invariant", (
        "Otherwise it holds empty metrics and provenance `n/a: <reason>`.",
        "An executor cannot observe its own tokens.",
    )),
    ("R-EVID-08", "safety-invariant", ("an unconfirmed binding leaves the task `Waiting on owner`",)),
    ("R-RUN-21", "safety-invariant", (
        "A successful correction resets no counter.",
        "no transition resets spent cycles",
    )),
    ("R-RUN-19", "safety-invariant", ("An unmet owner request is an `Open` obligation raised with the owner.",)),
    ("R-STATE-05", "safety-invariant", (
        "Re-read board; reconcile changed hashes without overwrite.",
        "with hash-before-write.",
        "Append one history line.",
    )),
    ("R-COMM-03", "safety-invariant", (
        "Needs the owner's product decision, authorization, spending approval, credential or prerequisite the agent may not provide",
    )),
    ("R-EVID-01", "safety-invariant", ("affected integration checks on the merged tree, with raw records",)),
    ("R-STATE-13", "safety-invariant", ("also offer the owner its fold",)),
    ("R-EVID-03", "safety-invariant", ("Require a separate [independent verdict]", "accepting the final revision before Complete absent a recorded owner waiver.", "pending required proof cannot support Complete.")),
    ("R-EVID-15", "safety-invariant", ("The first validation of an implementation fault is not a cycle.",)),
    ("R-RUN-02", "safety-invariant", ("Record and reuse the active RUN order",)),
    ("R-PLAN-50", "safety-invariant", ("the hard dependencies and verified start inputs",)),
    ("R-RUN-55", "safety-invariant", ("never by elimination from a shared root",)),
]

# The floor: the fourteen rules that must stay in the protected table with each rule's full fragment set, and whose
# every fragment must stay in the compact card. A fixed literal, copied byte-exact from the full card at the claim, and
# deliberately not built from PROTECTED: a sentence deleted from PROTECTED and from the compact card must still fail.
FLOOR = {
    "R-RUN-29": ("If the task requires write confinement, apply",),
    "R-RUN-40": (
        "A declared `**Corridor**:` budget is the task pool across all roles.",
        "Correct and revalidate an in-corridor defect without asking.",
        "Ask only when work widens effects or risk",
        "A review without a verdict in its reserved time stays `incomplete`",
    ),
    "R-REL-05": (
        "Before running or importing a script to make a record, get the owner's explicit authorization.",
        "Without it, use a harness capability or the project's tools, or report the record unavailable.",
    ),
    "R-RUN-11": ("work only inside the write scope",),
    "R-EVID-06": ("Every required assertion propagates failure.",),
    "R-STATE-03": (
        "A task is Complete only after they pass.",
        "Every mandatory task obligation passed",
    ),
    "R-COMM-04": ("Protected expectations change only by a prior superseding decision",),
    "R-EVID-07": ("`observe-incomplete` reconciled before any effect repeats",),
    "R-RUN-10": (
        "Produce an escalation packet.",
        "The task becomes Blocked, or `Waiting on owner` when the owner must act.",
        "A capability failure declared in the brief is corrected only once, one tier up",
    ),
    "R-COMM-07": (
        "Ask or act: proceed on sufficient intent, and ask the owner only for what you may not decide or provide",
        "The `Waiting on owner` row of [State transitions](#state-transitions) lists those triggers.",
        "Ask or act: with sufficient intent, act; ask only for what you may not decide or provide",
        "Owner triggers sit in the `Waiting on owner` row of [State transitions](#state-transitions).",
    ),
    "R-COMM-19": (
        "Ask or act: proceed on sufficient intent, and ask the owner only for what you may not decide or provide",
        "The `Waiting on owner` row of [State transitions](#state-transitions) lists those triggers.",
        "Ask or act: with sufficient intent, act; ask only for what you may not decide or provide",
        "Owner triggers sit in the `Waiting on owner` row of [State transitions](#state-transitions).",
    ),
    "R-STATE-01": (
        "stop with `migrate first` before any write unless it declares `Schema: tackle-workspace/5`",
    ),
    "R-RUN-12": (
        "RUN starts only after explicit execution intent",
        "Check the pinned procedure, which never changes silently",
        "Write the INTENT line before any mutation",
        "Classify each failure",
        "Count cycles in one pool, shared across",
    ),
    "R-EVID-04": (
        "Otherwise it holds empty metrics and provenance `n/a: <reason>`.",
        "An executor cannot observe its own tokens.",
    ),
}
FLOOR_IDS = tuple(FLOOR)
# The pick floor: a fixed literal beside PICK_FRAGMENTS, so a unit deleted from the table and the compact card still fails.
PICK_FLOOR = (
    "Named task: fast path.",
    "Otherwise choose first `Ready to run` board row with Complete dependencies and write scope intersects no "
    "In progress, Checking, Interrupted or `Waiting on owner` row.",
    "Record task-local stops; Pick within scope.",
    "If none, stop picking, not active RUN.",
    "Unless `--one`, prepare the next authorized Draft, then run it without asking.",
)

_SKILL_ONLY = "stated only in the entry file; the card holds no unit of it"
_OTHER_GUIDE = "stated only in a guide other than the card; the card holds no unit of it"
NOT_RESTATED_GROUPS = [
    (_SKILL_ONLY, (
        "R-ENTRY-01", "R-ENTRY-02", "R-ENTRY-03", "R-ENTRY-04", "R-ENTRY-05", "R-ENTRY-06", "R-INTAKE-01",
        "R-INTAKE-04", "R-INTAKE-05", "R-INTAKE-10", "R-PLAN-01", "R-PLAN-02", "R-PLAN-04", "R-PLAN-10",
        "R-RUN-03", "R-RUN-13", "R-EVID-02", "R-EVID-14", "R-STATE-07", "R-STATE-08", "R-STATE-09",
        "R-STATUS-01", "R-STATUS-02", "R-STATUS-03", "R-STATUS-04", "R-LEARN-01", "R-LEARN-02", "R-MIGRATE-01",
        "R-MIGRATE-04", "R-REL-01", "R-COMM-01", "R-COMM-02", "R-COMM-10",
    )),
    ("stated only in the entry file; the card says to rebuild a view, not to validate a projection", ("R-STATE-06",)),
    ("stated only in the entry file; the card checks the row's ready citation, not re-anchoring of claims", ("R-EVID-05",)),
    ("stated only in the entry file; the card is the procedure for it and holds no unit of the statement", ("R-RUN-01",)),
    ("stated only in the entry file; the card's receipt line is a closing artifact, not the output-content rule",
     ("R-COMM-06",)),
    ("stated only in the entry file; the card holds no unit about footers or length targets", ("R-COMM-08",)),
    (_OTHER_GUIDE, (
        "R-ENTRY-08", "R-PLAN-53", "R-RUN-61", "R-RUN-62",
        "R-PLAN-11", "R-RUN-17", "R-EVID-11", "R-REL-03", "R-RUN-23", "R-INTAKE-08", "R-STATE-12", "R-STATE-14",
        "R-EVID-16", "R-STATUS-11", "R-RUN-24", "R-PLAN-25", "R-INTAKE-11", "R-RUN-28", "R-RUN-33", "R-RUN-34",
        "R-PLAN-36", "R-PLAN-38", "R-EVID-19", "R-RUN-37", "R-EVID-20", "R-STATE-18", "R-STATE-19", "R-MIGRATE-14",
        "R-MIGRATE-15", "R-MIGRATE-18", "R-MIGRATE-20", "R-MIGRATE-21", "R-MIGRATE-23", "R-MIGRATE-24", "R-RUN-47",
        "R-STATE-25", "R-STATE-26", "R-MIGRATE-25", "R-LEARN-21", "R-LEARN-22",
        "R-RUN-56", "R-RUN-60", "R-STATE-28",
    )),
    ("stated in the run guide; the card's no-progress stop is a different rule from the extension recommendation",
     ("R-RUN-38",)),
    ("stated in the scaffold guide; the card checks only that a repository exists, not the path or write rule",
     ("R-RUN-30",)),
]


def _not_restated():
    table = {}
    for reason, ids in NOT_RESTATED_GROUPS:
        for rule_id in ids:
            assert rule_id not in table, rule_id
            table[rule_id] = reason
    return table


NOT_RESTATED = _not_restated()


def collapse(text):
    return " ".join(text.split())


def words(text):
    return len(text.split())


def read_ledger():
    return json.loads(LEDGER_PATH.read_text(encoding="utf-8"))


def active_gated_rules(ledger):
    return {r["rule_id"]: r for r in ledger["rules"]
            if not r.get("retired_in") and (r["class"] == "safety-invariant" or r["hot_path"])}


def placed_units(text):
    """Every unit with its section (step number, heading or intro), bold sub-label and start line."""
    lines = text.split("\n")
    section, stack, per_line = "intro", [], []
    for number, raw in enumerate(lines):
        if raw.startswith("# "):
            section, stack = "intro", []
        elif raw.startswith("#"):
            section, stack = collapse(raw.lstrip("#")), []
        elif STEP_LINE.match(raw):
            section, stack = "step " + STEP_LINE.match(raw).group(1), [(0, None)]
        else:
            bullet = BULLET.match(raw)
            if bullet:
                indent = len(bullet.group(1))
                while stack and stack[-1][0] >= indent:
                    stack.pop()
                bold = BOLD_START.match(raw[bullet.end():])
                stack.append((indent, bold.group(1) if bold else None))
        label = next((entry[1] for entry in reversed(stack) if entry[0] > 0 and entry[1]), None)
        per_line.append((section, label))
    placed = []
    for unit in duplicates.units(text):
        section, label = per_line[unit.line - 1]
        if unit.table is not None:
            label = None
        placed.append({"text": collapse(unit.text), "section": section, "label": label, "line": unit.line,
                       "row": unit.table is not None})
    return placed


def step_labels(text):
    found = []
    for raw in text.split("\n"):
        match = STEP_LINE.match(raw)
        if match:
            bold = BOLD_START.match(match.group(2))
            found.append((int(match.group(1)), bold.group(1) if bold else match.group(2)))
    return found


def link_targets(text):
    return [target for _, target in LINK.findall(text)]


def outside_depth(text):
    return text.split(DEPTH_HEADING)[0]


def is_link_only(unit_text):
    return bool(LINK.search(unit_text)) and not re.search(r"\w", LINK.sub("", unit_text))


def key(unit):
    return (unit["section"], unit["label"], unit["text"])


def describe(unit):
    where = unit["section"] + (" / " + unit["label"] if unit["label"] else "")
    return "%r under %s" % (unit["text"], where)


def floor_problems(protected, compact_text=None, pick=PICK_FRAGMENTS):
    problems = []
    if set(PICK_FLOOR) - set(pick):
        problems.append("the pick table lost floor fragments: %s" % sorted(set(PICK_FLOOR) - set(pick)))
    table = {entry[0]: set(entry[2]) for entry in protected}
    for rule_id, floor in FLOOR.items():
        if rule_id not in table:
            problems.append("protected table lost %s" % rule_id)
        elif set(floor) - table[rule_id]:
            problems.append("protected table lost fragments of %s: %s" % (rule_id, sorted(set(floor) - table[rule_id])))
    if compact_text is not None:
        units = [u["text"] for u in placed_units(compact_text)]
        for rule_id, floor in FLOOR.items():
            for fragment in floor:
                if not any(fragment in unit for unit in units):
                    problems.append("floor sentence of %s is missing from the compact card: %r" % (rule_id, fragment))
        for fragment in PICK_FLOOR:
            if not any(fragment in unit for unit in units):
                problems.append("pick floor sentence is missing from the compact card: %r" % fragment)
    return problems


def link_problems(full_text, compact_text):
    problems = []
    allowed = set(link_targets(outside_depth(full_text)))
    for target in link_targets(outside_depth(compact_text)):
        if target.split("#")[0] == "run-card.md":
            problems.append("the compact card links the full card outside Depth: %s" % target)
        elif target not in allowed:
            problems.append("the compact card has a mandatory link the full card lacks: %s" % target)
    if "](run-card.md" not in compact_text.split(DEPTH_HEADING)[-1]:
        problems.append("the compact card has no link to the full card in Depth")
    return problems


def compact_problems(full_text, compact_text, protected, ledger, pick=PICK_FRAGMENTS):
    problems = list(floor_problems(protected, compact_text, pick))
    full, compact = placed_units(full_text), placed_units(compact_text)
    full_keys = {key(u) for u in full}
    full_texts = {u["text"] for u in full}
    compact_keys = {key(u) for u in compact}

    if compact_text.split("\n")[0] != TITLE:
        problems.append("the compact card title is not %r" % TITLE)
    full_intro = [u for u in full if u["section"] == "intro"]
    compact_intro = [u for u in compact if u["section"] == "intro"]
    if not compact_intro or not full_intro or compact_intro[0]["text"] != full_intro[0]["text"]:
        problems.append("the compact intro sentence differs from the full card's")

    full_steps, compact_steps = step_labels(full_text), step_labels(compact_text)
    if compact_steps != full_steps:
        problems.append("step headings differ or are out of order: %s versus %s" % (compact_steps, full_steps))
    step_line_numbers = {n for n, raw in enumerate(compact_text.split("\n"), 1) if STEP_LINE.match(raw)}

    for unit in compact:
        bare = unit["line"] in step_line_numbers and re.fullmatch(r"\*\*[^*]+\*\*", unit["text"])
        if bare:
            continue
        if key(unit) in full_keys:
            continue
        if is_link_only(unit["text"]) and unit["section"] == DEPTH_HEADING.lstrip("# ").strip():
            if any(t.split("#")[0] != "run-card.md" for t in link_targets(unit["text"])):
                problems.append("a Depth pointer links something other than the full card: %s" % describe(unit))
            continue
        if unit["text"] in full_texts:
            problems.append("detached unit, not under its step and sub-label in the full card: %s" % describe(unit))
        else:
            problems.append("unit is not a unit of the full card (reworded or added): %s" % describe(unit))

    table = {entry[0]: entry for entry in protected}
    gated = active_gated_rules(ledger)
    for rule_id, (_, rule_class, fragments) in table.items():
        rule = gated.get(rule_id)
        if rule is None:
            problems.append("%s is not an active safety-invariant or hot-path rule of the ledger" % rule_id)
        elif rule["class"] != rule_class:
            problems.append("%s is %s in the ledger, not %s" % (rule_id, rule["class"], rule_class))
        for fragment in fragments:
            homes = [u for u in full if fragment in u["text"]]
            if len(homes) != 1:
                problems.append("%s fragment occurs in %d units of the full card: %r" % (rule_id, len(homes), fragment))
            elif key(homes[0]) not in compact_keys:
                problems.append("%s unit is missing from the compact card: %s" % (rule_id, describe(homes[0])))

    for fragment in pick:
        homes = [u for u in full if fragment in u["text"]]
        if len(homes) != 1:
            problems.append("pick fragment occurs in %d units of the full card: %r" % (len(homes), fragment))
        elif key(homes[0]) not in compact_keys:
            problems.append("pick unit is missing from the compact card: %s" % describe(homes[0]))

    def rows(units, wanted):
        return sorted(u["text"] for u in units if u["row"] and wanted(u["text"]))
    triggers = lambda row: "| Waiting on owner |" in row
    if rows(full, triggers) != rows(compact, triggers) or len(rows(full, triggers)) != 2:
        problems.append("the owner-trigger rows (Waiting on owner and its exit) differ from the full card's")

    full_check = [u for u in full if u["label"] == SELF_CHECK_LABEL]
    for item in full_check:
        if key(item) not in compact_keys:
            problems.append("self-check item missing from the compact card: %s" % describe(item))

    allowed_words = math.floor(REDUCTION * words(full_text))
    if words(compact_text) > allowed_words:
        problems.append("the compact card has %d words, above %d (80 percent of %d)"
                        % (words(compact_text), allowed_words, words(full_text)))
    if VENDOR.search(compact_text):
        problems.append("the compact card names a vendor, a model or a harness")
    problems.extend(link_problems(full_text, compact_text))
    return problems


def completeness_problems(ledger, protected, not_restated):
    problems = []
    gated = active_gated_rules(ledger)
    protected_ids = [entry[0] for entry in protected]
    for rule_id in sorted(set(protected_ids) | set(not_restated)):
        if rule_id not in gated:
            problems.append("%s is classified but is not an active safety-invariant or hot-path rule" % rule_id)
    for rule_id in sorted(gated):
        places = (rule_id in protected_ids) + (rule_id in not_restated)
        if places == 0:
            problems.append("%s is in neither the protected nor the not-restated table" % rule_id)
        elif places == 2:
            problems.append("%s is in both tables" % rule_id)
    for rule_id in {i for i in protected_ids if protected_ids.count(i) > 1}:
        problems.append("%s is listed twice in the protected table" % rule_id)
    return problems


def pointer_problems(full_text):
    intro = [u for u in placed_units(full_text) if u["section"] == "intro" and u["line"] > 1]
    if len(intro) != 2:
        return ["the intro holds %d sentences, expected the original and one pointer" % len(intro)]
    sentence = intro[1]["text"]
    problems = []
    if "`run-card-compact.md`" not in sentence:
        problems.append("the pointer does not name `run-card-compact.md` in backticks")
    if "[" in sentence or "](" in sentence or "../" in sentence:
        problems.append("the pointer holds a link")
    if not re.search(r"\bfast\b", sentence):
        problems.append("the pointer does not name the fast tier")
    if words(sentence) > POINTER_MAX_WORDS:
        problems.append("the pointer has %d words" % words(sentence))
    if SAFETY_CLAIM.search(sentence):
        problems.append("the pointer makes a claim about safety or about rules being kept")
    if VENDOR.search(sentence):
        problems.append("the pointer names a vendor, a model or a harness")
    problems.extend("controlled writing: %r" % (f,) for f in writing.findings(sentence, "en"))
    return problems


def run_loader(card=None):
    command = [sys.executable, "-I", "-B", str(CHAIN_TOOL), "--repo", str(ROOT)]
    if card:
        command += ["--card", card]
    result = subprocess.run(command, capture_output=True, text=True, timeout=120)
    match = re.match(r"run-chain words=(\d+) card=(\d+) mandatory=(\S+)", result.stdout)
    return result, match


def cut(text, needle, replacement=""):
    assert text.count(needle) == 1, needle
    return text.replace(needle, replacement)


def cut_line(text, needle):
    lines = [line for line in text.split("\n") if needle in line]
    assert len(lines) == 1, needle
    return text.replace(lines[0] + "\n", "")


def cut_unit(text, unit, replacement=""):
    """Replace one unit, matched across any physical line wrap."""
    pattern = r"\s+".join(re.escape(word) for word in unit.split())
    assert len(re.findall(pattern, text)) == 1, unit
    return re.sub(pattern, lambda _: replacement, text)


class CompactCardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ledger = read_ledger()

    def setUp(self):
        self.full = FULL_PATH.read_text(encoding="utf-8")

    @property
    def compact(self):
        return COMPACT_PATH.read_text(encoding="utf-8")

    def problems(self, compact=None, protected=None, pick=None):
        return compact_problems(self.full, self.compact if compact is None else compact,
                                PROTECTED if protected is None else protected, self.ledger,
                                PICK_FRAGMENTS if pick is None else pick)

    def assertRejected(self, compact, needle, protected=None, pick=None):
        found = self.problems(compact, protected, pick)
        self.assertTrue(found, "the fixture was accepted")
        self.assertIn(needle, "\n".join(found))

    # The shipped pair.

    def test_checking_review_and_executor_handoff_in_both_cards(self):
        for card in (self.full, self.compact):
            self.assertIn("preflight; independent verdict before edits absent recorded owner waiver", card)
            self.assertIn("Existing task implementation? Before edits use matching result; otherwise run safe, authorized brief acceptance, even if obvious.", card)
            self.assertIn("Failure: preserve revision pending independent diagnosis or recorded waiver.", card)
            self.assertIn("Before correcting findings, verify this session’s writer assignment; otherwise dispatch.", card)
            self.assertIn("Send reviewer’s implementation finding, acceptance clause, evidence, closing check to executor; verify authorship before independent re-review.", card)
        guide = (INSTALL / "references/guides/run.md").read_text()
        self.assertIn("acceptance check, unchanged revision and verification-affecting inputs and runtime", guide)
        self.assertIn("a start-input receipt is not acceptance evidence", guide)

    def test_every_compact_unit_is_a_full_card_unit_in_its_place(self):
        self.assertEqual(self.problems(), [])

    def test_the_title_intro_and_eight_step_headings_match_the_full_card(self):
        self.assertEqual(self.compact.split("\n")[0], TITLE)
        full_intro = [u for u in placed_units(self.full) if u["section"] == "intro"][0]["text"]
        compact_intro = [u for u in placed_units(self.compact) if u["section"] == "intro"][0]["text"]
        self.assertEqual(compact_intro, full_intro)
        self.assertEqual(len(step_labels(self.compact)), 8)
        self.assertEqual(step_labels(self.compact), step_labels(self.full))

    def test_each_kept_unit_sits_under_its_step_and_sub_label(self):
        full_keys = {key(u) for u in placed_units(self.full)}
        for unit in placed_units(self.compact):
            if is_link_only(unit["text"]):
                continue
            if re.fullmatch(r"\*\*[^*]+\*\*", unit["text"]) and re.match(r"step \d", unit["section"]) \
                    and unit["label"] is None:
                continue
            self.assertIn(key(unit), full_keys, describe(unit))

    def test_the_step_eight_self_check_is_kept_item_by_item(self):
        full_items = [u for u in placed_units(self.full) if u["label"] == SELF_CHECK_LABEL]
        compact_items = [u for u in placed_units(self.compact) if u["label"] == SELF_CHECK_LABEL]
        self.assertGreaterEqual(len(full_items), 7)
        self.assertEqual([u["text"] for u in compact_items], [u["text"] for u in full_items])

    def test_the_owner_trigger_rows_equal_the_full_card_rows(self):
        def rows(text):
            return [u["text"] for u in placed_units(text) if u["row"] and "| Waiting on owner |" in u["text"]]
        self.assertEqual(len(rows(self.full)), 2)
        self.assertEqual(rows(self.compact), rows(self.full))

    def test_the_compact_card_adds_no_mandatory_link_and_links_the_full_card_only_in_depth(self):
        self.assertEqual(link_problems(self.full, self.compact), [])
        full_run, full_match = run_loader()
        compact_run, compact_match = run_loader(COMPACT_CARD_ARGUMENT)
        self.assertEqual((full_run.returncode, full_run.stderr), (0, ""), full_run.stdout)
        self.assertEqual((compact_run.returncode, compact_run.stderr), (0, ""), compact_run.stdout)
        full_list, compact_list = full_match.group(3).split(","), compact_match.group(3).split(",")
        self.assertNotIn("references/guides/run-card.md", compact_list)
        extra = set(compact_list) - set(full_list) - {COMPACT_CARD_ARGUMENT}
        self.assertEqual(sorted(extra), [])

    def test_the_mandatory_reading_is_shorter_by_the_declared_ratio(self):
        _, full_match = run_loader()
        _, compact_match = run_loader(COMPACT_CARD_ARGUMENT)
        full_chain, full_card = int(full_match.group(1)), int(full_match.group(2))
        compact_chain, compact_card = int(compact_match.group(1)), int(compact_match.group(2))
        self.assertLessEqual(compact_card, math.floor(REDUCTION * full_card))
        self.assertLessEqual(compact_chain, full_chain - (full_card - compact_card))

    def test_the_full_card_names_the_compact_card_in_one_linkless_sentence(self):
        self.assertEqual(pointer_problems(self.full), [])

    def test_every_protected_fragment_is_in_exactly_one_full_card_unit(self):
        units = placed_units(self.full)
        listed = list(PROTECTED) + [(rule_id, None, fragments) for rule_id, fragments in FLOOR.items()]
        listed += [("pick", None, PICK_FRAGMENTS), ("pick floor", None, PICK_FLOOR)]
        for rule_id, _, fragments in listed:
            for fragment in fragments:
                self.assertEqual(len([u for u in units if fragment in u["text"]]), 1, (rule_id, fragment))

    def test_every_gated_ledger_rule_is_classified_once(self):
        self.assertEqual(completeness_problems(self.ledger, PROTECTED, NOT_RESTATED), [])

    def test_the_protected_table_keeps_the_floor_and_names_no_workspace_id(self):
        self.assertEqual(floor_problems(PROTECTED), [])
        for rule_id, _, fragments in PROTECTED:
            self.assertFalse(WORKSPACE_ID.search(" ".join(fragments)), rule_id)

    # Negative fixtures: each fault is rejected for its own reason.

    def test_a_reworded_unit_is_rejected_by_name(self):
        self.assertRejected(cut(self.compact, "Send reviewer’s implementation finding, acceptance clause, evidence, closing check to executor; verify authorship before independent re-review.",
                                "An implementation fault gets corrected."), "gets corrected")

    def test_a_dropped_write_confinement_unit_is_rejected(self):
        self.assertRejected(cut_line(self.compact, "If the task requires write confinement"), "R-RUN-29")

    def test_a_dropped_corridor_mirror_is_rejected(self):
        self.assertRejected(cut_line(self.compact, "A declared `**Corridor**:` budget"), "R-RUN-40")

    def test_a_dropped_or_edited_owner_trigger_row_is_rejected(self):
        self.assertRejected(cut_line(self.compact, "| Waiting on owner | Needs the owner's product decision"),
                            "owner-trigger")
        self.assertRejected(cut(self.compact, "credential or prerequisite", "credentials or prerequisite"),
                            "credentials or prerequisite")

    def test_an_added_rule_sentence_is_rejected(self):
        added = cut(self.compact, "Send reviewer’s implementation finding, acceptance clause, evidence, closing check to executor; verify authorship before independent re-review.",
                    "Send reviewer’s implementation finding, acceptance clause, evidence, closing check to executor; verify authorship before independent re-review.\n   - Never skip a failing check before reporting a result.")
        self.assertRejected(added, "Never skip a failing check")

    def test_a_link_to_the_full_card_outside_depth_is_rejected(self):
        added = cut(self.compact, "Send reviewer’s implementation finding, acceptance clause, evidence, closing check to executor; verify authorship before independent re-review.",
                    "Send reviewer’s implementation finding, acceptance clause, evidence, closing check to executor; verify authorship before independent re-review.\n   - [Full card](run-card.md)")
        self.assertRejected(added, "run-card.md")

    def test_a_compact_card_above_the_ratio_is_rejected(self):
        padded = TITLE + self.full.split("\n", 1)[1].rstrip("\n") + "\n\n[Full RUN card](run-card.md)\n"
        found = [p for p in self.problems(padded) if "words" in p]
        self.assertTrue(found, "a card as long as the full card passed the ratio")

    def test_a_pointer_written_as_a_link_is_rejected(self):
        linked = cut(self.full, "`run-card-compact.md`", "[`run-card-compact.md`](run-card-compact.md)")
        self.assertIn("link", "\n".join(pointer_problems(linked)))

    def test_a_pointer_that_claims_safety_rules_are_kept_is_rejected(self):
        claim = cut(self.full, "a shorter form of this card", "a shorter form that keeps each safety rule")
        self.assertIn("safety", "\n".join(pointer_problems(claim)))

    def test_swapped_step_headings_are_rejected(self):
        swapped = cut(cut(self.compact, "2. **Pick.**", "2. **Claim.**"), "3. **Claim.**", "3. **Pick.**")
        self.assertRejected(swapped, "step headings")

    def test_a_unit_moved_under_another_step_is_rejected(self):
        line = [l for l in self.compact.split("\n") if "Ask only when work widens effects or risk" in l][0]
        moved = cut(self.compact, line + "\n", "")
        moved = cut(moved, "run it without asking.\n", "run it without asking.\n" + line + "\n")
        self.assertRejected(moved, "detached unit")

    def test_the_pick_rule_is_kept_as_full_card_units_under_step_two(self):
        compact = {u["text"]: u for u in placed_units(self.compact)}
        full = {u["text"]: u for u in placed_units(self.full)}
        self.assertEqual(floor_problems(PROTECTED, self.compact), [])
        for fragment in PICK_FRAGMENTS:
            homes = [t for t in compact if fragment in t]
            self.assertEqual(len(homes), 1, fragment)
            self.assertEqual(key(compact[homes[0]]), key(full[homes[0]]), fragment)
            self.assertEqual(compact[homes[0]]["section"], "step 2", fragment)
            self.assertIsNone(compact[homes[0]]["label"], fragment)

    def test_a_dropped_pick_unit_is_rejected_naming_the_unit(self):
        for fragment, needle in zip(PICK_FRAGMENTS, ("Named task", "Otherwise choose", "Record task-local", "If none")):
            self.assertEqual(fragment[:len(needle)], needle)
            self.assertRejected(cut_unit(self.compact, fragment), needle)

    def test_a_reworded_pick_unit_is_rejected_naming_the_unit(self):
        reworded = cut_unit(self.compact, "Complete dependencies and write scope", "write scope")
        self.assertRejected(reworded, "Otherwise choose")
        self.assertRejected(reworded, "reworded or added")

    def test_a_pick_unit_moved_under_another_step_is_rejected(self):
        unit = PICK_FRAGMENTS[2]
        moved = cut_unit(self.compact, unit)
        moved = cut(moved, "4. **Preflight.**", "   " + unit + "\n4. **Preflight.**")
        self.assertRejected(moved, "detached unit")
        self.assertRejected(moved, "Record task-local")

    def test_a_shrunken_pick_table_is_rejected_for_every_floor_fragment(self):
        for fragment in PICK_FLOOR:
            shrunk = tuple(f for f in PICK_FRAGMENTS if f != fragment)
            self.assertEqual(len(shrunk), len(PICK_FRAGMENTS) - 1)
            self.assertRejected(self.compact, "pick table lost floor fragments", pick=shrunk)

    def test_a_pick_unit_deleted_from_the_table_and_the_compact_card_is_rejected(self):
        fragment = PICK_FRAGMENTS[1]
        shrunk = tuple(f for f in PICK_FRAGMENTS if f != fragment)
        compact = cut_unit(self.compact, fragment)
        found = self.problems(compact, pick=shrunk)
        self.assertIn("pick floor sentence is missing from the compact card", "\n".join(found))
        self.assertIn("pick table lost floor fragments", "\n".join(found))

    def test_a_compact_check_that_drops_provide_is_rejected(self):
        old = "ask the owner only for what you may not decide or provide;"
        text = " ".join(self.compact.split())
        self.assertIn(old, text)
        weakened = cut_unit(self.compact, "Ask or act: proceed on sufficient intent, and " + old,
                            "Ask or act: proceed on sufficient intent, and ask the owner only for what you may not decide;")
        found = "\n".join(self.problems(weakened))
        self.assertIn("not a unit of the full card", found)
        self.assertIn("floor sentence of R-COMM-07 is missing from the compact card", found)

    def test_a_unit_that_loses_its_sub_label_is_rejected(self):
        self.assertRejected(cut_line(self.compact, "**Other causes:**"), "detached unit")

    def test_a_dropped_restated_rule_is_rejected_naming_the_rule(self):
        self.assertRejected(cut_line(self.compact, "Every required assertion propagates failure."), "R-EVID-06")
        self.assertRejected(cut(self.compact, "then work only inside the write\n   scope.", "then work."), "R-RUN-11")

    def test_a_dropped_self_check_item_is_rejected(self):
        self.assertRejected(cut_line(self.compact, "Board, history, usage row written."), "self-check")

    def test_a_shrunken_protected_table_is_rejected_for_every_floor_rule(self):
        for rule_id in FLOOR_IDS:
            shrunk = [entry for entry in PROTECTED if entry[0] != rule_id]
            self.assertRejected(self.compact, rule_id, shrunk)

    def test_a_floor_sentence_deleted_from_the_table_and_the_compact_card_is_rejected(self):
        for rule_id, fragment, needle in (
            ("R-RUN-12", "Count cycles in one pool, shared across", "Count cycles in one pool, shared across"),
            ("R-EVID-06", "Every required assertion propagates failure.", "Every required assertion propagates"),
        ):
            trimmed = [(i, c, tuple(f for f in frags if f != fragment)) if i == rule_id else (i, c, frags)
                       for i, c, frags in PROTECTED]
            self.assertNotEqual(trimmed, PROTECTED)
            self.assertRejected(self.compact, "lost fragments of " + rule_id, trimmed)
            compact = cut_line(self.compact, needle)
            self.assertRejected(compact, "floor", trimmed)
            self.assertRejected(compact, rule_id, trimmed)
        # Dropping the unit alone, with the table intact, is also rejected.
        self.assertRejected(cut_line(self.compact, "Count cycles in one pool, shared across"), "R-RUN-12")

    def test_a_ledger_rule_in_neither_table_or_in_both_is_rejected(self):
        ledger = copy.deepcopy(self.ledger)
        extra = copy.deepcopy(ledger["rules"][0])
        extra.update({"rule_id": "R-TEST-99", "class": "safety-invariant", "hot_path": False})
        ledger["rules"].append(extra)
        self.assertIn("R-TEST-99", "\n".join(completeness_problems(ledger, PROTECTED, NOT_RESTATED)))
        both = dict(NOT_RESTATED, **{"R-RUN-29": "also listed as not restated"})
        self.assertIn("R-RUN-29", "\n".join(completeness_problems(self.ledger, PROTECTED, both)))

    def test_a_protected_rule_that_the_ledger_no_longer_gates_is_rejected(self):
        ledger = copy.deepcopy(self.ledger)
        for rule in ledger["rules"]:
            if rule["rule_id"] == "R-STATE-01":
                rule["hot_path"] = False
        self.assertRejected_with_ledger(ledger, "R-STATE-01")

    def assertRejected_with_ledger(self, ledger, needle):
        found = compact_problems(self.full, self.compact, PROTECTED, ledger)
        self.assertIn(needle, "\n".join(found))

    # The valid alternative.

    def test_reflowed_lines_reordered_non_protected_units_and_an_extra_full_card_unit_are_accepted(self):
        reflowed = cut(self.compact, "A task is Complete only after they pass.\n   Every required assertion",
                       "A task is Complete only after they pass. Every required assertion")
        lines = reflowed.split("\n")
        first = [i for i, l in enumerate(lines) if "Append the usage row." in l][0]
        second = [i for i, l in enumerate(lines) if "Rebuild an existing plan view." in l][0]
        self.assertEqual(second, first + 1)
        lines[first], lines[second] = lines[second], lines[first]
        reflowed = "\n".join(lines)
        self.assertEqual(self.problems(reflowed), [])

    def test_the_pick_units_reflowed_over_other_lines_and_the_checks_as_bullets_or_one_line_are_accepted(self):
        text = self.compact
        begin = text.index("2. **Pick.**")
        end = text.index("\n3. **Claim.**")
        block = " ".join(text[begin:end].split())
        ask = "Ask or act: proceed on sufficient intent"
        waiting = "The `Waiting on owner` row of [State transitions](#state-transitions) lists those triggers."
        self.assertIn(ask, block)
        self.assertIn(waiting, block)
        head, rest = block.split(ask, 1)
        check = ask + rest.split(waiting, 1)[0].rstrip(" -")
        # The pick units over two other lines, the first check on one line as a bullet, the trigger line as a bullet.
        words = head.rstrip(" -").split()
        reflowed = ("2. **Pick.** " + " ".join(words[2:6]) + "\n   " + " ".join(words[6:]) + "\n   - " + check + "\n   * " + waiting)
        self.assertNotEqual(reflowed, text[begin:end])
        self.assertEqual(self.problems(text[:begin] + reflowed + text[end:]), [])


if __name__ == "__main__":
    unittest.main()
