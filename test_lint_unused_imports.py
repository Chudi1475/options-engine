"""Modules the live bot loads may not carry unused imports.

Issue #46: event_journal, forward_ledger, intake, news, positions and
sniper_book imported json, timedelta or asdict and never used them. An import
that looks used hides what a module really depends on; in positions.py the
leftover asdict invited a return to the deep copy the speed fix removed.

Fails before the change: those six modules each report an unused import.
A line carrying an explicit "# noqa" (a deliberate presence check, such as
forward_ledger's pandas probe) is respected.
"""

import io
import os
import unittest

try:
    import pyflakes.api as flakes_api
    import pyflakes.reporter as flakes_reporter
except ImportError:                                              # pragma: no cover
    flakes_api = flakes_reporter = None

HERE = os.path.dirname(os.path.abspath(__file__))
LIVE_MODULES = ("scanner.py", "positions.py", "event_journal.py",
                "forward_ledger.py", "intake.py", "news.py", "sniper_book.py")


def unused_imports(src, name="<fixture>"):
    """pyflakes UnusedImport messages, minus lines marked # noqa."""
    lines = src.splitlines()
    hits = []

    class Collect(flakes_reporter.Reporter):
        def flake(self, msg):
            if type(msg).__name__ != "UnusedImport":
                return
            line = lines[msg.lineno - 1] if 0 < msg.lineno <= len(lines) else ""
            if "noqa" not in line:
                hits.append(str(msg))

    flakes_api.check(src, name, Collect(io.StringIO(), io.StringIO()))
    return hits


class LiveModulesHaveNoUnusedImports(unittest.TestCase):

    def setUp(self):
        self.assertIsNotNone(flakes_api,
                             "pyflakes missing: pip install -r requirements-dev.txt")

    def test_it_catches_an_unused_import(self):
        hits = unused_imports("import json\nx = 1\n")
        self.assertEqual(len(hits), 1)
        self.assertIn("json", hits[0])

    def test_it_respects_an_explicit_noqa(self):
        self.assertEqual(
            unused_imports("import pandas as pd  # noqa: F401\n"), [])

    def test_live_modules_are_clean(self):
        hits = []
        for name in LIVE_MODULES:
            with open(os.path.join(HERE, name), encoding="utf-8-sig") as fh:
                hits += unused_imports(fh.read(), name)
        self.assertEqual(hits, [], "unused imports on the live path:\n"
                         + "\n".join(hits))


if __name__ == "__main__":
    unittest.main(verbosity=1)
