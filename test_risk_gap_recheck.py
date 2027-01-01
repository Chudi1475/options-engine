"""A morning risk check that could not read the gap is retried (#55 follow-up).

Run:  python test_risk_gap_recheck.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
from pathlib import Path

import config
config.DATA_DIR = Path(tempfile.mkdtemp(prefix="kelbot_gap_recheck_"))

import sys
import unittest
from datetime import datetime, time, timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo

import risk_gate
import scanner

ET = ZoneInfo("America/New_York")
DAY = datetime(2026, 12, 22, 9, 31, tzinfo=ET)


class GapRecheck(unittest.TestCase):
    def setUp(self):
        config.state_set("risk_auto", None)
        config.state_set("morning_sent", None)
        config.state_set("risk_override", None)
        risk_gate._news_day.clear()
        self.svc = scanner.Service.__new__(scanner.Service)
        self.svc.dry = False
        self.svc.cfg = type("C", (), {"entry_start": time(9, 45),
                                      "entry_end": time(10, 30)})()
        self.svc.morning_sent_for = DAY.date()
        self.svc.premarket_sent_for = None
        self.svc.mode, self.svc.mode_reason = "green", ""
        self.sent = []
        self.svc.notify = self.sent.append
        self.gap = None   # what the SPX read returns this call
        self.stress_calls = 0

    def stress(self, include_gap, today=None):
        self.stress_calls += 1
        if self.gap is None:
            return "green", ["overnight gap not available yet"], 14.0, None
        if abs(self.gap) >= risk_gate.GAP_YELLOW:
            return "yellow", [f"big overnight gap ({self.gap:+.1f}%)"], 14.0, self.gap
        return "green", [], 14.0, self.gap

    def run_report(self, now):
        with patch.object(risk_gate, "market_stress_check", self.stress), \
                patch.object(risk_gate, "calendar_check", lambda d: ("green", [])), \
                patch.object(risk_gate, "load_event_days", lambda: {}), \
                patch.object(risk_gate, "fetch_calendar", lambda: []), \
                patch.object(risk_gate, "_calendar_loaded", lambda d: True), \
                patch.object(risk_gate, "anthropic_news_check",
                             lambda d: self.news_calls.append(d)), \
                patch.object(scanner.cards, "morning_card",
                             lambda mode, reason, today, **k: f"{mode}: {reason}"):
            self.svc.maybe_recheck_gap(now)

    def test_unread_gap_is_not_cached_as_checked(self):
        detail = {}
        # the calendar is patched too: without it this test made a real
        # request to the rate limited ForexFactory feed (#318)
        with patch.object(risk_gate, "market_stress_check", self.stress), \
                patch.object(risk_gate, "fetch_calendar", lambda: []), \
                patch.object(risk_gate, "_calendar_loaded", lambda d: True), \
                patch.object(risk_gate, "load_event_days", lambda: {}):
            risk_gate.risk_mode(include_gap=True, detail=detail)
        self.assertFalse(detail["gap_read"])

    def test_recheck_finds_the_gap_and_announces_yellow(self):
        self.news_calls = []
        config.state_set("risk_auto", {"date": str(DAY.date()), "mode": "green",
                                       "reason": "x", "gap": False})
        self.gap = 2.5
        self.run_report(DAY + timedelta(minutes=2))
        self.assertEqual(self.svc.mode, "yellow")
        self.assertTrue(config.state_get("risk_auto")["gap"])
        self.assertEqual(len(self.sent), 1)
        self.assertTrue(self.sent[0].startswith("UPDATE: yellow"))
        # once read, no more rechecks
        self.run_report(DAY + timedelta(minutes=10))
        self.assertEqual(self.stress_calls, 1)

    def test_retry_is_spaced_and_news_is_billed_once(self):
        self.news_calls = []
        config.state_set("risk_auto", {"date": str(DAY.date()), "mode": "green",
                                       "reason": "x", "gap": False})
        t = DAY + timedelta(minutes=1)
        self.run_report(t)
        self.run_report(t + timedelta(seconds=30))     # too soon
        self.run_report(t + timedelta(seconds=150))
        self.assertEqual(self.stress_calls, 2)
        self.assertEqual(len(self.news_calls), 1)
        self.assertEqual(self.sent, [])                 # still green: silent

    def test_stops_after_the_entry_window(self):
        self.news_calls = []
        config.state_set("risk_auto", {"date": str(DAY.date()), "mode": "green",
                                       "reason": "x", "gap": False})
        self.run_report(DAY.replace(hour=10, minute=31))
        self.assertEqual(self.stress_calls, 0)

    def test_not_before_the_morning_card(self):
        self.news_calls = []
        self.svc.morning_sent_for = None
        config.state_set("risk_auto", {"date": str(DAY.date()), "mode": "green",
                                       "reason": "x", "gap": False})
        self.run_report(DAY + timedelta(minutes=5))
        self.assertEqual(self.stress_calls, 0)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
