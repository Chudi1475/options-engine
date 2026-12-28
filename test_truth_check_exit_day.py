"""truth_check compares a leg only against the day it happened on (#248).

Run:  python test_truth_check_exit_day.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_truth_")

import contextlib
import io
import sys
import unittest

import pandas as pd

import positions
import truth_check

ET = "America/New_York"


def day_bars(day, price):
    idx = pd.date_range(f"{day} 09:30", f"{day} 16:00", freq="1min", tz=ET)
    return pd.DataFrame({"close": [price] * len(idx)}, index=idx)


def run(p, prices):
    calls = []

    def fetch(sym, day):
        calls.append(str(day))
        return day_bars(day, prices[str(day)]) if str(day) in prices else None

    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        ok = truth_check.check_position(p, fetch=fetch)
    return ok, out.getvalue(), calls


def pos(expiry, final_reason, half=True):
    p = positions.Position(
        id="t", date="2026-12-21", time_et="10:00:00", ticker="QQQ",
        direction="call", right="C", strike=500.0, expiry=expiry,
        entry_mid=1.00, entry_source="quote", paper=False)
    if half:
        p.half_exit = {"time": "11:00:00", "pct": 30.0, "mark": 1.30}
    p.final_exit = {"time": "16:00:00" if final_reason == "expiry close"
                    else "12:00:00", "pct": 10.0, "mark": 1.10,
                    "reason": final_reason}
    p.final_pnl_pct = 20.0
    p.state = "closed"
    return p


class ExitDay(unittest.TestCase):
    def test_multi_day_give_back_is_not_priced_on_entry_day(self):
        ok, out, calls = run(pos("2026-12-24", "runner give-back"),
                             {"2026-12-21": 1.00})
        self.assertTrue(ok)
        self.assertEqual(calls, ["2026-12-21"])
        self.assertIn("sell-half 11:00: exit day not recorded, not compared",
                      out)
        self.assertIn("runner give-back 12:00: exit day not recorded", out)
        self.assertNotIn("real-world move", out)
        self.assertEqual(out.count("we were"), 1)       # the entry only

    def test_multi_day_expiry_close_uses_the_expiry_day(self):
        ok, out, calls = run(pos("2026-12-24", "expiry close", half=False),
                             {"2026-12-21": 1.00, "2026-12-24": 1.10})
        self.assertEqual(calls, ["2026-12-21", "2026-12-24"])
        self.assertIn("expiry close 16:00 on 2026-12-24", out)
        self.assertIn("real-world move entry->final exit: +10%", out)

    def test_same_day_trade_checks_every_leg(self):
        p = pos("2026-12-21", "runner give-back")
        ok, out, calls = run(p, {"2026-12-21": 1.00})
        self.assertEqual(calls, ["2026-12-21"])
        self.assertNotIn("not recorded", out)
        self.assertEqual(out.count("we were"), 3)       # entry, half, final
        self.assertIn("real-world move", out)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
