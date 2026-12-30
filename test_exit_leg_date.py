"""Every exit leg records its own ET date, and truth_check uses it (#254).

Run:  python test_exit_leg_date.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_legdate_")

import contextlib
import io
import sys
import unittest
from datetime import date, datetime
from zoneinfo import ZoneInfo

import pandas as pd

import config
import positions
import truth_check

ET = ZoneInfo("America/New_York")
BRACKET = {"target_pct": 1000.0, "stop_pct": -1000.0}


def weekly(day="2026-12-21", expiry="2026-12-24"):
    return positions.Position(
        id="w", date=day, time_et="10:00:00", ticker="QQQ", direction="call",
        right="C", strike=500.0, expiry=expiry, entry_mid=1.00,
        entry_source="quote", paper=False)


def day_bars(day, price):
    idx = pd.date_range(f"{day} 09:30", f"{day} 16:00", freq="1min", tz=ET)
    return pd.DataFrame({"close": [price] * len(idx)}, index=idx)


class StepStampsTheDay(unittest.TestCase):
    def test_half_and_give_back_on_later_days(self):
        p = weekly()
        up = 1.0 + config.TP_HALF_PCT / 100 + 0.05
        positions.step(p, datetime(2026, 12, 22, 11, 0, tzinfo=ET), up, "quote",
                       None, False, BRACKET)
        self.assertEqual(p.half_exit["date"], "2026-12-22")
        drop = 1.0 + (config.TP_HALF_PCT + 5 - config.RUNNER_GIVEBACK_PCT - 1) / 100
        positions.step(p, datetime(2026, 12, 23, 12, 0, tzinfo=ET), drop, "quote",
                       None, False, BRACKET)
        self.assertEqual(p.final_exit["reason"], "runner give-back")
        self.assertEqual(p.final_exit["date"], "2026-12-23")

    def test_stop_and_expiry_close(self):
        p = weekly()
        positions.step(p, datetime(2026, 12, 22, 10, 30, tzinfo=ET), 0.01,
                       "quote", None, False, BRACKET)
        self.assertEqual(p.final_exit["reason"], "stop")
        self.assertEqual(p.final_exit["date"], "2026-12-22")
        q = weekly()
        positions.step(q, datetime(2026, 12, 24, 13, 0, 30, tzinfo=ET), 1.05,
                       "quote", None, False, BRACKET)
        self.assertEqual(q.final_exit["reason"], "expiry close")
        self.assertEqual(q.final_exit["date"], "2026-12-24")

    def test_offline_settle_is_dated_on_the_expiry(self):
        book = positions.PositionBook.__new__(positions.PositionBook)
        book.positions = []
        book.save = lambda *a, **k: None
        p = weekly()
        p.last_mark, p.last_mark_pct = 1.1, 10.0
        book._force_expire(p, save=False)
        self.assertEqual(p.final_exit["date"], "2026-12-24")


class TruthCheckUsesTheDate(unittest.TestCase):
    def run_check(self, p, prices):
        calls = []

        def fetch(sym, day):
            calls.append(str(day))
            return day_bars(day, prices[str(day)]) if str(day) in prices else None

        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            truth_check.check_position(p, fetch=fetch)
        return out.getvalue(), calls

    def test_dated_give_back_is_priced_on_its_day(self):
        p = weekly()
        p.half_exit = {"date": "2026-12-22", "time": "11:00:00", "pct": 30.0,
                       "mark": 1.30}
        p.final_exit = {"date": "2026-12-23", "time": "12:00:00", "pct": 10.0,
                        "mark": 1.10, "reason": "runner give-back"}
        p.final_pnl_pct, p.state = 20.0, "closed"
        out, calls = self.run_check(p, {"2026-12-21": 1.00, "2026-12-22": 1.30,
                                        "2026-12-23": 1.10})
        self.assertEqual(calls, ["2026-12-21", "2026-12-22", "2026-12-23"])
        self.assertIn("sell-half 11:00 on 2026-12-22", out)
        self.assertIn("runner give-back 12:00 on 2026-12-23", out)
        self.assertNotIn("not recorded", out)
        self.assertIn("real-world move entry->final exit: +10%", out)

    def test_undated_legacy_leg_is_still_skipped(self):
        p = weekly()
        p.final_exit = {"time": "12:00:00", "pct": 10.0, "mark": 1.10,
                        "reason": "runner give-back"}
        p.final_pnl_pct, p.state = 10.0, "closed"
        out, calls = self.run_check(p, {"2026-12-21": 1.00})
        self.assertEqual(calls, ["2026-12-21"])
        self.assertIn("exit day not recorded, not compared", out)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
