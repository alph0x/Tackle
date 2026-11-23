#!/usr/bin/env python3
"""Print the cyclomatic complexity of each tracked Python function and mark the changed ones.

The report is informative. It sets no threshold, and its exit code never depends on a count.
Method: a function starts at 1.
Add one for each if or elif, for, async for, while, except handler and conditional expression.
Add one for each match case clause, comprehension for clause and comprehension if clause.
Each boolean operator adds one per operand after the first.
The count skips a nested def, async def or class body; the nested function gets its own row.
A lambda body counts in the enclosing function.
The count skips decorators, argument defaults and annotations.
The module changed_functions.py defines which functions count as changed against a base.
"""
import argparse
import ast
import importlib.util
import os
import sys

sys.dont_write_bytecode = True

METHOD = ('1 + one per if/elif, for, async for, while, except handler, conditional expression, '
          'match case, comprehension for and comprehension if; boolean operator: one per operand after the first; '
          'nested def, async def and class bodies excluded; lambda bodies included; '
          'decorators, argument defaults and annotations not counted')


def load_helper():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'changed_functions.py')
    spec = importlib.util.spec_from_file_location('changed_functions', path)
    module = importlib.util.module_from_spec(spec)
    sys.modules['changed_functions'] = module
    spec.loader.exec_module(module)
    return module


helper = load_helper()
NESTED = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
DECISIONS = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler, ast.IfExp)


def complexity(function):
    """Return the cyclomatic complexity of one function node by the method above."""
    count = 1
    stack = list(function.body)
    while stack:
        node = stack.pop()
        if isinstance(node, NESTED):
            continue
        if isinstance(node, DECISIONS) or isinstance(node, ast.match_case):
            count += 1
        elif isinstance(node, ast.BoolOp):
            count += len(node.values) - 1
        elif isinstance(node, ast.comprehension):
            count += 1 + len(node.ifs)
        stack.extend(ast.iter_child_nodes(node))
    return count


class Parser(argparse.ArgumentParser):
    def error(self, message):
        print('error: %s' % message, file=sys.stderr)
        sys.exit(2)


def nonempty(name):
    def check(value):
        if not value:
            raise argparse.ArgumentTypeError('empty value for %s' % name)
        return value
    return check


def build_parser():
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--repo', required=True, type=nonempty('--repo'), help='Git repository directory')
    parser.add_argument('--base', type=nonempty('--base'), help='Commit to compare against')
    return parser


def report(repo, base):
    """Return the report lines for repo; raise BaseError for a bad repository or base."""
    marks, failed = {}, {}
    if base is not None:
        changes = helper.changed_functions(repo, base)
        marks = {(change.path, change.qualname): change.kind for change in changes.changes}
        failed = dict(changes.unparsed)
    else:
        helper.require_repository(repo)
    rows, unparsed, files = [], [], 0
    for path in helper.tracked_python_files(repo):
        parsed = helper.read_tree(repo, path)
        if parsed is None:
            continue
        files += 1
        tree, reason = parsed
        if tree is None or path in failed:
            unparsed.append((path, failed.get(path, reason)))
            continue
        for name, node in helper.iter_functions(tree):
            rows.append((path, node.lineno, name, complexity(node), marks.get((path, name), '-')))
    rows.sort(key=lambda row: (row[0], row[1], row[2]))
    lines = ['# method: ' + METHOD, 'complexity\tchanged\tfile\tline\tfunction']
    lines.extend('%d\t%s\t%s\t%d\t%s' % (n, mark, path, lineno, name) for path, lineno, name, n, mark in rows)
    lines.extend('unparsed\t%s\t%s' % item for item in sorted(unparsed))
    marked = sum(1 for row in rows if row[4] != '-')
    lines.append('# files=%d functions=%d changed=%d unparsed=%d' % (files, len(rows), marked, len(unparsed)))
    return lines


def main():
    parser = build_parser()
    args = parser.parse_args()
    repo = os.path.abspath(args.repo)
    if not os.path.isdir(repo):
        parser.error('not a directory: %s' % args.repo)
    try:
        lines = report(repo, args.base)
    except helper.BaseError as error:
        print('error: %s' % error, file=sys.stderr)
        return 2
    sys.stdout.write('\n'.join(lines) + '\n')
    return 0


if __name__ == '__main__':
    sys.exit(main())
