"""A late "time 9:47" reply belongs to the day the fill was reported.

Run:  python test_fill_time_next_day.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_filltime_")

import sys
import unittest

import fill_journal as fj

CARDS = [{"position_id": "p1", "candidate_id": "c1", "kind": "entry",
          "symbol": "SPY", "message_ids": {"u1": [10]}}]


class TimeNextDay(unittest.TestCase):
    def setUp(self):
        fj._reset_for_test()
        # Tue Dec 29, 10:05 ET
        self.r1 = fj.handle_message("u1", "bought 2 @ 1.35", CARDS,
                                    message_id=100, reply_message_id=10,
                                    now_utc="2026-12-29T15:05:00+00:00")

    def test_next_morning_time_anchors_to_report_day(self):
        r = fj.handle_message("u1", "time 9:47", CARDS, message_id=101,
                              reply_message_id=10,
                              now_utc="2026-12-30T13:30:00+00:00")
        self.assertEqual(r["status"], fj.REVISION)
        self.assertEqual(r["fill"]["executed_at_utc"],
                         "2026-12-29T14:47:00+00:00")

    def test_second_revision_still_uses_first_report_day(self):
        fj.handle_message("u1", "time 9:40", CARDS, message_id=101,
                          reply_message_id=10,
                          now_utc="2026-12-30T13:30:00+00:00")
        r = fj.handle_message("u1", "time 9:47", CARDS, message_id=102,
                              reply_message_id=10,
                              now_utc="2026-12-30T13:35:00+00:00")
        self.assertEqual(r["status"], fj.REVISION)
        self.assertEqual(r["fill"]["executed_at_utc"],
                         "2026-12-29T14:47:00+00:00")

    def test_time_after_report_is_refused(self):
        r = fj.handle_message("u1", "time 11:30", CARDS, message_id=101,
                              reply_message_id=10,
                              now_utc="2026-12-30T13:30:00+00:00")
        self.assertEqual(r["status"], fj.REJECTED)
        self.assertEqual(r["reason"], "time_after_report")
        self.assertIsNone(r["fill"])
        live = fj.fills("p1", "u1")
        self.assertEqual(len(live), 1)
        self.assertEqual(live[0]["fill_id"], self.r1["fill"]["fill_id"])

    def test_same_day_time_unchanged(self):
        r = fj.handle_message("u1", "time 9:47", CARDS, message_id=101,
                              reply_message_id=10,
                              now_utc="2026-12-29T15:10:00+00:00")
        self.assertEqual(r["status"], fj.REVISION)
        self.assertEqual(r["fill"]["executed_at_utc"],
                         "2026-12-29T14:47:00+00:00")


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
