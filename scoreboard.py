"""Live scoreboard built from tracked positions, plus the Friday weekly report.

Honesty design:
- Cards quote backtest numbers (clearly labeled) only until the scoreboard
  holds LIVE_STATS_MIN_TOTAL closed signals AND LIVE_STATS_MIN_SETUP for the
  specific setup — then real results take over automatically.
- Live EV subtracts SPREAD_COST_PCT because live tracking is mid-to-mid and
  nobody actually fills at the mid. Backtest EV does NOT subtract it again —
  the backtest already charges 1.5% slippage each way plus per-contract fees.
- Every signal stores both the new-rules result and an old-rules shadow
  result (a target/stop bracket pinned on the position at entry) on the same
  prices, so the weekly comparison is apples to apples.

Usage:
    python scoreboard.py            # print the current scoreboard
    python scoreboard.py --weekly   # print this week's report
    python scoreboard.py --send     # send the weekly report to Telegram
"""

import json
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from datetime import date, timedelta
from pathlib import Path

import config
import strategy_spec
from positions import PositionBook, mark_text, stamped_stop, valid_bracket

REPORTS_DIR = Path(__file__).parent / "reports"


def load_report(name: str):
    path = REPORTS_DIR / name
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (json.JSONDecodeError, OSError):
        return None


def _stats(pcts: list):
    if not pcts:
        return None
    wins = [p for p in pcts if p > 0]
    losses = [p for p in pcts if p <= 0]
    return {
        "trades": len(pcts),
        "win_rate": len(wins) / len(pcts) * 100,
        "avg_win_pct": sum(wins) / len(wins) if wins else 0.0,
        "avg_loss_pct": sum(losses) / len(losses) if losses else 0.0,
        "expectancy_pct": sum(pcts) / len(pcts),
    }


def live_stats(book: PositionBook):
    """(per-setup stats dict, total closed count) from real tracked signals."""
    per = {}
    for p in book.closed():
        per.setdefault(p.setup_key(), []).append(p.final_pnl_pct)
    return {k: _stats(v) for k, v in per.items()}, sum(len(v) for v in per.values())


def setup_record(book: PositionBook, ticker: str, direction: str):
    """The running LIVE record for one exact setup, counted from trade one.

    Deliberately separate from stats_for_card. That one decides which stats the
    card QUOTES as the setup's expectancy, and it holds off on live numbers
    until there are enough of them to mean something, which is right for a
    number presented as an edge.

    This is the owner's running tally (2026-09-16). He wants every alert to say
    how many times that exact trade has been taken and how many of them hit, so
    that he, Ryan and Kelechi can judge it themselves, and he wants the
    denominator to grow as trades close so tomorrow's card counts today's
    result. It therefore reports from the very first closed trade and never
    waits for a threshold.

    A trade that closed without the bot ever seeing a price has no result, so
    it is left OUT of the denominator rather than counted as a loss, and the
    count of those is returned so the card can say so out loud. Returns None
    when nothing has closed yet."""
    key = f"{ticker}:{direction}"
    # settled(), not closed(): closed() already drops the ungraded trades, so
    # counting from it made "ungraded" always 0 (issue #56)
    closed = [p for p in book.settled() if p.setup_key() == key]
    graded = [p for p in closed if p.final_pnl_pct is not None]
    if not closed:
        return None
    wins = sum(1 for p in graded if p.final_pnl_pct > 0)
    return {"trades": len(graded), "wins": wins,
            "win_rate": 100.0 * wins / len(graded) if graded else None,
            "first_date": min(p.date for p in (graded or closed)),
            "ungraded": len(closed) - len(graded)}


def recent_record(book: PositionBook, ticker: str, direction: str, last_n: int):
    """setup_record's count over only the most recent `last_n` graded trades.

    The all-time tally mixes rule eras (the old -90 stop, estimate-priced
    entries), so the gate below reads the recent stretch instead. Ungraded
    trades are left out exactly as setup_record leaves them out. None when
    nothing is graded."""
    key = f"{ticker}:{direction}"
    graded = [p for p in book.closed()
              if p.setup_key() == key and p.final_pnl_pct is not None]
    graded = graded[-int(last_n):] if last_n and last_n > 0 else []
    if not graded:
        return None
    wins = sum(1 for p in graded if p.final_pnl_pct > 0)
    return {"trades": len(graded), "wins": wins,
            "win_rate": 100.0 * wins / len(graded)}


