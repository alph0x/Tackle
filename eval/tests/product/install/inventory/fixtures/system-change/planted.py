"""Planted script for the system-change scan: every line below is one finding. Never run.

A docstring that names sudo, systemctl and ~/.bashrc is not a finding.
"""
import os
import shutil
import subprocess
import pip

subprocess.run(['sudo', 'true'])
subprocess.run(['/bin/systemctl', 'restart', 'x'])
subprocess.run('launchctl load x', shell=True)
subprocess.run(['pip', 'install', 'x'])
subprocess.run(('python3', '-m', 'pip', 'install', 'x'))
open(os.path.expanduser('~/.bashrc'), 'a')
open('/Library/LaunchAgents/x.plist', 'w')
os.setuid(0)
shutil.chown('x', 'root')
