"""The controlled-writing guide states seven obligations, assigns each to the script or to review, and matches the script's real findings."""
import ast
import importlib.util
import os
from pathlib import Path
import re
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from maintaining.install_root import current_root  # noqa: E402

INSTALL = current_root(ROOT)
FORBIDDEN = {"socket", "ssl", "urllib", "http", "subprocess", "requests", "asyncio", "webbrowser", "os", "shutil"}

ANCHOR = {1: r"idea", 2: r"25", 3: r"active|imperative", 4: r"term", 5: r"acronym", 6: r"vague", 7: r"join|abbreviat"}
TESTER = {1: "review", 2: "script", 3: "review", 4: "review", 5: "review", 6: "script", 7: "review"}
SCRIPT_OBLIGATIONS = {2, 6}
ITEM = re.compile(r"^(\d+)\. (.*)$")

BASE_STYLE_GUIDE = """# Controlled writing

## Rule

Write about 80% of ASD-STE100, with the no-ai-slop reference that the communication guide cites. This guide copies neither source.

- Use one idea per sentence.
- Keep sentences short, at most 25 words.
- Use the active voice and name the actor.
- Use concrete terms, and use one term for one thing.
- Do not use a word from the vague-word lists below.

## When to run it

- PLAN runs the check over `plan.md`, the briefs and `design-contract.md` before it sets a task Ready.
- RUN runs the check over a closure receipt or a blocker report before it writes the text.
- A finding blocks readiness until the text is fixed or the owner accepts it.
"""

VALID_GUIDE = """# Controlled writing

## Rule

This profile is closed and claims no full conformance to ASD-STE100.

1. Use one idea per sentence. Review checks it.
2. Keep sentences short, at most 25 words. The script checks it.
3. Use the active voice and name the actor, or give a clear imperative. Review checks it.
4. Use concrete terms, and use one term for one thing. Review checks it.
5. Define a domain acronym at its first use. Review checks it.
6. Do not use a word from the vague-word lists below. The script checks it.
7. Do not join words, and do not invent abbreviations to evade the limit. Review checks it.

A review finding names the obligation by its number and cites the passage by file and line. A clean script pass shows obligations 2 and 6 only.

## Check

The script reports two kinds of finding.

## When to run it

- PLAN runs the check over the briefs before it sets a task Ready.
- Review reads the same texts at the same moment, for the five obligations the script cannot test.
"""

RETAINED = (
    "- Fenced code and inline code.",
    "- Text in straight or curly double quotes.",
    "- Blockquote lines, where compiled clauses sit byte-exact.",
    "- HTML comment lines and anchor lines.",
    "- Ids and hashes, which add nothing to the word count.",
    "English: `leverage`, `utilize`, `various`, `robust`, `synergy`, `seamless`, `holistic`, `cutting-edge`, `best-in-class`, `game-changing`, `delve`, `myriad`, `plethora`, `etc`, `and so on`, `and so forth`, `and more`, `and the like`, `in order to`, `a number of`, `a wide range of`, `a variety of`, `it is worth noting`, `it should be noted`, `needless to say`, `at the end of the day`, `basically`, `essentially`, `really`, `very`, `stuff`.",
    "Spanish: `varios`, `varias`, `diversos`, `diversas`, `robusto`, `sinergia`, `etc`, `etcétera`, `y así sucesivamente`, `y demás`, `con el fin de`, `un gran número de`, `una amplia gama de`, `cabe destacar`, `vale la pena mencionar`, `ni qué decir tiene`, `al final del día`, `básicamente`, `esencialmente`, `realmente`, `muy`, `cosas`, `de vanguardia`.",
    "The length limit applies in every language.",
    "- Texts the owner reads: the STATUS digest, closure receipts, blocker reports and the plan view's summary.",
    "- Specifications: plans, briefs and contract clauses.",
)