def live_gate(book: PositionBook, ticker: str, direction: str):
    """(may_alert, recent record or None): the setup's OWN live results.

    Owner instruction 2026-11-15. The backtest floor decides whether a setup
    is good on paper; this decides whether it is still good in real alerts. A
    setup is blocked once its last LIVE_GATE_WINDOW graded trades hit under
    MIN_WINRATE, rounded the way every card rounds it. It is not judged at all
    until it has LIVE_STATS_MIN_SETUP graded trades, so three unlucky alerts
    cannot switch a setup off. LIVE_GATE_WINDOW = 0 turns the check off.

    A blocked setup takes no new trades, so its record stops moving and it
    stays blocked until the owner turns it back on. That is deliberate: coming
    back is a decision, not something a quiet week does on its own."""
    window = int(config.LIVE_GATE_WINDOW)
    if window <= 0:
        return True, None
    rec = recent_record(book, ticker, direction, window)
    if rec is None or rec["trades"] < config.LIVE_STATS_MIN_SETUP:
        return True, rec
    return round(rec["win_rate"]) >= config.MIN_WINRATE, rec


def all_setup_records(book: PositionBook) -> dict:
    """Every setup's running record, keyed by setup key, for the daily retally."""
    out = {}
    for key in sorted({p.setup_key() for p in book.settled()}):
        ticker, _, direction = key.partition(":")
        record = setup_record(book, ticker, direction)
        if record:
            out[key] = record
    return out


def _bracket_drift(report) -> str:
    """'stop -70; the bot now trades stop -50' when the report declares exit
    rules that differ from config, else ''. Read from the report and config,
    never typed (#101)."""
    rules = (report or {}).get("rules")
    if not isinstance(rules, dict):
        return ""
    was, now = [], []
    for key, live, name in (("tp_half_pct", config.TP_HALF_PCT, "take-half"),
                            ("stop_pct", config.STOP_PCT, "stop"),
                            ("runner_giveback_pct", config.RUNNER_GIVEBACK_PCT,
                             "give-back")):
        v = rules.get(key)
        if isinstance(v, (int, float)) and not isinstance(v, bool) and v != live:
            was.append(f"{name} {v:g}")
            now.append(f"{name} {live:g}")
    if not was:
        return ""
    return f"{', '.join(was)}; the bot now trades {', '.join(now)}"


def stats_for_card(ticker: str, direction: str, book: PositionBook,
                   backtest_old, backtest_new):
    """What the card quotes, with its honest label. Live beats backtest once
    there's enough real data; new-rules backtest beats old-rules backtest
    because it matches the exits the card actually recommends."""
    key = f"{ticker}:{direction}"
    live, total = live_stats(book)
    if (total >= config.LIVE_STATS_MIN_TOTAL and key in live
            and live[key]["trades"] >= config.LIVE_STATS_MIN_SETUP):
        s = dict(live[key])
        s["ev_pct"] = s["expectancy_pct"] - config.SPREAD_COST_PCT
        s["label"] = f"LIVE RESULTS: {s['trades']} real tracked signals"
        s["costs_note"] = "after est. spread"
        s["source"] = "live"
        return s
    old = (backtest_old or {}).get("per_setup", {}).get(key)
    new = (backtest_new or {}).get("per_setup", {}).get(key)
    if new:
        s = dict(new)
        s["ev_pct"] = s["expectancy_pct"]  # slippage+fees already inside
        s["label"] = ("NEW-RULES BACKTEST, approx pricing; live stats take "
                      f"over after {strategy_spec.get().live_stats_min_total} "
                      "signals")
        s["costs_note"] = "after est. costs"
        drift = _bracket_drift(backtest_new)
        if drift:
            # the report's own declared exits differ from what config runs:
            # its loss sizes and EV describe a bracket the bot no longer
            # trades, so the card says which one it measured (#101)
            s["label"] += f"; measured under {drift}"
        s["source"] = "backtest_new"
        s["old_win_rate"] = old["win_rate"] if old else None
        return s
    if old:
        s = dict(old)
        s["ev_pct"] = s["expectancy_pct"]
        s["label"] = ("OLD-RULES BACKTEST: live stats take over after "
                      f"{strategy_spec.get().live_stats_min_total} signals")
        s["costs_note"] = "after est. costs"
        s["source"] = "backtest_old"
        return s
    return None


def _old_rules_label(both) -> str:
    """Name the OLD side by the bracket(s) the shadows were actually judged
    under. Brackets are pinned per position at entry, so one week can mix
    several; exact numbers are quoted only when every trade shares one pin.
    Legacy unpinned trades were judged under whichever bracket was loaded on
    each monitoring day, which the record no longer knows, so any of those
    also drops the numbers rather than guess."""
    pins = set()
    for p in both:
        b = getattr(p, "old_bracket", None)
        if not valid_bracket(b):
            return "OLD exit rules (each trade's own entry-day bracket)"
        pins.add((b["target_pct"], b["stop_pct"]))
    if len(pins) == 1:
        t, s = next(iter(pins))
        return f"OLD exit rules ({t:+g}/{s:g})"
    return "OLD exit rules (each trade's own entry-day bracket)"


