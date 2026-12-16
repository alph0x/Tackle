"""Read-only inventory of how a project works, printed as one JSON object.

Usage: python3 -I project_inventory.py --root <dir> [--receipt <results.json>]...

The inventory reads manifests, instruction files and configuration under the root. It runs no discovered command,
opens no sensitive or outside file, probes no service and writes nothing. Exit 0 prints one JSON object. Exit 2 means
an invalid invocation (the root is missing or not a directory, or a receipt is unreadable or is not an
`eval/run_suites.py` result); it prints nothing on stdout and one diagnostic on stderr.

Sensitive names are skipped without being opened. A symlink that resolves outside the root is not followed. A command
found in a file is only declared there, so its `observed` field is always false. An instruction file is reported as
present, never as read. A duration comes only from a supplied receipt.
"""
import argparse
import datetime
import json
import os
import re
import stat
import sys

SCHEMA = 'tackle-project-inventory/1'
MAX_BYTES = 1 << 20
PRUNED = {'.git', 'node_modules', '.venv', 'venv', '__pycache__', '.tox', '.mypy_cache', '.pytest_cache', 'site-packages'}
SENSITIVE_PREFIXES = ('.env', 'id_rsa')
SENSITIVE_NAMES = {'.netrc', '.npmrc', '.pypirc', '.pgpass', '.htpasswd', '.ssh', '.aws', '.gnupg', 'id_dsa',
                   'id_ecdsa', 'id_ed25519'}
SENSITIVE_SUFFIXES = ('.pem', '.key', '.p%d' % 12, '.pfx', '.jks', '.keystore')
SENSITIVE_WORDS = ('secret', 'credential')
STACKS = (('package.json', 'node'), ('deno.json', 'deno'), ('pyproject.toml', 'python'), ('setup.py', 'python'),
          ('setup.cfg', 'python'), ('requirements.txt', 'python'), ('Pipfile', 'python'), ('Cargo.toml', 'rust'),
          ('go.mod', 'go'), ('Gemfile', 'ruby'), ('pom.xml', 'java'), ('build.gradle', 'java'),
          ('build.gradle.kts', 'java'), ('composer.json', 'php'), ('mix.exs', 'elixir'), ('Package.swift', 'swift'))
MAKEFILES = ('Makefile', 'makefile', 'GNUmakefile')
INSTRUCTION_FILES = ('AGENTS.md', 'CLAUDE.md', 'GEMINI.md', '.github/copilot-instructions.md', '.cursorrules',
                     '.windsurfrules')
INSTRUCTION_DIRECTORIES = (('.cursor/rules/', ('.mdc', '.md')), ('.windsurf/rules/', ('.md',)))
OUTPUT_DIRECTORIES = ('dist', 'build', 'out', 'target', 'coverage', 'htmlcov', '.next', '.nuxt', '.svelte-kit',
                      '.output', '.turbo', '.parcel-cache', '_build', 'site')
CONFIG_MEMBERS = (('mcp', '.mcp.json', 'mcpServers'), ('mcp', '.cursor/mcp.json', 'mcpServers'),
                  ('mcp', '.vscode/mcp.json', 'servers'), ('mcp', '.claude/settings.json', 'mcpServers'),
                  ('mcp', '.gemini/settings.json', 'mcpServers'), ('hooks', '.claude/settings.json', 'hooks'),
                  ('hooks', '.claude/settings.local.json', 'hooks'), ('hooks', '.codex/hooks.json', 'hooks'),
                  ('hooks', '.cursor/hooks.json', 'hooks'), ('hooks', '.gemini/settings.json', 'hooks'))
HARNESSES = (('.claude', 'claude-code'), ('.codex', 'codex'), ('.cursor', 'cursor'), ('.cursorrules', 'cursor'),
             ('.gemini', 'gemini-cli'), ('.windsurf', 'windsurf'), ('.windsurfrules', 'windsurf'),
             ('.github/copilot-instructions.md', 'github-copilot'), ('.agents', 'agents'))
