"""Audit pages of skills.sh: the state and exit code of each, on minimal copies written by hand.

No test uses the network: pages come from a folder, or from a `curl` planted on PATH. Standard library only.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
SCRIPT = ROOT / 'maintaining/registry_audits.py'
PAGES = ('socket', 'snyk', 'agent-trust-hub')
AUDITORS = {'socket': 'Socket', 'snyk': 'Snyk', 'agent-trust-hub': 'Gen Agent Trust Hub'}
PUBLISHED = '2026-03-10T12:00:00Z'
LATER = 'Mar 12, 2026, 09:00 AM'


def page(name, verdict='Pass', analyzed=LATER, skill='tackle', auditor=None, body=''):
    head = ('<span class="v">%s</span>' % verdict) if verdict else ''
    term = 'Analyzed At' if name == 'socket' else 'Analyzed'
    moment = '<div><dt class="k">%s</dt><dd class="d">%s</dd></div>' % (term, analyzed) if analyzed else ''
    return ('<html><body><script>self.x="<span>HIGH</span>"</script><main class="m">'
            '<a href="/alph0x/%s/%s">%s</a><h1 class="t">%s</h1><div>%s<p class="p">Audited by<!-- --> <span>%s</span>'
            ' on<!-- --> <!-- -->Mar 12, 2026</p></div>%s<dl>%s</dl></main></body></html>'
            % (skill, skill, skill, skill, head, auditor or AUDITORS[name], body, moment))


def issue(label, severity):
    return '<div><div><span class="a">%s</span></div><span class="b">%s</span></div>' % (label, severity)


class Audits(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='registry-audits-')
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)

    def run_tool(self, *args, env=None):
        return subprocess.run([sys.executable, '-I', '-B', str(SCRIPT), *args], capture_output=True, text=True,
                              env=env, timeout=60)

    def audit(self, changed=None, published=PUBLISHED):
        """(exit code, {page: entry}) with every page clean except those in `changed`; None removes one."""
        pages = {name: page(name) for name in PAGES}
        pages.update(changed or {})
        for name, text in pages.items():
            path = self.folder / (name + '.html')
            path.unlink(missing_ok=True)
            if text is not None:
                path.write_text(text, encoding='utf-8')
        done = self.run_tool('--published', published, '--from-dir', str(self.folder), '--json')
        report = json.loads(done.stdout)
        return done.returncode, {entry['page']: entry for entry in report['pages']}

    def state(self, text, published=PUBLISHED):
        code, entries = self.audit({'snyk': text}, published)
        return code, entries['snyk']['status']

    def test_three_clean_pages(self):
        code, entries = self.audit()
        self.assertEqual((code, [entries[name]['status'] for name in PAGES]), (0, ['clean'] * 3))

    def test_a_warning_is_a_finding_and_its_findings_are_read(self):
        code, entries = self.audit({'snyk': page('snyk', 'Warn', body=issue('W011', 'MEDIUM') + issue('W013', 'MEDIUM'))})
        self.assertEqual((code, entries['snyk']['status'], entries['snyk']['verdict']), (1, 'finding', 'Warn'))
        self.assertEqual(entries['snyk']['findings'], [{'name': 'W011', 'severity': 'MEDIUM'},
                                                       {'name': 'W013', 'severity': 'MEDIUM'}])
        self.assertEqual(entries['snyk']['analyzed'], '2026-03-12T09:00')

    def test_another_verdict_without_findings_is_a_finding(self):
        self.assertEqual(self.state(page('snyk', 'Fail')), (1, 'finding'))

    def test_a_pass_with_a_medium_or_higher_finding_is_a_finding(self):
        for body in (issue('W099', 'MEDIUM'), issue('x.py', 'High'), '<p><strong>CRITICAL</strong> x</p>',
                     '<span>Risk Level: <!-- -->MEDIUM</span>'):
            with self.subTest(body):
                self.assertEqual(self.state(page('snyk', body=body)), (1, 'finding'))

    def test_a_low_finding_and_a_safe_risk_level_stay_clean(self):
        body = issue('scripts/x.py', 'LOW') + '<span>Risk Level: <!-- -->SAFE</span>'
        self.assertEqual(self.state(page('snyk', body=body)), (0, 'clean'))

    def test_an_old_analysis_is_stale_whatever_it_says(self):
        for verdict in ('Pass', 'Warn'):
            with self.subTest(verdict):
                self.assertEqual(self.state(page('snyk', verdict, 'Mar 8, 2026, 09:00 AM')), (4, 'stale'))

    def test_a_page_in_doubt_is_unreadable_never_clean(self):
        cases = {
            'no analysis time': page('snyk', analyzed=None),
            'unknown time format': page('snyk', analyzed='yesterday'),
            'no verdict': page('snyk', verdict=None),
            'empty': '',
            'changed design': page('snyk').replace('Audited by', 'Reviewed by'),
            'no main': page('snyk').replace('<main', '<section').replace('</main>', '</section>'),
            'another skill': page('snyk', skill='other'),
            'another owner': page('snyk').replace('/alph0x/', '/someone/'),
            'another auditor': page('snyk', auditor='Socket'),
            'absent': None,
        }
        for label, text in cases.items():
            with self.subTest(label):
                self.assertEqual(self.state(text), (3, 'unreadable'))

    def test_a_pass_naming_a_severity_in_an_unknown_shape_is_never_clean(self):
        for body in ('<span>Severity: <!-- -->HIGH</span>', '<p>One high severity issue</p>',
                     '<p>[DATA_EXPOSURE] (MEDIUM): reads a file.</p>', '<span>Medium risk</span>',
                     '<span>Medium&nbsp;risk</span>', '<p>Medium\n risk</p>', '<p>Severity level: high</p>'):
            with self.subTest(body):
                self.assertEqual(self.state(page('snyk', body=body)), (3, 'unreadable'))
                self.assertEqual(self.state(page('snyk', 'Warn', body=body)), (1, 'finding'))

    def test_a_severity_outside_a_listed_finding_is_reported_as_unlisted(self):
        _, entries = self.audit({'snyk': page('snyk', body='<p>Risk Level: <!-- -->HIGH</p>')})
        self.assertEqual((entries['snyk']['status'], entries['snyk']['findings']),
                         ('finding', [{'name': 'unlisted', 'severity': 'HIGH'}]))

    def test_a_page_with_invalid_bytes_is_still_judged(self):
        for name in PAGES:
            (self.folder / (name + '.html')).write_bytes(page(name, body='<p>~</p>').encode().replace(b'~', b'\xff'))
        done = self.run_tool('--published', PUBLISHED, '--from-dir', str(self.folder), '--json')
        self.assertEqual(done.returncode, 0, done.stderr)

    def test_what_was_read_is_printed_for_an_unreadable_page(self):
        _, entries = self.audit({'snyk': page('snyk', 'Warn', None, body=issue('W011', 'MEDIUM'))})
        self.assertEqual((entries['snyk']['verdict'], entries['snyk']['findings']),
                         ('Warn', [{'name': 'W011', 'severity': 'MEDIUM'}]))

    def test_text_output_gives_state_verdict_time_and_findings(self):
        (self.folder / 'snyk.html').write_text(page('snyk', 'Warn', body=issue('W011', 'MEDIUM')), encoding='utf-8')
        done = self.run_tool('--published', PUBLISHED, '--from-dir', str(self.folder))
        self.assertEqual(done.returncode, 1, done.stderr)
        self.assertIn('snyk: finding verdict=Warn analyzed=2026-03-12T09:00\n  MEDIUM W011\n', done.stdout)
        self.assertIn('socket: unreadable verdict=n/a analyzed=n/a\n', done.stdout)

    def test_the_fourteen_hour_margin(self):
        # Published 2026-03-10 12:00 UTC: 14 hours later is 02:00 on the 11th, earlier is 22:00 on the 9th.
        for analyzed, expected in (('Mar 11, 2026, 02:00 AM', (4, 'uncertain')),
                                   ('Mar 11, 2026, 02:01 AM', (0, 'clean')),
                                   ('Mar 09, 2026, 10:00 PM', (4, 'uncertain')),
                                   ('Mar 09, 2026, 09:59 PM', (4, 'stale')),
                                   ('Mar 10, 2026, 12:00 PM', (4, 'uncertain'))):
            with self.subTest(analyzed):
                self.assertEqual(self.state(page('snyk', analyzed=analyzed)), expected)
        self.assertEqual(self.state(page('snyk', 'Warn', 'Mar 11, 2026, 02:00 AM')), (4, 'uncertain'))

    def test_published_is_read_in_its_zone(self):
        self.assertEqual(self.state(page('snyk', analyzed='Mar 11, 2026, 02:01 AM'), '2026-03-10T14:00:00+02:00'),
                         (0, 'clean'))

    def test_published_needs_a_zone_and_a_date(self):
        for value in ('2026-03-10T12:00:00', 'soon'):
            with self.subTest(value):
                done = self.run_tool('--published', value, '--from-dir', str(self.folder))
                self.assertEqual((done.returncode, done.stdout), (2, ''), done.stderr)
        self.assertEqual(self.run_tool('--from-dir', str(self.folder)).returncode, 2)

    def test_a_finding_wins_over_unreadable_and_unreadable_over_stale(self):
        old = page('socket', analyzed='Mar 8, 2026, 09:00 AM')
        self.assertEqual(self.audit({'socket': old, 'snyk': None, 'agent-trust-hub': page('agent-trust-hub', 'Warn')})[0], 1)
        self.assertEqual(self.audit({'socket': old, 'snyk': None})[0], 3)

    def fetch(self, curl):
        """Run without --from-dir and with only `curl` on PATH."""
        binary = self.folder / 'bin'
        binary.mkdir()
        if curl is not None:
            (binary / 'curl').write_text('#!/bin/sh\n' + curl, encoding='utf-8')
            (binary / 'curl').chmod(0o755)
        done = self.run_tool('--published', PUBLISHED, '--json', env=dict(os.environ, PATH=str(binary)))
        return done.returncode, [entry['status'] for entry in json.loads(done.stdout)['pages']]

    def test_absent_curl_is_unreadable(self):
        self.assertEqual(self.fetch(None), (3, ['unreadable'] * 3))

    def test_failing_curl_is_unreadable(self):
        self.assertEqual(self.fetch('exit 22\n'), (3, ['unreadable'] * 3))

    def test_curl_reads_the_three_audit_pages(self):
        for name in PAGES:
            (self.folder / (name + '.html')).write_text(page(name), encoding='utf-8')
        curl = ('[ "$1 $2 $3 $#" = "-fsSL --max-time 30 4" ] || exit 2\nfor last; do :; done\n'
                'case "$last" in https://www.skills.sh/alph0x/tackle/tackle/security/*) ;; '
                '*) exit 2;; esac\nIFS= read -r line < "%s/${last##*/}.html" || :\nprintf %%s "$line"\nprintf "\\377"\n' % self.folder)
        self.assertEqual(self.fetch(curl), (0, ['clean'] * 3))


if __name__ == '__main__':
    unittest.main()
