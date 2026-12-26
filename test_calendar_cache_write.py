"""A calendar cache that cannot be saved must not take the risk check down.

fetch_calendar used to write its cache with a bare write_text whose OSError
escaped to morning_report, which runs before the main loop at startup. Now the
write goes through storage_io: the fetched events come back either way, and a
writable cache is still saved and reused.

    python test_calendar_cache_write.py
"""
import os
import tempfile

os.environ["BOT_TEST_MODE"] = "1"
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_calendar_cache_")

import io  # noqa: E402
import json  # noqa: E402
import sys  # noqa: E402
import unittest  # noqa: E402
from contextlib import redirect_stdout  # noqa: E402
from pathlib import Path  # noqa: E402

import requests  # noqa: E402

import risk_gate  # noqa: E402

EVENTS = [{"date": "2026-12-16T08:30:00-05:00", "country": "USD",
           "impact": "High", "title": "CPI m/m"}]


class FakeResponse:
    status_code = 200

    def raise_for_status(self):
        pass

    def json(self):
        return list(EVENTS)


class CalendarCacheWrite(unittest.TestCase):
    def setUp(self):
        self.saved = (risk_gate.CALENDAR_CACHE, requests.get)
        self.calls = 0

        def fake_get(*a, **k):
            self.calls += 1
            return FakeResponse()
        requests.get = fake_get

    def tearDown(self):
        risk_gate.CALENDAR_CACHE, requests.get = self.saved

    def test_unwritable_cache_still_returns_events(self):
        root = Path(tempfile.mkdtemp(prefix="kelbot_cal_bad_"))
        blocker = root / "not_a_dir"
        blocker.write_text("a file where the cache folder should be")
        risk_gate.CALENDAR_CACHE = blocker / "calendar_cache.json"
        out = io.StringIO()
        try:
            with redirect_stdout(out):
                got = risk_gate.fetch_calendar()
        except OSError as e:
            self.fail(f"cache write raised {type(e).__name__}: {e}")
        self.assertEqual(got, EVENTS)
        self.assertIn("calendar cache not saved", out.getvalue())

    def test_writable_cache_is_saved_and_reused(self):
        risk_gate.CALENDAR_CACHE = Path(tempfile.mkdtemp()) / "calendar_cache.json"
        self.assertEqual(risk_gate.fetch_calendar(), EVENTS)
        saved = json.loads(risk_gate.CALENDAR_CACHE.read_text(encoding="utf-8"))
        self.assertEqual(saved["events"], EVENTS)
        self.assertEqual(risk_gate.fetch_calendar(), EVENTS)
        self.assertEqual(self.calls, 1, "a same-day second call should use the cache")


if __name__ == "__main__":
    r = unittest.main(exit=False, verbosity=1).result
    sys.exit(0 if r.wasSuccessful() else 1)
