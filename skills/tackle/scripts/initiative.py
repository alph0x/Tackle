"""Inspect initiative status and report read-only claim or close eligibility."""

import argparse
import hashlib
import json
import os
import re
import stat
import sys
from graphlib import CycleError, TopologicalSorter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import roadmap


def require(condition, message):
    if not condition:
        raise ValueError(message)


def encode(value):
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True
    ).encode("utf-8")


def sha(data):
    return hashlib.sha256(data).hexdigest()


class Bundle:
    def __init__(self, root: Path):
        root = Path(root)
        require(root.is_absolute(), "plans root must be absolute")
        require(".." not in root.parts, "invalid plans root")
        require(root.name == "plans" and root.parent.name == "docs",
                "root must be docs/plans")
        self.root = root
        self.inputs = {}
        self.raw_inputs = {}
        fd = self._directory(root.parts[1:])
        os.close(fd)

    @staticmethod
    def _directory(parts):
        fd = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
        try:
            for part in parts:
                info = os.stat(part, dir_fd=fd, follow_symlinks=False)
                require(stat.S_ISDIR(info.st_mode), "unsafe directory")
                next_fd = os.open(
                    part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                    dir_fd=fd
                )
                actual = os.fstat(next_fd)
                if (actual.st_dev, actual.st_ino) != (info.st_dev, info.st_ino):
                    os.close(next_fd)
                    raise ValueError("directory changed during access")
                os.close(fd)
                fd = next_fd
            return fd
        except BaseException:
            os.close(fd)
            raise

    @staticmethod
    def _parts(value):
        require(isinstance(value, str) and value != "", "invalid path")
        require("\x00" not in value and "\\" not in value, "invalid path")
        parts = value.split("/")
        require(all(part not in ("", ".", "..") for part in parts),
                "invalid path")
        return parts

    def read(self, member, rel, tracked=True):
        member_parts = self._parts(member)
        require(len(member_parts) == 1, "invalid member")
        parts = member_parts + self._parts(rel)
        try:
            directory = self._directory(self.root.parts[1:] + tuple(parts[:-1]))
            try:
                info = os.stat(parts[-1], dir_fd=directory, follow_symlinks=False)
                require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1,
                        "unsafe file")
                fd = os.open(
                    parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                    dir_fd=directory
                )
                try:
                    actual = os.fstat(fd)
                    require(
                        stat.S_ISREG(actual.st_mode)
                        and actual.st_nlink == 1
                        and (actual.st_dev, actual.st_ino)
                        == (info.st_dev, info.st_ino),
                        "file changed during access"
                    )
                    with os.fdopen(fd, "rb") as stream:
                        fd = -1
                        data = stream.read()
                finally:
                    if fd != -1:
                        os.close(fd)
            finally:
                os.close(directory)
        except FileNotFoundError as exc:
            raise ValueError("missing file: " + member + "/" + rel) from exc
        key = member + "/" + rel
        digest = sha(data)
        require(key not in self.raw_inputs or self.raw_inputs[key] == digest,
                "file changed during evaluation")
        self.raw_inputs[key] = digest
        if tracked:
            require(key not in self.inputs or self.inputs[key] == digest,
                    "file changed during evaluation")
            self.inputs[key] = digest
        return data

    def verify_inputs(self):
        for key in self.raw_inputs:
            member, rel = key.split("/", 1)
            self.read(member, rel, tracked=False)

    def obj(self, member, rel, tracked=True):
        def pairs(items):
            result = {}
            for key, value in items:
                require(key not in result, "duplicate JSON key: " + key)
                result[key] = value
            return result

        def invalid_constant(value):
            raise ValueError("invalid JSON constant: " + value)

        data = self.read(member, rel, tracked)
        try:
            value = json.loads(
                data.decode("utf-8"),
                object_pairs_hook=pairs,
                parse_constant=invalid_constant
            )
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("invalid JSON: " + member + "/" + rel) from exc
        require(isinstance(value, dict), "JSON root must be an object")
        return value


