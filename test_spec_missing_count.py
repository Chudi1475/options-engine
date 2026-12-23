"""A SNIPER record without a trade count must not print 'None' (#166).

Run:  python test_spec_missing_count.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_speccount_")

import dataclasses
import sys
import unittest

import strategy_spec as ss

BASIS = "out-of-sample replays"


def spec_with(**kw):
    return dataclasses.replace(ss.get(), sniper=ss.Measured(basis=BASIS, **kw))


def texts(spec):
    return [spec.sniper_card_txt(), spec.sniper_record_txt(),
            spec.sniper_replays_txt(), spec.sniper.record()]


class MissingCount(unittest.TestCase):
    def test_no_count_no_none(self):
        for t in texts(spec_with(win_rate=83.3)):
            self.assertNotIn("None", t)
            self.assertIn("83", t)

    def test_float_counts_render_as_whole_numbers(self):
        card = spec_with(win_rate=83.3, trades=48.0, wins=40.0).sniper_card_txt()
        self.assertIn("40 of 48", card)
        self.assertNotIn(".0", card)

    def test_zero_wins_still_shown(self):
        self.assertIn("0 of 12", spec_with(win_rate=0.0, trades=12, wins=0)
                      .sniper_card_txt())

    def test_live_report_text_unchanged_shape(self):
        sp = ss.get()
        if sp.sniper and sp.sniper.trades:
            n = str(int(sp.sniper.trades))
            self.assertIn(f"over {n} ", sp.sniper_record_txt())
            self.assertIn(f"on {n} ", sp.sniper_replays_txt())


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
