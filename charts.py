"""Turn a market read into a picture the bot can text.

render_fvg(): the chart the guys share, styled EXACTLY like the TradingView
light-theme markups from the group chat: white background, candlesticks, a gray
analysis zone with a fib-style level ladder (level (price) labels on its left),
a diagonal trendline, an orange channel around recent price action, red alert
lines with red price tags pinned to the right axis, a dotted red current-price
line with a price+time tag, a Target label at the objective, PLUS the FVG boxes
(BISI/SIBI + grade), the CE line, the order block behind the confirming gap,
the displacement candle outlined with its strength on the confirming badge,
a one-line premium/discount · bias · killzone context chip under the header,
and faint London/NY-AM killzone bands that are the bot's own edge.

render_signal(): simple dark price-line fallback with entry/SL/TP.

matplotlib is in requirements.txt (cloud-safe), but this module NEVER
hard-depends on it: any failure returns (None, reason) and callers fall back to
the text card. Pictures are a bonus, never a blocker.
"""

from datetime import datetime
from zoneinfo import ZoneInfo

import strategy_spec

ET = ZoneInfo("America/New_York")
CT = ZoneInfo("America/Chicago")  # Chudi's time: every displayed time is Central

# TradingView light palette
_BG = "#ffffff"
_GRID = "#e9ebf0"
_TXT = "#131722"
_MUT = "#787b86"
_GREEN = "#089981"
_RED = "#f23645"
_ORANGE = "#f7931a"
_LEVEL = "#5d606b"      # dark fib level lines
_ZONE = "#9598a1"       # gray analysis zone fill
_LBL = "#4a4e59"        # fib label text
_OBC = "#7e57c2"        # order block tint: purple, never reads as an FVG


def _mpl():
    """Import matplotlib with the headless Agg backend, or return None."""
    try:
        import matplotlib
        matplotlib.use("Agg")  # no display on a server
        import matplotlib.pyplot as plt
        return plt
    except Exception:
        return None


def available() -> bool:
    return _mpl() is not None


def _stored_confirming(r: dict):
    """The confirming FVG the read already computed — the exact gap whose
    numbers the text card quoted. The chart must draw THESE, not a fresh
    recompute on a different bar window. Returns the dict, or None when the
    read carries no usable confirming FVG."""
    conf = (r.get("fvg") or {}).get("confirming")
    if not isinstance(conf, dict):
        return None
    need = ("time", "top", "bottom", "ce", "polarity", "label", "grade")
    if any(conf.get(k) is None for k in need):
        return None
    return conf


def _anchor_pos(index, time_str):
    """Position in `index` of the bar stamped `time_str`, or None. tz-safe:
    aware timestamps match by instant across zones; a naive/aware mismatch
    (or any parse trouble) returns None instead of raising."""
    try:
        import numpy as np
        import pandas as pd
        pos = np.where(index == pd.Timestamp(time_str))[0]
        return int(pos[0]) if len(pos) else None
    except Exception:
        return None


def _spread(ys, hs, lo, hi, pad=1.12):
    """De-collide the right-axis price tags. ys are the true level prices,
    hs the box heights (same units). Returns one tag-center y per level:
    order preserved, neighbors at least their two half-heights (plus a
    little breathing room) apart, the stack nudged back inside [lo, hi]
    when a shove pushed it past an edge. A tag with room around it stays
    exactly at its level."""
    order = sorted(range(len(ys)), key=lambda k: float(ys[k]))
    ty = [float(v) for v in ys]

    def need(a, b):
        return (hs[a] + hs[b]) / 2.0 * pad

    for a, b in zip(order, order[1:]):  # shove upward where boxes touch
        if ty[b] - ty[a] < need(a, b):
            ty[b] = ty[a] + need(a, b)
    if order:
        top = order[-1]
        over = (ty[top] + hs[top] / 2.0) - hi
        if over > 0:  # poked out the top: pull back and shove downward
            ty[top] -= over
            for b, a in zip(order[::-1], order[::-1][1:]):
                if ty[b] - ty[a] < need(a, b):
                    ty[a] = ty[b] - need(a, b)
        bot = order[0]
        under = lo - (ty[bot] - hs[bot] / 2.0)
        if under > 0:  # slid out the bottom: lift the whole stack as one
            for k in order:
                ty[k] += under
    return ty


