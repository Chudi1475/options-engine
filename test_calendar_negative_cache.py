"""A failed calendar fetch is not retried on every call (#318).

The ForexFactory feed allows 2 requests per 5 minutes. fetch_calendar cached a
good pull for the day but kept no record of a failed one, so every later
calendar_check / upcoming_events call asked the feed again. Now a failure is
remembered for CALENDAR_RETRY_S, the last good pull keeps being served, and the
"couldn't load the economic calendar" reason stays visible.

    python test_calendar_negative_cache.py
"""
import os
import tempfile

os.environ["BOT_TEST_MODE"] = "1"
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_cal_negcache_")

import json  # noqa: E402
import sys  # noqa: E402
import unittest  # noqa: E402
from datetime import date, datetime, timedelta  # noqa: E402
from pathlib import Path  # noqa: E402
from unittest.mock import patch  # noqa: E402

import requests  # noqa: E402

import risk_gate  # noqa: E402

TODAY = datetime.now(risk_gate.ET).date()
EVENTS = [{"date": f"{TODAY}T08:30:00-05:00", "country": "USD",
           "impact": "High", "title": "CPI m/m"}]


class FakeResponse:
    def raise_for_status(self):
        pass

    def json(self):
        return list(EVENTS)


class CalendarNegativeCache(unittest.TestCase):
    def setUp(self):
        d = Path(tempfile.mkdtemp(prefix="kelbot_cal_neg_"))
        self.cache_patch = patch.object(risk_gate, "CALENDAR_CACHE",
                                        d / "calendar_cache.json")
        self.cache_patch.start()
        risk_gate._calendar_failed_at = None
        self.now = 1_000_000.0
        self.clock_patch = patch.object(risk_gate, "_clock", lambda: self.now,
                                        create=True)
        self.clock_patch.start()
        self.calls = 0
        self.fail = True

        def fake_get(*a, **k):
            self.calls += 1
            if self.fail:
                raise requests.ConnectionError("rate limited")
            return FakeResponse()
        self.get_patch = patch.object(risk_gate.requests, "get", fake_get)
        self.get_patch.start()

    def tearDown(self):
        self.get_patch.stop()
        self.clock_patch.stop()
        self.cache_patch.stop()
        risk_gate._calendar_failed_at = None

    def test_failed_fetch_is_not_retried_inside_the_window(self):
        for _ in range(5):
            risk_gate.calendar_check(TODAY)
        risk_gate.upcoming_events(["USD"])
        self.assertEqual(self.calls, 1)

    def test_blind_spot_reason_stays_visible(self):
        risk_gate.calendar_check(TODAY)
        mode, reasons = risk_gate.calendar_check(TODAY)
        self.assertEqual(self.calls, 1)
        self.assertTrue(any("couldn't load the economic calendar" in r
                            for r in reasons), reasons)

    def test_retries_after_the_window_and_then_uses_the_day_cache(self):
        risk_gate.fetch_calendar()
        self.now += risk_gate.CALENDAR_RETRY_S - 1
        risk_gate.fetch_calendar()
        self.assertEqual(self.calls, 1)
        self.now += 2
        self.fail = False
        self.assertEqual(risk_gate.fetch_calendar(), EVENTS)
        self.assertEqual(self.calls, 2)
        mode, reasons = risk_gate.calendar_check(TODAY)
        self.assertEqual(self.calls, 2)
        self.assertEqual(mode, "red")
        self.assertFalse(any("couldn't load" in r for r in reasons), reasons)

    def test_failure_keeps_the_last_good_pull(self):
        old_day = str(TODAY - timedelta(days=1))
        risk_gate.CALENDAR_CACHE.write_text(json.dumps(
            {"fetched_on": old_day, "events": EVENTS}), encoding="utf-8")
        self.assertEqual(risk_gate.fetch_calendar(), EVENTS)
        self.assertEqual(risk_gate.fetch_calendar(), EVENTS)
        self.assertEqual(self.calls, 1)
        saved = json.loads(risk_gate.CALENDAR_CACHE.read_text(encoding="utf-8"))
        self.assertEqual(saved["fetched_on"], old_day)
        self.assertEqual(saved["events"], EVENTS)

    def test_failure_is_remembered_across_a_restart(self):
        risk_gate.fetch_calendar()
        risk_gate._calendar_failed_at = None   # a new process
        risk_gate.fetch_calendar()
        self.assertEqual(self.calls, 1)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
