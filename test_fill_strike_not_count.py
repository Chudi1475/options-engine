"""A strike written next to a ticker is never journaled as the count (#196).

Run:  python test_fill_strike_not_count.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_strike_qty_")

import sys
import unittest

import fill_journal as fj


def q(text):
    r = fj.parse_report(text)
    return r["ok"], r["quantity"], r["price"], r["reason"]


class StrikeNotCount(unittest.TestCase):
    def test_no_count_is_asked_not_guessed(self):
        for text in ("bought SPY 640 @ 1.35", "sold SPY 640 for 1.80",
                     "bought spy 640 for 1.35", "bought TSLA 400 @ 2.1"):
            with self.subTest(text=text):
                ok, qty, _price, reason = q(text)
                self.assertFalse(ok)
                self.assertIsNone(qty)
                self.assertEqual(reason, "strike_not_count")

    def test_count_before_the_ticker_is_the_quantity(self):
        self.assertEqual(q("bought 2 SPY 640 @ 1.35")[:3], (True, 2, 1.35))
        self.assertEqual(q("bought 3x SPY 640 @ 1.35")[:3], (True, 3, 1.35))
        self.assertEqual(q("sold 2 contracts of TSLA 400 @ 2.5")[:3],
                         (True, 2, 2.5))

    def test_phrasings_that_already_worked_still_do(self):
        for text, want in (("bought SPY 640 call 2 @ 1.35", 2),
                           ("SPY 640 x2 @ 1.80", 2), ("qcom 2 @ 1.35", 2),
                           ("correction: entry was 2 @ 1.41", 2),
                           ("sold 2 at 1.80", 2), ("sold 1 of 2 @ 2.10", 1),
                           ("took profit on 2 at 2.10", 2)):
            with self.subTest(text=text):
                self.assertEqual(q(text)[:2], (True, want))

    def test_the_reply_asks_for_the_count(self):
        cands = [{"position_id": "p1", "candidate_id": "c1", "kind": "entry",
                  "symbol": "SPY", "text": "BUY SPY 640 CALL"}]
        r = fj.handle_message("u", "bought SPY 640 @ 1.35", cands,
                              message_id=1, now_utc="2026-12-23T15:00:00+00:00")
        self.assertEqual(r["status"], fj.INCOMPLETE)
        self.assertIn("looks like the strike", r["reply"])
        self.assertEqual(fj.open_quantity("p1", "u"), 0)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
