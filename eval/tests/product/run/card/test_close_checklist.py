"""Steps 7 and 8 of the RUN card state each correction and close obligation on its own list item, once,
in order and under its scope label, and a short self-check restates existing obligations without adding one.

The obligation inventory and the self-check table are declared once, below. Every check and every negative
fixture derives from them by fragment, never from an item count, a position or a line number, so a new
obligation needs one new INVENTORY entry and no other edit."""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT))
from maintaining.install_root import current_root  # noqa: E402

CARD_PATH = current_root(ROOT) / "references/guides/run-card.md"

STEP7 = "7. **Correct within budget.**"
STEP8 = "8. **Close.**"
END = "## State transitions"

# One entry per obligation, in card order: (fragments, scope label words or None). A fragment matches when
# it occurs in the item's text after lowercasing and collapsing whitespace. All fragments of an entry sit
# in one item. A fragment that starts with "=" must equal the whole item text. An entry with a scope label
# sits under an item that starts with, or whose bold text holds, those words, or repeats them itself.
INVENTORY = [
    (("classify each failure", "missing or ambiguous requirement", "capability; or undetermined"), None),
    (("send reviewer’s implementation finding, acceptance clause, evidence, closing check to executor", "verify authorship before independent re-review"), None),
    (("capability failure declared in the brief is corrected only once, one tier up",), None),
    (("three failed correction-validation cycles per task are the default budget", "verification is not stalled",
      "narrows the failing checks"), "task pool"),
    (("shared across the executor, reviewer, checker, interruptions, resumptions and sessions",), "task pool"),
    (("first validation of an implementation fault is not a cycle",), "task pool"),
    (("a successful correction resets no counter",), "task pool"),
    (("one pool of two cycles per initiative",), "unowned integration"),
    (("ask or act", "sufficient intent"), None),
    (("budget is the task pool across all roles",), "corridor"),
    (("correct and revalidate an in-corridor defect without asking",), "corridor"),
    (("ask only when work widens effects or risk",
      "other files, public code, permissions, publication, acceptance, total budget, larger verification"),
     "corridor"),
    (("a review without a verdict in its reserved time stays", "never pass or hold"), "corridor"),
    (("two identical no-progress observations stop the task immediately",), "no progress"),
    (("identical means the same signature", "failing assertion and normalized output",
      "timestamps, paths and durations removed"), "no progress"),
    (("a repaired check, probe, harness or record restores capability", "not product progress",
      "stalled verification"), "no progress"),
    (("write their shared premise in one journal line",), None),
    (("produce an escalation packet",), "other causes"),
    (("the task becomes blocked, or", "waiting on owner"), "other causes"),
    (("require a separate", "independent verdict", "accepting the final revision before complete", "recorded owner waiver"), None),
    (("coordinator chooses next action", "pending required proof cannot support complete"), None),
    (("end the report with a receipt", "completion", "remains", "next-step ownership"), None),
    (("set a complete task's", "map-delta.json", "before any view rebuild"), None),
    (("update the board", "hash-before-write"), None),
    (("append one history line",), None),
    (("the usage row",), None),
    (("rebuild an existing plan view",), None),
    (("=return to pick within the authorized scope.",), None),
    (("deliverable acceptance precedes initiative completion",), None),
    (("read every complete task's brief, report and cited records as prose",), "before closing the initiative"),
    (("an unmet owner request is an", "obligation raised with the owner"), "before closing the initiative"),
    (("also offer the owner its fold", "for map or requirements delta"),
     "before closing the initiative"),
    (("capture the role's observed finish clock as", "include run id, or",
      "with reason for unavailable fields"), None),
    (("never substitute validation end",), None),
    (("at role finish, coordinator records finish/usage rows", "per run id",
      "exact harness-exposed tokens", "empty metrics", "provenance"), None),
    (("an executor cannot observe its own tokens",), None),
    (("remove role and task scratch only from its scratch record", "never by elimination from a shared root"), None),
]

# One row per existing obligation a self-check item may restate: (row, words that must all occur in the
# item, case-insensitive). An item must match exactly one row.
SELF_CHECK = [
    ("checks passed", ("check", "pass")),
    ("pools and limits", ("pool", "limit")),
    ("receipt", ("receipt",)),
    ("map delta", ("map-delta.json",)),
    ("board, history and usage", ("board", "history", "usage")),
    ("plan view", ("plan view",)),
    ("finish clock", ("finishat",)),
    ("scratch", ("scratch",)),
]
SELF_CHECK_WORDS = 12


def norm(text):
    return " ".join(text.lower().split())


def first(entry):
    return entry[0][0].lstrip("=")


