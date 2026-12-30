"""A malformed imperfection must not fail the coach session (#192).

Run:  python test_coach_malformed_item.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
TMP = tempfile.mkdtemp(prefix="kelbot_coachbad_")
os.environ["DATA_DIR"] = TMP

import json
import sys
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

import assistant
import coach
import learn


def run(imps, lessons):
    reply = json.dumps({"imperfections": imps, "day_summary": "ok",
                        "top_lesson": "watch the open"})
    with mock.patch.object(assistant, "enabled", lambda: True), \
            mock.patch.object(assistant, "cooldown_left_s", lambda: 0), \
            mock.patch.object(assistant, "deep_think", lambda *a, **k: reply), \
            mock.patch.object(coach, "gather_dossier",
                              lambda d: {"trades": [1], "sniper_candidates": [],
                                         "day_skip": None}), \
            mock.patch.object(coach, "REVIEWS", Path(TMP) / "r.jsonl"), \
            mock.patch.object(coach, "PROPOSALS", Path(TMP) / "p.jsonl"), \
            mock.patch.object(learn, "_append_lesson", lessons.append):
        return coach.reflect(date(2026, 12, 23))["summary"]


class CoachMalformed(unittest.TestCase):
    def test_string_item_dropped(self):
        lessons = []
        s = run(["no issues", None,
                 {"what": "SPY quote lagged", "root_cause": "data"}], lessons)
        self.assertNotIn("failed safely", s)
        self.assertIn("Imperfections found: 1", s)
        self.assertEqual(len(lessons), 1)

    def test_non_list_is_empty(self):
        s = run({"what": "x", "root_cause": "data"}, [])
        self.assertNotIn("failed safely", s)
        self.assertIn("Imperfections found: 0", s)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
