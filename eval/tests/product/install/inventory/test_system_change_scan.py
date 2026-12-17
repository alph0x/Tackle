"""System-change scan: the shipped scripts' own code takes no service, startup-file, privilege or install action.

Scripts are read with ``ast`` and never imported. Each planted case is its own test method, written into a
temporary folder, never into this repository. Commands a project configures (a variable argv) are outside
the scan by design. Standard library only; no network, container or model call.
"""
from __future__ import annotations

import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT))
from maintaining import system_change_scan as scan  # noqa: E402

SCRIPTS = ROOT / 'skills/tackle/scripts'
FIXTURE = Path(__file__).resolve().parent / 'fixtures/system-change'
EXPECTED = [
    ('planted.py', 8, 'install', 'import pip'),
    ('planted.py', 10, 'privilege', 'sudo'),
    ('planted.py', 11, 'service', 'systemctl'),
    ('planted.py', 12, 'service', 'launchctl'),
    ('planted.py', 13, 'install', 'pip install'),
    ('planted.py', 14, 'install', 'python -m pip install'),
    ('planted.py', 15, 'startup-file', '/.bashrc'),
    ('planted.py', 16, 'startup-file', 'LaunchAgents'),
    ('planted.py', 17, 'privilege', 'os.setuid'),
    ('planted.py', 18, 'privilege', 'shutil.chown'),
]


def kinds(source):
    return [(kind, detail) for _, _, kind, detail in scan.scan_source(source, 'x.py')]


class ShippedScripts(unittest.TestCase):
    def test_the_shipped_scripts_have_no_finding(self):
        count, findings = scan.scan(SCRIPTS)
        self.assertGreater(count, 0)
        self.assertEqual(findings, [])

    def test_the_tracked_fixture_gives_exactly_its_planted_findings(self):
        self.assertEqual(scan.scan(FIXTURE), (2, EXPECTED))


