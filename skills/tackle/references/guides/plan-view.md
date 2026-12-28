# Plan view

The plan view is one local HTML page that shows a workspace: its journey, its process, requirement coverage,
decision log, newest State snapshot and open role runs, whose current activity is unconfirmed. It reads the
board, plan, briefs, decisions, questions, history and `resource-usage.md`.

## Request

A request such as "show the plan view" or "mostrá la vista del plan" asks for it, in any language: its own
request, not a STATUS mode, and STATUS never writes the view.
STATUS runs no script for the view and never checks it: STATUS stays read-only and code-free.

An explicit request creates the view and stands for its workspace. The owner can end that standing
request at any time by saying stop.

At a Coordinated handoff, PLAN offers the view once and names the plan-view script in the offer; only the
owner's yes builds it. That yes is the plan-view request: it is the owner's explicit authorization for the
script, the feature-request grant of [script consent](../../scripts/README.md#consent), and it stands as the
view request above. A yes also writes the curated summaries the page reads, `view/summary.json` (outcomes,
milestones and task lines) and `view/export-summary.json` (for the PDF), each declaring the board states it
describes. A no writes nothing. The host shows the page when it can display a local file.

## Rebuild

Under the standing view request, the coordinator rebuilds an existing view after every write to a page input, in PLAN
and in RUN. Under that request it rebuilds at the end of the step that wrote the input, and after each role start or finish.
The page inputs are `task-board.md`, `plan.md`, `decisions.md`, `questions.md`, `history.md` and `resource-usage.md`.
They also include the workspace `AGENTS.md` and `readiness.md`, every declared brief and `map-delta.json`.
The curated summaries, the map base, the template and the scripts `plan_view.py`, `plan_page.py`, `plan_diagram.py`, `plan_costs.py` and `architecture_map.py` are page inputs too.
The coordinator rebuilds only a view that already exists.

Under the standing view request, the coordinator runs the plan-view script with `--check` at the end of each step
that wrote a page input. That request is the owner's explicit authorization for these checks and rebuilds. Under
that request, the coordinator rebuilds when the check says stale. The standing request covers these checks and rebuilds until the
owner says stop. After stop, nobody runs the check.

The coordinator updates `view/summary.json` and `view/export-summary.json` before a rebuild that follows a
change to task rows or states. It updates their time-bound prose, their declared board states and their as-of times.
It removes prose that it cannot update honestly. A rebuild after a role start or finish needs no summary update. Its export prose follows the reader rule in Shared presentation and PDF.

An open view reloads itself after
a rebuild, keeping what was open and the reading position: the build writes a small stamp script beside
the page, which the page rereads every few seconds, with no server and no process to stop. It reloads
only when opened from its file in a browser; a host view that shows a snapshot cannot update, and the page
says so with a notice. The coordinator never starts a server or background process to show the view; the stamp reload is
the way to keep an open view current. When a rebuild is
refused, the coordinator reports the refusal lines to the owner, and the earlier view keeps its earlier build
time.

## Build

Running the script needs the owner's explicit authorization; an explicit plan-view request grants it for that request ([script consent](../../scripts/README.md#consent)). Prefer an equivalent harness capability. With that authorization, run [`<skill>/scripts/plan_view.py`](../../scripts/plan_view.py) with the [template](../plan-view.template.md), where `<skill>` is the installed skill folder:

```sh
python3 -I -B <skill>/scripts/plan_view.py --template <skill>/references/plan-view.template.md <workspace> <workspace>/plan-view.html
```

The script imports `plan_page.py`, `plan_diagram.py`, `plan_costs.py` and `architecture_map.py` from its own folder; nothing is copied or extracted.

When `.tackle/map/architecture.json` exists, pass `--map .tackle/map/architecture.json` before the
workspace, with `--map-scope all` or, for a [large project](architecture-map.md#large-project), the scope the owner chose
when asked before the first build.
Without that file, pass no `--map`.

On exit 0, build mode writes the view and then its `<stem>.stamp.js` sidecar, so an interrupted write leaves the stamp behind the page. Exit 1 reports a refusal or a stale view. Exit 2 reports an input or output error. A failed write can leave one output in place. The script uses only the standard library and makes no network access. Check mode writes no files.

The page records one sha256 for each input, one overall digest and its own revision. With `--check` and the build's arguments, the
script reads only the page header and compares three facts: the digests with the inputs now, the page revision and the `<stem>.stamp.js` beside it. It writes nothing and prints `view current` with exit 0 only when all three agree. Otherwise it
prints one `view stale:` line with the changed inputs and the stamp reason (missing, malformed, behind the page or naming another page) and exits 1. A page without digests or without a revision is stale. A stamp that cannot be read, or a usage error, exits 2.

## Pre-flight

A Full plan view build or check refuses with `view incomplete: missing curated summary` and names each missing `view/summary.json` or `view/export-summary.json`, exits 1 and writes nothing.

The script refuses to write when the sources disagree, printing one `refused:` line for each problem:

- a board with no task rows, or a duplicate task id;
- a dependency on an unknown task, or a dependency cycle;
- a missing brief;
- a status outside the board's vocabulary;
- with `--map`, a base that cannot be read, or a map delta that the [architecture map](architecture-map.md) script
  rejects.

## Architecture map

With `--map <base>` and `--map-scope all|changed`, the view also draws the [architecture map](architecture-map.md)
once, with a switch between before and after the plan, from `<workspace>/map-delta.json`. A change whose task is not
Complete is shown as pending, never as done, and a component that some tasks changed and others still will reads Partly done. A component shows what it does or what changed, what uses it, what it uses
and its files; a second press, a press outside, the clear button or Escape removes the selection. A list under the map
holds every change and every component in words. The page names the components whose files are gone. A part with no
change of its own leaves the map to its plan. Without `--map`, the page holds no map and its data island says
`"map": null`.

## Focused plans

A Focused plan has a `Gate: Lite` line and no board. The script reads its requirement ids from the
`Purpose / requirements` line of the Lite plan body, or from a criteria table, and its checks from the
`Cases → checks` line. The view lists them, says the plan has no board and draws no graph. When the plan
names no requirement id, the script refuses with the Focused reason; it invents no board.

## The page

- One index on the left stays in place on every page of a plan: the plan, its parts with their progress, the related
  plans and the sections of this page. A path above the page says where the reader is. On a narrow screen a button
  opens the index.
- The process is drawn from the tasks and what they need, with straight lines that go around the boxes. The script
  places the boxes; nobody draws them by hand. A press on a box opens its task or its plan. With more than 14 boxes, the
  drawing opens short and a button shows the whole one.
- One search covers the whole plan from every page: its tasks, the tasks of its parts, every decision and the
  components of the map. A result whose page is not built yet opens its card on the page of the plan, or is left out.
- Whatever a link opens keeps room around its mark, and the next press or Escape removes the mark.
- The page marks tasks associated with an open run, and Technical detail lists every open run: one whose `start` row has no
  `finish` or `observe-incomplete` row; its current activity is unconfirmed.
- The page labels an open run `Open session`, or `Sesión abierta` on a Spanish page, so the badge never reads like
  the In progress state.
- What stays open lists, under Waits on you, the open questions from `questions.md` with their Determines line. It also lists tasks
  that are Waiting on owner or Blocked, each with one reason line, and the owner's Open board obligations with trigger.
  A Verification cell with no path token (a word holding `/`) is the reason itself. A cell with one is never shown: the reason is the first sentence under the first `## Blocked` or `## Waiting` heading of the task's own report, `reports/<task id>-report.md`, read only when the cell names that path and the report opens as a regular file without following any link: neither the `reports` folder nor the report may be a link; that report is a page input too. No other path a cell names is read, and without that report or heading the page shows that no reason is recorded, so a cell whose only slash is prose, such as `owner/coordinator`, has no reason. An Open obligation is the owner's when its Owner cell, after one leading `the`, `el` or `la` and up to the first space, slash or comma, is Owner or Responsable; every other Open obligation is listed apart, under Waiting on the team.
  A question is open unless its state carries 🟢 or ✅. When nothing is open, one line says so. A Focused plan shows its open questions only, and the PDF report keeps its own obligations table.
- The footer shows the build time and the Methodology version of the workspace.
- The page escapes every workspace string; no workspace text runs as script.
- The interface has English and Spanish text. A declared language sets it, as the Language section says.
  With no declaration, the script picks Spanish only on clear Spanish evidence; `lang` says `en` otherwise.
- A light and dark toggle and the embedded Outfit font with a system fallback keep the page local. Motion stops under
  `prefers-reduced-motion`.

## High-level reading

A reader who does not know the project understands the page and its reports without opening anything else. Outside the folded Technical detail part, the page shows no file path, task code, run, session time or duration of its own. Curated text is shown as written, so write it without codes or paths.

**Journey.** The page shows a Journey right after its cover: what each step left, where the work is and what comes after. A step opens to its tasks. Its steps are the rows of the plan's Milestones table, with the tasks that their Requirement owners column names. `milestones` in `view/summary.json` gives a step its words: a title, or an object with `title` and `text`. Without them, a result that names a code or a path reads as the titles of the step's tasks. Its state always comes from the board, never from the summary.

- A task that no milestone names is a step of its own at the end; the unnamed tasks of one child plan are one step with the title of that plan, except with `--initiative`. Without a Milestones table, every task is a step, in dependency order. A milestone that names no task on the board is left out, with one note on stderr. Skipped tasks leave the steps and close the journey, under Not in this version.
- A step is Complete, Now, Waiting on you, Blocked or Later. When no step is under way, waiting on the owner or blocked, the first unfinished step is Now.
- A plan with one step shows its tasks without steps. With more than 12 steps, the page folds the complete ones that come first; opening them shows each one. The reports list every milestone and every open step; past 12 steps they leave out the other steps that no milestone names and say how many.

**Cards.** A task card shows its title, its state, one line, what changed and the accepted limit when recorded, and what it needs and leads to, by title. The line is the curated one or, for a Complete task, the result paragraph of its own report. A paragraph that names an id, a path, a workspace, a run, a numbered session, a date or a duration is not shown. In a part, the needs and results include its handoffs.

**Curated words.** `view/summary.json` gives the page its words; every field is optional and none sets a state. `objective`, `now`, `next` and `you` are sentences. `outcomes` and `limits` list an object with `title` and `text`; `findings` adds `changed`, what the finding changed in the plan. `decisions` lists `text` with an optional `why` and `group`. A task in `tasks` has one line, or an object with `text`, `changed` and `limit`. `map` translates the architecture: `areas` and `relations` give each recorded name its words, and `components` gives an id its `title`, `before` and `after`. A section without words is not shown.

**Waiting on you.** Each open question shows its title and its Determines, `Recommendation:` and `Cost:` lines, when recorded. The owner's open obligations follow. A task waiting or blocked shows its reason. A code of a known task reads as its title. A text that still names a code or a path, and a reason with a date or a duration, reads See Technical detail, which holds every one of these texts as written. The team's obligations stay in Technical detail.

**Cost.** Without a recorded cost, the page and the reports do not mention cost. Costs come from `resource-usage.telemetry.jsonl`, or else from `usage.telemetry.jsonl`, and the runs from `resource-usage.md`. Role and session subtotals are never added together. A record gives one amount per currency, basis and kind: `cost` first, then `cost_<currency>`, then `api_equivalent_cost`. A total appears only when every started run is covered in one scope, currency and basis. Otherwise it is an observed sum.

**Technical detail.** One folded part at the end holds the requirements, the decision archive and the source records, one tab for each: tasks with brief and verification, open sessions, the team's obligations, the newest snapshot and the Mermaid text of the diagrams. A link to anything inside it opens it. Without a script, every tab shows.

**Reports.** Each printed report starts with a recommendation: that of the first open question, else the next curated step, else the first task that can start. The Progress and combined reports give the journey one line per step. The reports of a plan with parts give each part one paragraph. Each report is free of links, and none lists a sibling.

**Paths.** Paths inside the repository become repository-relative. These read `[local]` when outside it: `file://` addresses, paths that start with `~`, Windows drive paths, and paths that start with `Users`, `home`, `private`, `var`, `tmp`, `etc`, `opt`, `usr`, `root`, `Volumes`, `mnt`, `media`, `srv`, `Applications` or the first folder of the repository's own path. Other text that starts with `/`, such as an API route or a command, stays.

**Freshness.** `--check` also follows `resource-usage.md`, the telemetry in use, `plan_costs.py`, the own and parent `initiative.json`, `accepted-inputs.json`, and the own reports of waiting and Complete tasks. A view of a plan with children follows each member's folder, records, telemetry, `initiative.json`, reports, questions, summary and view.

## Shared presentation and PDF

Full and Focused views use the same template and export a self-contained executive presentation of the
plan, its current progress or both. The page retains detailed requirements, task records and the full
decision archive. The complete technical plan, including code and later sections, stays in `plan.md`.

Choose a scope in the PDF controls and select Export PDF; in the browser's native print dialog, choose
Save as PDF. The view needs no network, external assets or additional runtime dependency. Each document names the
plan, its scope and build time and includes context for a reader unfamiliar with it.

- Plan presents the purpose, expected benefits, scope, work stages and key current choices.
- Progress includes context, board-derived completion and state counts, achievements, remaining work and
  next steps. A Focused plan uses its recorded State and a validation-presence cue without inventing a
  task board, measured result or completion percentage.
- Both combines the plan and progress in one presentation with one shared context and header.

For a Full plan, `view/export-summary.json` supplies typed reader-facing narrative; for a Focused plan, it is optional. Status aggregates always come
from the current board. Without curation, a Focused report uses a concise source-derived context and truthful
fallback. For a Full plan, a curated summary records the board it describes: `as_of` and `board_states` in `view/summary.json`, and
`authority.as_of` and `authority.canonical_states` in `view/export-summary.json`. When the current task states
differ, its status prose (now, next, you; achievements, open work, dependency, next steps, evidence) is set
aside with a visible note, and the canonical records speak alone until the summary is updated. The Progress and Both reports of the PDF carry the same note. The build and its check also name, on stderr, each task whose state differs from the states a summary declares. The build warns about
a summary that declares no board, since its prose cannot be checked. The report is independent of the screen theme and of what is open. The export is read by people who do not know the plan, so its prose names no task, decision, question or requirement ids, file paths, backticks or workspace names. The build warns on stderr for each field that contains one and never fails. It also warns, without failing, for each key of either summary that the script does not read, and for each status-prose claim of the form "<count> tasks are <state>", or "<cuenta> tareas están <estado>" in Spanish, whose count differs from the board's; a qualified, scoped or conditional sentence in that form is compared with the whole board, and prose in any other form is not checked.

The light A4 report uses readable sections and wrapping text. The page restores its title, temporary
print attributes and focus after printing, cancellation or a print exception. Ordinary browser print uses
Both; native dialog, pagination and PDF destination behavior depend on the owner's browser.

## Publishing

The view stays local. Tackle never publishes, uploads or sends it.

## Auxiliary pages

When a plan view exists, an authorized auxiliary page for the plan, such as a proposals, comparison or review page, uses the plan view's visual base by default without a question about style, built with the plan-view script's page mode.

The script writes the page from the plan view's marked base in the template, with the command below. The fragment is the page's HTML body, written for the page, with no `<html>`, `<head>` or interface stylesheet. The page takes the language the Language section sets, its title (or the fragment's first heading), the plan view's top bar and theme toggle, its typography, colors, spacing and both themes, and it shares the theme choice the plan view stores.

Give the page's heading the plan view's section markup: a `<header class="sec-head">` holding an optional `<p class="kicker">`, an `<h2>` and a `<p class="sec-lede">`, as the plan view's sections do. The base styles these classes, so the heading reads like the view's section headings. The page's `<title>` comes from the fragment's first `<h1>` if it has one, and otherwise from the plan title.

```sh
python3 -I -B <skill>/scripts/plan_view.py --template <skill>/references/plan-view.template.md --page <fragment.html> <workspace> <output.html>
```

Add `--check` before the paths to compare the page with the workspace and the fragment without writing anything; the output is `view current` or `view stale: <inputs>`; a page has no stamp, so the check compares digests only. The page mode needs a built `plan-view.html` in the workspace and refuses, with exit 2, an output path that is the plan view itself. A page records its template, its script and its fragment, so a later change to the plan's title or language does not mark the page stale; rebuild the page on request.

Product samples, such as game palettes, sprites, screenshots and design alternatives, go inside an element with the class `tk-sample`. The base never selects that class, so a sample keeps its own appearance in both themes. Inherited text color and font still reach a sample that declares none, so sample content declares its own colors and fonts.

Without script authorization the agent writes the page itself: it copies the CSS between the `tackle-base` markers (every range, in order) verbatim from the installed template, and copies the theme script between the `tackle-base-theme` markers verbatim inside `(function () { 'use strict'; … })();`, as the script does. The brand and toggle markup come from the template's top bar in its html block, not from memory. It records the template's sha256 in a `tackle-base-digest` meta. The narrow top bar shows the brand and the toggle only; the plan view's stacked bar and its section index are not part of the base. Printing an auxiliary page is not covered.

An existing auxiliary page moves to the base only when the owner asks for it. An explicit owner preference for a page's style overrides the default and is recorded with the page. The script consent rules are unchanged: the owner's explicit request that names the page is the feature request that grants the script for that page, while a page the agent proposes and the owner merely accepts is not.

## Diagram export

Technical detail offers the Mermaid text of each diagram, the process and the architecture before and after, to copy or download; the page never renders Mermaid and loads nothing. Download saves `tasks.mmd`, `architecture-today.mmd` or `architecture-after.mmd`. A Focused plan has no task graph and so draws no Mermaid text for one.

## Sibling workspaces

A dependency on a sibling workspace's task is drawn as a box of another plan with the sibling's name and that task's state. When the sibling has a `plan-view.html`, the box and the needs of the task's card link to that task in the sibling's view (`../<name>/plan-view.html#task-<id>`); otherwise they stay plain.

A part's page has the index of its plan: the plan first, then every part in the order of `initiative.json`, with this page marked, and a way to the previous and the next part at the end; a part without a view is named there, with its reason. Declared siblings follow under Related plans, in declaration order. A joint view lists its members as parts. Each entry shows its plan title, relation and progress. It links to that plan's `plan-view.html` when the file exists; otherwise the entry is plain, with no link, and says why. The related boards and the presence of each view are page inputs. A plan with no parts or siblings lists only itself. The page says plan and part, never parent and child.

`initiative.json` is enough to navigate. A parent's file has `children` (folder to feature) and `contracts` (a list of `from`, `to` and `receipt`, with ends written `<member>:T-NN`); a child's file has `parent` and `feature`. A plan with children is always shown with them, without `--initiative`: one box for each part in the process, with its state and progress and a link to its view. A child finds its one parent through `parent`, a folder beside its own. An invalid own file refuses the build; an invalid file of another folder is ignored with one note on stderr. What was open and the position are kept for each page while the browser session lasts; a link to a task wins over them.

Each task is detailed in one plan. A plan with parts draws its own tasks and one box for each part; its progress, journey, questions and reports cover every part. When one box per part would make a cycle, the process draws every member's tasks instead. A part shows its own tasks and what it receives and delivers, with the state of each, read from the plan's `contracts` and its own `accepted-inputs.json`. With one task, it draws no process.

A plan declares its sibling workspaces in `AGENTS.md`, under `## Sibling workspaces`, in a table whose header row is `| Sibling | Path | Relation |`. A sibling's path is `docs/plans/<name>`; only declared siblings resolve. A dependency on a sibling's task is written `T-<digits> [<slug>]` in a Depends on cell. The view refuses these cases, in board order:

- `task <id> depends on <ref> [<slug>], but no sibling named <slug> is declared`
- `task <id> depends on <ref> [<slug>], which is not on the sibling's board`
- `sibling <slug> has no tackle-workspace/5 task-board.md at docs/plans/<name>`, printed once for each sibling

A sibling's files are read only. A Brief cell may name a sibling's brief as `../<name>/tasks/<file>`; a path that leaves the sibling's `tasks/` folder keeps the refusal `brief <path> for task <id> is outside the workspace`.

## Initiative view

- `--initiative` writes one page over the workspace, its declared siblings and its `initiative.json` children, one hop; `--template` stays required, `--map` and `--map-scope` use the root's map, and `--initiative` takes no `--page`.
- The root's curated summaries may name a task as `T-NN`, `<root>:T-NN` or `<member>:T-NN`. A bare number that members repeat means the root's task.
- Members are read only; a sibling's own declaration that names a workspace outside the initiative prints `outside the initiative: <slug>` once on stderr and is not followed.
- A task or obligation keeps its own id when it is unique across members, and reads `<key>:<id>` when repeated. The root's key is its folder name, and a sibling's key is the slug the root declares for it.
- Each contract is a dependency from `from` to `to`. An end that names no task on a readable board refuses the build with `refused: contract <from> -> <to> names an unknown task`, even when the other member has no board.
- With `--initiative`, a member with no `tackle-workspace/5` board is refused once, the root included, as `refused: sibling <key> has no tackle-workspace/5 task-board.md at docs/plans/<folder>`. Without `--initiative`, a member other than the root with no folder, no such board or a Focused plan is a box with a note, stderr names it, and the delivery reads partial progress. A contract with such a member is not refused: the page, and the page of a part that is one of its ends, says under its heading both ends and why; the page draws no box for a task of that member and no arrow toward it, and a task that receives from it still waits, with the arrow from the member's box when the process shows one box per part and the task row does not name that wait itself. A cycle across members is refused as `cycle across workspaces: <a> -> ... -> <a>`.
- `--initiative --check` prints `view current` or `view stale: <keys>` with the single-page exit codes; its keys cover each member's folder, `task-board.md`, `plan.md`, `AGENTS.md`, `resource-usage.md`, `questions.md`, telemetry, `initiative.json`, reports, briefs and view presence, the boards outside the initiative, the parent's `initiative.json`, and the stamp `<output stem>.stamp.js` beside the page.
- An initiative-view request is its own owner request and the owner's authorization for the script for that request; it does not add or remove scope relative to the single-workspace request.
- A deep link `#task-<key>:T-NN` opens its task, also when the page shows the short id; a bare `#task-T-NN` that members repeat opens the root's task. Observed limit: a root folder named like a declared sibling slug produces duplicate keys.

## Language

For a Full plan, the workspace `AGENTS.md` sets the page language; a Focused plan ignores both lines and keeps the inference.
A `View language:` line sets the page. Without it, the `Plan language:` line sets it.
With neither line, the script infers the language from the plan text, as it did before.
A line starts at column 0, and a code is a primary subtag plus optional region groups, such as `es` or `es-AR`.
The page text exists in English and Spanish. Any other primary subtag builds an English page with a visible note naming the code.
A repeated key or a value that is no code stops the build, `--page` and `--initiative` with exit 2 and `language declaration: <reason>` on stderr.
That stop writes no page and no stamp, and it leaves an existing page and stamp unchanged.
`--check` reads no declaration. A changed declaration marks the full view stale through `AGENTS.md`, and a rebuild applies it.
A page needs a rebuild to apply it. `--initiative` follows the root workspace's lines and ignores a sibling's.