def board(bundle, member):
    def read_required(path):
        try:
            data = bundle.read(member, path)
        except FileNotFoundError as exc:
            raise ValueError(f"{member}: missing {path}") from exc
        require(bool(data.strip()), f"{member}: empty {path}")
        return data

    def cells(line):
        line = line.strip()
        if not line.startswith("|"):
            return None
        result = []
        cell = []
        i = 1
        code_ticks = 0
        while i < len(line):
            char = line[i]
            if char == "\\" and i + 1 < len(line):
                cell.append(line[i + 1])
                i += 2
                continue
            if char == "`":
                end = i
                while end < len(line) and line[end] == "`":
                    end += 1
                count = end - i
                if code_ticks == 0:
                    code_ticks = count
                elif code_ticks == count:
                    code_ticks = 0
                cell.append(line[i:end])
                i = end
                continue
            if char == "|" and code_ticks == 0:
                result.append("".join(cell).strip())
                cell = []
            else:
                cell.append(char)
            i += 1
        require(code_ticks == 0, f"{member}: unclosed code span in table")
        if cell and "".join(cell).strip():
            result.append("".join(cell).strip())
        return result

    def plain(value):
        match = re.fullmatch(r"(`+)(.*?)\1", value.strip())
        return match.group(2).strip() if match else value.strip()

    try:
        source = read_required("task-board.md").decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(f"{member}: invalid UTF-8 in task-board.md") from exc
    read_required("history.md")

    lines = []
    fence_char = None
    fence_length = 0
    in_comment = False
    for line in source.splitlines():
        if fence_char:
            match = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$", line)
            if match and match.group(1)[0] == fence_char and len(match.group(1)) >= fence_length and not match.group(2).strip():
                fence_char = None
            continue

        parts = []
        pos = 0
        while pos < len(line):
            if in_comment:
                end = line.find("-->", pos)
                if end == -1:
                    break
                in_comment = False
                pos = end + 3
            else:
                start = line.find("<!--", pos)
                if start == -1:
                    parts.append(line[pos:])
                    break
                parts.append(line[pos:start])
                in_comment = True
                pos = start + 4
        line = "".join(parts)
        match = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$", line)
        if match and not (match.group(1)[0] == "`" and "`" in match.group(2)):
            fence_char = match.group(1)[0]
            fence_length = len(match.group(1))
            lines.append("")
            continue
        lines.append(line)

    require(fence_char is None, f"{member}: unclosed fence in task-board.md")
    require(in_comment is False, f"{member}: unclosed comment in task-board.md")
    require(
        any(re.fullmatch(r"\s*Schema:\s*tackle-workspace/5\s*", line) for line in lines),
        f"{member}: missing or invalid board schema",
    )

    task_header = ["Task", "What", "Brief", "Depends on", "Status", "Verification"]
    obligation_header = ["Obligation", "What", "Owner", "Trigger", "State", "Discharge check", "Reference"]
    tables = {"task": [], "obligation": []}
    seen_tables = set()
    i = 0
    while i < len(lines):
        header = cells(lines[i])
        kind = "task" if header == task_header else "obligation" if header == obligation_header else None
        if kind is None:
            if header:
                first = plain(header[0])
                require(
                    first not in {"Task", "Obligation"}
                    and not re.match(r"[TO]-", first),
                    f"{member}: malformed header or orphan board row",
                )
            i += 1
            continue
        require(kind not in seen_tables, f"{member}: duplicate {kind} table")
        seen_tables.add(kind)
        require(i + 1 < len(lines), f"{member}: missing table separator")
        separator = cells(lines[i + 1])
        require(
            separator is not None
            and len(separator) == len(header)
            and all(re.fullmatch(r":?-{3,}:?", value) for value in separator),
            f"{member}: invalid table separator",
        )
        i += 2
        while i < len(lines):
            row = cells(lines[i])
            if row is None or row in (task_header, obligation_header):
                break
            require(len(row) == len(header), f"{member}: invalid {kind} row")
            tables[kind].append([plain(value) for value in row])
            i += 1

    require("task" in seen_tables and tables["task"], f"{member}: empty or missing task board")
    statuses = {}
    dependencies = {}
    reports = {}
    local_ids = set()
    valid_statuses = {
        "Draft", "Ready to run", "In progress", "Checking", "Complete",
        "Blocked", "Interrupted", "Skipped", "Unverifiable", "Waiting on owner",
    }
    for task, description, brief, deps, status, verification in tables["task"]:
        require(re.fullmatch(r"T-[0-9]{2,}", task) is not None, f"{member}: invalid task id {task}")
        require(task not in local_ids, f"{member}: duplicate task id {task}")
        local_ids.add(task)
        require(bool(description), f"{member}:{task}: missing description")
        require(brief == f"tasks/{task}.md", f"{member}:{task}: invalid brief")
        read_required(brief)
        require(status in valid_statuses, f"{member}:{task}: invalid status")
        if deps == "none":
            local_deps = []
        else:
            local_deps = [part.strip() for part in deps.split(",")]
            require(
                all(re.fullmatch(r"T-[0-9]{2,}", dep) for dep in local_deps)
                and len(set(local_deps)) == len(local_deps),
                f"{member}:{task}: invalid dependencies",
            )
        key = f"{member}:{task}"
        statuses[key] = status
        dependencies[key] = [f"{member}:{dep}" for dep in local_deps]
        require(bool(verification), f"{key}: missing verification")
        if status == "Complete":
            expected = f"reports/{task}-report.md"
            require(verification == expected, f"{key}: invalid report path")
            reports[key] = sha(read_required(expected))

    for task, deps in dependencies.items():
        require(all(dep in statuses for dep in deps), f"{task}: unknown dependency")

    obligations = []
    obligation_ids = set()
    for obligation, description, owner, trigger, state, discharge, reference in tables["obligation"]:
        require(re.fullmatch(r"O-[0-9]{2,}", obligation) is not None, f"{member}: invalid obligation id")
        require(obligation not in obligation_ids, f"{member}: duplicate obligation id")
        obligation_ids.add(obligation)
        require(owner in local_ids or owner in {"initiative", "owner"}, f"{member}:{obligation}: unknown owner")
        require(all((description, trigger, discharge, reference)), f"{member}:{obligation}: incomplete obligation")
        require(state in {"Open", "Discharged", "Withdrawn"}, f"{member}:{obligation}: invalid state")
        if state == "Open":
            obligations.append(f"{member}:{obligation}")

    return statuses, dependencies, reports, obligations


