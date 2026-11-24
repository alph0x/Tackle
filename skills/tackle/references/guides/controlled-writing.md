# Controlled writing

Owner texts and specifications use a controlled language: short sentences, plain words and one idea per sentence make them easy to read and check.

## Scope

Two kinds of text follow this guide.

- Texts the owner reads: the STATUS digest, closure receipts, blocker reports and the plan view's summary.
- Specifications: plans, briefs and contract clauses.

Other text, such as chat replies and code comments, keeps the general guidance in [communication](communication.md).

## Rule

This profile is closed and claims no full conformance to ASD-STE100. It copies no text from that standard, nor from the editorial reference that the communication guide cites. The sections Scope, Exempt text and Languages already set the surfaces, the exemptions and the languages.

Seven obligations apply to every text of the two surfaces. Each one names its tester.

1. Use one idea per sentence. Review checks it.
2. Keep sentences short, at most 25 words. The script checks it.
3. Use the active voice and name the actor, or give a clear imperative. Review checks it.
4. Use concrete terms, and use one term for one thing. Review checks it.
5. Define a domain acronym at its first use. Review checks it.
6. Do not use a word from the vague-word lists below. The script checks it.
7. Do not join words, and do not invent abbreviations to evade the limit. Review checks it.

A review finding names the obligation by its number and cites the passage by file and line. A clean script pass shows obligations 2 and 6 only.

## Check

The [script](../../scripts/controlled_writing.py) reports two kinds of finding, each one with its line.

- `long-sentence`: a sentence over the limit of 25 words.
- `vague`: a word or filler phrase from the lists below.

A sentence ends at a period, an exclamation mark, a question mark, a colon or a semicolon. This holds also before a closing quote, parenthesis or emphasis mark. A list item or a heading starts a new sentence. A wrapped sentence is reported at the line where it starts.

Importing or running the script needs the owner's explicit authorization ([script consent](../../scripts/README.md#consent)); prefer an equivalent harness check, and without either, check the text against the rules by reading it. With that authorization, put `<skill>/scripts/` first on `sys.path`, import `controlled_writing` (it has no command line) and call `findings(text, language)`. Pass the language code of the text, such as `en` or `es`.

## Vague words

Vague words and filler phrases hide the fact; state the fact instead. The match ignores letter case.

English: `leverage`, `utilize`, `various`, `robust`, `synergy`, `seamless`, `holistic`, `cutting-edge`, `best-in-class`, `game-changing`, `delve`, `myriad`, `plethora`, `etc`, `and so on`, `and so forth`, `and more`, `and the like`, `in order to`, `a number of`, `a wide range of`, `a variety of`, `it is worth noting`, `it should be noted`, `needless to say`, `at the end of the day`, `basically`, `essentially`, `really`, `very`, `stuff`.

Spanish: `varios`, `varias`, `diversos`, `diversas`, `robusto`, `sinergia`, `etc`, `etcétera`, `y así sucesivamente`, `y demás`, `con el fin de`, `un gran número de`, `una amplia gama de`, `cabe destacar`, `vale la pena mencionar`, `ni qué decir tiene`, `al final del día`, `básicamente`, `esencialmente`, `realmente`, `muy`, `cosas`, `de vanguardia`.

The script holds the exact patterns. Add a word to the script and to this list together.

## Exempt text

The check skips these parts.

- Fenced code and inline code.
- Text in straight or curly double quotes.
- Blockquote lines, where compiled clauses sit byte-exact.
- HTML comment lines and anchor lines.
- Ids and hashes, which add nothing to the word count.

Table rows skip the length check only. Their words still go through the vague-word check.

A lone double quote hides nothing. Text after it stays checked.

## Languages

The length limit applies in every language. The vague-word lists cover English and Spanish. A text in any other language gets the length check only.

## When to run it

- PLAN runs the check over `plan.md`, the briefs and `design-contract.md` before it sets a task Ready. See Step 6.75 in [decompose-and-lint](decompose-and-lint.md).
- RUN runs the check over a closure receipt or a blocker report before it writes the text. See [run](run.md).
- Review reads the same texts at the same moment, for the five obligations the script cannot test.
- A finding blocks readiness until the text is fixed or the owner accepts it.

The check is not a lint row. Closed workspaces and historical records stay as they are.
