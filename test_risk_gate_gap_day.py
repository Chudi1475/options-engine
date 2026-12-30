"""The risk gate reads the overnight gap only from today's bar (#55).

Run:  python test_risk_gate_gap_day.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_rg_gap_")

import sys
import unittest
from datetime import date

import pandas as pd

import risk_gate

TODAY = date(2026, 12, 22)


def frames(spx_last_day, spx_open, prev_close=100.0, spx=True):
    vix = pd.DataFrame({"Close": [14.0, 14.0]},
                       index=pd.to_datetime(["2026-12-21", "2026-12-22"]))

    def fetch(symbol, period="5y"):
        if symbol == "^VIX":
            return vix
        if not spx:
            return pd.DataFrame()
        return pd.DataFrame({"Open": [99.0, spx_open],
                             "Close": [prev_close, 101.0]},
                            index=pd.to_datetime(["2026-12-18", spx_last_day]))
    return fetch


class GapDay(unittest.TestCase):
    def setUp(self):
        self.real = risk_gate.fetch_daily

    def tearDown(self):
        risk_gate.fetch_daily = self.real

    def run_check(self, fetch):
        risk_gate.fetch_daily = fetch
        mode, reasons, _vix, gap = risk_gate.market_stress_check(True, today=TODAY)
        return mode, reasons, gap

    def test_todays_big_gap_turns_yellow(self):
        mode, reasons, gap = self.run_check(frames("2026-12-22", 103.0))
        self.assertEqual(mode, "yellow")
        self.assertAlmostEqual(gap, 3.0)
        self.assertIn("big overnight gap (+3.0%)", reasons)

    def test_yesterdays_bar_is_not_todays_gap(self):
        mode, reasons, gap = self.run_check(frames("2026-12-21", 103.0))
        self.assertEqual(mode, "green")
        self.assertIsNone(gap)
        self.assertTrue(any("not available yet" in r for r in reasons))
        self.assertFalse(any("big overnight gap" in r for r in reasons))

    def test_failed_read_is_said(self):
        mode, reasons, gap = self.run_check(frames("2026-12-22", 103.0, spx=False))
        self.assertIsNone(gap)
        self.assertIn("couldn't read the overnight gap", reasons)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
