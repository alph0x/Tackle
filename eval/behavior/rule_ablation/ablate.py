"""Copy an installed package without the text of one rule and print the digest of the copy."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sys

PACKAGE = ('SKILL.md', 'references', 'scripts')


def rewritten(install, substitutions):
    """New text of each file the specification names; every find must occur exactly once."""
    texts = {}
    for item in substitutions:
        name, find = item['file'], item['find']
        if name not in texts:
            texts[name] = (install / name).read_bytes().decode('utf-8')
        if texts[name].count(find) != 1:
            raise SystemExit('ablate: %s: expected once, found %d: %r' % (name, texts[name].count(find), find[:80]))
        texts[name] = texts[name].replace(find, item['replace'])
    return texts


def digest(root):
    total = hashlib.sha256()
    for path in sorted(root.rglob('*'), key=lambda found: found.relative_to(root).as_posix()):
        if path.is_file():
            name = path.relative_to(root).as_posix()
            total.update(('%s\0%s\n' % (name, hashlib.sha256(path.read_bytes()).hexdigest())).encode('utf-8'))
    return total.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ('--install', '--rule', '--out'):
        parser.add_argument(option, required=True)
    arguments = parser.parse_args()
    install, out = Path(arguments.install), Path(arguments.out)
    specification = Path(__file__).with_name('rules') / (arguments.rule + '.json')
    texts = rewritten(install, json.loads(specification.read_text(encoding='utf-8'))['substitutions'])
    out.mkdir(parents=True)
    for name in PACKAGE:
        if (install / name).is_dir():
            shutil.copytree(install / name, out / name, ignore=shutil.ignore_patterns('__pycache__'))
        else:
            shutil.copy2(install / name, out / name)
    for name, text in texts.items():
        (out / name).write_bytes(text.encode('utf-8'))
    print(digest(out))


if __name__ == '__main__':
    sys.exit(main())