NOT_INSPECTED = ('databases', 'external-apis', 'issue-tracker')
MISSING = {
    'stack': 'no manifest at the root (package.json, pyproject.toml, Cargo.toml, go.mod, ...)',
    'commands': 'no command is declared in package.json, a Makefile or a GitHub workflow',
    'instructions': 'no agent instruction file (AGENTS.md, CLAUDE.md, GEMINI.md, copilot, Cursor or Windsurf rules)',
    'durations': 'no receipt with suite results was supplied (--receipt <results.json>)',
}
KNOWN_TOOLS = {'npm', 'npx', 'yarn', 'pnpm', 'bun', 'make', 'pytest', 'tox', 'nox', 'jest', 'vitest', 'mocha', 'eslint',
               'ruff', 'flake8', 'pylint', 'mypy', 'black', 'tsc', 'cargo', 'go', 'just', 'rake', 'rspec', 'phpunit',
               'gradle', 'mvn', 'dotnet', 'deno', 'uv', 'poetry', 'pip', 'python', 'python3', 'ctest', 'cmake',
               'swift', 'mix', 'bundle', 'gradlew', 'mvnw'}
KIND_WORDS = (('test', {'test', 'tests', 'pytest', 'jest', 'vitest', 'mocha', 'unittest', 'tox', 'nox', 'rspec', 'phpunit',
                        'ctest'}),
              ('lint', {'lint', 'eslint', 'flake8', 'pylint', 'ruff', 'clippy', 'golangci', 'rubocop', 'stylelint',
                        'mypy'}),
              ('build', {'build', 'tsc', 'compile', 'webpack', 'rollup', 'esbuild'}))
MAKE_PREFIX = '@-+ '
WORDS = re.compile(r'[^a-z0-9]+')
NEWLINE = re.compile(r'\r\n|\r|\n')
BACKTICK = re.compile(r'`([^`]+)`')
MAKE_RULE = re.compile(r'^([A-Za-z0-9_][A-Za-z0-9_./-]*)\s*:(?![=:])')
WORKFLOW = re.compile(r'\.github/workflows/[^/]+\.ya?ml')
WORKFLOW_RUN = re.compile(r'^\s*(?:-\s+)?run:\s+(\S.*?)\s*$')
QUOTED = re.compile(r'(["\'])(.*)\1')
PAIR = re.compile(r'("(?:[^"\\]|\\.)*")\s*:\s*("(?:[^"\\]|\\.)*")')
GENERATED = re.compile(r'linguist-generated(?:=(?!false$|0$).+)?')
IGNORE_AFFIX = re.compile(r'^(?:/|\*\*/)|/\*{0,2}$')


class Refused(Exception):
    """An invalid invocation; the message is the one diagnostic."""


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Refused(message)


def is_sensitive(name):
    low = name.lower()
    return (low.startswith(SENSITIVE_PREFIXES) or low in SENSITIVE_NAMES or low.endswith(SENSITIVE_SUFFIXES)
            or any(word in low for word in SENSITIVE_WORDS))


def kind_of(name, command):
    """Classify by the declared name first, then by the words of the command text."""
    for text in (name, command):
        words = set(WORDS.split(text.lower()))
        for kind, group in KIND_WORDS:
            if words & group:
                return kind
    return 'other'


def command_like(span):
    tokens = span.split()
    first = tokens[0] if tokens else ''
    return first in KNOWN_TOOLS or first.startswith('./')


def split_lines(text):
    return None if text is None else NEWLINE.split(text)


def key_index(lines, key, start=0):
    """The 0-based index of the first line from `start` that holds `"key":`, or `start` when none does."""
    pattern = re.compile(f'"{re.escape(key)}"\\s*:')
    for index in range(start, len(lines)):
        if pattern.search(lines[index]):
            return index
    return start


