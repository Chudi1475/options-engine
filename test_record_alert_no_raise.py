"""record_alert never raises on a failed write (issue #118).

It ran between book.add and notify_intent in open_position with a raw
open("a"), so an OSError on alerts_sent.jsonl (disk full, permissions, a path
that is not a file) stopped the entry card after the position was opened.
"""
import contextlib
import io
import json
import os
import sys
import tempfile
import types
import unittest
from datetime import datetime

os.environ["BOT_TEST_MODE"] = "1"
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_ralert_")

import config   # noqa: E402
import scanner  # noqa: E402

SETUP = types.SimpleNamespace(ticker="SPY", direction="call", strike=640,
                              spot=639.5, mom_pct=0.3)
NOW = datetime(2026, 12, 17, 10, 5)


class RecordAlertNoRaise(unittest.TestCase):
    def setUp(self):
        p = config.ALERTS_JSONL
        if p.is_dir():
            p.rmdir()
        elif p.exists():
            p.unlink()

    def test_row_format_unchanged(self):
        scanner.record_alert(SETUP, NOW, {"win_rate": 78.3})
        rows = [json.loads(x) for x in
                config.ALERTS_JSONL.read_text().splitlines()]
        self.assertEqual(rows, [{"date": "2026-12-17", "time": "10:05:00",
                                 "ticker": "SPY", "direction": "call",
                                 "strike": 640, "spot": 639.5,
                                 "mom_pct": 0.3, "win_rate": 78.3}])

    def test_failed_write_does_not_raise(self):
        config.ALERTS_JSONL.mkdir(parents=True)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            scanner.record_alert(SETUP, NOW, None)
        self.assertIn("legacy alert log row not saved", buf.getvalue())

    def test_entry_path_logs_before_notifying(self):
        import inspect
        src = inspect.getsource(scanner.Service.open_position)
        self.assertLess(src.index("record_alert(setup, now, display)"),
                        src.index("self.notify_intent(card, intent)"))


if __name__ == "__main__":
    r = unittest.main(exit=False, verbosity=1).result
    sys.exit(0 if r.wasSuccessful() else 1)
