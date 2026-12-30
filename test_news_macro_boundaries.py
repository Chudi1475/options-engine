"""MACRO_HOT must match war and Fed as whole words (#156). The source once
held literal backspace bytes where \\b was meant, so neither ever matched.

Run:  python test_news_macro_boundaries.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_macro_")

import sys
import unittest
from pathlib import Path

import news


class MacroBoundaries(unittest.TestCase):
    def test_war_and_fed_match(self):
        for t in ("Russia declares war on neighbor",
                  "Fed holds rates steady, signals two cuts",
                  "Markets brace as the Fed meets"):
            self.assertTrue(news.MACRO_HOT.search(t), t)

    def test_boundaries_hold(self):
        for t in ("Microsoft software sales beat", "FedEx raises outlook",
                  "Warner Bros shares jump", "Stocks move forward"):
            self.assertIsNone(news.MACRO_HOT.search(t), t)

    def test_no_control_bytes_in_patterns(self):
        for pat in (news.MACRO_HOT.pattern, news.HOT_WORDS.pattern):
            self.assertFalse(any(ord(c) < 32 for c in pat), repr(pat[:40]))
        src = Path(news.__file__).read_bytes()
        self.assertNotIn(b"\x08", src)

    def test_no_backspace_bytes_in_any_module(self):
        """The same slip anywhere else would be just as silent."""
        root = Path(news.__file__).resolve().parent
        bad = [p.name for p in root.glob("*.py") if b"\x08" in p.read_bytes()]
        self.assertEqual(bad, [])


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
