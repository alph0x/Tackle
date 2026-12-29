#!/usr/bin/env python3
"""Installed, bounded Tackle compact migration route."""
from __future__ import annotations

import argparse
import contextlib
import datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import signal
import unicodedata

# ``python -I`` removes the script directory from sys.path.  The shipped adapters
# are intentionally siblings and all must share this one schema module instance.
_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)
_SCRIPTS_DIR = str(Path(__file__).resolve().parent.parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)
import schema
import step_pre3_to_3
import step_3_to_4
import step_4_to_5
from context_bundle import Context
from lint_runner import canonical_rows, status_verdict as lint_verdict  # `lint.py --row N` exits with the row's verdict
from decompose_check import task_fields
import plan_view

CATALOG_NAME = "migration-catalog.json"
CATALOG_SCHEMA = "tackle-migration-catalog/1"
PLAN_SCHEMA = "tackle-migration-plan/1"
JOB_SCHEMA = "tackle-migration-job/1"
FAMILIES = ("I", "P", "S", "A", "R", "B", "M", "E", "J", "H", "N", "Q", "W", "O", "V", "Z")
REQUIRED = frozenset(set(FAMILIES) - {"J", "W", "O"})
RULE_KEYS = {"id", "kind", "detector", "applies", "requires", "effect", "postcondition", "recovery", "instructions", "provenance_ids", "exceptions"}
TOP_KEYS = {"schema", "revision", "target_methodology", "supported_buckets", "rules", "provenance"}
APPLIES = {"I": "always", "P": "active", "S": "structure", "A": "structure", "R": "active", "B": "next-wave", "M": "active", "E": "active", "J": "requested", "H": "active", "N": "multi-repo", "Q": "current-consumer", "W": "requested", "O": "requested", "V": "active", "Z": "active"}
FAMILY_COUNTS = {"I": 8, "P": 17, "S": 7, "A": 16, "R": 7, "B": 38, "M": 11, "E": 31, "J": 3, "H": 6, "N": 1, "Q": 2, "W": 5, "O": 12, "V": 17, "Z": 39}
CONTEXT_KEYS = {"workspace", "target", "next_wave", "boundary", "optional_requests", "date", "run_id"}
_NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)
_DIRECTORY = getattr(os, "O_DIRECTORY", 0)
# Lint row 4's citation grammar and the fenced history index, read for the link admission.
_CITATION = re.compile(r'([A-Za-z0-9_/.-]+\.[a-z]+):[0-9]+(?:-[0-9]+)? — "')
_JSON_FENCE = re.compile(r"^```json[ \t]*\n(.*?)^```", re.M | re.S)

class MigrationError(ValueError):
    pass

class PendingError(MigrationError):
    """A well-formed operation that must wait for evidence, a writer, or conflict resolution."""
    pass

