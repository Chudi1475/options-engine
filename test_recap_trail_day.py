"""Recap: the runner give-back / momentum-flip story names the day of a leg
that came on a later day than the alert, like the stop line does (#316).

"sold the remainder at +20% at 8:40 AM CT" for a weekly texted Monday and
trailed out Wednesday reads like a Monday clock time. It now says
"at Wed 8:40 AM CT". Same-day and undated legs are unchanged. Display only.

Run:  python test_recap_trail_day.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_trailday_")

import sys
import unittest

import positions
import recap


def trailed(reason, exit_date="2026-12-30", half=None):
    p = positions.Position(
        id="w", date="2026-12-28", time_et="10:20:00", ticker="TSLA",
        direction="put", right="P", strike=450.0, expiry="2027-01-08",
        entry_mid=5.0, entry_source="quote", stop_pct=-50)
    p.state, p.final_pnl_pct = "closed", 30.0
    p.half_exit = ({"date": "2026-12-29", "time": "11:00:00", "pct": 40.0}
                   if half is None else half)
    p.final_exit = {"time": "09:40:00", "pct": 20.0, "reason": reason}
    if exit_date is not None:
        p.final_exit["date"] = exit_date
    return p


REASONS = ("runner give-back", "momentum flip")


class TrailDay(unittest.TestCase):
    def story(self, p):
        return recap.position_story(p)[1]

    def test_later_day_legs_name_the_day(self):
        for r in REASONS:
            s = self.story(trailed(r))
            self.assertIn("We banked HALF at +40% at Tue 10:00 AM CT, let the "
                          "rest RUN, and sold the remainder at +20% at "
                          "Wed 8:40 AM CT", s, r)

    def test_same_day_unchanged(self):
        for r in REASONS:
            s = self.story(trailed(r, "2026-12-28",
                                   {"date": "2026-12-28", "time": "11:00:00",
                                    "pct": 40.0}))
            self.assertIn("at +40% at 10:00 AM CT, let the rest RUN, and sold "
                          "the remainder at +20% at 8:40 AM CT", s, r)
            self.assertNotIn("Mon", s, r)

    def test_undated_unchanged(self):
        for r in REASONS:
            s = self.story(trailed(r, None, {"time": "11:00:00", "pct": 40.0}))
            self.assertIn("at +40% at 10:00 AM CT, let the rest RUN, and sold "
                          "the remainder at +20% at 8:40 AM CT", s, r)

    def test_half_without_time_uses_exit_leg(self):
        s = self.story(trailed("momentum flip", half={"pct": 40.0}))
        self.assertIn("at +40% at Wed 8:40 AM CT, let the rest RUN", s)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
