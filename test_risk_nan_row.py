"""A NaN row from Yahoo is not a reading (#329).

Yahoo can publish today's daily row before it has a print, with NaN in every
column. market_stress_check took Close.iloc[-1] and Open.iloc[-1] as they
came, so NaN slipped past every threshold: the card read "VIX nan, overnight
gap +nan%. All clear." and gap_read came back True, which stopped the gap
recheck for the day.

    python test_risk_nan_row.py
"""
import os
import tempfile

os.environ["BOT_TEST_MODE"] = "1"
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_rg_nan_")
os.environ.pop("ANTHROPIC_API_KEY", None)

import sys  # noqa: E402
import unittest  # noqa: E402
from datetime import date, datetime  # noqa: E402
from unittest.mock import patch  # noqa: E402

import pandas as pd  # noqa: E402

import risk_gate  # noqa: E402

TODAY = date(2026, 12, 22)
NAN = float("nan")
IDX = pd.to_datetime(["2026-12-21", "2026-12-22"])


class FixedNow(datetime):
    """9:31 ET on TODAY, so risk_mode reads TODAY's bar as today's."""
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 22, 9, 31, tzinfo=risk_gate.ET)


def fetcher(vix_closes, spx_open_today):
    def fetch(symbol, period="5y"):
        if symbol == "^VIX":
            return pd.DataFrame({"Close": vix_closes}, index=IDX)
        return pd.DataFrame({"Open": [5000.0, spx_open_today],
                             "Close": [5000.0, NAN]}, index=IDX)
    return fetch


class NanRow(unittest.TestCase):
    def stress(self, vix_closes, spx_open_today):
        with patch.object(risk_gate, "fetch_daily",
                          fetcher(vix_closes, spx_open_today)):
            return risk_gate.market_stress_check(True, today=TODAY)

    def test_nan_vix_row_reads_the_last_close(self):
        mode, reasons, vix, _gap = self.stress([37.0, NAN], 5000.0)
        self.assertEqual(vix, 37.0)
        self.assertEqual(mode, "red")
        self.assertIn("VIX is 37 (panic level)", reasons)

    def test_all_nan_vix_is_a_failed_read(self):
        mode, reasons, vix, _gap = self.stress([NAN, NAN], 5000.0)
        self.assertIsNone(vix)
        self.assertIn("couldn't read VIX (the market's fear gauge)", reasons)

    def test_nan_open_is_not_a_gap(self):
        mode, reasons, _vix, gap = self.stress([14.0, 14.0], NAN)
        self.assertIsNone(gap)
        self.assertTrue(any("not available yet" in r for r in reasons), reasons)

    def test_real_gap_still_reads(self):
        mode, reasons, _vix, gap = self.stress([14.0, 14.0], 5100.0)
        self.assertAlmostEqual(gap, 2.0)
        self.assertEqual(mode, "yellow")

    def test_card_never_says_nan_and_gap_is_retried(self):
        detail = {}
        with patch.object(risk_gate, "fetch_daily", fetcher([14.0, NAN], NAN)), \
                patch.object(risk_gate, "calendar_check",
                             lambda d: ("green", [])), \
                patch.object(risk_gate, "_calendar_loaded", lambda d: True), \
                patch.object(risk_gate, "load_event_days", lambda: {}), \
                patch.object(risk_gate, "datetime", FixedNow):
            mode, reason = risk_gate.risk_mode(include_gap=True, detail=detail)
        self.assertNotIn("nan", reason.lower())
        self.assertNotIn("All clear", reason)
        self.assertFalse(detail["gap_read"])


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
