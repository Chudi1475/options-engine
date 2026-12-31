"""A multi-day closure is announced once, not again on each closed day, and
the card names every day of it.

Before: the holiday-day path keyed the notice on today's closure alone and had
no time gate, so a two-day /closed closure announced the Friday before was
re-broadcast at 00:00 ET on Monday and again on Tuesday, and the eve card read
"Monday are hurricane and hurricane".

Run:  python test_holiday_closure_rebroadcast.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_holrebcast_")

import io
import sys
import unittest
from contextlib import redirect_stdout
from datetime import date, datetime
from zoneinfo import ZoneInfo

import cards
import config
import market_calendar as mc
import scanner

ET = ZoneInfo("America/New_York")
MON, TUE, WED = date(2026, 10, 26), date(2026, 10, 27), date(2026, 10, 28)


class HolidayClosureRebroadcast(unittest.TestCase):
    def setUp(self):
        for k in ("holiday_notice_sent", "holiday_notice_tries"):
            config.state_set(k, None)
        self.svc = scanner.Service.__new__(scanner.Service)
        self.svc.dry = False
        self.sent = []
        self.svc.notify = lambda text: self.sent.append((self.at, text)) or []
        mc.set_extra_closures({str(MON): "hurricane", str(TUE): "hurricane"})

    def tearDown(self):
        mc.set_extra_closures({})

    def _tick(self, *args):
        self.at = datetime(*args, tzinfo=ET)
        with redirect_stdout(io.StringIO()):
            self.svc.maybe_holiday_notice(self.at)

    def test_announced_once_across_the_closure(self):
        self._tick(2026, 10, 23, 17, 30)      # Friday eve
        self._tick(2026, 10, 24, 12, 0)       # Saturday
        self._tick(2026, 10, 26, 0, 0, 30)    # Monday just after midnight
        self._tick(2026, 10, 26, 9, 0)        # Monday morning
        self._tick(2026, 10, 27, 0, 0, 30)    # Tuesday just after midnight
        self._tick(2026, 10, 27, 9, 0)        # Tuesday morning
        self.assertEqual(len(self.sent), 1, [t for _, t in self.sent])

    def test_unannounced_closure_waits_for_morning(self):
        # bot was down through Friday evening: Monday says so, but not at
        # midnight, and Tuesday does not repeat it
        self._tick(2026, 10, 26, 0, 0, 30)
        self.assertEqual(self.sent, [])
        self._tick(2026, 10, 26, 7, 0)
        self.assertEqual(len(self.sent), 1)
        self.assertIn("Today and tomorrow are hurricane.", self.sent[0][1])
        self._tick(2026, 10, 27, 9, 0)
        self.assertEqual(len(self.sent), 1)

    def test_extended_closure_is_still_news(self):
        # Friday announces Monday only; the owner adds Tuesday on Monday
        mc.set_extra_closures({str(MON): "hurricane"})
        self._tick(2026, 10, 23, 17, 30)
        mc.set_extra_closures({str(MON): "hurricane", str(TUE): "hurricane"})
        self._tick(2026, 10, 26, 9, 0)
        self._tick(2026, 10, 27, 9, 0)
        self.assertEqual(len(self.sent), 2, [t for _, t in self.sent])
        self.assertIn("Back at it Wednesday.", self.sent[1][1])

    def test_card_names_each_day(self):
        card = cards.holiday_card([(MON, "hurricane"), (TUE, "hurricane")],
                                  date(2026, 10, 23), WED)
        self.assertTrue(card.startswith("📅 NO TRADING MONDAY AND TUESDAY"), card)
        self.assertIn("Monday and Tuesday are hurricane.", card)
        mixed = cards.holiday_card([(MON, "hurricane"), (TUE, "power outage")],
                                   date(2026, 10, 23), WED)
        self.assertIn("Monday is hurricane and Tuesday is power outage.", mixed)

    def test_single_day_card_unchanged(self):
        card = cards.holiday_card([(date(2026, 9, 7), "Labor Day")],
                                  date(2026, 9, 4), date(2026, 9, 8))
        self.assertEqual(card.split("\n")[0], "📅 NO TRADING MONDAY")
        self.assertIn("Monday is Labor Day. The market is closed", card)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
