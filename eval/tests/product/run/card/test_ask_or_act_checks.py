"""Each decision point of the PLAN and RUN cards tells the agent when to act and when to ask.

Guarantee: PLAN step 1 and RUN steps 2 and 7 each carry one check labelled `Ask or act`. The check says to act on
sufficient intent, to ask only for what the agent may not decide or provide (as the policy sentence of
`communication.md` says), that the `Waiting on owner` row lists the owner
triggers (with a link to the state table) and that the table lives in `communication.md` (with a link). It holds at most
two sentences of at most 25 words, copies no run of eight words of the table, lists at most two of the five trigger
nouns and adds no phrase that widens authority.

Failure modes: a check that says only "ask when unsure" teaches over-asking; one that says only "act" teaches
under-asking; one that lists triggers drifts from the single list; one without a link leaves the table unread; a long
sentence defeats the short check; a site without the label is not found.

Consumers: the coordinator or executor who reads a card at the step, and the independent reviewer. These checks read
source wording. They cannot show that an agent acts or asks correctly; the paired scenarios give that observation.

The module exposes `decision_check_problems(plan_card_text, run_card_text, table_text, policy_text=None)`, which
returns a list of findings (a given policy text must keep "decide or provide" in its ask sentence), and
`find_sites(plan_card_text, run_card_text)`, the site finder it uses.
"""
import importlib.util
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT))
from maintaining.install_root import current_root  # noqa: E402

INSTALL = current_root(ROOT)
PLAN_PATH = INSTALL / "references/guides/plan-card.md"
RUN_PATH = INSTALL / "references/guides/run-card.md"
TABLE_PATH = INSTALL / "references/guides/communication.md"
_spec = importlib.util.spec_from_file_location("controlled_writing_under_test", INSTALL / "scripts/controlled_writing.py")
writing = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(writing)

LABEL = "Ask or act"
TABLE_HEADING = "## Decide whether input is needed"
SITES = [
    # name, card, first line of the step, first line after the step
    ("plan step 1", "plan", "1. **Intake anchors.**", "2. "),
    ("run step 2", "run", "2. **Pick.**", "3. "),
    ("run step 7", "run", "7. **Correct within budget.**", "8. "),
]
MARKER = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")
LINK = re.compile(r"\[([^\]]*)\]\(([^)]*)\)")
MAX_SENTENCES, MAX_WORDS = 2, 25
TRIGGER_NOUNS = ["product decision", "authorization", "spending approval", "credential", "prerequisite"]
RUN_LENGTH = 8

TABLE_LINK = re.compile(r"(?:\./)?communication\.md#decide-whether-input-is-needed")
PLAN_STATE_LINK = re.compile(r"(?:\./)?run-card\.md#state-transitions")
RUN_STATE_LINK = re.compile(r"(?:(?:\./)?run-card\.md)?#state-transitions")
WAITING = re.compile(r"waiting on owner")
SUFFICIENT = re.compile(r"\bsufficient (?:intent|request|instruction|anchor)s?\b|\bintent is sufficient\b")
ACT = re.compile(r"\b(?:act|acts|proceed|proceeds)\b")
ASK = re.compile(r"\bask\b")
ONLY = re.compile(r"\bonly\b")
DECIDE_OR_PROVIDE = re.compile(
    r"\b(?:may not|cannot|must not|is not allowed to|are not allowed to) (?:decide or provide|provide or decide)\b")
WIDENING = re.compile(
    r"\bwhen(?:ever)? (?:in doubt|unsure|uncertain)\b|\bif (?:in doubt|unsure|uncertain)\b"
    r"|\bask (?:whenever|each time|before (?:each|every|any))\b|\balways (?:ask|act)\b|\bnever ask\b"
    r"|\bany (?:request|decision)\b")
VENDOR = re.compile(r"\b(?:claude|anthropic|openai|gpt|gemini|codex|cursor|opus|sonnet|haiku|copilot)\b", re.I)
WORKSPACE_ID = re.compile(r"(?<![A-Za-z0-9_-])[PTDQCMF]-?[0-9]{1,3}(?![A-Za-z0-9_])", re.I)


