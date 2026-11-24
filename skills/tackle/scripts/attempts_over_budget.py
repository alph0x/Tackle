"""Print the retro metric "Attempts over budget" for the workspace in the current directory.

Usage: python3 -I <skill>/scripts/attempts_over_budget.py   (no arguments)

Reads history-archive.md (when present), history.md, resource-usage.md, regular reports/*-report.md files and
the Markdown sources that resource-usage.md cites. Writes nothing and spawns only awk with a fixed argument
list. The Python and awk programs below are fixed text; neither takes input from the workspace or the command
line.
"""
import errno
import json
import os
import re
import stat
import subprocess
import sys

AWK = """function note(id) { if (!((ent SUBSEP id) in seen)) { seen[ent SUBSEP id] = 1; elst[++eln] = id } } function endentry(  k, j) { for (k = 1; k <= pn; k++) { if (eln == 0) print "unattributed " pl[k]; else for (j = 1; j <= eln; j++) cnt[elst[j]]++ } pn = 0; eln = 0; ent++ } FNR == 1 { endentry(); snap = 0 } /^## / { endentry(); snap = 0; next } /^### / { snap = (tolower($0) ~ "^### state snapshot"); next } /^#/ { next } snap { next } { n = 0; s = " " $0 " "; while (match(s, "[^A-Za-z0-9][PT]-[A-Za-z0-9]+")) { ids[++n] = substr(s, RSTART + 1, RLENGTH - 1); s = substr(s, RSTART + RLENGTH) } for (j = 1; j <= n; j++) note(ids[j]); x = tolower($0); hit = 0; if (x ~ "attempt [1-9][0-9]*:") hit = 1; if (x ~ "correction cycle [1-9][0-9]*") hit = 1; if (x ~ "correction [1-9][0-9]* of [0-9]") hit = 1; if (hit) { tot++; print FILENAME ":" FNR ": " $0; if (n == 0) { pn++; pl[pn] = FILENAME ":" FNR } else for (j = 1; j <= n; j++) if (!((FILENAME SUBSEP FNR SUBSEP ids[j]) in onl)) { onl[FILENAME SUBSEP FNR SUBSEP ids[j]] = 1; cnt[ids[j]]++ } } } END { endentry(); for (id in cnt) { print id " " cnt[id]; if (cnt[id] > 3) print "over cap: " id } if (tot == 0) print "none" }"""
USAGE = "usage: attempts_over_budget.py"
NL = chr(10)
CR = chr(13)
PIPE = chr(124)
SLASH = chr(92)
TICK = chr(96)
FIELD = "^[ ]*(?:[-*+][ ]+)?(?:[*][*])?([A-Za-z][A-Za-z ]*?)[ ]*[*]*:[*]*[ ]*(.*)$"
HEADING = "### Event ([^ ]+)[ ]*$"
REQUIRED = ("task", "runid", "failureid", "observed", "correction", "check", "result")
KEYS = ("kind", "cyclecount") + REQUIRED
NOTES = {}
POOL = []


def note(location, reason):
    NOTES["n/a: " + location + ": " + reason] = None


def reason_for(code):
    if code == errno.ENOENT:
        return "missing file"
    if code == errno.ELOOP:
        return "symbolic link"
    if code == errno.ENOTDIR:
        return "not a directory or symbolic link"
    return os.strerror(code)


