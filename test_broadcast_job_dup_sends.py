"""A scheduled broadcast with one failing recipient must not be re-run by the
job itself. notify() already queues the failed text for flush_pending's
bounded retries, so re-running the job handed every healthy member a second
fresh copy plus a second set of "(retry)" copies.

Run:  python test_broadcast_job_dup_sends.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_bcastdup_")

import io
import sys
import unittest
from collections import Counter
from contextlib import redirect_stdout
from datetime import datetime, timedelta
from unittest import mock
from zoneinfo import ZoneInfo

import config
import scanner
import telegram

ET = ZoneInfo("America/New_York")
EVE = datetime(2026, 11, 25, 17, 0, tzinfo=ET)    # Wednesday before Thanksgiving
FRI = datetime(2026, 11, 20, 16, 5, tzinfo=ET)    # Friday after the close


class BroadcastJobDupSends(unittest.TestCase):
    def setUp(self):
        for k in ("holiday_notice_sent", "holiday_notice_tries", "weekly_sent",
                  "weekly_tries", "pending_sends"):
            config.state_set(k, None)
        self.svc = scanner.Service.__new__(scanner.Service)
        self.svc.dry = False
        self.svc.book = self.svc.backtest_old = self.svc.backtest_new = None
        self.got = Counter()

        def fake_send_to(cid, text, **kw):
            if str(cid) == "222":
                return "HTTP 403: bot was blocked by the user"
            self.got[text.split("\n")[0]] += 1
            return None
        self.patches = [
            mock.patch.dict(os.environ, {"TELEGRAM_CHAT_IDS": "111,222"}),
            mock.patch.object(telegram, "send_to", fake_send_to),
            mock.patch.object(telegram, "standby", lambda: (False, "")),
            mock.patch.object(scanner.scoreboard, "weekly_report",
                              lambda *a, **k: "WEEKLY REPORT\nbody"),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()

    def _run(self, job, now, ticks=10):
        with redirect_stdout(io.StringIO()):
            for _ in range(ticks):
                job(now)
                self.svc.flush_pending()
                now += timedelta(seconds=45)

    def _fresh(self):
        return sum(v for k, v in self.got.items() if not k.startswith("(retry)"))

    def test_holiday_notice_one_fresh_copy(self):
        self._run(self.svc.maybe_holiday_notice, EVE)
        self.assertEqual(self._fresh(), 1, dict(self.got))
        self.assertTrue(config.state_get("holiday_notice_sent"))

    def test_weekly_one_fresh_copy(self):
        self._run(self.svc.maybe_weekly, FRI)
        self.assertEqual(self._fresh(), 1, dict(self.got))
        self.assertEqual(config.state_get("weekly_sent"), FRI.strftime("%G-W%V"))

    def test_failed_text_still_queued_for_retry(self):
        with redirect_stdout(io.StringIO()):
            self.svc.maybe_weekly(FRI)
        q = config.state_get("pending_sends", [])
        self.assertEqual(len(q), 1)
        self.assertTrue(q[0]["text"].startswith("WEEKLY REPORT"))


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