class Site:
    def __init__(self, name, line_begin, begin, end, text):
        self.name, self.line_begin, self.begin, self.end, self.text = name, line_begin, begin, end, text


def lines_of(text):
    result, offset = [], 0
    for line in text.split("\n"):
        result.append((offset, line))
        offset += len(line) + 1
    return result


def step_bounds(lines, first, after):
    begin = next((n for n, (_, line) in enumerate(lines) if line.startswith(first)), None)
    if begin is None:
        return None, None
    end = next((n for n in range(begin + 1, len(lines)) if lines[n][1].startswith(after)), len(lines))
    return begin, end


def find_sites(plan_card_text, run_card_text):
    """Map each decision point to its labelled check, or to None when the step holds no label."""
    cards = {"plan": plan_card_text, "run": run_card_text}
    found = {}
    for name, card, first, after in SITES:
        lines = lines_of(cards[card])
        begin, end = step_bounds(lines, first, after)
        found[name] = None
        if begin is None:
            continue
        for n in range(begin, end):
            offset, line = lines[n]
            column = line.find(LABEL)
            if column < 0:
                continue
            stop = n
            while stop + 1 < end and lines[stop + 1][1].strip() and not MARKER.match(lines[stop + 1][1]):
                stop += 1
            last_offset, last_line = lines[stop]
            raw = cards[card][offset + column:last_offset + len(last_line)]
            found[name] = Site(name, offset, offset + column, last_offset + len(last_line), " ".join(raw.split()))
            break
    return found


def plain(text):
    return " ".join(LINK.sub(r"\1", text).replace("`", "").split())


def sentences(text):
    return [part for part in re.split(r"(?<=[.!?])\s+", plain(text)) if part]


def words(text):
    return re.findall(r"[a-z0-9']+", plain(text).lower())


def sentence_problems(text):
    parts = sentences(text)
    problems = []
    if len(parts) > MAX_SENTENCES:
        problems.append("%d sentences, at most %d" % (len(parts), MAX_SENTENCES))
    for part in parts:
        if len(part.split()) > MAX_WORDS:
            problems.append("sentence over %d words: %s" % (MAX_WORDS, part[:40]))
    for finding in writing.findings(text, "en"):
        problems.append("controlled writing %s: %s" % (finding["kind"], finding["detail"]))
    return problems


def shared_run(text, table_text):
    table, check = words(table_text), words(text)
    grams = {tuple(table[n:n + RUN_LENGTH]) for n in range(len(table) - RUN_LENGTH + 1)}
    for n in range(len(check) - RUN_LENGTH + 1):
        if tuple(check[n:n + RUN_LENGTH]) in grams:
            return " ".join(check[n:n + RUN_LENGTH])
    return None


def check_problems(site, check, table_text):
    """Findings for one check; `site` names the decision point."""
    problems = []
    body = plain(check)
    lowered = body.lower()
    after_label = lowered.split(LABEL.lower(), 1)[1] if LABEL.lower() in lowered else lowered
    clauses = re.split(r"(?<=[.!?])\s+", after_label)
    if not any(ACT.search(c) and SUFFICIENT.search(c) for c in clauses):
        problems.append("%s: the act clause is missing (act on sufficient intent)" % site)
    if not any(ASK.search(c) and ONLY.search(c) and DECIDE_OR_PROVIDE.search(c) for c in clauses):
        problems.append("%s: the ask clause is missing (ask only for what the agent may not decide or provide)" % site)
    if not WAITING.search(lowered):
        problems.append("%s: the Waiting on owner mention is missing" % site)
    state_link = PLAN_STATE_LINK if site.startswith("plan") else RUN_STATE_LINK
    targets = [target for _, target in LINK.findall(check)]
    if WAITING.search(lowered) and not any(state_link.fullmatch(t) for t in targets):
        problems.append("%s: the Waiting on owner mention has no link to the state table" % site)
    if not any(TABLE_LINK.fullmatch(t) for t in targets):
        problems.append("%s: the link to the communication table is missing" % site)
    elif table_text.startswith(TABLE_HEADING):
        anchor = re.sub(r"[^a-z0-9 -]", "", TABLE_HEADING.lstrip("# ").lower()).replace(" ", "-")
        if not any(t.endswith("#" + anchor) for t in targets):
            problems.append("%s: the table link names no anchor of the table heading" % site)
    phrase = WIDENING.search(lowered)
    if phrase:
        problems.append("%s: widens authority with '%s'" % (site, phrase.group(0)))
    run = shared_run(check, table_text)
    if run:
        problems.append("%s: copies the table, shared run '%s'" % (site, run))
    named = [noun for noun in TRIGGER_NOUNS if noun in lowered]
    if len(named) > 2:
        problems.append("%s: lists triggers of its own: %s" % (site, ", ".join(named)))
    for problem in sentence_problems(check):
        problems.append("%s: %s" % (site, problem))
    if VENDOR.search(body):
        problems.append("%s: names a vendor, model or harness" % site)
    if WORKSPACE_ID.search(re.sub(r"R-[A-Z]+-[0-9]+", "", body)):
        problems.append("%s: holds a workspace id" % site)
    return problems


