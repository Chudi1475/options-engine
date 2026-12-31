"""After the bell an open sniper settles flat; after-hours prints never grade it.

The feed carries pre/post market prints. After the close (13:00 ET on a half
day) the worker kept stepping open rows on those prints and post-market bars
and could close them as a target or a stop. The module's rule is that anything
open at the settle closes flat at the last in-session price.

Run:  python test_sniper_after_close.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_sniper_after_close_")

import sys
import unittest
from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd

import config
import market_tools
import sniper_book

ET = ZoneInfo("America/New_York")
FULL, HALF = (2026, 12, 30), (2026, 11, 27)   # 16:00 close, 13:00 close


def bar(day, hh, mm, o, h, l, c):
    return [datetime(*day, hh, mm, tzinfo=ET).isoformat(), o, h, l, c]


class AfterClose(unittest.TestCase):
    def setUp(self):
        sniper_book.LEDGER = config.DATA_DIR / f"sniper_{self._testMethodName}.json"
        sniper_book._standing_by = lambda: False

    def _open(self, day, hh, mm):
        sniper_book.open_trade("SPY", "SPY", "BUY", 100.0, 99.0, 100.4,
                               "%04d-%02d-%02d" % day, f"{hh:02d}:{mm:02d}:00",
                               entry_ts=datetime(*day, hh, mm, tzinfo=ET))

    def test_after_hours_poll_through_target_settles_flat(self):
        for day, last, probe in ((FULL, (15, 55), (16, 3)),
                                 (HALF, (12, 55), (13, 3))):
            with self.subTest(day=day):
                sniper_book.LEDGER = config.DATA_DIR / f"poll_{day[1]}.json"
                self._open(day, last[0] - 1, 10)
                row = sniper_book.step(
                    "SPY", 100.5, datetime(*day, *probe, tzinfo=ET),
                    bars=[bar(day, *last, 100.0, 100.2, 99.9, 100.1)])
                self.assertIsNotNone(row)
                self.assertEqual((row["exit_reason"], row["exit_price"], row["r"]),
                                 ("session end", 100.1, 0.1))

    def test_after_hours_poll_through_stop_settles_flat(self):
        self._open(FULL, 15, 10)
        sniper_book.step("SPY", 100.2, datetime(*FULL, 15, 50, tzinfo=ET))
        row = sniper_book.step("SPY", 98.5, datetime(*FULL, 16, 5, tzinfo=ET))
        self.assertEqual((row["exit_reason"], row["exit_price"]),
                         ("session end", 100.2))

    def test_half_day_post_market_bar_is_not_walked(self):
        self._open(HALF, 12, 40)
        row = sniper_book.step("SPY", 100.5, datetime(*HALF, 13, 10, tzinfo=ET),
                               bars=[bar(HALF, 12, 40, 100, 100.2, 99.8, 100.1),
                                     bar(HALF, 12, 55, 100.1, 100.2, 99.9, 100.1),
                                     bar(HALF, 13, 0, 100.1, 100.6, 100.0, 100.5)])
        self.assertEqual((row["exit_reason"], row["exit_price"], row["exit_via"]),
                         ("session end", 100.1, "poll"))

    def test_last_session_bar_is_still_graded_after_the_bell(self):
        # the 15:55 bar completes at 16:00 and is walked on the first pass after
        self._open(FULL, 15, 40)
        row = sniper_book.step("SPY", 100.0, datetime(*FULL, 16, 1, tzinfo=ET),
                               bars=[bar(FULL, 15, 55, 100.1, 100.5, 100.0, 100.3)])
        self.assertEqual((row["exit_reason"], row["exit_via"]), ("target", "bar"))

    def test_in_session_poll_still_grades(self):
        self._open(FULL, 15, 40)
        row = sniper_book.step("SPY", 98.9, datetime(*FULL, 15, 59, 30, tzinfo=ET))
        self.assertEqual(row["exit_reason"], "stop")

    def test_sniper_bars_stop_at_the_half_day_close(self):
        idx = pd.date_range("2026-11-27 12:30", "2026-11-27 13:30",
                            freq="5min", tz=ET)
        df = pd.DataFrame({"Open": 1.0, "High": 1.0, "Low": 1.0, "Close": 1.0},
                          index=idx)
        out = market_tools._sniper_bars(df, "SPY",
                                        datetime(2026, 11, 27, 13, 40, tzinfo=ET))
        self.assertEqual(out.index[-1].strftime("%H:%M"), "12:55")
        idx = pd.date_range("2026-12-30 15:30", "2026-12-30 16:30",
                            freq="5min", tz=ET)
        df = pd.DataFrame({"Open": 1.0, "High": 1.0, "Low": 1.0, "Close": 1.0},
                          index=idx)
        out = market_tools._sniper_bars(df, "SPY",
                                        datetime(2026, 12, 30, 16, 40, tzinfo=ET))
        self.assertEqual(out.index[-1].strftime("%H:%M"), "15:55")


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
