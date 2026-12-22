"""Maintain immutable local roadmap revisions.

Run from the Git repository root. ``show [--revision N]`` and ``compare A B``
read without writing. Mutations read one JSON object from stdin and require
``expected_revision`` and ``reason``; ``decision`` is fresh consent for that
request. Results are JSON on stdout; errors are JSON on stderr, except
argparse errors, which use argparse's standard stderr output.

All estimates and capacities use integer tenths of a point (``*_units``).
A task's work, verification, and review are integer points from 1 through 3.
Commands and mutation fields are described by ``--help``.
"""

import argparse
import copy
import datetime
import fcntl
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import uuid
from contextlib import contextmanager
from graphlib import CycleError, TopologicalSorter
from pathlib import Path

ROOT = Path("docs/roadmap")
PLANS = Path("docs/plans")
SCHEMA = "tackle-roadmap/1"
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}\Z")
SEMVER = re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\Z")
REV = re.compile(r"([1-9][0-9]*)\.json\Z")
TEMP = re.compile(r"\.roadmap-[A-Za-z0-9_-]+\Z")


class Error(Exception):
    pass


def fail(message):
    raise Error(message)


def obj(value, allowed, required=()):
    if not isinstance(value, dict) or set(value) - set(allowed) or set(required) - set(value):
        fail("invalid object fields")
    return value


def string(value, name):
    if not isinstance(value, str) or not value.strip():
        fail(name + " must be a nonempty string")
    return value


def ident(value):
    if not isinstance(value, str) or not ID.fullmatch(value):
        fail("invalid identifier")
    return value


def ver(value):
    if not isinstance(value, str) or not SEMVER.fullmatch(value):
        fail("invalid semantic version")
    return value


def uint(value, name, minimum=0):
    if type(value) is not int or value < minimum:
        fail(f"{name} must be an integer >= {minimum}")
    return value


def date(value):
    if value is None:
        return None
    string(value, "date")
    try:
        if datetime.date.fromisoformat(value).isoformat() == value:
            return value
    except ValueError:
        pass
    fail("date must be YYYY-MM-DD")


def decode(stream):
    def pairs(entries):
        result = {}
        for key, value in entries:
            if key in result:
                fail("duplicate JSON key: " + key)
            result[key] = value
        return result

    return json.load(stream, object_pairs_hook=pairs,
                     parse_constant=lambda value: fail("invalid JSON constant"))


def no_links(path):
    current = Path(".")
    for part in path.parts:
        if part in ("", ".", ".."):
            fail("invalid path")
        current /= part
        try:
            if stat.S_ISLNK(current.lstat().st_mode):
                fail("symbolic link in path: " + str(current))
        except FileNotFoundError:
            pass


def git(args, data=None, accepted=(0,)):
    result = subprocess.run(["git", *args], input=data, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, check=False)
    if result.returncode not in accepted:
        fail("git " + args[0] + " failed: " + result.stderr.decode(errors="replace").strip())
    return result.stdout


def ignored(paths):
    data = b"".join(os.fsencode(str(p)) + b"\0" for p in paths)
    output = git(["check-ignore", "--no-index", "-z", "--stdin"], data, (0, 1))
    return {os.fsdecode(p) for p in output.split(b"\0") if p}


def tracked(paths):
    output = git(["--literal-pathspecs", "ls-files", "-z", "--",
                  *(str(path) for path in paths)])
    return bool(output)