def _canonical(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8")

def _sha(data):
    return hashlib.sha256(data).hexdigest()

def _read_json(path):
    """Read control JSON with no link anywhere in its path, not only in its final name."""
    try:
        path = Path(path) if Path(path).is_absolute() else Path.cwd() / path
        parent = _open_chain(path.parent)
        try:
            fd = os.open(path.name, os.O_RDONLY | _NOFOLLOW, dir_fd=parent)
        finally:
            os.close(parent)
        with os.fdopen(fd, "rb") as stream:
            data = stream.read()
    except OSError as exc:
        raise MigrationError("invalid-json:" + str(exc)) from exc
    return _json_bytes(data)

def _json_bytes(data):
    def pairs(items):
        out = {}
        for key, value in items:
            if key in out:
                raise MigrationError("duplicate-json-key:" + key)
            out[key] = value
        return out
    try:
        return json.loads(data.decode("utf-8"), object_pairs_hook=pairs, parse_constant=lambda x: (_ for _ in ()).throw(MigrationError("nonfinite-json")))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise MigrationError("invalid-json:" + str(exc)) from exc

def _exact_keys(obj, keys, label):
    if type(obj) is not dict or set(obj) != set(keys):
        raise MigrationError("invalid-" + label + "-keys")

def _hex(value, label):
    if type(value) is not str or not re.fullmatch(r"[0-9a-f]{64}", value):
        raise MigrationError("invalid-" + label)

def _absolute(value, label, *, exists=True, directory=None):
    """Accept only a canonical absolute spelling whose existing components are not aliases."""
    if type(value) is not str or not value or not os.path.isabs(value) or os.path.normpath(value) != value:
        raise MigrationError(label + "-must-be-canonical-absolute")
    path = Path(value)
    current = Path(path.anchor)
    for part in path.parts[1:]:
        current = current / part
        try:
            st = current.lstat()
        except FileNotFoundError:
            if exists:
                raise MigrationError("missing-" + label)
            continue
        if stat.S_ISLNK(st.st_mode):
            raise MigrationError("aliased-" + label)
        if current != path and not stat.S_ISDIR(st.st_mode):
            raise MigrationError("unsafe-" + label + "-component")
    if exists:
        st = path.lstat()
        if directory is True and not stat.S_ISDIR(st.st_mode):
            raise MigrationError(label + "-must-be-directory")
        if directory is False and not stat.S_ISREG(st.st_mode):
            raise MigrationError(label + "-must-be-regular-file")
    return path

def _validate_catalog(catalog):
    _exact_keys(catalog, TOP_KEYS, "catalog")
    if catalog["schema"] != CATALOG_SCHEMA or catalog["revision"] != 14 or catalog["target_methodology"] != "10.11.0":
        raise MigrationError("unsupported-catalog")
    if catalog["supported_buckets"] != ["pre-3", "3", "4", "5", "lite"]:
        raise MigrationError("unsupported-catalog-buckets")
    if type(catalog["rules"]) is not list or [r.get("id") for r in catalog["rules"] if type(r) is dict] != list(FAMILIES):
        raise MigrationError("catalog-rule-order")
    for i, rule in enumerate(catalog["rules"]):
        _exact_keys(rule, RULE_KEYS, "rule")
        family = FAMILIES[i]
        if rule["id"] != family or rule["detector"] != family or rule["effect"] != family or rule["postcondition"] != family:
            raise MigrationError("catalog-family-binding:" + family)
        if rule["kind"] != ("optional" if family in {"J", "W", "O"} else "required") or rule["applies"] != APPLIES[family]:
            raise MigrationError("catalog-kind-or-applicability:" + family)
        if rule["requires"] != ([] if i == 0 else [FAMILIES[i - 1]]):
            raise MigrationError("catalog-order-edge:" + family)
        if rule["recovery"] not in {"preserve-original", "reconcile-job", "restore-checkpoint", "defer"}:
            raise MigrationError("catalog-recovery:" + family)
        if type(rule["instructions"]) is not list or not rule["instructions"]:
            raise MigrationError("catalog-instructions:" + family)
        refs = []
        for inst in rule["instructions"]:
            _exact_keys(inst, {"text", "sources"}, "instruction")
            if type(inst["text"]) is not str or not inst["text"].strip() or type(inst["sources"]) is not list:
                raise MigrationError("catalog-instruction-value:" + family)
            if any(type(s) is not str for s in inst["sources"]):
                raise MigrationError("catalog-instruction-source:" + family)
            for source in inst["sources"]:
                try:
                    ident = json.loads(source)
                except (TypeError, json.JSONDecodeError) as exc:
                    raise MigrationError("catalog-instruction-source:" + family) from exc
                if type(ident) is not list or len(ident) != 3 or ident[0] not in {"G", "H"} or type(ident[1]) is not str or type(ident[2]) is not int or ident[2] < 1 or json.dumps(ident, ensure_ascii=False, separators=(",", ":")) != source:
                    raise MigrationError("catalog-instruction-source:" + family)
                refs.append(source)
        if refs != rule["provenance_ids"] or len(refs) != len(set(refs)):
            raise MigrationError("catalog-provenance-coverage:" + family)
        if type(rule["exceptions"]) is not list or any(type(x) is not str for x in rule["exceptions"]):
            raise MigrationError("catalog-exceptions:" + family)
    prov = catalog["provenance"]
    _exact_keys(prov, {"groups", "items"}, "provenance")
    if type(prov["groups"]) is not list or len(prov["groups"]) != 44 or type(prov["items"]) is not list or len(prov["items"]) != 220:
        raise MigrationError("catalog-provenance-count")
    ids_by_family = {family: [] for family in FAMILIES}
    item_counts = {family: 0 for family in FAMILIES}
    seen_items = set()
    for item in prov["items"]:
        _exact_keys(item, {"source", "heading", "index", "sha256", "family"}, "provenance-item")
        if item["source"] not in {"G", "H"} or item["family"] not in FAMILIES or type(item["index"]) is not int or not re.fullmatch(r"[0-9a-f]{64}", item["sha256"]):
            raise MigrationError("catalog-provenance-item")
        ref = json.dumps([item["source"], item["heading"], item["index"]], ensure_ascii=False, separators=(",", ":"))
        if ref in seen_items or not re.fullmatch(r"[0-9a-f]{64}", item["sha256"]):
            raise MigrationError("catalog-provenance-item")
        seen_items.add(ref)
        item_counts[item["family"]] += 1
        ids_by_family[item["family"]].append(ref)
    declared = [r for rule in catalog["rules"] for r in rule["provenance_ids"]]
    if [ref for family in FAMILIES for ref in ids_by_family[family]] != declared:
        raise MigrationError("catalog-provenance-bijection")
    for group in prov["groups"]:
        _exact_keys(group, {"source", "heading", "start", "end", "sha256", "families"}, "provenance-group")
        if group["source"] not in {"G", "H"} or type(group["start"]) is not int or type(group["end"]) is not int or group["start"] < 1 or group["end"] < group["start"] or type(group["families"]) is not list or any(x not in FAMILIES for x in group["families"]) or not re.fullmatch(r"[0-9a-f]{64}", group["sha256"]):
            raise MigrationError("catalog-provenance-group")
    if item_counts != FAMILY_COUNTS:
        raise MigrationError("catalog-family-coverage")
    return catalog

class _Tree:
    """A workspace as typed entries, with the regular-file projection the adapters read."""
    def __init__(self, files, inventory):
        self.files = files
        self.inventory = inventory

def _fold(path):
    """Case-fold and NFD-normalize a path, as a case-insensitive file system resolves it."""
    return unicodedata.normalize("NFD", path).casefold()

def _checked_utf8(value, rel):
    try:
        value.encode("utf-8")
    except UnicodeError as exc:
        raise MigrationError("unsupported-entry-encoding:" + rel.encode("utf-8", "backslashreplace").decode("ascii")) from exc
    return value

def _open_chain(path):
    """Open every component of an absolute path as a directory, never following a link."""
    fd = os.open("/", os.O_RDONLY | _DIRECTORY)
    try:
        for part in Path(path).parts[1:]:
            child = os.open(part, os.O_RDONLY | _DIRECTORY | _NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
            os.close(fd)
            fd = child
        return fd
    except BaseException:
        os.close(fd)
        raise

def _open_entry(dir_fd, name, expected, rel, extra):
    """Open one scanned entry relative to its parent; a changed entry is refused, never followed."""
    try:
        child = os.open(name, os.O_RDONLY | _NOFOLLOW | os.O_NONBLOCK | extra, dir_fd=dir_fd)
    except OSError as exc:
        raise MigrationError("unsafe-path:" + rel) from exc
    actual = os.fstat(child)
    if (actual.st_dev, actual.st_ino, stat.S_IFMT(actual.st_mode)) != (expected.st_dev, expected.st_ino, stat.S_IFMT(expected.st_mode)):
        os.close(child)
        raise MigrationError("changed-entry:" + rel)
    return child

def _scan_dir(fd, prefix, files, inventory):
    for name in sorted(os.listdir(fd)):
        rel = _checked_utf8(prefix + name, prefix + name)
        info = os.stat(name, dir_fd=fd, follow_symlinks=False)
        mode = stat.S_IMODE(info.st_mode)
        if stat.S_ISLNK(info.st_mode):
            target = _checked_utf8(os.readlink(name, dir_fd=fd), rel)
            inventory[rel] = {"type": "symlink", "mode": mode, "sha256": None, "target": target}
        elif stat.S_ISDIR(info.st_mode):
            child = _open_entry(fd, name, info, rel, _DIRECTORY)
            try:
                inventory[rel] = {"type": "directory", "mode": mode, "sha256": None}
                _scan_dir(child, rel + "/", files, inventory)
            finally:
                os.close(child)
        elif stat.S_ISREG(info.st_mode):
            child = _open_entry(fd, name, info, rel, 0)
            with os.fdopen(child, "rb") as stream:
                data = stream.read()
            files[rel] = data
            inventory[rel] = {"type": "file", "mode": mode, "sha256": _sha(data)}
        else:
            raise MigrationError("unsupported-content-entry:" + rel)

def _native_inputs(files, workspace):
    """Workspace paths that lint rows 4 and 16 and the history reader open as regular files."""
    found = {"history/index.md", "history/transaction.md"}

    def add(raw):
        parts = [part for part in raw.split("/") if part not in ("", ".")]
        if not parts or raw.startswith("/") or ".." in parts:
            return
        found.add("/".join(parts))
        if parts[:3] == ["docs", "plans", workspace] and len(parts) > 3:
            found.add("/".join(parts[3:]))

    cited = [files[name] for name in ("plan.md", "reference.md") if name in files]
    cited += [data for name, data in files.items() if name.startswith("tasks/") and name.count("/") == 1 and name.endswith(".md")]
    for data in cited:
        for match in _CITATION.finditer(data.decode("utf-8", "replace")):
            add(match[1])
    if "resource-usage.md" in files:
        for line in files["resource-usage.md"].decode("utf-8", "replace").splitlines():
            line = line.lstrip()
            cells = [cell.strip() for cell in line.split("|")]
            if line.startswith("|") and len(cells) == 16:
                for path in _event_sources(cells[14], cells[13]):
                    add(path)
    if "history/index.md" in files:
        for path in _history_segments(files["history/index.md"].decode("utf-8", "replace")):
            add(path)
    try:
        _, _, states = _board_observation(files)
        for task, _status in states:
            if task:
                add("tasks/" + task + ".md")
                add("tasks/" + task + "-brief.md")
                add("tasks/" + task + "/brief.md")
        for raw in _declared_briefs(files).values():
            add(raw)
    except (MigrationError, ValueError, KeyError, IndexError, UnicodeError):
        pass
    return found

def _event_sources(source, verification):
    """Paths that lint row 16 opens for one resource-usage row (lint.py:85)."""
    found = []

    def scan(src, ver):
        if src == "n/a" and ver != "n/a":
            src = ver if (".md" in ver or "/" in ver or ver.startswith("[")) else "history.md"
        link = re.fullmatch(r"\[[^\]]+\]\(([^)]+)\)", src)
        if link:
            src = link[1]
        src = src.split("#", 1)[0]
        if re.fullmatch(r"[A-Za-z0-9._/-]+", src) and not src.startswith("/") and ".." not in src:
            found.append(src)

    scan(source, verification)
    if source != "n/a" and (".md" in verification or verification.startswith("[")):
        scan(verification, "n/a")
    return found

def _history_segments(text):
    """Segment paths of the history index, whether the index is bare JSON or fenced."""
    documents = []
    for body in [text] + _JSON_FENCE.findall(text):
        try:
            documents.append(json.loads(body))
        except ValueError:
            pass
    paths = []
    for document in documents:
        if type(document) is dict and type(document.get("segments")) is list:
            for segment in document["segments"]:
                if type(segment) is dict and type(segment.get("path")) is str:
                    paths.append(segment["path"])
    return paths

def _refuse_required_links(links, files, workspace):
    """A link at, or above, a path a native checker reads as a regular file is refused."""
    folded = {_fold(rel): rel for rel in links}
    for rel in links:
        parts = rel.split("/")
        if len(parts) == 2 and _fold(parts[1]).endswith(".md") and not schema.is_legacy_path(rel):
            raise MigrationError("required-regular-link:" + rel)
    for path in sorted(_native_inputs(files, workspace)):
        parts = path.split("/")
        for depth in range(1, len(parts) + 1):
            hit = folded.get(_fold("/".join(parts[:depth])))
            if hit is not None:
                raise MigrationError("required-regular-link:" + hit)

def _admitted_mode(mode, label):
    """Admit permission bits only; a setuid, setgid or sticky bit is refused."""
    mode = stat.S_IMODE(mode)
    if mode & (stat.S_ISUID | stat.S_ISGID | stat.S_ISVTX):
        raise MigrationError("special-mode-refused:" + label)
    return mode

def _scan(root, *, allow_root_missing=False):
    base = Path(root) if Path(root).is_absolute() else Path.cwd() / root
    try:
        fd = _open_chain(base)
    except FileNotFoundError as exc:
        if allow_root_missing:
            return _Tree({}, {})
        raise MigrationError("missing-workspace") from exc
    except OSError as exc:
        raise MigrationError("unsafe-workspace-root") from exc
    files, inventory = {}, {}
    try:
        for name in os.listdir(fd):
            if stat.S_ISLNK(os.stat(name, dir_fd=fd, follow_symlinks=False).st_mode):
                raise MigrationError("root-link-refused:" + _checked_utf8(name, name))
        _scan_dir(fd, "", files, inventory)
        for rel in sorted(inventory):
            _admitted_mode(inventory[rel]["mode"], rel)
    finally:
        os.close(fd)
    links = sorted(rel for rel, meta in inventory.items() if meta["type"] == "symlink")
    if links:
        _refuse_required_links(links, files, base.name)
    return _Tree(files, inventory)

def _tree(root, *, allow_root_missing=False):
    return _scan(root, allow_root_missing=allow_root_missing)

def _inventory(root):
    return _scan(root).inventory

def _inventory_sha(entries):
    return _sha(_canonical(entries))

def _validate_inventory(entries, label):
    if type(entries) is not dict:
        raise MigrationError("invalid-" + label + "-inventory")
    for rel, meta in entries.items():
        if type(rel) is not str or not rel or "\\" in rel or PurePosixPath(rel).is_absolute() or PurePosixPath(rel).as_posix() != rel or any(p in {"", ".", ".."} for p in rel.split("/")):
            raise MigrationError("invalid-" + label + "-inventory-path")
        if type(meta) is not dict or meta.get("type") not in {"file", "directory", "symlink"}:
            raise MigrationError("invalid-" + label + "-inventory-entry")
        _exact_keys(meta, {"type", "mode", "sha256", "target"} if meta["type"] == "symlink" else {"type", "mode", "sha256"}, label + "-inventory-entry")
        if type(meta["mode"]) is not int or not 0 <= meta["mode"] <= 0o7777:
            raise MigrationError("invalid-" + label + "-inventory-entry")
        if meta["type"] == "file": _hex(meta["sha256"], label + "-inventory-hash")
        elif meta["type"] == "symlink":
            if meta["sha256"] is not None or type(meta["target"]) is not str:
                raise MigrationError("invalid-" + label + "-symlink-entry")
            _checked_utf8(meta["target"], rel)
        elif meta["sha256"] is not None: raise MigrationError("invalid-" + label + "-directory-hash")
    return entries

def _source_digest(files):
    return _sha(_canonical({p: _sha(v) for p, v in sorted(files.items())}))

def _methodology(files):
    data = schema.root_files(files).get("AGENTS.md")
    if data is None:
        return None
    text = schema.decode(data)
    m = schema.METHODOLOGY_RE.search(text)
    return m.group(2) if m else None

def _supported_methodology(files, target):
    """Keep observed structure independent; never rewrite a known future stamp."""
    observed = _methodology(files)
    readme = schema.root_files(files).get("README.md")
    readme_match = schema.METHODOLOGY_RE.search(schema.decode(readme)) if readme is not None else None
    for name, value in (("", observed), ("README.md:", readme_match.group(2) if readme_match else None)):
        if value is None: continue
        match = re.fullmatch(r"Tackle (0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(?:\.(0|[1-9][0-9]*))?(?: candidate)?", value)
        if match is not None:
            version = tuple(int(part or 0) for part in match.groups())
            target_version = tuple(int(part) for part in target.split("."))
            if version > target_version: raise MigrationError("unsupported-newer-source-methodology:" + name + value)
    return observed

def _lite_state(files):
    plan = schema.root_files(files).get("plan.md")
    if plan is None or schema.schema_of(files) != "lite": return None
    lines = [line for line in schema.unfenced_lines(schema.decode(plan), strict=True)
             if not line.lstrip().startswith(">")]
    values = [match[1].strip() for line in lines
              if (match := re.fullmatch(r"- State:\s*(.*?)\s*", line))]
    if len(values) != 1 or any(token in values[0] for token in ("{{", "}}")): return None
    if re.fullmatch(r"(?:Ready|running|blocked|complete)(?:[ \t]+/[ \t]+(?:Ready|running|blocked|complete))+(?:[ \t]+and next action)?", values[0]): return None
    match = re.fullmatch(r"(Ready|running|blocked|complete)(?:[ \t]+.+)?", values[0])
    return match[1] if match else None

def _parse_board(files, text):
    lines, header_index, header, rows = schema.parse_board(text)
    if schema.schema_of(files) != "5":
        return lines, header_index, header, rows

    def current_cells(index):
        if type(index) is not int or not 0 <= index < len(lines):
            raise ValueError("invalid board line index")
        body = lines[index].strip()
        if body.startswith("|"):
            body = body[1:]
        if body.endswith("|") and (len(body) < 2 or body[-2] != "\\"):
            body = body[:-1]
        return [cell.strip().replace("\\|", "|") for cell in re.split(r"(?<!\\)\|", body)]

    return lines, header_index, current_cells(header_index), [
        (index, current_cells(index)) for index, _ in rows
    ]

def _board_observation(files):
    roots = schema.root_files(files)
    board_name = "task-board.md" if "task-board.md" in roots else "board.md" if "board.md" in roots else None
    if not board_name:
        return None, "unknown", []
    try:
        _, _, header, rows = _parse_board(files, schema.decode(roots[board_name]))
        sc = schema.column_index(header, "Status")
        ic = schema.column_index(header, "Task")
        if ic is None: ic = schema.column_index(header, "Point")
        if sc is None or ic is None:
            return board_name, "unknown", []
        states = []
        seen = set()
        valid = True
        current = schema.schema_of(files) == "5"
        allowed = schema.VALID_STATES + ("Waiting on owner",) if current else schema.VALID_STATES
        for _, cells in rows:
            task = cells[ic].strip() if ic is not None and ic < len(cells) else ""
            status = cells[sc].strip() if sc < len(cells) else ""
            if not current and status in schema.LEGACY_STATE_MAP: status = schema.LEGACY_STATE_MAP[status]
            if task:
                if not re.fullmatch(schema.ID_RE, task):
                    continue
                if task in seen: valid = False
                seen.add(task)
            if status not in allowed: valid = False
            states.append((task, status))
        return board_name, "observed" if valid else "unknown", states
    except (ValueError, UnicodeError, IndexError):
        return board_name, "unknown", []

def _validate_context(context):
    _exact_keys(context, CONTEXT_KEYS, "context")
    if type(context["workspace"]) is not str or not re.fullmatch(r"[a-z0-9][a-z0-9.-]*", context["workspace"]):
        raise MigrationError("invalid-workspace-name")
    if context["target"] != "10.11.0":
        raise MigrationError("unsupported-target")
    if type(context["date"]) is not str or not re.fullmatch(r"\d{4}-\d\d-\d\d", context["date"]):
        raise MigrationError("invalid-date")
    try:
        time.strptime(context["date"], "%Y-%m-%d")
    except ValueError as exc:
        raise MigrationError("invalid-date") from exc
    if type(context["run_id"]) is not str or not context["run_id"].strip():
        raise MigrationError("invalid-run-id")
    for key in ("next_wave", "optional_requests"):
        value = context[key]
        if type(value) is not list or any(type(x) is not str or not x.strip() for x in value) or len(value) != len(set(value)):
            raise MigrationError("invalid-" + key)
    if any(x not in {"J", "W", "O"} for x in context["optional_requests"]):
        raise MigrationError("invalid-optional-request")
    if any(not re.fullmatch(r"T-[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*", x) for x in context["next_wave"]):
        raise MigrationError("invalid-next-wave-id")
    boundary = context["boundary"]
    _exact_keys(boundary, {"at_boundary", "source_receipt_sha256"}, "boundary")
    if type(boundary["at_boundary"]) is not bool or type(boundary["source_receipt_sha256"]) is not str or not re.fullmatch(r"[0-9a-f]{64}", boundary["source_receipt_sha256"]):
        raise MigrationError("invalid-boundary")
    return context

def _siblings(files):
    """Declared siblings of a schema-5 workspace, {folder name: slug}, read with the plan view's parser."""
    agents = schema.root_files(files).get("AGENTS.md")
    if agents is None or schema.schema_of(files) != "5": return {}
    table = plan_view.sibling_table(schema.decode(agents))
    return {path[len("docs/plans/"):]: slug for slug, (path, _) in table.items()}

def _external_brief(raw, siblings):
    """The (folder, file) of a `../<name>/tasks/<file>.md` Brief under a declared sibling, else None."""
    match = re.fullmatch(r"\.\./([a-z0-9][a-z0-9-]*)/tasks/([^/\\]+)", raw)
    if match is None or match[1] not in siblings or match[2].startswith(".") or not match[2].endswith(".md"):
        return None
    return match[1], match[2]

def _declared_briefs(files):
    board, quality, _ = _board_observation(files)
    if board is None or quality != "observed": return {}
    _, _, header, rows = _parse_board(files, schema.decode(files[board]))
    task_col = schema.column_index(header, "Task")
    if task_col is None: task_col = schema.column_index(header, "Point")
    brief_col = schema.column_index(header, "Brief")
    if task_col is None or brief_col is None: return {}
    siblings = _siblings(files)
    bindings = {}
    for _, cells in rows:
        task = cells[task_col].strip()
        if not re.fullmatch(schema.ID_RE, task): continue
        raw = cells[brief_col].strip().strip("`")
        if not raw or raw in {"—", "-", "n/a"}: continue
        path = PurePosixPath(raw)
        if _external_brief(raw, siblings) is not None:
            pass
        elif raw.startswith("../"):
            raise MigrationError("unsafe-declared-brief:" + task + ": brief " + raw + " for task " + task + " is outside the workspace")
        elif (path.is_absolute() or path.as_posix() != raw or "\\" in raw
                or any(part in {"", ".."} for part in raw.split("/"))
                or not raw.startswith(("tasks/", "points/") if schema.schema_of(files) in {"pre-3", "3", "4"} else ("tasks/",))
                or path.suffix != ".md"):
            raise MigrationError("unsafe-declared-brief:" + task)
        bindings[task] = raw
    return bindings

def _external_briefs(files):
    """The declared bindings into siblings: external, never required in the source tree or byte-compared."""
    siblings = _siblings(files)
    found = []
    for task, raw in sorted(_declared_briefs(files).items()):
        external = _external_brief(raw, siblings)
        if external is not None:
            found.append({"task": task, "path": raw, "sibling": siblings[external[0]]})
    return found

def _bind_external_briefs(plan, files):
    """Record the sibling bindings as `observed.external_briefs`, only when one exists, so other manifests keep their bytes."""
    external = _external_briefs(files)
    if external: plan["observed"]["external_briefs"] = external

def _observed_keys(observed):
    """The manifest's observed facts: the three keys, plus `external_briefs` only as a non-empty sorted binding list."""
    keys = {"bucket", "methodology", "classification"}
    if type(observed) is dict and "external_briefs" in observed:
        found = observed["external_briefs"]
        if (type(found) is not list or not found or any(type(entry) is not dict or set(entry) != {"task", "path", "sibling"}
                or any(type(value) is not str for value in entry.values()) for entry in found)
                or [entry["task"] for entry in found] != sorted({entry["task"] for entry in found})):
            raise MigrationError("invalid-observed-external-briefs")
        keys.add("external_briefs")
    _exact_keys(observed, keys, "observed")

def _brief_path(files, task, bindings, *, required=True):
    if task in bindings:
        path = bindings[task]
        if path not in files:
            if required: raise MigrationError("declared-brief-missing:" + task)
            return None
        return path
    # Retained layouts are fallback alternatives, only when exactly one exists.
    names = {"tasks/" + task + ".md", "tasks/" + task + "-brief.md", "tasks/" + task + "/brief.md"}
    names.update(path for path in files if path.startswith("tasks/" + task + "-")
                 and path.endswith(".md") and "/" not in path[len("tasks/"):])
    found = sorted(names.intersection(files))
    if len(found) != 1:
        if required or found: raise MigrationError("next-wave-brief-missing-or-ambiguous:" + task)
        return None
    return found[0]

def _current_fields(data):
    lines = [line for line in schema.unfenced_lines(schema.decode(data), strict=True)
             if not line.lstrip().startswith(">")]
    fields = task_fields("\n".join(lines))
    for line in lines:
        match = re.fullmatch(r"\s*(?:-\s*)?(Repository|Requires|Requirements base):\s*(.*?)\s*", line)
        if match:
            if match[1] in fields and fields[match[1]] != match[2]:
                raise MigrationError("conflicting-current-field:" + match[1])
            fields[match[1]] = match[2]
    return fields

def diagnose(files, context, catalog):
    """Pure diagnosis over supplied path->bytes, context, and validated catalog."""
    _validate_catalog(catalog)
    _validate_context(context)
    if type(files) is not dict or any(type(p) is not str or type(b) is not bytes for p, b in files.items()):
        raise MigrationError("invalid-file-map")
    for p in files:
        q = PurePosixPath(p)
        if q.is_absolute() or not p or q.as_posix() != p or any(part in {"", ".", ".."} for part in p.split("/")) or "\\" in p:
            raise MigrationError("unsafe-relative-path")
    roots = schema.root_files(files)
    if "board.md" in roots and "task-board.md" in roots:
        raise MigrationError("conflicting-root-board-carriers")
    for board_name in ("board.md", "task-board.md"):
        if board_name in roots:
            schema.unfenced_lines(schema.decode(roots[board_name]), strict=True)
    bucket = schema.schema_of(files)
    methodology = _supported_methodology(files, catalog["target_methodology"])
    board_name, board_quality, rows = _board_observation(files)
    state_by_id = {task: state for task, state in rows if task}
    if board_quality == "observed":
        for task in context["next_wave"]:
            if task not in state_by_id:
                raise MigrationError("next-wave-task-not-on-observed-board:" + task)
            if state_by_id[task] not in {"Draft", "Ready to run"}:
                raise MigrationError("next-wave-task-not-unstarted:" + task)
    requested = set(context["optional_requests"])
    selected_states = {"Draft", "Ready to run"}
    interrupted_states = {"Interrupted", "Checking"}
    started_states = {"In progress", "Blocked", "Waiting on owner"}
    active = any(state in selected_states | interrupted_states | started_states for state in state_by_id.values())
    lite_state = _lite_state(files) if bucket == "lite" else None
    if bucket == "lite" and lite_state in {"Ready", "running", "blocked"}:
        if context["next_wave"]: raise MigrationError("lite-next-wave-has-no-full-board")
        classification = "selected-active" if lite_state == "Ready" else "started"
    elif board_quality != "observed" or bucket == "unknown":
        classification = "unknown"
    elif any(state in interrupted_states for state in state_by_id.values()):
        classification = "interrupted"
    elif any(state in started_states for state in state_by_id.values()):
        classification = "started"
    elif any(state in selected_states for state in state_by_id.values()):
        classification = "selected-active"
    else:
        # Complete/Skipped remain board states; accepted closure needs separate
        # delivery/obligation evidence and is never inferred here.
        classification = "unknown"
    bindings = _declared_briefs(files)
    for task in context["next_wave"]:
        _brief_path(files, task, bindings)
    repository_fields = set()
    current_requirement_consumer = False
    for task, status in rows:
        if not task or status in {"Complete", "Skipped", "Unverifiable"}: continue
        path = _brief_path(files, task, bindings, required=task in context["next_wave"])
        if path is None: continue
        # Historical field names are observations for the structural adapter,
        # not a current target brief passed to the current readiness consumer.
        lines = [line for line in schema.unfenced_lines(schema.decode(files[path]), strict=True)
                 if not line.lstrip().startswith(">")]
        selected = [line for line in lines if re.match(r"^\s*(?:-\s*)?\*\*(?:Repository|Requires|Requirements base)(?:\*\*\s*:|:\*\*)", line)]
        fields = task_fields("\n".join(selected))
        for line in lines:
            match = re.fullmatch(r"\s*(?:-\s*)?(Repository|Requires|Requirements base):\s*(.*?)\s*", line)
            if match:
                if match[1] in fields and fields[match[1]] != match[2]: raise MigrationError("conflicting-current-field:" + match[1])
                fields[match[1]] = match[2]
        repository = fields.get("Repository", "").strip().strip("`")
        if repository and repository not in {"none", "n/a", "—"}: repository_fields.add(repository)
        for key in ("Requires", "Requirements base"):
            if re.search(r"(?:^|[/`\s])requirements-base(?:\.md)?(?:#|\b)", fields.get(key, "")):
                current_requirement_consumer = True
    provenance_by_family = {f: [] for f in FAMILIES}
    for item in catalog["provenance"]["items"]:
        ref = json.dumps([item["source"], item["heading"], item["index"]], ensure_ascii=False, separators=(",", ":"))
        provenance_by_family[item["family"]].append((ref, item))
    obligations, actions, manual, write_paths = [], [], [], []
    active_classifications = {"selected-active", "started", "interrupted"}
    family_apply = {"I": True, "P": classification in active_classifications, "S": bucket in {"pre-3", "3", "4", "lite"}, "A": bucket in {"pre-3", "3", "4", "lite"}, "R": classification in active_classifications, "B": bool(context["next_wave"]), "M": classification in active_classifications, "E": classification in active_classifications, "J": "J" in requested, "H": classification in active_classifications, "N": len(repository_fields) > 1, "Q": current_requirement_consumer, "W": "W" in requested, "O": "O" in requested, "V": classification in active_classifications, "Z": classification in active_classifications or bucket in {"pre-3", "3", "4", "lite"}}
    for rule in catalog["rules"]:
        f = rule["id"]
        applies = family_apply[f]
        if f == "N": applies = len(repository_fields) > 1
        if f == "Q": applies = current_requirement_consumer
        state = "not-applicable" if not applies else "unknown"
        if f == "S" and bucket == "5": state = "satisfied"
        for ref, item in provenance_by_family[f]:
            obligations.append({"id": ref, "family": f, "kind": rule["kind"], "state": state, "sources": [ref], "consumer": "installed compact migration route", "check": f, "evidence": []})
        if applies and state in {"unknown", "pending"}:
            manual.append({"id": f, "family": f, "state": state, "required": rule["kind"] == "required", "reason": "required current evidence or owner decision is not established by source facts"})
    if family_apply["R"]:
        for task, gap in _closed_receipt_gaps(files):
            manual.append({"id": "R:" + task, "family": "R", "state": "pending",
                           "required": True, "reason": "closed " + task + ": " + gap})
    # Only real structural transformations become write effects here. Other families
    # remain obligations/manual facts until their independent evidence is supplied.
    preview = dict(files)
    before_paths = dict(files)
    if bucket in {"pre-3", "3", "4", "lite"}:
        try:
            preview = _adapter_chain(files, methodology, context)
        except (MigrationError, ValueError, KeyError, TypeError) as exc:
            family_apply["S"] = True
            for row in obligations:
                if row["family"] == "S": row["state"] = "unknown"
            manual.append({"id": "S", "family": "S", "state": "unknown", "required": True, "reason": "structural adapter refused: " + str(exc)})
            preview = dict(files)
    changed = sorted(path for path in set(before_paths) | set(preview) if before_paths.get(path) != preview.get(path))
    if changed:
        effect_tuple = ("structural-adapter", tuple(changed), ("source inventory pinned", "exact adapter detected", "schema.verify passed"), None, "schema.adopt", ("target schema verified", "legacy snapshots preserved"))
        actions.append({"family": "S", "effect": effect_tuple[0], "paths": list(effect_tuple[1]), "preconditions": list(effect_tuple[2]), "consent_source": effect_tuple[3], "consumer": effect_tuple[4], "postconditions": list(effect_tuple[5])})
        write_paths.extend(changed)
    obligations.sort(key=lambda row: (FAMILIES.index(row["family"]), row["id"]))
    if family_apply["Z"]:
        paths = [name for name in ("history.md", "AGENTS.md") if name in preview]
        readme = files.get("README.md")
        if readme is not None and schema.METHODOLOGY_RE.search(schema.decode(readme)):
            paths.append("README.md")
        if paths:
            actions.append({"family": "Z", "effect": "candidate-marker-and-stamp", "paths": paths,
                            "preconditions": ["existing history carrier", "pre-stamp captures retained", "dated history order valid"],
                            "consent_source": None, "consumer": "installed candidate transition and post-stamp lint",
                            "postconditions": ["exact candidate event appended once", "methodology stamp follows event", "distinct post-stamp capture binds frozen candidate"]})
            write_paths.extend(paths)
    catalog_raw = _canonical(catalog)
    file_map_sha = _source_digest(files)
    plan = {"schema": PLAN_SCHEMA, "context": context, "target": context["target"], "catalog_sha256": _sha(catalog_raw), "tool_sha256": None, "install_sha256": None, "source": {"workspace": context["workspace"], "path": None, "files_sha256": file_map_sha, "inventory": None, "sha256": None}, "observed": {"bucket": bucket, "methodology": methodology, "classification": classification}, "obligations": obligations, "actions": actions, "manual": manual, "write_paths": sorted(set(write_paths)), "preserved_paths": sorted(files), "metrics": {"planned_legacy_actions": sum(row["state"] != "not-applicable" for row in obligations), "planned_selected_actions": None, "planned_actions_avoided": None, "files_read": len(files), "structural_transforms": 1 if changed else 0, "view_rebuilds": 0, "checks_executed": 0, "wall_ms": None}, "operation_id": None}
    plan["operation_id"] = _sha(_canonical({k: v for k, v in plan.items() if k != "operation_id"}))
    return plan

def _atomic(path, data, mode=0o600):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink(): raise MigrationError("unsafe-record-path")
    if path.exists() and path.read_bytes() == data:
        return
    fd, tmp = tempfile.mkstemp(prefix="." + path.name + ".", dir=str(path.parent))
    try:
        f = os.fdopen(fd, "wb")
        fd = None
        with f:
            f.write(data); f.flush()
            os.fchmod(f.fileno(), mode)
            os.fsync(f.fileno())
        os.replace(tmp, path)
        dfd = os.open(path.parent, os.O_RDONLY)
        try: os.fsync(dfd)
        finally: os.close(dfd)
    except BaseException:
        with contextlib.suppress(OSError): os.unlink(tmp)
        raise
    finally:
        if fd is not None:
            with contextlib.suppress(OSError): os.close(fd)

def _write_state(job, state):
    _atomic(Path(job) / "state.json", _canonical(state))

def _load_state_data(job):
    job = _absolute(str(job), "job", exists=True, directory=True)
    state = _read_json(job / "state.json")
    _exact_keys(state, {"schema", "operation_id", "operation", "phase", "source", "checkpoint", "candidate", "original_backup", "adopted_backup", "restore_stage", "source_sha256", "candidate_sha256", "checkpoint_sha256", "install_sha256", "catalog_sha256", "context_sha256", "boundary_sha256", "receipts"}, "job-state")
    if state["schema"] != JOB_SCHEMA:
        raise MigrationError("invalid-job-state")
    if type(state["operation_id"]) is not str or not re.fullmatch(r"[0-9a-f]{64}", state["operation_id"]):
        raise MigrationError("invalid-job-operation")
    if state["operation"] not in {"adopt", "restore"} or state["phase"] not in {"prepared", "verified", "adopt-intent", "original-backed-up", "candidate-promoted", "adopted", "restore-intent", "adopted-backed-up", "restored"}:
        raise MigrationError("invalid-job-phase")
    for key in ("source", "checkpoint", "candidate", "original_backup", "adopted_backup", "restore_stage"):
        _absolute(state[key], "job-path", exists=key == "checkpoint", directory=True)
    expected = {"checkpoint": job / "checkpoint", "candidate": job / "candidate-project" / "docs" / "plans" / Path(state["source"]).name,
                "original_backup": job / "original-backup", "adopted_backup": job / "adopted-backup", "restore_stage": job / "restore-stage"}
    for key, path in expected.items():
        if Path(state[key]) != path:
            raise MigrationError("invalid-designated-job-path:" + key)
    if Path(state["source"]).is_relative_to(job):
        raise MigrationError("source-inside-job")
    for key in ("source_sha256", "candidate_sha256", "checkpoint_sha256", "install_sha256", "catalog_sha256", "context_sha256", "boundary_sha256"):
        _hex(state[key], "state-" + key)
    if type(state["receipts"]) is not list:
        raise MigrationError("invalid-state-receipts")
    for ref in state["receipts"]:
        _exact_keys(ref, {"path", "sha256"}, "receipt-ref")
        if type(ref["path"]) is not str or not ref["path"] or Path(ref["path"]).is_absolute():
            raise MigrationError("invalid-receipt-path")
        _hex(ref["sha256"], "receipt-hash")
    return state

def _load_state(job):
    try:
        return _load_state_data(job)
    except (MigrationError, OSError, ValueError, KeyError, TypeError) as exc:
        raise PendingError("existing-job-state-conflict:" + str(exc)) from exc

@contextlib.contextmanager
def _parent_lock(source):
    source = Path(source)
    parent = source.parent.resolve(strict=True)
    name = ".tackle-migrate-" + source.name + ".lock"
    path = parent / name
    if path.is_symlink() or (path.exists() and not stat.S_ISREG(path.lstat().st_mode)):
        raise MigrationError("unsafe-parent-lock")
    fd = os.open(path, os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as exc:
        os.close(fd)
        raise PendingError("migration-busy") from exc
    try: yield fd
    finally:
        fcntl.flock(fd, fcntl.LOCK_UN); os.close(fd)

def _safe_relative(rel):
    if (type(rel) is not str or not rel or "\\" in rel or PurePosixPath(rel).is_absolute()
            or PurePosixPath(rel).as_posix() != rel or any(part in {"", ".", ".."} for part in rel.split("/"))):
        raise MigrationError("unsafe-materialization-path:" + str(rel))

def _materialize_plan(files, inventory):
    """Validate every path, payload, link and ancestor before the first effect."""
    kinds = {}
    for rel, data in files.items():
        _safe_relative(rel)
        if type(data) is not bytes:
            raise MigrationError("invalid-materialization-payload:" + rel)
        kinds[rel] = "file"
    for rel, meta in inventory.items():
        _safe_relative(rel)
        if type(meta) is not dict or meta.get("type") not in {"file", "directory", "symlink"}:
            raise MigrationError("invalid-materialization-entry:" + rel)
        if meta["type"] == "file":
            if rel not in files or _sha(files[rel]) != meta.get("sha256"):
                raise MigrationError("materialization-payload-mismatch:" + rel)
        elif rel in files:
            raise MigrationError("materialization-collision:" + rel)
        if type(meta.get("mode")) is not int or not 0 <= meta["mode"] <= 0o7777:
            raise MigrationError("invalid-materialization-entry:" + rel)
        _admitted_mode(meta["mode"], rel)
        if meta["type"] == "symlink":
            if type(meta.get("target")) is not str:
                raise MigrationError("invalid-materialization-entry:" + rel)
            _checked_utf8(meta["target"], rel)
        kinds[rel] = meta["type"]
    for rel, kind in kinds.items():
        parts = rel.split("/")
        for depth in range(1, len(parts)):
            if kinds.get("/".join(parts[:depth])) in {"file", "symlink"}:
                raise MigrationError("materialization-collision:" + rel)
    for rel in list(kinds):
        parts = rel.split("/")
        for depth in range(1, len(parts)):
            kinds.setdefault("/".join(parts[:depth]), "directory")
    return kinds

def _open_parent(root):
    try:
        return _open_chain(root.parent)
    except FileNotFoundError as exc:
        raise MigrationError("missing-materialization-parent:" + str(root)) from exc
    except OSError as exc:
        raise MigrationError("unsafe-materialization-parent:" + str(root)) from exc

def _create_file(dir_fd, name, rel, data, mode):
    fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | _NOFOLLOW, 0o600, dir_fd=dir_fd)
    with os.fdopen(fd, "wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
        os.fchmod(stream.fileno(), mode)

def _create_link(dir_fd, name, rel, target, mode):
    os.symlink(target, name, dir_fd=dir_fd)
    if stat.S_IMODE(os.stat(name, dir_fd=dir_fd, follow_symlinks=False).st_mode) == mode:
        return
    # Only a no-follow chmod is ever issued, so a changed mode cannot reach the target.
    if os.chmod not in os.supports_follow_symlinks:
        raise MigrationError("unsupported-link-mode:" + rel)
    try:
        os.chmod(name, mode, dir_fd=dir_fd, follow_symlinks=False)
    except (NotImplementedError, OSError) as exc:
        raise MigrationError("unsupported-link-mode:" + rel) from exc

def _materialize(files, root, inventory=None):
    root = Path(root) if Path(root).is_absolute() else Path.cwd() / root
    inventory = inventory or {}
    kinds = _materialize_plan(files, inventory)
    parent = _open_parent(root)
    try:
        os.mkdir(root.name, 0o755, dir_fd=parent)
        top = os.open(root.name, os.O_RDONLY | _DIRECTORY | _NOFOLLOW, dir_fd=parent)
    finally:
        os.close(parent)
    opened = {"": top}
    try:
        for rel in sorted(kinds, key=lambda item: item.count("/")):
            if kinds[rel] != "directory":
                continue
            head, _, name = rel.rpartition("/")
            os.mkdir(name, 0o755, dir_fd=opened[head])
            opened[rel] = os.open(name, os.O_RDONLY | _DIRECTORY | _NOFOLLOW, dir_fd=opened[head])
        for rel in sorted(kinds):
            if kinds[rel] == "directory":
                continue
            head, _, name = rel.rpartition("/")
            meta = inventory.get(rel, {})
            if kinds[rel] == "file":
                _create_file(opened[head], name, rel, files[rel], meta.get("mode", 0o644))
            else:
                _create_link(opened[head], name, rel, meta["target"], meta["mode"])
        for rel in sorted(inventory, key=lambda item: item.count("/"), reverse=True):
            if inventory[rel]["type"] == "directory":
                os.fchmod(opened[rel], inventory[rel]["mode"])
        os.fsync(top)
    finally:
        for fd in opened.values():
            os.close(fd)

def _copy_bytes(source, dest):
    tree = _tree(source)
    _materialize(tree.files, dest, tree.inventory)
    if _inventory_sha(_inventory(dest)) != _inventory_sha(tree.inventory):
        raise MigrationError("copy-inventory-mismatch")
    return tree.files

def _project_directories(directories, files, bucket, id_map=None):
    """Mirror this actual adoption's path map and legacy snapshot for directory and link metadata."""
    prefix = "legacy-" + bucket
    if prefix in directories:
        raise MigrationError("snapshot-directory-collision:" + prefix)
    projected = {}

    def claim(path, meta):
        if path in files:
            raise MigrationError("directory-file-collision:" + path)
        if path in projected:
            raise MigrationError("directory-target-collision:" + path)
        projected[path] = dict(meta)

    for path, meta in directories.items():
        if schema.is_legacy_path(path):
            claim(path, meta)
    claim(prefix, {"type": "directory", "mode": 0o755, "sha256": None})
    for path, meta in directories.items():
        if schema.is_legacy_path(path):
            continue
        target = step_3_to_4._path_target(path, id_map).rstrip("/") if bucket == "3" else path
        claim(target, meta)
        claim(prefix + "/" + path, meta)
    return projected

def _transformed_inventory(before, after, original_inventory, directories):
    old_by_hash = {}
    for path, meta in original_inventory.items():
        if meta["type"] == "file": old_by_hash.setdefault(meta["sha256"], []).append(meta["mode"])
    result = {}
    for path, meta in directories.items():
        result[path] = dict(meta)
    for path, data in after.items():
        if path in result:
            raise MigrationError("directory-file-collision:" + path)
        if path in original_inventory and original_inventory[path]["type"] == "file" and before.get(path) == data:
            mode = original_inventory[path]["mode"]
        elif path.startswith("legacy-") and "/" in path:
            old = path.split("/", 1)[1]
            mode = original_inventory.get(old, {}).get("mode", 0o644)
        else:
            matches = old_by_hash.get(_sha(data), [])
            mode = matches[0] if len(set(matches)) == 1 and matches else 0o644
        result[path] = {"type": "file", "mode": mode, "sha256": _sha(data)}
        parts = PurePosixPath(path).parts[:-1]
        for index in range(1, len(parts) + 1):
            directory = PurePosixPath(*parts[:index]).as_posix()
            result.setdefault(directory, {"type": "directory", "mode": original_inventory.get(directory, {}).get("mode", 0o755), "sha256": None})
    return result

def _fsync_dir(path):
    fd = os.open(Path(path), os.O_RDONLY)
    try: os.fsync(fd)
    finally: os.close(fd)

_HELD_CONTEXT_LOCKS = set()

@contextlib.contextmanager
def _context_lock(path, *, required=False):
    """Hold an existing Context inode; absence never creates source authority."""
    lock = Path(path) / ".context-lock"
    try: observed = lock.lstat()
    except FileNotFoundError:
        if required: raise PendingError("context-writer-lock-unavailable")
        yield
        return
    if not stat.S_ISREG(observed.st_mode): raise PendingError("unsafe-context-lock")
    identity = (observed.st_dev, observed.st_ino)
    # Internal nested helpers share the descriptor already held by this process.
    if identity in _HELD_CONTEXT_LOCKS:
        yield
        return
    fd = os.open(lock, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    try:
        actual = os.fstat(fd)
        if (actual.st_dev, actual.st_ino) != identity or not stat.S_ISREG(actual.st_mode):
            raise PendingError("context-lock-replaced")
        try: fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc: raise PendingError("migration-busy") from exc
        _HELD_CONTEXT_LOCKS.add(identity)
        try:
            yield
            current = lock.lstat() if lock.exists() else None
            # A cutover can move this inode to its designated backup, so the
            # carrier check is made before every effect, not at release.
            if current is not None and not stat.S_ISREG(current.st_mode):
                raise PendingError("context-lock-carrier-changed")
        finally: _HELD_CONTEXT_LOCKS.remove(identity)
    finally:
        with contextlib.suppress(OSError): fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)

@contextlib.contextmanager
def _existing_context_locks(*paths):
    """Retain every existing carrier lock in the declared source/stage order."""
    with contextlib.ExitStack() as stack:
        seen = set()
        for path in paths:
            carrier = Path(path)
            if carrier in seen: continue
            seen.add(carrier)
            if carrier.is_symlink(): raise PendingError("aliased-lock-carrier")
            if carrier.exists(): stack.enter_context(_context_lock(carrier))
        yield

def _adapter_chain(files, source_methodology, context, *, directories=None):
    result = dict(files)
    directory_state = None if directories is None else {path: dict(meta) for path, meta in directories.items()}
    bucket = schema.schema_of(result)
    ctx = {"methodology": source_methodology, "date": context["date"],
           "run_id": context["run_id"], "workspace": context["workspace"]}
    if bucket == "pre-3":
        if not step_pre3_to_3.detect(result): raise MigrationError("pre3-detection-conflict")
        next_files, _ = schema.adopt(result, ctx, step_pre3_to_3.transform)
        checked = step_pre3_to_3.verify(schema.workspace_files(result), schema.workspace_files(next_files))
        if checked.get("errors"): raise MigrationError("pre3-verify:" + ";".join(checked["errors"]))
        if directory_state is not None:
            directory_state = _project_directories(directory_state, next_files, "pre-3")
        result = next_files; bucket = schema.schema_of(result)
    if bucket == "3":
        if not step_3_to_4.detect(result): raise MigrationError("schema3-detection-conflict")
        next_files, id_map = schema.adopt(result, ctx, step_3_to_4.transform)
        checked = step_3_to_4.verify(schema.workspace_files(result), schema.workspace_files(next_files))
        if checked.get("errors"): raise MigrationError("schema3-verify:" + ";".join(checked["errors"]))
        if directory_state is not None:
            directory_state = _project_directories(directory_state, next_files, "3", id_map)
        result = next_files; bucket = schema.schema_of(result)
    if bucket == "4":
        if not step_4_to_5.detect(result): raise MigrationError("schema4-detection-conflict")
        next_files, _ = schema.adopt(result, ctx, step_4_to_5.transform)
        checked = step_4_to_5.verify(schema.workspace_files(result), schema.workspace_files(next_files))
        if checked.get("errors"): raise MigrationError("schema4-verify:" + ";".join(checked["errors"]))
        if directory_state is not None:
            directory_state = _project_directories(directory_state, next_files, "4")
        result = next_files; bucket = schema.schema_of(result)
    if bucket == "lite":
        for old, new in (("log.md", "history.md"), ("log-archive.md", "history-archive.md"), ("usage.md", "resource-usage.md")):
            if old in result:
                if new in result: raise MigrationError("lite-path-collision:" + new)
                result[new] = result.pop(old)
    if bucket not in {"5", "lite"}:
        raise MigrationError("unsupported-source-bucket:" + bucket)
    if directories is not None:
        directories.clear(); directories.update(directory_state)
    return result

def _manifest(path, *, allow_source_missing=False):
    m = _read_json(_absolute(str(path), "manifest", exists=True, directory=False))
    plan_keys = {"schema", "context", "target", "catalog_sha256", "tool_sha256", "install_sha256", "source", "observed", "obligations", "actions", "manual", "write_paths", "preserved_paths", "metrics", "operation_id"}
    _exact_keys(m, plan_keys, "manifest")
    if m["schema"] != PLAN_SCHEMA or type(m["operation_id"]) is not str or not re.fullmatch(r"[0-9a-f]{64}", m["operation_id"]):
        raise MigrationError("invalid-manifest")
    if m["operation_id"] != _sha(_canonical({k: v for k, v in m.items() if k != "operation_id"})):
        raise MigrationError("manifest-operation-id-mismatch")
    _validate_context(m["context"])
    _hex(m["catalog_sha256"], "catalog-hash"); _hex(m["tool_sha256"], "tool-hash"); _hex(m["install_sha256"], "install-hash")
    _exact_keys(m["source"], {"workspace", "path", "files_sha256", "inventory", "sha256"}, "manifest-source")
    if type(m["source"]["workspace"]) is not str or m["source"]["workspace"] != m["context"]["workspace"]:
        raise MigrationError("source-context-mismatch")
    _absolute(m["source"]["path"], "source", exists=not allow_source_missing, directory=True)
    if Path(m["source"]["path"]).name != m["context"]["workspace"]:
        raise MigrationError("source-context-mismatch")
    _hex(m["source"]["files_sha256"], "file-map-hash"); _hex(m["source"]["sha256"], "source-inventory-hash")
    inventory = _validate_inventory(m["source"]["inventory"], "source")
    if _inventory_sha(inventory) != m["source"]["sha256"]:
        raise MigrationError("manifest-source-inventory-hash-mismatch")
    _observed_keys(m["observed"])
    if m["observed"]["bucket"] not in {"pre-3", "3", "4", "5", "lite", "unknown"} or m["observed"]["classification"] not in {"selected-active", "started", "interrupted", "accepted-closed", "unknown"} or (m["observed"]["methodology"] is not None and type(m["observed"]["methodology"]) is not str):
        raise MigrationError("invalid-observed-facts")
    for row in m["obligations"]:
        _exact_keys(row, {"id", "family", "kind", "state", "sources", "consumer", "check", "evidence"}, "obligation")
        if row["family"] not in FAMILIES or row["kind"] not in {"required", "optional"} or row["state"] not in {"satisfied", "pending", "not-applicable", "unknown"} or type(row["id"]) is not str or type(row["sources"]) is not list or type(row["evidence"]) is not list:
            raise MigrationError("invalid-obligation")
        if type(row["consumer"]) is not str or type(row["check"]) is not str or any(type(ref) is not str for ref in row["sources"]):
            raise MigrationError("invalid-obligation-values")
    for row in m["actions"]:
        _exact_keys(row, {"family", "effect", "paths", "preconditions", "consent_source", "consumer", "postconditions"}, "action")
        if row["family"] not in FAMILIES or type(row["effect"]) is not str or type(row["paths"]) is not list or type(row["preconditions"]) is not list or type(row["postconditions"]) is not list:
            raise MigrationError("invalid-action")
    return m

def _cmd_diagnose(args):
    root = _absolute(args.workspace, "workspace", exists=True, directory=True)
    if args.target != "10.11.0": raise MigrationError("unsupported-target")
    context = _read_json(_absolute(args.context, "context", exists=True, directory=False))
    catalog_path = Path(__file__).resolve().parents[2] / "references" / "guides" / CATALOG_NAME
    catalog = _validate_catalog(_read_json(catalog_path))
    tree = _tree(root)
    if context.get("workspace") != root.name: raise MigrationError("workspace-context-mismatch")
    plan = diagnose(tree.files, context, catalog)
    entries = tree.inventory
    plan["source"]["path"] = str(root)
    plan["source"]["inventory"] = entries
    plan["source"]["sha256"] = _inventory_sha(entries)
    plan["tool_sha256"] = _sha(Path(__file__).read_bytes())
    plan["install_sha256"] = _install_identity(Path(__file__).resolve().parents[2])
    _bind_external_briefs(plan, tree.files)
    plan["operation_id"] = _sha(_canonical({k: v for k, v in plan.items() if k != "operation_id"}))
    output = _absolute(args.output, "output", exists=False)
    if output.exists() or output.is_symlink(): raise MigrationError("output-must-be-new-absolute")
    _absolute(str(output.parent), "output-parent", exists=True, directory=True)
    if output.is_relative_to(root):
        raise MigrationError("output-must-be-external")
    sidecar = output.with_suffix(".lint.json")
    if sidecar.exists() or sidecar.is_symlink(): raise MigrationError("lint-preflight-must-be-new")
    report = _lint_preflight(root, tree, plan)
    _atomic(output, _canonical(plan))
    fd = os.open(sidecar, os.O_WRONLY | os.O_CREAT | os.O_EXCL | _NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(_canonical(report)); stream.flush(); os.fsync(stream.fileno())
    failed = ",".join(str(row["row"]) for row in report["rows"] if row["verdict"] == "FAIL") or "none"
    errors = ",".join(str(row["row"]) for row in report["rows"] if row["verdict"] == "ERROR") or "none"
    message = ("compact:lint-preflight advisory, verify remains the gate: FAIL rows " + failed
               + "; ERROR rows " + errors + ": " + str(sidecar))
    if any(row["row"] == 16 and row["verdict"] == "FAIL" and "terminal before start" in row["stdout"] for row in report["rows"]):
        message += "; row 16 terminal before start: record.py kind reconcile repairs an orphan terminal"
    gaps = [row for row in plan["manual"] if row["id"].startswith("R:")]
    if gaps:
        message += "; closed receipts pending: " + ", ".join(
            row["id"][2:] + " " + row["reason"].split(": ", 1)[1] for row in gaps)
    print(message, file=sys.stderr)
    return 0

def _mirror_citations(source, workspace):
    source = Path(source); workspace = Path(workspace)
    if source.parent.name != "plans" or source.parent.parent.name != "docs":
        return []
    project = source.parents[2]; target = workspace.parents[2]
    paths = set()
    plan_data = None
    try:
        workspace_fd = _open_chain(workspace)
    except OSError:
        return []
    try:
        for group in ("root", "tasks"):
            if group == "tasks":
                if plan_data is not None and plan_data.splitlines()[:1] == [b"Gate: Lite"]:
                    break
                try:
                    carrier_fd = os.open("tasks", os.O_RDONLY | _DIRECTORY | _NOFOLLOW | os.O_NONBLOCK,
                                         dir_fd=workspace_fd)
                except OSError:
                    continue
                names = sorted(name for name in os.listdir(carrier_fd)
                               if not name.startswith(".") and name.endswith(".md"))
            else:
                carrier_fd = workspace_fd
                names = ("plan.md", "reference.md")
            try:
                for name in names:
                    try:
                        child = os.open(name, os.O_RDONLY | _NOFOLLOW | os.O_NONBLOCK, dir_fd=carrier_fd)
                    except OSError:
                        continue
                    try:
                        if not stat.S_ISREG(os.fstat(child).st_mode):
                            continue
                        with os.fdopen(child, "rb", closefd=False) as stream:
                            data = stream.read()
                    finally:
                        os.close(child)
                    if group == "root" and name == "plan.md":
                        plan_data = data
                    text = data.decode("utf-8", "replace")
                    paths.update(re.findall(r'([A-Za-z0-9_/.-]+\.[a-z]+):[0-9]+(?:-[0-9]+)? — "[^"\n]+"', text))
            finally:
                if group == "tasks":
                    os.close(carrier_fd)
    finally:
        os.close(workspace_fd)
    mirrored = []
    for rel in sorted(paths):
        try:
            _safe_relative(rel)
        except MigrationError:
            continue
        if rel.startswith("docs/plans/"):
            continue
        data = _project_bytes(project, rel)
        if data is None:
            continue
        _place_mirror(target, rel, data, 0o600, "mirrored-citation-conflict:")
        mirrored.append({"project_path": rel, "sha256": _sha(data)})
    copied = {name: data for name in ("AGENTS.md", "task-board.md", "plan.md")
              if (data := _project_bytes(workspace, name)) is not None}
    for rel in _sibling_inputs(copied, source.name):
        data = _project_bytes(project, rel)
        if data is None:
            continue
        _place_mirror(target, rel, data, 0o400, "mirrored-sibling-conflict:")
        mirrored.append({"project_path": rel, "sha256": _sha(data)})
    return mirrored


def _project_bytes(root, rel):
    """A regular file under root, opened without following a link at any component; None when absent."""
    parts = rel.split("/")
    fd = _open_chain(Path(root))
    try:
        try:
            for part in parts[:-1]:
                child = os.open(part, os.O_RDONLY | _DIRECTORY | _NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
                os.close(fd); fd = child
            child = os.open(parts[-1], os.O_RDONLY | _NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
        except OSError:
            return None
        try:
            if not stat.S_ISREG(os.fstat(child).st_mode):
                return None
            with os.fdopen(child, "rb", closefd=False) as stream:
                return stream.read()
        finally:
            os.close(child)
    finally:
        os.close(fd)


def _place_mirror(target, rel, data, mode, conflict):
    parts = rel.split("/")
    fd = _open_chain(target)
    try:
        try:
            for part in parts[:-1]:
                try:
                    os.mkdir(part, dir_fd=fd)
                except FileExistsError:
                    pass
                child = os.open(part, os.O_RDONLY | _DIRECTORY | _NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
                os.close(fd); fd = child
            try:
                _create_file(fd, parts[-1], rel, data, mode)
            except FileExistsError:
                child = os.open(parts[-1], os.O_RDONLY | _NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
                try:
                    with os.fdopen(child, "rb", closefd=False) as stream:
                        same = stat.S_ISREG(os.fstat(child).st_mode) and stream.read() == data
                finally:
                    os.close(child)
                if not same:
                    raise PendingError(conflict + rel)
        except OSError as exc:
            raise PendingError(conflict + rel) from exc
    finally:
        os.close(fd)


def _sibling_inputs(files, workspace_name):
    """Project paths lint row 2 reads from declared siblings: each sibling board and each sibling brief this board names."""
    siblings = {name: slug for name, slug in _siblings(files).items() if name != workspace_name}
    paths = {"docs/plans/" + name + "/task-board.md" for name in siblings}
    try:
        bindings = _declared_briefs(files)
    except MigrationError:
        bindings = {}
    for raw in bindings.values():
        external = _external_brief(raw, siblings)
        if external is not None:
            paths.add("docs/plans/%s/tasks/%s" % external)
    return sorted(paths)


def _is_sibling_input(rel, siblings):
    parts = rel.split("/")
    return (len(parts) in {4, 5} and parts[:2] == ["docs", "plans"] and parts[2] in siblings
            and (parts[3:] == ["task-board.md"] or (len(parts) == 5 and parts[3] == "tasks" and parts[4].endswith(".md"))))


def _job_siblings(job):
    """Declared sibling folder names of the job's immutable checkpoint, excluding the workspace's own name."""
    state = _read_json(Path(job) / "state.json")
    checkpoint = Path(state["checkpoint"])
    files = {name: data for name in ("AGENTS.md", "task-board.md", "plan.md")
             if (data := _project_bytes(checkpoint, name)) is not None}
    return {name for name in _siblings(files) if name != Path(state["source"]).name}


def _validate_mirror(entry, cwd, stage, siblings=None):
    rel = entry.get("project_path") if type(entry) is dict else None
    try:
        if siblings is None:
            siblings = _job_siblings(Path(cwd).parent)
        if type(entry) is not dict or set(entry) != {"project_path", "sha256"}:
            raise ValueError
        _safe_relative(rel)
        if (rel.startswith("docs/plans/") and not _is_sibling_input(rel, siblings)) or not re.fullmatch(r"[0-9a-f]{64}", entry["sha256"]):
            raise ValueError
        data = _project_bytes(cwd, rel)
        if data is None:
            raise ValueError
        if _sha(data) != entry["sha256"]:
            raise ValueError
    except (MigrationError, OSError, TypeError, ValueError) as exc:
        raise PendingError("mirrored-citation-drift:" + stage + ":" + str(rel)) from exc


def _recheck_mirrors(job):
    siblings = _job_siblings(job)
    project = Path(_read_json(Path(job) / "state.json")["source"]).parents[2]
    for name, stage, project_dir in (("source-capture.json", "source-diagnostic", "source-project"),
                                     ("pre-stamp.json", "pre-stamp", "candidate-project"),
                                     ("post-stamp.json", "post-stamp", "candidate-project"),
                                     ("restore-diagnostic.json", "restore-diagnostic", "restore-diagnostic-project")):
        path = Path(job) / "receipts" / name
        if not path.exists() and not path.is_symlink():
            continue
        capture = _read_json(path)
        cwd = Path(job) / project_dir
        if capture.get("stage") != stage or capture.get("cwd") != str(cwd) or type(capture.get("mirrored")) is not list:
            raise PendingError("native-capture-binding-conflict:" + stage)
        for entry in capture["mirrored"]:
            _validate_mirror(entry, cwd, stage, siblings)
            if _is_sibling_input(entry["project_path"], siblings):
                data = _project_bytes(project, entry["project_path"])
                if data is None or _sha(data) != entry["sha256"]:
                    raise PendingError("mirrored-sibling-drift:" + stage + ":" + entry["project_path"])


def _lint_preflight(root, tree, plan):
    report = {"schema": "tackle-migration-lint-preflight/1", "operation_id": plan["operation_id"],
              "source_sha256": plan["source"]["sha256"], "workspace": str(root), "skipped": None, "rows": [], "mirrored": []}
    if plan["observed"]["bucket"] not in {"5", "lite"}:
        report["skipped"] = "structure-requires-migration"
        return report
    install = Path(__file__).resolve().parents[2]
    script = install / "scripts" / "lint.py"
    temporary = Path(os.path.realpath(tempfile.mkdtemp()))
    try:
        parent = temporary / "docs" / "plans"
        parent.mkdir(parents=True)
        workspace = parent / root.name
        _materialize(tree.files, workspace, tree.inventory)
        report["mirrored"] = _mirror_citations(root, workspace)
        before = _inventory_sha(_inventory(workspace))
        for row in range(1, 22):
            argv = [sys.executable, "-I", str(script), "--row", str(row), root.name]
            stdout, stderr, child_exit, child_signal, timed_out, launch_error, _, _, _ = _run_lint_row(argv, temporary)
            stable = before == _inventory_sha(_inventory(workspace)) and _install_identity(install) == plan["install_sha256"]
            record = {"child_exit": child_exit, "signal": child_signal, "timeout": timed_out,
                      "launch_error": launch_error, "inputs_stable": stable, "artifacts_present": True}
            report["rows"].append({"row": row, "argv": argv, "child_exit": child_exit, "signal": child_signal,
                                   "timeout": timed_out, "launch_error": launch_error, "inputs_stable": stable,
                                   "verdict": lint_verdict(row, record, stdout, stderr),
                                   "stdout": stdout.decode("utf-8", "replace"), "stdout_sha256": _sha(stdout),
                                   "stderr": stderr.decode("utf-8", "replace"), "stderr_sha256": _sha(stderr)})
    finally:
        # The copied inventory can contain non-writable directories. Open only
        # real directories in the owned tree and restore owner access before
        # rmtree, without following copied symlinks into the source.
        for _, directories, _, parent_fd in os.fwalk(temporary, topdown=True, follow_symlinks=False):
            for name in directories:
                info = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
                if not stat.S_ISDIR(info.st_mode):
                    continue
                child_fd = os.open(name, os.O_RDONLY | _DIRECTORY | _NOFOLLOW, dir_fd=parent_fd)
                try:
                    os.fchmod(child_fd, stat.S_IMODE(info.st_mode) | 0o700)
                finally:
                    os.close(child_fd)
        shutil.rmtree(temporary)
    return report

def _install_identity(root):
    root = Path(root)
    if root.is_symlink() or not root.is_dir(): raise MigrationError("invalid-install-root")
    required = ("SKILL.md", "scripts/migrate/compact.py", "scripts/migrate/schema.py",
                "scripts/migrate/step_pre3_to_3.py", "scripts/migrate/step_3_to_4.py", "scripts/migrate/step_4_to_5.py",
                "scripts/context_bundle.py", "scripts/lint_runner.py", "scripts/lint.py", "scripts/decompose_check.py",
                "references/guides/run-card.md", "references/guides/plan-card.md",
                "references/guides/migrate.md", "references/guides/migration-catalog.json", "references/retro.tmpl.md")
    for name in required:
        resource = root / name
        if resource.is_symlink() or not resource.is_file():
            raise MigrationError("missing-required-installed-resource:" + name)
    selected = {"SKILL.md": (root / "SKILL.md").read_bytes()}
    for area in ("references", "scripts"):
        base = root / area
        if base.is_symlink() or not base.is_dir(): raise MigrationError("incomplete-install-artifact")
        for path in sorted(base.rglob("*")):
            if path.is_symlink(): raise MigrationError("aliased-install-resource")
            if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc":
                selected[path.relative_to(root).as_posix()] = path.read_bytes()
    return _source_digest(selected)

def _neighbor_sentinel(source):
    source = Path(source)
    result = {}
    fd = _open_chain(source.parent)
    try:
        for name in sorted(os.listdir(fd)):
            if name.startswith(".") or name == source.name:
                continue
            info = os.stat(name, dir_fd=fd, follow_symlinks=False)
            if stat.S_ISLNK(info.st_mode):
                result[name] = "link:" + os.readlink(name, dir_fd=fd)
            elif stat.S_ISDIR(info.st_mode):
                child = _open_entry(fd, name, info, name, _DIRECTORY)
                try:
                    files, entries = {}, {}
                    _scan_dir(child, "", files, entries)
                    result[name] = _inventory_sha(entries)
                finally:
                    os.close(child)
            elif stat.S_ISREG(info.st_mode):
                child = _open_entry(fd, name, info, name, 0)
                with os.fdopen(child, "rb") as stream:
                    result[name] = _sha(stream.read())
            else:
                result[name] = ("fifo" if stat.S_ISFIFO(info.st_mode) else
                                "socket" if stat.S_ISSOCK(info.st_mode) else
                                "character-device" if stat.S_ISCHR(info.st_mode) else
                                "block-device" if stat.S_ISBLK(info.st_mode) else "unknown")
    finally:
        os.close(fd)
    return result


def _selection(manifest, files, neighbors):
    names = {"task-board.md", "board.md", "AGENTS.md", "README.md", "history.md",
             "history-archive.md", "log.md", "log-archive.md", "usage.md", "resource-usage.md",
             "resource-usage.telemetry.jsonl", "usage.telemetry.jsonl",
             "design-contract.md", "decisions.md"}
    carriers = {path: _sha(data) for path, data in sorted(files.items())
                if path in names or path.startswith(("tasks/", "points/", "reports/", "history/", "history-archive/"))}
    bindings = _declared_briefs(files)
    _, _, rows = _board_observation(files)
    paths = {}
    for task, _ in rows:
        if not task:
            continue
        path = _brief_path(files, task, bindings, required=False)
        if path is None:
            candidates = [name for name in files if re.fullmatch(
                r"points/" + re.escape(task) + r"(?:-[^/]*)?\.md", name)]
            if len(candidates) == 1:
                path = candidates[0]
        if path is not None:
            paths[task] = path
    discovered = {}
    for path, data in sorted(files.items()):
        match = re.fullmatch(r"(?:tasks|points)/([^/]+)\.md|tasks/([^/]+)/brief\.md", path)
        if not match or path in paths.values() or path in bindings.values():
            continue
        name = match.group(1) or match.group(2)
        try:
            heading = None
            for line in schema.decode(data).split("\n"):
                stripped = line.strip()
                if not stripped or stripped.startswith("<a id="):
                    continue
                heading = re.match(r"^#\s*(?:(?:Task|Point)\s+)?(" + schema.ID_RE + r")", line)
                break
        except UnicodeDecodeError:
            continue
        task = heading.group(1) if heading else name.removesuffix("-brief")
        if not re.fullmatch(schema.ID_RE, task) or task in paths or task in bindings:
            continue
        if name != task and not name.startswith(task + "-"):
            continue
        discovered.setdefault(task, []).append(path)
    paths.update((task, candidates[0]) for task, candidates in discovered.items() if len(candidates) == 1)
    procedure = {}
    for task, path in sorted(paths.items()):
        lines = schema.unfenced_lines(schema.decode(files[path]), strict=True)
        values = [m.group(1) for line in lines if not line.lstrip().startswith(">")
                  for m in [re.match(r"^\s*(?:-\s*)?\*\*Procedure revision(?:\*\*\s*:|:\*\*)\s*(.*?)\s*$", line)]
                  if m]
        if len(values) > 1:
            raise MigrationError("ambiguous-procedure-revision:" + task)
        procedure[task] = values[0] if values else None
    return {"schema": "tackle-migration-selection/1", "source_path": manifest["source"]["path"],
            "source_sha256": manifest["source"]["sha256"], "files_sha256": manifest["source"]["files_sha256"],
            "bucket": manifest["observed"]["bucket"], "methodology": manifest["observed"]["methodology"],
            "install_sha256": manifest["install_sha256"], "catalog_sha256": manifest["catalog_sha256"],
            "carriers": carriers, "procedure": procedure,
            "diagnostic": "The source diagnostic is the installed one captured by verify on the frozen source copy; a pinned-revision diagnostic is not available to the installed route.",
            "neighbors": neighbors}


def _lifecycle_command():
    template = (Path(__file__).resolve().parents[2] / "references/retro.tmpl.md").read_bytes()
    text = template.decode("utf-8")
    prefix = "| **Lifecycle coverage** | `"
    if text.count(prefix) != 1:
        raise MigrationError("invalid-lifecycle-template")
    command = text.split(prefix, 1)[1].split("`", 1)[0].encode("utf-8")
    return template, command


def _lifecycle_verdict(result, stdout, stderr):
    pattern = rb"tokens (?:[0-9]+/[0-9]+ \([0-9]+%\)|0/N \(0%\))\nduration (?:[0-9]+/[0-9]+ \([0-9]+%\)|0/N \(0%\))\n"
    return ("PASS" if result["exit"] == 0 and not result["signal"] and not result["timeout"]
            and not result["launch_error"] and not stderr and re.fullmatch(pattern, stdout)
            and result["workspace_sha256_before"] == result["workspace_sha256_after"] else "ERROR")


def _capture_lifecycle(job, state, candidate):
    prefix = "receipts/post-stamp/lifecycle-coverage"
    names = [prefix + suffix for suffix in (".sh", "-stdout.bin", "-stderr.bin", "-result.json")]
    existing = [(Path(job) / name).exists() for name in names]
    if any(existing):
        if not all(existing):
            raise PendingError("lifecycle-incomplete-evidence")
        for name in names:
            _record_ref(job, state, name)
        result = _read_json(Path(job) / names[-1])
        template, command = _lifecycle_command()
        if (result.get("schema") != "tackle-migration-lifecycle/1"
                or result.get("argv") != ["sh", "-c", command.decode("utf-8")]
                or result.get("cwd") != str(candidate)
                or result.get("template_sha256") != _sha(template)
                or result.get("command_sha256") != _sha(command)
                or result.get("install_sha256") != state["install_sha256"]
                or result.get("workspace_sha256_before") != state["candidate_sha256"]
                or (Path(job) / names[0]).read_bytes() != command
                or result.get("stdout") != _ref(job, names[1]) or result.get("stderr") != _ref(job, names[2])
                or result.get("verdict") != _lifecycle_verdict(result, (Path(job) / names[1]).read_bytes(),
                                                               (Path(job) / names[2]).read_bytes())):
            raise PendingError("lifecycle-binding-conflict")
        return
    template, command = _lifecycle_command()
    before = _inventory_sha(_inventory(candidate))
    argv = ["sh", "-c", command.decode("utf-8")]
    stdout, stderr, exit_code, child_signal, timeout, launch_error, _, _, _ = _run_lint_row(argv, candidate)
    after = _inventory_sha(_inventory(candidate))
    command_ref = _store_external(job, names[0], command)
    stdout_ref = _store_external(job, names[1], stdout)
    stderr_ref = _store_external(job, names[2], stderr)
    result = {"schema": "tackle-migration-lifecycle/1", "argv": argv, "cwd": str(candidate),
              "template_sha256": _sha(template), "command_sha256": command_ref["sha256"],
              "exit": exit_code, "signal": child_signal, "timeout": timeout, "launch_error": launch_error,
              "stdout": stdout_ref, "stderr": stderr_ref, "workspace_sha256_before": before,
              "workspace_sha256_after": after, "install_sha256": state["install_sha256"], "verdict": None}
    result["verdict"] = _lifecycle_verdict(result, stdout, stderr)
    _store_external(job, names[3], _canonical(result))
    for name in names:
        _record_ref(job, state, name)


def _require_lifecycle_receipts(job, state):
    prefix = "receipts/post-stamp/lifecycle-coverage"
    names = [prefix + suffix for suffix in (".sh", "-stdout.bin", "-stderr.bin", "-result.json")]
    registered = {ref["path"] for ref in state["receipts"]}
    if any(name not in registered or not (Path(job) / name).is_file() for name in names):
        raise PendingError("V:lifecycle-diagnostic:MISSING")


def _lifecycle_finding(job, state, carrier):
    prefix = "receipts/post-stamp/lifecycle-coverage"
    names = [prefix + suffix for suffix in (".sh", "-stdout.bin", "-stderr.bin", "-result.json")]
    registered = {ref["path"]: ref for ref in state["receipts"]}
    if any(name not in registered or not (Path(job) / name).is_file() for name in names):
        return ["lifecycle-diagnostic:MISSING"]
    try:
        data = [_validate_reference_graph(job, state, registered[name]) for name in names]
        result = _json_bytes(data[3])
        _exact_keys(result, {"schema", "argv", "cwd", "template_sha256", "command_sha256", "exit", "signal",
                             "timeout", "launch_error", "stdout", "stderr", "workspace_sha256_before",
                             "workspace_sha256_after", "install_sha256", "verdict"}, "lifecycle")
        template, command = _lifecycle_command()
        if (result["schema"] != "tackle-migration-lifecycle/1" or data[0] != command
                or result["argv"] != ["sh", "-c", command.decode("utf-8")]
                or result["cwd"] != state["candidate"] or result["template_sha256"] != _sha(template)
                or result["command_sha256"] != _sha(command) or result["stdout"] != registered[names[1]]
                or result["stderr"] != registered[names[2]] or result["install_sha256"] != state["install_sha256"]
                or result["workspace_sha256_before"] != state["candidate_sha256"]
                or result["workspace_sha256_after"] != state["candidate_sha256"]
                or _inventory_sha(_inventory(carrier)) != state["candidate_sha256"]
                or result["verdict"] != _lifecycle_verdict(result, data[1], data[2])):
            return ["lifecycle-diagnostic:ERROR"]
        return [] if result["verdict"] == "PASS" else ["lifecycle-diagnostic:ERROR"]
    except (OSError, ValueError, KeyError, TypeError, MigrationError):
        return ["lifecycle-diagnostic:ERROR"]


def _selection_lifecycle_findings(job, state, manifest, carrier):
    name = "receipts/selection.json"
    refs = [ref for ref in state["receipts"] if ref["path"] == name]
    if len(refs) != 1:
        raise PendingError("selection-receipt-missing")
    selection = _json_bytes(_validate_reference_graph(job, state, refs[0]))
    expected = _selection(manifest, _tree(state["checkpoint"]).files, selection.get("neighbors"))
    if selection != expected or type(selection["neighbors"]) is not dict:
        raise PendingError("selection-receipt-invalid")
    actual = _neighbor_sentinel(state["source"])
    failures = ["neighbor-sentinel-drift:" + name for name in sorted(set(actual) | set(selection["neighbors"]))
                if actual.get(name) != selection["neighbors"].get(name)]
    return failures + _lifecycle_finding(job, state, carrier)

def _cmd_prepare(args):
    manifest = _manifest(args.manifest, allow_source_missing=True)
    job = _absolute(args.job, "job", exists=False)
    if job.exists():
        st = _load_state(job)
        if st["operation_id"] != manifest["operation_id"]:
            raise PendingError("job-bound-to-different-operation")
        with _parent_lock(st["source"]), _existing_context_locks(st["source"], st["candidate"], st["original_backup"], st["adopted_backup"]):
            saved, _ = _revalidate_authority(job, st)
            if saved != manifest: raise PendingError("existing-job-manifest-conflict")
            if st["phase"] in {"adopted", "restored"}: return _completed(job, st)
            if st["phase"] not in {"prepared", "verified"}: raise PendingError("prepare-interrupted-operation")
            if (_inventory_sha(_inventory(st["source"])) != st["source_sha256"]
                    or _inventory_sha(_inventory(st["candidate"])) != st["candidate_sha256"]):
                raise PendingError("completed-prepare-mismatch")
            return 0
    src = Path(manifest["source"]["path"])
    parent = _absolute(str(job.parent), "job-parent", exists=True, directory=True)
    if src == job or src in job.parents or job in src.parents:
        raise MigrationError("unsafe-job-location")
    if not src.is_dir(): raise PendingError("source-missing-or-drifted")
    if os.stat(src).st_dev != os.stat(parent).st_dev: raise MigrationError("different-filesystem")
    try:
        installed = _install_identity(Path(__file__).resolve().parents[2])
        catalog_path = Path(__file__).resolve().parents[2] / "references/guides" / CATALOG_NAME
        catalog = _validate_catalog(_read_json(catalog_path))
    except (MigrationError, OSError, ValueError, KeyError, TypeError) as exc:
        raise PendingError("prepared-install-resource-drift:" + str(exc)) from exc
    if manifest["tool_sha256"] != _sha(Path(__file__).read_bytes()) or manifest["install_sha256"] != installed:
        raise PendingError("install-drift")
    if _sha(_canonical(catalog)) != manifest["catalog_sha256"]: raise PendingError("catalog-drift")
    with _parent_lock(src), _context_lock(src):
        tree = _tree(src)
        entries = tree.inventory
        if _inventory_sha(entries) != manifest["source"]["sha256"] or _source_digest(tree.files) != manifest["source"]["files_sha256"]:
            raise PendingError("source-drift")
        _supported_methodology(tree.files, catalog["target_methodology"])
        job.parent.stat()
        if job.exists() or job.is_symlink(): raise PendingError("job-already-exists")
        job.mkdir(mode=0o700)
        checkpoint = job / "checkpoint"
        original = tree.files
        _materialize(original, checkpoint, entries)
        source_project = job / "source-project" / "docs" / "plans" / src.name
        candidate = job / "candidate-project" / "docs" / "plans" / src.name
        source_project.parent.mkdir(parents=True)
        candidate.parent.mkdir(parents=True)
        _materialize(original, source_project, entries)
        directories = {path: dict(meta) for path, meta in entries.items() if meta["type"] != "file"}
        transformed = _adapter_chain(original, manifest["observed"]["methodology"], manifest["context"], directories=directories)
        transformed_inventory = _transformed_inventory(original, transformed, entries, directories)
        _materialize(transformed, candidate, transformed_inventory)
        # Use the shipped Context writer protocol to establish the candidate lock
        # that later phases will cooperate with; do not invent a lock format.
        with Context(candidate).writer():
            pass
        transformed_inventory = _inventory(candidate)
        source_sha = manifest["source"]["sha256"]
        st = {"schema": JOB_SCHEMA, "operation_id": manifest["operation_id"], "operation": "adopt", "phase": "prepared", "source": str(src), "checkpoint": str(checkpoint), "candidate": str(candidate), "original_backup": str(job / "original-backup"), "adopted_backup": str(job / "adopted-backup"), "restore_stage": str(job / "restore-stage"), "source_sha256": source_sha, "candidate_sha256": _inventory_sha(_inventory(candidate)), "checkpoint_sha256": _inventory_sha(_inventory(checkpoint)), "install_sha256": manifest["install_sha256"], "catalog_sha256": manifest["catalog_sha256"], "context_sha256": _sha(_canonical(manifest["context"])), "boundary_sha256": manifest["context"]["boundary"]["source_receipt_sha256"], "receipts": []}
        _atomic(job / "manifest.json", _canonical(manifest))
        _store_external(job, "receipts/selection.json",
                        _canonical(_selection(manifest, tree.files, _neighbor_sentinel(src))))
        _record_ref(job, st, "receipts/selection.json")
        _write_state(job, st)
        return 0

def _ref(job, relative):
    return _ref_checked(job, relative)[0]

def _ref_checked(job, relative):
    rel = PurePosixPath(relative) if type(relative) is str else PurePosixPath("/")
    path = Path(relative) if type(relative) is str else Path("/")
    if path.is_absolute() or not path.parts or rel.as_posix() != relative or any(part in {"", ".", ".."} for part in rel.parts):
        raise MigrationError("unsafe-job-reference")
    target = Path(job)
    for index, part in enumerate(rel.parts):
        target = target / part
        if target.is_symlink(): raise MigrationError("aliased-job-evidence:" + rel.as_posix())
        if index < len(rel.parts) - 1 and (not target.exists() or not target.is_dir()):
            raise MigrationError("missing-job-evidence:" + rel.as_posix())
    if not target.is_file(): raise MigrationError("missing-job-evidence:" + rel.as_posix())
    data = target.read_bytes()
    return {"path": path.as_posix(), "sha256": _sha(data)}, data

def _evidence_ref(job, state, reference):
    return _evidence_checked(job, state, reference)[0]

def _evidence_checked(job, state, reference):
    """Return the admitted reference, its target path and the bytes that match its hash."""
    _exact_keys(reference, {"path", "sha256"}, "evidence-reference")
    _hex(reference["sha256"], "evidence-hash")
    raw = reference["path"]
    if type(raw) is not str or not raw: raise PendingError("invalid-evidence-path")
    if not Path(raw).is_absolute():
        actual, data = _ref_checked(job, raw)
        target = Path(job) / raw
    else:
        target = _evidence_path(job, state, raw)
        _absolute(str(target), "external-evidence", exists=True, directory=False)
        _refuse_hardlink(target)
        data = target.read_bytes()
        actual = {"path": raw, "sha256": _sha(data)}
    if actual != reference: raise PendingError("evidence-hash-mismatch")
    return actual, target, data

def _refuse_hardlink(path):
    # A second name may lie outside every admitted root, so the file is refused before it is opened.
    if path.stat().st_nlink > 1: raise MigrationError("hardlinked-external-evidence")

def _evidence_path(job, state, raw):
    path = Path(raw)
    if not path.is_absolute():
        _ref(job, raw)
        return Path(job) / path
    source = Path(state["source"])
    # The original identity moves at cutover; raw references keep their spelling.
    # Only the recorded original-backup carrier may resolve that old identity.
    backup = Path(state["original_backup"])
    roots = (Path.cwd(), Path(job), source, backup)
    # A filesystem root would admit every absolute path, so it is refused before any cited path is inspected.
    if any(root.parent == root for root in roots): raise MigrationError("filesystem-root-authority")
    _absolute(raw, "external-evidence", exists=False)
    if path.is_relative_to(source) and backup.exists() and state["phase"] in {
            "adopt-intent", "original-backed-up", "candidate-promoted", "adopted",
            "restore-intent", "adopted-backed-up", "restored"}:
        path = backup / path.relative_to(source)
    # A cited absolute path is read only under the working directory, the job,
    # the source or its backup carrier, so a receipt cannot probe other host files.
    if not any(path.is_relative_to(root) for root in roots):
        raise MigrationError("external-evidence-outside-root")
    return path

def _admit_owner_paths(owner, roots):
    """Refuse a recorded owner path outside the caller's roots before any of them is inspected."""
    def recorded(name):
        path = owner / name
        if not os.path.lexists(path):
            return None
        _absolute(str(path), "external-review-owner-file", exists=True, directory=False)
        try:
            return _read_json(path)
        except MigrationError:
            return None
    state, manifest = recorded("state.json"), recorded("manifest.json")
    paths = [state.get(key) for key in ("source", "checkpoint", "candidate", "original_backup", "adopted_backup", "restore_stage")] if type(state) is dict else []
    if type(manifest) is dict and type(manifest.get("source")) is dict: paths.append(manifest["source"].get("path"))
    for value in paths:
        if type(value) is str and Path(value).is_absolute() and not any(Path(value).is_relative_to(root) for root in roots):
            raise MigrationError("external-review-owner-outside-root")

def _external_receipt_context(target, value, job, state):
    if type(value) is not dict or value.get("schema") != "tackle-migration-review/1": return job, state
    _exact_keys(value, {"schema", "reviewer", "candidate_sha256", "source_sha256", "catalog_sha256", "decisions"}, "semantic-review")
    if target.name != "semantic-review.json": raise PendingError("unbound-external-review-owner")
    owner = _absolute(str(target.parent), "external-review-job", exists=True, directory=True)
    if owner == Path(job): return job, state
    _admit_owner_paths(owner, (Path.cwd(), Path(job), Path(state["source"]), Path(state["original_backup"])))
    owned = _load_state(owner)
    manifest = _manifest(owner / "manifest.json", allow_source_missing=True)
    if (owned["operation_id"] != manifest["operation_id"]
            or owned["source"] != manifest["source"]["path"]
            or owned["source_sha256"] != manifest["source"]["sha256"]
            or owned["checkpoint_sha256"] != owned["source_sha256"]
            or owned["context_sha256"] != _sha(_canonical(manifest["context"]))
            or owned["boundary_sha256"] != manifest["context"]["boundary"]["source_receipt_sha256"]
            or owned["install_sha256"] != manifest["install_sha256"]
            or owned["catalog_sha256"] != manifest["catalog_sha256"]
            or value["candidate_sha256"] != owned["candidate_sha256"]
            or value["source_sha256"] != owned["source_sha256"]
            or value["catalog_sha256"] != owned["catalog_sha256"]):
        raise PendingError("external-review-owner-identity-conflict")
    install = Path(__file__).resolve().parents[2]
    if (_install_identity(install) != owned["install_sha256"]
            or _sha(Path(__file__).read_bytes()) != manifest["tool_sha256"]
            or _inventory_sha(_inventory(owned["checkpoint"])) != owned["checkpoint_sha256"]):
        raise PendingError("external-review-owner-resource-drift")
    original = Path(owned["original_backup"])
    if original.exists() and _inventory_sha(_inventory(original)) != owned["source_sha256"]:
        raise PendingError("external-review-original-backup-drift")
    if owned["phase"] in {"prepared", "verified", "adopt-intent"}:
        source_carrier = original if original.exists() else Path(owned["source"])
        candidate_carrier = Path(owned["candidate"])
    elif owned["phase"] == "original-backed-up":
        source_carrier, candidate_carrier = original, Path(owned["candidate"])
        if not candidate_carrier.exists(): candidate_carrier = Path(owned["source"])
    elif owned["phase"] in {"candidate-promoted", "adopted", "restore-intent"}:
        source_carrier, candidate_carrier = original, Path(owned["source"])
    else:
        source_carrier, candidate_carrier = original, Path(owned["adopted_backup"])
    if (_inventory_sha(_inventory(source_carrier)) != owned["source_sha256"]
            or _inventory_sha(_inventory(candidate_carrier)) != owned["candidate_sha256"]):
        raise PendingError("external-review-owner-physical-drift")
    if owned["phase"] == "restored" and _inventory_sha(_inventory(owned["source"])) != owned["checkpoint_sha256"]:
        raise PendingError("external-review-restored-source-drift")
    return owner, owned

def _validate_reference_graph(job, state, reference, visited=None, depth=0):
    """Walk the references under a hash-checked file and return the bytes that were checked."""
    visited = visited if visited is not None else set()
    _, target, data = _evidence_checked(job, state, reference)
    key = (str(Path(job)), str(target), reference["sha256"])
    if key in visited: return data
    if depth > 64 or len(visited) >= 4096: raise PendingError("evidence-reference-graph-limit")
    visited.add(key)
    if target.suffix != ".json": return data
    value = _json_bytes(data)
    owner_job, owner_state = _external_receipt_context(target, value, job, state)
    def walk(node, nesting):
        if nesting > 64: raise PendingError("evidence-json-depth-limit")
        if type(node) is dict:
            if set(node) == {"path", "sha256"} and type(node.get("path")) is str:
                _validate_reference_graph(owner_job, owner_state, node, visited, depth + 1)
            else:
                for child in node.values(): walk(child, nesting + 1)
        elif type(node) is list:
            for child in node: walk(child, nesting + 1)
    walk(value, 0)
    return data

def _record_ref(job, state, relative):
    ref = _ref(job, relative)
    prior = [x for x in state["receipts"] if x["path"] == ref["path"]]
    if prior and prior[0] != ref: raise PendingError("receipt-changed:" + ref["path"])
    if not prior: state["receipts"].append(ref)
    return ref

def _store_external(job, relative, data):
    rel = PurePosixPath(relative)
    if rel.is_absolute() or not rel.parts or any(part in {"", ".", ".."} for part in rel.parts):
        raise MigrationError("unsafe-job-evidence-path")
    target = Path(job).joinpath(*rel.parts)
    if target.is_symlink(): raise MigrationError("unsafe-job-evidence-path")
    if target.exists():
        if not target.is_file(): raise MigrationError("unsafe-job-evidence-path")
        if target.read_bytes() != data: raise PendingError("evidence-already-bound-to-different-bytes:" + rel.as_posix())
        return _ref(job, rel.as_posix())
    _atomic(target, data)
    return _ref(job, rel.as_posix())

def _revalidate_authority_data(job, state):
    manifest = _manifest(Path(job) / "manifest.json", allow_source_missing=True)
    if (manifest["operation_id"] != state["operation_id"] or _sha(_canonical(manifest["context"])) != state["context_sha256"]
            or manifest["source"]["path"] != state["source"] or manifest["source"]["sha256"] != state["source_sha256"]
            or state["checkpoint_sha256"] != state["source_sha256"]
            or manifest["install_sha256"] != state["install_sha256"] or manifest["catalog_sha256"] != state["catalog_sha256"]
            or manifest["context"]["boundary"]["source_receipt_sha256"] != state["boundary_sha256"]):
        raise PendingError("job-manifest-context-drift")
    install = Path(__file__).resolve().parents[2]
    if _install_identity(install) != state["install_sha256"] or _sha(Path(__file__).read_bytes()) != manifest["tool_sha256"]:
        raise PendingError("install-resource-drift")
    catalog = _validate_catalog(_read_json(install / "references" / "guides" / CATALOG_NAME))
    if _sha(_canonical(catalog)) != state["catalog_sha256"]:
        raise PendingError("catalog-drift")
    if _inventory_sha(_inventory(state["checkpoint"])) != state["checkpoint_sha256"]:
        raise PendingError("checkpoint-drift")
    backup = Path(state["original_backup"])
    if backup.exists() and _inventory_sha(_inventory(backup)) != state["source_sha256"]:
        raise PendingError("original-backup-drift")
    visited = set()
    for ref in state["receipts"]:
        try: _validate_reference_graph(job, state, ref, visited)
        except MigrationError as exc: raise PendingError("receipt-drift:" + ref["path"]) from exc
    admission_path = Path(job) / "receipts" / "admission.json"
    if admission_path.is_file() and not admission_path.is_symlink():
        admission = _read_json(admission_path)
        _exact_keys(admission, {"schema", "reviewer", "candidate_sha256", "source_sha256", "catalog_sha256", "review", "evidence"}, "admission")
        if admission["schema"] != "tackle-migration-admission/1" or admission["candidate_sha256"] != state["candidate_sha256"] or admission["source_sha256"] != state["source_sha256"] or admission["catalog_sha256"] != state["catalog_sha256"]:
            raise PendingError("admission-binding-drift")
        for ref in admission["evidence"]:
            _evidence_ref(job, state, ref)
    return manifest, catalog

def _revalidate_authority(job, state):
    try:
        return _revalidate_authority_data(job, state)
    except (MigrationError, OSError, ValueError, KeyError, TypeError) as exc:
        raise PendingError("existing-operation-authority-conflict:" + str(exc)) from exc

def _validate_boundary(job, state, *, record=True):
    path = Path(job) / "boundary.json"
    if path.is_symlink() or not path.is_file(): raise PendingError("boundary-receipt-missing")
    receipt = _read_json(path)
    _exact_keys(receipt, {"schema", "source_sha256", "at_boundary", "quiescence", "observer", "evidence"}, "boundary")
    if receipt["schema"] != "tackle-migration-boundary/1" or receipt["source_sha256"] != state["source_sha256"]:
        raise PendingError("boundary-source-mismatch")
    if type(receipt["at_boundary"]) is not bool or not receipt["at_boundary"] or receipt["quiescence"] != "observed-stopped":
        raise PendingError("boundary-or-quiescence-pending")
    if type(receipt["observer"]) is not str or not receipt["observer"].strip() or type(receipt["evidence"]) is not list:
        raise PendingError("boundary-evidence-incomplete")
    for ref in receipt["evidence"]:
        _validate_reference_graph(job, state, ref)
    if _sha(_canonical(receipt)) != state["boundary_sha256"]:
        raise PendingError("boundary-receipt-hash-mismatch")
    manifest = _manifest(Path(job) / "manifest.json", allow_source_missing=True)
    if manifest["context"]["boundary"]["at_boundary"] is not True:
        raise PendingError("context-not-at-boundary")
    return _record_ref(job, state, "boundary.json") if record else _ref(job, "boundary.json")

def _run_lint_row(argv, cwd):
    started = time.time(); monotonic = time.monotonic(); timed_out = False; launch_error = None
    proc = None; stdout = stderr = b""
    try:
        proc = subprocess.Popen(argv, cwd=str(cwd), stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
        try:
            stdout, stderr = proc.communicate(timeout=300)
        except subprocess.TimeoutExpired:
            timed_out = True
            with contextlib.suppress(ProcessLookupError): os.killpg(proc.pid, signal.SIGTERM)
            try: stdout, stderr = proc.communicate(timeout=0.5)
            except subprocess.TimeoutExpired:
                with contextlib.suppress(ProcessLookupError): os.killpg(proc.pid, signal.SIGKILL)
                stdout, stderr = proc.communicate(timeout=0.5)
    except OSError as exc:
        launch_error = str(exc); stdout = stderr = b""
    ended = time.time(); child_exit = proc.returncode if proc is not None and proc.returncode is not None else 127
    child_signal = -child_exit if child_exit < 0 else None
    return stdout, stderr, child_exit, child_signal, timed_out, launch_error, started, ended, monotonic

def _check_native(install, cwd, workspace_name, job, stage, workspace, source_hash, catalog_hash, install_hash_expected):
    install = Path(install); cwd = Path(cwd); workspace = Path(workspace)
    script = install / "scripts" / "lint.py"
    source = script.read_bytes(); source_hash_actual = _sha(source)
    rowspec = canonical_rows(source, source_hash_actual, workspace_name)
    checks = []
    before = _inventory_sha(_inventory(workspace))
    for row in range(1, 22):
        argv = [sys.executable, "-I", str(script), "--row", str(row), workspace_name]
        prefix = "receipts/" + stage + "/row-%02d-" % row
        result_path = Path(job) / (prefix + "result.json")
        if result_path.exists():
            prior = _read_json(result_path)
            if (prior.get("argv") != argv or prior.get("cwd") != str(cwd)
                    or prior.get("workspace_sha256_before") != before or prior.get("workspace_sha256_after") != before):
                raise PendingError("existing-native-capture-conflict")
            checks.append({"row": row, "result": _ref(job, prefix + "result.json")})
            continue
        if any((Path(job) / (prefix + stream)).exists() for stream in ("stdout.bin", "stderr.bin")):
            raise PendingError("interrupted-native-capture-unresolved")
        stdout, stderr, child_exit, child_signal, timed_out, launch_error, started, ended, monotonic = _run_lint_row(argv, cwd)
        prefix = "receipts/" + stage + "/row-%02d-" % row
        stdout_ref = _store_external(job, prefix + "stdout.bin", stdout)
        stderr_ref = _store_external(job, prefix + "stderr.bin", stderr)
        after = _inventory_sha(_inventory(workspace))
        record = {"child_exit": child_exit, "timeout": timed_out, "launch_error": launch_error,
                  "signal": child_signal, "inputs_stable": before == after and _install_identity(install) == install_hash_expected,
                  "artifacts_present": True}
        verdict = lint_verdict(row, record, stdout, stderr)
        result = {"row": row, "argv": argv, "cwd": str(cwd), "start": started, "end": ended,
                  "runtime": time.monotonic() - monotonic, "actor": str(getattr(os, "getuid", lambda: "unknown")()),
                  "script_sha256": source_hash_actual, "command_sha256": rowspec[row]["command_sha256"],
                  "exit": child_exit, "child_exit": child_exit, "signal": child_signal, "timeout": timed_out,
                  "launch_error": launch_error, "complete": not timed_out and launch_error is None,
                  "inputs_stable": record["inputs_stable"], "artifacts_present": True,
                  "verdict": verdict, "stdout": stdout_ref, "stderr": stderr_ref,
                  "workspace": str(workspace), "workspace_sha256_before": before, "workspace_sha256_after": after,
                  "install_sha256": _install_identity(install), "catalog_sha256": catalog_hash, "source_sha256": source_hash}
        result_ref = _store_external(job, prefix + "result.json", _canonical(result))
        checks.append({"row": row, "result": result_ref})
    return checks

def _newest_snapshot(lines):
    visible = []
    comment = False
    for line in lines:
        remaining = line
        outside = ""
        while remaining:
            if comment:
                end = remaining.find("-->")
                if end < 0: break
                remaining = remaining[end + 3:]
                comment = False
            else:
                start = remaining.find("<!--")
                if start < 0:
                    outside += remaining
                    break
                outside += remaining[:start]
                remaining = remaining[start + 4:]
                comment = True
        visible.append(outside if outside.strip() or not line.strip() else None)
    starts = [index for index, line in enumerate(visible) if line is not None and line.startswith("### State snapshot")]
    if not starts: return None
    start = starts[-1]
    body = []
    for index in range(start + 1, len(lines)):
        line = visible[index]
        if line is None: break
        if line.strip() and not line.startswith(("- ", " ", "\t")): break
        body.append(lines[index])
    while body and not body[-1].strip(): body.pop()
    return [lines[start]] + body

def _snapshot_is_current(lines, expected_history, board_changed):
    comment = False
    newest = None
    later_heading = False
    for index, line in enumerate(lines):
        remaining = line
        outside = ""
        while remaining:
            if comment:
                end = remaining.find("-->")
                if end < 0: break
                remaining = remaining[end + 3:]
                comment = False
            else:
                start = remaining.find("<!--")
                if start < 0:
                    outside += remaining
                    break
                outside += remaining[:start]
                remaining = remaining[start + 4:]
                comment = True
        if outside.startswith("### State snapshot"):
            newest = index
            later_heading = False
        elif outside.startswith("## ") and newest is not None:
            later_heading = True
    if newest is None: return True
    if later_heading: return False
    return not board_changed or newest >= len(schema.unfenced_lines(expected_history.decode("utf-8"), strict=True))

def _stamp_preconditions(candidate, state, manifest, catalog):
    files = _tree(candidate).files
    _supported_methodology(files, catalog["target_methodology"])
    expected = _transformed_checkpoint(state, manifest)
    prefix_findings = _history_usage_prefix_findings(expected, files)
    if prefix_findings: raise PendingError(";".join(prefix_findings))
    history = files.get("history.md")
    if history is None: raise PendingError("existing-history-carrier-required")
    new_history, _ = _dated_history(history, manifest["context"]["date"], state["operation_id"], state["source_sha256"], catalog["target_methodology"], catalog["revision"])
    if new_history == history: raise PendingError("unbound-existing-history-marker")
    lines = schema.unfenced_lines(history.decode("utf-8"), strict=True)
    if not _snapshot_is_current(lines, expected.get("history.md", b""), files.get("task-board.md") != expected.get("task-board.md")):
        raise PendingError("state-snapshot-not-current")

def _dated_history(data, date, operation_id, source_hash, target, revision):
    try:
        text = data.decode("utf-8")
        lines = schema.unfenced_lines(text, strict=True)
    except (UnicodeError, ValueError) as exc: raise PendingError("history-invalid-text-or-fence") from exc
    if "\r" in text or not data.endswith(b"\n"): raise PendingError("history-final-line-not-terminated")
    dates = []
    real = []
    for line in lines:
        if line.lstrip().startswith(">") or line.startswith(("    ", "\t")): continue
        match = re.match(r"^## (\d{4}-\d\d-\d\d)(?:\s|$)", line)
        if match:
            try: datetime.date.fromisoformat(match[1])
            except ValueError as exc: raise PendingError("history-date-invalid") from exc
            dates.append(match[1])
        real.append(line)
    if dates != sorted(dates): raise PendingError("history-date-order-conflict")
    payload = ("- Prepared candidate: operation " + operation_id + "; source sha256 " + source_hash
               + "; target Tackle " + target + "; catalog revision " + str(revision) + ".")
    entry = "\n## " + date + " · Compact migration candidate\n\n" + payload + "\n"
    snapshot = _newest_snapshot(lines)
    if snapshot: entry += "\n" + "\n".join(snapshot) + "\n"
    event = entry.encode("utf-8")
    heading = "## " + date + " · Compact migration candidate"
    occurrences = sum(1 for index, line in enumerate(real) if line == heading
                      and real[index + 1:index + 3] == ["", payload])
    operation_lines = [line for line in real if line.startswith("- Prepared candidate: operation " + operation_id + ";")]
    if operation_lines and (operation_lines != [payload] or occurrences != 1):
        raise PendingError("conflicting-history-operation-marker")
    if occurrences:
        if occurrences != 1 or not data.endswith(event): raise PendingError("conflicting-history-operation-marker")
        return data, {"before_sha256": _sha(data[:-len(event)]), "after_sha256": _sha(data), "event_sha256": _sha(event)}
    if dates and date < dates[-1]: raise PendingError("history-date-order-conflict")
    return data + event, {"before_sha256": _sha(data), "after_sha256": _sha(data + event), "event_sha256": _sha(event)}

def _history_usage_prefix_findings(expected, current):
    findings = []
    for name in ("history.md", "resource-usage.md"):
        if name in expected and (name not in current or not current[name].startswith(expected[name])):
            findings.append("preserved-byte-prefix-drift:" + name)
    if USAGE_PREFIX in current:
        reason = _usage_prefix_record(current)[1]
        if reason: findings.append("usage-prefix-invalid:" + reason)
    return findings

USAGE_PREFIX = "resource-usage.prefix"
GIT_TIMEOUT = 60
_PREFIX_LINES = (("Schema", r"tackle-usage-prefix/1"), ("Ledger", r"resource-usage\.md"), ("Bytes", r"[1-9][0-9]*"),
                 ("SHA-256", r"[0-9a-f]{64}"), ("Evidence", r"[0-9a-f]{40} [^ ]+"), ("Git blob", r"[0-9a-f]{40}"), ("Decision", r"D-[0-9]+"))


def _usage_prefix_record(files):
    """(values, reason): the approved historical prefix of resource-usage.md, or why its record grants nothing.

    The values come from the adoption evidence (commit, path, length, sha256, git blob) and the owner's decision, an
    active one (lint-spec row 14's definition) whose body holds the approval line; they are checked against the ledger,
    never derived from it. Lint row 16 applies the same rule."""
    data = files.get(USAGE_PREFIX)
    if data is None: return None, None
    lines = data.decode("utf-8", "replace").split("\n")
    if len(lines) != len(_PREFIX_LINES) + 1 or lines[-1] != "": return None, "malformed"
    value = {}
    for line, (key, pattern) in zip(lines, _PREFIX_LINES):
        match = re.fullmatch(re.escape(key) + r": (" + pattern + r")", line)
        if match is None: return None, "malformed"
        value[key] = match[1]
    ledger = files.get("resource-usage.md", b"")
    size = int(value["Bytes"])
    prefix = ledger[:size]
    if size > len(ledger): return None, "longer-than-ledger"
    if not prefix.endswith(b"\n"): return None, "not-at-line-boundary"
    if _sha(prefix) != value["SHA-256"]: return None, "sha256-differs"
    if hashlib.sha1(b"blob %d\x00" % size + prefix).hexdigest() != value["Git blob"]: return None, "git-blob-differs"
    approval = _approval_line(value)
    approved = active = False
    fence = ""
    for line in schema.decode(files.get("decisions.md", b"")).split("\n"):
        body = re.sub(r"^ {0,3}", "", line)  # fenced blocks are skipped as lint row 14 skips them (lock-3 L2)
        mark = body[:1]
        run = len(body) - len(body.lstrip(mark))
        if fence:
            if mark == fence and run >= width and not body[run:].strip(" \t\r\v\f"): fence = ""
            continue
        if mark in {"`", "~"} and run >= 3:
            fence, width = mark, run
            continue
        if line.startswith("## "):
            active = (re.match(r"## " + re.escape(value["Decision"]) + r"(?:[ \t]|$)", line) is not None and "⤴" not in line
                      and "superseded by" not in line.lower()
                      and any(segment.strip(" \t\r\v\f") in {"active", "✅ active"} for segment in line.split("·")[1:]))
        elif active and line.strip(" \t\r\v\f") == approval:
            approved = True
    if not approved: return None, "decision-does-not-quote-it"
    return value, None

def _approval_line(value):
    """The line the owner's active decision must hold, as `usage-prefix` prints it."""
    return "Approved usage prefix: resource-usage.md %s bytes sha256 %s (adoption commit %s)." % (
        value["Bytes"], value["SHA-256"], value["Evidence"].replace(" ", ", "))

def _transformed_checkpoint(state, manifest):
    return _adapter_chain(_tree(state["checkpoint"]).files, manifest["observed"]["methodology"], manifest["context"])

def _append_marker_and_stamp(candidate, state, manifest, catalog, job):
    candidate = Path(candidate)
    with _context_lock(candidate, required=True):
        files = _tree(candidate).files
        _supported_methodology(files, catalog["target_methodology"])
        expected = _transformed_checkpoint(state, manifest)
        prefix_findings = _history_usage_prefix_findings(expected, files)
        if prefix_findings: raise PendingError(";".join(prefix_findings))
        history = files.get("history.md")
        if history is None: raise PendingError("existing-history-carrier-required")
        new_history, marker = _dated_history(history, manifest["context"]["date"], state["operation_id"], state["source_sha256"], catalog["target_methodology"], catalog["revision"])
        agents = files.get("AGENTS.md")
        stamped = agents
        if agents is not None:
            try: text = agents.decode("utf-8")
            except UnicodeError as exc: raise PendingError("methodology-file-not-utf8") from exc
            stamped = schema.set_methodology(text, "Tackle " + catalog["target_methodology"]).encode("utf-8")
        readme = files.get("README.md")
        source_readme = expected.get("README.md")
        stamped_readme = readme
        if readme is not None and source_readme is not None and schema.METHODOLOGY_RE.search(schema.decode(source_readme)):
            try: text = readme.decode("utf-8")
            except UnicodeError as exc: raise PendingError("methodology-file-not-utf8") from exc
            stamped_readme = schema.set_methodology(text, "Tackle " + catalog["target_methodology"]).encode("utf-8")
        # Seal the exact allowed transition before its first effect. A resumed
        # transition recognizes only those recorded whole-tree states.
        transition_path = Path(job) / "receipts/transition.json"
        if transition_path.exists():
            transition = _read_json(transition_path)
            _exact_keys(transition, {"schema", "operation_id", "marker", "allowed_inventory_sha256", "before_inventory", "final_inventory", "history_before", "history_after"}, "transition")
            if transition["schema"] != "tackle-migration-transition/1" or transition["operation_id"] != state["operation_id"]:
                raise PendingError("marker-transition-operation-conflict")
            _validate_reference_graph(job, state, transition["history_before"])
            _validate_reference_graph(job, state, transition["history_after"])
            current = _inventory_sha(_inventory(candidate))
            if current not in transition["allowed_inventory_sha256"]:
                raise PendingError("marker-transition-inventory-conflict")
            marker = transition["marker"]
            if _sha(history) not in {marker["before_sha256"], marker["after_sha256"]}:
                raise PendingError("marker-transition-history-conflict")
        else:
            if new_history == history: raise PendingError("unbound-existing-history-marker")
            lines = schema.unfenced_lines(history.decode("utf-8"), strict=True)
            if not _snapshot_is_current(lines, expected.get("history.md", b""), files.get("task-board.md") != expected.get("task-board.md")):
                raise PendingError("state-snapshot-not-current")
            before_inventory = _inventory(candidate)
            history_inventory = dict(before_inventory)
            history_inventory["history.md"] = dict(history_inventory["history.md"], sha256=_sha(new_history))
            agents_inventory = dict(history_inventory)
            if agents is not None: agents_inventory["AGENTS.md"] = dict(agents_inventory["AGENTS.md"], sha256=_sha(stamped))
            final_inventory = dict(agents_inventory)
            if readme is not None: final_inventory["README.md"] = dict(final_inventory["README.md"], sha256=_sha(stamped_readme))
            inventories = [before_inventory, history_inventory]
            if stamped != agents and stamped_readme != readme:
                inventories.append(agents_inventory)
            inventories.append(final_inventory)
            transition = {"schema": "tackle-migration-transition/1", "operation_id": state["operation_id"],
                          "marker": marker, "allowed_inventory_sha256": [_inventory_sha(i) for i in inventories],
                          "before_inventory": before_inventory, "final_inventory": final_inventory,
                          "history_before": _store_external(job, "receipts/history-before.bin", history),
                          "history_after": _store_external(job, "receipts/history-after.bin", new_history)}
            _store_external(job, "receipts/transition.json", _canonical(transition))
        expected_history = (Path(job) / transition["history_after"]["path"]).read_bytes()
        before_history = (Path(job) / transition["history_before"]["path"]).read_bytes()
        reproduced, expected_marker = _dated_history(before_history, manifest["context"]["date"], state["operation_id"], state["source_sha256"], catalog["target_methodology"], catalog["revision"])
        if reproduced != expected_history or expected_marker != marker:
            raise PendingError("marker-transition-content-conflict")
        if history != expected_history:
            if _sha(history) != marker["before_sha256"]: raise PendingError("history-preappend-conflict")
            _atomic_preserve(candidate / "history.md", expected_history)
        # Marker publication is prior to the deliberate Methodology transition.
        marker_ref = _store_external(job, "receipts/marker.json", _canonical({"schema": "tackle-migration-marker/1", "path": str(candidate / "history.md"), "operation_id": state["operation_id"], "target_methodology": catalog["target_methodology"], "revision": catalog["revision"], **marker}))
        if agents is not None and stamped != agents:
            _atomic_preserve(candidate / "AGENTS.md", stamped)
        if readme is not None and stamped_readme != readme:
            _atomic_preserve(candidate / "README.md", stamped_readme)
        if _inventory(candidate) != transition["final_inventory"]:
            raise PendingError("marker-stamp-postinventory-conflict")
    return marker_ref

def _atomic_preserve(path, data):
    path = Path(path)
    if path.is_symlink() or not path.is_file(): raise PendingError("candidate-carrier-not-regular")
    mode = _admitted_mode(path.lstat().st_mode, path.name)
    fd, temporary = tempfile.mkstemp(prefix="." + path.name + ".", dir=str(path.parent))
    try:
        stream = os.fdopen(fd, "wb")
        fd = None
        with stream:
            stream.write(data); stream.flush()
            os.fchmod(stream.fileno(), mode)
            os.fsync(stream.fileno())
        os.replace(temporary, path); _fsync_dir(path.parent)
    except BaseException:
        with contextlib.suppress(OSError): os.unlink(temporary)
        raise
    finally:
        if fd is not None:
            with contextlib.suppress(OSError): os.close(fd)

def _semantic_review(job, state, manifest):
    path = Path(job) / "semantic-review.json"
    if path.is_symlink() or not path.is_file(): return None, ["semantic-review.json"]
    review = _read_json(path)
    _exact_keys(review, {"schema", "reviewer", "candidate_sha256", "source_sha256", "catalog_sha256", "decisions"}, "semantic-review")
    if review["schema"] != "tackle-migration-review/1" or type(review["reviewer"]) is not str or not review["reviewer"].strip():
        raise PendingError("semantic-review-identity-invalid")
    if (review["candidate_sha256"] != state["candidate_sha256"] or review["source_sha256"] != state["source_sha256"]
            or review["catalog_sha256"] != state["catalog_sha256"]):
        raise PendingError("stale-semantic-review")
    applicable = {row["id"] for row in manifest["obligations"] if row["state"] != "not-applicable" and (row["kind"] == "required" or row["family"] in manifest["context"]["optional_requests"])}
    physical = {row["id"] for row in manifest["obligations"] if row["family"] in {"S", "A", "V", "Z"} and row["id"] in applicable}
    expected = applicable - physical
    decisions = review["decisions"]
    if type(decisions) is not list: raise PendingError("semantic-decisions-not-list")
    by_id = {}
    for decision in decisions:
        _exact_keys(decision, {"id", "state", "evidence"}, "semantic-decision")
        if type(decision["id"]) is not str or decision["id"] in by_id: raise PendingError("duplicate-semantic-decision")
        if decision["state"] not in {"satisfied", "pending", "unknown"} or type(decision["evidence"]) is not list:
            raise PendingError("invalid-semantic-decision")
        by_id[decision["id"]] = decision
    # A valid causal unresolved row must remain visible before global coverage,
    # unrelated evidence or native failures. It can never grant admission.
    visited = set()
    unresolved = [ident for ident, row in by_id.items() if ident in applicable and row["state"] in {"pending", "unknown"}]
    for ident in unresolved:
        for ref in by_id[ident]["evidence"]:
            try: _validate_reference_graph(job, state, ref, visited)
            except MigrationError as exc: raise PendingError("semantic-evidence-drift:" + ident) from exc
    if unresolved: return review, sorted(unresolved)
    if frozenset(by_id) not in {frozenset(expected), frozenset(applicable)}:
        return review, sorted((expected - set(by_id)) | (set(by_id) - applicable))
    pending = []
    for ident, decision in by_id.items():
        if not decision["evidence"]: pending.append(ident)
        for ref in decision["evidence"]:
            try: _validate_reference_graph(job, state, ref, visited)
            except MigrationError as exc: raise PendingError("semantic-evidence-drift:" + ident) from exc
    return review, pending

def _native_results(job, state, capture, workspace, cwd, stage, expected_hash):
    _exact_keys(capture, {"schema", "stage", "workspace", "cwd", "source_sha256", "candidate_sha256", "install_sha256", "catalog_sha256", "checks", "mirrored"}, "capture")
    if (capture["schema"] != "tackle-migration-capture/1" or capture["stage"] != stage
            or capture["workspace"] != str(workspace) or capture["cwd"] != str(cwd)
            or capture["candidate_sha256"] != expected_hash
            or capture["source_sha256"] != state["source_sha256"]
            or capture["install_sha256"] != state["install_sha256"] or capture["catalog_sha256"] != state["catalog_sha256"]):
        raise PendingError("native-capture-binding-conflict:" + stage)
    if type(capture["mirrored"]) is not list:
        raise PendingError("native-capture-binding-conflict:" + stage)
    for entry in capture["mirrored"]:
        _validate_mirror(entry, cwd, stage)
    if type(capture["checks"]) is not list or [x.get("row") for x in capture["checks"]] != list(range(1, 22)):
        raise PendingError("native-capture-row-coverage:" + stage)
    script = Path(__file__).resolve().parents[2] / "scripts/lint.py"
    script_hash = _sha(script.read_bytes())
    rows = canonical_rows(script.read_bytes(), script_hash, Path(workspace).name)
    results = []
    for check in capture["checks"]:
        _exact_keys(check, {"row", "result"}, "native-check")
        result = _json_bytes(_validate_reference_graph(job, state, check["result"]))
        number = check["row"]
        if (result["row"] != number or result["argv"] != [sys.executable, "-I", str(script), "--row", str(number), Path(workspace).name]
                or result["cwd"] != str(cwd) or result["workspace"] != str(workspace)
                or result["script_sha256"] != script_hash or result["command_sha256"] != rows[number]["command_sha256"]
                or result["source_sha256"] != state["source_sha256"] or result["catalog_sha256"] != state["catalog_sha256"]
                or result["install_sha256"] != state["install_sha256"]
                or type(result["exit"]) is not int or result["exit"] != result["child_exit"]
                or result["workspace_sha256_before"] != expected_hash or result["workspace_sha256_after"] != expected_hash):
            raise PendingError("native-child-binding-conflict:" + stage + ":" + str(number))
        stdout = _evidence_checked(job, state, result["stdout"])[2]
        stderr = _evidence_checked(job, state, result["stderr"])[2]
        record = {key: result[key] for key in ("timeout", "launch_error", "signal", "inputs_stable", "artifacts_present")}
        record["child_exit"] = result["exit"]
        verdict = lint_verdict(number, record, stdout, stderr)
        if verdict != result["verdict"]: raise PendingError("native-verdict-drift")
        results.append(result)
    return results

def _capture_stage(job, state, workspace, stage, name):
    workspace = Path(workspace); cwd = workspace.parents[2]
    expected_hash = _inventory_sha(_inventory(workspace))
    path = Path(job) / "receipts" / name
    if path.exists():
        capture = _read_json(path)
    else:
        mirrored = _mirror_citations(state["source"], workspace)
        checks = _check_native(Path(__file__).resolve().parents[2], cwd, workspace.name, job, stage, workspace,
                               state["source_sha256"], state["catalog_sha256"], state["install_sha256"])
        capture = {"schema": "tackle-migration-capture/1", "stage": stage, "workspace": str(workspace), "cwd": str(cwd),
                   "source_sha256": state["source_sha256"], "candidate_sha256": expected_hash,
                   "install_sha256": state["install_sha256"], "catalog_sha256": state["catalog_sha256"], "checks": checks, "mirrored": mirrored}
        _store_external(job, "receipts/" + name, _canonical(capture))
    _native_results(job, state, capture, workspace, cwd, stage, expected_hash)
    return _record_ref(job, state, "receipts/" + name)

def _dependencies(candidate, files, status, depends, gaps):
    """Each dependency of a next-wave brief with its board state; `T-NN [slug]` reads the declared sibling's board mirrored beside the candidate."""
    dependencies = []
    siblings = {slug: name for name, slug in _siblings(files).items()}
    for dep, slug in re.findall(r"(T-[0-9]+) \[([a-z0-9][a-z0-9-]*)\]", depends):
        board = _project_bytes(candidate.parents[2], "docs/plans/" + siblings[slug] + "/task-board.md") if slug in siblings else None
        sibling_states = dict(_board_observation({"task-board.md": board})[2]) if board is not None else {}
        state = sibling_states.get(dep, "unknown")
        dependencies.append({"task": dep, "sibling": slug, "state": state})
        if state != "Complete": gaps.append("dependency-not-complete:" + dep + " [" + slug + "]")
    for dep in re.findall(r"T-[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*", re.sub(r"T-[0-9]+ \[[a-z0-9][a-z0-9-]*\]", "", depends)):
        dependencies.append({"task": dep, "state": status.get(dep, "unknown")})
        if status.get(dep) != "Complete": gaps.append("dependency-not-complete:" + dep)
    return dependencies

def _readiness(candidate, manifest, native):
    files = _tree(candidate).files
    bucket = schema.schema_of(files)
    failures, observations = [], []
    if bucket not in {"5", "lite"}: failures.append("current-structure-required")
    Context(candidate)  # Read-only constructor checks the installed current layout.
    _, quality, states = _board_observation(files)
    status = dict(states)
    if bucket != "lite" and quality != "observed": failures.append("current-board-unknown")
    bindings = _declared_briefs(files)
    for task in manifest["context"]["next_wave"]:
        path = _brief_path(files, task, bindings)
        fields = _current_fields(files[path])
        text = schema.decode(files[path])
        gaps = []
        if status.get(task) not in {"Draft", "Ready to run"}: gaps.append("not-unstarted")
        if fields.get("Detail") != "full": gaps.append("full-next-wave-contract-required")
        if not fields.get("Write scope", "").strip(): gaps.append("missing-write-scope")
        acceptance = re.search(r"(?m)^## (?:Acceptance check|Acceptance and recovery|Check)(?:\s|$)", text)
        if acceptance is None: gaps.append("missing-acceptance-check")
        else:
            section = text[acceptance.end():]
            section = re.split(r"(?m)^## ", section, maxsplit=1)[0]
            if not re.search(r"(?ms)^```(?:sh|bash|shell)?\s*\n\S.*?^```\s*$", section):
                gaps.append("missing-acceptance-command")
        if (not fields.get("Related regression check", "").strip()
                and not re.search(r"(?m)^## (?:Regression check|Regression checks)(?:\s|$)", text)):
            gaps.append("missing-regression-check")
        dependencies = _dependencies(candidate, files, status, fields.get("Depends on", ""), gaps)
        observations.append({"task": task, "path": path, "sha256": _sha(files[path]), "fields": fields,
                             "board_state": status.get(task), "dependencies": dependencies, "findings": gaps})
        failures.extend(task + ":" + gap for gap in gaps)
    # These are the actual current installed read-only dependency/seal consumers.
    selected_native = [{"row": result["row"], "verdict": result["verdict"]} for result in native if result["row"] in {2, 7, 18, 19}]
    if len(selected_native) != 4 or any(row["verdict"] != "PASS" for row in selected_native): failures.append("native-readiness-findings")
    return {"schema": "tackle-migration-readiness/1", "source_sha256": manifest["source"]["sha256"],
            "candidate_sha256": _inventory_sha(_inventory(candidate)), "bucket": bucket,
            "next_wave": observations, "native_readonly": selected_native, "findings": failures}

def _brief_receipt_lines(data):
    lines = [line for line in schema.unfenced_lines(schema.decode(data), strict=True)
             if not line.lstrip().startswith(">")]
    baselines, errata = [], []
    for line in lines:
        if line.startswith("**Brief sha256**:"):
            match = re.fullmatch(r"\*\*Brief sha256\*\*:\s*([0-9a-f]{64})\s*", line)
            if match is None: return None
            baselines.append((match[1], line))
        elif line.startswith("**Brief erratum**:"):
            match = re.fullmatch(r"\*\*Brief erratum\*\*:\s*(D-[0-9]+)\s+·\s+sha256\s+([0-9a-f]{64})\s*", line)
            if match is None: return None
            errata.append((match[1], match[2], line))
    return baselines, errata

def _history_brief_baselines(files, task):
    values = []
    prefix = "Brief sha256 " + task + ":"
    for name in ("history-archive.md", "history.md"):
        if name not in files: continue
        for line in schema.unfenced_lines(schema.decode(files[name]), strict=True):
            if line.startswith(("- ", "* ")): line = line[2:]
            if line.startswith(prefix):
                value = line[len(prefix):].strip()
                if not re.fullmatch(r"[0-9a-f]{64}", value): return None
                values.append(value)
    return values

def _closed_receipt_gaps(files):
    """Classify one receipt gap per Complete board task, in board order."""
    _, _, rows = _board_observation(files)
    gaps = []
    for task, status in rows:
        if not task or status != "Complete": continue
        report = files.get("reports/" + task + "-report.md")
        if report is None:
            gap = "report-missing"
        else:
            lines = schema.unfenced_lines(schema.decode(report), strict=True)
            baseline_data = "\n".join(line for line in lines if line.startswith("**Brief sha256**:")).encode("utf-8")
            receipt = _brief_receipt_lines(baseline_data)
            if receipt is None or len(receipt[0]) != 1:
                gap = "report-receipt-missing"
            else:
                history = _history_brief_baselines(files, task)
                if history is None:
                    gap = "history-line-conflict"
                elif not history:
                    gap = "history-line-missing"
                elif history[0] != receipt[0][0][0]:
                    gap = "history-line-conflict"
                elif len(history) > 1:
                    gap = "duplicate-history-line"
                else:
                    continue
        gaps.append((task, gap))
    return gaps

def _closed_erratum_authorized(job, state, manifest, expected, current, task, path, native):
    """The existing R receipt/decision/row14 consumers permit only this delta.

    Identity and byte checks are mechanical. The required independent R review
    owns whether the active decision authorized this edit before it occurred.
    """
    report = "reports/" + task + "-report.md"
    if report not in expected or report not in current or path not in current: return False
    prior_records = _brief_receipt_lines(expected[report])
    current_records = _brief_receipt_lines(current[report])
    if prior_records is None or current_records is None: return False
    prior_baselines, prior_errata = prior_records
    baselines, errata = current_records
    if len(prior_baselines) > 1 or len(baselines) != 1: return False
    if prior_baselines and baselines != prior_baselines: return False
    # Keep every prior erratum literally; one new edit adds its one new receipt.
    if len(errata) != len(prior_errata) + 1 or errata[:-1] != prior_errata: return False
    old_hash, new_hash = _sha(expected[path]), _sha(current[path])
    history_before = _history_brief_baselines(expected, task)
    history_now = _history_brief_baselines(current, task)
    if history_before is None or history_now is None or len(history_before) > 1 or len(history_now) != 1: return False
    baseline = prior_baselines[0][0] if prior_baselines else history_before[0] if history_before else old_hash
    if baselines[0][0] != baseline or history_now[0] != baseline: return False
    if (prior_errata[-1][1] if prior_errata else baseline) != old_hash: return False
    decision, after_hash, literal = errata[-1]
    if after_hash != new_hash or not current[report].endswith((literal + "\n").encode("utf-8")): return False
    decisions = current.get("decisions.md")
    if decisions is None: return False
    headings = [line for line in schema.unfenced_lines(schema.decode(decisions), strict=True)
                if re.match(r"^## " + re.escape(decision) + r"(?:[ \t]|$)", line)]
    if len(headings) != 1 or not any(segment.strip() in ("✅ active", "active") for segment in headings[0].split("·")[1:]) or "superseded by" in headings[0].casefold() or "⤴" in headings[0]: return False
    if not any(result["row"] == 14 and result["verdict"] == "PASS" for result in native): return False
    # The baseline is already present in the sealed pre-event history, and the
    # immutable checkpoint carries its exact actual pre-edit brief bytes.
    transition = _read_json(Path(job) / "receipts/transition.json")
    pre_event_history = _validate_reference_graph(job, state, transition["history_before"])
    if _history_brief_baselines({"history.md": pre_event_history,
                                 **({"history-archive.md": current["history-archive.md"]} if "history-archive.md" in current else {})}, task) != [baseline]:
        return False
    review_path = Path(job) / "semantic-review.json"
    if review_path.is_symlink() or not review_path.is_file(): return False
    review = _read_json(review_path)
    _exact_keys(review, {"schema", "reviewer", "candidate_sha256", "source_sha256", "catalog_sha256", "decisions"}, "semantic-review")
    if (review["schema"] != "tackle-migration-review/1" or review["candidate_sha256"] != state["candidate_sha256"]
            or review["source_sha256"] != state["source_sha256"] or review["catalog_sha256"] != state["catalog_sha256"]
            or type(review["reviewer"]) is not str or not review["reviewer"].strip() or type(review["decisions"]) is not list):
        return False
    required_r = {row["id"] for row in manifest["obligations"] if row["family"] == "R" and row["state"] != "not-applicable"}
    if not required_r: return False
    by_id = {}
    for row in review["decisions"]:
        _exact_keys(row, {"id", "state", "evidence"}, "semantic-decision")
        if row["id"] in by_id: return False
        by_id[row["id"]] = row
    visited = set()
    for ident in required_r:
        row = by_id.get(ident)
        if row is None or row["state"] != "satisfied" or type(row["evidence"]) is not list or not row["evidence"]: return False
        for reference in row["evidence"]: _validate_reference_graph(job, state, reference, visited)
    return True

def _closed_report_body_preserved(before, after, status):
    """Permit only the existing missing Complete-report receipt, never body repair.

    This is physical shape, not knowledge of the Remains value. Actual lint and
    the separately bound R semantic review remain required before admission.
    """
    def project(data):
        kept, remains, fence = [], [], None
        for raw in data.splitlines(keepends=True):
            line = schema.decode(raw).rstrip("\r\n")
            delimiter = re.match(r"^\s{0,3}(`{3,}|~{3,})(.*)$", line)
            if fence:
                if (delimiter and delimiter[1][0] == fence[0]
                        and len(delimiter[1]) >= fence[1] and not delimiter[2].strip()):
                    fence = None
                kept.append(raw)
                continue
            if delimiter:
                fence = (delimiter[1][0], len(delimiter[1]))
                kept.append(raw)
                continue
            if not line.lstrip().startswith(">"):
                # Their exact grammar, identity and ordering are checked below
                # by the unchanged baseline/erratum consumers, not inferred here.
                if line.startswith(("**Brief sha256**:", "**Brief erratum**:")):
                    continue
                if re.match(r"^[ \t]*(?:[-*+][ \t]+)?\*\*Remains\*\*:", line):
                    remains.append(line)
            kept.append(raw)
        return (None if fence else b"".join(kept)), remains

    original, prior = project(before)
    current, receipts = project(after)
    if original is None or current is None:
        return False
    if current == original:
        return True
    if status != "Complete" or prior or len(receipts) != 1:
        return False
    receipt = receipts[0]
    if not re.fullmatch(r"[ \t]*(?:[-*+][ \t]+)?\*\*Remains\*\*:[ \t]*(?:none|O-[0-9]{2}(?:[ \t]*,[ \t]*O-[0-9]{2})*)[ \t]*", receipt):
        return False
    if not current.startswith(original):
        return False
    suffix = current[len(original):]
    if not original.endswith(b"\n") and not suffix.startswith(b"\n"):
        return False
    return suffix.strip(b"\n") == receipt.encode("utf-8")

def _physical_findings(job, state, manifest, catalog):
    _recheck_mirrors(job)
    candidate = Path(state["candidate"])
    checkpoint = Path(state["checkpoint"])
    original = _tree(checkpoint).files; current = _tree(candidate).files
    source_inventory = _inventory(checkpoint)
    directories = {path: dict(meta) for path, meta in source_inventory.items() if meta["type"] != "file"}
    expected = _adapter_chain(original, manifest["observed"]["methodology"], manifest["context"], directories=directories)
    failures = {family: [] for family in ("S", "A", "V", "Z")}
    failures["V"].extend(_selection_lifecycle_findings(job, state, manifest, candidate))
    _supported_methodology(original, catalog["target_methodology"])
    _supported_methodology(current, catalog["target_methodology"])
    failures["A"].extend(_history_usage_prefix_findings(expected, current))
    methodology = manifest["observed"]["methodology"]
    version = re.fullmatch(r"Tackle (0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(?:\.(0|[1-9][0-9]*))?(?: candidate)?", methodology) if methodology else None
    if methodology is None or (version and tuple(int(part or 0) for part in version.groups()) < (10, 2, 0)):
        failures["A"].extend("closed-receipt-incomplete:" + task for task, _ in _closed_receipt_gaps(current))
    candidate_root = candidate.parents[2]
    pre = _read_json(Path(job) / "receipts/pre-stamp.json")
    post = _read_json(Path(job) / "receipts/post-stamp.json")
    transition = _read_json(Path(job) / "receipts/transition.json")
    pre_results = _native_results(job, state, pre, candidate, candidate_root, "pre-stamp", _inventory_sha(transition["before_inventory"]))
    post_results = _native_results(job, state, post, candidate, candidate_root, "post-stamp", state["candidate_sha256"])
    if _inventory_sha(_inventory(checkpoint)) != state["checkpoint_sha256"]: failures["S"].append("checkpoint-drift")
    if schema.schema_of(current) not in {"5", "lite"}: failures["S"].append("target-structure-missing")
    try: Context(candidate)
    except ValueError as exc: failures["A"].append(str(exc))
    # Opaque records, snapshots and directories retain their original bytes/modes;
    # only the declared current procedure carriers may have operator preparation.
    allowed = {"AGENTS.md", "README.md", "task-board.md", "plan.md", "design-contract.md", "decisions.md", "questions.md", "reference.md",
               "history.md", "resource-usage.md", "current-work.md", "handoff-brief.md", "map-delta.json", "requirements-delta.md",
               "plan-view.html", "plan-view.stamp.js", ".context-lock"}
    bindings = _declared_briefs(expected)
    _, _, old_states = _board_observation(expected)
    for task, status in old_states:
        path = _brief_path(expected, task, bindings, required=False)
        if status not in {"Complete", "Skipped", "Unverifiable"} and path: allowed.add(path)
        if status in {"Complete", "Skipped", "Unverifiable"} and path and current.get(path) != expected.get(path):
            if _closed_erratum_authorized(job, state, manifest, expected, current, task, path, post_results):
                allowed.add(path)
            else:
                failures["A"].append("closed-brief-changed-without-authorized-erratum:" + task)
        report = "reports/" + task + "-report.md"
        if report in expected:
            # Existing baseline/erratum semantics are checked by real row14 and
            # independent review; dropping any prior report bytes is forbidden.
            if report not in current or not _closed_report_body_preserved(expected[report], current[report], status):
                failures["A"].append("historical-report-rewritten:" + task)
            else:
                prior_receipts = _brief_receipt_lines(expected[report])
                receipts = _brief_receipt_lines(current[report])
                if prior_receipts is None or receipts is None:
                    failures["A"].append("historical-report-receipt-invalid:" + task)
                elif ((prior_receipts[0] and receipts[0] != prior_receipts[0])
                      or receipts[1][:len(prior_receipts[1])] != prior_receipts[1]):
                    failures["A"].append("historical-report-receipt-rewritten:" + task)
            allowed.add(report)
    for path, data in expected.items():
        if path not in allowed and current.get(path) != data: failures["A"].append("preserved-bytes-drift:" + path)
    mapped_inventory = _transformed_inventory(original, expected, source_inventory, directories)
    current_inventory = _inventory(candidate)
    for path, meta in mapped_inventory.items():
        found = current_inventory.get(path)
        if found is None or found["type"] != meta["type"] or found["mode"] != meta["mode"] or found.get("target") != meta.get("target"):
            failures["S"].append("preserved-type-or-mode-drift:" + path)
    _, quality, current_states = _board_observation(current)
    if old_states != current_states: failures["A"].append("migration-changed-task-state")
    if schema.schema_of(expected) == "lite":
        source_state, candidate_state = _lite_state(expected), _lite_state(current)
        if source_state not in {"Ready", "running", "blocked"} or candidate_state != source_state:
            failures["A"].append("lite-state-unknown-closed-or-changed")
    if manifest["observed"]["classification"] == "unknown": failures["A"].append("workspace-closure-or-state-unknown")
    for label, results in (("pre-stamp", pre_results), ("post-stamp", post_results)):
        for result in results:
            allowed_verdicts = {"PASS", "WARN"} if result["row"] in {8, 13, 15, 20, 21} else {"PASS"}
            if result["verdict"] not in allowed_verdicts:
                failures["V"].append(label + ":row" + str(result["row"]) + ":" + result["verdict"])
    readiness = _readiness(candidate, manifest, post_results)
    failures["V"].extend(readiness["findings"])
    probe = Path(job) / "restore-probe"
    if _inventory_sha(_inventory(probe)) != state["checkpoint_sha256"]: failures["V"].append("restore-probe-drift")
    restore = _read_json(Path(job) / "receipts/restore-probe.json")
    if restore["restored_inventory_sha256"] != state["checkpoint_sha256"]: failures["V"].append("restore-probe-receipt-drift")
    marker = _read_json(Path(job) / "receipts/marker.json")
    if (marker["operation_id"] != state["operation_id"] or marker["target_methodology"] != catalog["target_methodology"]
            or marker["revision"] != catalog["revision"] or _sha(current.get("history.md", b"")) != marker["after_sha256"]
            or current_inventory != transition["final_inventory"]):
        failures["Z"].append("marker-stamp-transition-drift")
    if "AGENTS.md" in current and _methodology(current) != "Tackle " + catalog["target_methodology"]:
        failures["Z"].append("methodology-not-current")
    _dated_history(current["history.md"], manifest["context"]["date"], state["operation_id"], state["source_sha256"], catalog["target_methodology"], catalog["revision"])
    return failures, readiness

def _completed(job, state, *, retained_conditions=False):
    """Validate a recorded terminal poststate without publishing or repairing it."""
    _revalidate_authority(job, state)
    src, candidate = Path(state["source"]), Path(state["candidate"])
    original, adopted, stage = (Path(state[key]) for key in ("original_backup", "adopted_backup", "restore_stage"))
    if state["phase"] == "adopted":
        valid = (state["operation"] == "adopt" and src.is_dir() and not candidate.exists()
                 and original.is_dir() and not adopted.exists() and not stage.exists()
                 and _inventory_sha(_inventory(src)) == state["candidate_sha256"]
                 and _inventory_sha(_inventory(original)) == state["source_sha256"])
    elif state["phase"] == "restored":
        valid = (state["operation"] == "restore" and src.is_dir() and not candidate.exists()
                 and original.is_dir() and adopted.is_dir() and not stage.exists()
                 and _inventory_sha(_inventory(src)) == state["checkpoint_sha256"]
                 and _inventory_sha(_inventory(original)) == state["source_sha256"]
                 and _inventory_sha(_inventory(adopted)) == state["candidate_sha256"])
    else: raise PendingError("operation-not-complete")
    if not valid: raise PendingError("completed-operation-mismatch")
    admission = Path(job) / "receipts/admission.json"
    if not admission.is_file() or not any(ref["path"] == "receipts/admission.json" for ref in state["receipts"]):
        raise PendingError("completed-admission-missing")
    _validate_boundary(job, state, record=False)
    manifest = _manifest(Path(job) / "manifest.json", allow_source_missing=True)
    _, pending = _semantic_review(job, state, manifest)
    if pending: raise PendingError("completed-semantic-admission-conflict")
    if retained_conditions:
        carrier = src if state["phase"] == "adopted" else adopted
        findings = _selection_lifecycle_findings(job, state, manifest, carrier)
        if findings:
            raise PendingError("physical-admission-no-longer-valid:V:" + ",V:".join(findings))
    return 0

def _cmd_verify(args):
    job = _absolute(args.job, "job", exists=True, directory=True)
    state = _load_state(job)
    with _parent_lock(state["source"]), _existing_context_locks(state["source"], state["candidate"], state["original_backup"], state["adopted_backup"]):
        if state["phase"] in {"verified", "adopted", "restored"} or (state["phase"] == "prepared" and (job / "handoff.json").exists()):
            _require_lifecycle_receipts(job, state)
        if state["phase"] in {"adopted", "restored"}: return _completed(job, state, retained_conditions=True)
        with _context_lock(state["candidate"], required=True):
            return _verify_locked(job, state)

def _verify_locked(job, st):
    if st["phase"] not in {"prepared", "verified"}: raise PendingError("verify-phase-conflict")
    manifest, catalog = _revalidate_authority(job, st)
    _recheck_mirrors(job)
    source_path = Path(st["source"])
    if not source_path.is_dir() or _inventory_sha(_inventory(source_path)) != st["source_sha256"]:
        raise PendingError("frozen-source-drift")
    candidate = Path(st["candidate"])
    _supported_methodology(_tree(candidate).files, catalog["target_methodology"])
    if st["phase"] == "verified":
        if _inventory_sha(_inventory(candidate)) != st["candidate_sha256"]: raise PendingError("frozen-candidate-drift")
        _, pending = _semantic_review(job, st, manifest)
        if pending: raise PendingError("verified-semantic-admission-conflict")
        _validate_boundary(job, st, record=False)
        if not any(ref["path"] == "receipts/admission.json" for ref in st["receipts"]): raise PendingError("verified-admission-missing")
        findings = _selection_lifecycle_findings(job, st, manifest, candidate)
        if findings:
            print("pending physical checks: V:" + ",V:".join(findings), file=sys.stderr)
            return 1
        return 0
    if not (job / "handoff.json").exists():
        if not (job / "receipts/transition.json").exists():
            _stamp_preconditions(candidate, st, manifest, catalog)
        source_project = job / "source-project/docs/plans" / source_path.name
        if _inventory_sha(_inventory(source_project)) != st["source_sha256"]: raise PendingError("source-diagnostic-copy-drift")
        source_ref = _capture_stage(job, st, source_project, "source-diagnostic", "source-capture.json")
        transition_path = job / "receipts/transition.json"
        if not transition_path.exists():
            _capture_stage(job, st, candidate, "pre-stamp", "pre-stamp.json")
        else:
            transition = _read_json(transition_path)
            pre = _read_json(job / "receipts/pre-stamp.json")
            _native_results(job, st, pre, candidate, candidate.parents[2], "pre-stamp", _inventory_sha(transition["before_inventory"]))
            _record_ref(job, st, "receipts/pre-stamp.json")
        _record_ref(job, st, "receipts/marker.json") if (job / "receipts/marker.json").exists() else None
        _append_marker_and_stamp(candidate, st, manifest, catalog, job)
        _record_ref(job, st, "receipts/transition.json")
        _record_ref(job, st, "receipts/marker.json")
        st["candidate_sha256"] = _inventory_sha(_inventory(candidate))
        _capture_stage(job, st, candidate, "post-stamp", "post-stamp.json")
        _capture_lifecycle(job, st, candidate)
        probe = job / "restore-probe"
        if not probe.exists(): _copy_bytes(st["checkpoint"], probe)
        if _inventory_sha(_inventory(probe)) != st["checkpoint_sha256"]: raise PendingError("restore-probe-inventory-mismatch")
        probe_workspace = job / "restore-diagnostic-project/docs/plans" / source_path.name
        if not probe_workspace.exists():
            probe_workspace.parent.mkdir(parents=True, exist_ok=True)
            _copy_bytes(probe, probe_workspace)
        if _inventory_sha(_inventory(probe_workspace)) != st["checkpoint_sha256"]: raise PendingError("restore-diagnostic-copy-drift")
        probe_ref = _capture_stage(job, st, probe_workspace, "restore-diagnostic", "restore-diagnostic.json")
        def diagnostic(ref):
            capture = _read_json(job / ref["path"])
            return [(r["row"], r["exit"], r["signal"], r["timeout"], r["verdict"])
                    for r in (_read_json(job / item["result"]["path"]) for item in capture["checks"])]
        if diagnostic(source_ref) != diagnostic(probe_ref): raise PendingError("restore-probe-native-diagnostic-mismatch")
        restore = {"schema": "tackle-migration-restore/1", "checkpoint_sha256": st["checkpoint_sha256"],
                   "restored_inventory_sha256": _inventory_sha(_inventory(probe)), "restored_workspace": str(probe),
                   "diagnostic_workspace": str(probe_workspace), "diagnostic_inventory_sha256": _inventory_sha(_inventory(probe_workspace)),
                   "diagnostic": probe_ref, "source_diagnostic": source_ref}
        _store_external(job, "receipts/restore-probe.json", _canonical(restore)); _record_ref(job, st, "receipts/restore-probe.json")
        failures, readiness = _physical_findings(job, st, manifest, catalog)
        _store_external(job, "receipts/readiness.json", _canonical(readiness)); _record_ref(job, st, "receipts/readiness.json")
        physical = {"schema": "tackle-migration-physical/1", "candidate_sha256": st["candidate_sha256"],
                    "source_sha256": st["source_sha256"], "checkpoint_sha256": st["checkpoint_sha256"],
                    "install_sha256": st["install_sha256"], "catalog_sha256": st["catalog_sha256"],
                    "findings": failures, "receipts": list(st["receipts"])}
        _store_external(job, "receipts/physical.json", _canonical(physical)); _record_ref(job, st, "receipts/physical.json")
        handoff = {"schema": "tackle-migration-handoff/1", "operation_id": st["operation_id"], "source_sha256": st["source_sha256"],
                   "candidate_sha256": st["candidate_sha256"], "checkpoint_sha256": st["checkpoint_sha256"],
                   "install_sha256": st["install_sha256"], "catalog_sha256": st["catalog_sha256"], "receipts": list(st["receipts"])}
        _store_external(job, "handoff.json", _canonical(handoff)); _record_ref(job, st, "handoff.json")
        _write_state(job, st)
    else:
        handoff = _read_json(job / "handoff.json")
        if handoff.get("operation_id") != st["operation_id"] or handoff.get("candidate_sha256") != st["candidate_sha256"]:
            raise PendingError("stale-frozen-handoff")
        if _inventory_sha(_inventory(candidate)) != st["candidate_sha256"]: raise PendingError("frozen-candidate-drift")
    # Source/candidate/resource identities are frozen before inspecting causal rows.
    review, pending = _semantic_review(job, st, manifest)
    if pending:
        for ident in pending:
            decision = next((row for row in review["decisions"] if row["id"] == ident), None) if review else None
            status = decision["state"] if decision else "unknown"
            print("pending semantic decision " + ident + " state " + status + ": semantic-review.json", file=sys.stderr)
        return 1
    failures, readiness = _physical_findings(job, st, manifest, catalog)
    if any(failures.values()):
        print("pending physical checks: " + "; ".join(family + ":" + ",".join(items) for family, items in failures.items() if items), file=sys.stderr)
        return 1
    _validate_boundary(job, st)
    _revalidate_authority(job, st)
    if (_inventory_sha(_inventory(source_path)) != st["source_sha256"]
            or _inventory_sha(_inventory(candidate)) != st["candidate_sha256"]):
        raise PendingError("frozen-source-or-candidate-drift")
    review_ref = _record_ref(job, st, "semantic-review.json")
    boundary = _read_json(job / "boundary.json")
    evidence = [ref for decision in review["decisions"] for ref in decision["evidence"]] + boundary["evidence"]
    admission = {"schema": "tackle-migration-admission/1", "reviewer": review["reviewer"], "candidate_sha256": st["candidate_sha256"],
                 "source_sha256": st["source_sha256"], "catalog_sha256": st["catalog_sha256"], "review": review_ref, "evidence": evidence}
    _store_external(job, "receipts/admission.json", _canonical(admission)); _record_ref(job, st, "receipts/admission.json")
    st["phase"] = "verified"; _write_state(job, st)
    return 0

def _cmd_adopt(args):
    job = _absolute(args.job, "job", exists=True, directory=True); st = _load_state(job)
    if st["phase"] in {"adopted", "restored"}:
        with _parent_lock(st["source"]), _existing_context_locks(st["source"], st["original_backup"], st["adopted_backup"]):
            _require_lifecycle_receipts(job, st)
            return _completed(job, st, retained_conditions=True)
    if st["operation"] != "adopt": raise PendingError("wrong-operation")
    if st["phase"] not in {"verified", "adopt-intent", "original-backed-up", "candidate-promoted", "adopted"}:
        raise PendingError("adoption-not-verified")
    src, candidate, backup = Path(st["source"]), Path(st["candidate"]), Path(st["original_backup"])
    with _parent_lock(src), _existing_context_locks(src, candidate, backup):
        _require_lifecycle_receipts(job, st)
        if Path(st["restore_stage"]).exists() or Path(st["adopted_backup"]).exists():
            raise PendingError("adopt-unexpected-restore-carrier")
        manifest, catalog = _revalidate_authority(job, st)
        _, pending = _semantic_review(job, st, manifest)
        if pending: raise PendingError("semantic-admission-no-longer-valid")
        _validate_boundary(job, st, record=False)
        if not any(ref["path"] == "receipts/admission.json" for ref in st["receipts"]):
            raise PendingError("admission-missing")
        if candidate.exists():
            with _context_lock(candidate, required=True):
                failures, _ = _physical_findings(job, st, manifest, catalog)
                if any(failures.values()): raise PendingError("physical-admission-no-longer-valid")
        else:
            findings = _selection_lifecycle_findings(job, st, manifest, src)
            if findings:
                raise PendingError("physical-admission-no-longer-valid:V:" + ",V:".join(findings))
        source_exists, cand_exists, backup_exists = src.exists(), candidate.exists(), backup.exists()
        src_hash = _inventory_sha(_inventory(src)) if source_exists else None
        cand_hash = _inventory_sha(_inventory(candidate)) if cand_exists else None
        backup_hash = _inventory_sha(_inventory(backup)) if backup_exists else None
        states = (source_exists, cand_exists, backup_exists)
        if states == (True, True, False) and src_hash == st["source_sha256"] and cand_hash == st["candidate_sha256"]:
            if st["phase"] not in {"verified", "adopt-intent"}: raise PendingError("adopt-physical-state-regressed")
            if st["phase"] != "adopt-intent":
                st["phase"] = "adopt-intent"; _write_state(job, st)
            os.rename(src, backup); _fsync_dir(src.parent); _fsync_dir(backup.parent)
            st["phase"] = "original-backed-up"; _write_state(job, st)
            states = (False, True, True)
        if states == (False, True, True):
            if _inventory_sha(_inventory(candidate)) != st["candidate_sha256"] or _inventory_sha(_inventory(backup)) != st["source_sha256"]:
                raise PendingError("adopt-intermediate-inventory-conflict")
            if st["phase"] not in {"adopt-intent", "original-backed-up"}:
                raise PendingError("adopt-phase-physical-conflict")
            os.rename(candidate, src); _fsync_dir(candidate.parent); _fsync_dir(src.parent)
            st["phase"] = "candidate-promoted"; _write_state(job, st)
            st["phase"] = "adopted"; _write_state(job, st)
            states = (True, False, True)
        if states == (True, False, True):
            if st["phase"] not in {"original-backed-up", "candidate-promoted", "adopted"}:
                raise PendingError("adopt-phase-physical-conflict")
            if _inventory_sha(_inventory(src)) != st["candidate_sha256"] or _inventory_sha(_inventory(backup)) != st["source_sha256"]:
                raise PendingError("completed-operation-mismatch")
            if st["phase"] != "adopted":
                st["phase"] = "adopted"; _write_state(job, st)
            return 0
        raise PendingError("adopt-physical-conflict")

def _cmd_restore(args):
    job = _absolute(args.job, "job", exists=True, directory=True); st = _load_state(job)
    if st["phase"] not in {"adopted", "restore-intent", "adopted-backed-up", "restored"}:
        raise PendingError("restore-requires-adopted")
    src, backup = Path(st["source"]), Path(st["adopted_backup"])
    checkpoint = Path(st["checkpoint"]); stage = Path(st["restore_stage"])
    with _parent_lock(src), _existing_context_locks(src, backup, st["original_backup"]):
        if st["phase"] == "restored": return _completed(job, st)
        _revalidate_authority(job, st)
        _validate_boundary(job, st, record=False)
        if Path(st["candidate"]).exists(): raise PendingError("restore-unexpected-candidate-carrier")
        if not any(ref["path"] == "receipts/admission.json" for ref in st["receipts"]):
            raise PendingError("restore-admission-missing")
        if not stage.exists() and src.exists() and _inventory_sha(_inventory(src)) == st["candidate_sha256"]:
            _copy_bytes(checkpoint, stage)
        # Exact checkpoint inventory can legitimately omit .context-lock. Never
        # invent a persistent lock in the restored source. Parent lock plus bound
        # observed quiescence remains required; hold every existing stage inode.
        with _existing_context_locks(stage):
            src_exists, stage_exists, backup_exists = src.exists(), stage.exists(), backup.exists()
            src_hash = _inventory_sha(_inventory(src)) if src_exists else None
            stage_hash = _inventory_sha(_inventory(stage)) if stage_exists else None
            backup_hash = _inventory_sha(_inventory(backup)) if backup_exists else None
            state = (src_exists, stage_exists, backup_exists)
            if state == (True, True, False) and src_hash == st["candidate_sha256"] and stage_hash == st["checkpoint_sha256"]:
                if st["phase"] not in {"adopted", "restore-intent"}:
                    raise PendingError("restore-physical-state-regressed")
                st["phase"] = "restore-intent"; st["operation"] = "restore"; _write_state(job, st)
                os.rename(src, backup); _fsync_dir(src.parent); _fsync_dir(backup.parent)
                st["phase"] = "adopted-backed-up"; _write_state(job, st)
                state = (False, True, True)
            if state == (False, True, True):
                if st["phase"] not in {"restore-intent", "adopted-backed-up"}:
                    raise PendingError("restore-phase-physical-conflict")
                if (_inventory_sha(_inventory(stage)) != st["checkpoint_sha256"]
                        or _inventory_sha(_inventory(backup)) != st["candidate_sha256"]):
                    raise PendingError("restore-intermediate-inventory-conflict")
                os.rename(stage, src); _fsync_dir(stage.parent); _fsync_dir(src.parent)
                st["phase"] = "restored"; _write_state(job, st)
                state = (True, False, True)
            if state == (True, False, True):
                if st["phase"] not in {"adopted-backed-up", "restored"}:
                    raise PendingError("restore-phase-physical-conflict")
                if _inventory_sha(_inventory(src)) != st["checkpoint_sha256"] or _inventory_sha(_inventory(backup)) != st["candidate_sha256"]:
                    raise PendingError("completed-restore-mismatch")
                if st["phase"] != "restored":
                    st["phase"] = "restored"; _write_state(job, st)
                return 0
            raise PendingError("restore-physical-conflict")

def _git(repo, *arguments):
    """One read-only git query in the named source repository; never run in an isolated copy."""
    environment = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    child = subprocess.run(["git", "--no-optional-locks", "-C", str(repo), *arguments], capture_output=True, env=environment, timeout=GIT_TIMEOUT)
    return child.returncode, child.stdout

def _sealed_prefix(repo, commit, path, ledger):
    """Verify the adoption evidence in the source repository and return (length, sha256, blob id) of the waived prefix.

    The commit must exist, `<commit>:<path>` must be a blob whose bytes are an exact, line-ended prefix of the
    current ledger, and the blob id must be git's id of those bytes. Nothing is taken from the operator's word."""
    if not (Path(repo) / ".git").exists(): raise MigrationError("usage-prefix-needs-source-repository")
    code, out = _git(repo, "rev-parse", "--verify", "--quiet", commit + "^{commit}")
    if code != 0 or out.strip().decode("ascii", "replace") != commit: raise PendingError("usage-prefix-refused:commit-not-found")
    code, out = _git(repo, "rev-parse", "--verify", "--quiet", commit + ":" + path)
    blob = out.strip().decode("ascii", "replace")
    if code != 0 or _git(repo, "cat-file", "-t", blob) != (0, b"blob\n"): raise PendingError("usage-prefix-refused:not-a-blob-at-commit")
    code, data = _git(repo, "cat-file", "blob", blob)
    if code != 0 or hashlib.sha1(b"blob %d\x00" % len(data) + data).hexdigest() != blob: raise PendingError("usage-prefix-refused:blob-id-differs")
    if not data or not ledger.startswith(data): raise PendingError("usage-prefix-refused:not-a-prefix")
    if not data.endswith(b"\n"): raise PendingError("usage-prefix-refused:not-at-line-boundary")
    return len(data), _sha(data), blob

def _cmd_usage_prefix(args):
    """Seal the approved historical prefix of resource-usage.md from git evidence and print its record.

    Stage 1, provenance, runs only here, in the source repository: the commit, the blob at the path and its bytes.
    The isolated stages (lint row 16, verify's captures, an exported copy) re-check only the sealed bytes.
    With --write, and only when an active owner decision already holds the approval line and row 16 then passes on an
    isolated copy, the record is created; the ledger is never written."""
    root = _absolute(args.workspace, "workspace", exists=True, directory=True)
    repo = _absolute(args.repo, "repository", exists=True, directory=True)
    if not re.fullmatch(r"[0-9a-f]{40}", args.commit) or not re.fullmatch(r"[^ /][^ ]*", args.path) or ".." in args.path.split("/"):
        raise MigrationError("invalid-usage-prefix-argument:Evidence")
    if not re.fullmatch(r"D-[0-9]+", args.decision): raise MigrationError("invalid-usage-prefix-argument:Decision")
    files = dict(_tree(root).files)
    if schema.schema_of(files) not in {"5", "lite"}: raise MigrationError("usage-prefix-requires-current-structure")
    if USAGE_PREFIX in files and args.write: raise PendingError("usage-prefix-record-exists")
    size, digest, blob = _sealed_prefix(repo, args.commit, args.path, files.get("resource-usage.md", b""))
    value = {"Schema": "tackle-usage-prefix/1", "Ledger": "resource-usage.md", "Bytes": str(size), "SHA-256": digest,
             "Evidence": args.commit + " " + args.path, "Git blob": blob, "Decision": args.decision}
    record = "".join("%s: %s\n" % (key, value[key]) for key, _ in _PREFIX_LINES).encode("utf-8")
    files[USAGE_PREFIX] = record
    _, reason = _usage_prefix_record(files)
    if reason and reason != "decision-does-not-quote-it": raise PendingError("usage-prefix-refused:" + reason)
    sys.stdout.write(record.decode("utf-8"))
    sys.stdout.write(_approval_line(value) + "\n")
    if not args.write: return 0
    if reason: raise PendingError("usage-prefix-refused:" + reason)
    install = Path(__file__).resolve().parents[2]
    with tempfile.TemporaryDirectory() as temporary:
        workspace = Path(os.path.realpath(temporary)) / "docs" / "plans" / root.name
        workspace.parent.mkdir(parents=True)
        _materialize(files, workspace)
        argv = [sys.executable, "-I", str(install / "scripts" / "lint.py"), "--row", "16", root.name]
        stdout, stderr, child_exit, child_signal, timed_out, launch_error, _, _, _ = _run_lint_row(argv, workspace.parents[2])
        verdict = lint_verdict(int(argv[4]), {"child_exit": child_exit, "signal": child_signal, "timeout": timed_out,
                                    "launch_error": launch_error, "inputs_stable": True, "artifacts_present": True}, stdout, stderr)
    if verdict != "PASS": raise PendingError("failing-rows-outside-prefix")
    fd = os.open(root / USAGE_PREFIX, os.O_WRONLY | os.O_CREAT | os.O_EXCL | _NOFOLLOW, 0o644)
    with os.fdopen(fd, "wb") as stream:
        stream.write(record); stream.flush(); os.fsync(stream.fileno())
    return 0

def _initiative_spec(data):
    import re

    def fail(message):
        raise MigrationError(message)

    def slug(value):
        return (
            isinstance(value, str)
            and len(value) <= 128
            and re.fullmatch(r"[a-z0-9][a-z0-9.-]*", value) is not None
            and not value.endswith(".")
        )

    def identity(value):
        if not isinstance(value, str):
            return None
        match = re.fullmatch(r"([a-z0-9][a-z0-9.-]*):(T-[0-9]{2,})", value)
        if not match or not slug(match.group(1)):
            return None
        return match.groups()

    required = {"operation", "parent", "version", "revision", "children",
                "sources", "mapping", "contracts"}
    if not isinstance(data, dict) or set(data) != required:
        fail("Invalid specification keys")
    if not slug(data["operation"]) or not slug(data["parent"]):
        fail("Invalid slug")
    if (not isinstance(data["version"], str)
            or re.fullmatch(r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\."
                            r"(?:0|[1-9][0-9]*)", data["version"]) is None):
        fail("Invalid version")
    if type(data["revision"]) is not int or data["revision"] <= 0:
        fail("Invalid revision")

    children = data["children"]
    if not isinstance(children, dict) or not children:
        fail("Invalid children")
    if any(not slug(child) for child in children):
        fail("Invalid child slug")
    features = list(children.values())
    if any(not isinstance(feature, str) or not feature for feature in features):
        fail("Invalid feature ID")
    if len({feature.casefold() for feature in features}) != len(features):
        fail("Duplicate feature IDs")

    members = [data["parent"], *children]
    if len({member.casefold() for member in members}) != len(members):
        fail("Duplicate members")
    sources = data["sources"]
    if not isinstance(sources, list) or not sources:
        fail("Invalid sources")
    if any(not slug(source) for source in sources):
        fail("Invalid source slug")
    if len({source.casefold() for source in sources}) != len(sources):
        fail("Duplicate sources")
    if data["parent"] not in sources or not set(sources) <= set(members):
        fail("Invalid relation between sources and members")

    mapping = data["mapping"]
    if not isinstance(mapping, dict):
        fail("Invalid mapping")
    for source, destination in mapping.items():
        src, dst = identity(source), identity(destination)
        if src is None or dst is None:
            fail("Invalid task identity")
        if src[0] not in sources or dst[0] not in members or src[1] != dst[1]:
            fail("Invalid mapping entry")
    if len(set(mapping.values())) != len(mapping):
        fail("Duplicate destinations")

    contracts = data["contracts"]
    if not isinstance(contracts, list):
        fail("Invalid contracts")
    seen = set()
    for contract in contracts:
        if not isinstance(contract, dict) or set(contract) != {"from", "to", "receipt"}:
            fail("Invalid contract")
        producer, consumer = identity(contract["from"]), identity(contract["to"])
        if producer is None or consumer is None:
            fail("Invalid contract identity")
        if producer[0] not in members or consumer[0] not in members:
            fail("Unknown contract member")
        if producer[0] == consumer[0] or producer[0] == data["parent"]:
            fail("Invalid external edge")
        if contract["receipt"] is not None:
            fail("Receipt not allowed")
        edge = (contract["from"], contract["to"])
        if edge in seen:
            fail("Duplicate contract")
        seen.add(edge)
    return data


def _initiative_mapping(spec, tasks):
    mapping = spec["mapping"]
    if set(mapping) != tasks:
        raise MigrationError("The mapping does not exactly cover the source tasks")
    destinations = set(mapping.values())
    members = {spec["parent"], *spec["children"]}
    if {destination.split(":", 1)[0] for destination in destinations} != members:
        raise MigrationError("Every member must receive tasks")
    return dict(mapping)


def _initiative_contracts(spec, edges):
    tasks = set(spec["mapping"].values())
    adjacency = {task: set() for task in tasks}
    indegree = {task: 0 for task in tasks}
    external = set()

    for edge in edges:
        producer, consumer = edge
        adjacency[producer].add(consumer)
        indegree[consumer] += 1
        producer_member = producer.split(":", 1)[0]
        consumer_member = consumer.split(":", 1)[0]
        if producer_member != consumer_member:
            external.add(edge)

    ready = [task for task, degree in indegree.items() if degree == 0]
    visited = 0
    while ready:
        task = ready.pop()
        visited += 1
        for consumer in adjacency[task]:
            indegree[consumer] -= 1
            if indegree[consumer] == 0:
                ready.append(consumer)
    if visited != len(tasks):
        raise MigrationError("Task cycle")

    contracts = {(contract["from"], contract["to"]) for contract in spec["contracts"]}
    if external != contracts:
        raise MigrationError("External edges do not match the contracts")


def _initiative_edges(spec, dependencies, settled):
    import re

    def plain(value):
        value = value.strip()
        match = re.fullmatch(r"(`+)(.*?)\1", value)
        return match.group(2).strip() if match else value

    mapping = _initiative_mapping(spec, set(dependencies))
    destinations = set(mapping.values())
    parent = spec["parent"]
    edges, local, accepted = set(), {}, []

    for source, value in dependencies.items():
        consumer = mapping[source]
        consumer_member = consumer.split(":", 1)[0]
        source_member = source.split(":", 1)[0]
        local_tasks, seen = [], set()
        text = plain(value)

        for item in [] if text == "none" else text.split(","):
            match = re.fullmatch(
                r"\s*(T-[0-9]{2,})(?:\s+\[([a-z0-9][a-z0-9.-]*)\])?\s*",
                plain(item),
            )
            if match is None:
                raise MigrationError("Malformed dependency")
            task, sibling = match.groups()
            producer_source = f"{sibling or source_member}:{task}"
            if producer_source in seen:
                raise MigrationError("Duplicate dependency")
            seen.add(producer_source)
            if producer_source not in mapping:
                raise MigrationError("Unknown dependency")

            producer = mapping[producer_source]
            producer_member, producer_task = producer.split(":", 1)
            if producer_member == parent and consumer_member != parent:
                if producer_source not in settled:
                    raise MigrationError(
                        "Parent producer is not Complete with a report: " + producer
                    )
                accepted.append({
                    "consumer": consumer,
                    "producer": producer,
                    "report_sha256": settled[producer_source],
                })
                continue
            edges.add((producer, consumer))
            if producer_member == consumer_member:
                local_tasks.append(producer_task)

        local[consumer] = ", ".join(local_tasks) if local_tasks else "none"

    for contract in spec["contracts"]:
        producer, consumer = contract["from"], contract["to"]
        if consumer.split(":", 1)[0] == parent:
            if producer not in destinations or consumer not in destinations:
                raise MigrationError("Contract names an unknown task")
            edges.add((producer, consumer))

    _initiative_contracts(spec, edges)
    accepted.sort(key=lambda entry: (entry["consumer"], entry["producer"]))
    return local, accepted


def _initiative_tables(text):
    import re

    def fail(message):
        raise MigrationError(message)

    def cells(line):
        line = line.strip()
        if not line.startswith("|"):
            return None
        result, cell = [], []
        i, code_ticks = 1, 0
        while i < len(line):
            char = line[i]
            if char == "\\":
                if i + 1 >= len(line):
                    fail("Trailing escape in table")
                cell.append(line[i:i + 2])
                i += 2
            elif char == "`":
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
            elif char == "|" and code_ticks == 0:
                result.append("".join(cell).strip())
                cell = []
                i += 1
            else:
                cell.append(char)
                i += 1
        if code_ticks:
            fail("Unclosed code span in table")
        if cell:
            result.append("".join(cell).strip())
        return result

    def plain(value):
        value = value.strip()
        match = re.fullmatch(r"(`+)(.*?)\1", value)
        return match.group(2).strip() if match else value

    def separator(row, count):
        return (row is not None and len(row) == count
                and all(re.fullmatch(r":?-{3,}:?", c) for c in row))

    lines = text.splitlines(keepends=True)
    task_header = ["Task", "What", "Brief", "Depends on", "Status", "Verification"]
    obligation_header = [
        "Obligation", "What", "Owner", "Trigger", "State",
        "Discharge check", "Reference",
    ]

    first = None
    for i, line in enumerate(lines):
        if line.lstrip().startswith("|"):
            row = cells(line)
            if row == task_header:
                first = i
                break
            fail("Unsupported table before task table")
    if first is None:
        fail("Missing task table")

    header = "".join(lines[:first])
    if not re.search(r"(?m)^Schema: tackle-workspace/5[ \t]*\r?$", header):
        fail("Missing workspace schema")

    def read_table(start, expected, prefix):
        if start + 1 >= len(lines) or not separator(cells(lines[start + 1]), len(expected)):
            fail("Missing or invalid table separator")
        entries = {}
        i = start + 2
        while i < len(lines) and lines[i].lstrip().startswith("|"):
            row = cells(lines[i])
            if len(row) != len(expected):
                fail("Invalid table row width")
            key = plain(row[0])
            if not re.fullmatch(prefix + r"-[0-9]{2,}", key):
                fail("Invalid table identifier")
            if key in entries:
                fail("Duplicate table identifier")
            entries[key] = row
            i += 1
        return entries, i

    tasks, i = read_table(first, task_header, "T")
    obligations = {}
    while i < len(lines) and not lines[i].strip():
        i += 1
    if i < len(lines) and lines[i].strip() == "## Obligations":
        i += 1
        while i < len(lines) and not lines[i].strip():
            i += 1
        if i == len(lines):
            fail("Obligations heading without table")
    if i < len(lines):
        if cells(lines[i]) != obligation_header:
            fail("Unsupported content after task table")
        obligations, i = read_table(i, obligation_header, "O")
    if any(line.strip() for line in lines[i:]):
        fail("Unsupported content after obligation table")
    return header, tasks, obligations


def _initiative_render(header, tasks, obligations):
    if header and not header.endswith(("\n", "\r")):
        raise MigrationError("Header must end at a line boundary")

    task_header = ["Task", "What", "Brief", "Depends on", "Status", "Verification"]
    obligation_header = [
        "Obligation", "What", "Owner", "Trigger", "State",
        "Discharge check", "Reference",
    ]

    def table(columns, entries):
        lines = [
            "| " + " | ".join(columns) + " |",
            "|" + "|".join("---" for _ in columns) + "|",
        ]
        lines.extend("| " + " | ".join(row) + " |" for row in entries.values())
        return "\n".join(lines) + "\n"

    text = (header + table(task_header, tasks) + "\n## Obligations\n\n"
            + table(obligation_header, obligations))
    return text.encode("utf-8")


def _initiative_inventory(spec, plans: Path):
    import os
    import stat

    plans = Path(plans)
    sources_names = spec["sources"]
    members = set(sources_names) | set(spec["children"]) | {spec["parent"]}
    folded = {_fold(name): name for name in members}

    entries = {}
    for name in os.listdir(plans):
        if name.startswith("."):
            continue
        key = _fold(name)
        if key in entries and entries[key] != name:
            raise MigrationError("ambiguous-plan:" + name)
        entries[key] = name
        if key in folded and folded[key] != name:
            raise MigrationError("plan-name-collision:" + name)

    sources, before = {}, {}
    neighbors = _initiative_neighbors(plans, members)
    for name in entries.values():
        if name not in members:
            continue
        path = plans / name
        info = path.lstat()
        if stat.S_ISLNK(info.st_mode):
            raise MigrationError("plan-link-refused:" + name)
        if not stat.S_ISDIR(info.st_mode):
            raise MigrationError("plan-destination-collision:" + name)
        if name not in sources_names:
            raise MigrationError("plan-destination-collision:" + name)
        files, inventory, digest = _initiative_snapshot(path)
        tree = _Tree(files, inventory)
        tree.root_mode = stat.S_IMODE(info.st_mode)
        sources[name] = tree
        before[name] = digest

    for name in sources_names:
        if name not in sources:
            raise MigrationError("missing-source:" + name)
    for name in members - set(sources_names):
        before[name] = None
    return sources, before, neighbors


def _initiative_project(spec, sources):
    import json
    import posixpath
    import re

    token_pattern = re.compile(r"""[^\s`"'()\[\]{}<>|,;:#?!=*~“”‘’«»…—]+""")

    def fail(message):
        raise MigrationError(message)

    def plain(value):
        value = value.strip()
        match = re.fullmatch(r"(`+)(.*?)\1", value)
        return match.group(2).strip() if match else value

    def put(files, path, content):
        if path in files:
            fail("File collision: " + path)
        files[path] = content

    def encode(value, what):
        try:
            return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        except (TypeError, ValueError, UnicodeEncodeError) as exc:
            raise MigrationError("Invalid initiative " + what) from exc

    def rooted(member, path):
        return "docs/plans/" + member + "/" + path

    def resolve(token, member, directory, present):
        if token.startswith("/"):
            return None
        base = "docs/plans/" + member
        for parts in ((base, directory, token), (base, token), (token,)):
            full = posixpath.normpath(posixpath.join(*parts))
            if full in present:
                return full
        return None

    def cited(content):
        try:
            text = content.decode("utf-8")
        except UnicodeDecodeError:
            return ()
        found = {match[0].rstrip(".") for match in token_pattern.finditer(text)}
        return [token for token in found
                if token.rstrip("/").rsplit("/", 1)[-1] in names]

    allowed_statuses = {
        "Draft", "Ready to run", "Blocked", "Waiting on owner",
        "Unverifiable", "Complete", "Skipped",
    }
    members = set(spec["sources"]) | set(spec["children"]) | {spec["parent"]}

    result, headers, tasks, obligations = {}, {}, {}, {}
    dependencies, settled, records = {}, {}, {}

    for member in members:
        files = sources.get(member, {})
        if "initiative.json" in files:
            fail("Initiative descriptor already exists")
        for path in files:
            if "\\" in path:
                fail("Invalid source path or content")
            if path.startswith("tasks/") and not re.fullmatch(
                    r"tasks/T-[0-9]{2,}\.md", path):
                fail("Noncanonical task directory")
            parts = path.split("/")
            if len(parts) > 2 and parts[0] == "verification-records":
                records.setdefault((member, parts[1]), []).append(path)
        result[member] = dict(files)

        if member not in sources:
            headers[member] = (
                "# Task board — " + member + "\n\nSchema: tackle-workspace/5\n\n"
            )
            tasks[member], obligations[member] = {}, {}
            continue
        if "task-board.md" not in files:
            fail("Missing task board")
        try:
            text = files["task-board.md"].decode("utf-8")
        except UnicodeDecodeError as exc:
            raise MigrationError("Invalid task board encoding") from exc
        headers[member], tasks[member], obligations[member] = _initiative_tables(text)
        for task, row in tasks[member].items():
            status = plain(row[4])
            if status not in allowed_statuses:
                fail("Invalid task status")
            key = member + ":" + task
            dependencies[key] = row[3]
            report = files.get("reports/" + task + "-report.md")
            if status == "Complete" and report is not None:
                settled[key] = _sha(report)

    origin_files = {
        rooted(member, path) for member, files in sources.items() for path in files
    }
    names = {path.rsplit("/", 1)[1] for path in origin_files}

    local_edges, accepted = _initiative_edges(spec, dependencies, settled)
    mapping = spec["mapping"]
    if dependencies and all(
        plain(row[4]) == "Complete"
        for member_tasks in tasks.values()
        for row in member_tasks.values()
    ):
        fail("Cannot adopt a complete task set")

    new_tasks = {member: {} for member in members}
    new_obligations = {member: {} for member in members}
    moves = []
    documents = [
        (source, "task-board.md", source, headers[source].encode("utf-8"))
        for source in sources
    ]

    for source_key, destination_key in mapping.items():
        source, task = source_key.split(":", 1)
        destination = destination_key.split(":", 1)[0]
        row = list(tasks[source][task])
        row[3] = local_edges[destination_key]
        new_tasks[destination][task] = row
        documents.append((source, "task-board.md", destination,
                          " | ".join(row).encode("utf-8")))
        if source != destination:
            moves.append((source, destination, task))

    for contract in spec["contracts"]:
        member, task = contract["to"].split(":", 1)
        if plain(new_tasks[member][task][4]) == "Complete":
            fail("Complete contract consumer has no receipt")

    for source, entries in obligations.items():
        for obligation, row in entries.items():
            owner = plain(row[2])
            destination = source
            if re.fullmatch(r"T-[0-9]{2,}", owner):
                key = source + ":" + owner
                if key not in mapping:
                    fail("Unknown obligation owner")
                destination = mapping[key].split(":", 1)[0]
            elif re.search(r"T-[0-9]{2,}", owner):
                fail("Ambiguous obligation owner")
            if obligation in new_obligations[destination]:
                fail("Obligation collision")
            new_obligations[destination][obligation] = list(row)
            documents.append((source, "task-board.md", destination,
                              " | ".join(row).encode("utf-8")))

    moved, incoming = {}, {}
    for source, destination, task in moves:
        task_path = "tasks/" + task + ".md"
        report_path = "reports/" + task + "-report.md"
        if task_path not in sources[source]:
            fail("Missing task file: " + task_path)
        paths = [task_path]
        if report_path in sources[source]:
            paths.append(report_path)
        elif plain(tasks[source][task][4]) == "Complete":
            fail("Missing task file: " + report_path)
        for path in paths:
            moved[(source, path)] = destination
            incoming[(destination, path)] = source
        if (destination, task) in records:
            fail("Verification records collision: " + destination + ":" + task)
        for path in records.get((source, task), []):
            incoming[(destination, path)] = source

    boards = {
        member: _initiative_render(
            headers[member], new_tasks[member], new_obligations[member]
        )
        for member in members
    }

    for source, path in moved:
        del result[source][path]
    for (destination, path), source in incoming.items():
        put(result[destination], path, sources[source][path])

    documents.extend(
        (incoming.get((member, path), member), path, member, content)
        for member, files in result.items()
        for path, content in files.items()
        if path != "task-board.md"
    )

    for member in members:
        result[member]["task-board.md"] = boards[member]
        if member not in sources:
            origins = sorted({source for source, destination, _ in moves
                              if destination == member})
            history = "# History\n\nOrigin: " + ", ".join(origins) + "\n"
            put(result[member], "history.md", history.encode("utf-8"))

    # New repository path -> repository path the same file had before.
    origin_of = {
        rooted(member, path): rooted(incoming.get((member, path), member), path)
        for member, files in result.items()
        for path in files
    }

    relocated, cache = set(), {}
    for source, path, member, content in documents:
        if id(content) not in cache:
            cache[id(content)] = cited(content)
        directory = posixpath.dirname(path)
        for token in cache[id(content)]:
            before = resolve(token, source, directory, origin_files)
            if before is None:
                continue
            now = resolve(token, member, directory, origin_of)
            if now is not None and origin_of[now] == before:
                continue
            _, _, owner, owned = before.split("/", 3)
            relocated.add((rooted(member, path), token, before,
                           rooted(moved.get((owner, owned), owner), owned)))
    relocated = [
        dict(zip(("file", "reference", "from", "to"), entry))
        for entry in sorted(relocated)
    ]

    for member in members:
        if member == spec["parent"]:
            descriptor = {
                "schema": "tackle-initiative/1",
                "version": spec["version"],
                "revision": spec["revision"],
                "children": spec["children"],
                "contracts": spec["contracts"],
                "integration": None,
            }
        else:
            descriptor = {
                "schema": "tackle-initiative/1",
                "parent": spec["parent"],
                "feature": spec["children"][member],
            }
        put(result[member], "initiative.json", encode(descriptor, "descriptor"))
        put(result[member], "initiative-origins.json", encode({
            "schema": "tackle-initiative-origins/1",
            "tasks": mapping,
            "accepted_inputs": [
                entry for entry in accepted
                if entry["consumer"].split(":", 1)[0] == member
            ],
            "relocated_references": [
                entry for entry in relocated
                if entry["file"].startswith(rooted(member, ""))
            ],
        }, "origins"))

    return result

def _initiative_stage(spec, sources, prepared: Path):
    prepared = Path(prepared)
    plans = prepared / "docs" / "plans"
    plans.mkdir(parents=True, exist_ok=False)
    projected = _initiative_project(
        spec, {slug: tree.files for slug, tree in sources.items()}
    )
    moves = {}
    for source_key, destination_key in spec["mapping"].items():
        source, task = source_key.split(":", 1)
        destination = destination_key.split(":", 1)[0]
        if source != destination:
            moves.setdefault(destination, []).append((source, task))

    digests = {}
    for slug, files in projected.items():
        inventory, origins = {}, {}

        def add_directory(path, meta):
            if inventory.setdefault(path, dict(meta)) != meta:
                raise MigrationError("directory-mode-collision:" + path)

        if slug in sources:
            for path, meta in sources[slug].inventory.items():
                if meta["type"] == "directory":
                    add_directory(path, meta)

        for source, task in moves.get(slug, []):
            tree = sources[source]
            own = ("tasks/" + task + ".md", "reports/" + task + "-report.md")
            record = "verification-records/" + task
            for path, meta in tree.inventory.items():
                in_record = path.startswith(record + "/")
                if meta["type"] == "directory":
                    if in_record or path in (
                            "tasks", "reports", "verification-records", record):
                        add_directory(path, meta)
                elif in_record or path in own:
                    origins[path] = tree

        for path, content in files.items():
            origin = origins.get(path)
            if origin is None and slug in sources and path in sources[slug].files:
                origin = sources[slug]
            mode = origin.inventory[path]["mode"] if origin is not None else 0o644
            inventory[path] = {"type": "file", "mode": mode, "sha256": _sha(content)}

        folded = {}
        for path in inventory:
            key = _fold(path)
            if key in folded and folded[key] != path:
                raise MigrationError("ambiguous-path:" + path)
            folded[key] = path
        root = plans / slug
        _materialize(files, root, inventory)
        if slug in sources:
            root.chmod(sources[slug].root_mode)
        _, _, digests[slug] = _initiative_snapshot(root)
    return digests


def _initiative_neighbors(plans, members, *, restore=False):
    def digest(path):
        mode = os.lstat(path).st_mode
        content = b""
        if stat.S_ISLNK(mode):
            content = os.readlink(path)
        elif stat.S_ISDIR(mode):
            content = b"".join(
                name + b"\0" + digest(os.path.join(path, name))
                for name in sorted(os.listdir(path))
            )
        elif stat.S_ISREG(mode):
            with open(path, "rb") as stream:
                content = stream.read()
        return hashlib.sha256(b"%d\0" % mode + content).digest()

    root = os.fsencode(plans)
    excluded = {os.fsencode(member) for member in members}
    result = {}
    try:
        for name in os.listdir(root):
            if name.startswith(b".") or name in excluded:
                continue
            path = os.path.join(root, name)
            mode = os.lstat(path).st_mode
            if not (stat.S_ISDIR(mode) or stat.S_ISLNK(mode)):
                continue
            try:
                key = name.decode("utf-8")
            except UnicodeDecodeError:
                # "/" cannot occur in a file name, so this key cannot collide.
                key = "/" + name.hex()
            result[key] = digest(path).hex()
    except (OSError, RecursionError) as exc:
        message = f"could not inventory neighbors: {exc}"
        if not restore:
            raise MigrationError(message) from exc
        print("Warning: " + message, file=sys.stderr)
    return result


def _initiative_snapshot(root: Path):
    import stat

    root = Path(root)
    info = root.lstat()
    if not stat.S_ISDIR(info.st_mode):
        raise MigrationError("invalid-inventory-root:" + str(root))
    tree = _tree(root)
    mode = stat.S_IMODE(root.lstat().st_mode)
    seen = set()
    inodes = set()
    for rel, meta in tree.inventory.items():
        key = _fold(rel)
        if key in seen:
            raise MigrationError("ambiguous-path:" + rel)
        seen.add(key)
        if meta["type"] == "symlink":
            raise MigrationError("link-refused:" + rel)
        if meta["type"] == "file":
            current = (root / rel).lstat()
            if not stat.S_ISREG(current.st_mode) or current.st_nlink != 1:
                raise MigrationError("hardlink-refused:" + rel)
            inode = (current.st_dev, current.st_ino)
            if inode in inodes:
                raise MigrationError("alias-refused:" + rel)
            inodes.add(inode)
    digest = _sha(_canonical({"mode": mode, "inventory": tree.inventory}))
    return tree.files, tree.inventory, digest


def _initiative_validate(spec, plans):
    import initiative
    import roadmap

    bundle = initiative.Bundle(plans)
    parent, descriptor, snapshot = initiative.load_members(bundle, spec["parent"])
    expected = {
        "schema": "tackle-initiative/1",
        "version": spec["version"],
        "revision": spec["revision"],
        "children": spec["children"],
        "contracts": spec["contracts"],
        "integration": None,
    }
    if parent != spec["parent"] or descriptor != expected:
        raise MigrationError("initiative-descriptor-mismatch")
    initiative.evaluate(bundle, parent, descriptor, snapshot)
    bundle.verify_inputs()
    catalog = _validate_catalog(
        _read_json(Path(__file__).resolve().parents[2]
                   / "references" / "guides" / CATALOG_NAME)
    )
    return _sha(_canonical({"snapshot": snapshot, "catalog": catalog}))


def _initiative_move(source, destination):
    import ctypes

    source = Path(source)
    destination = Path(destination)
    libc = ctypes.CDLL(None, use_errno=True)
    src = os.fsencode(source)
    dst = os.fsencode(destination)

    if sys.platform.startswith("linux"):
        try:
            rename = libc.renameat2
        except AttributeError as exc:
            raise MigrationError("renameat2 is unavailable") from exc
        rename.argtypes = [
            ctypes.c_int, ctypes.c_char_p,
            ctypes.c_int, ctypes.c_char_p, ctypes.c_uint,
        ]
        rename.restype = ctypes.c_int
        result = rename(-100, src, -100, dst, 1)  # RENAME_NOREPLACE
    elif sys.platform == "darwin":
        try:
            rename = libc.renamex_np
        except AttributeError as exc:
            raise MigrationError("renamex_np is unavailable") from exc
        rename.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint]
        rename.restype = ctypes.c_int
        result = rename(src, dst, 0x00000004)  # RENAME_EXCL
    else:
        raise MigrationError("atomic no-replace rename is unsupported")

    if result != 0:
        error = ctypes.get_errno()
        raise MigrationError(
            "no-replace rename failed: {} -> {}: {}".format(
                source, destination, os.strerror(error)
            )
        )

    # A completed rename must be made durable in both parent directories.
    for parent in {source.parent, destination.parent}:
        fd = os.open(parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def _initiative_swap(plans, job, before, after, restore, *, check_only=False):
    plans = Path(plans)
    job = Path(job)
    slugs = sorted(before, reverse=restore)

    def locations(slug):
        return (
            plans / slug,
            job / "original" / slug,
            job / "prepared" / "docs" / "plans" / slug,
        )

    def observed(slug):
        result = []
        for path in locations(slug):
            try:
                info = path.lstat()
            except FileNotFoundError:
                result.append(None)
                continue
            if not stat.S_ISDIR(info.st_mode):
                raise MigrationError("expected physical directory: {}".format(path))
            result.append(_initiative_snapshot(path)[2])
        return tuple(result)

    def states(slug):
        old = before[slug]
        new = after[slug]
        return (
            (old, None, new),
            (None, old, new),
            (new, old, None),
        )

    def classify(slug, current):
        initial, intermediate, adopted = states(slug)
        if current == initial:
            return 0
        if current == intermediate:
            return 1
        if current == adopted:
            return 2
        raise MigrationError("unrecognized or externally modified state: {}".format(slug))

    # Validate the entire transaction before making any changes.
    expected = {}
    for slug in slugs:
        current = observed(slug)
        classify(slug, current)
        expected[slug] = current

    if check_only:
        return

    for slug in slugs:
        while True:
            current = observed(slug)
            if current != expected[slug]:
                raise MigrationError("state changed externally: {}".format(slug))
            state = classify(slug, current)
            live, backup, stage = locations(slug)

            if restore:
                if state == 0:
                    break
                if state == 2:
                    source, destination = live, stage
                else:
                    source, destination = backup, live
            else:
                if state == 2:
                    break
                if state == 0 and before[slug] is not None:
                    source, destination = live, backup
                else:
                    source, destination = stage, live

            updated = list(current)
            source_index = (live, backup, stage).index(source)
            destination_index = (live, backup, stage).index(destination)
            updated[destination_index] = updated[source_index]
            updated[source_index] = None

            _initiative_move(source, destination)
            expected[slug] = tuple(updated)
            if observed(slug) != expected[slug]:
                raise MigrationError("state changed during move: {}".format(slug))

    for slug in slugs:
        target = states(slug)[0 if restore else 2]
        if observed(slug) != target:
            raise MigrationError("final state mismatch: {}".format(slug))


def _initiative_frontier():
    import roadmap

    paths = roadmap.names()
    snapshot = roadmap.output(roadmap.load(paths, len(paths)))
    catalog = _validate_catalog(
        _read_json(Path(__file__).resolve().parents[2]
                   / "references" / "guides" / CATALOG_NAME)
    )
    return _sha(_canonical({"snapshot": snapshot, "catalog": catalog}))


def _initiative_transition(spec, plans, job, approve, restore=False):
    import os
    import stat
    import sys

    plans, job = Path(plans), Path(job)
    state_path = job / "state.json"
    state = _read_json(state_path)
    if state["spec"] != spec or _initiative_approval(state) != approve:
        raise MigrationError("initiative-approval-mismatch")

    phase = state["phase"]
    allowed = (("adopting", "adopted", "restoring", "restored", "cancelled")
               if restore else ("verified", "adopting", "adopted"))
    if phase not in allowed:
        raise MigrationError("invalid-initiative-phase")

    before, after = state["before"], state["after"]
    members = {spec["parent"], *spec["children"]}
    if any(not isinstance(digests, dict) or set(digests) != members
           for digests in (before, after)):
        raise MigrationError("initiative-members-mismatch")
    if None in after.values():
        raise MigrationError("after digest cannot be None")

    marker_content = _canonical(sorted(after))
    staged_marker = job / "marker"
    live_marker = plans / ".initiative-transition"
    final_phase = "restored" if restore else "adopted"
    working_phase = "restoring" if restore else "adopting"

    def neighbors():
        return _initiative_neighbors(plans, members, restore=restore)

    def check_neighbors(expected):
        if neighbors() != expected:
            if restore:
                print("Warning: neighbors have changed", file=sys.stderr)
            else:
                raise MigrationError("initiative-neighbors-changed")

    def marker_info(path):
        try:
            info = path.lstat()
        except FileNotFoundError:
            return None
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise MigrationError("invalid-initiative-marker")
        if path.read_bytes() != marker_content:
            raise MigrationError("initiative-marker-content-mismatch")
        return {"dev": info.st_dev, "ino": info.st_ino}

    def validate_marker_ownership():
        identity = state.get("marker")
        live = marker_info(live_marker)
        staged = marker_info(staged_marker)
        if live is not None:
            if live != identity or staged is not None:
                raise MigrationError("initiative-marker-ownership-mismatch")
        elif staged is not None:
            if staged != identity:
                raise MigrationError("initiative-marker-ownership-mismatch")
        return live, staged

    def validate_live():
        target = before if restore else after
        for name, digest in target.items():
            path = plans / name
            try:
                info = path.lstat()
            except FileNotFoundError:
                if digest is not None:
                    raise MigrationError("initiative-live-mismatch:" + name)
                continue
            if (digest is None or not stat.S_ISDIR(info.st_mode)
                    or _initiative_snapshot(path)[2] != digest):
                raise MigrationError("initiative-live-mismatch:" + name)
        if not restore:
            _initiative_validate(spec, plans)

    def remove_own_marker():
        live, staged = validate_marker_ownership()
        if live is not None:
            live_marker.unlink()
            parent = plans
        elif staged is not None:
            staged_marker.unlink()
            parent = job
        else:
            return
        fd = os.open(parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)

    def can_cancel():
        changed = False
        for name in members:
            live = plans / name
            backup = job / "original" / name
            staged = job / "prepared" / "docs" / "plans" / name

            try:
                backup.lstat()
            except FileNotFoundError:
                pass
            else:
                return False

            try:
                staged_info = staged.lstat()
            except FileNotFoundError:
                return False
            if (not stat.S_ISDIR(staged_info.st_mode)
                    or _initiative_snapshot(staged)[2] != after[name]):
                return False

            # The member has not moved: whatever differs at its live path is
            # someone else's content and stays where it is.
            try:
                try:
                    live_info = live.lstat()
                except FileNotFoundError:
                    live_info = None
                if before[name] is None:
                    if live_info is not None:
                        changed = True
                elif (live_info is None or not stat.S_ISDIR(live_info.st_mode)
                        or _initiative_snapshot(live)[2] != before[name]):
                    changed = True
            except (OSError, ValueError, RecursionError):
                changed = True
        return changed

    initial_neighbors = neighbors()
    if initial_neighbors != state["neighbors"]:
        if restore:
            print("Warning: neighbors have changed", file=sys.stderr)
        else:
            raise MigrationError("initiative-neighbors-changed")

    if phase == "cancelled":
        validate_marker_ownership()
        check_neighbors(initial_neighbors)
        remove_own_marker()
        return {"phase": "cancelled"}

    if phase == final_phase:
        validate_live()
        check_neighbors(initial_neighbors)
        remove_own_marker()
        return {"phase": state["phase"]}

    if restore and phase in ("adopting", "restoring") and can_cancel():
        validate_marker_ownership()
        check_neighbors(initial_neighbors)
        state["phase"] = "cancelled"
        _atomic(state_path, _canonical(state))
        remove_own_marker()
        return {"phase": "cancelled"}

    if not restore and phase in ("verified", "adopting"):
        if _initiative_frontier() != state["frontier"]:
            raise MigrationError("initiative-frontier-changed")

    _initiative_swap(plans, job, before, after, restore, check_only=True)
    if (phase == "adopted" and restore and marker_info(live_marker) is None
            and marker_info(staged_marker) is None):
        state.pop("marker", None)
    state["phase"] = working_phase
    _atomic(state_path, _canonical(state))

    identity = state.get("marker")
    live = marker_info(live_marker)
    staged = marker_info(staged_marker)
    if live is not None:
        if live != identity or staged is not None:
            raise MigrationError("initiative-marker-ownership-mismatch")
    else:
        if staged is None:
            if identity is not None:
                raise MigrationError("initiative-marker-missing")
            _atomic(staged_marker, marker_content)
            staged = marker_info(staged_marker)
        if identity is None:
            state["marker"] = staged
            _atomic(state_path, _canonical(state))
        elif staged != identity:
            raise MigrationError("initiative-marker-ownership-mismatch")
        _initiative_move(staged_marker, live_marker)
        if marker_info(live_marker) != state["marker"]:
            raise MigrationError("initiative-marker-ownership-mismatch")

    _initiative_swap(plans, job, before, after, restore)
    validate_live()
    check_neighbors(initial_neighbors)
    state["phase"] = final_phase
    _atomic(state_path, _canonical(state))
    remove_own_marker()
    return {"phase": state["phase"]}


def _initiative_diagnose(spec, plans):
    import json

    sources, before, neighbors = _initiative_inventory(spec, plans)
    projected = _initiative_project(
        spec, {slug: tree.files for slug, tree in sources.items()}
    )
    origins = [json.loads(files["initiative-origins.json"])
               for files in projected.values()]

    def total(key, *order):
        return sorted(
            (entry for origin in origins for entry in origin[key]),
            key=lambda entry: [entry[name] for name in order],
        )

    missing_integration = sorted(
        child
        for child in spec["children"]
        if not any(
            contract["from"].split(":", 1)[0] == child
            and contract["to"].split(":", 1)[0] == spec["parent"]
            for contract in spec["contracts"]
        )
    )
    return {
        "mapping": spec["mapping"],
        "pending_contracts": spec["contracts"],
        "accepted_inputs": total("accepted_inputs", "consumer", "producer"),
        "relocated_references": total(
            "relocated_references", "file", "reference", "from", "to"
        ),
        "before": before,
        "neighbors": neighbors,
        "missing_integration": missing_integration,
    }


def _initiative_prepare(spec, plans, job):
    import tempfile

    job = Path(job)
    sources, before, neighbors = _initiative_inventory(spec, plans)
    job.parent.mkdir(mode=0o700, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix=".initiative-", dir=job.parent
    ) as temporary:
        staged_job = Path(temporary) / "job"
        staged_job.mkdir()
        staged_job.chmod(0o700)
        (staged_job / "original").mkdir(mode=0o700)
        after = _initiative_stage(spec, sources, staged_job / "prepared")
        frontier = _initiative_validate(
            spec, staged_job / "prepared" / "docs" / "plans"
        )
        state = {
            "spec": spec,
            "before": before,
            "neighbors": neighbors,
            "after": after,
            "frontier": frontier,
            "phase": "prepared",
        }
        _atomic(staged_job / "state.json", _canonical(state))
        _initiative_move(staged_job, job)
    return state


def _initiative_approval(state):
    return _sha(_canonical({
        key: state[key]
        for key in ("spec", "before", "after", "frontier", "neighbors")
    }))


def _initiative_verify(spec, plans, job):
    job = Path(job)
    state = _read_json(job / "state.json")
    if (not isinstance(state, dict)
            or state.get("spec") != spec
            or state.get("phase") not in ("prepared", "verified")
            or not isinstance(state.get("after"), dict)
            or "before" not in state
            or "neighbors" not in state
            or "frontier" not in state):
        raise MigrationError("invalid-initiative-state")

    _, before, neighbors = _initiative_inventory(spec, plans)
    if before != state["before"] or neighbors != state["neighbors"]:
        raise MigrationError("initiative-inventory-mismatch")

    staged_plans = job / "prepared" / "docs" / "plans"
    for slug, digest in state["after"].items():
        if slug not in set(spec["sources"]) | set(spec["children"]) | {spec["parent"]}:
            raise MigrationError("invalid-staged-member")
        _, _, actual = _initiative_snapshot(staged_plans / slug)
        if actual != digest:
            raise MigrationError("initiative-staging-mismatch:" + slug)

    frontier = _initiative_validate(spec, staged_plans)
    if frontier != state["frontier"]:
        raise MigrationError("initiative-frontier-mismatch")

    state["phase"] = "verified"
    _atomic(job / "state.json", _canonical(state))
    return {"approval": _initiative_approval(state)}


def register_initiative(sub):
    parser = sub.add_parser("initiative")
    parser.add_argument(
        "phase", choices=("diagnose", "prepare", "verify", "adopt", "restore")
    )
    parser.add_argument("--spec", required=True)
    parser.add_argument("--approve")
    parser.set_defaults(run=_cmd_initiative)


def _cmd_initiative(args):
    import contextlib
    import json
    from pathlib import Path

    if args.phase in ("adopt", "restore"):
        if not args.approve:
            raise MigrationError("--approve is required for adopt and restore")
    elif args.approve is not None:
        raise MigrationError("--approve is only allowed for adopt and restore")

    spec = _initiative_spec(_read_json(Path(args.spec)))
    plans = Path.cwd() / "docs" / "plans"
    if plans.parent.is_symlink() or plans.is_symlink() or not plans.is_dir():
        raise MigrationError("docs/plans must be a real directory")

    recovery = plans / ".initiative-recovery"
    job = recovery / spec["operation"]
    if recovery.is_symlink() or job.is_symlink():
        raise MigrationError("The recovery path cannot contain symbolic links")

    if args.phase == "diagnose":
        result = _initiative_diagnose(spec, plans)
    else:
        if args.phase == "prepare":
            # Reject invalid partitions before creating lock files or recovery storage.
            _initiative_diagnose(spec, plans)
        with contextlib.ExitStack() as stack:
            stack.enter_context(_parent_lock(plans))
            for slug in sorted({spec["parent"], *spec["children"]}):
                stack.enter_context(_parent_lock(plans / slug))
            if args.phase == "prepare":
                result = _initiative_prepare(spec, plans, job)
            elif args.phase == "verify":
                result = _initiative_verify(spec, plans, job)
            else:
                result = _initiative_transition(
                    spec, plans, job, args.approve, restore=args.phase == "restore"
                )

    print(json.dumps(result, sort_keys=True))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog="compact.py")
    sub = parser.add_subparsers(dest="command", required=True)
    register_initiative(sub)
    d = sub.add_parser("diagnose"); d.add_argument("--workspace", required=True); d.add_argument("--target", required=True); d.add_argument("--context", required=True); d.add_argument("--output", required=True); d.set_defaults(run=_cmd_diagnose)
    p = sub.add_parser("prepare"); p.add_argument("--manifest", required=True); p.add_argument("--job", required=True); p.set_defaults(run=_cmd_prepare)
    u = sub.add_parser("usage-prefix"); u.add_argument("--workspace", required=True); u.add_argument("--repo", required=True); u.add_argument("--commit", required=True); u.add_argument("--path", required=True); u.add_argument("--decision", required=True); u.add_argument("--write", action="store_true"); u.set_defaults(run=_cmd_usage_prefix)
    for name, fn in (("verify", _cmd_verify), ("adopt", _cmd_adopt), ("restore", _cmd_restore)):
        q = sub.add_parser(name); q.add_argument("--job", required=True); q.set_defaults(run=fn)
    args = parser.parse_args(argv)
    try:
        if args.command in {"verify", "adopt", "restore"}:
            _absolute(args.job, "job", exists=True, directory=True)
            try:
                return args.run(args)
            except (MigrationError, OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
                raise PendingError("existing-operation-conflict:" + str(exc)) from exc
        return args.run(args)
    except PendingError as exc:
        print("compact:" + str(exc), file=sys.stderr)
        return 1
    except (MigrationError, OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
        print("compact:" + str(exc), file=sys.stderr)
        return 2

if __name__ == "__main__":
    raise SystemExit(main())
