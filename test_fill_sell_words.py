"""Take-profit wording must journal as a sell, not a buy (#197).

Run:  python test_fill_sell_words.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_fillsell_")

import sys
import unittest

import fill_journal as fj

ENTRY = [{"position_id": "pos-1", "candidate_id": "c1", "kind": "entry",
          "symbol": "SPY", "text": "BUY SPY 640 CALL"}]


class SellWords(unittest.TestCase):
    def test_parse_reads_sell(self):
        for t in ("trimmed 1 @ 2.10", "took profit 2 @ 2.10",
                  "cashed 1 @ 2.10", "stopped 2 @ 0.60", "banked 1 @ 2.10",
                  "trim 1 @ 2.10"):
            with self.subTest(t=t):
                self.assertEqual(fj.parse_report(t)["action"], fj.SELL)

    def test_buys_unchanged(self):
        for t in ("bought 2 @ 1.35", "bought 2 @ 1.35 for profit",
                  "added 1 @ 1.20"):
            with self.subTest(t=t):
                self.assertEqual(fj.parse_report(t)["action"], fj.BUY)

    def test_reply_to_entry_card_journals_sell(self):
        fj.handle_message("u1", "bought 2 @ 1.35", ENTRY, message_id=1,
                          now_utc="2026-12-23T15:00:00+00:00")
        r = fj.handle_message("u1", "trimmed 1 @ 2.10", ENTRY, message_id=2,
                              now_utc="2026-12-23T15:30:00+00:00")
        self.assertIsNotNone(r["fill"], r)
        self.assertEqual(r["fill"]["buy_or_sell"], fj.SELL)
        self.assertEqual(fj.open_quantity("pos-1", "u1"), 1)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
