"""Trade size: a full stop-out costs 3% of the account, not 1%.

Owner decision 2026-11-13, issue #11, "switch to larger trades and not small".
He chose 3%. A same-direction trade already open still gets half size, so the
correlated risk moves with it, 1.5%.

Scope, pinned here on purpose: this is the SIZE suggested on the card. It never
decides whether a setup alerts, so the win-rate floor and the allow-list are
checked unchanged below.

Every check that names 3% or 1.5% fails on the build that sized at 1%.
"""

import os as _bot_test_os  # NO TEST MAY EVER TEXT A REAL PERSON:
_bot_test_os.environ["BOT_TEST_MODE"] = "1"  # telegram.test_mode()
# the default is under test, not whatever a shell or .env happens to set
_bot_test_os.environ.pop("RISK_PER_TRADE_PCT", None)
_bot_test_os.environ.pop("CORRELATED_RISK_PCT", None)

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import config

config.DATA_DIR = Path(tempfile.mkdtemp(prefix="kelbot_size_"))

import cards  # noqa: E402


class TradeSize(unittest.TestCase):

    def test_a_full_stop_out_costs_three_percent(self):
        self.assertEqual(config.RISK_PER_TRADE_PCT, 3.0)

    def test_correlated_trades_stay_half_size(self):
        self.assertEqual(config.CORRELATED_RISK_PCT, 1.5)
        self.assertAlmostEqual(config.CORRELATED_RISK_PCT * 2,
                               config.RISK_PER_TRADE_PCT, places=9)

    def test_the_position_is_risk_over_stop(self):
        # whatever the live stop is, a full stop-out costs exactly the risk
        alloc = config.suggested_alloc_pct(config.RISK_PER_TRADE_PCT)
        self.assertAlmostEqual(alloc * abs(config.STOP_PCT) / 100.0, 3.0,
                               places=9)

    def test_the_card_sizes_three_times_bigger(self):
        # $10,000 account, -50 stop, a $2.00 contract ($200 each)
        with patch.object(config, "account_value", lambda: 10_000.0), \
             patch.object(config, "STOP_PCT", -50.0):
            lines, dollars = cards.size_lines(config.RISK_PER_TRADE_PCT,
                                              2.00, False)
        self.assertAlmostEqual(dollars, 600.0, places=6)  # 6% of $10,000
        self.assertIn("≈ 3 contracts", lines[0])
        self.assertIn("risking 3% if stopped", lines[0])

    def test_the_old_size_was_a_third_of_this(self):
        with patch.object(config, "account_value", lambda: 10_000.0), \
             patch.object(config, "STOP_PCT", -50.0):
            _, old = cards.size_lines(1.0, 2.00, False)
            _, new = cards.size_lines(config.RISK_PER_TRADE_PCT, 2.00, False)
        self.assertAlmostEqual(new, old * 3, places=6)

    def test_the_owner_can_still_move_it_from_the_env(self):
        with patch.dict(_bot_test_os.environ, {"RISK_PER_TRADE_PCT": "2"}):
            self.assertEqual(config._f("RISK_PER_TRADE_PCT", 3.0), 2.0)

    def test_size_does_not_touch_the_entry_gate(self):
        import live_params
        self.assertEqual(config.MIN_WINRATE, 70.0)
        self.assertEqual(sorted(live_params.DEFAULT_ALLOWED_SETUPS),
                         ["QCOM:call", "SPX:call", "SPY:call", "TSLA:put"])


if __name__ == "__main__":
    unittest.main()
