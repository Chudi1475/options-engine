"""Weekly scoreboard names the next real session, not a closed Monday (#230).

Run:  python test_weekly_next_session.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_weeklynext_")

import sys
import unittest
from datetime import date

import positions
import scoreboard


def last_line(today):
    book = positions.PositionBook()
    return scoreboard.weekly_report(book, None, None, today).splitlines()[-1]


class WeeklyNextSession(unittest.TestCase):
    def test_ordinary_friday_says_monday(self):
        self.assertTrue(last_line(date(2026, 12, 18)).startswith(
            "Same plan Monday:"))

    def test_friday_before_mlk_day_says_tuesday(self):
        self.assertTrue(last_line(date(2027, 1, 15)).startswith(
            "Same plan Tuesday:"))

    def test_friday_before_labor_day_says_tuesday(self):
        self.assertTrue(last_line(date(2027, 9, 3)).startswith(
            "Same plan Tuesday:"))

    def test_weekend_catch_up_before_a_holiday(self):
        self.assertTrue(last_line(date(2027, 1, 17)).startswith(
            "Same plan Tuesday:"))


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
