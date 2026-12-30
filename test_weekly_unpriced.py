"""Weekly scoreboard counts alerts that settled without a price (#234).

Run:  python test_weekly_unpriced.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_weeklyunp_")

import sys
import unittest
from datetime import date

import positions
import scoreboard

FRI = date(2026, 12, 18)


def pos(pid, day, pnl):
    p = positions.Position(
        id=pid, date=day, time_et="10:00:00", ticker="SPY",
        direction="call", right="C", strike=640.0, expiry=day,
        entry_mid=1.0, entry_source="quote", paper=False)
    p.state = "closed"
    p.final_pnl_pct = pnl
    p.final_exit = {"time": "15:00:00", "pct": pnl, "reason": "stop"}
    return p


def report(rows):
    book = positions.PositionBook()
    book.positions = rows
    return scoreboard.weekly_report(book, None, None, FRI)


class WeeklyUnpriced(unittest.TestCase):
    def test_only_unpriced_is_not_nothing_passed(self):
        text = report([pos("u", "2026-12-16", None)])
        self.assertNotIn("Nothing passed the filter", text)
        self.assertIn("Signals this week: 1, none with a graded result", text)

    def test_mixed_week_names_the_unpriced(self):
        text = report([pos("a", "2026-12-15", 30.0),
                       pos("b", "2026-12-16", -50.0),
                       pos("u", "2026-12-17", None)])
        self.assertIn("Signals this week: 2 (1 wins, 1 losses)", text)
        self.assertIn("1 more closed without a price ever being seen and "
                      "is left out of these numbers.", text)

    def test_last_week_unpriced_is_not_counted(self):
        text = report([pos("u", "2026-12-09", None)])
        self.assertIn("Signals this week: 0. Nothing passed the filter", text)

    def test_quiet_week_unchanged(self):
        self.assertIn("Signals this week: 0. Nothing passed the filter",
                      report([]))


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
