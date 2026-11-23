"""Check the raw author and committer identity of every commit in a range against an accepted policy.

Usage: python3 -I -B identity_check.py --repo DIR --tag REV --tip REV --config FILE
The range is `REV^{commit}..TIP`. The policy is the `identity_policy` object of the release configuration.
Prints the result as JSON. Exit 0 for ok, 1 for mismatch or indeterminate, 2 on unknown input.

Result status: `ok`, `mismatch` (a commit differs from the policy) or `indeterminate` (the range or the policy
cannot be judged: unresolved tag, tag not an ancestor, unreadable range, missing or invalid policy). Only
read-only Git queries run. Raw `%an %ae %cn %ce` fields decide; the mailmap and local configuration never do.
"""
import argparse
import json
import subprocess
import sys

ROLES = ('author', 'committer')
FIELD, RECORD = '\x1f', '\x1e'


def validate_policy(policy):
    """Return a one-line reason when the policy shape is wrong, else None."""
    if type(policy) is not dict:
        return 'expected object'
    if type(policy.get('source')) is not str or not policy['source'].strip():
        return 'source: expected a non-empty string'
    identities = policy.get('identities')
    if type(identities) is not list or not identities:
        return 'identities: expected a non-empty list'
    roles = {}
    for i, item in enumerate(identities):
        if type(item) is not dict:
            return f'identities[{i}]: expected object'
        for key in ('id', 'name', 'email'):
            if type(item.get(key)) is not str or not item[key]:
                return f'identities[{i}].{key}: expected a non-empty string'
        held = item.get('roles')
        if type(held) is not list or not held or len(set(held)) != len(held) or any(r not in ROLES for r in held):
            return f'identities[{i}].roles: expected a non-empty list of author, committer'
        if item['id'] in roles:
            return f'identities[{i}].id: duplicate id {item["id"]}'
        roles[item['id']] = held
    if 'combinations' in policy:
        combinations = policy['combinations']
        if type(combinations) is not list or not combinations:
            return 'combinations: expected a non-empty list when present'
        for i, pair in enumerate(combinations):
            if type(pair) is not list or len(pair) != 2 or any(type(x) is not str for x in pair):
                return f'combinations[{i}]: expected [author id, committer id]'
            if pair[0] not in roles or pair[1] not in roles:
                return f'combinations[{i}]: unknown identity id'
            if 'author' not in roles[pair[0]] or 'committer' not in roles[pair[1]]:
                return f'combinations[{i}]: identity lacks the role it is paired for'
    return None


def git(repo, *args):
    return subprocess.run(['git', *args], cwd=str(repo), capture_output=True)


def resolve(repo, revision):
    result = git(repo, 'rev-parse', '--verify', '--quiet', f'{revision}^{{commit}}')
    text = result.stdout.decode('ascii', 'replace').strip()
    return text if result.returncode == 0 and len(text) >= 40 else None


def judge(identities, role, name, email):
    """Return (matching ids, field name or None, detail) for one raw identity in one role."""
    exact = [i for i in identities if i['name'] == name and i['email'] == email]
    valid = [i['id'] for i in exact if role in i['roles']]
    if valid:
        return valid, None, None
    shown = f'{name} <{email}>'
    if exact:
        return [], role, f'{shown} is not accepted as {role}'
    by_name = any(i['name'] == name and role in i['roles'] for i in identities)
    by_email = any(i['email'] == email and role in i['roles'] for i in identities)
    if by_name and not by_email:
        return [], f'{role} email', f'{shown}: the email differs from the accepted one'
    if by_email and not by_name:
        return [], f'{role} name', f'{shown}: the name differs from the accepted one'
    return [], role, f'{shown} is not an accepted {role}'


def check(repo, tag, tip, policy):
    """Judge every commit in `tag^{commit}..tip`. Anything unreadable or unparseable is indeterminate."""
    result = {'status': 'indeterminate', 'range': f'{tag}^{{commit}}..{tip}', 'commits': 0, 'mismatches': [],
              'reason': None, 'diagnostics': []}

    def undecided(reason):
        result['reason'] = reason
        result['diagnostics'] = [f'indeterminate: {reason} (range {result["range"]})']
        return result

    if policy is None:
        return undecided('no accepted identity policy')
    problem = validate_policy(policy)
    if problem:
        return undecided(f'invalid identity policy: {problem}')
    since, until = resolve(repo, tag), resolve(repo, tip)
    if since is None:
        return undecided(f'{tag} does not resolve to a commit')
    if until is None:
        return undecided(f'{tip} does not resolve to a commit')
    ancestry = git(repo, 'merge-base', '--is-ancestor', since, until).returncode
    if ancestry == 1:
        return undecided(f'{tag} is not an ancestor of {tip}')
    if ancestry != 0:
        return undecided('the range is unreadable')
    log = git(repo, 'log', '--no-use-mailmap', '--reverse', f'--format=%H{FIELD}%an{FIELD}%ae{FIELD}%cn{FIELD}%ce{RECORD}',
              f'{since}..{until}')
    if log.returncode:
        return undecided('the range is unreadable')
    rows = [r.strip('\n') for r in log.stdout.decode('utf-8', 'surrogateescape').split(RECORD) if r.strip('\n')]
    commits = []
    for row in rows:
        fields = row.split(FIELD)
        if len(fields) != 5:
            return undecided('a commit record is unparseable')
        commits.append(fields)
    identities = policy['identities']
    combinations = {tuple(pair) for pair in policy.get('combinations', [])} if 'combinations' in policy else None
    for commit, author_name, author_email, committer_name, committer_email in commits:
        found = {}
        for role, name, email in (('author', author_name, author_email), ('committer', committer_name, committer_email)):
            ids, field, detail = judge(identities, role, name, email)
            found[role] = ids
            if field:
                result['mismatches'].append({'commit': commit, 'field': field, 'detail': detail})
        if combinations is not None and found['author'] and found['committer']:
            if not any((a, c) in combinations for a in found['author'] for c in found['committer']):
                result['mismatches'].append({'commit': commit, 'field': 'combination',
                                             'detail': f'pair {found["author"][0]}, {found["committer"][0]} is not listed'})
    result['commits'] = len(commits)
    if result['mismatches']:
        result['status'] = 'mismatch'
        result['diagnostics'] = [f'identity mismatch in range {result["range"]}'] + [
            f'commit {m["commit"]} field {m["field"]}: {m["detail"]}' for m in result['mismatches']]
    else:
        result['status'] = 'ok'
    return result


class Parser(argparse.ArgumentParser):
    def error(self, message):
        print(f'identity_check: {message}', file=sys.stderr)
        raise SystemExit(2)


def main(argv=None):
    parser = Parser(prog='identity_check.py', add_help=False)
    for name in ('repo', 'tag', 'tip', 'config'):
        parser.add_argument('--' + name, required=True)
    args = parser.parse_args(argv)
    try:
        with open(args.config, encoding='utf-8') as handle:
            data = json.load(handle)
    except (OSError, ValueError) as error:
        parser.error(f'cannot read --config: {error}')
    if type(data) is not dict:
        parser.error('--config must hold a JSON object')
    result = check(args.repo, args.tag, args.tip, data.get('identity_policy'))
    print(json.dumps(result, indent=1))
    return 0 if result['status'] == 'ok' else 1


if __name__ == '__main__':
    sys.exit(main())