ITEM = re.compile(r"^(\s*)(?:[-*+]|\d+[.)]|[a-z][.)])\s+(.*)$")


class Item:
    def __init__(self, indent, start, text):
        self.indent, self.start, self.end, self.text = indent, start, start, text


def bounds(lines):
    begin = next((n for n, line in enumerate(lines) if line.startswith(STEP7)), None)
    end = next((n for n, line in enumerate(lines) if line.strip() == END), None)
    return begin, end


def parse(lines, base=0):
    """Items of a block of lines: a marker line plus its continuation lines. A blank line closes an item."""
    items, open_item = [], False
    for number, line in enumerate(lines, base):
        match = ITEM.match(line)
        if match:
            items.append(Item(len(match.group(1)), number, match.group(2).strip()))
            open_item = True
        elif line.strip() and open_item:
            items[-1].text += " " + line.strip()
            items[-1].end = number
        elif line.strip():
            items.append(Item(len(line) - len(line.lstrip()), number, line.strip()))
            open_item = True
        else:
            open_item = False
    return items


def region(card):
    lines = card.split("\n")
    begin, end = bounds(lines)
    return lines, parse(lines[begin:end], begin)


def is_label(text):
    text = text.strip()
    return text.endswith(":") or re.fullmatch(r"\*\*[^*]+\*\*", text) is not None


def holds(entry, item):
    text = norm(item.text)
    return all(text == f[1:] if f.startswith("=") else f in text for f in entry[0])


def label_words(item, words):
    plain = norm(item.text).replace("*", "")
    bold = " ".join(re.findall(r"\*\*(.+?)\*\*", norm(item.text)))
    return plain.startswith(words) or words in bold


def chains(items):
    stack, result = [], []
    for item in items:
        while stack and stack[-1].indent >= item.indent:
            stack.pop()
        result.append(list(stack))
        stack.append(item)
    return result


def self_check(items):
    """(label index or None, the label's nested items, the items after them)."""
    label = next((n for n, item in enumerate(items)
                  if "self-check" in norm(item.text) and is_label(item.text)), None)
    if label is None:
        return None, [], []
    end = label + 1
    while end < len(items) and items[end].indent > items[label].indent:
        end += 1
    return label, items[label + 1:end], items[end:]


def rows_of(item, rows=SELF_CHECK):
    text = norm(item.text)
    return [name for name, words in rows if all(word in text for word in words)]


def lost(entry, items):
    start = entry[0][0].lstrip("=")
    partial = [item for item in items if start in norm(item.text)]
    if partial:
        missing = [f for f in entry[0] if f.lstrip("=") not in norm(partial[0].text)]
        return "qualifier lost: %s (obligation %s)" % ("; ".join(missing), start)
    return "obligation missing: " + start


def checklist_problems(card_text, inventory=INVENTORY, rows=SELF_CHECK):
    lines = card_text.split("\n")
    begin, end = bounds(lines)
    if begin is None or end is None:
        return ["steps 7 and 8 or the state-transition heading are missing"]
    items = parse(lines[begin:end], begin)
    problems = []
    label, nested, after = self_check(items)
    step8 = next((n for n, item in enumerate(items) if item.text.startswith("**Close.**")), None)
    if label is None:
        problems.append("no self-check list in step 8")
        body = items
    else:
        if step8 is None or label < step8:
            problems.append("the self-check is not in step 8")
        if after:
            problems.append("the self-check is not the last list of step 8: " + after[0].text[:50])
        if not 5 <= len(nested) <= 8:
            problems.append("the self-check holds %d items, expected 5 to 8" % len(nested))
        for item in nested:
            if len(item.text.split()) > SELF_CHECK_WORDS:
                problems.append("self-check item over %d words: %s" % (SELF_CHECK_WORDS, item.text[:50]))
            matched = rows_of(item, rows)
            if len(matched) != 1:
                problems.append("self-check item maps to %d rows: %s" % (len(matched), item.text[:50]))
            for entry in inventory:
                if holds(entry, item):
                    problems.append("self-check item copies an obligation: " + first(entry))
        body = items[:label] + after
    located = {}
    for number, item in enumerate(body):
        hits = [e for e, entry in enumerate(inventory) if holds(entry, item)]
        if len(hits) > 1:
            problems.append("one item holds two obligations: " + " / ".join(first(inventory[e]) for e in hits))
        for e in hits:
            located.setdefault(e, []).append(number)
        if not hits and not is_label(item.text):
            problems.append("item outside the inventory: " + item.text[:50])
    for e, entry in enumerate(inventory):
        spots = located.get(e, [])
        if not spots:
            problems.append(lost(entry, body))
        elif len(spots) > 1:
            problems.append("obligation appears %d times: %s" % (len(spots), first(entry)))
    found = [(e, spots[0]) for e, spots in sorted(located.items())]
    for (a, left), (b, right) in zip(found, found[1:]):
        if left > right:
            problems.append("order: %s must come before %s" % (first(inventory[a]), first(inventory[b])))
    parents = chains(body)
    for e, spots in sorted(located.items()):
        words = inventory[e][1]
        if len(spots) != 1 or not words:
            continue
        item = body[spots[0]]
        if words not in norm(item.text) and not any(label_words(a, words) for a in parents[spots[0]]):
            problems.append("scope lost: %s sits outside '%s'" % (first(inventory[e]), words))
    return problems