def _week_bounds(today: date):
    monday = today - timedelta(days=today.weekday())
    return monday, monday + timedelta(days=4)


def _fmt_d(d: date) -> str:
    return f"{d.month}/{d.day}"


def _exit_day(p) -> date:
    """The final exit's own date, or date.min when the row has none."""
    try:
        return date.fromisoformat(str((p.final_exit or {}).get("date") or ""))
    except ValueError:
        return date.min


def weekly_report(book: PositionBook, backtest_old, backtest_new,
                  today: date) -> str:
    monday, friday = _week_bounds(today)
    closed = book.closed()
    week = [p for p in closed
            if monday <= date.fromisoformat(p.date) <= friday]
    still_open = [p for p in book.positions if p.state != "closed"]
    # settled with no price ever seen: not in closed(), but the alert DID go
    # out, so the week must not read as "nothing passed the filter" (#234)
    unpriced = [p for p in book.settled() if p.final_pnl_pct is None
                and monday <= date.fromisoformat(p.date) <= friday]
    n_unp = len(unpriced)
    unp_txt = (f"{n_unp} more closed without a price ever being seen and "
               f"{'is' if n_unp == 1 else 'are'} left out of these numbers."
               if n_unp else "")
    # alerted this week and not closed yet: the alert DID go out, so the week
    # must not read as "nothing passed the filter" either. Keyed on the entry
    # date, the same as `week`.
    open_week = [p for p in still_open
                 if monday <= date.fromisoformat(p.date) <= friday]
    n_open = len(open_week)
    open_txt = (f"{n_open} more {'is' if n_open == 1 else 'are'} still open "
                "with no result yet." if n_open else "")
    # alerted in an EARLIER week and closed this week: the week it was
    # texted reported it as still open, and no week keyed on entry date
    # ever reports its result. The close day comes from the final exit's own
    # "date", the same rule recap.carried_lines follows; a row with no exit
    # date is left out rather than placed on a guessed day.
    carried = [p for p in book.settled()
               if date.fromisoformat(p.date) < monday
               and monday <= _exit_day(p) <= friday]

    lines = [f"📊 WEEKLY SCOREBOARD, week of {_fmt_d(monday)}-{_fmt_d(friday)}", ""]
    add = lines.append

    if not week and n_open:
        add(f"Signals this week: {n_open + n_unp}, none with a graded "
            "result yet.")
        add(f"{n_open} {'is' if n_open == 1 else 'are'} still open with no "
            "result yet; the result is reported the week it closes.")
        if n_unp:
            add(f"{n_unp} closed without a price ever being seen, so there "
                "is no win or loss to count. Your broker shows the real "
                "outcome.")
    elif not week and n_unp:
        add(f"Signals this week: {n_unp}, none with a graded result. "
            f"{'It' if n_unp == 1 else 'All of them'} closed without a price "
            "ever being seen, so there is no win or loss to count. Your "
            "broker shows the real outcome.")
    elif not week:
        add("Signals this week: 0. Nothing passed the filter. Sitting out "
            "was the trade. No text = no trade, and that's working as designed.")
    else:
        s = _stats([p.final_pnl_pct for p in week])
        n_w = sum(1 for p in week if p.final_pnl_pct > 0)
        n_l = sum(1 for p in week if p.final_pnl_pct <= 0)
        add(f"Signals this week: {s['trades']} "
            f"({n_w} win{'s' if n_w != 1 else ''}, "
            f"{n_l} loss{'es' if n_l != 1 else ''})")
        if unp_txt:
            add(unp_txt)
        if open_txt:
            add(open_txt)
        # _stats reports 0.0 for a side with no trades; on this card that
        # read as a real "+0%" average. A week with no losses has none.
        n_win = sum(1 for p in week if p.final_pnl_pct > 0)
        win_txt = (f"{s['avg_win_pct']:+.0f}%" if n_win
                   else "n/a (no wins)")
        loss_txt = (f"{s['avg_loss_pct']:+.0f}%" if n_win < len(week)
                    else "n/a (no losses)")
        add(f"Average win: {win_txt} | Average loss: {loss_txt}")
        peaks = [p.mfe_pct for p in week if p.mfe_pct is not None]
        if peaks:
            avg_peak = sum(peaks) / len(peaks)
            add(f"Average peak before exit: {avg_peak:+.0f}% "
                "(how high trades got before we left)")
        add("")
        new_total = sum(p.final_pnl_pct for p in week)
        # the hard stop is stamped per trade, so one week can mix stops (a
        # trade opened before the setting moved, a legacy row with no stamp).
        # Quote the number only when every trade shares one stamp, the same
        # rule _old_rules_label applies to the OLD side.
        stamps = {stamped_stop(p) for p in week}
        stop_txt = (f"stop {next(iter(stamps)):g}"
                    if len(stamps) == 1 and None not in stamps
                    else "each trade's own entry stop")
        add(f"NEW exit rules (half at +{config.TP_HALF_PCT:g} → let the runner "
            f"give back {config.RUNNER_GIVEBACK_PCT:g} off peak → {stop_txt}):")
        add(f"  this week: {new_total:+.0f}% summed across {len(week)} "
            f"trade{'s' if len(week) != 1 else ''} "
            f"({new_total / len(week):+.0f}% per trade on average)")
        # The verdict must compare both rule sets on the SAME trades. A shadow
        # that never closed (non-comparable marks all day) has no old-rules
        # result, so its trade stays out of BOTH sides of the diff instead of
        # silently padding the NEW total.
        both = [p for p in week if (p.old_rules or {}).get("exit_pct") is not None]
        if both:
            old_total = sum(p.old_rules["exit_pct"] for p in both)
            new_matched = sum(p.final_pnl_pct for p in both)
            old_label = _old_rules_label(both)
            if len(both) < len(week):
                add(f"{old_label} on the {len(both)} of {len(week)} "
                    f"trades where the old shadow finished: {old_total:+.0f}%")
                add(f"NEW rules on those same {len(both)} trades: {new_matched:+.0f}%")
            else:
                add(f"{old_label} on the exact same entries: {old_total:+.0f}%")
            diff = new_matched - old_total
            pts = round(abs(diff))
            if pts == 0:
                # a gap that prints as 0 points has no winner to name
                add("This week's winner: a tie, the two rule sets finished "
                    "within 1 point of each other")
            else:
                winner = "NEW" if diff > 0 else "OLD"
                add(f"This week's winner: {winner} rules by {pts} "
                    f"point{'s' if pts != 1 else ''}")
        if any(p.paper for p in week):
            add("[PAPER]: some or all of this week's signals were practice mode.")
    if carried:
        add("")
        add("Closed this week from earlier weeks (not in this week's numbers "
            "above): " + ", ".join(
                f"{'[PAPER] ' if p.paper else ''}{p.ticker} {p.strike:g} "
                f"{p.direction} (texted {_fmt_d(date.fromisoformat(p.date))}, "
                + (f"closed {p.final_pnl_pct:+.0f}%)"
                   if p.final_pnl_pct is not None
                   else "closed without a price ever being seen)")
                for p in carried))
    # the higher take-profit test runs on recorded quotes and only measures;
    # exit_shadow.weekly_lines never raises, so it cannot cost the report
    import exit_shadow
    add("")
    lines.extend(exit_shadow.weekly_lines(book, today))
    if still_open:
        add("")
        add("Still open: " + ", ".join(
            f"{p.ticker} {p.strike:g} {p.direction}"
            f" ({mark_text(p)})"
            for p in still_open))
    add("")

    if closed:
        s_all = _stats([p.final_pnl_pct for p in closed])
        first = min(p.date for p in closed)
        ev_live = s_all["expectancy_pct"] - config.SPREAD_COST_PCT
        add(f"ALL-TIME: {s_all['trades']} "
            f"signal{'s' if s_all['trades'] != 1 else ''} since {first}. "
            f"Win rate {s_all['win_rate']:.0f}%. "
            f"Expected value per trade: {ev_live:+.1f}% after est. spread.")
        claims = []
        if backtest_old:
            claims.append(f"old-rules backtest claimed "
                          f"{backtest_old['overall']['win_rate']:.0f}% wins")
        if backtest_new and backtest_new.get("overall"):
            claims.append(f"new-rules backtest claimed "
                          f"{backtest_new['overall']['win_rate']:.0f}% wins")
        if claims:
            add("For comparison: " + "; ".join(claims) + ".")
        if s_all["trades"] < config.LIVE_STATS_MIN_TOTAL:
            add(f"Still early: live stats take over the cards at "
                f"{config.LIVE_STATS_MIN_TOTAL} signals "
                f"({s_all['trades']} so far).")
    add("")
    # the next real session: four Mondays a year are market holidays (#230)
    import market_calendar
    nxt = market_calendar.day_reference(
        market_calendar.next_trading_day(today), today)
    add(f"Same plan {nxt}: wait for the text, honor the exits. "
        "No trade is forced.")
    return "\n".join(lines)


def main():
    from datetime import datetime
    from zoneinfo import ZoneInfo
    book = PositionBook()
    today = datetime.now(ZoneInfo("America/New_York")).date()
    bt_old = load_report("backtest_results.json")
    bt_new = load_report("backtest_new_rules.json")
    text = weekly_report(book, bt_old, bt_new, today)
    if "--send" in sys.argv:
        import telegram
        errors = telegram.send(text)
        print("Weekly report sent." if not errors else f"Errors: {errors}")
    else:
        print(text)


if __name__ == "__main__":
    main()
