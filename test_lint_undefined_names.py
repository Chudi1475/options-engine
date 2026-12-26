"""No module may read a name it never defines.

From 2026-09-15 to 2026-11-13 data_feed.latest_price read `now` without
defining it. Every stock price read raised NameError, the exception was caught
and printed, and 49 SPY, QCOM and TSLA alerts went unpriced for two months
with no sell-half or stop text. pyflakes finds that class of bug without
running anything, so the gate now runs it over every module.

Fails before this change: there was no such check, and the fixture below
(the pre-fix shape of latest_price) is exactly what it flags.
"""

import glob
import io
import os
import unittest

try:
    import pyflakes.api as flakes_api
    import pyflakes.reporter as flakes_reporter
except ImportError:                                              # pragma: no cover
    flakes_api = flakes_reporter = None

HERE = os.path.dirname(os.path.abspath(__file__))
UNDEFINED = ("UndefinedName", "UndefinedLocal", "UndefinedExport")
# scanner.py is the live path. A local assigned there and never read is how a
# half-wired change looks (issue #42: bar_floor sat next to the candidate key
# it was never part of), so that one module is held to no unused locals too.
UNUSED_LOCAL_STRICT = ("scanner.py",)

PRE_FIX_LATEST_PRICE = (
    "from datetime import datetime\n"
    "def latest_price(self, yf_symbol):\n"
    "    is_weekend = now.weekday() >= 5\n"
    "    return is_weekend\n"
)


def check_source(src, name="<fixture>", kinds=UNDEFINED):
    """(messages of the given pyflakes kinds, files that would not parse)."""
    hits, broken = [], []

    class Collect(flakes_reporter.Reporter):
        def flake(self, msg):
            if type(msg).__name__ in kinds:
                hits.append(str(msg))

        def syntaxError(self, filename, *args):
            broken.append(filename)

        def unexpectedError(self, filename, msg):
            broken.append(f"{filename}: {msg}")

    flakes_api.check(src, name, Collect(io.StringIO(), io.StringIO()))
    return hits, broken


class NoUndefinedNames(unittest.TestCase):

    def setUp(self):
        # a skipped lint check is a check nobody runs, so a missing install
        # fails loudly here instead of skipping
        self.assertIsNotNone(flakes_api,
                             "pyflakes missing: pip install -r requirements-dev.txt")

    def test_it_catches_the_bug_that_cost_two_months(self):
        hits, _ = check_source(PRE_FIX_LATEST_PRICE)
        self.assertEqual(len(hits), 1)
        self.assertIn("undefined name 'now'", hits[0])

    def test_every_module_is_clean(self):
        files = sorted(glob.glob(os.path.join(HERE, "*.py")))
        self.assertGreater(len(files), 50)
        hits, broken = [], []
        for path in files:
            with open(path, encoding="utf-8-sig") as fh:
                h, b = check_source(fh.read(), os.path.basename(path))
            hits += h
            broken += b
        self.assertEqual(broken, [], "modules pyflakes could not parse")
        self.assertEqual(hits, [], "undefined names:\n" + "\n".join(hits))

    def test_it_catches_a_dead_local(self):
        src = "def f(now):\n    bar_floor = now\n    return 1\n"
        hits, _ = check_source(src, kinds=("UnusedVariable",))
        self.assertEqual(len(hits), 1)
        self.assertIn("bar_floor", hits[0])

    def test_live_path_has_no_unused_locals(self):
        hits = []
        for name in UNUSED_LOCAL_STRICT:
            with open(os.path.join(HERE, name), encoding="utf-8-sig") as fh:
                h, _ = check_source(fh.read(), name, kinds=("UnusedVariable",))
            hits += h
        self.assertEqual(hits, [], "unused locals on the live path:\n"
                         + "\n".join(hits))


if __name__ == "__main__":
    unittest.main(verbosity=1)
