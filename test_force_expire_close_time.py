"""An offline expiry settle is stamped at that day's real close (#246).

Run:  python test_force_expire_close_time.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_forceexp_")

import sys
import unittest
from datetime import datetime
from zoneinfo import ZoneInfo

import positions

ET = ZoneInfo("America/New_York")


def settle(day, at_hh, marked=True):
    book = positions.PositionBook()
    book.positions = []
    p = positions.Position(
        id="f", date=day, time_et="10:00:00", ticker="SPY", direction="call",
        right="C", strike=640.0, expiry=day, entry_mid=1.0,
        entry_source="quote", paper=False)
    if marked:
        p.last_mark_pct, p.last_mark = 12.0, 1.12
    book.positions.append(p)
    y, m, d = (int(x) for x in day.split("-"))
    book.settle_overdue(p.expires_on(),
                        datetime(y, m, d, at_hh, 0, tzinfo=ET), save=False)
    return p


class ForceExpireTime(unittest.TestCase):
    def test_half_day_is_stamped_at_13(self):
        p = settle("2026-11-27", 14)          # day after Thanksgiving
        self.assertEqual(p.state, "closed")
        self.assertEqual(p.final_exit["time"], "13:00:00")
        self.assertEqual(p.old_rules["exit_time"], "13:00:00")
        self.assertEqual(p.final_pnl_pct, 12.0)

    def test_untracked_half_day_is_stamped_at_13(self):
        p = settle("2026-11-27", 14, marked=False)
        self.assertEqual(p.final_exit["time"], "13:00:00")
        self.assertIsNone(p.final_pnl_pct)

    def test_full_day_still_16(self):
        p = settle("2026-12-23", 17)
        self.assertEqual(p.final_exit["time"], "16:00:00")


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
