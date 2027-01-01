import os; os.environ["BOT_TEST_MODE"] = "1"
"""A recap that raised on every try is not marked as sent.

maybe_recap gave up after MAX_JOB_ATTEMPTS and wrote recap_sent for the day
even when every try raised inside recap.main and nothing went out. The next
recap reads recap_sent as "the last day a recap graded things" (#311), so a
carried trade that closed on the failed day was never graded by any recap.
A give-up where every try raised now writes recap_gave_up instead. A give-up
after a possible send (restart between a send and its mark) still writes
recap_sent, so nothing is reported twice.

Run: python test_recap_gave_up.py
"""
import socket
import sys
import tempfile
import unittest
from datetime import date, datetime
from unittest import mock
from zoneinfo import ZoneInfo

os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_recap_gaveup_")


def _no_network(*a, **k):
    raise OSError("network blocked in this test")


socket.create_connection = _no_network
socket.socket.connect = lambda *a, **k: _no_network()

import config  # noqa: E402
import positions  # noqa: E402
import recap  # noqa: E402
import scanner  # noqa: E402

ET = ZoneInfo("America/New_York")
MON, TUE, WED = "2026-12-21", "2026-12-22", date(2026, 12, 23)


def _at(minute):
    return datetime(2026, 12, 22, 16, minute, tzinfo=ET)


def _book():
    # a Monday weekly that closed Tuesday
    p = positions.Position(
        id="w", date=MON, time_et="10:00:00", ticker="TSLA", direction="put",
        right="P", strike=400.0, expiry="2026-12-24", entry_mid=2.00,
        entry_source="quote", paper=False)
    p.final_exit = {"date": TUE, "time": "11:00:00", "pct": 20.0,
                    "mark": 2.4, "reason": "runner give-back"}
    p.final_pnl_pct, p.state = 20.0, "closed"
    b = positions.PositionBook.__new__(positions.PositionBook)
    b.positions = [p]
    return b


class RecapGaveUp(unittest.TestCase):
    def setUp(self):
        self._state = config.STATE_FILE
        config.STATE_FILE = config.DATA_DIR / f"state_{self._testMethodName}.json"
        if config.STATE_FILE.exists():
            config.STATE_FILE.unlink()
        config.state_set("recap_sent", MON)  # Monday's recap went out
        self.svc = scanner.Service.__new__(scanner.Service)
        self.svc.dry = False
        self.calls = []

    def tearDown(self):
        config.STATE_FILE = self._state

    def _run(self, main, passes=5):
        with mock.patch.object(recap, "main", main):
            for m in range(5, 5 + passes):
                self.svc.maybe_recap(_at(m))

    def _wed_text(self):
        return "\n".join(recap.carried_lines(
            _book(), WED, config.state_get("recap_sent")))

    def test_every_try_raised_next_recap_grades_the_close(self):
        def boom(require_date=None):
            self.calls.append(require_date)
            raise RuntimeError("feed parse error")
        self._run(boom)
        self.assertEqual(len(self.calls), scanner.Service.MAX_JOB_ATTEMPTS)
        self.assertEqual(config.state_get("recap_sent"), MON)
        self.assertEqual(config.state_get("recap_gave_up"), TUE)
        text = self._wed_text()
        self.assertIn("CARRIED OVER, CLOSED ON A DAY I SENT NO RECAP:", text)
        self.assertIn("closed Tue 12/22, a day my recap did not go out", text)

    def test_gave_up_day_is_not_retried(self):
        def boom(require_date=None):
            self.calls.append(require_date)
            raise RuntimeError("feed parse error")
        self._run(boom, passes=8)
        self.assertEqual(len(self.calls), scanner.Service.MAX_JOB_ATTEMPTS)

    def test_restart_after_send_still_marks_sent(self):
        # each try "sent" and the process died before the mark: simulated by
        # clearing recap_sent after every pass, as test_pipeline does
        def sent(require_date=None):
            self.calls.append(require_date)
            return []
        with mock.patch.object(recap, "main", sent):
            for m in range(5, 8):
                self.svc.maybe_recap(_at(m))
                if m < 7:
                    config.state_set("recap_sent", None)
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(config.state_get("recap_sent"), TUE)
        self.assertIsNone(config.state_get("recap_gave_up"))
        self.assertEqual(self._wed_text(), "")

    def test_one_raise_then_a_send_lost_its_mark(self):
        tries = iter([RuntimeError("blip"), None])

        def mixed(require_date=None):
            self.calls.append(require_date)
            e = next(tries)
            if e:
                raise e
            return []
        with mock.patch.object(recap, "main", mixed):
            self.svc.maybe_recap(_at(5))          # raised
            self.svc.maybe_recap(_at(6))          # sent
            config.state_set("recap_sent", None)  # ... and lost its mark
            self.svc.maybe_recap(_at(7))          # give-up
        self.assertEqual(config.state_get("recap_sent"), TUE)
        self.assertIsNone(config.state_get("recap_gave_up"))

    def test_delivery_errors_unchanged(self):
        self._run(lambda require_date=None: ["403: blocked"], passes=2)
        self.assertEqual(config.state_get("recap_sent"), TUE)
        self.assertIsNone(config.state_get("recap_gave_up"))


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
