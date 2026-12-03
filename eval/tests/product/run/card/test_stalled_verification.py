"""Stalled product verification: after two or more repairs to checks, probes, harnesses, verifiers or records
with no direct product observation since, the RUN coordinator answers four questions from retained records at each
recovery decision and then continues, changes the observation, pauses with independent work or escalates one
material decision. A repaired instrument is restored capability, never product progress.

Guarantee: the shipped RUN guide holds the Stalled verification section (definition, four questions, four
choices, light path), the packet, successor and pointer sentences, the one linkless routing sentence in both RUN
cards, the four ledger rows and the limits log line. Each reader rejects the negative fixture built from the real
text. The cases check wording, placement and the ledger; they do not show that an agent follows the rule.
Standard library only; no network."""
import hashlib
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT))
from maintaining.install_root import current_root  # noqa: E402

INSTALL = current_root(ROOT)
GUIDES = INSTALL / "references/guides"
RUN_GUIDE = GUIDES / "run.md"
CARD = GUIDES / "run-card.md"
COMPACT = GUIDES / "run-card-compact.md"
COMMUNICATION = GUIDES / "communication.md"
LITE = INSTALL / "references/lite-plan.tmpl.md"
LEDGER = ROOT / "eval/rules/ledger.json"
CHAIN_README = ROOT / "eval/install/reading-budget/README.md"

ANCHOR = '<a id="stalled-verification"></a>'
HEADING = "### Stalled verification"
NEXT_HEADING = "## Operational recovery"
RECOMMENDATION_TAIL = "present only options that fit the observed failure and remaining checks."
PROTECTED_START = "When a correction budget or no-progress stop blocks work"
PROTECTED_SHA256 = "6026f45c13b9a3702a21f442fbc9263c29705eb1c49e27fc582298d9b11a5294"
CARD_LINE = ("     - A repaired check, probe, harness or record restores capability, not product progress; "
             "at recovery decisions, see run.md Stalled verification.")
PACKET_SENTENCE = ("For stalled verification, the packet also names the latest direct product observation with "
                   "its environment, and the eligible independent work.")
SUCCESSOR_SENTENCES = (
    "A successor for the same acceptance criterion, whatever its id, revision, phase, budget or environment, "
    "starts its recovery decisions from the latest direct product observation.",
    "It also carries that observation's environment and every repair made since.")
COMMUNICATION_POINTER = ("For stalled product verification, follow [Stalled verification](run.md#stalled-verification) "
                         "before another repair.")
LITE_FRAGMENT = "references/guides/run.md#stalled-verification"
LOG_PATTERN = (r"(?is)raises both limits to the measured 5512 and 1321\b[^\n]*R-RUN-51[^\n]*by the owner's decision")
RULES = {
    "R-RUN-49": ("f9b0827727089570edf7772d743d766a57f6a7619162d8b9f5ecdb36bfa56d3c",
                 "At each recovery decision on stalled verification"),
    "R-RUN-50": ("8b0427bcbac583d82ed437b5e0765b5a332c8b6caa31d77f0bff4f4bd5c9eb81", "Then choose one action"),
    "R-RUN-51": ("ca07c881539da33426e48b8a11bcd418dafa6216717306fc40b02b94ff3d4eb1",
                 "counts as restored capability, never as product progress"),
    "R-RUN-52": ("58591a601f2e501b7050f3cbf87343e077fc53211494e3fd3fede580b68467f2",
                 "A successor for the same acceptance criterion, whatever"),
}
STATEMENTS = {
    "R-RUN-49": ("When two or more repairs since the latest direct product observation changed only checks, probes, "
                 "harnesses, verifiers or records, each recovery decision first answers from retained records, once "
                 "in the attempt journal, what that observation is with its record, environment and result, what "
                 "each later repair established, which outcomes the next action could observe and the decision each "
                 "leads to, and what proceeds now, including eligible independent work."),
    "R-RUN-50": ("After those answers the coordinator continues, inside any corridor, only when the authorized next "
                 "action's outcomes lead to different decisions, stating the expected observation and stop condition "
                 "first; otherwise it changes the observation or strategy, pauses the affected task with its last "
                 "product verdict while independent work continues, or escalates one material owner decision with "
                 "its incremental effect."),
    "R-RUN-51": ("At a recovery decision, a repaired check, probe, harness, verifier or record counts as restored "
                 "capability, never as product progress toward acceptance."),
    "R-RUN-52": ("A successor for the same acceptance criterion, whatever its task id, verifier or harness revision, "
                 "phase, budget or environment, starts its recovery decisions from the latest direct product "
                 "observation, that observation's environment and every repair made since."),
}


