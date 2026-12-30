"""End-of-day messages follow that day's close, half days included (#189).

Run:  python test_half_day_eod.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_half_eod_")

import sys
import unittest
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

import config
import recap
import scanner

ET = ZoneInfo("America/New_York")
HALF = date(2026, 11, 27)        # Black Friday, 13:00 close
FULL = date(2026, 12, 23)


class Clock(unittest.TestCase):
    def test_eod_at(self):
        self.assertEqual(scanner.eod_at(FULL), time(16, 5))
        self.assertEqual(scanner.eod_at(HALF), time(13, 5))

    def test_recap_settle_gate(self):
        self.assertEqual(recap.settle_after(FULL), time(16, 12))
        self.assertEqual(recap.settle_after(HALF), time(13, 12))
        # the settle gate matches when that day's session loop stops
        self.assertEqual(recap.settle_after(HALF), scanner.session_end_for(HALF))


def svc():
    s = scanner.Service.__new__(scanner.Service)
    s.dry = False
    return s


class Gates(unittest.TestCase):
    """Each job runs its body only past its gate; the body is stubbed by
    watching the first state read after the gate."""

    def reached(self, job, when):
        seen = []
        real = config.state_get

        def spy(key, default=None):
            seen.append(key)
            raise StopIteration     # stop right after the gate
        config.state_get = spy
        s = svc()
        s._hb_warned_once = lambda *a: seen.append("hb") or True
        try:
            getattr(s, job)(when)
        except StopIteration:
            pass
        finally:
            config.state_get = real
        return bool(seen)

    def test_half_day_jobs_run_after_its_close(self):
        at = datetime(2026, 11, 27, 13, 6, tzinfo=ET)
        for job in ("maybe_recap", "health_eod", "maybe_request_digest",
                    "maybe_weekly"):
            with self.subTest(job=job):
                self.assertTrue(self.reached(job, at))

    def test_not_before_the_close(self):
        early = datetime(2026, 11, 27, 12, 59, tzinfo=ET)
        full = datetime(2026, 12, 23, 13, 6, tzinfo=ET)
        for job in ("maybe_recap", "health_eod", "maybe_request_digest"):
            with self.subTest(job=job):
                self.assertFalse(self.reached(job, early))
                self.assertFalse(self.reached(job, full))   # regular day: 16:05
        self.assertFalse(self.reached("maybe_weekly",
                                      datetime(2026, 12, 18, 13, 6, tzinfo=ET)))


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
