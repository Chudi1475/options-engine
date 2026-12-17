"""A failed alerts.log write no longer skips what comes after a send (#120).

log_alert ran between telegram.send and the bookkeeping that depends on the
send's result (notify's pending_sends retry queue, _deliver's per recipient
records) with a raw open("a"), so an OSError on alerts.log skipped them.
"""
import contextlib
import io
import os
import sys
import tempfile
import types
import unittest

os.environ["BOT_TEST_MODE"] = "1"
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_alog_")

import config    # noqa: E402
import scanner   # noqa: E402
import telegram  # noqa: E402


class AlertsLogNoRaise(unittest.TestCase):
    def setUp(self):
        p = config.ALERTS_LOG
        if p.is_dir():
            p.rmdir()
        elif p.exists():
            p.unlink()
        config.state_set("pending_sends", [])

    def break_log(self):
        config.ALERTS_LOG.mkdir(parents=True)   # every append must fail

    def test_log_line_format_unchanged(self):
        scanner.log_alert("hello", [])
        text = config.ALERTS_LOG.read_text()
        self.assertTrue(text.startswith("--- "))
        self.assertTrue(text.endswith(" [SENT]\nhello\n\n"))

    def test_log_alert_does_not_raise(self):
        self.break_log()
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            scanner.log_alert("STOP: SELL EVERYTHING", ["timeout"])
        self.assertIn("alerts.log line not saved", buf.getvalue())

    def test_failed_send_still_queued_when_log_fails(self):
        self.break_log()
        real_send, real_standby = telegram.send, telegram.standby
        telegram.send = lambda text: ["timeout"]
        telegram.standby = lambda: (False, "")
        try:
            svc = types.SimpleNamespace(dry=False)
            with contextlib.redirect_stdout(io.StringIO()):
                errs = scanner.Service.notify(svc, "STOP: SELL EVERYTHING")
        finally:
            telegram.send, telegram.standby = real_send, real_standby
        self.assertEqual(errs, ["timeout"])
        queued = config.state_get("pending_sends", [])
        self.assertEqual([q["text"] for q in queued],
                         ["STOP: SELL EVERYTHING"])

    def test_recap_does_not_raw_append(self):
        import inspect
        import recap
        self.assertNotIn('ALERTS_LOG.open("a"', inspect.getsource(recap))


if __name__ == "__main__":
    r = unittest.main(exit=False, verbosity=1).result
    sys.exit(0 if r.wasSuccessful() else 1)
