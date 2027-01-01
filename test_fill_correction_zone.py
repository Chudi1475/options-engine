"""A correction must store the clock its time was read in (#199).

Run:  python test_fill_correction_zone.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_fillzone_")

import sys
import unittest

import fill_journal as fj

CARDS = [{"position_id": "pos-1", "candidate_id": "c1", "kind": "entry",
          "symbol": "SPY", "text": "BUY SPY 640 CALL"}]


# Reported at 12:00 ET so every time typed below is before the report: a
# time after it is refused (a fill cannot execute after it is told).
def say(text, mid, minute):
    return fj.handle_message("u1", text, CARDS, message_id=mid,
                             now_utc=f"2026-12-23T17:{minute:02d}:00+00:00")


class CorrectionZone(unittest.TestCase):
    def setUp(self):
        fj._reset_for_test()

    def test_stated_zone_replaces_assumed(self):
        say("bought 2 @ 1.35 at 9:47", 1, 0)
        r = say("correction bought 2 @ 1.30 at 9:47 ct", 2, 30)
        f = r["fill"]
        self.assertEqual(f["executed_at_utc"], "2026-12-23T15:47:00+00:00")
        self.assertEqual(f["executed_at_zone"], "CT")
        self.assertTrue(fj._zone_words(f).startswith("09:47 CT"))

    def test_no_time_restated_keeps_prior_label(self):
        say("bought 2 @ 1.35 at 9:47 ct", 3, 0)
        r = say("correction bought 2 @ 1.30", 4, 30)
        self.assertEqual(r["fill"]["executed_at_zone"], "CT")
        self.assertEqual(r["fill"]["executed_at_utc"],
                         "2026-12-23T15:47:00+00:00")


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
