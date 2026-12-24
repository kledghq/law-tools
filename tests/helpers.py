"""Shared by the tests: sync/ on sys.path, the fixtures, temporary trees."""

import os
import sys
import tempfile

SCRIPTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sync")
FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")

if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)


def fixture(name):
    return os.path.join(FIXTURES, name)


def write_tree(top, files):
    """Writes {path under top: content}; returns top."""
    for rel, content in files.items():
        p = os.path.join(top, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as h:
            h.write(content)
    return top


class TempDir:
    """A temporary folder for a test: self.tmp, removed after it."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = self._tmp.name

    def tearDown(self):
        self._tmp.cleanup()
