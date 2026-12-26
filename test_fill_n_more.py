"""'bought 2 more @ 1.35' must log a second buy, not be refused (#220).

Run:  python test_fill_n_more.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_fillmore_")

import sys
import unittest

import fill_journal as fj

CARDS = [{"position_id": "p1", "candidate_id": "c1", "kind": "entry",
          "symbol": "SPY", "text": "BUY SPY 640 CALL"}]


class NMore(unittest.TestCase):
    def test_parses(self):
        for t, q, p in (("bought 2 more @ 1.35", 2, 1.35),
                        ("sold 2 more @ 2.10", 2, 2.10),
                        ("bought 2 more contracts at 1.20", 2, 1.20)):
            with self.subTest(t=t):
                r = fj.parse_report(t, on_day="2026-12-23")
                self.assertTrue(r["ok"], r)
                self.assertEqual((r["quantity"], r["price"]), (q, p))
                self.assertTrue(r["explicit_more"])

    def test_plain_unchanged(self):
        r = fj.parse_report("bought 2 @ 1.35", on_day="2026-12-23")
        self.assertEqual((r["quantity"], r["price"], r["explicit_more"]),
                         (2, 1.35, False))

    def test_averaging_in_is_logged(self):
        fj._reset_for_test()
        fj.handle_message("u1", "bought 2 @ 1.35", CARDS, message_id=1,
                          now_utc="2026-12-23T15:00:00+00:00")
        # same size and price within the duplicate window: 'more' says it's real
        r = fj.handle_message("u1", "bought 2 more @ 1.35", CARDS,
                              message_id=2, now_utc="2026-12-23T15:01:00+00:00")
        self.assertEqual(r["status"], fj.ACCEPTED)
        self.assertEqual(fj.open_quantity("p1", "u1"), 4)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
