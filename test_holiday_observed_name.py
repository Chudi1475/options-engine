"""A closure on an observed day says so in the holiday card (#250).

Run:  python test_holiday_observed_name.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_observed_")

import sys
import unittest
from datetime import date

import cards
import market_calendar as mc


def card_line(today):
    closures = mc.upcoming_closures(today)
    return cards.holiday_card(closures, today,
                              mc.next_trading_day(today)).split("\n")[2]


class ObservedName(unittest.TestCase):
    def test_christmas_observed_friday(self):
        # 2027: Christmas is a Saturday, the market shuts Fri Dec 24
        line = card_line(date(2027, 12, 23))
        self.assertIn("Christmas Day (observed, the holiday itself falls "
                      "on Saturday)", line)

    def test_independence_day_observed_monday(self):
        line = card_line(date(2027, 7, 2))
        self.assertTrue(line.startswith("Monday is Independence Day (observed, "
                                        "the holiday itself falls on Sunday)"))

    def test_holiday_on_its_own_date_is_unchanged(self):
        self.assertEqual(card_line(date(2026, 12, 31)),
                         "Tomorrow is New Year's Day. The market is closed, "
                         "so no trades will be sent.")
        self.assertEqual(mc.display_name(date(2026, 12, 25), "Christmas Day"),
                         "Christmas Day")

    def test_floating_and_unknown_names_untouched(self):
        self.assertEqual(mc.display_name(date(2027, 1, 18),
                                         "Martin Luther King Jr. Day"),
                         "Martin Luther King Jr. Day")
        self.assertEqual(mc.display_name(date(2026, 10, 29), "hurricane"),
                         "hurricane")

    def test_health_next_closure_line(self):
        import scanner
        self.assertEqual(
            scanner.Service._next_closure_line(date(2027, 12, 1)),
            "Christmas Day (observed, the holiday itself falls on Saturday) "
            "on Fri Dec 24")
        self.assertEqual(scanner.Service._next_closure_line(date(2026, 12, 29)),
                         "New Year's Day on Fri Jan 1")

    def test_dates_themselves_do_not_move(self):
        self.assertEqual(mc.holiday_name(date(2027, 12, 24)), "Christmas Day")
        self.assertFalse(mc.is_trading_day(date(2027, 12, 24)))


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
