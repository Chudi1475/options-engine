"""A fill reply's side comes from buy/sell words, never from "filled".

"filled" says an order executed, not which side. It used to sit in the buy
word list, and since the earlier word wins, "got filled on my sell, 2 @ 1.80"
was logged as a BUY. A bare "filled 2 @ 1.80" sent as a reply to a STOP card
was logged as a BUY too, adding contracts the member had just sold.
"""
import os
import sys
import tempfile
import unittest

os.environ["BOT_TEST_MODE"] = "1"
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_fillside_")

import fill_journal as fj  # noqa: E402

U1 = "aa11bb22cc33"
NOW = "2026-09-09T15:05:00+00:00"
LATER = "2026-09-09T15:40:00+00:00"


def _card(kind, mid, text):
    return {"position_id": "posA", "candidate_id": "cand_posA",
            "contract_id": "SPY260909C00640000", "symbol": "SPY",
            "kind": kind, "text": text, "state": "open",
            "message_ids": {U1: [mid]}}


ENTRY = _card("entry", 7001, "BUY CALL: SPY 640\nYour call.")
STOP = _card("exit", 7002, "STOP: SELL EVERYTHING\nYour call.")


class FillSideWords(unittest.TestCase):
    def setUp(self):
        fj._reset_for_test()

    def test_filled_on_my_sell_is_a_sale(self):
        for text in ("got filled on my sell, 2 @ 1.80",
                     "filled the sell 2 @ 1.80",
                     "sell filled 2 @ 1.80"):
            self.assertEqual(fj.parse_report(text)["action"], fj.SELL, text)

    def test_plain_buy_and_sell_words_unchanged(self):
        self.assertEqual(fj.parse_report("bought 2 @ 1.35")["action"], fj.BUY)
        self.assertEqual(fj.parse_report("sold 2 @ 1.80")["action"], fj.SELL)

    def test_bare_filled_reply_to_stop_card_closes(self):
        fj.handle_message(U1, "bought 2 @ 1.35", candidates=[ENTRY, STOP],
                          message_id=1, reply_message_id=7001, now_utc=NOW)
        self.assertEqual(fj.open_quantity("posA", U1), 2)
        d = fj.handle_message(U1, "filled 2 @ 1.80", candidates=[ENTRY, STOP],
                              message_id=2, reply_message_id=7002,
                              now_utc=LATER)
        self.assertEqual(d["fill"]["buy_or_sell"], fj.SELL, d)
        self.assertEqual(fj.open_quantity("posA", U1), 0)

    def test_bare_filled_reply_to_entry_card_opens(self):
        d = fj.handle_message(U1, "filled 2 at 1.35", candidates=[ENTRY],
                              message_id=3, reply_message_id=7001, now_utc=NOW)
        self.assertEqual(d["fill"]["buy_or_sell"], fj.BUY, d)
        self.assertEqual(fj.open_quantity("posA", U1), 2)


if __name__ == "__main__":
    r = unittest.main(exit=False, verbosity=1).result
    sys.exit(0 if r.wasSuccessful() else 1)
