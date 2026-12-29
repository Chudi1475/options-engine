"""A stale sniper row is stamped at its own session's close (#252).

Run:  python test_sniper_stale_exit_time.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_sniper_stale_")

import sys
import unittest
from datetime import datetime
from zoneinfo import ZoneInfo

import config
import sniper_book

ET = ZoneInfo("America/New_York")


class StaleExitTime(unittest.TestCase):
    def setUp(self):
        sniper_book.LEDGER = config.DATA_DIR / f"sniper_{self._testMethodName}.json"
        sniper_book._standing_by = lambda: False

    def _leftover(self, day, opened, found):
        sniper_book.open_trade("SPY", "SPY", "BUY", 100.0, 99.0, 100.4, day,
                               f"{opened:%H:%M:%S}", entry_ts=opened)
        sniper_book.step("SPY", 100.2, opened)
        return sniper_book.step("SPY", 98.7, found)

    def test_full_day_leftover_closes_at_that_days_bell(self):
        row = self._leftover("2026-08-21", datetime(2026, 8, 21, 15, 55, 20, tzinfo=ET),
                             datetime(2026, 8, 24, 9, 50, 20, tzinfo=ET))
        self.assertEqual(row["exit_via"], "stale")
        self.assertEqual(row["exit_time"], "16:00:00")
        self.assertEqual(row["exit_price"], 100.2)       # unchanged

    def test_half_day_leftover_closes_at_13(self):
        row = self._leftover("2026-11-27", datetime(2026, 11, 27, 12, 55, tzinfo=ET),
                             datetime(2026, 11, 30, 9, 50, tzinfo=ET))
        self.assertEqual(row["exit_time"], "13:00:00")

    def test_helper_falls_back_on_a_bad_date(self):
        self.assertEqual(sniper_book._row_close_time("not a date"), "16:00:00")


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
