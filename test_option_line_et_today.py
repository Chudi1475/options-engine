"""The /calls line must label a 0DTE expiry TODAY by the ET date, not the
container's UTC date (#154).

Run:  python test_option_line_et_today.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_optline_")

import datetime as _dt
import sys
import unittest
from unittest import mock
from zoneinfo import ZoneInfo

import cards

MN = {"live_setup": {"direction": "call", "strike": 6000.0,
                     "win_rate": 71, "would_alert": True}, "price": 6001.0}


class _UtcAheadDate(_dt.date):
    """The container's date at 9pm ET: already tomorrow."""
    @classmethod
    def today(cls):
        et = _dt.datetime.now(ZoneInfo("America/New_York")).date()
        return et + _dt.timedelta(days=1)


class OptionLineEtToday(unittest.TestCase):
    def test_explicit_et_today_labels_today(self):
        d = _dt.date(2027, 3, 8)
        line = cards.option_line("SPX", MN, d, today=d)
        self.assertIn("exp TODAY", line)

    def test_default_ignores_container_date(self):
        et_today = _dt.datetime.now(ZoneInfo("America/New_York")).date()
        with mock.patch.object(cards, "date", _UtcAheadDate):
            line = cards.option_line("SPX", MN, et_today)
        self.assertIn("exp TODAY", line)

    def test_other_day_has_no_today(self):
        line = cards.option_line("SPX", MN, _dt.date(2027, 3, 9),
                                 today=_dt.date(2027, 3, 8))
        self.assertNotIn("TODAY", line)
        self.assertIn("Tue", line)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