# ICT killzones, minutes-of-day in ET: the windows where the plays live.
# A gap born here reads very differently from a lunch gap.
_KILLZONES = (("LONDON KZ", 2 * 60, 5 * 60), ("NY AM KZ", 8 * 60 + 30, 11 * 60))


def _killzone_runs(index):
    """Contiguous bar runs inside each ICT killzone (London 02:00-05:00 ET,
    NY AM 08:30-11:00 ET). Membership is judged in ET — the market clock —
    no matter what timezone the index displays in. Returns [(x0, x1, label)]
    positions into `index`. An index that isn't tz-aware datetimes returns []
    (naive stamps could mean any zone, and backtest integer indexes just
    skip the shading); never raises."""
    try:
        et = index.tz_convert(ET)
        mins = et.hour * 60 + et.minute
    except Exception:
        return []
    runs = []
    for label, lo, hi in _KILLZONES:
        start = None
        for i, m in enumerate(mins):
            if lo <= m < hi:
                if start is None:
                    start = i
            elif start is not None:
                runs.append((start, i - 1, label))
                start = None
        if start is not None:
            runs.append((start, len(mins) - 1, label))
    return runs


def _killzone_name(time_str):
    """Killzone containing the tz-aware timestamp `time_str` ('LONDON KZ' /
    'NY AM KZ'), '' when it sits outside both, or None when the stamp is naive
    or unparseable (a naive stamp could mean any zone: say nothing rather than
    guess). Same ET windows and end-exclusive clock as _killzone_runs."""
    try:
        import pandas as pd
        ts = pd.Timestamp(time_str)
        if ts.tzinfo is None:
            return None
        et = ts.tz_convert(ET)
        mins = et.hour * 60 + et.minute
    except Exception:
        return None
    for label, lo, hi in _KILLZONES:
        if lo <= mins < hi:
            return label
    return ""


def _context_chip(conf, bias):
    """The one-line PD-array read under the header: premium/discount, bias,
    and whether the confirming gap formed in a killzone — the three facts an
    ICT trader checks before anything else, stated in words instead of left
    to eye-scanning the bands and the equilibrium line. Returns [(text,
    color), ...] segments (zone word green in discount / red in premium,
    the rest muted), or [] when there is no confirming gap to read; a fact
    the read cannot vouch for is omitted, never guessed."""
    if not isinstance(conf, dict):
        return []
    segs = []
    zone = conf.get("pd_zone")
    if zone in ("premium", "discount", "equilibrium"):
        col = _GREEN if zone == "discount" else _RED if zone == "premium" else _MUT
        segs.append(("price at EQUILIBRIUM" if zone == "equilibrium"
                     else f"price in {zone.upper()}", col))
    if bias:
        segs.append((f"bias {str(bias).upper()}", _MUT))
    kz = _killzone_name(conf.get("time"))
    if kz is not None:
        segs.append((f"formed in {kz}" if kz else "formed outside killzones",
                     _MUT))
    return segs


def _disp_tag(conf):
    """The displacement-strength clause for the confirming gap's badge, e.g.
    '1.8x ATR impulse' — fvg 'disp' (middle-candle body / ATR) is the literal
    justification for the grade, computed on every gap but never shown until
    now. Says 'impulse' so it can't be misread as the GAP size, which is also
    quoted in ATRs elsewhere. Returns '' for an inverted gap (the trade there
    runs against the original impulse, so celebrating its strength would
    mislead, same reasoning as the OB skip) and for a missing or junk disp
    (a fact the read can't vouch for is omitted, never guessed)."""
    if not isinstance(conf, dict) or conf.get("inverted"):
        return ""
    try:
        d = float(conf.get("disp"))
    except (TypeError, ValueError):
        return ""
    if not d > 0:
        return ""
    return f"{d:g}x ATR impulse"


def _order_block(o, c, i_mid, kind, max_back=12):
    """The order block behind a displacement candle: the LAST opposite-close
    candle at/before the impulse (for a bullish/BISI gap the last down-close,
    for a bearish/SIBI the last up-close). Traders enter from the OB as much
    as from the CE, so the chart marks both. Scans at most `max_back` candles
    back from the impulse; a candle further away is not this impulse's OB.
    Returns (index, body_low, body_high) or None (doji bodies never match)."""
    j = int(i_mid) - 1
    stop = max(0, int(i_mid) - max_back)
    while j >= stop:
        if kind == "bull":
            if c[j] < o[j]:
                return j, float(c[j]), float(o[j])
        elif c[j] > o[j]:
            return j, float(o[j]), float(c[j])
        j -= 1
    return None


