"""The coach card must say where the top lesson actually went.

coach.reflect wrote the top lesson through learn._append_lesson and then
printed "Lesson now in the playbook: ..." no matter what happened. Two cases
made that false:

1. learn diverts a lesson that reads as a rule change ("lower the win rate
   floor ...") to the proposal registry for the owner to approve. It never
   reaches the digest, but the card said it was in the playbook.
2. The write fails (lock held, disk refused) and _append_lesson returns
   False, or it raises. The exception was swallowed and the card still said
   the lesson was in the playbook.

These run reflect end to end with a stand-in brain, so no Claude call and no
real lessons file is touched. The proposal and failure checks fail on the
build before the fix.
"""

import os as _bot_test_os  # NO TEST MAY EVER TEXT A REAL PERSON:
_bot_test_os.environ["BOT_TEST_MODE"] = "1"  # telegram.test_mode()

import json
import unittest
from datetime import date
from unittest.mock import patch

import assistant
import coach
import learn

DAY = date(2026, 12, 11)
PLAIN = "Wait for the retest before entering"
RULE = "Lower the win rate floor to 60%"


def _brain_reply(lesson):
    return json.dumps({"imperfections": [], "day_summary": "quiet day",
                       "top_lesson": lesson})


class CoachLessonLine(unittest.TestCase):

    def _reflect(self, lesson, append):
        dossier = {"trades": [{"ticker": "SPY"}], "sniper_candidates": [],
                   "day_skip": None}
        with patch.object(assistant, "enabled", return_value=True), \
                patch.object(assistant, "cooldown_left_s", return_value=0), \
                patch.object(assistant, "deep_think",
                             return_value=_brain_reply(lesson)), \
                patch.object(coach, "gather_dossier", return_value=dossier), \
                patch.object(coach, "_jl_append"), \
                patch.object(coach, "_track_proposals", return_value=[]), \
                patch.object(learn, "_append_lesson", side_effect=append):
            return coach.reflect(DAY)["summary"]

    def test_saved_lesson_says_playbook(self):
        out = self._reflect(PLAIN, lambda e: True)
        self.assertIn(f"Lesson now in the playbook: {PLAIN}", out)

    def test_rule_change_says_proposal_not_playbook(self):
        out = self._reflect(RULE, lambda e: True)
        self.assertNotIn("Lesson now in the playbook", out)
        self.assertIn("proposals list for your approval", out)
        self.assertIn(RULE, out)

    def test_failed_write_says_not_saved(self):
        out = self._reflect(PLAIN, lambda e: False)
        self.assertNotIn("Lesson now in the playbook", out)
        self.assertIn("Lesson NOT saved", out)

    def test_raising_write_says_not_saved(self):
        def boom(entry):
            raise OSError("disk full")
        out = self._reflect(PLAIN, boom)
        self.assertNotIn("Lesson now in the playbook", out)
        self.assertIn("Lesson NOT saved", out)

    def test_no_lesson_no_line(self):
        out = self._reflect("", lambda e: True)
        self.assertNotIn("Lesson", out)


if __name__ == "__main__":
    unittest.main()
