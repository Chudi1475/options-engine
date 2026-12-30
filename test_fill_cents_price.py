"""A price written in cents must not be journaled as dollars (#201).

Run:  python test_fill_cents_price.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_fillcents_")

import sys
import unittest

import fill_journal as fj


def price(text):
    r = fj.parse_report(text, on_day="2026-12-23")
    return r["price"] if r["ok"] else None


class CentsPrice(unittest.TestCase):
    def test_cents_units(self):
        for t in ("sold 2 @ 95c", "sold 2 @ 95 cents", "sold 2 @ 95\u00a2",
                  "sold 2 @ 95c, fees 1.30"):
            with self.subTest(t=t):
                self.assertAlmostEqual(price(t), 0.95)

    def test_dollar_prices_unchanged(self):
        for t, want in (("bought 2 @ 1.35", 1.35), ("sold 1 @ 1.35 each", 1.35),
                        ("sold 2 @ 1.35 calls", 1.35),
                        ("bought 2 @ 1.35 contracts", 1.35)):
            with self.subTest(t=t):
                self.assertAlmostEqual(price(t), want)

    def test_premium_cents_on_the_row(self):
        fj._reset_for_test()
        cards = [{"position_id": "p1", "candidate_id": "c1", "kind": "entry",
                  "symbol": "SPY", "text": "BUY SPY 640 CALL"}]
        r = fj.handle_message("u1", "bought 2 @ 95c", cards, message_id=1,
                              now_utc="2026-12-23T15:00:00+00:00")
        self.assertEqual(r["fill"]["premium_cents"], 2 * 9500)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
