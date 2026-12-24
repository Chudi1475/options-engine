"""The expiry warning must name the day's real close, not a fixed 3 PM CT (#181).

Run:  python test_expiry_card_close.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_expcard_")

import sys
import unittest
from types import SimpleNamespace

import cards
import positions


def pos(expiry):
    return SimpleNamespace(paper=False, expiry=expiry, ticker="SPY",
                           strike=600.0, direction="call", right="C")


class ExpiryCardClose(unittest.TestCase):
    def card(self, day):
        return cards.expiry_card(pos(day), {"pct": -8.0, "source": "live quote"})

    def test_regular_day(self):
        self.assertIn("expires TODAY at 3 PM CT", self.card("2026-12-23"))

    def test_half_days_say_noon(self):
        for day in ("2026-12-24", "2026-11-27"):
            with self.subTest(day=day):
                c = self.card(day)
                self.assertIn("expires TODAY at 12 PM CT", c)
                self.assertNotIn("3 PM CT", c)

    def test_card_agrees_with_warning_clock(self):
        from datetime import date
        d = date(2026, 12, 24)
        close = positions.close_t(d)
        self.assertEqual(close.hour - 1, 12)
        self.assertLess(positions.warn_t(d), close)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
