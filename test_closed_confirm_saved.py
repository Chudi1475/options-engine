"""/closed and /open must not confirm a change state.json never saved (#138).

Run:  python test_closed_confirm_saved.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_closed_")

import io
import sys
import unittest
from contextlib import redirect_stdout
from datetime import datetime
from unittest import mock
from zoneinfo import ZoneInfo

import config
import market_calendar
from scanner import Service

DAY = "2027-03-10"   # an ordinary Wednesday


_REAL_LOAD = config.load_state


def _unreadable(*a, **k):
    """The strict read a writer does fails; a plain read still works."""
    if k.get("strict"):
        raise config._StateUnavailable("simulated unreadable state.json")
    return _REAL_LOAD(*a, **k)


class ClosedConfirmSaved(unittest.TestCase):
    def setUp(self):
        self.svc = Service.__new__(Service)
        # /closed refuses past days: pin "today" before DAY so this test
        # does not start failing once 2027-03-10 has gone by
        pin = mock.patch("scanner.et_now", lambda: datetime(
            2027, 3, 1, 10, 0, tzinfo=ZoneInfo("America/New_York")))
        pin.start()
        self.addCleanup(pin.stop)
        config.state_set("extra_closures", {})
        market_calendar.set_extra_closures({})

    def _run(self, cmd, args, broken=False):
        buf = io.StringIO()
        with redirect_stdout(buf):
            if broken:
                with mock.patch.object(config, "load_state", _unreadable):
                    return self.svc.cmd_closed(cmd, args)
            return self.svc.cmd_closed(cmd, args)

    def test_state_set_reports_result(self):
        self.assertTrue(config.state_set("t_key", 1))
        with mock.patch.object(config, "load_state", _unreadable), \
                redirect_stdout(io.StringIO()):
            self.assertFalse(config.state_set("t_key", 2))

    def test_closed_not_saved_says_so(self):
        msg = self._run("/closed", f"{DAY} hurricane", broken=True)
        self.assertNotIn("Marked", msg)
        self.assertIn("NOT marked closed", msg)
        self.assertEqual(config.state_get("extra_closures", {}), {})

    def test_open_not_saved_says_so(self):
        self._run("/closed", f"{DAY} hurricane")
        msg = self._run("/open", DAY, broken=True)
        self.assertNotIn("normal session", msg)
        self.assertIn("still marked closed", msg)

    def test_happy_path_unchanged(self):
        self.assertIn("Marked", self._run("/closed", f"{DAY} hurricane"))
        self.assertIn("normal session", self._run("/open", DAY))


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
