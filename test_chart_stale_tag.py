"""The FVG chart's current-price tag and footer must describe the read.

Before: the tag stamped the last bar's close with the wall clock and the
footer said "~15m delayed" even on a stale overnight/weekend read, so a
6:55 PM print rendered at 1:42 AM was labeled 01:42. Now the tag carries the
last bar's time (CT), the price is the read's own quote, and a stale read's
footer says when the last print was.

Run:  python test_chart_stale_tag.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import sys
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp()

import unittest
from datetime import datetime as _dt
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

import matplotlib
matplotlib.use("Agg")
from matplotlib.axes import Axes
from matplotlib.figure import Figure

import charts

ET = ZoneInfo("America/New_York")
CT = ZoneInfo("America/Chicago")
WALL = _dt(2026, 12, 31, 1, 42, tzinfo=CT)   # Thu 1:42 AM CT, market closed


def _bars(naive=False):
    idx = pd.date_range("2026-12-30 15:00", "2026-12-30 19:55", freq="5min", tz=ET)
    if naive:
        idx = idx.tz_localize(None)
    c = 600 + np.random.default_rng(1).normal(0, .3, len(idx)).cumsum()
    return pd.DataFrame({"Open": c, "High": c + .2, "Low": c - .2, "Close": c},
                        index=idx)


def _read(**kw):
    r = {"symbol": "SPY", "instrument": "SPY", "decimals": 2,
         "plan": None, "bias": "neutral", "fvg": None}
    r.update(kw)
    return r


class ChartTagTests(unittest.TestCase):
    def setUp(self):
        self.texts = []
        self._saved = (Axes.text, Axes.annotate, Figure.text, charts.datetime)
        o_text, o_ann, o_ft = self._saved[:3]
        texts = self.texts

        def ax_text(s_, x, y, s, *a, **k):
            texts.append(str(s)); return o_text(s_, x, y, s, *a, **k)

        def ax_ann(s_, s, *a, **k):
            texts.append(str(s)); return o_ann(s_, s, *a, **k)

        def fig_text(s_, x, y, s, *a, **k):
            texts.append(str(s)); return o_ft(s_, x, y, s, *a, **k)
        Axes.text, Axes.annotate, Figure.text = ax_text, ax_ann, fig_text

        class FakeDT(_dt):
            @classmethod
            def now(cls, tz=None):
                return WALL.astimezone(tz) if tz else WALL.replace(tzinfo=None)
        charts.datetime = FakeDT

    def tearDown(self):
        Axes.text, Axes.annotate, Figure.text, charts.datetime = self._saved

    def _render(self, r, bars):
        img, why = charts.render_fvg(r, bars=bars)
        self.assertTrue(img, why)
        tags = [t for t in self.texts if "\n" in t]
        foot = [t for t in self.texts if "your call" in t]
        self.assertEqual(len(foot), 1, self.texts)
        return tags, foot[0]

    def test_stale_tag_uses_last_bar_time_in_ct(self):
        bars = _bars()
        last = round(float(bars["Close"].iloc[-1]), 2)
        tags, foot = self._render(
            _read(price=last, asof="Wed 6:55 PM CT", stale=True), bars)
        self.assertIn(f"{last:,.2f}\n18:55", tags)
        self.assertFalse(any(t.endswith("01:42") for t in tags), tags)

    def test_stale_footer_says_last_print(self):
        bars = _bars()
        _, foot = self._render(
            _read(price=600.0, asof="Wed 6:55 PM CT", stale=True), bars)
        self.assertIn("last print Wed 6:55 PM CT", foot)
        self.assertNotIn("delayed", foot)

    def test_stale_without_asof_falls_back_to_bar_time(self):
        _, foot = self._render(_read(price=600.0, stale=True), _bars())
        self.assertIn("last print 18:55 CT", foot)

    def test_live_footer_unchanged(self):
        _, foot = self._render(_read(price=600.0), _bars())
        self.assertIn("~15m delayed", foot)

    def test_tag_uses_read_price(self):
        tags, _ = self._render(_read(price=612.34), _bars())
        self.assertTrue(any(t.startswith("612.34\n") for t in tags), tags)

    def test_naive_index_does_not_crash(self):
        tags, _ = self._render(_read(price=None), _bars(naive=True))
        self.assertTrue(any(t.endswith("\n19:55") for t in tags), tags)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