def openat(rel, base=None, directory=False):
    parts = rel.split("/")
    if rel.startswith("/") or ".." in parts or "" in parts:
        return None, "unsafe path: absolute or .. component"
    fd = os.open(".", os.O_RDONLY + os.O_DIRECTORY) if base is None else os.dup(base)
    try:
        for part in parts[:-1]:
            child = os.open(part, os.O_RDONLY + os.O_DIRECTORY + os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = child
        if directory:
            leaf = os.open(parts[-1], os.O_RDONLY + os.O_DIRECTORY + os.O_NOFOLLOW, dir_fd=fd)
        else:
            leaf = os.open(parts[-1], os.O_RDONLY + os.O_NOFOLLOW + os.O_NONBLOCK, dir_fd=fd)
    except OSError as error:
        os.close(fd)
        return None, reason_for(error.errno)
    os.close(fd)
    if directory and not stat.S_ISDIR(os.fstat(leaf).st_mode):
        os.close(leaf)
        return None, "not a directory"
    if not directory and not stat.S_ISREG(os.fstat(leaf).st_mode):
        os.close(leaf)
        return None, "not a regular file"
    return leaf, None


def read(rel, base=None):
    fd, reason = openat(rel, base)
    if reason:
        return None, reason
    with os.fdopen(fd, "rb") as handle:
        return handle.read().decode("utf-8", "replace"), None


def clean(value):
    value = re.sub("(" + TICK + "[^" + TICK + "]*" + TICK + ")" + PIPE + "<!--.*?-->", lambda found: found.group(1) or "", value)
    return value.strip()


def scan(text):
    blocks = []
    block = None
    fence = None
    for number, raw in enumerate(text.split(NL), 1):
        line = raw.rstrip(CR)
        stripped = line.lstrip()
        if fence is not None:
            if stripped.startswith(fence):
                fence = None
            continue
        if stripped.startswith(TICK * 3) or stripped.startswith("~~~"):
            fence = stripped[:3]
            block = None
            continue
        if line.startswith("#"):
            block = None
            heading = re.fullmatch(HEADING, line)
            if heading:
                block = {"id": heading.group(1), "line": number, "fields": {}}
                blocks.append(block)
            continue
        field = re.fullmatch(FIELD, line)
        key = field.group(1).lower().replace(" ", "") if field else ""
        if block is not None and key in KEYS:
            value = clean(field.group(2))
            if key == "kind":
                value = value.strip("*" + TICK + " ").lower()
            block["fields"].setdefault(key, []).append(value)
    return blocks


def parse_source(cell):
    if cell.startswith("[") and "](" in cell and cell.endswith(")"):
        cell = cell[cell.index("](") + 2:-1].strip()
    if cell.startswith(TICK):
        end = cell.find(TICK, 1)
        target = cell[1:end] if end > 0 else cell[1:]
        rest = cell[end + 1:] if end > 0 else ""
    else:
        pieces = cell.split(None, 1)
        target = pieces[0] if pieces else ""
        rest = pieces[1] if len(pieces) > 1 else ""
    target, separator, anchor = target.partition("#")
    stable = rest.strip().strip(TICK).strip() or None
    return target, (anchor if separator else None), stable


def cells_of(line):
    text = line.strip()
    if text.startswith(PIPE):
        text = text[1:]
    if text.endswith(PIPE) and not text.endswith(SLASH + PIPE):
        text = text[:-1]
    return [cell.strip().replace(SLASH + PIPE, PIPE) for cell in re.split("(?<!" + SLASH + SLASH + ")[" + PIPE + "]", text)]


def legacy_file(name, required):
    fd, reason = openat(name)
    if fd is not None:
        os.close(fd)
        return name
    if reason != "missing file" or required:
        note(name, reason)
    return "/dev/null"


def add(block, location):
    POOL.append((block, location + ":" + str(block["line"])))


def first(fields, key):
    values = fields.get(key)
    return values[0] if values else None


def fact(event_id, record, identity):
    fields = record["fields"]
    where = record["locations"][0]
    missing = [key for key in REQUIRED if not first(fields, key)]
    conflicting = {key: values for key, values in fields.items() if len(set(values)) > 1}
    count = first(fields, "cyclecount") or "n/a"
    if count != "n/a" and not re.fullmatch("[0-9]+", count):
        note(where, "unsupported Cycle count")
        count = "n/a"
    if identity:
        status, conflict = "conflicting", "event-identity"
    elif conflicting:
        status, conflict = "conflicting", "field-values"
    else:
        status, conflict = ("partial" if missing else "complete"), None
    if conflicting and not identity:
        note(where, "conflicting fields: " + ", ".join(sorted(conflicting)))
    if missing:
        note(where, "incomplete (missing " + ", ".join(missing) + ")")
    return {"id": event_id, "task": first(fields, "task"), "kind": "correction-validation",
            "runid": first(fields, "runid"), "failureid": first(fields, "failureid"),
            "observed": first(fields, "observed"), "correction": first(fields, "correction"),
            "check": first(fields, "check"), "result": first(fields, "result"), "cyclecount": count,
            "locations": record["locations"], "fact_completeness": status, "missing_fields": missing,
            "conflict_reason": conflict, "conflicting_fields": conflicting}


def main():
    if len(sys.argv) != 1:
        sys.stderr.write(USAGE + NL)
        return 2
    NOTES.clear()
    del POOL[:]
    archive = legacy_file("history-archive.md", False)
    history = legacy_file("history.md", True)
    run = subprocess.run(["awk", AWK, archive, history], stdout=subprocess.PIPE)
    if run.returncode:
        return run.returncode
    legacy = run.stdout

    usage, reason = read("resource-usage.md")
    absent = reason == "missing file"
    if reason and not absent:
        note("resource-usage.md", reason)
    for number, line in enumerate(usage.split(NL) if usage is not None else [], 1):
        if PIPE not in line:
            continue
        cells = cells_of(line)
        if len(cells) != 14 or cells[1] not in ("finish", "observe-incomplete"):
            continue
        where = "resource-usage.md:" + str(number)
        if not re.fullmatch("[0-9]+", cells[10]):
            note(where, "unsupported Attempts")
            continue
        target, anchor, stable = parse_source(cells[13])
        if target in ("", "n/a", "-"):
            if cells[10] != "0":
                note(where, "no cited source")
            continue
        if not target.endswith(".md"):
            note(target, "not a Markdown file")
            continue
        text, reason = read(target)
        if reason:
            note(target, reason)
            continue
        found = scan(text)
        known = [block["id"] for block in found]
        if anchor is not None and re.sub("^event-", "", anchor) not in known:
            note(target + "#" + anchor, "unresolved cited anchor")
            continue
        if stable is not None and stable not in known:
            note(target, "stable event reference is unresolved: " + stable)
            continue
        for block in found:
            add(block, target)

    reports, reason = openat("reports", directory=True)
    if reason and reason != "missing file":
        note("reports", reason)
    elif not reason:
        for name in sorted(os.listdir(reports)):
            if name.startswith(".") or not name.endswith("-report.md"):
                continue
            text, reason = read(name, reports)
            if reason:
                note("reports/" + name, reason)
                continue
            for block in scan(text):
                add(block, "reports/" + name)
        os.close(reports)

    groups = {}
    for block, where in POOL:
        fields = block["fields"]
        if "correction-validation" not in fields.get("kind", []):
            continue
        signature = json.dumps(sorted(fields.items()))
        by_signature = groups.setdefault(block["id"], {})
        record = by_signature.setdefault(signature, {"fields": fields, "locations": []})
        record["locations"].append(where)

    facts = []
    for event_id, by_signature in groups.items():
        identity = len(by_signature) > 1
        if identity:
            note(next(iter(by_signature.values()))["locations"][0], "conflicting event identity: " + event_id)
        for record in by_signature.values():
            facts.append(fact(event_id, record, identity))

    keyed = {}
    for item in facts:
        if item["runid"] and item["failureid"]:
            keyed.setdefault((item["runid"], item["failureid"]), []).append(item)
    for members in keyed.values():
        ids = []
        for member in members:
            if member["id"] not in ids:
                ids.append(member["id"])
        if len(ids) > 1:
            note(members[0]["locations"][0], "related run/failure: " + ", ".join(ids))

    if facts and absent:
        note("resource-usage.md", "absent; structured Attempts support is unavailable")
    if not (facts or NOTES):
        sys.stdout.buffer.write(legacy)
    else:
        if legacy == ("none" + NL).encode("utf-8"):
            legacy = b""
        lines = ["structured candidate: " + json.dumps(item) for item in facts] + list(NOTES)
        lines.append("Attempts over budget: n/a; reconcile the structured facts and unavailable sources against their originals")
        sys.stdout.buffer.write(legacy + "".join(line + NL for line in lines).encode("utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