def section_of(run):
    """The lines of the Stalled verification section, anchor included, or None when the section is misplaced."""
    lines = run.split("\n")
    anchors = [n for n, line in enumerate(lines) if line == ANCHOR]
    if len(anchors) != 1:
        return None
    start = anchors[0]
    if lines[start + 1] != HEADING:
        return None
    tail = [n for n, line in enumerate(lines) if line == RECOMMENDATION_TAIL or line.endswith(RECOMMENDATION_TAIL)]
    follow = [n for n, line in enumerate(lines) if line == NEXT_HEADING]
    if len(tail) != 1 or len(follow) != 1 or not tail[0] < start < follow[0]:
        return None
    if lines[follow[0] - 1] != "" or lines[start - 1] != "":
        return None
    return lines[start:follow[0] - 1]


def need(problems, fragment, text, label):
    if fragment not in text:
        problems.append("%s lacks %r" % (label, fragment))


def read_section_placement(run):
    section = section_of(run)
    return [] if section else ["the section sits between Recovery recommendation and Operational recovery: no"]


def read_definition(section):
    text = "\n".join(section)
    problems = []
    sentence = next((s for s in re.split(r"(?<=[.])\s+", text) if "two or more repairs" in s), "")
    for fragment in ("two or more repairs", "since the latest direct product observation",
                     "checks, probes, harnesses, verifiers or records"):
        need(problems, fragment, sentence, "the stall sentence")
    sentence = next((s for s in re.split(r"(?<=[.])\s+", text) if s.startswith("A direct product observation")), "")
    for fragment in ("is the product's result on its acceptance check or in production",
                     "fixture, synthetic and probe results are diagnostic only"):
        need(problems, fragment, sentence, "the definition sentence")
    need(problems, "Without one, count repairs from the task's start", text, "the section")
    sentence = next((s for s in re.split(r"(?<=[.])\s+", text) if "restored capability" in s), "")
    need(problems, "restored capability", sentence, "the capability sentence")
    need(problems, "never as product progress", sentence, "the capability sentence")
    return problems


def read_questions(section):
    items = [line for line in section if re.match(r"^[0-9]+\. ", line)]
    problems = []
    if [line[:2] for line in items] != ["1.", "2.", "3.", "4."]:
        return ["the questions are not a numbered list of four"]
    wanted = (("latest direct product observation", "record", "environment", "result"),
              ("explanation eliminated", "capability restored", "uncertainty left"),
              ("at least two", "decision"),
              ("independent work",))
    for item, fragments in zip(items, wanted):
        for fragment in fragments:
            need(problems, fragment, item, item[:3])
    return problems


def read_choices(section, guides):
    bullets = [line for line in section if line.startswith("- **")]
    names = [re.match(r"- \*\*([A-Za-z]+)\*\*", line).group(1) for line in bullets]
    if names != ["Continue", "Change", "Pause", "Escalate"]:
        return ["the choices are %s, not Continue, Change, Pause, Escalate" % names]
    wanted = (("inside any corridor", "authorized", "different decisions", "expected observation", "stop condition"),
              ("cannot separate", "never counts as acceptance"),
              ("last product verdict",),
              ("one material owner decision", "incremental effect", "spent cycles", "existing approvals"))
    problems = []
    for name, bullet, fragments in zip(names, bullets, wanted):
        for fragment in fragments:
            need(problems, fragment, bullet, name)
    link = re.search(r"\[[^\]]+\]\(communication\.md#actionable-blocker-recovery\)", bullets[2])
    if not link:
        problems.append("Pause lacks the link to Actionable blocker recovery")
    elif "## Actionable blocker recovery" not in (guides / "communication.md").read_text():
        problems.append("the Pause link does not resolve")
    return problems


def read_light_path(section):
    text = "\n".join(section)
    problems = []
    need(problems, "is not a cycle and adds no field or report", text, "the section")
    sentence = next((s for s in re.split(r"(?<=[.])\s+", text) if "converging" in s), "")
    need(problems, "converging", sentence, "the light-path sentence")
    need(problems, "adds nothing", sentence, "the light-path sentence")
    return problems


def paragraph(text, start):
    block = next((p for p in text.split("\n\n") if p.startswith(start)), "")
    return " ".join(block.split())


