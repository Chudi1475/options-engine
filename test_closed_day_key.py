"""/closed and /open must agree on a day however its date was typed.

date.fromisoformat takes 20261029 and 2026-W44-4 as well as 2026-10-29
(Python 3.11+). /closed stored the raw text as the key and /open looked up the
raw text, so a day closed as 20261029 could not be reopened as 2026-10-29.

    python test_closed_day_key.py
"""
import os
import tempfile

os.environ["BOT_TEST_MODE"] = "1"
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_closed_key_")

import sys  # noqa: E402
import unittest  # noqa: E402
from datetime import date, datetime  # noqa: E402
from zoneinfo import ZoneInfo  # noqa: E402

import config  # noqa: E402
import market_calendar  # noqa: E402
import scanner  # noqa: E402
import telegram  # noqa: E402

DAY = date(2026, 10, 29)   # a Thursday with no built-in holiday


class ClosedDayKey(unittest.TestCase):
    def setUp(self):
        self.saved = telegram.is_owner
        telegram.is_owner = lambda chat_id: True
        config.state_set("extra_closures", {})
        market_calendar.set_extra_closures({})
        self.svc = scanner.Service.__new__(scanner.Service)
        # /closed refuses past days, so pin "today" before DAY
        self.saved_now = scanner.et_now
        scanner.et_now = lambda: datetime(2026, 10, 1, 10, 0,
                                          tzinfo=ZoneInfo("America/New_York"))

    def tearDown(self):
        scanner.et_now = self.saved_now
        telegram.is_owner = self.saved
        config.state_set("extra_closures", {})
        market_calendar.set_extra_closures({})

    def cmd(self, c, args):
        return self.svc.run_command(c, args, "owner")

    def test_compact_date_is_stored_canonically(self):
        reply = self.cmd("/closed", "20261029 storm")
        self.assertIn("Undo with /open 2026-10-29", reply)
        self.assertEqual(config.state_get("extra_closures"), {"2026-10-29": "storm"})
        self.assertFalse(market_calendar.is_trading_day(DAY))

    def test_open_with_iso_undoes_a_compact_close(self):
        self.cmd("/closed", "20261029 storm")
        reply = self.cmd("/open", "2026-10-29")
        self.assertNotIn("was not on", reply)
        self.assertEqual(config.state_get("extra_closures"), {})
        self.assertTrue(market_calendar.is_trading_day(DAY))

    def test_week_date_form_too(self):
        self.cmd("/closed", "2026-W44-4 outage")
        self.assertEqual(config.state_get("extra_closures"), {"2026-10-29": "outage"})
        self.cmd("/open", "20261029")
        self.assertTrue(market_calendar.is_trading_day(DAY))

    def test_legacy_raw_key_can_still_be_opened(self):
        config.state_set("extra_closures", {"20261029": "storm"})
        self.svc.load_extra_closures()
        self.assertFalse(market_calendar.is_trading_day(DAY))
        reply = self.cmd("/open", "2026-10-29")
        self.assertIn("back to a normal session", reply)
        self.assertEqual(config.state_get("extra_closures"), {})

    def test_remarking_a_day_replaces_its_reason(self):
        self.cmd("/closed", "2026-10-29 storm")
        self.cmd("/closed", "20261029 power outage")
        self.assertEqual(config.state_get("extra_closures"),
                         {"2026-10-29": "power outage"})

    def test_bad_date_still_refused(self):
        self.assertIn("is not a date", self.cmd("/closed", "10/29/2026"))


if __name__ == "__main__":
    r = unittest.main(exit=False, verbosity=1).result
    sys.exit(0 if r.wasSuccessful() else 1)
