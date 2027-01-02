"""Daily 3 PM Central recap — grades every alert the bot sent today, figures
out why each one worked or failed, and texts a plain-English summary.

Runs after the close (scheduled 3:05 PM CT weekdays). If the bot sent no
alerts, it still recaps the market and says why staying out was the call.

Grading sources, most honest first:
1. The position book (positions.json) — real tracked entries and exits with
   the prices that were actually alerted.
2. Legacy alerts_sent.jsonl records (pre-upgrade days) — replayed with the
   same approximated pricing the old backtest used.

Usage:
    python recap.py            # build + send today's recap
    python recap.py --dry-run  # print instead of texting
"""

import json
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
import yfinance as yf

import config
import live_params
import market_calendar
import positions as poslib
import storage_io
import strategy_spec
import telegram
from backtest import SLIPPAGE, bs_price, realized_vol
from positions import PositionBook
from scoreboard import load_report
from strategy import StrategyConfig


def yfs_for(cfg, ticker: str) -> str:
    """Ticker -> Yahoo symbol via the live watchlist, falling back to the
    built-in map (same semantics as scanner.yfs_for): a legacy alert on a
    ticker since removed from live_params.json must still grade against its
    real feed symbol, not a bare-ticker guess that fetches nothing."""
    return (cfg.watchlist.get(ticker)
            or StrategyConfig().watchlist.get(ticker, ticker))

ET = ZoneInfo("America/New_York")
CT = ZoneInfo("America/Chicago")  # display timezone ONLY — logic stays ET
ALERTS_FILE = config.ALERTS_JSONL

# = scanner.SESSION_END. Until then the daytime monitoring loop owns settles
# (each cycle monitors BEFORE it recaps, and no monitor runs after the loop
# exits), so a same-day in-memory settle before this moment could text a
# grade the loop then contradicts by persisting a fresher mark minutes later.
SETTLE_AFTER = time(16, 12)


def settle_after(d) -> time:
    """SETTLE_AFTER for that day: twelve minutes after its close, when the
    session loop has stopped and can no longer contradict a settle. 13:12 on a
    half day, the same moment scanner.session_end_for ends that day's loop
    (#189)."""
    try:
        close = market_calendar.session_close(d)
    except (AttributeError, TypeError, ValueError):
        return SETTLE_AFTER
    return SETTLE_AFTER if close != market_calendar.EARLY_CLOSE else time(13, 12)


def et_now():
    return datetime.now(ET)


def fetch_5m(yf_symbol):
    df = yf.download(yf_symbol, period="5d", interval="5m",
                     progress=False, auto_adjust=False)
    if hasattr(df.columns, "levels"):
        df.columns = df.columns.get_level_values(0)
    df.index = df.index.tz_convert(ET)
    return df


def todays_alerts(session_date):
    if not ALERTS_FILE.exists():
        return []
    out = []
    for line in ALERTS_FILE.read_text(encoding="utf-8-sig").splitlines():
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        if rec.get("date") == str(session_date):
            out.append(rec)
    return out


def pct(a, b):
    return (a / b - 1) * 100


def _clock(hms):
    """ET wall clock 'HH:MM:SS' as a datetime on 1900-01-01, or None when it
    will not parse, so one bad record never crashes the whole recap."""
    try:
        return datetime.strptime(str(hms), "%H:%M:%S")
    except (TypeError, ValueError):
        return None


def _t(hms: str) -> str:
    """ET wall clock '10:42:15' -> '9:42 AM CT' (display only). A clock that
    will not parse is shown as 'an unknown time' instead of raising."""
    t = _clock(hms)
    if t is None:
        return "an unknown time"
    return (t - timedelta(hours=1)).strftime("%I:%M %p CT").lstrip("0")


def _t_on(hms: str, leg_date=None, alert_date=None) -> str:
    """_t, with the weekday in front when the leg happened on a different
    day than the alert: a weekly texted Monday and stopped Wednesday reads
    'Wed 8:40 AM CT', not a bare clock time that looks like Monday (#315).
    Same day, or a missing/unparseable date: plain _t. Display only."""
    try:
        if leg_date and alert_date and _clock(hms) is not None:
            d = date.fromisoformat(str(leg_date)[:10])
            if d != date.fromisoformat(str(alert_date)[:10]):
                return f"{d:%a} {_t(hms)}"
    except (TypeError, ValueError):
        pass
    return _t(hms)