class Detectors(unittest.TestCase):
    """One plain method per detector word or call the contract lists."""

    def test_detects_sudo(self):
        self.assertEqual(kinds("CMD = ['sudo', 'true']\n"), [('privilege', 'sudo')])

    def test_detects_doas(self):
        self.assertEqual(kinds("CMD = 'doas reboot'\n"), [('privilege', 'doas')])

    def test_detects_su(self):
        self.assertEqual(kinds("CMD = ['su', '-c', 'x']\n"), [('privilege', 'su')])

    def test_detects_pkexec(self):
        self.assertEqual(kinds("CMD = ('/usr/bin/pkexec', 'x')\n"), [('privilege', 'pkexec')])

    def test_detects_os_setuid(self):
        self.assertEqual(kinds('import os\nos.setuid(0)\n'), [('privilege', 'os.setuid')])

    def test_detects_os_seteuid(self):
        self.assertEqual(kinds('import os\nos.seteuid(0)\n'), [('privilege', 'os.seteuid')])

    def test_detects_os_setgid(self):
        self.assertEqual(kinds('import os\nos.setgid(0)\n'), [('privilege', 'os.setgid')])

    def test_detects_os_setegid(self):
        self.assertEqual(kinds('import os\nos.setegid(0)\n'), [('privilege', 'os.setegid')])

    def test_detects_os_setreuid(self):
        self.assertEqual(kinds('import os\nos.setreuid(0)\n'), [('privilege', 'os.setreuid')])

    def test_detects_os_setregid(self):
        self.assertEqual(kinds('import os\nos.setregid(0)\n'), [('privilege', 'os.setregid')])

    def test_detects_os_setresuid(self):
        self.assertEqual(kinds('import os\nos.setresuid(0)\n'), [('privilege', 'os.setresuid')])

    def test_detects_os_setresgid(self):
        self.assertEqual(kinds('import os\nos.setresgid(0)\n'), [('privilege', 'os.setresgid')])

    def test_detects_os_setgroups(self):
        self.assertEqual(kinds('import os\nos.setgroups(0)\n'), [('privilege', 'os.setgroups')])

    def test_detects_os_initgroups(self):
        self.assertEqual(kinds('import os\nos.initgroups(0)\n'), [('privilege', 'os.initgroups')])

    def test_detects_os_chown(self):
        self.assertEqual(kinds('import os\nos.chown(0)\n'), [('privilege', 'os.chown')])

    def test_detects_os_lchown(self):
        self.assertEqual(kinds('import os\nos.lchown(0)\n'), [('privilege', 'os.lchown')])

    def test_detects_os_fchown(self):
        self.assertEqual(kinds('import os\nos.fchown(0)\n'), [('privilege', 'os.fchown')])

    def test_detects_shutil_chown(self):
        self.assertEqual(kinds("import shutil\nshutil.chown('x', 'root')\n"), [('privilege', 'shutil.chown')])

    def test_detects_systemctl(self):
        self.assertEqual(kinds("CMD = ['systemctl', 'x']\n"), [('service', 'systemctl')])

    def test_detects_service(self):
        self.assertEqual(kinds("CMD = ['service', 'x']\n"), [('service', 'service')])

    def test_detects_launchctl(self):
        self.assertEqual(kinds("CMD = ['launchctl', 'x']\n"), [('service', 'launchctl')])

    def test_detects_crontab(self):
        self.assertEqual(kinds("CMD = ['crontab', 'x']\n"), [('service', 'crontab')])

    def test_detects_update_rc_d(self):
        self.assertEqual(kinds("CMD = ['update-rc.d', 'x']\n"), [('service', 'update-rc.d')])

    def test_detects_chkconfig(self):
        self.assertEqual(kinds("CMD = ['chkconfig', 'x']\n"), [('service', 'chkconfig')])

    def test_detects_sc(self):
        self.assertEqual(kinds("CMD = ['sc', 'x']\n"), [('service', 'sc')])

    def test_detects_pip(self):
        self.assertEqual(kinds("CMD = ['pip', 'install', 'x']\n"), [('install', 'pip install')])

    def test_detects_pip3(self):
        self.assertEqual(kinds("CMD = ['pip3', 'install', 'x']\n"), [('install', 'pip3 install')])

    def test_detects_npm(self):
        self.assertEqual(kinds("CMD = ['npm', 'install', 'x']\n"), [('install', 'npm install')])

    def test_detects_brew(self):
        self.assertEqual(kinds("CMD = ['brew', 'install', 'x']\n"), [('install', 'brew install')])

    def test_detects_apt(self):
        self.assertEqual(kinds("CMD = ['apt', 'install', 'x']\n"), [('install', 'apt install')])

    def test_detects_apt_get(self):
        self.assertEqual(kinds("CMD = ['apt-get', 'install', 'x']\n"), [('install', 'apt-get install')])

    def test_detects_gem(self):
        self.assertEqual(kinds("CMD = ['gem', 'install', 'x']\n"), [('install', 'gem install')])

    def test_detects_cargo(self):
        self.assertEqual(kinds("CMD = ['cargo', 'install', 'x']\n"), [('install', 'cargo install')])

    def test_detects_uv(self):
        self.assertEqual(kinds("CMD = ['uv', 'install', 'x']\n"), [('install', 'uv install')])

    def test_detects_install(self):
        self.assertEqual(kinds("CMD = 'gem install x'\n"), [('install', 'gem install')])

    def test_detects_add(self):
        self.assertEqual(kinds("CMD = 'npm add x'\n"), [('install', 'npm add')])

    def test_detects_m_pip_install(self):
        self.assertEqual(kinds("CMD = 'python3 -m pip install x'\n"), [('install', 'python -m pip install')])

    def test_detects_import_pip(self):
        self.assertEqual(kinds('import pip\n'), [('install', 'import pip')])

    def test_detects_import_ensurepip(self):
        self.assertEqual(kinds('from ensurepip import bootstrap\n'), [('install', 'import ensurepip')])

    def test_detects_etc(self):
        self.assertEqual(kinds("PATH = '/etc/hosts'\n"), [('startup-file', '/etc/')])

    def test_detects_launchagents(self):
        self.assertEqual(kinds("PATH = '~/Library/LaunchAgents/x.plist'\n"), [('startup-file', 'LaunchAgents')])

    def test_detects_launchdaemons(self):
        self.assertEqual(kinds("PATH = '/Library/LaunchDaemons/x.plist'\n"), [('startup-file', 'LaunchDaemons')])

    def test_detects_systemd(self):
        self.assertEqual(kinds("PATH = '~/.config/systemd/user/x.service'\n"), [('startup-file', '/systemd/')])

    def test_detects_init_d(self):
        self.assertEqual(kinds("PATH = 'init.d/x'\n"), [('startup-file', 'init.d')])

    def test_detects_autostart(self):
        self.assertEqual(kinds("PATH = '~/.config/autostart/x.desktop'\n"), [('startup-file', 'autostart')])

    def test_detects_bashrc(self):
        self.assertEqual(kinds("PATH = '~/.bashrc'\n"), [('startup-file', '/.bashrc')])

    def test_detects_bash_profile(self):
        self.assertEqual(kinds("PATH = '~/.bash_profile'\n"), [('startup-file', '/.bash_profile')])

    def test_detects_zshrc(self):
        self.assertEqual(kinds("PATH = '~/.zshrc'\n"), [('startup-file', '/.zshrc')])

    def test_detects_zprofile(self):
        self.assertEqual(kinds("PATH = '~/.zprofile'\n"), [('startup-file', '/.zprofile')])

    def test_detects_profile(self):
        self.assertEqual(kinds("PATH = '.profile'\n"), [('startup-file', '.profile')])


