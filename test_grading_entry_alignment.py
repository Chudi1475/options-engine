"""A live alert fires between bar boundaries, and it still has to be graded.

`grading_contract.evaluate_bars` expected its first bar to be stamped at the
entry time itself. A live alert fires at 14:10:21 and the first whole 5 minute
bar after it opens at 14:15:00, so every real row was called a path gap, used
zero bars and came back `missing`. The nightly forward grader ran 270 passes
from 2026-09-15 to 2026-11-13 and graded 0 rows; each row sat as missing data
until it aged out of the download window and was retired ungraded. The bot's
own record of its sniper setups stopped learning the day this shipped.

The first three checks fail on that build. The rest pin what must not move:
a real hole in the bars is still a gap, and a partial entry bar still proves
nothing.
"""

import os as _bot_test_os  # NO TEST MAY EVER TEXT A REAL PERSON:
_bot_test_os.environ["BOT_TEST_MODE"] = "1"  # telegram.test_mode()

import unittest
from datetime import datetime, timedelta, timezone

import grading_contract as g

UTC = timezone.utc
HORIZON = datetime(2026, 11, 13, 21, 0, tzinfo=UTC)          # 16:00 ET


def _bars(first, last_open, px=100.0, moves=None):
    out, at = [], first
    while at <= last_open:
        o, h, l, c = (moves or {}).get(at, (px, px + 0.1, px - 0.1, px))
        out.append(dict(at=at, open=o, high=h, low=l, close=c))
        at += timedelta(minutes=5)
    return out


def _grade(entry_at, bars, direction="BUY", stop=99.0, target=100.4):
    return g.evaluate_bars(entry=100.0, stop=stop, direction=direction,
                           targets={"t04": target}, bars=bars,
                           entry_at=entry_at, horizon_at=HORIZON)


class ALiveAlertIsGraded(unittest.TestCase):
    ENTRY = datetime(2026, 11, 13, 19, 10, 21, tzinfo=UTC)   # 14:10:21 ET
    FIRST = datetime(2026, 11, 13, 19, 15, tzinfo=UTC)
    LAST = datetime(2026, 11, 13, 20, 55, tzinfo=UTC)

    def test_an_alert_between_boundaries_is_not_a_gap(self):
        r = _grade(self.ENTRY, _bars(self.FIRST, self.LAST))
        self.assertFalse(r["path_gap"])
        self.assertGreater(r["bar_count"], 0)
        self.assertNotEqual(r["terminal"], "missing")

    def test_a_target_after_a_mid_bar_entry_is_a_win(self):
        hit_at = datetime(2026, 11, 13, 19, 30, tzinfo=UTC)
        r = _grade(self.ENTRY, _bars(self.FIRST, self.LAST, moves={
            hit_at: (100.0, 100.6, 99.9, 100.5)}))
        self.assertEqual(r["terminal"], "target")
        self.assertIs(r["hit"]["t04"], True)
        self.assertAlmostEqual(r["returns_r"]["t04"], 0.4, places=9)

    def test_a_stop_after_a_mid_bar_entry_is_a_loss(self):
        hit_at = datetime(2026, 11, 13, 19, 35, tzinfo=UTC)
        r = _grade(self.ENTRY, _bars(self.FIRST, self.LAST, moves={
            hit_at: (100.0, 100.1, 98.9, 99.0)}))
        self.assertEqual(r["terminal"], "stop")
        self.assertIs(r["hit"]["t04"], False)
        self.assertAlmostEqual(r["returns_r"]["t04"], -1.0, places=9)

    def test_an_entry_on_the_boundary_still_grades_from_that_bar(self):
        on = datetime(2026, 11, 13, 19, 10, tzinfo=UTC)
        r = _grade(on, _bars(on, self.LAST))
        self.assertFalse(r["path_gap"])
        self.assertEqual(r["terminal"], "horizon")

    def test_the_partial_entry_bar_still_proves_nothing(self):
        # the 14:10 bar contains the entry second; a target printed inside it
        # may have come before the alert, so it cannot count
        partial = datetime(2026, 11, 13, 19, 10, tzinfo=UTC)
        r = _grade(self.ENTRY, _bars(partial, self.LAST, moves={
            partial: (100.0, 101.0, 99.9, 100.0)}))
        self.assertIsNone(r["hit"]["t04"])
        self.assertEqual(r["terminal"], "horizon")

    def test_a_missing_first_bar_is_still_a_gap(self):
        late = self.FIRST + timedelta(minutes=5)
        r = _grade(self.ENTRY, _bars(late, self.LAST))
        self.assertTrue(r["path_gap"])
        self.assertEqual(r["terminal"], "missing")

    def test_a_hole_in_the_middle_is_still_a_gap(self):
        bars = [b for b in _bars(self.FIRST, self.LAST)
                if b["at"] != datetime(2026, 11, 13, 19, 45, tzinfo=UTC)]
        r = _grade(self.ENTRY, bars)
        self.assertTrue(r["path_gap"])
        self.assertFalse(r["measurement_complete"])


if __name__ == "__main__":
    unittest.main()