def _minutes_between(a: str, b: str, a_date=None, b_date=None) -> int:
    """Minutes from ET clock `a` to ET clock `b`. With dates, the gap spans
    days: a weekly opened Monday 10:20 and stopped Wednesday 09:40 is two
    days of holding, not minus 40 minutes. b_date falls back to a_date.
    A date that will not parse falls back to the same-day clock gap, and a
    clock that will not parse gives None (no gap is known), so one bad record
    never crashes the whole recap."""
    ta, tb = _clock(a), _clock(b)
    if ta is None or tb is None:
        return None
    if a_date:
        try:
            da = date.fromisoformat(str(a_date)[:10])
            db = date.fromisoformat(str(b_date or a_date)[:10])
        except (TypeError, ValueError):
            da = db = None
        if da is not None:
            ta = datetime.combine(da, ta.time())
            tb = datetime.combine(db, tb.time())
    return int((tb - ta).total_seconds() / 60)


def kelechi_tag(reason: str = "", banked_half: bool = False) -> str:
    """A nod to the momentum style the bot trades — ONLY ever added to wins,
    so a green day reads as 'we ran the playbook' instead of boilerplate. The
    strategy IS the Kelechi momentum read (spot the 15-min turn, ride the
    continuation, bank half, trail the flip), so a clean win earns the name."""
    if reason == "momentum flip" or banked_half:
        return (" Classic Kelechi-style trade: caught the momentum turn, "
                "banked half into strength, and trailed the rest.")
    return " Kelechi style: spotted the push early and rode the continuation."


