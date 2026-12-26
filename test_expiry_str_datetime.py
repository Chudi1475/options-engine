"""/calls must say TODAY on a 0DTE expiry handed in as a datetime (#218).

Run:  python test_expiry_str_datetime.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_expstr_")

import sys
import unittest
from datetime import date, datetime

import cards
from backtest import expiry_for

MN = {"price": 640, "live_setup": {"direction": "call", "strike": 640,
                                   "win_rate": 60, "would_alert": True}}


class ExpiryStr(unittest.TestCase):
    def test_datetime_expiry_today(self):
        now = datetime(2026, 12, 23, 10, 0)
        self.assertEqual(cards.expiry_str(expiry_for("SPY", now), now.date()),
                         "TODAY 12/23")

    def test_date_expiry_unchanged(self):
        self.assertEqual(cards.expiry_str(date(2026, 12, 23), date(2026, 12, 23)),
                         "TODAY 12/23")
        self.assertEqual(cards.expiry_str(date(2026, 12, 24), date(2026, 12, 23)),
                         "Thu 12/24")

    def test_other_day_datetime(self):
        self.assertEqual(cards.expiry_str(datetime(2026, 12, 24, 13, 0),
                                          date(2026, 12, 23)), "Thu 12/24")

    def test_calls_line_says_today(self):
        import inspect
        from unittest import mock
        now = datetime(2026, 12, 23, 10, 0)
        exp = expiry_for("SPY", now)
        if "today" in inspect.signature(cards.option_line).parameters:
            # once #155 lands, the caller's ET date is passed in
            line = cards.option_line("SPY", MN, exp, today=now.date())
        else:
            with mock.patch.object(cards, "date") as d:
                d.today.return_value = date(2026, 12, 23)
                line = cards.option_line("SPY", MN, exp)
        self.assertIn("exp TODAY 12/23", line)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