class Negatives(unittest.TestCase):
    def test_chmod_is_not_a_finding(self):
        self.assertEqual(kinds('import os\nos.chmod("x", 0o600)\n'), [])

    def test_chown_through_an_alias(self):
        self.assertEqual(kinds('from os import lchown as c\nc("x", 0, 0)\n'), [('privilege', 'os.lchown')])

    def test_chown_through_a_dotted_import(self):
        self.assertEqual(kinds('import os.path\nos.chown("x", 0, 0)\n'), [('privilege', 'os.chown')])

    def test_a_nested_attribute_resolves_in_order(self):
        self.assertEqual(scan.dotted(scan.ast.parse('a.b.c').body[0].value, {'a': 'a'}), 'a.b.c')

    def test_two_findings_on_one_line_sort_by_kind(self):
        self.assertEqual(kinds("CMD = ['sudo', 'cp', 'x', '/etc/hosts']\n"),
                         [('privilege', 'sudo'), ('startup-file', '/etc/')])

    def test_service_word_alone_in_prose_is_not_a_command(self):
        self.assertEqual(kinds("TEXT = 'the host service stays untouched'\n"), [])

    def test_a_docstring_is_not_a_finding(self):
        self.assertEqual(kinds('"""Never touches /etc/ or ~/.bashrc and never runs sudo."""\n'), [])

    def test_a_relative_etc_folder_is_not_a_finding(self):
        self.assertEqual(kinds("PATH = 'docs/etc/notes.md'\n"), [])

    def test_pip_list_is_not_an_install(self):
        self.assertEqual(kinds("CMD = ['pip', 'list']\n"), [])

    def test_npm_install_without_a_package(self):
        self.assertEqual(kinds("CMD = 'npm install'\n"), [('install', 'npm install')])

    def test_module_form_needs_a_python_head(self):
        self.assertEqual(kinds("CMD = ['env', '-m', 'pip', 'install', 'x']\n"), [])

    def test_a_bare_installer_name_is_not_an_install(self):
        self.assertEqual(kinds("CMD = ['brew']\n"), [])


class ConfiguredCommands(unittest.TestCase):
    def test_a_variable_argv_is_outside_the_scan(self):
        self.assertEqual(kinds('import subprocess\ndef run(argv):\n    return subprocess.run(argv)\n'), [])


class CommandLine(unittest.TestCase):
    def run_main(self, argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = scan.main(argv)
        return code, out.getvalue().splitlines()

    def test_exit_0_and_summary_on_a_clean_tree(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, 'ok.py').write_text('print(1)\n', encoding='utf-8')
            self.assertEqual(self.run_main(['--root', tmp]), (0, ['scanned 1 scripts, findings 0']))

    def test_exit_1_and_one_line_per_finding(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, 'sub').mkdir()
            Path(tmp, 'sub', 'bad.py').write_text("CMD = ['sudo', 'x']\n", encoding='utf-8')
            self.assertEqual(self.run_main(['--root', tmp]),
                             (1, ['finding: sub/bad.py:1: privilege: sudo', 'scanned 1 scripts, findings 1']))

    def test_pycache_is_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, '__pycache__').mkdir()
            Path(tmp, '__pycache__', 'x.py').write_text("CMD = ['sudo', 'x']\n", encoding='utf-8')
            self.assertEqual(self.run_main(['--root', tmp]), (0, ['scanned 0 scripts, findings 0']))

    def test_exit_2_without_a_root(self):
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as raised:
                scan.main([])
        self.assertEqual(raised.exception.code, 2)

    def test_exit_2_on_a_missing_root(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as raised:
                scan.main(['--root', str(Path(tmp, 'absent'))])
        self.assertEqual(raised.exception.code, 2)


if __name__ == '__main__':
    unittest.main()