def position_story(p, session=None):
    """Grade a real tracked position. Returns (verdict, story). `session` is
    the recap's day (defaults to the alert day) and only shapes the wording
    of a position that is still open."""
    est_note = ""
    if p.entry_source == "estimate" or "estimat" in (p.last_mark_source or ""):
        est_note = " (some prices were estimates from the stock move; your broker shows real fills)"

    if p.state == "closed" and p.final_pnl_pct is None:
        # settled with no price ever seen (bot down at the close, or the
        # feed was): an honest blank, never an invented result, and never
        # the STILL-OPEN watching line
        return ("NOT GRADED",
                "It expired without the bot ever seeing a price for it, so "
                "it settled without a grade instead of an invented result. "
                "Your broker shows the real outcome." + est_note)
    if p.state != "closed":
        # name this trade's own stop: it can differ from the live setting
        # the closing line quotes, and a trade already past that number must
        # not read like a stop the bot missed
        so_far = poslib.mark_text(p)
        if p.last_mark_pct is not None:
            so_far += " so far"
        try:
            day = date.fromisoformat(str(session or p.date)[:10])
            exp = p.expires_on()
        except (TypeError, ValueError):
            day = exp = None
        if exp is not None and exp <= day:
            # expiring today (or already past) but not settled yet: the
            # 16:05 recap runs before the close is seen, so it must not
            # claim a tomorrow this option does not have
            when = ("expires today" if exp == day
                    else "is past its expiry")
            return (f"STILL OPEN ({so_far})",
                    f"This one {when}, and I have not seen its closing "
                    "price yet. I'll grade it once I do." + est_note)
        return (f"STILL OPEN ({so_far})",
                "This one doesn't expire today. I'm still watching it and "
                "will text the exits as they come. Its hard stop is "
                f"{poslib.stop_level(p):g}%." + est_note)

    total = p.final_pnl_pct
    verdict = "RIGHT ✅" if total > 0 else "WRONG ❌"
    reason = (p.final_exit or {}).get("reason", "")
    exit_t = (p.final_exit or {}).get("time", p.time_et)

    if reason == "stop" and p.half_exit:
        # the runner was stopped AFTER half was banked: say both legs and the
        # whole trade, which can be a win, instead of a failure story (#226)
        h = p.half_exit
        stamp = poslib.stamped_stop(p)
        hit = (f"the rest hit the {stamp:g}% stop" if stamp is not None
               else "the rest hit its hard stop")
        exit_d = (p.final_exit or {}).get("date")
        story = (f"We banked HALF at {h.get('pct', 0):+.0f}% at "
                 f"{_t_on(h.get('time', p.time_et), h.get('date'), p.date)}, "
                 f"then {hit} at {_t_on(exit_t, exit_d, p.date)}. "
                 f"Whole trade: {total:+.0f}%.")
    elif reason == "stop":
        # full datetimes: a stop on a LATER day than the entry is never
        # "right away", even when its clock time is earlier than the entry's
        mins = _minutes_between(p.time_et, exit_t, p.date,
                                (p.final_exit or {}).get("date") or p.date)
        if mins is not None and mins <= 30:
            why = ("the move flipped against us almost right away. Sometimes "
                   "the first push is a fake-out")
        else:
            why = ("the move ran out of gas and the option bled. An option "
                   "that goes nowhere loses value every minute (time decay)")
        peaked = (f" It even peaked at {p.mfe_pct:+.0f}% first, a reminder "
                  "the half-target matters."
                  if p.mfe_pct is not None and p.mfe_pct >= 10 else "")
        stamp = poslib.stamped_stop(p)
        hit = (f"It hit the {stamp:g}% stop" if stamp is not None
               else "It hit its hard stop")
        story = (f"{hit} at "
                 f"{_t_on(exit_t, (p.final_exit or {}).get('date'), p.date)}. "
                 f"Why it failed: {why}. The stop did its job: it kept a bad "
                 f"trade small.{peaked}")
    elif reason in ("momentum flip", "runner give-back"):
        h = p.half_exit or {}
        trigger = (f"once its gain dropped {config.RUNNER_GIVEBACK_PCT:g} "
                   "points from its peak"
                   if reason == "runner give-back" else
                   "once the momentum flipped")
        # name the day of a leg that came after the alert day, same as the
        # stop line (#316): a Wed sell is not a clock time on Monday
        exit_d = (p.final_exit or {}).get("date")
        half_d = h.get("date") if "time" in h else exit_d
        story = (f"We banked HALF at {h.get('pct', 0):+.0f}% at "
                 f"{_t_on(h.get('time', exit_t), half_d, p.date)}, let the "
                 f"rest RUN, and sold the remainder at "
                 f"{(p.final_exit or {}).get('pct', 0):+.0f}% at "
                 f"{_t_on(exit_t, exit_d, p.date)} {trigger}. "
                 f"Whole trade: {total:+.0f}%.")
    elif "expir" in reason:
        h_note = (f" (half was banked at {p.half_exit['pct']:+.0f}% earlier)"
                  if p.half_exit else "")
        if "offline" in reason:
            # the settle reason says 'bot offline at close', but the same
            # shape happens when the bot was up and the FEED died at the
            # bell, so the words only claim what is always true: the close
            # was never seen and the grade uses the last price that was
            story = (f"The bot never saw the close for this one, so this "
                     f"grade uses the last price it did see: "
                     f"{total:+.0f}%{h_note}. Your broker shows the exact "
                     "closing number.")
        elif str(p.expiry) == str(p.date):
            story = (f"It ran into the closing bell and was closed at "
                     f"{total:+.0f}%{h_note}. That's why the bot warns "
                     f"{config.EXPIRY_WARN_MINUTES} minutes before expiry: "
                     "same-day (0DTE) options don't get a tomorrow.")
        else:
            # a weekly held to its expiry is not a 0DTE; it just ran out of
            # days (#258)
            story = (f"It was still open at the closing bell on its expiry "
                     f"day and was closed at {total:+.0f}%{h_note}. That's "
                     f"why the bot warns {config.EXPIRY_WARN_MINUTES} minutes "
                     "before expiry: an option has no next day once it "
                     "expires.")
    else:
        story = f"Closed at {total:+.0f}% ({reason})."
    # "trailed the rest" is only true when the runner was actually trailed
    # out, never when it was stopped (#226) or closed at the bell (#240)
    trailed = reason in ("runner give-back", "momentum flip")
    tag = (kelechi_tag(reason, banked_half=bool(p.half_exit) and trailed)
           if total > 0 else "")
    return verdict, story + tag + est_note


