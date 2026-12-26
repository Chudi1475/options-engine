"""'sold 1 of 2' must journal 1 contract, not 2 (#208).

Run:  python test_fill_n_of_m.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_fillnofm_")

import sys
import unittest

import fill_journal as fj

CARDS = [{"position_id": "p1", "candidate_id": "c1", "kind": "entry",
          "symbol": "SPY", "text": "BUY SPY 640 CALL"}]


def parse(t):
    return fj.parse_report(t, on_day="2026-12-23")


class NofM(unittest.TestCase):
    def test_part_of_reads_traded_amount(self):
        for t in ("sold 1 of 2 @ 2.10", "sold 1 out of 2 @ 2.10",
                  "sold 1 of my 2 @ 2.10"):
            with self.subTest(t=t):
                r = parse(t)
                self.assertTrue(r["ok"])
                self.assertEqual((r["quantity"], r["price"]), (1, 2.10))

    def test_slash_is_asked_not_guessed(self):
        r = parse("sold 1/2 @ 2.10")
        self.assertFalse(r["ok"])
        self.assertEqual(r["reason"], "ambiguous_quantity")
        self.assertTrue(r["is_report"])

    def test_plain_unchanged(self):
        r = parse("sold 2 @ 2.10")
        self.assertEqual((r["quantity"], r["price"]), (2, 2.10))

    def test_runner_stays_open(self):
        fj._reset_for_test()
        fj.handle_message("u1", "bought 2 @ 1.35", CARDS, message_id=1,
                          now_utc="2026-12-23T15:00:00+00:00")
        fj.handle_message("u1", "sold 1 of 2 @ 2.10", CARDS, message_id=2,
                          now_utc="2026-12-23T15:20:00+00:00")
        self.assertEqual(fj.open_quantity("p1", "u1"), 1)
        r = fj.handle_message("u1", "sold 1 @ 3.00", CARDS, message_id=3,
                              now_utc="2026-12-23T15:40:00+00:00")
        self.assertEqual(r["status"], fj.ACCEPTED)
        self.assertEqual(fj.open_quantity("p1", "u1"), 0)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
