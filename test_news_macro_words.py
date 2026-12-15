"""Market-wide breaking news must catch war and Fed headlines.

Since 2026-08-22 the MACRO_HOT pattern in news.py held two literal backspace
bytes (0x08) on each side of "war" and "fed" where a word boundary (\\b) was
meant. A raw string keeps the byte, so the regex looked for a backspace
character inside a headline, which never happens. "Fed holds rates steady"
and "US declares war" were silently not breaking news; a Fed or war story
only fired if it also carried another listed word ("rate hike", "missile").

The word boundaries still matter: "Warning", "FedEx" and "software" must not
match. The second check keeps any control byte out of the source tree so an
editor slip like this cannot hide again. Both content checks fail before the
fix.
"""

import os as _bot_test_os  # NO TEST MAY EVER TEXT A REAL PERSON:
_bot_test_os.environ["BOT_TEST_MODE"] = "1"  # telegram.test_mode()

import re
import unittest
from pathlib import Path

import news

ROOT = Path(__file__).resolve().parent
CONTROL = re.compile(rb"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


class MacroWords(unittest.TestCase):

    def test_war_headlines_match(self):
        for h in ("US declares war on neighbor", "Trade war escalates"):
            self.assertTrue(news.MACRO_HOT.search(h), h)

    def test_fed_headlines_match(self):
        for h in ("Fed holds rates steady", "Powell: the Fed will wait"):
            self.assertTrue(news.MACRO_HOT.search(h), h)

    def test_word_boundaries_still_hold(self):
        for h in ("Warning: FedEx earnings miss", "Software stocks rally",
                  "Federal Realty reports"):
            self.assertFalse(news.MACRO_HOT.search(h), h)

    def test_no_control_bytes_in_source(self):
        bad = [str(p.relative_to(ROOT)) for p in sorted(ROOT.rglob("*.py"))
               if "data" not in p.relative_to(ROOT).parts
               and CONTROL.search(p.read_bytes())]
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
