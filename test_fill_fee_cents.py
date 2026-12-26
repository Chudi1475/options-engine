"""Fees in cents or as '.65' must be read at their real size (#206).

Run:  python test_fill_fee_cents.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_fillfee_")

import sys
import unittest

import fill_journal as fj


def fees(text):
    return fj.parse_report(text, on_day="2026-12-23")["fees"]


class FeeCents(unittest.TestCase):
    def test_cents_and_leading_dot(self):
        for t in ("bought 2 @ 1.35 fees 65c", "bought 2 @ 1.35 fees 65 cents",
                  "bought 2 @ 1.35 fee .65", "bought 2 @ 1.35 fees 65\u00a2"):
            with self.subTest(t=t):
                self.assertAlmostEqual(fees(t), 0.65)

    def test_dollar_fees_unchanged(self):
        self.assertAlmostEqual(fees("bought 2 @ 1.35 comm 1.30"), 1.30)
        self.assertAlmostEqual(fees("bought 2 @ 1.35 fees: $1.30"), 1.30)

    def test_price_untouched_by_fee_text(self):
        r = fj.parse_report("bought 2 @ 1.35 fees 65c", on_day="2026-12-23")
        self.assertEqual((r["quantity"], r["price"]), (2, 1.35))

    def test_row_fees_cents(self):
        fj._reset_for_test()
        cards = [{"position_id": "p1", "candidate_id": "c1", "kind": "entry",
                  "symbol": "SPY", "text": "BUY SPY 640 CALL"}]
        r = fj.handle_message("u1", "bought 2 @ 1.35 fees 65c", cards,
                              message_id=1, now_utc="2026-12-23T15:00:00+00:00")
        self.assertEqual(r["fill"]["fees_cents"], 65)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