def read_packet_and_lineage(run):
    problems = []
    flat = paragraph(run, "The escalation packet names")
    need(problems, PACKET_SENTENCE, flat, "the packet paragraph")
    lineage = next((p for p in run.split("\n\n") if p.startswith("Task IDs survive renaming")), "")
    flat = " ".join(lineage.split())
    for sentence in SUCCESSOR_SENTENCES:
        need(problems, sentence, flat, "the lineage paragraph")
    return problems


def read_pointers(communication, lite):
    problems = []
    block = communication.split("## Actionable blocker recovery", 1)[-1].split("\n## ", 1)[0]
    need(problems, "run.md#stalled-verification", " ".join(block.split()), "Actionable blocker recovery")
    need(problems, LITE_FRAGMENT, lite, "the lite plan template")
    return problems


def card_sentences(text):
    lines = text.split("\n")
    spots = [n for n, line in enumerate(lines) if "restores capability" in line]
    return lines, spots


def read_card(text):
    lines, spots = card_sentences(text)
    if len(spots) != 1:
        return ["the card holds %d routing sentences" % len(spots)]
    spot, line = spots[0], lines[spots[0]]
    problems = []
    for fragment in ("restores capability, not product progress", "Stalled verification"):
        need(problems, fragment, line, "the card sentence")
    if "](" in line or "http" in line:
        problems.append("the card sentence carries a link")
    if len(line.split()) - 1 > 25:
        problems.append("the card sentence is over 25 words")
    if not line.startswith("     - "):
        problems.append("the card sentence is not a sub-bullet")
    above = next((n for n in range(spot - 1, -1, -1) if lines[n].startswith("   - ")), None)
    if above is None or lines[above] != "   - **No progress.**":
        problems.append("the sentence sits under no No progress item")
    return problems


def read_cards(card, compact):
    problems = read_card(card) + read_card(compact)
    one = [line for line in card.split("\n") if "restores capability" in line]
    two = [line for line in compact.split("\n") if "restores capability" in line]
    if one != two:
        problems.append("the two card sentences differ")
    return problems


def read_log(text):
    return [] if re.search(LOG_PATTERN, text) else ["the limits log has no line for the routing sentence"]


def new_sentences(run, card):
    section = section_of(run) or []
    found = []
    for line in section:
        body = re.sub(r"^(?:- |[0-9]+\. )", "", line)
        body = re.sub(r"\*\*", "", body)
        body = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", body)
        if body and not body.startswith("<a id") and not body.startswith("###"):
            found.extend(s for s in re.split(r"(?<=\.)\s+", body) if s)
    found.append(PACKET_SENTENCE)
    found.extend(SUCCESSOR_SENTENCES)
    found.append(COMMUNICATION_POINTER)
    found.append(CARD_LINE.strip()[2:])
    return found


