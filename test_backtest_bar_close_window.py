"""The replay loops judge the entry window when a bar has CLOSED.

Bars are stamped at their start. The live scanner hands detect_setup() only
completed bars and the wall clock, so the 10:30 bar (closes 10:35) can never
alert inside the 9:45-10:30 window. The replays used to judge the window on
the bar's start stamp and took that bar. Run: python test_backtest_bar_close_window.py
"""
import os
import sys
import socket
import tempfile
os.environ["BOT_TEST_MODE"] = "1"
os.environ["DATA_DIR"] = tempfile.mkdtemp()

import unittest
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo


def _no_net(*a, **k):
    raise RuntimeError("network blocked in tests")


socket.socket.connect = _no_net  # type: ignore[assignment]

import pandas as pd  # noqa: E402

import backtest  # noqa: E402
import backtest_new_rules  # noqa: E402
import data_feed  # noqa: E402
from strategy import StrategyConfig, detect_setup  # noqa: E402

ET = ZoneInfo("America/New_York")
DAY = datetime(2026, 6, 2, tzinfo=ET)


def _day(turn_hhmm):
    """A flat day that first closes higher on the bar starting turn_hhmm."""
    idx = pd.date_range(DAY.replace(hour=9, minute=30), periods=30, freq="5min")
    turn = DAY.replace(hour=turn_hhmm[0], minute=turn_hhmm[1])
    close = [101.0 if ts >= turn else 100.0 for ts in idx]
    return pd.DataFrame({"Open": close, "High": [c + .1 for c in close],
                         "Low": [c - .1 for c in close], "Close": close,
                         "Volume": [1000] * len(idx)}, index=idx)


def _daily():
    idx = pd.date_range("2026-04-01", periods=40, freq="B")
    closes = [100 + (1 if k % 2 else -1) * 0.5 for k in range(len(idx))]
    return pd.DataFrame({"Close": closes}, index=idx)


def _cfg():
    cfg = StrategyConfig(direction="call")
    cfg.watchlist = {"SPY": "SPY"}
    return cfg


def _live_alerts(df, cfg):
    """What the live path can see: completed bars at each wall-clock minute."""
    t, out = DAY.replace(hour=9, minute=40), []
    while t <= DAY.replace(hour=10, minute=40):
        bars = data_feed._completed(df, t)
        if len(bars) and detect_setup("SPY", bars, t, cfg):
            out.append(t)
        t += timedelta(minutes=1)
    return out


class BarCloseWindow(unittest.TestCase):
    def test_decision_time_is_bar_end(self):
        df = _day((10, 0))
        self.assertEqual(backtest.decision_time(df.iloc[:1]),
                         DAY.replace(hour=9, minute=35))

    def test_live_never_sees_the_1030_bar(self):
        self.assertEqual(_live_alerts(_day((10, 30)), _cfg()), [])

    def test_backtest_skips_the_1030_bar(self):
        cfg = _cfg()
        trades, _ = backtest.run_backtest(cfg, {"SPY": _day((10, 30))},
                                          {"SPY": _daily()})
        self.assertEqual([t.entry_time for t in trades], [])

    def test_new_rules_skips_the_1030_bar(self):
        cfg = _cfg()
        trades = backtest_new_rules.run(cfg, {"SPY": _day((10, 30))},
                                        {"SPY": _daily()})
        if isinstance(trades, tuple):
            trades = trades[0]
        self.assertEqual([t.entry_time for t in trades], [])

    def test_1025_bar_still_taken_like_live(self):
        cfg = _cfg()
        df = _day((10, 25))
        self.assertTrue(_live_alerts(df, cfg))  # live fires at 10:30
        trades, _ = backtest.run_backtest(cfg, {"SPY": df}, {"SPY": _daily()})
        self.assertEqual([t.entry_time.strftime("%H:%M") for t in trades],
                         ["10:25"])

    def _analyze(self, turn):
        import market_tools as mt
        saved = (mt._day_5m, mt._daily_closes, mt.PositionBook)
        mt._day_5m = lambda yfs, day: _day(turn)
        mt._daily_closes = lambda yfs: _daily()["Close"]
        mt.PositionBook = lambda: type("B", (), {"positions": []})()
        try:
            return mt.analyze_day("SPY", "2026-06-02", cfg=_cfg(),
                                  allowed={"SPY:call"})
        finally:
            mt._day_5m, mt._daily_closes, mt.PositionBook = saved

    def test_analyze_day_skips_the_1030_bar(self):
        res = self._analyze((10, 30))["result"]
        self.assertIsInstance(res, str)
        self.assertIn("No setup triggered", res)

    def test_analyze_day_reports_the_time_live_would_alert(self):
        # the 10:25 ET bar closes at 10:30 ET = 9:30 AM CT, when live fires
        res = self._analyze((10, 25))["result"]
        self.assertEqual(res["time"], "9:30 AM CT")


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
