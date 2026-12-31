"""/closed must refuse a date before today (ET).

/closed accepted any weekday, past ones included. A typo (2020-01-02 for
2026-01-02) was stored silently, and a mistyped recent date (yesterday for
tomorrow) marked a session that really ran as closed. That moves
market_calendar.prev_trading_day, so the catch-up review and forward grading
pointed at the session before it and the real one was never graded.
/open still accepts a past date, so an old entry can be cleaned up.

    python test_closed_past_date.py
"""
import os
import tempfile

os.environ["BOT_TEST_MODE"] = "1"
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_closed_past_")

import io  # noqa: E402
import sys  # noqa: E402
import unittest  # noqa: E402
from contextlib import redirect_stdout  # noqa: E402
from datetime import date, datetime  # noqa: E402
from unittest import mock  # noqa: E402
from zoneinfo import ZoneInfo  # noqa: E402

import config  # noqa: E402
import market_calendar  # noqa: E402
import scanner  # noqa: E402

ET = ZoneInfo("America/New_York")
NOW = datetime(2026, 11, 11, 22, 0, tzinfo=ET)   # Wednesday night


class ClosedPastDate(unittest.TestCase):
    def setUp(self):
        pin = mock.patch.object(scanner, "et_now", lambda: NOW)
        pin.start()
        self.addCleanup(pin.stop)
        config.state_set("extra_closures", {})
        market_calendar.set_extra_closures({})
        self.addCleanup(market_calendar.set_extra_closures, {})
        self.svc = scanner.Service.__new__(scanner.Service)

    def closed(self, args, cmd="/closed"):
        with redirect_stdout(io.StringIO()):
            return self.svc.cmd_closed(cmd, args)

    def test_typo_year_refused(self):
        reply = self.closed("2020-01-02 typo")
        self.assertIn("in the past", reply)
        self.assertNotIn("Marked", reply)
        self.assertEqual(config.state_get("extra_closures"), {})

    def test_yesterday_refused_and_grading_unmoved(self):
        reply = self.closed("2026-11-10 storm")
        self.assertIn("in the past", reply)
        self.assertTrue(market_calendar.is_trading_day(date(2026, 11, 10)))
        early = datetime(2026, 11, 11, 9, 5, tzinfo=ET)
        self.assertEqual(scanner.learn_session_due(early), date(2026, 11, 10))
        self.assertEqual(scanner.forward_grade_session(early),
                         date(2026, 11, 10))

    def test_today_and_future_still_accepted(self):
        self.assertIn("Marked", self.closed("2026-11-11 outage"))
        self.assertIn("Marked", self.closed("2026-11-12 hurricane"))
        self.assertEqual(sorted(config.state_get("extra_closures")),
                         ["2026-11-11", "2026-11-12"])

    def test_open_still_takes_a_past_entry(self):
        config.state_set("extra_closures", {"2020-01-02": "typo"})
        reply = self.closed("2020-01-02", cmd="/open")
        self.assertNotIn("was not on", reply)
        self.assertEqual(config.state_get("extra_closures"), {})


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
