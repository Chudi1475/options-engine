"""A weekly closed at its expiry bell is not called a 0DTE (#258).

Run:  python test_recap_weekly_expiry.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_weekly_exp_")

import sys
import unittest

import positions
import recap


def expired(day, expiry):
    p = positions.Position(
        id="x", date=day, time_et="10:00:00", ticker="TSLA", direction="put",
        right="P", strike=400.0, expiry=expiry, entry_mid=2.00,
        entry_source="quote", paper=False)
    p.final_exit = {"date": expiry, "time": "16:00:00", "pct": 15.0,
                    "mark": 2.30, "reason": "expiry close"}
    p.final_pnl_pct, p.state = 15.0, "closed"
    return p


class WeeklyExpiryWording(unittest.TestCase):
    def test_weekly_is_not_called_0dte(self):
        _, story = recap.position_story(expired("2026-12-21", "2026-12-24"))
        self.assertNotIn("0DTE", story)
        self.assertIn("still open at the closing bell on its expiry day", story)
        self.assertIn("+15%", story)

    def test_same_day_keeps_the_0dte_sentence(self):
        _, story = recap.position_story(expired("2026-12-23", "2026-12-23"))
        self.assertIn("same-day (0DTE) options don't get a tomorrow", story)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
