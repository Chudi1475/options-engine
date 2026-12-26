"""/fills counts only the caller's own alerts and reports (#212).

Run:  python test_fills_own_coverage.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_fillscov_")

import sys
import unittest

import event_journal
import fill_journal as fj
import scanner


def card(i):
    return [{"position_id": f"p{i}", "candidate_id": f"c{i}", "kind": "entry",
             "symbol": "SPY", "text": "BUY SPY 640 CALL"}]


class OwnCoverage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fj._reset_for_test()
        cls.a = event_journal.recipient_ref("111")
        cls.b = event_journal.recipient_ref("222")
        for i in range(3):
            fj.note_signal(f"p{i}", f"c{i}", symbol="SPY",
                           recipients=[cls.a, cls.b],
                           alerted_at_utc="2026-12-23T14:40:00+00:00")
        fj.handle_message(cls.a, "bought 2 @ 1.35", card(0), message_id=1,
                          now_utc="2026-12-23T15:00:00+00:00")
        fj.handle_message(cls.a, "bought 1 @ 1.10", card(1), message_id=2,
                          now_utc="2026-12-23T15:00:00+00:00")
        cls.svc = scanner.Service.__new__(scanner.Service)

    def test_coverage_for(self):
        self.assertEqual(fj.coverage_for(self.a),
                         {"signals": 3, "signals_reported": 2,
                          "signals_unknown": 1})
        self.assertEqual(fj.coverage_for(self.b),
                         {"signals": 3, "signals_reported": 0,
                          "signals_unknown": 3})

    def test_silent_member_sees_own_counts(self):
        text = self.svc.fills_text("222")
        self.assertIn("Signals alerted: 3. With a report: 0. No report: 3.",
                      text)

    def test_reporting_member_sees_own_counts(self):
        text = self.svc.fills_text("111")
        self.assertIn("Signals alerted: 3. With a report: 2. No report: 1.",
                      text)

    def test_group_coverage_unchanged(self):
        self.assertEqual(fj.coverage()["signals_reported"], 2)
        self.assertEqual(len(fj.unknown_signals()), 1)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
