#!/usr/bin/env python3
"""Say what the skills.sh audit pages report about the published release.

Reads the socket, snyk and agent-trust-hub pages with curl, or <name>.html files from --from-dir, and
gives each page one state:
  finding     analyzed more than 14 hours after --published, with a verdict other than Pass or a
              finding of medium severity or higher
  clean       analyzed more than 14 hours after --published, Pass and no such finding
  uncertain   analyzed within 14 hours of --published, on either side
  stale       analyzed more than 14 hours before --published
  unreadable  no page, verdict or recognizable time, a page of another skill or auditor, or a Pass that
              names a severity of medium or higher where no finding or risk level is read
The pages name no time zone, and the 14 hours cover any. Exit 0 when all three are clean, 1 when one
has a finding, else 3 when one is unreadable, else 4; 2 when it cannot start.
"""
import argparse
import datetime
import html
import json
import re
import subprocess
import sys
from pathlib import Path

SKILL = 'tackle'
HOME = '/alph0x/tackle/' + SKILL
URL = 'https://www.skills.sh%s/security/%%s' % HOME
AUDITORS = {'socket': 'Socket', 'snyk': 'Snyk', 'agent-trust-hub': 'Gen Agent Trust Hub'}
MARGIN = datetime.timedelta(hours=14)
HEAD = re.compile(r'<h1>([^<]*)</h1>\s*<div>\s*<span>([A-Za-z]+)</span>\s*<p>\s*Audited by\s*<span>([^<]*)</span>')
ANALYZED = re.compile(r'<dt>Analyzed(?: At)?</dt>\s*<dd>([^<]*)</dd>')
SEVERITY = r'(?i:low|medium|high|critical)'
LISTED = re.compile(r'<span>([^<]+)</span>\s*</div>\s*<span>(%s)</span>' % SEVERITY)
# Any element or risk level that says medium or more, listed as a finding or not.
SERIOUS = re.compile(r'(?:>|Risk Level:)\s*((?i:medium|high|critical))\s*<')
# Visible text that looks like a severity in a shape the two above may not read.
DOUBT = re.compile(r'\b(?:MEDIUM|HIGH|CRITICAL)\b|(?i:severity(?: level)?\s*:\s*(?:medium|high|critical)\b|'
                   r'\((?:medium|high|critical)\)|\b(?:medium|high|critical)[ -](?:risk|severity)\b)')


def fetch(name, folder):
    """The page as text, or None when it cannot be had."""
    try:
        if folder is not None:
            return (folder / (name + '.html')).read_bytes().decode('utf-8', 'replace')
        done = subprocess.run(['curl', '-fsSL', '--max-time', '30', URL % name], stdout=subprocess.PIPE)
    except OSError:
        return None
    return None if done.returncode else done.stdout.decode('utf-8', 'replace')


def read_page(name, text):
    """(verdict, analyzed, findings, ours, doubtful): what the page says, whether it is the page asked
    for and whether its visible text names a serious severity."""
    text = re.sub(r'(?s)<script\b.*?</script>|<style\b.*?</style>|<!--.*?-->', '', text)
    main = re.search(r'(?s)<main\b.*?</main>', text)
    if main is None:
        return None, None, [], False, False
    linked = 'href="%s"' % HOME in main[0]
    body = re.sub(r'<(\w+)\s[^>]*>', r'<\1>', main[0])
    head, moment = HEAD.search(body), ANALYZED.search(body)
    try:
        analyzed = datetime.datetime.strptime(moment[1].strip(), '%b %d, %Y, %I:%M %p') if moment else None
    except ValueError:
        analyzed = None
    findings = [{'name': label.strip(), 'severity': severity.upper()} for label, severity in LISTED.findall(body)]
    listed = {finding['severity'] for finding in findings}
    findings += [{'name': 'unlisted', 'severity': severity}
                 for severity in sorted({found.upper() for found in SERIOUS.findall(body)} - listed)]
    ours = linked and head is not None and head[1].strip() == SKILL and head[3].strip() == AUDITORS[name]
    doubtful = DOUBT.search(' '.join(html.unescape(re.sub(r'<[^>]+>', ' ', body)).split())) is not None
    return head and head[2], analyzed, findings, ours, doubtful


def state(verdict, analyzed, findings, ours, doubtful, published):
    if not ours or analyzed is None:
        return 'unreadable'
    age = analyzed - published
    if age < -MARGIN:
        return 'stale'
    if age <= MARGIN:
        return 'uncertain'
    serious = any(finding['severity'] != 'LOW' for finding in findings)
    if verdict != 'Pass' or serious:
        return 'finding'
    return 'unreadable' if doubtful else 'clean'


def audit(name, folder, published):
    text = fetch(name, folder)
    read = read_page(name, text) if text is not None else (None, None, [], False, False)
    verdict, analyzed, findings = read[:3]
    return {'page': name, 'status': state(*read, published), 'verdict': verdict,
            'analyzed': analyzed and analyzed.isoformat(timespec='minutes'), 'findings': findings}


def exit_code(statuses):
    if 'finding' in statuses:
        return 1
    if 'unreadable' in statuses:
        return 3
    return 0 if statuses == {'clean'} else 4


def moment(value):
    """An ISO 8601 time with a zone, as naive UTC."""
    found = datetime.datetime.fromisoformat(value[:-1] + '+00:00' if value.endswith('Z') else value)
    if found.tzinfo is None:
        raise ValueError('no time zone')
    return found.astimezone(datetime.timezone.utc).replace(tzinfo=None)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--published', required=True, type=moment, metavar='ISO8601',
                        help='when the release was published, with its time zone')
    parser.add_argument('--from-dir', type=Path, help='read <name>.html files from here instead of the network')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args(argv)
    pages = [audit(name, args.from_dir, args.published) for name in AUDITORS]
    if args.json:
        print(json.dumps({'pages': pages}))
    else:
        for page in pages:
            print('%s: %s verdict=%s analyzed=%s' % (page['page'], page['status'], page['verdict'] or 'n/a',
                                                     page['analyzed'] or 'n/a'))
            for finding in page['findings']:
                print('  %s %s' % (finding['severity'], finding['name']))
    return exit_code({page['status'] for page in pages})


if __name__ == '__main__':
    sys.exit(main())
