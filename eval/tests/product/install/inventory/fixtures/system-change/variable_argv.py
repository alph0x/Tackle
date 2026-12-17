"""A configured command: the argv comes from the caller, so the scan names nothing here."""
import subprocess


def run(argv):
    return subprocess.run(argv, check=False)
