"""A correction that restates a time ("correction bought 2 @ 1.30 at 9:47")
is about the fill it corrects, so the time is read on the day that fill was
first reported, like a late "time 9:47" reply, and a time after that report
is refused. A fill first reported overnight or before the open is about the
last session, for a correction and for a "time 9:47" reply alike.

Run:  python test_fill_correction_time_day.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_fillcorrday_")

import socket
import sys
import unittest


def _no_network(*a, **k):
    raise RuntimeError("network blocked in test")


socket.socket.connect = _no_network

import fill_journal as fj

CARDS = [{"position_id": "p1", "candidate_id": "c1", "kind": "entry",
          "symbol": "SPY", "message_ids": {"u1": [10]}}]
TUE_10 = "2026-12-29T15:00:00+00:00"   # Tue Dec 29 10:00 ET


def send(text, now, mid):
    return fj.handle_message("u1", text, CARDS, message_id=mid,
                             reply_message_id=10, now_utc=now)


class CorrectionTimeDay(unittest.TestCase):
    def setUp(self):
        fj._reset_for_test()
        r = send("bought 2 @ 1.35", TUE_10, 1)
        self.assertEqual(r["status"], fj.ACCEPTED)

    def test_next_day_correction_reads_the_fill_day(self):
        # Wed Dec 30 11:00 ET
        r = send("correction bought 2 @ 1.30 at 9:47",
                 "2026-12-30T16:00:00+00:00", 2)
        self.assertEqual(r["status"], fj.REVISION)
        self.assertEqual(r["fill"]["executed_at_utc"],
                         "2026-12-29T14:47:00+00:00")
        self.assertEqual(r["fill"]["fill_price"], 1.30)

    def test_overnight_correction_reads_the_fill_day(self):
        # Wed Dec 30 00:30 ET
        r = send("correction bought 2 @ 1.30 at 9:47",
                 "2026-12-30T05:30:00+00:00", 2)
        self.assertEqual(r["fill"]["executed_at_utc"],
                         "2026-12-29T14:47:00+00:00")

    def test_second_correction_keeps_first_report_day(self):
        send("correction bought 2 @ 1.30", "2026-12-30T16:00:00+00:00", 2)
        # Thu Dec 31 09:00 ET, two revisions later
        r = send("correction bought 2 @ 1.25 at 9:47",
                 "2026-12-31T14:00:00+00:00", 3)
        self.assertEqual(r["fill"]["executed_at_utc"],
                         "2026-12-29T14:47:00+00:00")

    def test_time_after_first_report_is_refused(self):
        r = send("correction bought 2 @ 1.30 at 11:30",
                 "2026-12-30T16:00:00+00:00", 2)
        self.assertEqual(r["status"], fj.REJECTED)
        self.assertEqual(r["reason"], "time_after_report")
        live = fj.fills("p1", "u1")
        self.assertEqual(len(live), 1)
        self.assertEqual(live[0]["fill_price"], 1.35)

    def test_same_day_correction_unchanged(self):
        r = send("correction bought 2 @ 1.30 at 9:47",
                 "2026-12-29T15:30:00+00:00", 2)
        self.assertEqual(r["fill"]["executed_at_utc"],
                         "2026-12-29T14:47:00+00:00")

    def test_correction_without_time_keeps_prior_time(self):
        send("time 9:47", "2026-12-29T15:10:00+00:00", 2)
        r = send("correction bought 2 @ 1.30", "2026-12-30T16:00:00+00:00", 3)
        self.assertEqual(r["status"], fj.REVISION)
        self.assertEqual(r["fill"]["executed_at_utc"],
                         "2026-12-29T14:47:00+00:00")


class OvernightFirstReport(unittest.TestCase):
    """The fill was first reported Wed 00:30 ET, about Tuesday's session."""

    def setUp(self):
        fj._reset_for_test()
        send("bought 2 @ 1.35", "2026-12-30T05:30:00+00:00", 1)

    def test_correction_reads_the_last_session(self):
        r = send("correction bought 2 @ 1.30 at 9:50",
                 "2026-12-30T16:00:00+00:00", 2)
        self.assertEqual(r["status"], fj.REVISION)
        self.assertEqual(r["fill"]["executed_at_utc"],
                         "2026-12-29T14:50:00+00:00")

    def test_time_reply_reads_the_last_session(self):
        r = send("time 9:50", "2026-12-30T16:00:00+00:00", 2)
        self.assertEqual(r["status"], fj.REVISION)
        self.assertEqual(r["fill"]["executed_at_utc"],
                         "2026-12-29T14:50:00+00:00")


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