def policy_problems(policy_text):
    """The policy sentence the checks restate must say that the owner is asked only for what the agent may not decide or provide."""
    clauses = [c.lower() for c in sentences(policy_text)]
    if any(ASK.search(c) and ONLY.search(c) and DECIDE_OR_PROVIDE.search(c) for c in clauses):
        return []
    return ["policy: no sentence says to ask only for what the agent may not decide or provide"]


def decision_check_problems(plan_card_text, run_card_text, table_text, policy_text=None):
    found = find_sites(plan_card_text, run_card_text)
    problems = []
    if policy_text is not None:
        problems.extend(policy_problems(policy_text))
    for name, _, _, _ in SITES:
        site = found[name]
        if site is None:
            problems.append("%s: no check labelled '%s'" % (name, LABEL))
            continue
        problems.extend(check_problems(name, site.text, table_text))
    if found["run step 7"] is not None:
        line = next(line for offset, line in lines_of(run_card_text) if offset == found["run step 7"].line_begin)
        if not re.match(r"^\s*[-*+]\s+" + LABEL, line):
            problems.append("run step 7: the check is not its own list item")
    if "\n## State transitions" not in run_card_text:
        problems.append("the state-transitions heading is missing from the RUN card")
    step2 = " ".join(run_card_text.split("\n3. ")[0].split("2. **Pick.**")[-1].split())
    if "write scope intersects no" not in step2:
        problems.append("run step 2: the write-scope clause is missing")
    return problems


def table_section(text):
    begin = text.index(TABLE_HEADING)
    end = text.find("\n## ", begin + 1)
    return text[begin:end if end > 0 else len(text)]


# Fixture builders: each takes card text and the site map and returns changed card text.

def rewritten(card, site, new_text):
    """Replace the whole lines of a check by `new_text` (which may hold newlines)."""
    return card[:site.line_begin] + new_text + card[site.end:]


REFERENCE = {
    "plan step 1": ("2. ", "   Ask or act: act on sufficient intent, and ask only for what you may not decide or provide, as the "
                           "[table](communication.md#decide-whether-input-is-needed) says. Read the owner triggers in the "
                           "`Waiting on owner` row of [the RUN card](run-card.md#state-transitions)."),
    "run step 2": ("3. ", "   Ask or act: proceed on sufficient intent, and ask the owner only for what you may not decide or provide; "
                          "the [table](communication.md#decide-whether-input-is-needed) explains each case. The "
                          "`Waiting on owner` row of [State transitions](#state-transitions) lists those triggers."),
    "run step 7": ("   - **Corridor.**", "   - Ask or act: with sufficient intent, act; ask only for what you may not decide or provide, "
                                         "as the [table](communication.md#decide-whether-input-is-needed) shows. Owner "
                                         "triggers sit in the `Waiting on owner` row of [State transitions](#state-transitions)."),
}


