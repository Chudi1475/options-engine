"""A ticket with no stop must not be recorded with a made-up stop of 0.

Run:  python test_ledger_missing_stop.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_ledger_stop_")

import json
import sys
import unittest
from datetime import datetime
from zoneinfo import ZoneInfo

import forward_ledger

ET = ZoneInfo("America/New_York")


def _rows():
    p = forward_ledger.LEDGER
    if not p.exists():
        return []
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]


def _record(ticket, mm):
    return forward_ledger.record_candidate(
        symbol="EURUSD=X", direction="BUY", price=1.1020, atr=0.0012,
        ticket=ticket, conf={"grade": "A", "score": 9}, passes=True,
        reasons=[], gap_atr=1.6, hour_et=10,
        now_et=datetime(2026, 9, 8, 10, mm, 0, tzinfo=ET))


class MissingStop(unittest.TestCase):
    def test_missing_stop_not_recorded(self):
        before = len(_rows())
        self.assertIsNone(_record({"entry": 1.1020}, 1))
        self.assertEqual(len(_rows()), before)
        self.assertFalse(any(r.get("stop") == 0 for r in _rows()))

    def test_none_stop_not_recorded(self):
        before = len(_rows())
        self.assertIsNone(_record({"entry": 1.1020, "stop": None}, 2))
        self.assertEqual(len(_rows()), before)

    def test_real_stop_still_recorded(self):
        cid = _record({"entry": 1.1020, "stop": 1.1008}, 3)
        self.assertTrue(cid)
        row = [r for r in _rows() if r["event_id"] == cid][0]
        self.assertAlmostEqual(row["stop"], 1.1008)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