def visibility(paths):
    plans = []
    no_links(PLANS)
    if PLANS.exists():
        if not PLANS.is_dir():
            fail("plans storage is not a directory")
        for entry in PLANS.iterdir():
            if entry.name.startswith(".") or entry.name in ("heldout", "variants"):
                continue
            if entry.name in ("plan.md", "task-board.md"):
                no_links(entry)
                if not stat.S_ISREG(entry.lstat().st_mode):
                    fail("invalid plan file: " + str(entry))
                plans.append(entry)
            elif entry.is_symlink():
                fail("symbolic link in plan directory: " + str(entry))
            elif entry.is_dir():
                for name in ("plan.md", "task-board.md"):
                    plan = entry / name
                    no_links(plan)
                    if plan.exists():
                        if not stat.S_ISREG(plan.lstat().st_mode):
                            fail("invalid plan file: " + str(plan))
                        plans.append(plan)

    markers = plans or [
        directory / name
        for directory in (PLANS, PLANS / "__roadmap_visibility_probe__")
        for name in ("plan.md", "task-board.md")
    ]
    hidden = ignored([str(p) for p in [*markers, *paths]])
    private = any(str(marker) in hidden for marker in markers)
    if plans and any((str(plan) in hidden) != private for plan in plans):
        fail("plans have inconsistent Git visibility")
    if private and tracked([ROOT, *plans]):
        fail("private plans and roadmap must not contain tracked files")
    for path in [*plans, *paths]:
        no_links(Path(path))
        if (str(path) in hidden) != private:
            fail("path has mismatched Git visibility: " + str(path))


def repository():
    top = os.fsdecode(git(["rev-parse", "--show-toplevel"])).strip()
    if Path(top).resolve() != Path.cwd().resolve():
        fail("run from the repository root")
    no_links(PLANS)
    no_links(ROOT)


@contextmanager
def locked_directory(mode):
    fd = os.open(ROOT, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, mode)
        yield fd
    finally:
        os.close(fd)


def names():
    no_links(ROOT)
    paths = []
    remnants = []
    if ROOT.exists():
        if not ROOT.is_dir():
            fail("roadmap storage is not a directory")
        with locked_directory(fcntl.LOCK_SH):
            for path in ROOT.iterdir():
                if TEMP.fullmatch(path.name):
                    remnants.append(path)
                    continue
                no_links(path)
                match = REV.fullmatch(path.name)
                if not match or not stat.S_ISREG(path.lstat().st_mode):
                    fail("invalid roadmap storage entry: " + str(path))
                paths.append(path)
    paths.sort(key=lambda p: int(p.stem))
    for number, path in enumerate(paths, 1):
        if int(path.stem) != number:
            fail("revision gap")
    visibility(paths + remnants)
    return paths


def estimate(value):
    if value is None:
        return None
    obj(value, {"units", "tasks"})
    if len(value) != 1:
        fail("estimate requires exactly one of units or tasks")
    if "units" in value:
        uint(value["units"], "estimate units")
    else:
        tasks = value["tasks"]
        if not isinstance(tasks, list) or not tasks:
            fail("tasks must be a nonempty list")
        for task in tasks:
            obj(task, {"work", "verification", "review"},
                {"work", "verification", "review"})
            for key in task:
                if uint(task[key], key, 1) > 3:
                    fail(key + " must be between 1 and 3")
    return value


def amount(value):
    if value is None:
        return None
    if "units" in value:
        return value["units"]
    return 10 * sum(sum(task.values()) for task in value["tasks"])


def dependencies(value):
    if not isinstance(value, list):
        fail("dependencies must be a list")
    for dep in value:
        ident(dep)
    if len(set(value)) != len(value):
        fail("duplicate dependency")
    return value


