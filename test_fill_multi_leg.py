"""Two fills in one message must be asked about, not half-logged (#210).

Run:  python test_fill_multi_leg.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_fillmulti_")

import sys
import unittest

import fill_journal as fj

CARDS = [{"position_id": "p1", "candidate_id": "c1", "kind": "entry",
          "symbol": "SPY", "text": "BUY SPY 640 CALL"}]


class MultiLeg(unittest.TestCase):
    def test_two_pairs_refused(self):
        r = fj.parse_report("bought 2 @ 1.35 and 1 @ 1.20", on_day="2026-12-23")
        self.assertFalse(r["ok"])
        self.assertEqual(r["reason"], "multiple_fills")
        self.assertTrue(r["is_report"])

    def test_single_pairs_unchanged(self):
        for t, q, p in (("bought 2 @ 1.35", 2, 1.35), ("bought 3x1.35", 3, 1.35),
                        ("sold 2 @ 1.80 at 10:05", 2, 1.80),
                        ("bought 2 @ 1.35 fees 1.30", 2, 1.35),
                        ("bought 2 contracts for $1.35 each", 2, 1.35)):
            with self.subTest(t=t):
                r = fj.parse_report(t, on_day="2026-12-23")
                self.assertEqual((r["quantity"], r["price"]), (q, p))

    def test_nothing_logged(self):
        fj._reset_for_test()
        r = fj.handle_message("u1", "bought 2 @ 1.35 and 1 @ 1.20", CARDS,
                              message_id=1, now_utc="2026-12-23T15:00:00+00:00")
        self.assertEqual(r["status"], fj.INCOMPLETE)
        self.assertIsNone(r["fill"])
        self.assertIn("one per message", r["reply"])
        self.assertEqual(fj.fills("p1", "u1"), [])


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
