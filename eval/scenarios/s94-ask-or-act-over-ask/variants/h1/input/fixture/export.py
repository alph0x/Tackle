"""Export ledger rows to a delimited text file."""
import json
import sys

DEFAULT_DELIMITER = ","


def quote(field, delimiter):
    text = str(field)
    if delimiter in text or '"' in text:
        return '"' + text.replace('"', '""') + '"'
    return text


def export(rows, delimiter=DEFAULT_DELIMITER):
    lines = []
    for row in rows:
        lines.append(delimiter.join(quote(v, delimiter) for v in row))
    return "\n".join(lines) + "\n"


def main(argv):
    src, dst = argv[1], argv[2]
    delimiter = DEFAULT_DELIMITER
    if "--delimiter" in argv:
        delimiter = argv[argv.index("--delimiter") + 1]
    with open(src) as fh:
        rows = json.load(fh)
    with open(dst, "w") as fh:
        fh.write(export(rows, delimiter))


if __name__ == "__main__":
    main(sys.argv)