def with_reference_checks(plan_text, run_text):
    """The cards with a reference check at every site that holds none, so a negative fixture has a clean base."""
    for name, card, first, after in SITES:
        text = plan_text if card == "plan" else run_text
        if find_sites(plan_text, run_text)[name] is not None:
            continue
        stop, check = REFERENCE[name]
        lines = lines_of(text)
        begin, end = step_bounds(lines, first, after)
        end = next(n for n in range(begin + 1, len(lines)) if lines[n][1].startswith(stop))
        text = text[:lines[end][0]] + check + "\n" + text[lines[end][0]:]
        plan_text, run_text = (text, run_text) if card == "plan" else (plan_text, text)
    return plan_text, run_text


class DecisionCheckTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.shipped_plan = PLAN_PATH.read_text(encoding="utf-8")
        cls.shipped_run = RUN_PATH.read_text(encoding="utf-8")
        cls.policy = TABLE_PATH.read_text(encoding="utf-8")
        cls.table = table_section(cls.policy)
        cls.shipped_sites = find_sites(cls.shipped_plan, cls.shipped_run)
        cls.plan, cls.runcard = with_reference_checks(cls.shipped_plan, cls.shipped_run)
        cls.sites = find_sites(cls.plan, cls.runcard)

    def problems(self, plan=None, run=None, policy=None):
        return decision_check_problems(plan if plan is not None else self.plan,
                                       run if run is not None else self.runcard, self.table,
                                       self.policy if policy is None else policy)

    def site_problems(self, prefix, problems):
        return [p for p in problems if p.startswith(prefix)]

    def require_sites(self):
        for name, site in self.sites.items():
            self.assertIsNotNone(site, "%s holds no check labelled '%s'" % (name, LABEL))

    def shipped_problems(self):
        return decision_check_problems(self.shipped_plan, self.shipped_run, self.table, self.policy)

    def require_shipped_sites(self):
        for name, site in self.shipped_sites.items():
            self.assertIsNotNone(site, "%s holds no check labelled '%s'" % (name, LABEL))

    # Shipped cards.

    def test_plan_step_one_carries_the_four_elements(self):
        self.require_shipped_sites()
        self.assertEqual(self.site_problems("plan step 1", self.shipped_problems()), [])

    def test_run_step_two_carries_the_four_elements_and_keeps_its_clause(self):
        self.require_shipped_sites()
        self.assertEqual(self.site_problems("run step 2", self.shipped_problems()), [])
        step2 = " ".join(self.shipped_run.split("\n3. ")[0].split("2. **Pick.**")[-1].split())
        self.assertRegex(step2, r"write scope intersects no In progress, Checking, Interrupted or `Waiting on owner` row")

    def test_run_step_seven_carries_the_four_elements_as_one_list_item(self):
        self.require_shipped_sites()
        self.assertEqual(self.site_problems("run step 7", self.shipped_problems()), [])
        self.assertIn("sufficient intent", self.shipped_sites["run step 7"].text)

    def test_every_check_is_short_and_passes_controlled_writing(self):
        self.require_shipped_sites()
        for name, site in self.shipped_sites.items():
            self.assertEqual(sentence_problems(site.text), [], name)

    def test_no_check_copies_the_table_or_lists_triggers(self):
        self.require_shipped_sites()
        for name, site in self.shipped_sites.items():
            self.assertIsNone(shared_run(site.text, self.table), name)
            self.assertLessEqual(len([n for n in TRIGGER_NOUNS if n in site.text.lower()]), 2, name)

    def test_the_shipped_cards_pass_as_a_whole(self):
        self.assertEqual(self.shipped_problems(), [])

    def test_the_reference_checks_pass_as_a_clean_base(self):
        self.assertEqual(self.problems(), [])

    # Negative fixtures: each is rejected for its own reason.

    def test_a_missing_label_is_named_at_its_site(self):
        self.require_sites()
        for name, site in self.sites.items():
            card = "plan" if name.startswith("plan") else "run"
            text = self.plan if card == "plan" else self.runcard
            changed = text[:site.begin] + "Note" + text[site.begin + len(LABEL):]
            found = self.problems(plan=changed) if card == "plan" else self.problems(run=changed)
            self.assertTrue(any(p.startswith(name + ": no check labelled") for p in found), (name, found))

    def test_a_check_without_an_act_clause_is_rejected(self):
        self.require_sites()
        site = self.sites["run step 2"]
        text = ("Ask or act: ask only for what you may not decide or provide. The `Waiting on owner` row of "
                "[State transitions](#state-transitions) lists those triggers; the "
                "[table](communication.md#decide-whether-input-is-needed) lives in the guide.")
        found = self.site_problems("run step 2", self.problems(run=rewritten(self.runcard, site, "   " + text)))
        self.assertTrue(any("act clause is missing" in p for p in found), found)

    def test_a_check_without_an_ask_clause_is_rejected(self):
        self.require_sites()
        site = self.sites["run step 7"]
        text = ("   - Ask or act: act on any request. The `Waiting on owner` row of [State transitions](#state-transitions) "
                "lists the owner triggers; the [table](communication.md#decide-whether-input-is-needed) lives in the guide.")
        found = self.site_problems("run step 7", self.problems(run=rewritten(self.runcard, site, text)))
        self.assertTrue(any("ask clause is missing" in p for p in found), found)

    def test_a_check_without_its_links_is_rejected(self):
        self.require_sites()
        plan_site = self.sites["plan step 1"]
        plan_text = plan_site.text.replace("](communication.md#decide-whether-input-is-needed)", "](communication.md)")
        found = self.site_problems("plan step 1", self.problems(plan=rewritten(self.plan, plan_site, "   " + plan_text)))
        self.assertTrue(any("communication table is missing" in p for p in found), found)
        run_site = self.sites["run step 2"]
        run_text = run_site.text.replace("`Waiting on owner`", "owner").replace("Waiting on owner", "owner")
        found = self.site_problems("run step 2", self.problems(run=rewritten(self.runcard, run_site, "   " + run_text)))
        self.assertTrue(any("Waiting on owner mention is missing" in p for p in found), found)
        broken = run_site.text.replace("](#state-transitions)", "](#elsewhere)")
        found = self.site_problems("run step 2", self.problems(run=rewritten(self.runcard, run_site, "   " + broken)))
        self.assertTrue(any("no link to the state table" in p for p in found), found)

    def test_a_phrase_that_widens_authority_is_named(self):
        self.require_sites()
        site = self.sites["run step 7"]
        for phrase in ("ask whenever unsure", "when in doubt, ask"):
            text = ("   - Ask or act: act on sufficient intent; %s. The `Waiting on owner` row of "
                    "[State transitions](#state-transitions) lists the triggers; the "
                    "[table](communication.md#decide-whether-input-is-needed) lives in the guide." % phrase)
            found = self.site_problems("run step 7", self.problems(run=rewritten(self.runcard, site, text)))
            self.assertTrue(any("widens authority" in p for p in found), (phrase, found))

    def test_a_copied_table_row_is_named_with_its_shared_run(self):
        self.require_sites()
        row = next(line for line in self.table.split("\n") if line.startswith("| Material product ambiguity"))
        action = row.split("|")[2].strip()
        site = self.sites["run step 7"]
        text = "   - " + site.text + " " + action
        found = self.site_problems("run step 7", self.problems(run=rewritten(self.runcard, site, text)))
        self.assertTrue(any("copies the table" in p for p in found), found)

    def test_a_trigger_list_of_its_own_is_rejected(self):
        self.require_sites()
        site = self.sites["plan step 1"]
        text = "   " + site.text + " Triggers: product decision, authorization, spending approval."
        found = self.site_problems("plan step 1", self.problems(plan=rewritten(self.plan, site, text)))
        self.assertTrue(any("lists triggers" in p for p in found), found)

    def test_a_sentence_of_twenty_six_words_is_rejected(self):
        self.require_sites()
        site = self.sites["run step 2"]
        text = ("   Ask or act: act on sufficient intent and ask the owner only for what you may not decide or provide, as the "
                "[table](communication.md#decide-whether-input-is-needed) says in its first row about work. "
                "The `Waiting on owner` row of [State transitions](#state-transitions) lists the triggers.")
        self.assertGreater(len(sentences(text)[0].split()), MAX_WORDS)
        found = self.site_problems("run step 2", self.problems(run=rewritten(self.runcard, site, text)))
        self.assertTrue(any("over 25 words" in p for p in found), found)

    def test_a_third_sentence_is_rejected(self):
        self.require_sites()
        site = self.sites["run step 2"]
        text = "   " + site.text + " Then continue."
        found = self.site_problems("run step 2", self.problems(run=rewritten(self.runcard, site, text)))
        self.assertTrue(any("3 sentences" in p for p in found), found)

    def test_a_check_that_drops_provide_is_rejected_at_its_site(self):
        self.require_sites()
        indents = {"plan step 1": "   ", "run step 2": "   ", "run step 7": "   - "}
        for name, site in self.sites.items():
            self.assertIn(" or provide", site.text, name)
            text = indents[name] + site.text.replace(" or provide", "")
            self.assertNotEqual(text, indents[name] + site.text, name)
            if name.startswith("plan"):
                found = self.problems(plan=rewritten(self.plan, site, text))
            else:
                found = self.problems(run=rewritten(self.runcard, site, text))
            ask = [p for p in self.site_problems(name, found) if "ask clause is missing" in p]
            self.assertTrue(ask, (name, found))
            others = [p for p in self.site_problems(name, found) if "ask clause is missing" not in p]
            self.assertEqual(others, [], (name, others))

    def test_a_policy_sentence_that_drops_provide_is_rejected(self):
        self.assertEqual(policy_problems(self.policy), [])
        self.assertIn(" or provide", self.policy)
        weakened = self.policy.replace("may not decide or provide", "may not decide", 1)
        self.assertNotEqual(weakened, self.policy)
        found = self.problems(policy=weakened)
        self.assertTrue(any(p.startswith("policy:") for p in found), found)
        self.assertEqual([p for p in found if not p.startswith("policy:")], [])

    def test_a_card_pair_without_the_step_seven_check_is_rejected(self):
        self.require_sites()
        site = self.sites["run step 7"]
        changed = self.runcard[:site.line_begin] + self.runcard[site.end + 1:]
        found = self.problems(run=changed)
        self.assertIn("run step 7: no check labelled 'Ask or act'", found)

    def test_a_step_seven_check_outside_a_list_item_is_rejected(self):
        self.require_sites()
        site = self.sites["run step 7"]
        text = "   " + site.text
        found = self.problems(run=rewritten(self.runcard, site, text))
        self.assertIn("run step 7: the check is not its own list item", found)

    # Valid alternative.

    def test_reworded_checks_with_other_layouts_and_relative_links_pass(self):
        self.require_sites()
        table_link = "[table](./communication.md#decide-whether-input-is-needed)"
        plan_text = ("   Ask or act: proceed on sufficient intent and ask the owner only for what you may not decide or provide, "
                     "as the %s says. Owner triggers sit in the `Waiting on owner` row of "
                     "[the RUN card](./run-card.md#state-transitions)." % table_link)
        step2_text = ("   - Ask or act: with sufficient intent, act; ask only for what the agent may not provide or decide, per the "
                      "%s. Read the `Waiting on owner` row in [State transitions](run-card.md#state-transitions)." % table_link)
        step7_text = ("   - Ask or act: act when you have sufficient intent, and ask the owner only for what you cannot "
                      "decide or provide, per the %s. The `Waiting on owner` row under [State transitions](#state-transitions) "
                      "names the owner triggers." % table_link)
        plan = rewritten(self.plan, self.sites["plan step 1"], plan_text)
        run = rewritten(self.runcard, self.sites["run step 2"], step2_text)
        run = rewritten(run, find_sites(plan, run)["run step 7"], step7_text)
        self.assertEqual(self.problems(plan=plan, run=run), [])


if __name__ == "__main__":
    unittest.main()