def load_members(bundle, slug):
    def valid_slug(value):
        return isinstance(value, str) and re.fullmatch(
            r"[a-z0-9][a-z0-9.-]*", value
        ) is not None

    def valid_feature(value):
        return isinstance(value, str) and bool(value)

    require(valid_slug(slug), "invalid initiative slug")
    requested = bundle.obj(slug, "initiative.json")
    require(isinstance(requested, dict), "invalid initiative descriptor")
    require(
        requested.get("schema") == "tackle-initiative/1",
        "invalid initiative schema",
    )

    if "parent" in requested:
        parent = requested["parent"]
        require(valid_slug(parent), "invalid parent slug")
        require(parent != slug, "initiative cannot be its own parent")
        descriptor = bundle.obj(parent, "initiative.json")
        require(isinstance(descriptor, dict), "invalid parent descriptor")
        require("parent" not in descriptor, "chained parents are not allowed")
    else:
        parent = slug
        descriptor = requested

    require(
        descriptor.get("schema") == "tackle-initiative/1",
        "invalid parent schema",
    )
    version = descriptor.get("version")
    revision = descriptor.get("revision")
    children = descriptor.get("children")
    contracts = descriptor.get("contracts")
    require(isinstance(version, str) and bool(version), "invalid version")
    require(
        isinstance(revision, int) and not isinstance(revision, bool) and revision > 0,
        "invalid revision",
    )
    require(isinstance(children, dict) and children, "invalid children map")
    require(isinstance(contracts, list), "invalid contracts")
    require(
        "integration" in descriptor
        and (
            descriptor["integration"] is None
            or isinstance(descriptor["integration"], str)
            and bool(descriptor["integration"])
        ),
        "invalid integration",
    )

    require(
        all(valid_slug(child) and valid_feature(feature)
            for child, feature in children.items()),
        "invalid child mapping",
    )
    require(parent not in children, "parent cannot be its own child")
    require(
        len(set(children.values())) == len(children),
        "features must map to distinct children",
    )
    if slug != parent:
        require(slug in children, "child is not listed by parent")

    seen_inodes = set()
    for member in [parent, *children]:
        info = (bundle.root / member).lstat()
        inode = (info.st_dev, info.st_ino)
        require(inode not in seen_inodes, "initiative aliases are not allowed")
        seen_inodes.add(inode)

    for child, feature in children.items():
        child_descriptor = (
            requested if child == slug else bundle.obj(child, "initiative.json")
        )
        require(isinstance(child_descriptor, dict), "invalid child descriptor")
        require(
            child_descriptor.get("schema") == "tackle-initiative/1"
            and child_descriptor.get("parent") == parent
            and child_descriptor.get("feature") == feature,
            "child descriptor does not match parent",
        )
        require(
            not any(
                key in child_descriptor
                for key in ("version", "revision", "children", "contracts", "integration")
            ),
            "child cannot also be a parent",
        )

    try:
        roadmap.repository()
        paths = roadmap.names()
        snapshot = roadmap.output(roadmap.load(paths, len(paths)))

    except roadmap.Error as exc:
        if str(exc).startswith("git ") and " failed:" in str(exc):
            raise OSError(str(exc)) from exc
        raise ValueError(str(exc)) from exc

    require(version in snapshot["versions"], "unknown roadmap version")
    links = [
        link for link in snapshot["plan_links"] if link["version"] == version
    ]
    require(
        len(links) == 1
        and links[0]["plan_id"] == parent
        and links[0]["revision"] == revision,
        "roadmap plan link does not match initiative",
    )
    for feature in children.values():
        require(feature in snapshot["items"], "unknown roadmap feature")
        item = snapshot["items"][feature]
        require(
            item["target"] == version and item["retired"] is False,
            "roadmap feature is not active for this version",
        )

    return parent, descriptor, snapshot