# ---------- legacy grading (pre-upgrade alert records) ----------

def grade_alert(rec, bars, daily_closes, bracket):
    """Replay an old-format alert with approximated pricing (old rules)."""
    session = pd.Timestamp(rec["date"]).date()
    day = bars[bars.index.date == session]
    alert_ts = pd.Timestamp(f"{rec['date']} {rec['time']}").tz_localize(ET)
    after = day[day.index > alert_ts]
    if after.empty:
        return None, None
    sigma = realized_vol(daily_closes, session)
    right = "C" if rec["direction"] == "call" else "P"
    # the 0DTE contract dies at the day's real bell (13:00 on a half day),
    # as the live monitor already prices it; 16:00 gave it 3 phantom hours
    bell = poslib.close_t(session)
    expiry = alert_ts.replace(hour=bell.hour, minute=bell.minute).to_pydatetime()
    T0 = max((expiry - alert_ts.to_pydatetime()).total_seconds(), 0) / (365 * 24 * 3600)
    entry_prem = bs_price(rec["spot"], rec["strike"], T0, sigma, right) * (1 + SLIPPAGE)
    if entry_prem <= 0:
        return None, None

    target, stop = bracket["target_pct"], bracket["stop_pct"]
    best_ret = 0.0
    outcome, outcome_time, final_ret = "time stop", after.index[-1], None
    for ts, row in after.iterrows():
        T = max((expiry - ts.to_pydatetime()).total_seconds(), 0) / (365 * 24 * 3600)
        prem = bs_price(float(row["Close"]), rec["strike"], T, sigma, right) * (1 - SLIPPAGE)
        ret = pct(prem, entry_prem)
        best_ret = max(best_ret, ret)
        final_ret = ret
        if ret <= stop:
            outcome, outcome_time, final_ret = "stop", ts, stop
            break
        if ret >= target:
            outcome, outcome_time, final_ret = "target", ts, target
            break

    t_str = outcome_time.tz_convert(CT).strftime("%I:%M %p CT").lstrip("0")
    if outcome == "target":
        verdict = "RIGHT ✅"
        story = (f"It hit the +{target:g}% profit target at {t_str}. "
                 "Why it worked: the move kept going after we spotted it. "
                 "That's exactly what this setup bets on." + kelechi_tag())
    elif outcome == "stop":
        verdict = "WRONG ❌"
        minutes = int((outcome_time - alert_ts).total_seconds() / 60)
        why = ("the move flipped against us almost right away. Sometimes the "
               "first push up is a fake-out.") if minutes <= 30 else \
              ("the move ran out of gas, and an option that goes nowhere "
               "loses value every minute (that's called time decay).")
        story = (f"It dropped to the {stop:g}% stop at {t_str}. Why it failed: {why} "
                 "The stop did its job: it kept a bad trade small.")
    else:
        if final_ret is not None and final_ret > 0:
            verdict = "RIGHT ✅ (small win)"
            story = (f"Never hit the target, but ended the day up {final_ret:+.0f}%. "
                     "The move was real, just slower than usual. Kelechi style, "
                     "we still got paid.")
        else:
            verdict = "WRONG ❌ (slow loss)"
            story = (f"Never hit the stop, but bled to {final_ret:+.0f}% by the close. "
                     "The market went sideways and time decay ate the option. "
                     + (f"(It actually peaked at +{best_ret:.0f}% during the day, "
                        "a reminder of why taking profits fast matters.)"
                        if best_ret >= 5 else ""))
    return verdict, story


