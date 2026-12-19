"""One night counts as one sighting per proposal key (issue #122).

_track_proposals built its by_key map once and never added the rows it
appended, so two imperfections sharing a proposal_key in one review were both
recorded for the same day, and the proposal escalated as "come up on 3
different days" after two.
"""
import os
import sys
import tempfile
import unittest

os.environ["BOT_TEST_MODE"] = "1"
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_coach_")

import coach  # noqa: E402

TWO_SAME = [{"proposal_key": "tighten_stop", "proposal": "Tighten the stop"},
            {"proposal_key": "tighten_stop",
             "proposal": "Tighten the stop on puts"}]


class CoachOneSightingPerDay(unittest.TestCase):
    def setUp(self):
        if coach.PROPOSALS.exists():
            coach.PROPOSALS.unlink()

    def rows(self):
        return [(r["date"], r["sightings"])
                for r in coach._jl_read(coach.PROPOSALS)]

    def test_same_key_twice_in_one_night_is_one_row(self):
        coach._track_proposals("2026-12-01", TWO_SAME)
        self.assertEqual(self.rows(), [("2026-12-01", 1)])

    def test_two_days_do_not_escalate(self):
        self.assertEqual(coach._track_proposals("2026-12-01", TWO_SAME), [])
        self.assertEqual(coach._track_proposals("2026-12-02", TWO_SAME[:1]),
                         [])
        self.assertEqual(self.rows(), [("2026-12-01", 1), ("2026-12-02", 2)])

    def test_three_days_still_escalate_once(self):
        coach._track_proposals("2026-12-01", TWO_SAME)
        coach._track_proposals("2026-12-02", TWO_SAME)
        esc = coach._track_proposals("2026-12-03", TWO_SAME)
        self.assertEqual(len(esc), 1)
        self.assertIn(f"{coach.ESCALATE_AT} different days", esc[0])
        self.assertEqual(self.rows()[-1], ("2026-12-03", 3))

    def test_different_keys_same_night_both_count(self):
        coach._track_proposals("2026-12-01", [
            {"proposal_key": "a", "proposal": "A"},
            {"proposal_key": "b", "proposal": "B"}])
        self.assertEqual(len(self.rows()), 2)


if __name__ == "__main__":
    r = unittest.main(exit=False, verbosity=1).result
    sys.exit(0 if r.wasSuccessful() else 1)
