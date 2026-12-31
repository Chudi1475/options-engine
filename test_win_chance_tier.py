"""The WIN CHANCE headline must tier the same way as the card footer.

A new-exits stats dict shows the new-exits win rate, but the 70/75/80/85 tier
belongs to the old-exits rate that qualified the setup (same rule as
cards._winrate_footer). A live record must say "live", not "tested".
Display only; nothing here changes which setups alert.
Run: python test_win_chance_tier.py
"""
import os; os.environ["BOT_TEST_MODE"] = "1"
import sys
import tempfile
import unittest

os.environ["DATA_DIR"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import cards  # noqa: E402


def _stats(source, win_rate, old_win_rate=None):
    return {"source": source, "win_rate": win_rate, "old_win_rate": old_win_rate,
            "trades": 46, "start": "03/26/2026", "end": "06/18/2026"}


def _footer_label(stats):
    return cards._winrate_footer(stats)


class WinChanceTier(unittest.TestCase):
    def test_new_exits_tier_uses_old_rate(self):
        st = _stats("backtest_new", 67.0, 73.0)
        line = cards._win_chance_line(st)
        self.assertNotIn("BELOW THE BAR", line)
        self.assertIn("RISKY", line)
        self.assertIn("67 of 100", line)
        # headline tier matches footer tier
        _, label = cards.tier_for(73.0)
        self.assertIn(f"Setup tier: {label}.", _footer_label(st))
        self.assertIn(label, line)

    def test_new_exits_higher_tier(self):
        st = _stats("backtest_new", 71.0, 76.0)
        line = cards._win_chance_line(st)
        self.assertIn("DECENT ODDS", line)
        self.assertNotIn("RISKY", line)
        self.assertIn("71 of 100", line)

    def test_live_says_live(self):
        line = cards._win_chance_line(_stats("live", 80.0))
        self.assertIn("80 of 100 live", line)
        self.assertNotIn("tested", line)
        self.assertIn("GOOD ODDS", line)

    def test_old_backtest_unchanged(self):
        line = cards._win_chance_line(_stats("backtest_old", 77.0))
        self.assertIn("77 of 100 tested", line)
        self.assertIn("DECENT ODDS", line)

    def test_new_exits_without_old_rate_falls_back(self):
        line = cards._win_chance_line(_stats("backtest_new", 82.0, None))
        self.assertIn("82 of 100 tested", line)
        self.assertIn("GOOD ODDS", line)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
