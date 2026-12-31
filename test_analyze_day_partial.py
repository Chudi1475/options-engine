"""analyze_day must not grade today's unfinished session.

With no date, it used to replay today's bars while the morning window was
still open and report "the bot would have stayed silent". Now a no-date ask
during the session falls back to the last finished session, and an explicit
ask for today says the session is still running.

Run:  python test_analyze_day_partial.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import sys
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp()

import unittest
from datetime import datetime as _dt
from zoneinfo import ZoneInfo

import pandas as pd

import market_tools as mt

ET = ZoneInfo("America/New_York")


def _bars(days):
    frames = []
    for d in days:
        idx = pd.date_range(f"{d} 09:30", f"{d} 09:45", freq="5min", tz=ET)
        frames.append(pd.DataFrame({"Open": 600.0, "High": 600.2, "Low": 599.8,
                                    "Close": 600.0, "Volume": 1},
                                   index=idx.tz_convert("UTC")))
    return pd.concat(frames)


class PartialDayTests(unittest.TestCase):
    def setUp(self):
        self._saved = (mt.datetime, mt.yf.download, mt.PositionBook)
        mt.PositionBook = lambda: type("B", (), {"positions": []})()
        self.bar_days = ["2026-12-29", "2026-12-30"]

        def fake_download(sym, **kw):
            if kw.get("interval") == "1d":
                d = pd.date_range("2026-11-01", periods=40, freq="B", tz=ET)
                return pd.DataFrame({"Open": 600., "High": 601., "Low": 599.,
                                     "Close": 600., "Volume": 1}, index=d)
            return _bars(self.bar_days)
        mt.yf.download = fake_download

    def tearDown(self):
        mt.datetime, mt.yf.download, mt.PositionBook = self._saved

    def _at(self, *args):
        now = _dt(*args, tzinfo=ET)

        class FakeDT(_dt):
            @classmethod
            def now(cls, tz=None):
                return now.astimezone(tz) if tz else now.replace(tzinfo=None)
        mt.datetime = FakeDT

    def test_no_date_mid_session_uses_last_finished_day(self):
        self._at(2026, 12, 30, 9, 50)
        out = mt.analyze_day("SPY", None)
        self.assertEqual(out.get("date"), "2026-12-29", out)

    def test_no_date_mid_session_only_today_in_data(self):
        self.bar_days = ["2026-12-30"]
        self._at(2026, 12, 30, 9, 50)
        day, err = mt._resolve_day(None)
        self.assertIsNone(err)
        self.assertEqual(str(day), "2026-12-29")

    def test_explicit_today_mid_session_says_still_running(self):
        self._at(2026, 12, 30, 9, 50)
        out = mt.analyze_day("SPY", "2026-12-30")
        self.assertIn("still running", out.get("note", ""), out)
        self.assertIn("4:00 PM ET", out["note"])
        self.assertNotIn("result", out)

    def test_after_close_today_is_used(self):
        self._at(2026, 12, 30, 16, 5)
        day, err = mt._resolve_day(None)
        self.assertEqual(str(day), "2026-12-30")

    def test_half_day_closes_at_one(self):
        self.bar_days = ["2026-12-23", "2026-12-24"]
        self._at(2026, 12, 24, 12, 0)
        out = mt.analyze_day("SPY", "2026-12-24")
        self.assertIn("1:00 PM ET", out.get("note", ""), out)
        self._at(2026, 12, 24, 13, 30)
        day, _ = mt._resolve_day(None)
        self.assertEqual(str(day), "2026-12-24")

    def test_holiday_today_is_not_still_running(self):
        self.bar_days = ["2026-12-24"]
        self._at(2026, 12, 25, 11, 0)
        out = mt.analyze_day("SPY", "2026-12-25")
        self.assertNotIn("still running", out.get("note", ""), out)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
