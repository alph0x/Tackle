"""Static scan of the shipped scripts' own code for direct system-level actions.

Usage: python3 -I -B maintaining/system_change_scan.py --root <scripts dir>

Every `*.py` under the root is parsed with `ast` and never imported or run. A finding is one of:
- `privilege`: a call that elevates or changes identity or ownership (`os.setuid` and its kin,
  `os.chown`, `os.lchown`, `os.fchown`, `shutil.chown`), or a command word `sudo`, `doas`, `su` or
  `pkexec` at the head of a literal command;
- `service`: a command word that manages services or scheduled jobs (`systemctl`, `service`,
  `launchctl`, `crontab`, `update-rc.d`, `chkconfig`, `sc`) at the head of a literal command;
- `startup-file`: a string literal naming a service, startup or shell start file (`/etc/`,
  `LaunchAgents`, `LaunchDaemons`, `/systemd/`, `init.d`, `autostart`, `.bashrc`, `.bash_profile`,
  `.zshrc`, `.zprofile`, `.profile`);
- `install`: a literal command whose head is a package manager (`pip`, `pip3`, `npm`, `brew`, `apt`,
  `apt-get`, `gem`, `cargo`, `uv`) followed by an `install` or `add` word, the module form
  `-m pip install`, or an import of `pip` or `ensurepip`.
A literal command is a string literal, or a list or tuple display of string literals, that is not a
docstring. A command run from configuration (a variable argv) is never a finding: those commands
belong to the project, not to the script.

Each finding prints `finding: <path>:<line>: <kind>: <detail>`; the run ends with
`scanned <n> scripts, findings <m>`. Exit 0 with no finding, 1 with findings, 2 on a usage error.
Standard library only; the tree is only read.
"""
import argparse
import ast
import re
import sys
from pathlib import Path

IDENTITY_CALLS = frozenset((
    'os.setuid', 'os.seteuid', 'os.setgid', 'os.setegid', 'os.setreuid', 'os.setregid', 'os.setresuid',
    'os.setresgid', 'os.setgroups', 'os.initgroups', 'os.chown', 'os.lchown', 'os.fchown', 'shutil.chown'))
PRIVILEGE_WORDS = frozenset(('sudo', 'doas', 'su', 'pkexec'))
SERVICE_WORDS = frozenset(('systemctl', 'service', 'launchctl', 'crontab', 'update-rc.d', 'chkconfig', 'sc'))
INSTALLERS = frozenset(('pip', 'pip3', 'npm', 'brew', 'apt', 'apt-get', 'gem', 'cargo', 'uv'))
INSTALL_WORDS = frozenset(('install', 'add'))
INSTALL_MODULES = frozenset(('pip', 'ensurepip'))
STARTUP = re.compile(r'(?:^|[\s"\'=:(])/etc/|LaunchAgents|LaunchDaemons|/systemd/|init\.d\b|autostart'
                     r'|(?:^|[/~\s])\.(?:bashrc|bash_profile|zshrc|zprofile|profile)\b')


def bindings(tree):
    """Map each imported local name to the dotted name it stands for."""
    names = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                names[alias.asname or alias.name.split('.')[0]] = alias.name if alias.asname else alias.name.split('.')[0]
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            for alias in node.names:
                names[alias.asname or alias.name] = node.module + '.' + alias.name
    return names


def dotted(func, names):
    parts = []
    while isinstance(func, ast.Attribute):
        parts.append(func.attr)
        func = func.value
    if not isinstance(func, ast.Name) or func.id not in names:
        return None
    return '.'.join([names[func.id]] + parts[::-1])


def docstrings(tree):
    """The ids of the string constants that are docstrings."""
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                found.add(id(first.value))
    return found


def words(node):
    """The words of a literal command, or None when the node is not one."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value.split()
    if isinstance(node, (ast.List, ast.Tuple)) and node.elts and all(
            isinstance(e, ast.Constant) and isinstance(e.value, str) for e in node.elts):
        return [e.value for e in node.elts]
    return None


def head(argv):
    return argv[0].split('/')[-1] if argv else ''


def command_kind(argv):
    """(kind, detail) for a literal command, or None."""
    name = head(argv)
    if name in PRIVILEGE_WORDS:
        return 'privilege', name
    if name in SERVICE_WORDS:
        return 'service', name
    if name in INSTALLERS and len(argv) > 1 and argv[1] in INSTALL_WORDS:
        return 'install', name + ' ' + argv[1]
    if name.startswith('python') and argv[1:4] == ['-m', 'pip', 'install']:
        return 'install', 'python -m pip install'
    return None


def scan_source(source, rel):
    """Every finding of one script as `(rel, line, kind, detail)`, in source order."""
    tree = ast.parse(source)
    names, docs, elements, found = bindings(tree), docstrings(tree), set(), []
    for node in ast.walk(tree):
        if isinstance(node, (ast.List, ast.Tuple)) and words(node):
            elements.update(id(element) for element in node.elts)
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            name = dotted(node.func, names)
            if name in IDENTITY_CALLS:
                found.append((rel, node.lineno, 'privilege', name))
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split('.')[0] in INSTALL_MODULES:
                    found.append((rel, node.lineno, 'install', 'import ' + alias.name))
        elif isinstance(node, ast.ImportFrom) and node.module and node.module.split('.')[0] in INSTALL_MODULES:
            found.append((rel, node.lineno, 'install', 'import ' + node.module))
        elif isinstance(node, (ast.List, ast.Tuple)) or (isinstance(node, ast.Constant) and id(node) not in docs):
            argv = words(node)
            if not argv:
                continue
            kind = None if id(node) in elements else command_kind(argv)
            if kind:
                found.append((rel, node.lineno) + kind)
            elif isinstance(node, ast.Constant):
                match = STARTUP.search(node.value)
                if match:
                    found.append((rel, node.lineno, 'startup-file', match.group(0).strip()))
    return sorted(found, key=lambda item: (item[1], item[2], item[3]))


def scan(root):
    """(script count, findings) for every `*.py` under root, paths relative to root."""
    paths = sorted(path for path in root.rglob('*.py') if '__pycache__' not in path.parts)
    findings = []
    for path in paths:
        findings.extend(scan_source(path.read_bytes(), path.relative_to(root).as_posix()))
    return len(paths), findings


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', required=True)
    args = parser.parse_args(argv)
    root = Path(args.root)
    if not root.is_dir():
        parser.error('--root is not a directory: %s' % args.root)
    count, findings = scan(root)
    for rel, line, kind, detail in findings:
        print('finding: %s:%d: %s: %s' % (rel, line, kind, detail))
    print('scanned %d scripts, findings %d' % (count, len(findings)))
    return 1 if findings else 0


if __name__ == '__main__':
    sys.exit(main())
