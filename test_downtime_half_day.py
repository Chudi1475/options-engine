"""The restart downtime DM must use the day's real close (#187).

Run:  python test_downtime_half_day.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_downtime_")

import sys
import unittest
from datetime import datetime

import config
import scanner

ET = scanner.ET


def run(day, last_hm, now_hm):
    svc = scanner.Service.__new__(scanner.Service)
    svc.dry = False
    sent = []
    svc._hb_owner = lambda m: sent.append(m)
    y, mo, d = map(int, day.split("-"))
    config.state_set("heartbeat", {"day": day, "ts": datetime(
        y, mo, d, *last_hm, tzinfo=ET).isoformat()})
    svc.check_downtime_on_start(datetime(y, mo, d, *now_hm, tzinfo=ET))
    return sent


class DowntimeHalfDay(unittest.TestCase):
    def test_after_half_day_close_is_quiet(self):
        self.assertEqual(run("2026-11-27", (13, 30), (15, 0)), [])

    def test_half_day_morning_outage_still_reported(self):
        self.assertEqual(len(run("2026-11-27", (11, 0), (12, 30))), 1)

    def test_regular_day_afternoon_outage_still_reported(self):
        self.assertEqual(len(run("2026-12-23", (13, 30), (15, 0))), 1)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