def parse_time(value):
    return datetime.datetime.fromisoformat(value.replace('Z', '+00:00'))


def suite_duration(path, suite):
    try:
        name, code = suite['path'], suite['exit']
        seconds = (parse_time(suite['end']) - parse_time(suite['start'])).total_seconds()
        valid = isinstance(name, str) and type(code) is int and seconds >= 0
    except (AttributeError, KeyError, TypeError, ValueError):
        valid = False
    if not valid:
        raise Refused(f'receipt is not a suite-registry result: {path}')
    return {'name': name, 'seconds': seconds, 'exit': code, 'source': path}


def receipt_durations(path):
    if is_sensitive(os.path.basename(path)):
        raise Refused(f'receipt has a sensitive name and is not opened: {path}')
    try:
        with open(path, 'rb') as handle:
            data = json.loads(handle.read().decode('utf-8'))
    except (OSError, ValueError) as error:
        raise Refused(f'receipt is unreadable or not JSON: {path} ({error})')
    suites = data.get('suites') if isinstance(data, dict) else None
    if not isinstance(suites, list):
        raise Refused(f'receipt is not a suite-registry result (no "suites" list): {path}')
    return [suite_duration(path, suite) for suite in suites]


def ordered(items):
    return sorted(items, key=lambda item: json.dumps(item, sort_keys=True))


