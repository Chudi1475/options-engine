"""Speed and silent-failure fixes from the 2026-11-18 measurement.

The measurement found the bot's own math takes under 0.4% of each 15 s cycle,
so no language rewrite could help. Three things in Python were worth fixing:

1. PositionBook.save deep-copied every row with dataclasses.asdict on every
   15 s cycle while a trade was open. It now builds shallow row dicts, and the
   file it writes must stay byte for byte the same.
2. Alpaca calls opened a new connection each time (about 0.55 s each against
   about 0.05 s reused). They now share one requests.Session.
3. Entry scan and position monitor shared one try block, so a scan error
   skipped that cycle's stop check, and a repeating error only printed. Each
   now runs on its own and a repeating failure texts the owner once a day.

Every check here fails on the build before this change: there was no
positions._row, no AlpacaREST.session and no Service._guarded.
"""

import os as _bot_test_os  # NO TEST MAY EVER TEXT A REAL PERSON:
_bot_test_os.environ["BOT_TEST_MODE"] = "1"  # telegram.test_mode()

import json
import tempfile
import types
import unittest
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

import config

config.DATA_DIR = Path(tempfile.mkdtemp(prefix="kelbot_speed_"))

import data_feed   # noqa: E402
import positions   # noqa: E402
import scanner     # noqa: E402

ET = ZoneInfo("America/New_York")
NOW = datetime(2026, 11, 18, 10, 0, tzinfo=ET)


def _pos(i, closed=False):
    p = positions.Position(
        id=f"20261118-1000{i:02d}-SPY-C700", date="2026-11-18",
        time_et="10:00:00", ticker="SPY", direction="call", right="C",
        strike=700.0, expiry="2026-11-18", entry_mid=1.25,
        entry_source="quote")
    if closed:
        p.state = "closed"
        p.half_exit = {"time": "10:05:00", "pct": 30.0, "mark": 1.62}
        p.final_exit = {"time": "10:40:00", "pct": -5.0, "mark": 1.19,
                        "reason": "runner trail"}
        p.final_pnl_pct = 12.5
        p.old_rules.update(status="closed", exit_pct=10.0,
                           exit_reason="old target", exit_time="10:05:00")
    return p


class CheapSave(unittest.TestCase):

    def test_rows_match_asdict_exactly(self):
        for p in (_pos(1), _pos(2, closed=True)):
            self.assertEqual(positions._row(p), asdict(p))

    def test_the_file_is_byte_identical_to_the_old_save(self):
        book = positions.PositionBook(config.DATA_DIR / "pos_new.json")
        book.positions = [_pos(i, closed=i % 2 == 0) for i in range(30)]
        with patch.object(positions, "_may_write", lambda: True):
            self.assertTrue(book.save())
        new = (config.DATA_DIR / "pos_new.json").read_bytes()
        old_rows = [asdict(p) for p in book.positions]
        positions.storage_io.write_json(config.DATA_DIR / "pos_old.json",
                                        old_rows)
        self.assertEqual(new, (config.DATA_DIR / "pos_old.json").read_bytes())
        self.assertEqual(json.loads(new), old_rows)

    def test_save_no_longer_calls_asdict(self):
        book = positions.PositionBook(config.DATA_DIR / "pos_x.json")
        book.positions = [_pos(1)]
        with patch.object(positions, "_may_write", lambda: True), \
                patch.object(positions, "asdict",
                             side_effect=AssertionError("deep copy")):
            self.assertTrue(book.save())


class _Resp:
    def __init__(self, payload):
        self._p = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self._p


class ReusedConnection(unittest.TestCase):

    def test_one_session_carries_the_keys_and_every_call(self):
        rest = data_feed.AlpacaREST("k", "s")
        self.assertEqual(rest.session.headers["APCA-API-KEY-ID"], "k")
        self.assertEqual(rest.session.headers["APCA-API-SECRET-KEY"], "s")
        calls = []
        rest.session.get = lambda url, **kw: (calls.append(url) or _Resp(
            {"trade": {"p": 9.5, "t": "2026-11-18T15:00:00Z"}}))
        with patch.object(data_feed.requests, "get",
                          side_effect=AssertionError("new connection")):
            self.assertEqual(rest.latest_price("SPY"), 9.5)
            rest.session.get = lambda url, **kw: (calls.append(url) or _Resp(
                {"bars": [{"t": "2026-11-18T14:30:00Z", "o": 1, "h": 2,
                           "l": 0.5, "c": 1.5, "v": 10}]}))
            bars = rest.today_bars_5m("SPY", NOW)
        self.assertEqual(len(calls), 2)
        self.assertEqual(float(bars["Close"].iloc[0]), 1.5)


class GuardedSteps(unittest.TestCase):

    def _svc(self):
        sent = []
        svc = types.SimpleNamespace(_hb_owner=sent.append)
        seen = set()
        svc._hb_warned_once = lambda k, d: (k, d) in seen or seen.add((k, d))
        svc.__dict__["_path_fails"] = {}
        return svc, sent

    def _run(self, svc, path, fn):
        scanner.Service._guarded(svc, path, fn, NOW)

    def test_a_scan_error_does_not_skip_the_monitor(self):
        src = Path(scanner.__file__).read_text(encoding="utf-8")
        self.assertIn('self._guarded("entry scan", self.scan_entries, now)',
                      src)
        self.assertIn('self._guarded("position monitor",', src)
        svc, _ = self._svc()
        ran = []

        def boom(now):
            raise RuntimeError("scan broke")
        self._run(svc, "entry scan", boom)
        self._run(svc, "position monitor", lambda now: ran.append(now))
        self.assertEqual(ran, [NOW])

    def test_a_repeating_failure_texts_the_owner_once(self):
        svc, sent = self._svc()

        def boom(now):
            raise RuntimeError("scan broke")
        for _ in range(config.MONITOR_ALARM_AFTER * 3):
            self._run(svc, "entry scan", boom)
        self.assertEqual(len(sent), 1)
        self.assertIn("entry scan has failed", sent[0])
        self.assertIn("scan broke", sent[0])
        self.assertNotIn("—", sent[0])

    def test_one_bad_cycle_is_not_an_alarm_and_success_resets(self):
        svc, sent = self._svc()

        def boom(now):
            raise RuntimeError("blip")
        for _ in range(config.MONITOR_ALARM_AFTER - 1):
            self._run(svc, "entry scan", boom)
        self._run(svc, "entry scan", lambda now: None)
        for _ in range(config.MONITOR_ALARM_AFTER - 1):
            self._run(svc, "entry scan", boom)
        self.assertEqual(sent, [])

    def test_a_broken_alarm_never_raises(self):
        svc, _ = self._svc()
        svc._hb_owner = lambda text: (_ for _ in ()).throw(OSError("down"))

        def boom(now):
            raise RuntimeError("x")
        for _ in range(config.MONITOR_ALARM_AFTER):
            self._run(svc, "entry scan", boom)


if __name__ == "__main__":
    unittest.main(verbosity=1)
