"""A catch-up review after the next morning's card must still see the session ran.

maybe_learn skips a no-position session as an outage unless morning_sent equals
that session's date. morning_sent holds one day, and the next morning's card
(9:00 ET premarket) overwrites it, so a bot that died Tuesday evening before
its random review minute and came back Wednesday after 9:00 skipped Tuesday's
review as "the bot was likely down that session". morning_report now also logs
the day in a short morning_sent_days list that maybe_learn accepts.

    python test_learn_morning_days.py
"""
import os
import tempfile

os.environ["BOT_TEST_MODE"] = "1"
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_learn_morning_days_")

import sys  # noqa: E402
import unittest  # noqa: E402
from datetime import datetime  # noqa: E402
from unittest.mock import Mock, patch  # noqa: E402
from zoneinfo import ZoneInfo  # noqa: E402

import config  # noqa: E402
import learn  # noqa: E402
import risk_gate  # noqa: E402
import scanner  # noqa: E402

ET = ZoneInfo("America/New_York")


def make_service():
    svc = scanner.Service(dry_run=False)
    svc.notify = Mock()
    svc._hb_owner = Mock()
    svc._sniper_line = lambda: None
    svc._morning_news_lines = lambda: []
    svc.book = Mock(for_date=lambda d: [])  # a picky day: no positions
    return svc


def morning(svc, now):
    with patch.object(risk_gate, "risk_mode",
                      return_value=("green", "calm")):
        svc.morning_report(now, include_gap=False, premarket=True)


class LearnMorningDays(unittest.TestCase):
    def setUp(self):
        for k in ("morning_sent", "morning_sent_days", "learn_sent",
                  "risk_auto", "morning_tries", "learn_tries"):
            config.state_set(k, None)
        self.svc = make_service()

    def review(self, now):
        with patch.dict(os.environ, {"LEARN_ENABLED": "true"}), \
                patch.object(learn, "run", Mock(return_value=[])) as run:
            self.svc.maybe_learn(now)
        return run

    def test_catch_up_after_next_morning_card(self):
        morning(self.svc, datetime(2026, 11, 10, 9, 0, tzinfo=ET))
        # down Tue evening, back Wed 09:05 after the next card went out
        self.svc.morning_sent_for = None
        morning(self.svc, datetime(2026, 11, 11, 9, 0, tzinfo=ET))
        self.assertEqual(config.state_get("morning_sent"), "2026-11-11")
        now = datetime(2026, 11, 11, 9, 5, tzinfo=ET)
        self.assertEqual(str(scanner.learn_session_due(now)), "2026-11-10")
        run = self.review(now)
        self.assertTrue(run.called, "Tuesday ran (its morning card went out) "
                        "but its review was skipped as an outage")

    def test_real_outage_still_skipped(self):
        # no card on Tuesday at all: still treated as an outage
        morning(self.svc, datetime(2026, 11, 11, 9, 0, tzinfo=ET))
        run = self.review(datetime(2026, 11, 11, 9, 5, tzinfo=ET))
        self.assertFalse(run.called)
        self.assertEqual(config.state_get("learn_sent"), "2026-11-10")

    def test_days_list_is_short_and_unique(self):
        for day in range(2, 21):
            scanner.Service._mark_morning_sent(f"2026-11-{day:02d}")
        scanner.Service._mark_morning_sent("2026-11-20")
        days = config.state_get("morning_sent_days")
        self.assertEqual(len(days), scanner.Service.MORNING_DAYS_KEPT)
        self.assertEqual(days[-1], "2026-11-20")
        self.assertEqual(len(set(days)), len(days))

    def test_garbage_days_value_is_ignored(self):
        config.state_set("morning_sent_days", {"bad": 1})
        self.assertFalse(scanner.Service._morning_was_sent("2026-11-10"))
        scanner.Service._mark_morning_sent("2026-11-10")
        self.assertEqual(config.state_get("morning_sent_days"), ["2026-11-10"])


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