def validate(snapshot, revision):
    obj(snapshot, {"schema", "id", "revision", "previous_revision", "date",
                   "reason", "decision", "versions", "items", "plan_links"},
        {"schema", "id", "revision", "previous_revision", "date",
         "reason", "decision", "versions", "items", "plan_links"})
    if snapshot["schema"] != SCHEMA:
        fail("invalid schema")
    ident(snapshot["id"])
    if type(snapshot["revision"]) is not int or snapshot["revision"] != revision:
        fail("invalid revision")
    previous = snapshot["previous_revision"]
    if previous != (revision - 1 or None) or (previous is not None and type(previous) is not int):
        fail("invalid previous revision")
    string(snapshot["date"], "snapshot date")
    try:
        datetime.datetime.fromisoformat(snapshot["date"])
    except ValueError:
        fail("invalid snapshot date")
    string(snapshot["reason"], "reason")
    if snapshot["decision"] is not None:
        string(snapshot["decision"], "decision")
    versions, items, links = snapshot["versions"], snapshot["items"], snapshot["plan_links"]
    if not isinstance(versions, dict) or not isinstance(items, dict) or not isinstance(links, list):
        fail("invalid snapshot collections")
    for name, release in versions.items():
        ver(name)
        obj(release, {"kind", "capacity_units", "date"}, {"kind", "capacity_units", "date"})
        if release["kind"] not in ("patch", "minor", "major"):
            fail("invalid version kind")
        uint(release["capacity_units"], "capacity")
        date(release["date"])
    for item_id, item in items.items():
        ident(item_id)
        obj(item, {"title", "kind", "source", "dependencies", "estimate",
                   "target", "blocker", "retired"},
            {"title", "kind", "source", "dependencies", "estimate",
             "target", "blocker", "retired"})
        string(item["title"], "title")
        if item["kind"] not in ("feature", "fix", "obligation"):
            fail("invalid item kind")
        if item["source"] is not None:
            obj(item["source"], {"id", "revision"}, {"id", "revision"})
            ident(item["source"]["id"])
            uint(item["source"]["revision"], "source revision", 1)
        dependencies(item["dependencies"])
        estimate(item["estimate"])
        if type(item["blocker"]) is not bool or type(item["retired"]) is not bool:
            fail("invalid item flags")
        if item["target"] is not None:
            ver(item["target"])
            if item["target"] not in versions or item["retired"]:
                fail("invalid item target")
    graph = {}
    for item_id, item in items.items():
        for dep in item["dependencies"]:
            if dep not in items:
                fail("unknown dependency: " + dep)
            if not item["retired"] and items[dep]["retired"]:
                fail("active item depends on retired item: " + dep)
        if not item["retired"]:
            graph[item_id] = item["dependencies"]
    try:
        TopologicalSorter(graph).prepare()
    except CycleError:
        fail("dependency cycle")
    seen = set()
    for link in links:
        obj(link, {"plan_id", "version", "revision"}, {"plan_id", "version", "revision"})
        ident(link["plan_id"])
        if ver(link["version"]) not in versions:
            fail("link references unknown version")
        uint(link["revision"], "link revision", 1)
        if link["revision"] > revision:
            fail("link references a future revision")
        key = (link["plan_id"], link["version"], link["revision"])
        if key in seen:
            fail("duplicate plan link")
        seen.add(key)


def load(paths, revision):
    if type(revision) is not int or revision < 1 or revision > len(paths):
        fail("revision not found")
    path = paths[revision - 1]
    no_links(path)
    with path.open(encoding="utf-8") as stream:
        snapshot = decode(stream)
    validate(snapshot, revision)
    if revision > 1 and snapshot["id"] != load(paths, 1)["id"]:
        fail("roadmap revision has mismatched snapshot id")
    return snapshot


def derived(snapshot):
    loads, warnings = {}, []
    items = snapshot["items"]
    versions = snapshot["versions"]
    aggregates = {name: [0, 0, []] for name in versions}
    version_order = {name: tuple(map(int, name.split("."))) for name in versions}
    unscheduled = []

    for item_id, item in items.items():
        if item["retired"]:
            continue
        target = item["target"]
        if target is None:
            unscheduled.append(item_id)
            continue
        aggregate = aggregates[target]
        value = amount(item["estimate"])
        if value is None:
            aggregate[2].append(item_id)
        elif item["blocker"]:
            aggregate[1] += value
        else:
            aggregate[0] += value
        for dep in item["dependencies"]:
            dep_target = items[dep]["target"]
            if dep_target is None or version_order[dep_target] > version_order[target]:
                warnings.append({"item": item_id, "dependency": dep,
                                 "message": "dependency is unscheduled or scheduled later"})

    for name, release in versions.items():
        ordinary, blockers, unknown = aggregates[name]
        capacity = release["capacity_units"]
        loads[name] = {
            "capacity_units": capacity,
            "ordinary_units": ordinary,
            "blocker_units": blockers,
            "total_known_units": ordinary + blockers,
            "ordinary_limit_scaled_units": capacity * 9,
            "ordinary_excess_scaled_units": max(0, ordinary * 10 - capacity * 9),
            "total_excess_units": max(0, ordinary + blockers - capacity),
            "reserve_scaled_units": capacity,
            "scaled_unit_divisor": 10,
            "incomplete_items": sorted(unknown),
            "delivery_date_missing": release["date"] is None,
        }
    return {"versions": loads, "warnings": warnings,
            "unscheduled_items": sorted(unscheduled)}