class StalledVerification(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.guide = RUN_GUIDE.read_text()
        cls.section = section_of(cls.guide)
        cls.card = CARD.read_text()
        cls.compact = COMPACT.read_text()

    def test_the_section_follows_the_recovery_recommendation(self):
        self.assertEqual(read_section_placement(self.guide), [])
        self.assertIsNotNone(self.section)
        without_anchor = self.guide.replace(ANCHOR + "\n", "", 1)
        self.assertNotEqual(read_section_placement(without_anchor), [])

    def test_the_definition_separates_product_results_from_diagnostic_ones(self):
        self.assertEqual(read_definition(self.section), [])
        no_synthetic = [line.replace("fixture, synthetic and probe", "fixture and probe") for line in self.section]
        self.assertNotEqual(no_synthetic, self.section)
        self.assertNotEqual(read_definition(no_synthetic), [])
        as_progress = [line.replace("never as product progress", "as product progress") for line in self.section]
        self.assertNotEqual(read_definition(as_progress), [])

    def test_four_questions_come_before_acting(self):
        self.assertEqual(read_questions(self.section), [])
        fewer = [line for line in self.section if not line.startswith("4. ")]
        self.assertNotEqual(read_questions(fewer), [])

    def test_four_choices_cite_the_independent_work_policy(self):
        self.assertEqual(read_choices(self.section, GUIDES), [])
        no_pause = [line for line in self.section if not line.startswith("- **Pause**")]
        self.assertNotEqual(read_choices(no_pause, GUIDES), [])
        no_stop = [line.replace("stop condition", "stop") for line in self.section]
        self.assertNotEqual(no_stop, self.section)
        self.assertNotEqual(read_choices(no_stop, GUIDES), [])
        corridor_only = [line.replace("inside any corridor", "inside the corridor") for line in self.section]
        self.assertNotEqual(corridor_only, self.section)
        self.assertNotEqual(read_choices(corridor_only, GUIDES), [])

    def test_the_converging_path_adds_nothing(self):
        self.assertEqual(read_light_path(self.section), [])
        kept = [line for line in self.section if "converging" not in line]
        self.assertNotEqual(kept, self.section)
        self.assertNotEqual(read_light_path(kept), [])
        self.assertNotIn("](", "\n".join(self.section).replace("(communication.md#actionable-blocker-recovery)", ""))

    def test_the_packet_and_the_successor_name_their_inputs(self):
        self.assertEqual(read_packet_and_lineage(self.guide), [])
        without_packet = self.guide.replace(PACKET_SENTENCE, "")
        self.assertNotEqual(read_packet_and_lineage(without_packet), [])
        without_successor = self.guide.replace(SUCCESSOR_SENTENCES[1], "")
        self.assertNotEqual(read_packet_and_lineage(without_successor), [])

    def test_the_pointers_reach_the_section(self):
        communication, lite = COMMUNICATION.read_text(), LITE.read_text()
        self.assertEqual(read_pointers(communication, lite), [])
        self.assertIn(COMMUNICATION_POINTER, communication)
        self.assertNotEqual(read_pointers(communication.replace("run.md#stalled-verification", "run.md"), lite), [])
        self.assertNotEqual(read_pointers(communication, lite.replace(LITE_FRAGMENT, "run.md")), [])

    def test_both_cards_route_in_one_linkless_sentence(self):
        self.assertEqual(read_cards(self.card, self.compact), [])
        self.assertIn(CARD_LINE, self.card.split("\n"))
        linked = self.card.replace("see run.md Stalled", "see [run.md](run.md#stalled-verification) Stalled")
        self.assertNotEqual(linked, self.card)
        self.assertNotEqual(read_cards(linked, self.compact), [])
        self.assertNotEqual(read_cards(self.card, self.compact.replace(CARD_LINE + "\n", "")), [])

    def test_the_recovery_recommendation_rule_stays_byte_equal(self):
        lines = self.guide.split("\n")
        at = [n for n, line in enumerate(lines) if PROTECTED_START in line]
        self.assertEqual(len(at), 1)
        block = ("\n".join(lines[at[0]:at[0] + 8]) + "\n").encode()
        self.assertEqual(hashlib.sha256(block).hexdigest(), PROTECTED_SHA256)

    def test_the_ledger_rows_hold_the_statements_and_their_homes(self):
        rules = {rule["rule_id"]: rule for rule in json.loads(LEDGER.read_text())["rules"]}
        for rule_id, (digest, fragment) in RULES.items():
            with self.subTest(rule=rule_id):
                rule = rules[rule_id]
                self.assertEqual(rule["statement"], STATEMENTS[rule_id])
                self.assertEqual(rule["statement_sha256"], digest)
                self.assertEqual(hashlib.sha256(rule["statement"].encode()).hexdigest(), digest)
                self.assertEqual((rule["class"], rule["hot_path"], rule["units"]), ("behavioral", False, []))
                self.assertIn("s99-stalled-verification", rule["evidence"]["scenarios"])
                self.assertEqual(rule["evidence"]["status"], "untested")
                self.assertEqual(rule["home_fragment"], fragment)
                path, number = rule["home"].rsplit(":", 1)
                self.assertIn(fragment, (INSTALL / path).read_text().split("\n")[int(number) - 1])
        mirrors = rules["R-RUN-51"]["mirrors"]
        self.assertEqual(len(mirrors), 2)
        for mirror, text in zip(sorted(mirrors), (self.card, self.compact)):
            path, number = mirror.rsplit(":", 1)
            self.assertIn("restores capability", (INSTALL / path).read_text().split("\n")[int(number) - 1])

    def test_every_new_sentence_stays_within_25_words(self):
        self.assertIsNotNone(self.section, "the section is missing")
        for sentence in new_sentences(self.guide, self.card):
            with self.subTest(sentence=sentence[:40]):
                self.assertLessEqual(len(sentence.split()), 25, sentence)

    def test_the_limits_log_names_the_routing_sentence(self):
        self.assertEqual(read_log(CHAIN_README.read_text()), [])
        wrong = CHAIN_README.read_text().replace("measured 5512 and 1321", "measured 5512 and 1320")
        self.assertNotEqual(read_log(wrong), [])
        self.assertNotEqual(read_log("raises both limits to the measured 5512 and 1320 (R-RUN-51), by the owner's decision"), [])


if __name__ == "__main__":
    unittest.main()