def market_story(spx_day):
    o = float(spx_day["Open"].iloc[0])
    c = float(spx_day["Close"].iloc[-1])
    hi_t = spx_day["High"].idxmax().tz_convert(CT).strftime("%I:%M %p").lstrip("0")
    lo_t = spx_day["Low"].idxmin().tz_convert(CT).strftime("%I:%M %p").lstrip("0")
    move = pct(c, o)
    if move > 0.3:
        mood = "an UP day"
    elif move < -0.3:
        mood = "a DOWN day"
    else:
        mood = "a sideways, choppy day"
    return (f"The S&P opened at {o:,.0f} and closed at {c:,.0f} ({move:+.1f}%), {mood}. "
            f"High of the day came at {hi_t} CT, low at {lo_t} CT.")


def next_session_word(session) -> str:
    """'Tomorrow', or the weekday of the next real session: Friday's recap
    and the one before a holiday must not point at a closed day (#228)."""
    if session is None:
        return "Tomorrow"
    try:
        d = session if isinstance(session, date) else date.fromisoformat(str(session))
        word = market_calendar.day_reference(
            market_calendar.next_trading_day(d), d)
    except (TypeError, ValueError):
        return "Tomorrow"
    return word[:1].upper() + word[1:]


def settle_for_recap(book, session, now) -> list:
    """Settle overdue stragglers IN MEMORY for the recap (save=False). Every
    alert day that still has an open position is swept, not just `session`:
    a weekly alerted Monday that expired today, with the bot down at the
    bell, must not read STILL OPEN FROM EARLIER in today's catch-up recap.
    Same-day settles wait for settle_after (see main). Returns the settled
    positions."""
    settled = []
    if not (session < now.date() or now.time() >= settle_after(now.date())):
        return settled
    days = sorted({str(p.date) for p in book.positions
                   if p.state != "closed" and p.date})
    for d in days:
        settled += book.settle_overdue(d, now, save=False)
    return settled


def _iso_day(v):
    """An ISO date string's date, or None for anything else."""
    try:
        return date.fromisoformat(str(v)[:10]) if v else None
    except (TypeError, ValueError):
        return None


def carried_lines(book, session, last_sent=None) -> list:
    """Trades alerted on an EARLIER day that closed on `session`, or are still
    open into it. OUR ALERTS TODAY lists only alerts texted today, so a weekly
    alerted Monday and given back Wednesday was never in any day's recap; its
    entry day said STILL OPEN and nothing ever followed (#256).

    The close day comes from the final exit's own "date" (#254). A row from
    before that has no exit date and is left out rather than placed on a guessed
    day, the same rule truth_check follows (#248).

    `last_sent` is the last day scanner marked its recap done (state
    "recap_sent": after a send, or after a give-up where a try may have gone
    out; a give-up where every try raised writes "recap_gave_up" instead and
    leaves recap_sent alone). A trade that closed AFTER that day and BEFORE
    `session` closed on a day with no recap (bot down, or the recap failed),
    so no recap ever graded it (#311): it is listed once, here, under its own
    heading. Unknown last_sent: nothing is listed for the gap. Display only."""
    day = str(session)
    sent = _iso_day(last_sent)
    closed, missed, still = [], [], []
    for p in book.positions:
        if not p.date or str(p.date) >= day:
            continue
        if p.state == "closed":
            exit_day = str((p.final_exit or {}).get("date") or "")
            if exit_day == day:
                closed.append(p)
            elif (sent is not None and _iso_day(exit_day) is not None
                  and str(sent) < exit_day < day):
                missed.append(p)
        else:
            still.append(p)
    lines = []
    if closed:
        lines += ["", "CARRIED OVER, CLOSED TODAY:"]
        for p in closed:
            verdict, story = position_story(p)
            when = pd.Timestamp(p.date).strftime("%a")
            head = (f"{'[PAPER] ' if p.paper else ''}{p.ticker} {p.strike:g} "
                    f"{p.direction.upper()} (texted {when} {_t(p.time_et)}): ")
            head += verdict if verdict.startswith("NOT GRADED") \
                else f"WE WERE {verdict}"
            lines += ["", head, story]
    if missed:
        lines += ["", "CARRIED OVER, CLOSED ON A DAY I SENT NO RECAP:"]
        for p in sorted(missed, key=lambda q: (q.final_exit["date"],
                                               q.date, q.time_et)):
            verdict, story = position_story(p)
            shut = _iso_day(p.final_exit["date"])
            head = (f"{'[PAPER] ' if p.paper else ''}{p.ticker} {p.strike:g} "
                    f"{p.direction.upper()} (texted "
                    f"{pd.Timestamp(p.date):%a} {_t(p.time_et)}, closed "
                    f"{shut:%a} {shut.month}/{shut.day}, a day my recap did "
                    "not go out): ")
            head += verdict if verdict.startswith("NOT GRADED") \
                else f"WE WERE {verdict}"
            lines += ["", head, story]
    if still:
        lines += ["", "STILL OPEN FROM EARLIER: " + ", ".join(
            f"{p.ticker} {p.strike:g} {p.direction} "
            f"(texted {pd.Timestamp(p.date):%a}, {poslib.mark_text(p)})"
            for p in still)]
    return lines