def evaluate(bundle, parent, descriptor, snapshot):
    def exact_keys(value, keys, label):
        require(isinstance(value, dict) and set(value) == set(keys),
                f"invalid {label} keys")

    def nonempty(value, label):
        require(isinstance(value, str) and bool(value.strip()), f"invalid {label}")
        return value

    def relative(value, prefix, label):
        nonempty(value, label)
        parts = value.split("/")
        require(len(parts) >= 2 and parts[0] == prefix
                and all(re.fullmatch(r"[A-Za-z0-9._-]+", part)
                        and part not in (".", "..") for part in parts[1:]),
                f"invalid {label}")
        return value

    def digest_string(value, label):
        require(isinstance(value, str)
                and re.fullmatch(r"[0-9a-f]{64}", value) is not None,
                f"invalid {label}")
        return value

    def endpoint(value):
        require(isinstance(value, str)
                and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*:T-[0-9]{2,}", value)
                is not None, "invalid contract endpoint")
        return value

    def evidence(member, record, tracked=True):
        path = relative(record["evidence"], "verification-records", "evidence")
        expected = digest_string(record["evidence_sha256"], "evidence digest")
        data = bundle.read(member, path, tracked=tracked)
        require(bool(data.strip()) and sha(data) == expected, "invalid evidence")

    children = descriptor["children"]
    parent_input = dict(descriptor)
    del parent_input["integration"]
    bundle.inputs[f"{parent}/initiative.json"] = sha(encode(parent_input))
    bundle.inputs["roadmap-snapshot.json"] = sha(encode(snapshot))

    statuses = {}
    dependencies = {}
    reports = {}
    obligations = []
    for member in [parent] + sorted(children):
        member_statuses, member_dependencies, member_reports, member_open = board(
            bundle, member
        )
        statuses.update(member_statuses)
        dependencies.update(member_dependencies)
        reports.update(member_reports)
        obligations.extend(member_open)

    contracts = descriptor["contracts"]
    require(isinstance(contracts, list), "invalid contracts")
    pairs = set()
    receipt_paths = set()
    covered = set()
    pending = []
    accepted_producers = []
    for contract in contracts:
        exact_keys(contract, ("from", "to", "receipt"), "contract")
        producer = endpoint(contract["from"])
        consumer = endpoint(contract["to"])
        require(producer in statuses and consumer in statuses, "unknown contract task")
        producer_member = producer.split(":", 1)[0]
        consumer_member = consumer.split(":", 1)[0]
        require(producer_member in children
                and consumer_member in ({parent} | set(children))
                and producer_member != consumer_member, "invalid contract direction")
        pair = (producer, consumer)
        require(pair not in pairs, "duplicate contract")
        pairs.add(pair)
        if consumer_member == parent:
            covered.add(producer_member)
        dependencies[consumer].append(producer)
        if contract["receipt"] is None:
            pending.append({"from": producer, "to": consumer})
            continue

        path = relative(contract["receipt"], "receipts", "receipt")
        require(path not in receipt_paths, "duplicate receipt")
        receipt_paths.add(path)
        record = bundle.obj(parent, path)
        exact_keys(record, ("from", "to", "revision", "report_sha256",
                            "evidence", "evidence_sha256"), "receipt")
        require(record["from"] == producer and record["to"] == consumer,
                "foreign receipt")
        nonempty(record["revision"], "integrated revision")
        require(statuses[producer] == "Complete", "incomplete producer")
        require(digest_string(record["report_sha256"], "report digest")
                == reports[producer], "stale producer report")
        evidence(producer_member, record)
        accepted_producers.append(producer)

    try:
        order = tuple(TopologicalSorter(dependencies).static_order())
    except CycleError as error:
        raise ValueError("dependency cycle") from error

    pending_targets = {item["to"] for item in pending}
    pending_pairs = {(item["from"], item["to"]) for item in pending}
    blocked = set()
    for task in order:
        if task in pending_targets or any(dep in blocked for dep in dependencies[task]):
            blocked.add(task)
        if statuses[task] in ("In progress", "Checking"):
            require(task not in blocked
                    and all(statuses[dep] == "Complete" for dep in dependencies[task]),
                    "active task consumes pending or unfinished dependency")
        if statuses[task] == "Complete":
            require(all(statuses[dep] == "Complete" or (dep, task) in pending_pairs
                        for dep in dependencies[task]),
                    "complete task has unfinished dependency")
    require(not any(producer in blocked for producer in accepted_producers),
            "receipt consumes pending upstream")

    eligible = sorted(
        task for task, status in statuses.items()
        if status == "Ready to run" and task not in blocked
        and all(statuses[dep] == "Complete" for dep in dependencies[task])
    )
    digest = sha(encode(bundle.inputs))
    integration = descriptor["integration"]
    integrated = False
    if integration is not None:
        path = relative(integration, "receipts", "integration receipt")
        require(path not in receipt_paths, "integration receipt reused")
        record = bundle.obj(parent, path, tracked=False)
        exact_keys(record, ("digest", "evidence", "evidence_sha256"),
                   "integration receipt")
        require(digest_string(record["digest"], "integration digest") == digest,
                "stale integration receipt")
        evidence(parent, record, tracked=False)
        integrated = True

    return {
        "parent": parent,
        "version": descriptor["version"],
        "revision": descriptor["revision"],
        "children": dict(children),
        "tasks": dict(sorted(statuses.items())),
        "eligible": eligible,
        "pending": sorted(pending, key=lambda item: (item["from"], item["to"])),
        "open": sorted(obligations),
        "digest": digest,
        "can_close": (
            covered == set(children)
            and bool(statuses)
            and all(status == "Complete" for status in statuses.values())
            and not pending
            and not obligations
            and integrated
        ),
    }