class Inventory:
    def __init__(self, root):
        self.root = root
        self.files = set()
        self.dirs = set()
        self.skipped = {}
        self.unknowns = {}
        self.stack = []
        self.commands = []
        self.instructions = []
        self.conflicts = []
        self.generated = []
        self.integrations = set()
        self.durations = []

    # ---- bookkeeping -------------------------------------------------------------------------------------------
    def skip(self, rel, reason):
        self.skipped.setdefault(rel, reason)

    def unknown(self, category, reason):
        self.unknowns[category, reason] = {'category': category, 'reason': reason}

    def inside(self, path):
        return os.path.commonpath([self.root, path]) == self.root

    def absolute(self, rel):
        return os.path.join(self.root, rel)

    def relative(self, path):
        return os.path.relpath(path, self.root).replace(os.sep, '/')

    def add_command(self, name, command, rel, number):
        self.commands.append({'kind': kind_of(name, command), 'command': command, 'source': f'{rel}:{number}',
                              'observed': False})

    # ---- walk --------------------------------------------------------------------------------------------------
    def admit(self, rel, name, is_dir):
        """Return 'file' or 'dir' for an entry that may be used, or None after recording why it is skipped."""
        if is_sensitive(name):
            return self.skip(rel, 'sensitive name; never opened')
        path = self.absolute(rel)
        if not os.path.islink(path):
            return 'dir' if is_dir else 'file'
        target = os.path.realpath(path)
        if not self.inside(target):
            return self.skip(rel, 'symlink resolves outside the root; not followed')
        if any(is_sensitive(part) for part in self.relative(target).split('/')):
            return self.skip(rel, 'sensitive target behind a symlink; never opened')
        if not os.path.exists(target):
            return self.skip(rel, 'symlink target is missing')
        return 'dir' if os.path.isdir(target) else 'file'

    def take(self, dirpath, name, is_dir):
        rel = self.relative(os.path.join(dirpath, name))
        kind = self.admit(rel, name, is_dir)
        if kind:
            (self.dirs if kind == 'dir' else self.files).add(rel)
        return kind == 'dir' and name not in PRUNED

    def walk(self):
        def unreadable(error):
            self.skip(self.relative(error.filename), f'unreadable directory: {error.strerror}')

        for dirpath, dirnames, filenames in os.walk(self.root, followlinks=False, onerror=unreadable):
            dirnames[:] = [name for name in sorted(dirnames) if self.take(dirpath, name, True)]
            for name in sorted(filenames):
                self.take(dirpath, name, False)

    # ---- reading -----------------------------------------------------------------------------------------------
    def text(self, rel):
        """The decoded text of an admitted file, or None when it is absent, oversized or unreadable."""
        if rel not in self.files:
            return None
        path = self.absolute(rel)
        try:
            info = os.stat(path)
            if not stat.S_ISREG(info.st_mode):
                self.skip(rel, 'not a regular file')
            elif info.st_size > MAX_BYTES:
                self.skip(rel, f'oversized: more than {MAX_BYTES} bytes')
            else:
                with open(path, 'rb') as handle:
                    return handle.read().decode('utf-8', 'replace')
        except OSError as error:
            self.skip(rel, f'unreadable: {error.strerror}')
        return None

    def lines(self, rel):
        return split_lines(self.text(rel))

    def json(self, rel):
        """(data, lines) of an admitted JSON object file; an unknown is recorded when it does not parse."""
        text = self.text(rel)
        data = None
        if text is not None:
            try:
                data = json.loads(text)
            except ValueError as error:
                self.unknown('input', f'{rel} is not valid JSON: {error}')
            else:
                if not isinstance(data, dict):
                    self.unknown('input', f'{rel} is not a JSON object')
                    data = None
        return data, split_lines(text)

    # ---- sections ----------------------------------------------------------------------------------------------
    def find_stack(self):
        self.stack = [{'ecosystem': ecosystem, 'evidence': name} for name, ecosystem in STACKS if name in self.files]

    def find_package_scripts(self):
        data, lines = self.json('package.json')
        scripts = (data or {}).get('scripts')
        if scripts is None:
            return
        if not isinstance(scripts, dict):
            self.unknown('input', 'package.json "scripts" is not an object')
            return
        found = {}
        for index in range(key_index(lines, 'scripts'), len(lines)):
            for key, value in PAIR.findall(lines[index]):
                if scripts.get(json.loads(key)) == json.loads(value):
                    found.setdefault(json.loads(key), index + 1)
        for name, command in scripts.items():
            if name in found:
                self.add_command(name, command, 'package.json', found[name])
            else:
                self.unknown('input', f'package.json script "{name}" is not a string on a single line')

    def find_make_recipes(self, rel):
        target = None
        for index, line in enumerate(self.lines(rel) or []):
            rule = MAKE_RULE.match(line)
            if rule:
                target = rule.group(1)
            elif target and line.startswith('\t'):
                command = line.strip().lstrip(MAKE_PREFIX)
                if command and not command.startswith('#'):
                    self.add_command(target, command, rel, index + 1)

    def find_workflow_steps(self, rel):
        for index, line in enumerate(self.lines(rel) or []):
            match = WORKFLOW_RUN.match(line)
            if not match:
                continue
            value = match.group(1)
            if value[0] in '|>':
                self.unknown('ci-commands', f'{rel}:{index + 1} holds a multi-line run block that is not parsed')
            else:
                quoted = QUOTED.fullmatch(value)
                self.add_command('', quoted.group(2) if quoted else value, rel, index + 1)

    def find_commands(self):
        self.find_package_scripts()
        for rel in MAKEFILES:
            self.find_make_recipes(rel)
        for rel in self.workflows():
            self.find_workflow_steps(rel)

    def workflows(self):
        return [rel for rel in sorted(self.files) if WORKFLOW.fullmatch(rel)]

    def find_instructions(self):
        found = [rel for rel in INSTRUCTION_FILES if rel in self.files]
        for prefix, suffixes in INSTRUCTION_DIRECTORIES:
            found += [rel for rel in sorted(self.files)
                      if rel.startswith(prefix) and rel.endswith(suffixes) and '/' not in rel[len(prefix):]]
        self.instructions = [{'path': rel, 'status': 'present'} for rel in found]
        canonical = {}
        for rel in found:
            canonical.setdefault(os.path.realpath(self.absolute(rel)), rel)
        named = {}
        for rel in sorted(canonical.values()):
            for index, line in enumerate(self.lines(rel) or []):
                kinds = [kind for kind, _ in KIND_WORDS if kind in line.lower()]
                for span in BACKTICK.findall(line):
                    command = ' '.join(span.split())
                    if command_like(command):
                        for kind in kinds:
                            named.setdefault(kind, {}).setdefault(rel, {}).setdefault(command, []).append(index + 1)
        for kind, files in sorted(named.items()):
            if len({frozenset(commands) for commands in files.values()}) > 1:
                self.conflicts.append({
                    'kind': kind,
                    'commands': sorted({command for commands in files.values() for command in commands}),
                    'sources': sorted(f'{rel}:{number}' for rel, commands in files.items()
                                      for numbers in commands.values() for number in numbers)})

    def find_generated(self):
        for index, line in enumerate(self.lines('.gitattributes') or []):
            tokens = line.partition('#')[0].split()
            if any(GENERATED.fullmatch(attribute) for attribute in tokens[1:]):
                self.generated.append({'path': tokens[0], 'evidence': f'.gitattributes:{index + 1}'})
        ignored = {}
        for index, line in enumerate(self.lines('.gitignore') or []):
            ignored.setdefault(IGNORE_AFFIX.sub('', line.strip()), index + 1)
        for name in OUTPUT_DIRECTORIES:
            if name in self.dirs and name in ignored:
                self.generated.append({'path': f'{name}/', 'evidence': f'.gitignore:{ignored[name]}'})

    def find_integrations(self):
        for rel in self.workflows():
            self.integrations.add(('ci', rel, rel))
        for kind, rel, key in CONFIG_MEMBERS:
            data, lines = self.json(rel)
            group = (data or {}).get(key)
            if group is None:
                continue
            if not isinstance(group, dict):
                self.unknown('input', f'{rel} "{key}" is not an object')
                continue
            section = key_index(lines, key)
            for name in group:
                self.integrations.add((kind, name, f'{rel}:{key_index(lines, name, section) + 1}'))
        for marker, name in HARNESSES:
            if marker in self.dirs or marker in self.files:
                self.integrations.add(('harness', name, marker))

    def result(self):
        for category in NOT_INSPECTED:
            self.unknown(category, 'not inspected: the inventory reads no service and no connection setting')
        for category, entries in (('stack', self.stack), ('commands', self.commands),
                                  ('instructions', self.instructions), ('durations', self.durations)):
            if not entries:
                self.unknown(category, MISSING[category])
        return {
            'schema': SCHEMA,
            'stack': ordered(self.stack),
            'commands': ordered(self.commands),
            'instructions': ordered(self.instructions),
            'conflicts': ordered(self.conflicts),
            'generated': ordered(self.generated),
            'integrations': ordered({'kind': k, 'name': n, 'source': s} for k, n, s in self.integrations),
            'durations': ordered(self.durations),
            'unknowns': ordered(self.unknowns.values()),
            'skipped': ordered({'path': p, 'reason': r} for p, r in self.skipped.items()),
        }


def inventory(root, receipts):
    if not os.path.isdir(root):
        raise Refused(f'root is missing or not a directory: {root}')
    project = Inventory(os.path.realpath(root))
    for path in receipts:
        project.durations += receipt_durations(path)
    project.walk()
    project.find_stack()
    project.find_commands()
    project.find_instructions()
    project.find_generated()
    project.find_integrations()
    return project.result()


def main(argv=None):
    parser = Parser(add_help=False)
    parser.add_argument('--root', required=True)
    parser.add_argument('--receipt', action='append', default=[])
    try:
        arguments = parser.parse_args(argv)
        result = inventory(arguments.root, arguments.receipt)
    except Refused as error:
        sys.stderr.write(f'project_inventory: {error}\n')
        return 2
    sys.stdout.write(json.dumps(result, indent=2, sort_keys=True) + '\n')


if __name__ == '__main__':
    sys.exit(main())
