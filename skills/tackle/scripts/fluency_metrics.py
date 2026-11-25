"""Print the five retro fluency metrics for the workspace in the current directory.

Usage: python3 -I <skill>/scripts/fluency_metrics.py   (no arguments)

Reads task-board.md, questions.md, history-archive.md (when present) and history.md as regular files, never
through a symbolic link. Writes nothing and starts no other program. Each metric counts only from its named
records. A metric that the records cannot support prints n/a with its reason, never an inferred zero.
"""
import errno
import os
import re
import stat
import sys

USAGE = "usage: fluency_metrics.py"
BOARD = "task-board.md"
QUESTIONS = "questions.md"
ARCHIVE = "history-archive.md"
HISTORY = "history.md"
MISSING = "missing file"
LINK = "symbolic link"
NOT_REGULAR = "not a regular file"
LABELS = ("owner questions per Complete task", "reconfirmations", "extension requests", "no-progress stops",
          "first-try closing-lint failures")
RECONFIRMATIONS = "n/a: no record states a reconfirmation"
EXTENSIONS = "n/a: no record states an extension request"
LINT_FAILURES = "n/a: no record keeps the first closing-lint result"
NO_PACKET = "n/a: no escalation packet recorded"
NO_STATUS = "no Status column"
NO_COMPLETE = "no Complete task"
NO_REASON = "escalation packet without a reason line"
STATUS = "Status"
COMPLETE = "Complete"
NO_PROGRESS = "no-progress"
PIPE = chr(124)
FENCE_MARKS = (chr(96), "~")
COMMENT_OPEN = "<!--"
COMMENT_CLOSE = "-->"
SNAPSHOT = "### state snapshot"
UNESCAPED_PIPE = r"(?<!\\)\|"
SEPARATOR_CELL = r":?-+:?"
TASK_ID = r"[PT]-[A-Za-z0-9-]+"
QUESTION_ID = r"Q-[A-Za-z0-9-]+"
QUESTION_HEADING = r"#{1,6}[ \t]+(\S+)"
PACKET_HEADING = "### Escalation — (" + TASK_ID + ")"
PACKET_REASON = r"- Attempts: ([0-9]+) \(budget ([0-9]+)\) · reason: (budget|no-progress)"
END = (0, "#")


def reason_for(code):
    if code == errno.ENOENT:
        return MISSING
    if code == errno.ELOOP:
        return LINK
    return os.strerror(code)


def read(name):
    """Return (text, None) for a regular file in the current directory, else (None, reason)."""
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError as error:
        return None, reason_for(error.errno)
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        return None, NOT_REGULAR
    with os.fdopen(fd, "rb") as handle:
        return handle.read().decode("utf-8", "replace"), None


def unavailable(name, reason):
    return "n/a: %s: %s" % (name, reason)


def visible(text):
    """Return the (number, line) pairs outside fenced blocks, HTML comments and State snapshot blocks."""
    kept = []
    fence = ""
    comment = False
    snapshot = False
    for number, line in enumerate(text.replace("\r\n", "\n").split("\n"), 1):
        stripped = line.strip()
        if fence:
            if stripped.startswith(fence):
                fence = ""
            continue
        if comment:
            comment = COMMENT_CLOSE not in stripped
            continue
        if snapshot:
            if not line.startswith("#"):
                continue
            snapshot = False
        if line.lower().startswith(SNAPSHOT):
            snapshot = True
            continue
        mark = stripped[:1]
        if mark in FENCE_MARKS and stripped.startswith(mark * 3):
            fence = mark * (len(stripped) - len(stripped.lstrip(mark)))
            continue
        if stripped.startswith(COMMENT_OPEN):
            comment = COMMENT_CLOSE not in stripped
            continue
        kept.append((number, line))
    return kept


def cells(line):
    """Split a table row on unescaped pipes and drop the empty cell that an edge pipe leaves."""
    text = line.strip()
    parts = re.split(UNESCAPED_PIPE, text)
    if text.startswith(PIPE):
        parts = parts[1:]
    if not parts[-1].strip():
        parts = parts[:-1]
    return [part.strip() for part in parts]


