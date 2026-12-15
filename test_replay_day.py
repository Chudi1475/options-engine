"""replay_day.py must replay month-end days and price puts as puts.

Offline: yfinance, detect_setup and the scoreboard gate are stubbed, so this
runs in the gate without the network. Before the fix, importing replay_day ran
the whole replay at import time with the raw text date (2026-05-31 became
2026-05-32) and priced every entry with right "C".
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import io
import sys
from contextlib import redirect_stdout

import pandas as pd

import cards
import quotes
import scoreboard
import yfinance as yf
from strategy import Setup

failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)
        print("FAIL:", msg)


calls = {"download": [], "right": []}


def fake_download(sym, start=None, end=None, interval=None, period=None, **kw):
    calls["download"].append((start, end, interval, period))
    if interval == "5m":
        idx = pd.date_range("2026-05-29 13:45", periods=3, freq="5min", tz="UTC")
    else:
        idx = pd.date_range("2025-06-01", periods=260, freq="D", tz="UTC")
    return pd.DataFrame({"Open": 5000.0, "High": 5001.0, "Low": 4999.0,
                         "Close": 5000.0, "Volume": 1}, index=idx)


real_estimate = quotes.estimate_premium


def spy_estimate(spot, strike, right, expiry_dt, now, sigma):
    calls["right"].append(right)
    return 1.23


saved = (yf.download, quotes.estimate_premium, scoreboard.load_report,
         scoreboard.stats_for_card, cards.entry_card, sys.argv[:])
yf.download = fake_download
quotes.estimate_premium = spy_estimate
scoreboard.load_report = lambda name: {"per_setup": {
    "SPX:put": {"win_rate": 99.0, "expectancy_pct": 5.0}}}
# the card's stats block is not under test here: keep it out of the way
scoreboard.stats_for_card = lambda *a, **k: None
sys.argv = ["replay_day.py", "2026-05-31"]
try:
    buf = io.StringIO()
    try:
        with redirect_stdout(buf):
            # the card text is cards.py's business; only the inputs matter
            cards.entry_card = lambda *a, **k: "card"
            import replay_day
            replay_day.detect_setup = lambda *a, **k: Setup(
                "SPX", "put", 4995.0, 5000.0, -0.4, "stub")
            replay_day.main("2026-05-31")
    except Exception as e:  # pre-fix: the import itself runs and dies
        check(False, f"replay_day raised {type(e).__name__}: {e}")
    # pre-fix the replay ran at import time, so these were recorded either way
    five = [c for c in calls["download"] if c[2] == "5m"]
    check(five and five[-1][:2] == ("2026-05-31", "2026-06-01"),
          f"5m download range was {[c[:2] for c in five]}")
    check(calls["right"] and set(calls["right"]) == {"P"},
          f"put setup was priced with right {calls['right']}")
    if not failures:
        check(replay_day.replay_end("2026-05-31") == "2026-06-01",
              "May 31 should end on Jun 1")
        check(replay_day.replay_end("2026-02-28") == "2026-03-01",
              "Feb 28 2026 should end on Mar 1")
        check(replay_day.replay_end("2028-02-28") == "2028-02-29",
              "Feb 28 2028 (leap year) should end on Feb 29")
        check(replay_day.contract_right("call") == "C", "call -> C")
        out = io.StringIO()
        with redirect_stdout(out):
            replay_day.main("2026-5-xx")
        check("not a date" in out.getvalue(),
              "a malformed date should print a usage line, not a traceback")
finally:
    (yf.download, quotes.estimate_premium, scoreboard.load_report,
     scoreboard.stats_for_card, cards.entry_card, sys.argv) = saved

if failures:
    print(f"{len(failures)} failure(s)")
    sys.exit(1)
print("replay_day: month-end range and put pricing OK")
