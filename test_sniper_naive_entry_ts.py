"""A sniper row rebuilt by crash replay is graded on the bars like any other.

The intent payload's fired_at has no UTC offset, so replay used to store a
naive entry_bar_ts. step() then compared it with the tz-aware bars, hit a
TypeError it swallowed, and the row was never graded: it closed 'session end'
at 0R at the bell whatever the bars did.

Run:  python test_sniper_naive_entry_ts.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_sniper_naive_")

import sys
import unittest
from datetime import datetime
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import config
import scanner
import sniper_book

ET = ZoneInfo("America/New_York")
STOP_BAR = [[datetime(2026, 12, 30, 14, 45, tzinfo=ET).isoformat(),
             100.0, 100.1, 98.8, 98.9]]


class NaiveEntryTs(unittest.TestCase):
    def setUp(self):
        sniper_book.LEDGER = config.DATA_DIR / f"sniper_{self._testMethodName}.json"
        sniper_book._standing_by = lambda: False

    def test_parse_ts_reads_naive_as_et(self):
        for v in ("2026-12-30 14:40:00", "2026-12-30T14:40:00",
                  datetime(2026, 12, 30, 14, 40)):
            ts = sniper_book._parse_ts(v)
            self.assertEqual(ts, datetime(2026, 12, 30, 14, 40, tzinfo=ET), v)
            self.assertIsNotNone(ts.utcoffset())
        aware = datetime(2026, 12, 30, 19, 40, tzinfo=ZoneInfo("UTC"))
        self.assertIs(sniper_book._parse_ts(aware), aware)
        self.assertIsNone(sniper_book._parse_ts("not a time"))

    def test_naive_entry_ts_row_is_stopped_by_the_bar(self):
        sniper_book.open_trade("SPY", "SPY", "BUY", 100.0, 99.0, 100.4,
                               "2026-12-30", "14:40:00",
                               entry_ts="2026-12-30 14:40:00")
        row = sniper_book.step("SPY", 98.9,
                               datetime(2026, 12, 30, 14, 51, tzinfo=ET),
                               bars=STOP_BAR)
        self.assertIsNotNone(row)
        self.assertEqual((row["exit_reason"], row["r"], row["exit_via"]),
                         ("stop", -1.0, "bar"))

    def test_legacy_naive_entry_bar_ts_in_the_book_is_graded(self):
        # a row a replay already wrote before the fix: naive text on disk
        sniper_book.open_trade("SPY", "SPY", "BUY", 100.0, 99.0, 100.4,
                               "2026-12-30", "14:40:00",
                               entry_ts=datetime(2026, 12, 30, 14, 40, tzinfo=ET))
        rows = sniper_book._read()
        rows[0]["entry_bar_ts"] = "2026-12-30T14:40:00"
        sniper_book._write(rows)
        row = sniper_book.step("SPY", 98.9,
                               datetime(2026, 12, 30, 14, 51, tzinfo=ET),
                               bars=STOP_BAR)
        self.assertIsNotNone(row)
        self.assertEqual(row["exit_reason"], "stop")

    def test_replayed_sniper_is_graded(self):
        fired = datetime(2026, 12, 30, 14, 40, 7, tzinfo=ET)
        intent = SimpleNamespace(
            payload={"symbol": "SPY", "direction": "BUY", "entry": 100.0,
                     "stop": 99.0, "target": 100.4,
                     "fired_at": f"{fired:%Y-%m-%d %H:%M:%S}"},
            session_date="2026-12-30", candidate_id="c1", decision_id="d1",
            journal_id="j1", position_id="p1")
        cls = next(v for v in vars(scanner).values()
                   if isinstance(v, type)
                   and hasattr(v, "_reopen_sniper_from_intent"))
        opened = cls._reopen_sniper_from_intent(None, intent)
        self.assertIsNotNone(opened)
        self.assertIsNotNone(
            datetime.fromisoformat(opened["entry_bar_ts"]).utcoffset())
        self.assertEqual(opened["time_et"], "14:40:07")
        row = sniper_book.step("SPY", 98.9,
                               datetime(2026, 12, 30, 14, 51, tzinfo=ET),
                               bars=STOP_BAR)
        self.assertIsNotNone(row)
        self.assertEqual(row["exit_reason"], "stop")


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
