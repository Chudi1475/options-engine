"""Monotonic throttles run on a freshly booted host (#238).

time.monotonic() counts from boot, so a "last ran" that starts at 0.0 reads
as "just ran" until uptime passes the window.

Run:  python test_throttles_fresh_boot.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_throttle_")

import sys
import unittest
from datetime import datetime
from unittest import mock
from zoneinfo import ZoneInfo

import config
import scanner

NOW = datetime(2026, 12, 28, 10, 0, tzinfo=ZoneInfo("America/New_York"))
UPTIME = 20.0


def fresh():
    return scanner.Service(dry_run=True)


class FreshBoot(unittest.TestCase):
    def test_heartbeat_is_stamped(self):
        svc = fresh()
        with mock.patch.object(scanner.time_mod, "monotonic",
                               return_value=UPTIME):
            svc.health_stamp(NOW)
        hb = config.state_get("heartbeat")
        self.assertIsNotNone(hb)
        self.assertEqual(hb["day"], "2026-12-28")

    def test_recorder_health_row_is_written(self):
        svc = fresh()
        with mock.patch.object(scanner.time_mod, "monotonic",
                               return_value=UPTIME), \
             mock.patch.object(scanner.trade_recorder,
                               "record_health") as rec:
            svc.recorder_health(NOW)
            svc.recorder_health(NOW)        # still throttled once it ran
        self.assertEqual(rec.call_count, 1)

    def test_catalyst_refresh_starts(self):
        svc = fresh()
        svc.dry = False      # the dry/test-mode guards are not under test
        with mock.patch.object(scanner.time_mod, "monotonic",
                               return_value=UPTIME), \
             mock.patch.object(scanner.telegram, "test_mode",
                               return_value=False), \
             mock.patch.object(scanner.telegram, "may_write_shared_state",
                               return_value=True), \
             mock.patch.object(config, "news_alerts_enabled",
                               return_value=True), \
             mock.patch.object(config, "catalyst_watch_enabled",
                               return_value=True), \
             mock.patch.object(scanner.threading, "Thread") as th:
            svc.maybe_catalyst_watch(NOW)
        th.assert_called_once()
        th.return_value.start.assert_called_once()


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