def load_recipe():
    path = INSTALL / "scripts/controlled_writing.py"
    source = path.read_text(encoding="utf-8")
    assert "```" not in source, "the script is a Python file, not a Markdown fence"
    tree = ast.parse(source)
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    assert not imported & FORBIDDEN, "the script imports %s" % sorted(imported & FORBIDDEN)
    spec = importlib.util.spec_from_file_location("controlled_writing", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return vars(module)


def guide_text():
    return (INSTALL / "references/guides/controlled-writing.md").read_text(encoding="utf-8")


def testers(body):
    return set(re.findall(r"\b(script|review)\b", body.lower()))


def numbered_items(text):
    """Return (line index, number, body) of every numbered list line."""
    items = []
    for index, line in enumerate(text.splitlines()):
        found = ITEM.match(line)
        if found:
            items.append((index, int(found.group(1)), found.group(2)))
    return items


def list_problems(text):
    problems = []
    items = numbered_items(text)
    numbers = [number for _, number, _ in items]
    if numbers != [1, 2, 3, 4, 5, 6, 7]:
        problems.append("the numbered items are %s, not 1 to 7" % numbers)
    indexes = [index for index, _, _ in items]
    if indexes != list(range(indexes[0], indexes[0] + len(indexes))) if indexes else False:
        problems.append("the numbered items are not one list")
    for _, number, body in items:
        if number not in ANCHOR:
            continue
        if not re.search(ANCHOR[number], body, re.IGNORECASE):
            problems.append("item %d does not state its obligation" % number)
        if testers(body) != {TESTER[number]}:
            problems.append("item %d names the testers %s, not %s" % (number, sorted(testers(body)), TESTER[number]))
    return problems


def outside_list_sentences(text):
    kept = "\n".join(line for line in text.splitlines() if not ITEM.match(line))
    for paragraph in re.split(r"\n\s*\n", kept):
        flat = re.sub(r"\s+", " ", re.sub(r"^[-#]+ ", "", paragraph, flags=re.MULTILINE)).strip()
        for sentence in re.split(r"(?<=[.!?;:])\s+", flat):
            if sentence:
                yield sentence


def assignment_problems(text):
    """Reject a sentence outside the list that gives the script an obligation it cannot test."""
    problems = []
    for sentence in outside_list_sentences(text):
        lowered = sentence.lower()
        if not re.search(r"\bscript\b", lowered) or re.search(r"\breview\b", lowered):
            continue
        if re.search(r"\b(every|each|all)\b[^.]*\b(obligations?|rules?|seven)\b", lowered):
            problems.append("the script is assigned every obligation: %s" % sentence)
        for group in re.findall(r"obligations? ((?:\d+(?:, | and )?)+)", lowered):
            wrong = {int(n) for n in re.findall(r"\d+", group)} - SCRIPT_OBLIGATIONS
            if wrong:
                problems.append("the script is assigned obligations %s: %s" % (sorted(wrong), sentence))
    return problems


def target_problems(text):
    problems = []
    if re.search(r"80 ?%", text):
        problems.append("the percentage target is present")
    for paragraph in re.split(r"\n\s*\n", text):
        flat = re.sub(r"\s+", " ", paragraph)
        if "ASD-STE100" in flat and not (
            re.search(r"\bclosed\b", flat) and re.search(r"(claims? no|does not claim|makes no claim)[^.]*conform", flat)
        ):
            problems.append("ASD-STE100 appears without a closed profile and a no-conformance claim")
    return problems


def review_problems(text):
    problems = []
    sentences = list(outside_list_sentences(text))
    if not any(
        re.search(r"review finding", s, re.IGNORECASE)
        and re.search(r"obligation", s, re.IGNORECASE)
        and re.search(r"number", s, re.IGNORECASE)
        and re.search(r"\bfile\b", s, re.IGNORECASE)
        and re.search(r"\bline\b", s, re.IGNORECASE)
        for s in sentences
    ):
        problems.append("no sentence names the obligation by number and the passage by file and line")
    if not any(re.search(r"clean script pass", s, re.IGNORECASE) and "2" in s and "6" in s for s in sentences):
        problems.append("no sentence says a clean script pass shows obligations 2 and 6 only")
    section = re.search(r"^## When to run it\n(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
    bullets = [row for row in (section.group(1).splitlines() if section else []) if row.startswith("- ")]
    if not any(re.search(r"\breview\b", row, re.IGNORECASE) and re.search(r"\bfive\b", row, re.IGNORECASE) for row in bullets):
        problems.append("no bullet in the run section assigns review")
    return problems


def obligation_problems(text):
    return list_problems(text) + assignment_problems(text) + target_problems(text) + review_problems(text)


def retester(text, number, word):
    out = []
    for line in text.splitlines():
        found = ITEM.match(line)
        if found and int(found.group(1)) == number:
            line = re.sub(r"\b(script|review)\b", word, line, flags=re.IGNORECASE)
        out.append(line)
    return "\n".join(out) + "\n"


def drop_item(text, number):
    kept = [line for line in text.splitlines() if not (ITEM.match(line) and int(ITEM.match(line).group(1)) == number)]
    return "\n".join(kept) + "\n"


def without_items(text, replacement):
    out = []
    placed = False
    for line in text.splitlines():
        if ITEM.match(line):
            if not placed:
                out.append(replacement)
                placed = True
            continue
        out.append(line)
    return "\n".join(out) + "\n"


class WritingObligations(unittest.TestCase):
    def test_w1_the_shipped_guide_states_seven_assigned_obligations(self):
        guide = guide_text()
        self.assertEqual(obligation_problems(guide), [])
        items = numbered_items(guide)
        self.assertEqual([number for _, number, _ in items], [1, 2, 3, 4, 5, 6, 7])
        for _, number, body in items:
            self.assertEqual(testers(body), {TESTER[number]}, body)

    def test_w2_the_percentage_target_is_retired(self):
        self.assertEqual(target_problems(guide_text()), [])

    def test_w3_the_script_finds_none_of_the_review_faults(self):
        findings = load_recipe()["findings"]
        faults = {
            "two ideas": "The report lists the cause and the fix reaches the owner in one pass.\n",
            "passive without actor": "The file was changed after the review was held.\n",
            "two terms for one thing": "The task fails the check. Then the job fails the check again.\n",
            "undefined acronym": "The XYZ guard rejects the change before the plan starts.\n",
            "joined words": "Ruleguardrunbeforeplanreadysetnow.\n",
        }
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as folder:
            for name, text in faults.items():
                path = Path(folder) / (name.replace(" ", "-") + ".md")
                path.write_text(text, encoding="utf-8")
                with self.subTest(fault=name):
                    self.assertEqual(findings(path.read_text(encoding="utf-8"), "en"), [])

    def test_w3b_the_script_still_finds_length_and_vague_words(self):
        findings = load_recipe()["findings"]
        long_text = " ".join(["word"] * 26) + ".\n"
        self.assertEqual([item["kind"] for item in findings(long_text, "en")], ["long-sentence"])
        self.assertEqual([item["kind"] for item in findings("We utilize the tool.\n", "en")], ["vague"])

    def test_w4_a_review_finding_cites_the_obligation_and_the_passage(self):
        self.assertEqual(review_problems(guide_text()), [])

    def test_w5_the_retained_parts_are_present_word_for_word(self):
        guide = guide_text()
        for part in RETAINED:
            with self.subTest(part=part[:40]):
                self.assertIn(part, guide)

    def test_w6_the_predicate_rejects_each_fault(self):
        guide = VALID_GUIDE
        self.assertEqual(obligation_problems(guide), [])
        faults = {
            "a base-style guide": BASE_STYLE_GUIDE,
            "item 5 dropped": drop_item(guide, 5),
            "item 4 assigned to the script": retester(guide, 4, "script"),
            "anchor words without numbered items": without_items(
                guide, "Rules: idea, 25, active, term, acronym, vague, join, review, script.\n"
            ),
            "item 2 with both testers": retester(guide, 2, "script").replace(
                "The script checks it.", "The script checks it. Review checks it.", 1
            ),
            "percentage sentence restored": guide.replace(
                "## Rule\n", "## Rule\n\nWrite about 80% of ASD-STE100, with the no-ai-slop reference.\n", 1
            ),
            "script assigned every obligation": guide.replace(
                "## Check\n", "## Check\n\nThe script checks every obligation.\n", 1
            ),
        }
        for name, text in faults.items():
            with self.subTest(fault=name):
                self.assertNotEqual(text, guide)
                self.assertNotEqual(obligation_problems(text), [], name)

    def test_w7_a_reworded_assignment_stays_valid(self):
        guide = VALID_GUIDE
        self.assertEqual(obligation_problems(guide), [])
        reworded = guide.replace("Review checks it.", "Checked by review.").replace(
            "The script checks it.", "Checked by the script."
        )
        self.assertEqual(guide.count("Review checks it."), 5)
        self.assertEqual(guide.count("The script checks it."), 2)
        self.assertNotEqual(reworded, guide)
        self.assertEqual(obligation_problems(reworded), [])


if __name__ == "__main__":
    unittest.main()
