"""A bare "2:15" with no am/pm is the afternoon, not a pre-market 02:15.

Run:  python test_fill_bare_pm_time.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_fillpm_")

import sys
import unittest

import fill_journal as fj

DAY = "2026-12-30"  # a Wednesday in EST (UTC-5), CST (UTC-6)


def at(text):
    return fj.parse_report(text, on_day=DAY)["executed_at_utc"]


class BarePmTime(unittest.TestCase):
    def test_bare_afternoon_hours_are_pm(self):
        self.assertEqual(at("sold 2 @ 2.10 at 2:15"),
                         "2026-12-30T19:15:00+00:00")
        self.assertEqual(at("time 3:55"), "2026-12-30T20:55:00+00:00")
        self.assertEqual(at("time 1:05"), "2026-12-30T18:05:00+00:00")

    def test_morning_and_noon_unchanged(self):
        self.assertEqual(at("time 9:47"), "2026-12-30T14:47:00+00:00")
        self.assertEqual(at("time 10:05"), "2026-12-30T15:05:00+00:00")
        self.assertEqual(at("time 12:30"), "2026-12-30T17:30:00+00:00")
        self.assertEqual(at("time 14:15"), "2026-12-30T19:15:00+00:00")

    def test_explicit_meridiem_wins(self):
        self.assertEqual(at("time 2:15 am"), "2026-12-30T07:15:00+00:00")
        self.assertEqual(at("time 2:15 pm"), "2026-12-30T19:15:00+00:00")

    def test_central_clock(self):
        self.assertEqual(at("time 2:15 ct"), "2026-12-30T20:15:00+00:00")
        # 8:45 CT is 9:45 ET, a market time, so it stays morning
        self.assertEqual(at("time 8:45 ct"), "2026-12-30T14:45:00+00:00")

    def test_utc_is_left_as_typed(self):
        self.assertEqual(at("time 2:15 utc"), "2026-12-30T02:15:00+00:00")

    def test_ack_hint_round_trips(self):
        fj._reset_for_test()
        card = {"position_id": "p1", "candidate_id": "c1", "symbol": "TSLA",
                "message_ids": {"u1": [10]}}
        fj.handle_message("u1", "bought 2 @ 1.35", [dict(card, kind="entry")],
                          message_id=1, now_utc="2026-12-30T15:00:00+00:00")
        r = fj.handle_message("u1", "sold 2 @ 2.10 at 2:15",
                              [dict(card, kind="exit")], message_id=2,
                              reply_message_id=10,
                              now_utc="2026-12-30T19:20:00+00:00")
        self.assertEqual(r["fill"]["executed_at_utc"],
                         "2026-12-30T19:15:00+00:00")
        self.assertIn("filled 14:15 ET", r["reply"])
        self.assertIn("say  14:15 ct", r["reply"])


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