def output(snapshot):
    return dict(snapshot, load=derived(snapshot))


def require_decision(snapshot, version, request):
    details = derived(snapshot)["versions"][version]
    if (details["ordinary_excess_scaled_units"] or details["total_excess_units"]
            or details["incomplete_items"]) and not request.get("decision"):
        fail("fresh decision required: " + json.dumps({
            "version": version, "load": details,
            "alternatives": ["move work", "change capacity", "accept excess or uncertainty"]
        }))


def mutate(action, request, current):
    common = {"expected_revision", "reason", "decision"}
    if not isinstance(request, dict):
        fail("request must be an object")
    uint(request.get("expected_revision"), "expected_revision")
    string(request.get("reason"), "reason")
    if request.get("decision") is not None:
        string(request["decision"], "decision")
    actual = current["revision"] if current else 0
    if request["expected_revision"] != actual:
        fail(f"revision conflict: expected {request['expected_revision']}, current {actual}")
    affected = None
    if action == "create":
        obj(request, common | {"id"}, {"expected_revision", "reason"})
        if current:
            fail("roadmap already exists")
        snapshot = {"schema": SCHEMA, "id": ident(request.get("id", str(uuid.uuid4()))),
                    "versions": {}, "items": {}, "plan_links": []}
    else:
        if current is None:
            fail("roadmap does not exist")
        snapshot = copy.deepcopy(current)
        versions, items = snapshot["versions"], snapshot["items"]
        if action == "version":
            obj(request, common | {"version", "kind", "capacity_units", "date"},
                {"expected_revision", "reason", "version"})
            name = ver(request["version"])
            old = versions.get(name, {})
            kind = request.get("kind", old.get("kind"))
            if kind not in ("patch", "minor", "major"):
                fail("kind must be patch, minor, or major")
            capacity = request.get("capacity_units", old.get("capacity_units",
                                   {"patch": 150, "minor": 600, "major": 1200}[kind]))
            versions[name] = {"kind": kind, "capacity_units": uint(capacity, "capacity"),
                              "date": date(request.get("date", old.get("date")))}
            affected = name
        elif action == "add":
            obj(request, common | {"id", "title", "kind", "source", "dependencies",
                                   "estimate", "target", "blocker"},
                {"expected_revision", "reason", "id", "title", "kind"})
            item_id = ident(request["id"])
            if item_id in items:
                fail("item id already exists")
            items[item_id] = {"title": request["title"], "kind": request["kind"],
                              "source": request.get("source"),
                              "dependencies": request.get("dependencies", []),
                              "estimate": request.get("estimate"),
                              "target": request.get("target"),
                              "blocker": request.get("blocker", False), "retired": False}
            affected = items[item_id]["target"]
        elif action in ("move", "schedule", "retire", "dependencies", "estimate"):
            extra = {"move": "target", "schedule": "target", "retire": None,
                     "dependencies": "dependencies", "estimate": "estimate"}[action]
            allowed = common | {"id"} | ({extra} if extra else set())
            required = {"expected_revision", "reason", "id"} | ({extra} if extra else set())
            obj(request, allowed, required)
            item_id = ident(request["id"])
            if item_id not in items or items[item_id]["retired"]:
                fail("unknown or retired item")
            item = items[item_id]
            if action == "retire":
                item["retired"], item["target"] = True, None
            elif action in ("move", "schedule"):
                item["target"] = request["target"]
                affected = item["target"]
            else:
                item[extra] = request[extra]
                if action == "estimate":
                    affected = item["target"]
        elif action == "link":
            obj(request, common | {"plan_id", "version", "revision", "linked"},
                {"expected_revision", "reason", "plan_id", "version", "revision", "linked"})
            link = {"plan_id": ident(request["plan_id"]), "version": ver(request["version"]),
                    "revision": uint(request["revision"], "link revision", 1)}
            if link["revision"] > actual or link["version"] not in versions:
                fail("link must reference an existing revision and version")
            if type(request["linked"]) is not bool:
                fail("linked must be a boolean")
            if request["linked"]:
                if link in snapshot["plan_links"]:
                    fail("plan link already exists")
                snapshot["plan_links"].append(link)
                affected = link["version"]
            else:
                if link not in snapshot["plan_links"]:
                    fail("plan link does not exist")
                snapshot["plan_links"].remove(link)
        else:
            fail("unknown action")
    snapshot.update(revision=actual + 1, previous_revision=actual or None,
                    date=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                    reason=request["reason"], decision=request.get("decision"))
    validate(snapshot, actual + 1)
    if affected is not None:
        require_decision(snapshot, affected, request)
    return snapshot


