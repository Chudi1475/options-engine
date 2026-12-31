"""The 'ET assumed' hint must echo the time that was read (#214).

Run:  python test_fill_zone_hint_time.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_fillhint_")

import sys
import unittest

import fill_journal as fj

CARDS = [{"position_id": "p1", "candidate_id": "c1", "kind": "entry",
          "symbol": "SPY", "text": "BUY SPY 640 CALL"}]


# Fills are reported at 12:00 ET so every time typed below is before the
# report: a time after it is refused (a fill cannot execute after it is told).
class ZoneHint(unittest.TestCase):
    def setUp(self):
        fj._reset_for_test()

    def test_hint_echoes_typed_time(self):
        fj.handle_message("u1", "bought 2 @ 1.35", CARDS, message_id=1,
                          now_utc="2026-12-23T17:00:00+00:00")
        r = fj.handle_message("u1", "time 10:05", CARDS, message_id=2,
                              now_utc="2026-12-23T17:01:00+00:00")
        self.assertIn("say  10:05 ct  if you meant Central", r["reply"])
        self.assertNotIn("9:47", r["reply"])

    def test_copying_the_hint_records_the_typed_clock(self):
        fj.handle_message("u1", "bought 2 @ 1.35 at 10:05", CARDS,
                          message_id=1, now_utc="2026-12-23T17:00:00+00:00")
        r1 = fj.handle_message("u1", "time 10:05", CARDS, message_id=2,
                               now_utc="2026-12-23T17:01:00+00:00")
        hint = r1["reply"].split("say  ", 1)[1].split("  if", 1)[0]
        r2 = fj.handle_message("u1", "time " + hint, CARDS, message_id=3,
                               now_utc="2026-12-23T17:02:00+00:00")
        # 10:05 CST on Dec 23 is 16:05 UTC
        self.assertEqual(r2["fill"]["executed_at_utc"],
                         "2026-12-23T16:05:00+00:00")

    def test_named_zone_has_no_hint(self):
        fj.handle_message("u1", "bought 2 @ 1.35", CARDS, message_id=1,
                          now_utc="2026-12-23T17:00:00+00:00")
        r = fj.handle_message("u1", "time 9:47 ct", CARDS, message_id=2,
                              now_utc="2026-12-23T17:01:00+00:00")
        self.assertNotIn("assumed", r["reply"])


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