def retally_lines(book, session=None) -> list:
    """The daily retally's lines (empty when nothing has settled)."""
    lines = []
    import scoreboard
    records = scoreboard.all_setup_records(book)
    if records:
        lines.append("")
        lines.append("RUNNING RECORD, every closed trade we have tracked:")
        for key, r in records.items():
            ticker, _, direction = key.partition(":")
            extra = (f", {r['ungraded']} more closed with no price"
                     if r.get("ungraded") else "")
            if not r["trades"]:
                lines.append(f"  {ticker} {direction.upper()}: no graded result "
                             f"yet, {r['ungraded']} closed with no price")
                continue
            lines.append(f"  {ticker} {direction.upper()}: hit {r['wins']} of "
                         f"{r['trades']} since {r['first_date']} "
                         f"({r['win_rate']:.0f} of 100){extra}")
        lines.append(f"{next_session_word(session)}'s card on any of these "
                     "carries these same numbers, today included.")
    return lines


def main(require_date=None):
    dry = "--dry-run" in sys.argv
    # the EFFECTIVE settings (live_params-aware), so an alert on a ticker the
    # owner added via live_params.json grades against its real Yahoo symbol
    cfg = live_params.effective()[0]
    backtest = load_report("backtest_results.json")
    # validated, not trusted, and falling back to the ONE shared default:
    # a present-but-null "bracket" makes .get's default unreachable, so the
    # old code handed None straight to bracket["target_pct"] below
    _loaded = (backtest or {}).get("bracket")
    bracket = (dict(_loaded) if poslib.valid_bracket(_loaded)
               else dict(poslib.DEFAULT_OLD_BRACKET))

    spx = fetch_5m("^GSPC")
    session = max(set(spx.index.date))
    # don't grade/suppress the wrong day: if the caller wants today's recap but
    # yfinance hasn't published today's session yet, bail so the caller retries
    # later instead of texting a stale-day recap and marking today done.
    if require_date is not None and str(session) != str(require_date) and not dry:
        print(f"recap: latest session data is {session}, not {require_date}: "
              "yfinance not caught up, skipping so we don't grade the wrong day.")
        return "STALE"
    spx_day = spx[spx.index.date == session]
    day_name = pd.Timestamp(session).strftime("%A %#m/%#d") if sys.platform.startswith("win") \
        else pd.Timestamp(session).strftime("%A %-m/%-d")

    lines = [f"📋 DAILY RECAP: {day_name}", ""]
    lines.append("THE MARKET TODAY: " + market_story(spx_day))
    lines.append("")

    book = PositionBook()
    # Settle overdue stragglers IN MEMORY first (save=False): the catch-up
    # recap after a late reboot must not tell the owner an expired 0DTE is
    # still being watched. positions.json keeps its single daytime writer;
    # the next session's needs_monitoring persists this exact settle, and a
    # --dry-run stays write-free. Same-day settles wait for SETTLE_AFTER so
    # the 16:05 recap during a bell-time feed outage can never text a grade
    # the still-running monitoring loop contradicts minutes later.
    now = et_now()
    # the last day a recap went out (scanner.maybe_recap writes recap_sent
    # after a send, or after a give-up where a try may have gone out), read before
    # today's is marked: closes on the days in between were never graded in
    # any recap (#311)
    last_sent = config.state_get("recap_sent")
    settle_for_recap(book, session, now)
    pos_today = book.for_date(session)
    graded = set()
    if pos_today:
        lines.append("OUR ALERTS TODAY:")
        for p in pos_today:
            verdict, story = position_story(p, session)
            t = _t(p.time_et)
            lines.append("")
            tag = "[PAPER] " if p.paper else ""
            head = (f"{tag}{p.ticker} {p.strike:g} {p.direction.upper()} "
                    f"(texted {t}): ")
            head += verdict if verdict.startswith(("STILL", "NOT GRADED")) \
                else f"WE WERE {verdict}"
            lines.append(head)
            lines.append(story)
            graded.add((p.ticker, p.direction))

    legacy = [r for r in todays_alerts(session)
              if (r["ticker"], r["direction"]) not in graded]
    if legacy and not pos_today:
        lines.append("OUR ALERTS TODAY:")
    if legacy:
        daily_cache = {}
        for rec in legacy:
            yfs = yfs_for(cfg, rec["ticker"])
            bars = spx if yfs == "^GSPC" else fetch_5m(yfs)
            if yfs not in daily_cache:
                d1 = yf.download(yfs, period="1y", interval="1d",
                                 progress=False, auto_adjust=False)
                if hasattr(d1.columns, "levels"):
                    d1.columns = d1.columns.get_level_values(0)
                daily_cache[yfs] = d1["Close"]
            verdict, story = grade_alert(rec, bars, daily_cache[yfs], bracket)
            if verdict is None:
                continue
            t = (pd.Timestamp(f"{rec['date']} {rec['time']}")
                 - pd.Timedelta(hours=1)).strftime("%I:%M %p").lstrip("0")
            lines.append("")
            lines.append(f"{rec['ticker']} {rec['strike']:g} "
                         f"{rec['direction'].upper()} (texted {t} CT): "
                         f"WE WERE {verdict}")
            lines.append(story)

    if not pos_today and not legacy:
        first_hr = spx_day[spx_day.index.time <= cfg.entry_end]
        drift = pct(float(first_hr["Close"].iloc[-1]), float(first_hr["Open"].iloc[0])) \
            if len(first_hr) else 0.0
        if drift < 0:
            # name the down-side setups off the live allow-list: saying "we only
            # alert calls" was wrong the moment a put joined the list
            puts = sorted(s.split(":")[0] for s in
                          strategy_spec.get().allowed_setups
                          if s.endswith(":put"))
            why_quiet = (("the morning was moving DOWN, and the only down-side "
                          f"setup we alert is {', '.join(puts)}, which never "
                          "triggered") if puts else
                         ("the morning was moving DOWN, and every setup on our "
                          "allow-list is a call (up) setup"))
        else:
            why_quiet = (f"no setup cleared our quality bar "
                         f"({strategy_spec.get().floor_sentence()}) "
                         "during the morning window")
        lines.append(f"OUR TRADES TODAY: none. The bot stayed quiet because {why_quiet}. "
                     "No text = no trade. Sitting out is a position too.")

    # The daily retally. Owner instruction 2026-09-16: at the end of the day,
    # add up what we took and what hit, per setup, so the next alert on that
    # same ticker carries a denominator that already includes today.
    lines += carried_lines(book, session, last_sent)
    lines += retally_lines(book, session)

    lines.append("")
    lines.append(f"{next_session_word(session)}: same plan. Wait for the "
                 f"text, sell half at "
                 f"+{config.TP_HALF_PCT:g}%, let the rest run and sell when I say "
                 f"its gain dropped {config.RUNNER_GIVEBACK_PCT:g} points from "
                 f"its peak, and honor the {config.STOP_PCT:g}% stop.")
    msg = "\n".join(lines)
    if dry:
        print(msg)
        return []
    errors = telegram.send(msg)
    print("Recap sent." if not errors else f"Errors: {errors}")
    res = storage_io.append_text(config.ALERTS_LOG,
                                 f"--- recap sent for {session}\n{msg}\n\n")
    if not res.ok:
        print(f"alerts.log line not saved ({res.status}: {res.error})")
    return errors


if __name__ == "__main__":
    main()