def publish(snapshot):
    path = ROOT / f"{snapshot['revision']}.json"
    visibility([path])
    no_links(ROOT)
    ROOT.mkdir(parents=True, exist_ok=True)
    no_links(ROOT)
    with locked_directory(fcntl.LOCK_EX) as directory:
        fd, temporary = tempfile.mkstemp(prefix=".roadmap-", dir=ROOT)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                visibility([ROOT / Path(temporary).name])
                json.dump(snapshot, stream, ensure_ascii=False, allow_nan=False, sort_keys=True)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
                visibility([path])
                try:
                    os.link(temporary, path, follow_symlinks=False)
                except FileExistsError:
                    fail("revision conflict: another writer published this revision")
                # Keep the original descriptor open through comparison to prevent inode reuse.
                if not os.path.samestat(os.fstat(stream.fileno()), path.lstat()):
                    os.unlink(path)
                    fail("published entry does not match the original temporary file")
                no_links(path)
                os.fsync(directory)
        finally:
            try:
                os.unlink(temporary)
            except FileNotFoundError:
                pass


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="action", required=True)
    show = sub.add_parser("show", help="Read latest or numbered snapshot")
    show.add_argument("--revision", type=int)
    compare = sub.add_parser("compare", help="Read two snapshots for comparison")
    compare.add_argument("before", type=int)
    compare.add_argument("after", type=int)
    commands = {
        "create": "id?",
        "version": "version, kind?, capacity_units?, date?",
        "add": "id, title, kind, source?, dependencies?, estimate?, target?, blocker?",
        "move": "id, target (null removes destination)",
        "schedule": "id, target (null removes destination)",
        "retire": "id",
        "dependencies": "id, dependencies",
        "estimate": "id, estimate (null, {units}, or {tasks})",
        "link": "plan_id, version, revision, linked",
    }
    for name, fields in commands.items():
        sub.add_parser(name, help=fields, description=(
            "JSON stdin fields: expected_revision, reason, decision?; " + fields))
    args = parser.parse_args()
    try:
        repository()
        paths = names()
        if args.action == "show":
            result = (output(load(paths, args.revision)) if args.revision is not None else
                      output(load(paths, len(paths))) if paths else None)
        elif args.action == "compare":
            result = {"before": output(load(paths, args.before)),
                      "after": output(load(paths, args.after))}
        else:
            request = decode(sys.stdin)
            current = load(paths, len(paths)) if paths else None
            snapshot = mutate(args.action, request, current)
            if args.action == "link" and request["linked"]:
                linked = load(paths, request["revision"])
                if request["version"] not in linked["versions"]:
                    fail("version did not exist at linked revision")
                if linked["id"] != snapshot["id"]:
                    fail("linked revision has a different roadmap id")
                require_decision(linked, request["version"], request)
            publish(snapshot)
            result = output(snapshot)
        print(json.dumps(result, allow_nan=False, sort_keys=True))
        return 0
    except (Error, OSError, ValueError, TypeError, KeyError, RecursionError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
