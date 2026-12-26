"""An unreachable economic calendar must not read as 'No major releases
scheduled. All clear.' (#171).

Run:  python test_risk_calendar_blind.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_calblind_")
os.environ.pop("ANTHROPIC_API_KEY", None)

import json
import sys
import unittest
from datetime import date, datetime
from unittest import mock

import requests

import risk_gate as rg


def _down(*a, **k):
    raise requests.ConnectionError("feed down")


class CalendarBlind(unittest.TestCase):
    def setUp(self):
        if rg.CALENDAR_CACHE.exists():
            rg.CALENDAR_CACHE.unlink()
        self.p = [mock.patch.object(rg.requests, "get", _down),
                  mock.patch.object(rg, "market_stress_check",
                                    lambda g: ("green", [], 17.0, 0.2)),
                  mock.patch.object(rg.config, "state_get", lambda *a, **k: None)]
        for p in self.p:
            p.start()

    def tearDown(self):
        for p in self.p:
            p.stop()

    def test_feed_down_is_a_blind_spot(self):
        mode, msg = rg.risk_mode()
        self.assertEqual(mode, "green")           # reported, not escalated
        self.assertNotIn("No major releases", msg)
        self.assertNotIn("All clear", msg)
        self.assertIn("economic calendar", msg)

    def test_loaded_quiet_week_still_all_clear(self):
        today = datetime.now(rg.ET).date()
        rg.CALENDAR_CACHE.write_text(json.dumps(
            {"fetched_on": str(today), "events": []}), encoding="utf-8")
        mode, msg = rg.risk_mode()
        self.assertEqual(mode, "green")
        self.assertIn("No major releases scheduled", msg)
        self.assertIn("All clear", msg)

    def test_week_bounds(self):
        rg.CALENDAR_CACHE.write_text(json.dumps(
            {"fetched_on": "2026-12-20", "events": []}), encoding="utf-8")
        self.assertTrue(rg._calendar_loaded(date(2026, 12, 23)))   # Sun -> Wed
        self.assertFalse(rg._calendar_loaded(date(2026, 12, 28)))  # next Mon


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
