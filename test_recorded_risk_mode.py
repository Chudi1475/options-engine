import os; os.environ["BOT_TEST_MODE"] = "1"
"""The recorded risk_mode is the mode the alert actually used.

scan_entries put "risk_mode": self.mode (the automatic morning mode) into the
gate values that the recorder stores, while the card and the sizing use
current_mode(), which lets a same-day /risk override win. Under an override the
recorded row said green for an alert that went out red at half size.
Recording only: which setups alert and how they are sized is unchanged.

Run: python test_recorded_risk_mode.py
"""
import socket
import sys
import tempfile
import types
import unittest
from datetime import datetime
from zoneinfo import ZoneInfo

os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_riskmode_")


def _no_network(*a, **k):
    raise OSError("network blocked in this test")


socket.create_connection = _no_network
socket.socket.connect = lambda *a, **k: _no_network()

import pandas as pd  # noqa: E402

import config  # noqa: E402
import quotes  # noqa: E402
import scanner  # noqa: E402
from strategy import Setup  # noqa: E402

ET = ZoneInfo("America/New_York")
NOW = datetime(2026, 6, 11, 9, 50, tzinfo=ET)
STATS = {"win_rate": 72.0, "avg_win_pct": 30.0, "avg_loss_pct": -25.0,
         "expectancy_pct": 9.0, "ev_pct": 9.0, "trades": 60,
         "start": "01/01/2026", "end": "06/01/2026", "label": "test stats",
         "costs_note": "after est. costs", "source": "backtest_old"}
SETUP = Setup(ticker="SPX", direction="call", strike=7300.0, spot=7297.0,
              mom_pct=0.21, reason="t")


class _Book:
    def __init__(self):
        self.positions, self.added = [], []

    def opened_today(self, d):
        return set()

    def for_date(self, d):
        return []

    def open_same_direction(self, d):
        return False

    def add(self, p):
        self.added.append(p)
        return True


class RecordedRiskMode(unittest.TestCase):
    def setUp(self):
        self._saved = [
            (scanner, "et_now"), (scanner, "detect_setup"),
            (quotes, "get_option_quote"), (scanner.news, "earnings_inside"),
            (scanner.scoreboard, "stats_for_card"),
            (scanner.risk_gate, "fetch_calendar"),
            (scanner.trade_recorder, "record_scan_evaluation"),
            (config, "GAP_UP_SKIP_PCT"), (config, "STATE_FILE")]
        self._saved = [(m, n, getattr(m, n)) for m, n in self._saved]
        config.STATE_FILE = config.DATA_DIR / "state_riskmode_test.json"
        if config.STATE_FILE.exists():
            config.STATE_FILE.unlink()
        scanner.et_now = lambda: NOW
        scanner.detect_setup = lambda *a, **k: SETUP
        quotes.get_option_quote = lambda *a, **k: quotes.Quote(
            bid=10.0, ask=10.2, mid=10.1, source="test", is_estimate=False)
        scanner.news.earnings_inside = lambda t, e: (False, None)
        scanner.scoreboard.stats_for_card = lambda *a, **k: dict(STATS)
        scanner.risk_gate.fetch_calendar = lambda: []
        scanner.trade_recorder.record_scan_evaluation = lambda *a, **k: None
        config.GAP_UP_SKIP_PCT = 0

    def tearDown(self):
        for m, n, v in self._saved:
            setattr(m, n, v)

    def _svc(self, gate_ok=True):
        svc = scanner.Service.__new__(scanner.Service)
        svc.dry = True  # no journal, no telegram, no shared alert log
        svc.mode, svc.mode_reason = "green", "automatic"
        svc.cfg = types.SimpleNamespace(watchlist={"SPX": "^GSPC"})
        svc.book = _Book()
        svc.skipped_today = set()
        svc.ALLOWED_SETUPS = frozenset({"SPX:call"})
        svc._daily_cap_hit = lambda d: False
        svc.get_bars = lambda y, n: pd.DataFrame(
            {"Close": [7297.0]}, index=[pd.Timestamp(NOW)])
        svc._bar_end_utc = lambda b: "2026-06-11T13:50:00+00:00"
        svc.gate_stats = (lambda s, c, g: {"ok": 1}) if gate_ok else (
            lambda s, c, g: c.append("below_min_winrate"))
        svc.sigma = lambda t: 0.25
        svc.backtest_old = svc.backtest_new = None
        svc.old_bracket = {}
        svc.notify = lambda c: []
        svc._setup_record = lambda *a: None
        svc._entry_news_lines = lambda t: []
        svc.recorded = []
        svc.record_candidate = (lambda tk, d, be, codes, values, now, **k:
                                svc.recorded.append((codes, dict(values))))
        svc.opened_with = []
        real_open = scanner.Service.open_position

        def spy_open(setup, now, bar_end=None, gate_values=None):
            svc.opened_with.append(dict(gate_values))
            return real_open(svc, setup, now, bar_end=bar_end,
                             gate_values=gate_values)
        svc.open_position = spy_open
        return svc

    def _override(self, mode):
        config.state_set("risk_override", {"date": str(NOW.date()),
                                           "mode": mode, "reason": "owner"})

    def test_override_alert_records_the_mode_it_used(self):
        self._override("red")
        svc = self._svc()
        svc.scan_entries(NOW)
        self.assertEqual(len(svc.book.added), 1)
        pos = svc.book.added[0]
        self.assertEqual(pos.risk_mode, "red")
        self.assertEqual(svc.opened_with[0]["risk_mode"], pos.risk_mode)

    def test_override_reject_records_the_mode_in_force(self):
        self._override("yellow")
        svc = self._svc(gate_ok=False)
        svc.scan_entries(NOW)
        self.assertEqual(svc.book.added, [])
        codes, values = svc.recorded[-1]
        self.assertIn("below_min_winrate", codes)
        self.assertEqual(values["risk_mode"], "yellow")

    def test_no_override_records_the_automatic_mode(self):
        svc = self._svc()
        svc.scan_entries(NOW)
        pos = svc.book.added[0]
        self.assertEqual(pos.risk_mode, "green")
        self.assertEqual(svc.opened_with[0]["risk_mode"], "green")

    def test_yesterdays_override_is_not_used(self):
        config.state_set("risk_override", {"date": "2026-06-10",
                                           "mode": "red", "reason": "old"})
        svc = self._svc()
        svc.scan_entries(NOW)
        self.assertEqual(svc.opened_with[0]["risk_mode"], "green")


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