# Fixture builders: each takes card text and returns changed card text.

def locate(card, fragment):
    lines, items = region(card)
    hit = [item for item in items if fragment in norm(item.text)]
    assert len(hit) == 1, (fragment, len(hit))
    return lines, hit[0]


def merged(card, upper, lower):
    lines, top = locate(card, upper)
    _, bottom = locate(card, lower)
    assert bottom.start > top.end, "the two obligations do not sit on separate items"
    lines[top.end] += " " + bottom.text
    del lines[bottom.start:bottom.end + 1]
    return "\n".join(lines)


def without(card, fragment):
    lines, item = locate(card, fragment)
    del lines[item.start:item.end + 1]
    return "\n".join(lines)


def doubled(card, fragment):
    lines, item = locate(card, fragment)
    lines[item.end + 1:item.end + 1] = lines[item.start:item.end + 1]
    return "\n".join(lines)


def inserted(card, fragment, text, indent=None):
    lines, item = locate(card, fragment)
    pad = item.indent if indent is None else indent
    lines.insert(item.end + 1, " " * pad + "- " + text)
    return "\n".join(lines)


def swapped(card, upper, lower):
    lines, top = locate(card, upper)
    _, bottom = locate(card, lower)
    assert bottom.start > top.end, "the two obligations do not sit on separate items"
    block = lines[:top.start] + lines[bottom.start:bottom.end + 1] + lines[top.end + 1:bottom.start]
    return "\n".join(block + lines[top.start:top.end + 1] + lines[bottom.end + 1:])


def flattened(card, scope):
    lines, items = region(card)
    sibling = min(item.indent for item in items if item.indent)
    moved = [item for item in items if item.indent > sibling and any(
        holds(entry, item) and entry[1] == scope for entry in INVENTORY)]
    assert moved, "no item sits under the " + scope + " label"
    for item in moved:
        for number in range(item.start, item.end + 1):
            lines[number] = " " * sibling + lines[number].lstrip()
    return "\n".join(lines)


def stripped(card, fragment, words):
    lines, item = locate(card, fragment)
    match = ITEM.match(lines[item.start])
    text = re.sub(r"\s+".join(map(re.escape, words.split())), "", item.text, flags=re.I)
    lines[item.start:item.end + 1] = [lines[item.start][:match.start(2)] + text]
    return "\n".join(lines)


def reflowed(card):
    """The same obligations as lettered sub-items, wrapped over several lines, with extra bold labels."""
    lines, items = region(card)
    begin = items[0].start
    out, count = [], 0
    sibling = min(item.indent for item in items if item.indent)
    for item in items:
        if item.indent == 0:
            out.extend(lines[item.start:item.end + 1])
            continue
        if item.text.startswith("**Task pool.**") or item.text.startswith("Require a separate [independent verdict]"):
            out.append(" " * sibling + "- **Notes.**")
        deeper = item.indent > sibling
        count = count + 1 if deeper else 0
        marker = "%s)" % "abcdefghijklmnopqrstuvwxyz"[count - 1] if deeper else "-"
        words = item.text.split()
        wrapped = [" ".join(words[n:n + 5]) for n in range(0, len(words), 5)]
        out.append(" " * item.indent + marker + " " + wrapped[0])
        out.extend(" " * (item.indent + 3) + piece for piece in wrapped[1:])
    return "\n".join(lines[:begin] + out + lines[items[-1].end + 1:])