def render_fvg(r: dict, bars=None):
    """TradingView-light FVG chart (see module docstring). Pass `bars` (OHLC
    DataFrame) to chart a specific series; otherwise downloads 5m bars for
    r['symbol']. Returns (png_bytes, None) or (None, reason); fully guarded."""
    plt = _mpl()
    if plt is None:
        return None, "charts need matplotlib (not installed here)"
    if not isinstance(r, dict):  # keep the (None, reason) contract even on a bad read
        return None, "bad read, nothing to chart"
    symbol = r.get("symbol")
    if not symbol and bars is None:
        return None, "no symbol to chart"
    fig = None
    try:
        import io

        import numpy as np
        import yfinance as yf
        from matplotlib.patches import Rectangle

        import fvg as fvg_mod

        # ---------------- data ----------------
        if bars is None and symbol:
            try:  # reuse the bars the read just fetched (skips a download)
                import market_tools as _mt
                bars = _mt.cached_m5(symbol)
            except Exception:
                bars = None
        if bars is not None:
            df = bars.copy()
            if df is not None and not df.empty and getattr(df.index, "tz", None) is not None:
                try:
                    df.index = df.index.tz_convert(CT)
                except (TypeError, ValueError):
                    pass
        else:
            df = yf.download(symbol, period="2d", interval="5m", prepost=True,
                             progress=False, auto_adjust=False)
            if df is not None and hasattr(df.columns, "levels"):
                df.columns = df.columns.get_level_values(0)
            if df is not None and not df.empty and getattr(df.index, "tz", None) is not None:
                try:
                    df.index = df.index.tz_convert(CT)
                except (TypeError, ValueError):
                    pass
        if df is None or df.empty or not {"Open", "High", "Low", "Close"}.issubset(df.columns):
            return None, "no intraday candles to chart"
        df = df.dropna(subset=["Open", "High", "Low", "Close"])
        # The text card quoted the confirming FVG the read computed. Locate
        # that gap's candle in these bars (by its timestamp) so the picture
        # boxes the same gap the words describe.
        stored = _stored_confirming(r)
        anchor = _anchor_pos(df.index, stored["time"]) if stored else None
        start = max(0, len(df) - 64)
        if anchor is not None and anchor < start:
            if len(df) - anchor <= 96:  # stretch to keep the gap candle in frame
                start = max(0, anchor - 4)
            else:
                anchor = None  # formed too far back to chart
        df = df.iloc[start:]
        if anchor is not None:
            anchor -= start
        if len(df) < 8:
            return None, "not enough candles to chart"

        o = df["Open"].astype(float).values
        h = df["High"].astype(float).values
        low = df["Low"].astype(float).values
        c = df["Close"].astype(float).values
        x = np.arange(len(df))
        n = len(df)
        price = float(c[-1])
        try:  # the read's own quote, so the tag matches the text card
            rp = float(r.get("price"))
            if np.isfinite(rp) and rp > 0:
                price = rp
        except (TypeError, ValueError):
            pass
        dec = r.get("decimals", 2)
        plan = r.get("plan") or {}
        direction = plan.get("direction")
        # the verified SNIPER read carries its own measured ticket; the chart
        # tags MUST show those exact levels, not the recomputed CE refinement
        rfvg = r.get("fvg") or {}
        sniper = bool(rfvg.get("sniper"))
        stk = ((rfvg.get("confirming") or {}).get("ticket") or {}) if sniper else {}
        sniper = sniper and all(
            stk.get(k) is not None for k in ("entry", "stop", "target"))

        atr = None
        tr = np.maximum(h[1:] - low[1:],
                        np.maximum(np.abs(h[1:] - c[:-1]), np.abs(low[1:] - c[:-1])))
        if len(tr):
            atr = float(np.nanmean(tr[-14:]))
        bias = r.get("bias")
        fvgs = [f for f in fvg_mod.find_fvgs(df, atr, bias) if f["state"] != "filled"]
        fvgs.sort(key=lambda f: (f["score"], f["i"]), reverse=True)
        if anchor is not None:
            conf = dict(stored)  # the exact gap the text quoted
            conf["i"] = anchor
        elif "confirming" in rfvg:
            # the read ran FVG detection: honor its verdict. Either it found
            # no confirming gap, or its gap candle isn't in these bars; in
            # both cases boxing a recomputed different gap would contradict
            # the words. Tags below still use the stored/plan levels.
            conf = None
        else:
            # no FVG info on the read (chart-only callers): recompute here
            conf = fvg_mod.confirming_fvg(df, direction, price, atr, bias)
        tk = (conf or {}).get("ticket")
        hi_r, lo_r = float(np.max(h)), float(np.min(low))
        span = max(hi_r - lo_r, 1e-9)
        sell = (direction == "SELL") or (not direction and price < (hi_r + lo_r) / 2)

        def fmt(v):
            return f"{v:,.{dec}f}"

        # ---------------- figure ----------------
        fig, ax = plt.subplots(figsize=(7.6, 8.2), dpi=120)
        fig.patch.set_facecolor(_BG)
        ax.set_facecolor(_BG)
        for sp in ax.spines.values():
            sp.set_visible(False)
        ax.yaxis.tick_right()
        ax.grid(True, color=_GRID, linewidth=0.8, zorder=0)
        ax.tick_params(colors=_MUT, labelsize=9, length=0)
        for lab in ax.get_yticklabels():
            lab.set_color(_TXT)
            lab.set_fontweight("bold")

        right = n + 2

        # ICT killzone shading: faint bands behind everything showing WHEN
        # each candle printed. Nothing else on the chart says whether the
        # confirming gap formed in a killzone or over lunch, and that is the
        # first thing an ICT trader checks. Judged in ET even though the
        # axis labels stay CT.
        try:
            from matplotlib.transforms import blended_transform_factory
            kz_tf = blended_transform_factory(ax.transData, ax.transAxes)
            for k0, k1, kz in _killzone_runs(df.index):
                ax.axvspan(k0 - 0.5, k1 + 0.5, color="#3a4a6a", alpha=0.06,
                           zorder=0)
                ax.text((k0 + k1) / 2.0, 0.985, kz, transform=kz_tf,
                        color=_MUT, fontsize=6.8, fontweight="bold",
                        ha="center", va="top", zorder=6)
        except Exception:
            pass

        # gray analysis zone anchored at the FVG / swing extreme
        i0 = conf["i"] if conf else (int(np.argmax(h)) if sell else int(np.argmin(low)))
        x0 = max(0, i0 - 1)

        # fib-style ladder over the dealing range, extensions in trade direction
        fib = [1.0, 0.786, 0.618, 0.5, 0.382, 0.236, 0.0]
        exts = [-0.27, -0.414, -0.618] if sell else [1.27, 1.414, 1.618]
        levels = [(f, lo_r + f * span) for f in fib + (exts if direction else [])]
        zone_lo = min(p for _, p in levels)
        zone_hi = max(p for _, p in levels)
        ax.add_patch(Rectangle((x0, zone_lo), right - x0, zone_hi - zone_lo,
                               facecolor=_ZONE, alpha=0.28, edgecolor="none", zorder=1))
        for f, p in levels:
            ax.plot([x0, right], [p, p], color=_LEVEL, linewidth=1.3, zorder=2)
            ax.text(x0 - 0.7, p, f"{f:g} ({fmt(p)})", color=_LBL, fontsize=8.2,
                    va="center", ha="right", zorder=6)

        # diagonal trendline: swing extreme through the latest counter-extreme
        try:
            if sell:
                i1 = int(np.argmax(h))
                seg = h[i1 + 3:]
                if len(seg) >= 2:
                    i2 = i1 + 3 + int(np.argmax(seg))
                    sl = (h[i2] - h[i1]) / max(i2 - i1, 1)
                    if sl < 0:
                        ax.plot([i1, right], [h[i1], h[i1] + sl * (right - i1)],
                                color=_LEVEL, linewidth=1.6, zorder=3)
            else:
                i1 = int(np.argmin(low))
                seg = low[i1 + 3:]
                if len(seg) >= 2:
                    i2 = i1 + 3 + int(np.argmin(seg))
                    sl = (low[i2] - low[i1]) / max(i2 - i1, 1)
                    if sl > 0:
                        ax.plot([i1, right], [low[i1], low[i1] + sl * (right - i1)],
                                color=_LEVEL, linewidth=1.6, zorder=3)
        except Exception:
            pass

        # FVG boxes (the bot's own edge), light tint + badge, CE dashed.
        # A context gap that IS the confirming one (same candle, or same
        # edges under a duplicated timestamp) must not draw twice.
        def _same_gap(f):
            return conf is not None and (
                f["i"] == conf["i"]
                or (abs(f["top"] - conf["top"]) < 1e-9
                    and abs(f["bottom"] - conf["bottom"]) < 1e-9))

        for f in ([conf] if conf else []) + [f for f in fvgs if not _same_gap(f)][:2]:
            i = f["i"]
            if i >= n:
                continue
            is_conf = bool(conf and f["i"] == conf["i"])
            base = _GREEN if f["polarity"] == "bull" else _RED
            ax.add_patch(Rectangle((i - 0.5, f["bottom"]), right - (i - 0.5),
                                   f["top"] - f["bottom"], facecolor=base,
                                   alpha=0.16 if is_conf else 0.09,
                                   edgecolor=base, linewidth=1.1 if is_conf else 0.6,
                                   zorder=2))
            ax.plot([i - 0.5, right], [f["ce"], f["ce"]], color=base, linewidth=0.9,
                    linestyle="--", alpha=0.8 if is_conf else 0.4, zorder=3)
            tag = f["label"] + (" IFVG" if f.get("inverted") else "") + f" · {f['grade']}"
            if is_conf:
                dt = _disp_tag(f)
                if dt:
                    tag += " · " + dt
            ax.text(i - 0.3, f["top"], tag, color=base, fontsize=7.6, fontweight="bold",
                    va="bottom", ha="left", zorder=7,
                    bbox=dict(boxstyle="round,pad=0.22", facecolor=_BG,
                              edgecolor=base, linewidth=0.7, alpha=0.95))

        # the order block behind the confirming gap: the refined entry the
        # CE line alone doesn't show. Confirming FVG only (keeps clutter
        # low), and never for an inverted gap — the trade there runs against
        # the original impulse, so its OB would point the wrong way.
        try:
            if conf and not conf.get("inverted") and 1 <= conf["i"] < n:
                kind = "bull" if conf.get("label") == "BISI" else "bear"
                ob = _order_block(o, c, conf["i"], kind)
                if ob:
                    obj, ob_lo, ob_hi = ob
                    ax.add_patch(Rectangle((obj - 0.5, ob_lo),
                                           right - (obj - 0.5), ob_hi - ob_lo,
                                           facecolor=_OBC, alpha=0.10,
                                           edgecolor=_OBC, linewidth=0.7,
                                           zorder=2))
                    ax.text(obj - 0.3, ob_lo, "OB", color=_OBC, fontsize=7.0,
                            fontweight="bold", va="top", ha="left", zorder=7,
                            bbox=dict(boxstyle="round,pad=0.18", facecolor=_BG,
                                      edgecolor=_OBC, linewidth=0.6, alpha=0.95))
        except Exception:
            pass

        # candlesticks ON TOP of the zone, TradingView colors
        for xi, oo, hh, ll, cc in zip(x, o, h, low, c):
            col = _GREEN if cc >= oo else _RED
            ax.plot([xi, xi], [ll, hh], color=col, linewidth=1.0, zorder=4)
            body = max(abs(cc - oo), span * 1e-4)
            ax.add_patch(Rectangle((xi - 0.31, min(oo, cc)), 0.62, body,
                                   facecolor=col, edgecolor=col, linewidth=0.4, zorder=5))

        # outline the displacement candle that created the confirming gap, so
        # the badge's impulse clause points at a visible candle. Same silence
        # rule as the clause: no usable disp (or an inverted gap) draws
        # nothing, and the gap candle must actually be in the charted window.
        try:
            if conf and _disp_tag(conf) and 0 <= conf["i"] < n:
                di = conf["i"]
                col = _GREEN if conf.get("polarity") == "bull" else _RED
                ax.add_patch(Rectangle((di - 0.45, low[di]), 0.9,
                                       h[di] - low[di], facecolor="none",
                                       edgecolor=col, linewidth=1.3, zorder=6))
        except Exception:
            pass

        # orange channel around the recent run
        try:
            k = min(24, max(10, n // 3))
            xs = x[-k:].astype(float)
            fitl = np.poly1d(np.polyfit(xs, c[-k:], 1))
            up = float(np.max(h[-k:] - fitl(xs)))
            dn = float(np.max(fitl(xs) - low[-k:]))
            k0, k1 = xs[0], xs[-1]
            pts_x = [k0, k1, k1, k0, k0]
            pts_y = [fitl(k0) + up, fitl(k1) + up, fitl(k1) - dn, fitl(k0) - dn, fitl(k0) + up]
            ax.plot(pts_x, pts_y, color=_ORANGE, linewidth=2.0, zorder=6,
                    solid_joinstyle="round")
        except Exception:
            pass

        # red alert lines (entry/CE and SL), like the app. The right-axis
        # price boxes are only QUEUED here: on a live setup entry, SL and
        # the current price routinely sit within a fraction of a percent
        # of each other, so the boxes are drawn after the y-window is
        # final and _spread has pushed any that touch apart.
        tag_q = []

        def red_tag(y, two_line=None, dotted=False):
            if y is None:
                return
            ax.plot([0, right], [y, y], color=_RED,
                    linewidth=1.2 if dotted else 2.2,
                    linestyle=(0, (2, 3)) if dotted else "-", zorder=6)
            tag_q.append((float(y), two_line if two_line else fmt(y)))

        if sniper:
            entry_lvl, sl_lvl, tp_lvl = stk["entry"], stk["stop"], stk["target"]
        else:
            entry_lvl = tk.get("entry_ce") if tk else plan.get("entry")
            sl_lvl = tk.get("stop") if tk else plan.get("stop")
            tp_lvl = tk.get("target_liquidity") if tk else plan.get("target")
        red_tag(entry_lvl)
        red_tag(sl_lvl)
        # dotted current price with price + time tag (exactly like the app).
        # The time is the last bar's, not the wall clock: on a stale read
        # (overnight, weekend) that bar is hours old.
        now_et = datetime.now(CT)
        last_t = df.index[-1]
        try:
            if getattr(last_t, "tzinfo", None) is not None:
                last_t = last_t.tz_convert(CT)
            last_hm = f"{last_t:%H:%M}"
        except (AttributeError, TypeError, ValueError):
            last_hm = f"{now_et:%H:%M}"
        red_tag(price, two_line=f"{fmt(price)}\n{last_hm}", dotted=True)

        # arrows for extra read: projected path from the last candle to the
        # target, and a pointer into the confirming FVG entry zone
        if tp_lvl is not None:
            try:
                ax.annotate("", xy=(min(n + 4, right - 0.5), tp_lvl),
                            xytext=(n - 1, price),
                            arrowprops=dict(arrowstyle="-|>", color=_TXT, lw=2.0,
                                            connectionstyle="arc3,rad=-0.25"),
                            zorder=8)
            except Exception:
                pass
        if conf:
            off = max(6, n // 6)
            ax.annotate("entry", xy=(conf["i"] + 0.5, conf["ce"]),
                        xytext=(max(0, conf["i"] - off), conf["ce"]),
                        color=_TXT, fontsize=9, fontweight="bold", va="center",
                        ha="right",
                        arrowprops=dict(arrowstyle="->", color=_TXT, lw=1.6),
                        zorder=8)

        # Target label + bullseye at the objective
        if tp_lvl is not None:
            tx = x0 + 0.58 * (right - x0)
            ax.text(tx, tp_lvl, "Target ", color=_TXT, fontsize=13,
                    fontweight="bold", style="italic", va="center", ha="right",
                    zorder=8,
                    bbox=dict(boxstyle="round,pad=0.25", facecolor="#ffffff",
                              edgecolor="none", alpha=0.85))
            for sz, colr in ((130, _RED), (60, "#ffffff"), (18, _RED)):
                ax.scatter([tx + (right - x0) * 0.02], [tp_lvl], s=sz, color=colr,
                           zorder=9, edgecolors="none")

        # ---------------- cosmetics ----------------
        name = r.get("instrument") or r.get("ticker") or symbol
        _spec = strategy_spec.get()
        title = str(name) + (f"  SNIPER · {_spec.sniper_short_txt()}"
                             if sniper else "")
        fig.text(0.055, 0.965, title, color=_TXT, fontsize=15.5,
                 fontweight="bold", ha="left", va="top")
        prior = r.get("prior_close")
        line2_y = 0.932
        if prior:
            chg = price - float(prior)
            pct = chg / float(prior) * 100
            fig.text(0.055, line2_y,
                     f"{fmt(price)} {chg:+,.{dec}f} ({pct:+.2f}%)",
                     color=(_RED if chg < 0 else _GREEN), fontsize=11.5,
                     ha="left", va="top")
        if sniper:
            rconf = rfvg.get("confirming") or {}
            info = (f"{_spec.sniper_replays_txt()} · "
                    f"TP {_spec.sniper_tp_txt()} all out")
            if rconf.get("grade") and rconf.get("label"):
                info = f"grade {rconf['grade']} {rconf['label']} · " + info
            fig.text(0.055, line2_y - 0.028, info,
                     color=_MUT, fontsize=9.5, ha="left", va="top")
        elif conf:
            fig.text(0.055, line2_y - 0.028,
                     f"grade {conf['grade']} {conf['label']} · CE entry"
                     + (f" · {tk['rr']:g}R" if tk and tk.get('rr') else ""),
                     color=_MUT, fontsize=9.5, ha="left", va="top")

        # PD-array context chip: built from the READ's own gap (stored) when
        # it has one, so the words match the text card even when the gap
        # candle has left the charted window; recomputed-gap fallback covers
        # chart-only callers.
        chip = _context_chip(stored or conf, bias)
        if chip:
            chip_y = line2_y - 0.056
            drawn = []
            try:
                rend = fig.canvas.get_renderer()
                cx = 0.055
                for k, (seg, colr) in enumerate(chip):
                    t = fig.text(cx, chip_y, ("" if k == 0 else " · ") + seg,
                                 color=colr, fontsize=9.5, ha="left", va="top")
                    drawn.append(t)
                    cx += t.get_window_extent(rend).width / fig.bbox.width
            except Exception:  # metrics hiccup: same words, one muted line
                for t in drawn:
                    try:
                        t.remove()
                    except Exception:
                        pass
                fig.text(0.055, chip_y, " · ".join(s for s, _ in chip),
                         color=_MUT, fontsize=9.5, ha="left", va="top")

        ax.set_xlim(-1.5, right + 0.5)
        # the stored target can sit beyond this window's own range (it is the
        # READ's dealing-range extreme); keep it in frame or the Target label
        # floats outside the axes and the path arrow clips away
        ymin = min(zone_lo, float(np.min(low)), sl_lvl or zone_lo, price,
                   tp_lvl if tp_lvl is not None else zone_lo)
        ymax = max(zone_hi, float(np.max(h)), entry_lvl or zone_hi, price,
                   tp_lvl if tp_lvl is not None else zone_hi)
        pad = (ymax - ymin) * 0.05
        ax.set_ylim(ymin - pad, ymax + pad)
        step = max(1, n // 5)
        ax.set_xticks(x[::step])
        ax.set_xticklabels([df.index[i].strftime("%H:%M") for i in x[::step]])
        # freshness claim must match the text card sent with this chart: an
        # Alpaca-served read is real-time, everything else keeps the warning
        fresh = ("real-time (IEX)"
                 if str((r or {}).get("source") or "").startswith("alpaca")
                 else "~15m delayed")
        if r.get("stale"):  # market closed: say when the last print was
            fresh = f"last print {r.get('asof') or last_hm + ' CT'}"
        fig.text(0.985, 0.012,
                 f"{now_et:%a %b %d %I:%M %p CT}  ·  {fresh}, your call",
                 color=_MUT, fontsize=7, ha="right", va="bottom")
        # the chip claims one more header line, so give it the room
        fig.subplots_adjust(top=0.850 if chip else 0.885, bottom=0.055,
                            left=0.03, right=0.87)

        # draw the queued right-axis price tags, de-collided. The alert
        # line stays at the true price; only the box slides, offset in
        # points from its anchor so it still hugs the right edge.
        fs, lsp, bpad = 9, 1.3, 0.32  # tag font metrics, mirrored below
        y0, y1 = ax.get_ylim()
        ax_pt = fig.get_figheight() * ax.get_position().height * 72.0
        per = max(y1 - y0, 1e-9) / max(ax_pt, 1e-9)  # data units per point
        hts = [(fs * lsp * (t.count("\n") + 1) + 2 * bpad * fs) * per
               for _, t in tag_q]
        for (y, txt), ty in zip(tag_q, _spread([y for y, _ in tag_q], hts,
                                               y0, y1)):
            ax.annotate(txt, xy=(right, y), xytext=(8, (ty - y) / per),
                        textcoords="offset points", va="center", ha="left",
                        fontsize=fs, fontweight="bold", color="#ffffff",
                        linespacing=lsp,
                        bbox=dict(boxstyle=f"round,pad={bpad}", facecolor=_RED,
                                  edgecolor="none"),
                        annotation_clip=False, zorder=9)

        buf = io.BytesIO()
        fig.savefig(buf, format="png", facecolor=fig.get_facecolor(),
                    bbox_inches="tight")
        return buf.getvalue(), None
    except Exception as e:
        return None, f"couldn't render fvg ({e})"
    finally:
        if fig is not None:
            try:
                plt.close(fig)
            except Exception:
                pass


def render_signal(r: dict):
    """A price chart for one read, with entry/SL/TP lines when the read carries
    a plan. Returns (png_bytes, None) on success or (None, reason). Fully
    guarded: any failure returns (None, reason) and the caller falls back to
    the text card."""
    plt = _mpl()
    if plt is None:
        return None, "charts need matplotlib (not installed here)"
    symbol = r.get("symbol")
    if not symbol:
        return None, "no symbol to chart"
    fig = None
    try:
        import io

        import yfinance as yf

        df = yf.download(symbol, period="2d", interval="5m", prepost=True,
                         progress=False, auto_adjust=False)
        if df is not None and hasattr(df.columns, "levels"):
            df.columns = df.columns.get_level_values(0)
        if df is None or df.empty or "Close" not in df.columns:
            return None, "no intraday bars to chart"
        closes = df["Close"].dropna()
        if closes.empty:
            return None, "no intraday bars to chart"
        if getattr(df.index, "tz", None) is not None:
            try:
                df.index = df.index.tz_convert(CT)
            except (TypeError, ValueError):
                pass
        closes = df["Close"].dropna().tail(120)

        kind = r.get("kind", "stock")
        dec = r.get("decimals", 2)
        sym = r.get("ticker") or r.get("instrument", symbol)
        plan = r.get("plan") or {}
        up = plan.get("direction") == "BUY"

        fig, ax = plt.subplots(figsize=(8, 4.5), dpi=110)
        fig.patch.set_facecolor("#0e0f13")
        ax.set_facecolor("#0e0f13")
        line_color = "#26a69a" if up else "#ef5350"
        ax.plot(closes.index, closes.values, color=line_color, linewidth=1.6)

        def hline(level, color, label):
            if level is None:
                return
            ax.axhline(level, color=color, linewidth=1.2, linestyle="--", alpha=0.9)
            ax.text(closes.index[-1], level, f" {label} {level:,.{dec}f}",
                    color=color, fontsize=9, va="center", ha="left", fontweight="bold")

        if plan:
            hline(plan.get("entry"), "#d0d0d0", "entry")
            hline(plan.get("stop"), "#ef5350", "SL")
            hline(plan.get("target1"), "#7e9e6d", "TP1")
            hline(plan.get("target"), "#26a69a", "TP2")
            title = f"{plan['direction']} {sym}"
        else:
            title = f"{sym}"

        ax.set_title(title, color="#f0f0f0", fontsize=14, fontweight="bold", loc="left")
        ax.tick_params(colors="#8a8d93", labelsize=8)
        for spine in ax.spines.values():
            spine.set_color("#2a2d34")
        ax.grid(True, color="#1c1f26", linewidth=0.6)
        try:
            import matplotlib.dates as mdates
            ax.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M", tz=CT))
        except Exception:
            pass
        stamp = datetime.now(CT).strftime("%a %b %d %I:%M %p CT")
        ax.text(0.99, 0.02, f"{stamp}  ·  ~15m delayed, your call",
                transform=ax.transAxes, color="#5a5d63", fontsize=7,
                ha="right", va="bottom")
        fig.tight_layout()

        buf = io.BytesIO()
        fig.savefig(buf, format="png", facecolor=fig.get_facecolor())
        return buf.getvalue(), None
    except Exception as e:
        return None, f"couldn't render ({e})"
    finally:
        if fig is not None:
            try:
                plt.close(fig)
            except Exception:
                pass