def is_separator(row):
    return bool(row) and all(re.fullmatch(SEPARATOR_CELL, cell) for cell in row)


def complete_tasks(lines):
    """Return (the ids of Complete task rows, whether a table has a Status column)."""
    rows = [cells(line) if line.strip().startswith(PIPE) else None for _, line in lines]
    found = set()
    column = None
    has_status = False
    for index, row in enumerate(rows):
        if row is None:
            column = None
            continue
        if is_separator(row):
            continue
        following = rows[index + 1] if index + 1 < len(rows) else None
        if following is not None and is_separator(following):
            column = row.index(STATUS) if STATUS in row else None
            has_status = has_status or column is not None
        elif column is not None and len(row) > column and re.fullmatch(TASK_ID, row[0]) and row[column] == COMPLETE:
            found.add(row[0])
    return found, has_status


def question_ids(lines):
    """Return the ids of the entries that open as a heading or as a table row."""
    found = set()
    for _, line in lines:
        heading = re.match(QUESTION_HEADING, line)
        if heading:
            token = heading.group(1)
        elif line.strip().startswith(PIPE):
            row = cells(line)
            token = row[0] if row else ""
        else:
            continue
        if re.fullmatch(QUESTION_ID, token):
            found.add(token)
    return found


def packets(lines):
    """Return (the distinct packets, the number of the first packet without a reason line or None)."""
    found = set()
    fault = None
    current = None
    for number, line in lines + [END]:
        if line.startswith("#"):
            if current is not None:
                if current[2] is None:
                    if fault is None:
                        fault = current[0]
                else:
                    found.add((current[1],) + current[2])
            heading = re.fullmatch(PACKET_HEADING, line.rstrip())
            current = [number, heading.group(1), None] if heading else None
        elif current is not None and current[2] is None:
            reason = re.fullmatch(PACKET_REASON, line.strip())
            if reason:
                current[2] = (int(reason.group(1)), int(reason.group(2)), reason.group(3))
    return found, fault


def owner_questions():
    board, reason = read(BOARD)
    if reason:
        return unavailable(BOARD, reason)
    complete, has_status = complete_tasks(visible(board))
    if not has_status:
        return unavailable(BOARD, NO_STATUS)
    if not complete:
        return unavailable(BOARD, NO_COMPLETE)
    text, reason = read(QUESTIONS)
    if reason:
        return unavailable(QUESTIONS, reason)
    asked = len(question_ids(visible(text)))
    hundredths = (200 * asked + len(complete)) // (2 * len(complete))
    return "%d.%02d (questions=%d, Complete=%d)" % (hundredths // 100, hundredths % 100, asked, len(complete))


def no_progress_stops():
    history, reason = read(HISTORY)
    if reason:
        return unavailable(HISTORY, reason)
    archive, reason = read(ARCHIVE)
    if reason and reason != MISSING:
        return unavailable(ARCHIVE, reason)
    found = set()
    first = None
    for name, text in ((ARCHIVE, archive), (HISTORY, history)):
        if text is None:
            continue
        tasks, fault = packets(visible(text))
        found |= tasks
        if fault is not None and first is None:
            first = "%s:%d" % (name, fault)
    if first is not None:
        return unavailable(first, NO_REASON)
    if not found:
        return NO_PACKET
    stops = sum(1 for key in found if key[3] == NO_PROGRESS)
    return "%d (escalation packets recorded: %d)" % (stops, len(found))


def main():
    if len(sys.argv) != 1:
        sys.stderr.write(USAGE + "\n")
        return 2
    values = (owner_questions(), RECONFIRMATIONS, EXTENSIONS, no_progress_stops(), LINT_FAILURES)
    sys.stdout.write("".join("%s: %s\n" % pair for pair in zip(LABELS, values)))


if __name__ == "__main__":
    sys.exit(main())
