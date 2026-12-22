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

Revisions live under `docs/roadmap`. Git ignore visibility must match between `docs/plans` and `docs/roadmap`; tracked files are forbidden within a private `docs/roadmap`. Check repository ignore and tracking rules before storing sensitive information; local storage is not a confidentiality guarantee.

Concurrent writers use optimistic revision checks and atomic publication. roadmap.py requires POSIX directory locking via fcntl: CLI consults hold a shared read lock on existing storage during inventory, while publication holds an exclusive lock until verification; these guarantees apply only to cooperative writers and readers, not readers bypassing the CLI, and do not provide adversarial protection. On a conflict, read the latest revision, reconsider the change and any required consent, then retry with its revision number.

Successful operations exit **0**. Caught validation, Git, filesystem, JSON, and revision errors exit **1** with `{"error": "..."}` on stderr. Argument-parser errors, such as missing commands or invalid arguments, exit **2** with argparse’s usage/error text on stderr.
