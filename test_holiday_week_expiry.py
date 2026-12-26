"""Holiday-Friday weeks: the live expiry is the listed day at its own close (#216).

Run:  python test_holiday_week_expiry.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_holexp_")

import sys
import unittest
from datetime import date, datetime
from unittest import mock
from zoneinfo import ZoneInfo

import quotes
import scanner

ET = ZoneInfo("America/New_York")


def at(y, m, d, hh=10, mm=0):
    return datetime(y, m, d, hh, mm, tzinfo=ET)


class HolidayWeekExpiry(unittest.TestCase):
    def setUp(self):
        # no network: Yahoo's expiration list is unavailable, the worst case
        p = mock.patch.object(quotes, "_expirations", return_value=())
        p.start()
        self.addCleanup(p.stop)

    def test_christmas_week_weekly_is_thursday_half_day(self):
        e = scanner.listed_expiry("QQQ", at(2026, 12, 21))
        self.assertEqual(e.date(), date(2026, 12, 24))
        self.assertEqual((e.hour, e.minute), (13, 0))

    def test_july_3_2025_half_day(self):
        e = scanner.listed_expiry("QQQ", at(2025, 6, 30))
        self.assertEqual(e.date(), date(2025, 7, 3))
        self.assertEqual((e.hour, e.minute), (13, 0))

    def test_good_friday_full_day_thursday(self):
        e = scanner.listed_expiry("QQQ", at(2026, 3, 30))
        self.assertEqual(e.date(), date(2026, 4, 2))
        self.assertEqual((e.hour, e.minute), (16, 0))

    def test_ordinary_week_unchanged(self):
        now = at(2026, 12, 14)
        self.assertEqual(scanner.listed_expiry("QQQ", now),
                         scanner.expiry_for("QQQ", now))

    def test_0dte_unchanged(self):
        now = at(2026, 12, 23)
        self.assertEqual(scanner.listed_expiry("SPY", now),
                         scanner.expiry_for("SPY", now))

    def test_snap_time_follows_listed_day(self):
        # Yahoo lists Thursday: the clock must be Thursday's close, not 16:00
        with mock.patch.object(quotes, "_expirations",
                               return_value=("2026-12-24", "2026-12-31")):
            e = scanner.listed_expiry("QQQ", at(2026, 12, 22))
        self.assertEqual((e.date(), e.hour), (date(2026, 12, 24), 13))


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
