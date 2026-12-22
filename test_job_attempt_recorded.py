"""A scheduled broadcast must not send when its attempt could not be
recorded, or the duplicate cap never advances (#150).

Run:  python test_job_attempt_recorded.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_jobattempt_")

import io
import sys
import types
import unittest
from contextlib import redirect_stdout
from datetime import datetime
from unittest import mock
from zoneinfo import ZoneInfo

import config
import scanner

ET = ZoneInfo("America/New_York")
WED = datetime(2027, 3, 10, 17, 30, tzinfo=ET)   # a session day, after the close
FRI = datetime(2027, 3, 12, 17, 30, tzinfo=ET)

_REAL_SET = config.state_set


def _tries_refused(key, value):
    """Every *_tries write is refused; everything else lands."""
    if str(key).endswith("_tries"):
        return False
    return _REAL_SET(key, value)


class JobAttemptRecorded(unittest.TestCase):
    def setUp(self):
        self.svc = scanner.Service.__new__(scanner.Service)
        self.svc.dry = False
        for k in ("recap_sent", "recap_tries", "weekly_sent", "weekly_tries"):
            _REAL_SET(k, None)

    def test_attempt_returns_none_when_not_recorded(self):
        with mock.patch.object(config, "state_set", _tries_refused), \
                redirect_stdout(io.StringIO()) as out:
            self.assertIsNone(self.svc._job_attempt("recap", "2027-03-10"))
        self.assertIn("could not be recorded", out.getvalue())
        self.assertEqual(self.svc._job_attempt("recap", "2027-03-10"), 1)

    def test_recap_not_sent_uncounted(self):
        calls = []
        fake = types.SimpleNamespace(main=lambda **k: calls.append(k) or [])
        with mock.patch.dict(sys.modules, {"recap": fake}), \
                mock.patch.object(config, "state_set", _tries_refused), \
                redirect_stdout(io.StringIO()):
            self.svc.maybe_recap(WED)
            self.svc.maybe_recap(WED)
        self.assertEqual(calls, [])

    def test_weekly_not_sent_uncounted(self):
        sent = []
        self.svc.notify = lambda text: sent.append(text) or []
        self.svc.book = self.svc.backtest_old = self.svc.backtest_new = None
        with mock.patch.object(scanner.scoreboard, "weekly_report",
                               lambda *a, **k: "WEEKLY"), \
                mock.patch.object(config, "state_set", _tries_refused), \
                redirect_stdout(io.StringIO()):
            self.svc.maybe_weekly(FRI)
        self.assertEqual(sent, [])

    def test_recap_still_sends_when_recorded(self):
        calls = []
        fake = types.SimpleNamespace(main=lambda **k: calls.append(k) or [])
        with mock.patch.dict(sys.modules, {"recap": fake}), \
                redirect_stdout(io.StringIO()):
            self.svc.maybe_recap(WED)
            self.svc.maybe_recap(WED)
        self.assertEqual(len(calls), 1)   # sent once, then marked


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
