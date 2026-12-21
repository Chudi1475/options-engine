"""A failed forward-ledger append must be printed, not dropped silently (#126).

Run:  python test_ledger_append_visible.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_ledger_vis_")

import io
import sys
import unittest
from contextlib import redirect_stdout
from datetime import datetime
from unittest import mock
from zoneinfo import ZoneInfo

import forward_ledger
import storage_io

ET = ZoneInfo("America/New_York")


def _record(mm):
    return forward_ledger.record_candidate(
        symbol="EURUSD=X", direction="BUY", price=1.1020, atr=0.0012,
        ticket={"entry": 1.1020, "stop": 1.1008},
        conf={"grade": "A", "score": 9}, passes=True, reasons=[],
        gap_atr=1.6, hour_et=10,
        now_et=datetime(2026, 9, 8, 10, mm, 0, tzinfo=ET))


class LedgerAppendVisible(unittest.TestCase):
    def test_failed_append_is_printed(self):
        bad = storage_io.WriteResult(False, "lock_timeout", 0, 0, "busy",
                                     forward_ledger.LEDGER)
        buf = io.StringIO()
        with mock.patch.object(storage_io, "append_jsonl", return_value=bad), \
                redirect_stdout(buf):
            cid = _record(1)
        self.assertTrue(cid)  # id still returned: the alert stays linkable
        out = buf.getvalue()
        self.assertIn("NOT saved", out)
        self.assertIn("lock_timeout", out)
        self.assertIn(cid, out)

    def test_good_append_is_quiet(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            cid = _record(2)
        self.assertTrue(cid)
        self.assertNotIn("NOT saved", buf.getvalue())


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
