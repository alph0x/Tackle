# Local roadmap CLI

Run [roadmap.py](../../scripts/roadmap.py) from the Git repository root. Set `skill` to the skill installation directory. Running or importing the script requires explicit consent. It maintains immutable local revisions; it does not generate a PLAN automatically or claim delivery. PLAN never creates a roadmap or imports seeds.

## Units and decisions

All plain `*_units` values are integer tenths of a point: **5 points = 50 units**. Scaled units are hundredths of a point. An estimate is `null` (unknown), `{"units": 50}`, or `{"tasks": [{"work": 1, "verification": 2, "review": 2}]}`. Each task component is an integer from 1 to 3 points; the example totals 5 points.

Ordinary work has a 90% capacity limit; blockers count toward total capacity but not the ordinary limit. If an affected version has ordinary excess, total excess, or unknown estimates, the mutation requires a fresh, nonempty `decision`. Decide whether to move work, change capacity, or explicitly accept excess or uncertainty; see [Consent](../../scripts/README.md#consent). A decision on an earlier revision is not consent for a later request.

The implementation emits `reserve_scaled_units`. For example, a capacity of 50 units is 5 points, and the reserve is 50 scaled units, or 0.5 points.

## Example workflow

With explicit consent to run the script, run these commands from the project root with `skill` pointing to the installation. Each mutation reads one JSON object from stdin. The commands are sequential: each uses the revision produced by the preceding mutation.

```sh
printf '%s\n' '{"expected_revision":0,"reason":"Start planning","id":"roadmap"}' | python3 -I "$skill/scripts/roadmap.py" create
printf '%s\n' '{"expected_revision":1,"reason":"Set capacity","version":"1.0.0","kind":"major","capacity_units":50}' | python3 -I "$skill/scripts/roadmap.py" version
printf '%s\n' '{"expected_revision":2,"reason":"Schedule work","decision":"Accept the 0.5-point ordinary excess","id":"item-a","title":"Example work","kind":"feature","estimate":{"units":50},"target":"1.0.0"}' | python3 -I "$skill/scripts/roadmap.py" add
python3 -I "$skill/scripts/roadmap.py" show
python3 -I "$skill/scripts/roadmap.py" show --revision 2
python3 -I "$skill/scripts/roadmap.py" compare 2 3
```

The 5-point item exceeds the 4.5-point ordinary limit by 0.5 points, although total known work equals capacity. The explicit decision permits that mutation; it is not a delivery guarantee.

## Commands

With explicit consent to run the script, use `python3 -I "$skill/scripts/roadmap.py" --help` or `python3 -I "$skill/scripts/roadmap.py" COMMAND --help` for command help.

| Command | JSON fields beyond common fields | Effect |
|---|---|---|
| `create` | `id?` | Create revision 1; generates an ID if omitted. |
| `version` | `version`, `kind?`, `capacity_units?`, `date?` | Add or update a version. New versions require `kind`: `patch`, `minor`, or `major`. Default capacities are 150, 600, and 1200 units respectively. Date is `YYYY-MM-DD` or `null`. |
| `add` | `id`, `title`, `kind`, `source?`, `dependencies?`, `estimate?`, `target?`, `blocker?` | Add an item; kind is `feature`, `fix`, or `obligation`. |
| `move`, `schedule` | `id`, `target` | Set the target version, or `null` to unschedule. |
| `retire` | `id` | Retire an active item and clear its target. |
| `dependencies` | `id`, `dependencies` | Replace the list of item IDs. |
| `estimate` | `id`, `estimate` | Replace or clear the estimate. |
| `link` | `plan_id`, `version`, `revision`, `linked` | Add or remove a link using a Boolean `linked`. The version must exist in the referenced revision when adding a link. |

Common mutation fields are required `expected_revision` and nonempty `reason`, plus optional `decision`. `expected_revision` is `0` for creation and otherwise the current revision. Version strings use `MAJOR.MINOR.PATCH`. IDs start with an alphanumeric character and contain at most 128 letters, digits, dots, underscores, or hyphens. Dependencies must exist, be unique, and form an acyclic graph; active items cannot depend on retired items.

Promotion is explicit: use `add` with a `source` object identifying the originating ID and revision. No source is discovered or promoted automatically. For example, after revision 3, with explicit consent to run the script:

```sh
printf '%s\n' '{"expected_revision":3,"reason":"Promote selected work","id":"item-b","title":"Follow-up work","kind":"obligation","source":{"id":"origin-a","revision":1},"estimate":{"units":50}}' | python3 -I "$skill/scripts/roadmap.py" add
```

This adds an unscheduled 5-point item; `source` records provenance, not a delivery claim.

## Results, privacy, and failures

Results are JSON on stdout. A snapshot includes `schema`, `id`, `revision`, `previous_revision`, `date`, `reason`, `decision`, `versions`, `items`, `plan_links`, and derived `load`. `show` returns `null` when no roadmap exists; `compare` returns `before` and `after` snapshots.

For each version, `load.versions` reports `capacity_units`, `ordinary_units`, `blocker_units`, `total_known_units`, `reserve_scaled_units`, `ordinary_limit_scaled_units`, `ordinary_excess_scaled_units`, `total_excess_units`, `scaled_unit_divisor`, `incomplete_items`, and `delivery_date_missing`. Divide scaled values by `scaled_unit_divisor` to obtain plain units, then by 10 for points. `load` also includes dependency `warnings` and `unscheduled_items`.

Revisions live under `docs/roadmap`. Git ignore visibility of the roadmap is its own: it can be public while the plans are private, or the other way round. Before creating one, ask the owner which they want. All roadmap files must agree, and a private roadmap must hold no tracked file. Check repository ignore and tracking rules before storing sensitive information; local storage is not a confidentiality guarantee.

Concurrent writers use optimistic revision checks and atomic publication. roadmap.py requires POSIX directory locking via fcntl: CLI consults hold a shared read lock on existing storage during inventory, while publication holds an exclusive lock until verification; these guarantees apply only to cooperative writers and readers, not readers bypassing the CLI, and do not provide adversarial protection. On a conflict, read the latest revision, reconsider the change and any required consent, then retry with its revision number.

Successful operations exit **0**. Caught validation, Git, filesystem, JSON, and revision errors exit **1** with `{"error": "..."}` on stderr. Argument-parser errors, such as missing commands or invalid arguments, exit **2** with argparse’s usage/error text on stderr.

## Roadmap view

The roadmap view is a local page built from the roadmap, linked plans and `docs/roadmap-view/view.json`. Create it only when the owner asks.

An archived plan keeps its link and its progress. Archiving or restoring a linked plan makes the page stale, so build it again. An archived page links back to the roadmap from its new folder without a new build; a page generated by an earlier skill version keeps a link that does not work there.

If `view.json` has no `language`, ask the owner which one to use: `en` or `es`. Never infer it.

The agent writes the texts in that language from recorded facts. The owner corrects them. All fields below are required unless marked optional.

- `project`: `name`; `what` the project does; `audience`, a complete sentence about who it serves.
- `versions.<version>`: `name`, `goal`, `next` decision, and `risks`, each with `title` and `detail`.
- Optional `scenario`: `low_units`, `high_units`, `method` and `coverage`. Ten units make one point.
- `items.<id>`: `outcome`, `remaining` work, `evidence` and `plan`. Optional `duplicates` names another item. Optional `title` replaces the roadmap title, for example when that title uses another language.
- `plan`: `null`, or `plan_id` and `member`. Use a `null` member for a plan without members. A plan with parts takes one part, or `plan_id` again for the main plan, whose progress adds its tasks and those of every part.
- `decisions`: `title`, `impact` and `versions`. The version list may be empty.
- `inventory`: `collection` (`obligation` or `correction`), `title`, `reason` and `entries`.
- `horizon`: `null`, or `title`, `lead`, `question` and `turns`. Each turn has `title`, `text` and `items`.

Include every roadmap version and every item that is not retired. This minimal example fits a roadmap with version `1.0.0` and item `F-0001`.

```json
{"schema": "tackle-roadmap-view/1", "language": "en",
 "project": {"name": "Atlas", "what": "Records observations.", "audience": "It serves volunteers."},
 "versions": {"1.0.0": {"name": "First cut", "goal": "Volunteers can record.", "risks": [], "next": "Review scope."}},
 "items": {"F-0001": {"outcome": "A record is saved.", "remaining": "Build the form.", "evidence": [], "plan": null}},
 "decisions": [], "inventory": [], "horizon": null}
```

When adopted work finishes, add an entry to the item's `evidence`. Record `kind` (`tag`, `commit` or `merge_request`), `ref` and the full `commit` SHA.

Also record `version`, `repository`, `source` and `checked_at`. `repository` is the exact `origin` URL, or `local` without one.

A checked commit or tag shows that work is integrated, not that anyone received it. Only the owner can declare publication.

Set `published: true` only on a tag, after that declaration. Merge requests are recorded but never verified, because the script uses no network.

Run these from the repository root:

- `python3 <skill>/scripts/roadmap_view.py` generates `docs/roadmap-view/index.html`.
- `python3 <skill>/scripts/roadmap_view.py --check` compares inputs without writing.
- `python3 <skill>/scripts/roadmap_view.py --compare A B` generates the view with changes between two revisions.

Exit 0 means written or current. Exit 1 means stale or rejected. Exit 2 means an input or operation error.

Item states are `delivered`, `integrated`, `in_progress`, `planned`, `scheduled`, `proposed`, `unknown` and `retired`. A version can also be `empty`.

`delivered` needs a verified, published tag. `integrated` needs verified evidence. A version is committed only when the roadmap links a plan to it.

The horizon describes a possible future, never a commitment. It may cite only `planned`, `scheduled` or `proposed` items.

Cited items cannot be cancelled or duplicates. The horizon is hidden when no turn cites an item.

The view needs the same Git visibility as `docs/roadmap`. A public page can show progress of private plans: the script names them on stderr, so tell the owner before the page is shared. Check `.gitignore` and tracked files before generating it. Local storage does not guarantee confidentiality.

When `--check` reports a stale view, review the texts against the changed sources. Then generate it again. Pass `--compare` again if the comparison is still wanted.