def inspect_member(workspace):
    workspace = Path(workspace)
    plans = Path.cwd() / "docs" / "plans"
    if not workspace.is_absolute():
        require(
            len(workspace.parts) == 3 and workspace.parts[:2] == ("docs", "plans"),
            "workspace must be docs/plans/<slug>",
        )
        workspace = Path.cwd() / workspace
    require(
        workspace.parent == plans and workspace.name not in ("", ".", ".."),
        "workspace must be a direct member of docs/plans",
    )
    slug = workspace.name

    bundle = Bundle(plans)
    workspace_stat = workspace.lstat()
    require(
        stat.S_ISDIR(workspace_stat.st_mode),
        "workspace must be a directory, not a symlink",
    )

    marker = plans / ".initiative-transition"

    def read_marker():
        try:
            before = marker.lstat()
        except FileNotFoundError:
            return None, []
        require(stat.S_ISREG(before.st_mode) and before.st_nlink == 1,
                "invalid initiative transition marker")
        fd = os.open(marker, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream:
            actual = os.fstat(stream.fileno())
            require(stat.S_ISREG(actual.st_mode) and actual.st_nlink == 1
                    and (actual.st_dev, actual.st_ino) == (before.st_dev, before.st_ino),
                    "invalid initiative transition marker")
            data = stream.read()
        try:
            affected = json.loads(data)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("invalid initiative transition marker") from exc
        require(isinstance(affected, list)
                and all(isinstance(item, str) and item for item in affected)
                and len(set(affected)) == len(affected),
                "invalid initiative transition marker")
        return (actual.st_dev, actual.st_ino, sha(data)), affected

    marker_state, affected = read_marker()
    require(slug not in affected, "initiative migration is interrupted")

    descriptor_path = workspace / "initiative.json"
    try:
        descriptor_path.lstat()
    except FileNotFoundError:
        require(read_marker()[0] == marker_state, "initiative transition marker changed")
        require(not descriptor_path.exists(), "initiative descriptor changed")
        return None

    parent, descriptor, snapshot = load_members(bundle, slug)
    require(
        parent not in affected
        and not any(child in affected for child in descriptor["children"]),
        "initiative migration is interrupted",
    )
    result = evaluate(bundle, parent, descriptor, snapshot)
    require(
        sum(
            status in ("In progress", "Checking", "Interrupted")
            for status in result["tasks"].values()
        )
        <= 1,
        "initiative has multiple active or interrupted tasks",
    )
    bundle.verify_inputs()
    try:
        current_paths = roadmap.names()
        require(roadmap.output(roadmap.load(current_paths, len(current_paths))) == snapshot,
                "roadmap changed during evaluation")
    except roadmap.Error as exc:
        if str(exc).startswith("git ") and " failed:" in str(exc):
            raise OSError(str(exc)) from exc
        raise ValueError(str(exc)) from exc
    require(read_marker()[0] == marker_state, "initiative transition marker changed")
    return result


class _UsageError(ValueError):
    pass


class _ArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        raise _UsageError(message)


def main(argv=None):
    parser = _ArgumentParser()
    parser.add_argument("workspace")
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--claim", metavar="T-NN")
    actions.add_argument("--close", action="store_true")
    actions.add_argument("--lint", action="store_true")

    try:
        args = parser.parse_args(argv)
        if args.claim is not None:
            if re.fullmatch(r"T-[0-9]{2,}", args.claim) is None:
                raise _UsageError("invalid task ID")

        result = inspect_member(args.workspace)
        if args.lint:
            return 0

        require(result is not None, "workspace has no initiative descriptor")
        slug = Path(args.workspace).name
        if args.claim is not None:
            task = slug + ":" + args.claim
            require(task in result["eligible"], "task is not eligible to claim")
            require(
                not any(
                    status in ("In progress", "Checking", "Interrupted")
                    for status in result["tasks"].values()
                ),
                "initiative already has active or interrupted work",
            )
        if args.close:
            require(slug == result["parent"], "only the parent can close the initiative")
            require(result["can_close"], "initiative cannot be closed")
        print(json.dumps(result, sort_keys=True))
        return 0
    except _UsageError as exc:
        print(json.dumps({"error": str(exc)}, sort_keys=True))
        return 2
    except FileNotFoundError as exc:
        print(json.dumps({"error": str(exc)}, sort_keys=True))
        return 1
    except ValueError as exc:
        print(json.dumps({"error": str(exc)}, sort_keys=True))
        return 1
    except OSError as exc:
        print(json.dumps({"error": str(exc)}, sort_keys=True))
        return 2


if __name__ == "__main__":
    sys.exit(main())
