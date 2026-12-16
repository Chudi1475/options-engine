"""/health and the session-start log must show strategy_spec's report-drift check.

drift_warnings() catches a report generated under a different bracket than the
bot runs (backtest_new_rules.json at stop -70 while config runs -50), but only
strategy_spec's own command line called it, so the running bot never said so.

    python test_report_drift_health.py
"""
import os
import tempfile

os.environ["BOT_TEST_MODE"] = "1"
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_drift_health_")

import io  # noqa: E402
import sys  # noqa: E402
import unittest  # noqa: E402
from types import SimpleNamespace  # noqa: E402

import positions  # noqa: E402
import scanner  # noqa: E402
import strategy_spec  # noqa: E402

WARN = ("reports/backtest_new_rules.json was generated with stop -70 but "
        "config.py now runs -50: every stat quoted from that report describes "
        "a bracket the bot no longer trades")


def fake_spec(warns):
    return lambda: SimpleNamespace(drift_warnings=lambda: list(warns))


def health(svc_patch=None):
    svc = scanner.Service.__new__(scanner.Service)
    svc._last_feed_ok = None
    svc.book = positions.PositionBook.__new__(positions.PositionBook)
    svc.book.positions = []
    svc._brain_status = lambda: "test"
    svc._next_closure_line = lambda d: "test"
    svc.live_gate_lines = lambda: []
    return svc.health_text()


class ReportDriftHealth(unittest.TestCase):
    def setUp(self):
        self.saved = strategy_spec.get

    def tearDown(self):
        strategy_spec.get = self.saved

    def test_drift_is_in_health(self):
        strategy_spec.get = fake_spec([WARN])
        text = health()
        self.assertIn("Report drift: " + WARN, text)

    def test_clean_reports_say_so(self):
        strategy_spec.get = fake_spec([])
        self.assertIn("Report drift: none", health())

    def test_a_broken_check_never_breaks_health(self):
        def boom():
            raise RuntimeError("report unreadable")
        strategy_spec.get = boom
        self.assertIn("Report drift: cannot be checked (report unreadable)",
                      health())

    def test_startup_prints_only_real_warnings(self):
        src = open(scanner.__file__, encoding="utf-8").read()
        run = src[src.index("    def run_session(self"):]
        run = run[:run.index("self.morning_report(now)")]
        self.assertIn("self.report_drift_lines()", run,
                      "run_session() should log drift before the morning report")


if __name__ == "__main__":
    r = unittest.main(exit=False, verbosity=1).result
    sys.exit(0 if r.wasSuccessful() else 1)
