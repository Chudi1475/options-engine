"""A full fill report that carries its own time ("bought 2 @ 1.35 at 9:47")
sent after midnight or before the open is about the last session, and a time
after the report is refused, the same rule a late "time 9:47" reply gets.

Run:  python test_fill_report_own_time_day.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_fillownday_")

import sys
import unittest

import fill_journal as fj

CARDS = [{"position_id": "p1", "candidate_id": "c1", "kind": "entry",
          "symbol": "SPY", "message_ids": {"u1": [10]}}]


def report(text, now, mid=100):
    return fj.handle_message("u1", text, CARDS, message_id=mid,
                             reply_message_id=10, now_utc=now)


class ReportOwnTimeDay(unittest.TestCase):
    def setUp(self):
        fj._reset_for_test()

    def test_after_midnight_is_previous_session(self):
        # Wed Dec 30 00:30 ET, about Tuesday's trade
        r = report("bought 2 @ 1.35 at 9:47", "2026-12-30T05:30:00+00:00")
        self.assertEqual(r["status"], fj.ACCEPTED)
        self.assertEqual(r["fill"]["executed_at_utc"],
                         "2026-12-29T14:47:00+00:00")

    def test_before_open_is_previous_session(self):
        # Wed Dec 30 08:00 ET, bare 3:55 is the afternoon before
        r = report("bought 2 @ 1.35 at 3:55", "2026-12-30T13:00:00+00:00")
        self.assertEqual(r["fill"]["executed_at_utc"],
                         "2026-12-29T20:55:00+00:00")

    def test_weekend_skips_to_last_session(self):
        # Mon Jan 4 2027 00:30 ET, about Thu Dec 31 (Jan 1 is a holiday)
        r = report("bought 2 @ 1.35 at 9:47", "2027-01-04T05:30:00+00:00")
        self.assertEqual(r["fill"]["executed_at_utc"],
                         "2026-12-31T14:47:00+00:00")
        # Sat Jan 2 14:00 ET, bare 10:05 is Thursday's morning, not Saturday's
        fj._reset_for_test()
        r = report("bought 2 @ 1.35 at 10:05", "2027-01-02T19:00:00+00:00")
        self.assertEqual(r["fill"]["executed_at_utc"],
                         "2026-12-31T15:05:00+00:00")

    def test_time_after_report_in_session_is_refused(self):
        # Tue Dec 29 10:00 ET reporting a fill at 11:30
        r = report("bought 2 @ 1.35 at 11:30", "2026-12-29T15:00:00+00:00")
        self.assertEqual(r["status"], fj.REJECTED)
        self.assertEqual(r["reason"], "time_after_report")
        self.assertIsNone(r["fill"])
        self.assertEqual(fj.fills("p1", "u1"), [])

    def test_same_day_time_unchanged(self):
        r = report("bought 2 @ 1.35 at 9:47", "2026-12-29T15:00:00+00:00")
        self.assertEqual(r["status"], fj.ACCEPTED)
        self.assertEqual(r["fill"]["executed_at_utc"],
                         "2026-12-29T14:47:00+00:00")
        # one minute of slack, as for a time-only reply
        fj._reset_for_test()
        r = report("bought 2 @ 1.35 at 10:05", "2026-12-29T15:04:50+00:00")
        self.assertEqual(r["status"], fj.ACCEPTED)

    def test_no_time_is_untouched(self):
        r = report("bought 2 @ 1.35", "2026-12-30T05:30:00+00:00")
        self.assertEqual(r["status"], fj.ACCEPTED)
        self.assertIsNone(r["fill"]["executed_at_utc"])


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
