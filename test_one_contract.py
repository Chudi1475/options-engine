"""The one-contract exit line on every entry card.

Owner, 2026-11-14: he trades one contract at a time from a small account. Half
of one contract cannot be sold, so the card now says what one contract does:
all of it off at the first target, out at this trade's own stop, both in
dollars worked out from the entry price.

Every check fails on the build before this change, which had no such line.
"""

import os as _bot_test_os  # NO TEST MAY EVER TEXT A REAL PERSON:
_bot_test_os.environ["BOT_TEST_MODE"] = "1"  # telegram.test_mode()

import inspect
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

import config

config.DATA_DIR = Path(tempfile.mkdtemp(prefix="kelbot_onec_"))

import cards  # noqa: E402


def _pos(mid, stop=-50.0):
    return types.SimpleNamespace(entry_mid=mid, stop_pct=stop)


class OneContract(unittest.TestCase):

    def test_prices_come_from_entry_target_and_stop(self):
        with patch.object(config, "TP_HALF_PCT", 25.0):
            line = cards.one_contract_line(_pos(2.00))
        self.assertIn("limit sell on all of it at $2.50 (+25%)", line)
        self.assertIn("falls to $1.00 (-50%)", line)

    def test_it_follows_the_config_target(self):
        with patch.object(config, "TP_HALF_PCT", 40.0):
            self.assertIn("$2.80 (+40%)", cards.one_contract_line(_pos(2.00)))

    def test_it_uses_this_trades_own_stop(self):
        # a trade stamped at minus ninety keeps minus ninety
        self.assertIn("$0.20 (-90%)",
                      cards.one_contract_line(_pos(2.00, stop=-90.0)))

    def test_an_unstamped_trade_falls_back_to_the_live_stop(self):
        with patch.object(config, "STOP_PCT", -50.0):
            self.assertIn("(-50%)",
                          cards.one_contract_line(_pos(2.00, stop=None)))

    def test_no_price_no_line_and_never_a_raise(self):
        self.assertIsNone(cards.one_contract_line(_pos(0)))
        self.assertIsNone(cards.one_contract_line(_pos(None)))
        self.assertIsNone(cards.one_contract_line(object()))

    def test_the_entry_card_carries_it(self):
        src = inspect.getsource(cards.entry_card)
        self.assertIn("one_contract_line(pos)", src)

    def test_no_em_dash(self):
        line = cards.one_contract_line(_pos(1.37))
        self.assertNotIn("—", line)
        self.assertNotIn("–", line)


if __name__ == "__main__":
    unittest.main(verbosity=1)