class CloseChecklist(unittest.TestCase):
    card = CARD_PATH.read_text()

    def problems(self, card, **extra):
        return checklist_problems(card, **extra)

    def assertNamed(self, problems, *fragments):
        text = " | ".join(problems)
        self.assertTrue(problems, "the fixture was accepted")
        for fragment in fragments:
            self.assertIn(fragment, text)

    def test_each_obligation_sits_alone_once_in_order_under_its_scope(self):
        self.assertEqual(self.problems(self.card), [])

    def test_self_check_restates_without_adding_an_obligation(self):
        lines, items = region(self.card)
        label, nested, after = self_check(items)
        self.assertIsNotNone(label)
        self.assertEqual(after, [])
        self.assertGreaterEqual(label, next(n for n, i in enumerate(items) if i.text.startswith("**Close.**")))
        self.assertTrue(5 <= len(nested) <= 8, len(nested))
        for item in nested:
            self.assertLessEqual(len(item.text.split()), SELF_CHECK_WORDS, item.text)
            self.assertEqual(len(rows_of(item)), 1, item.text)
            self.assertFalse([e for e in INVENTORY if holds(e, item)], item.text)

    def test_headings_links_and_tier_citations_survive(self):
        self.assertIn(STEP7, self.card)
        self.assertIn(STEP8, self.card)
        close = self.card.split(STEP8)[1].split("\n" + END)[0]
        self.assertIn("[Update the board](run.md#close-lint)", close)
        self.assertEqual(self.card.count("run.md#tier-dispatch-and-escalation-limits"), 3)

    def test_merged_obligations_are_found(self):
        card = merged(self.card, "first validation of an implementation fault is not a cycle",
                      "a successful correction resets no counter")
        self.assertNamed(self.problems(card), "first validation of an implementation fault is not a cycle",
                         "a successful correction resets no counter")

    def test_dropped_obligation_is_found(self):
        card = without(self.card, "never substitute validation end")
        self.assertNamed(self.problems(card), "never substitute validation end")

    def test_duplicated_obligation_is_found(self):
        card = doubled(self.card, "ask only when work widens effects or risk")
        self.assertNamed(self.problems(card), "ask only when work widens effects or risk")

    def test_added_obligation_is_found(self):
        card = inserted(self.card, "never substitute validation end", "Run the closing lint twice.")
        self.assertNamed(self.problems(card), "Run the closing lint twice.")

    def test_reordered_obligations_are_found(self):
        card = swapped(self.card, "set a complete task's", "update the board")
        self.assertNamed(self.problems(card), "order", "set a complete task's", "update the board")

    def test_missing_and_long_self_check_are_found(self):
        lines, items = region(self.card)
        label, nested, _ = self_check(items)
        cut = "\n".join(lines[:items[label].start] + lines[nested[-1].end + 1:])
        self.assertNamed(self.problems(cut), "no self-check")
        copy = lines[nested[-1].start:nested[-1].end + 1] * (9 - len(nested))
        long = "\n".join(lines[:nested[-1].end + 1] + copy + lines[nested[-1].end + 1:])
        self.assertNamed(self.problems(long), "self-check holds 9 items")

    def test_reflowed_relabelled_and_lettered_card_is_valid(self):
        card = reflowed(self.card)
        self.assertNotEqual(card, self.card)
        self.assertEqual(len(region(card)[1]), len(region(self.card)[1]) + 2)
        self.assertEqual(self.problems(card), [])

    def test_flat_corridor_loses_its_scope(self):
        card = flattened(self.card, "corridor")
        self.assertNamed(self.problems(card), "scope lost", "ask only when work widens effects or risk",
                         "a review without a verdict in its reserved time stays", "'corridor'")

    def test_each_lost_qualifier_is_found(self):
        tried = 0
        for entry in INVENTORY:
            for fragment in entry[0][1:]:
                with self.subTest(entry=first(entry), fragment=fragment):
                    card = stripped(self.card, first(entry), fragment)
                    self.assertNamed(self.problems(card), "qualifier lost", fragment)
                tried += 1
        self.assertGreater(tried, 0)

    def test_outside_self_check_item_is_found(self):
        lines, items = region(self.card)
        _, nested, _ = self_check(items)
        card = inserted(self.card, norm(nested[-1].text), "Owner approved the release.")
        self.assertNamed(self.problems(card), "self-check item maps to 0 rows", "Owner approved the release.")

    def test_one_more_declared_obligation_needs_one_entry_only(self):
        anchor = "a repaired check, probe, harness or record restores capability"
        text, fragment = "Record each assumption in one journal line.", "record each assumption in one journal line"
        spot = next(n for n, entry in enumerate(INVENTORY) if entry[0][0] == anchor)
        extended = INVENTORY[:spot + 1] + [((fragment,), None)] + INVENTORY[spot + 1:]
        sibling = min(item.indent for item in region(self.card)[1] if item.indent)
        card = inserted(self.card, anchor, text, indent=sibling)
        self.assertEqual(self.problems(card, inventory=extended), [])
        self.assertNamed(self.problems(card), text)
        unrelated = inserted(card, "never substitute validation end", "Run the closing lint twice.")
        self.assertNamed(self.problems(unrelated, inventory=extended), "Run the closing lint twice.")


if __name__ == "__main__":
    unittest.main()
