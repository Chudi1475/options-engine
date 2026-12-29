"""A fresh Service has a replay due however short the machine's uptime (#236).

time.monotonic() counts from boot, so a _last_replay that starts at 0.0
reads as "replayed just now" for the first REPLAY_EVERY_S after boot.

Run:  python test_replay_due_uptime.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_replayup_")

import sys
import unittest
from unittest import mock

import scanner


class ReplayDueOnFreshBoot(unittest.TestCase):
    def _svc(self):
        return scanner.Service(dry_run=True)

    def test_due_with_16_seconds_of_uptime(self):
        svc = self._svc()
        with mock.patch.object(scanner.time_mod, "monotonic", return_value=16.0):
            self.assertTrue(svc._replay_due())
            # and it still throttles once stamped
            self.assertFalse(svc._replay_due())

    def test_due_again_after_the_interval(self):
        svc = self._svc()
        with mock.patch.object(scanner.time_mod, "monotonic", return_value=16.0):
            svc._replay_due()
        with mock.patch.object(scanner.time_mod, "monotonic",
                               return_value=16.0 + svc.REPLAY_EVERY_S):
            self.assertTrue(svc._replay_due())


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
