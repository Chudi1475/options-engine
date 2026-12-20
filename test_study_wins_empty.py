"""study_wins.py must not print a win rate or an average for an empty group.

An empty side of a split used to print 0% and an empty winners/losers column
printed +nan. Both are numbers no trade produced. Offline: only the formatting
helpers are exercised.
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import sys

import pandas as pd

import study_wins as sw

failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)
        print("FAIL:", msg)


win = {"pnl": 50.0}
loss = {"pnl": -20.0}

line = sw.fmt_split("Gapped up", [win, loss], [], "yes", "no")
check("**50%** (2)" in line, f"non-empty side should keep its rate: {line}")
check("**n/a** (0)" in line, f"empty side should read n/a, not 0%: {line}")
check("0%** (0)" not in line, f"empty side printed a 0% win rate: {line}")

check(sw.wr([]) is None, f"wr([]) should be None, got {sw.wr([])!r}")
check(abs(sw.wr([win, win, loss]) - 200 / 3) < 1e-9, "wr of 2 wins in 3")

avg_txt = getattr(sw, "avg_txt", None)
check(avg_txt is not None, "study_wins should format averages with avg_txt")
if avg_txt is not None:
    check(avg_txt(pd.Series([], dtype=float)) == "n/a", "empty column -> n/a")
    check(avg_txt(pd.Series([None, None], dtype=float)) == "n/a",
          "all-blank column -> n/a")
    check(avg_txt(pd.Series([1.0, 2.0])) == "+1.50", "mean of 1 and 2")

wr_txt = getattr(sw, "wr_txt", None)
check(wr_txt is not None, "study_wins should format rates with wr_txt")
if wr_txt is not None:
    check(wr_txt([], 1) == "n/a", "empty candidate group -> n/a")
    check(wr_txt([win, loss], 1) == "50.0%", "one decimal for the setup lines")

src = open(sw.__file__, encoding="utf-8").read()
check("[col].mean():" not in src,
      "the feature table still formats a raw .mean() (prints +nan when empty)")

if failures:
    print(f"{len(failures)} failure(s)")
    sys.exit(1)
print("study_wins: empty groups print n/a")
