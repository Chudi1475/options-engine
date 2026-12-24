"""The coach's 'top' imperfection must be one the count includes (#190).

Run:  python test_coach_top_real.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
TMP = tempfile.mkdtemp(prefix="kelbot_coachtop_")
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


def run(imps):
    reply = json.dumps({"imperfections": imps, "day_summary": "",
                        "top_lesson": ""})
    with mock.patch.object(assistant, "enabled", lambda: True), \
            mock.patch.object(assistant, "cooldown_left_s", lambda: 0), \
            mock.patch.object(assistant, "deep_think", lambda *a, **k: reply), \
            mock.patch.object(coach, "gather_dossier",
                              lambda d: {"trades": [1], "sniper_candidates": [],
                                         "day_skip": None}), \
            mock.patch.object(coach, "REVIEWS", Path(TMP) / "r.jsonl"), \
            mock.patch.object(coach, "PROPOSALS", Path(TMP) / "p.jsonl"), \
            mock.patch.object(learn, "_append_lesson", lambda *a: None):
        return coach.reflect(date(2026, 12, 23))["summary"]


class CoachTopReal(unittest.TestCase):
    def test_top_skips_no_fault_item(self):
        s = run([{"what": "TSLA put played to plan", "root_cause": "none"},
                 {"what": "SPY quote lagged", "root_cause": "data"}])
        self.assertIn("Imperfections found: 1 (top: SPY quote lagged)", s)
        self.assertNotIn("played to plan", s)

    def test_only_no_fault_items(self):
        s = run([{"what": "lost on luck", "root_cause": "luck"}])
        self.assertIn("Imperfections found: 0", s)
        self.assertNotIn("top:", s)

    def test_first_real_item_still_top(self):
        s = run([{"what": "gate too tight", "root_cause": "entry_gate"}])
        self.assertIn("(top: gate too tight)", s)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
