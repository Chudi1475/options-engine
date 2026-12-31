"""Every Telegram message the bot can send, in one place.
Written so a 6th grader can read every card. Cosmetics live here —
no trading logic."""

import re
from datetime import date, datetime, timedelta

import config
import fvg
import market_calendar
import positions as poslib
import strategy_spec

TIERS = [
    (85.0, "🟢🌟", "GREAT ODDS"),
    (80.0, "🟢", "GOOD ODDS"),
    (75.0, "🟠", "DECENT ODDS"),
    (70.0, "🔴", "RISKY"),
    (0.0, "⚪", "BELOW THE BAR"),
]

MODE_EMOJI = {"green": "🟢", "yellow": "🟡", "red": "🔴"}


def tier_for(win_rate: float):
    # rounded first — 69.77% displays as 70 everywhere, so it tiers as 70
    for floor, emoji, label in TIERS:
        if round(win_rate) >= floor:
            return emoji, label
    return "⚪", "?"


def fmt_day(d: date) -> str:
    return f"{d.month}/{d.day}"


def expiry_str(expiry: date, today: date) -> str:
    # /calls hands in expiry_for's datetime (the day at its close). A datetime
    # never equals a date, so compare calendar days or TODAY can't show (#218)
    if isinstance(expiry, datetime):
        expiry = expiry.date()
    if isinstance(today, datetime):
        today = today.date()
    if expiry == today:
        return f"TODAY {fmt_day(expiry)}"
    return f"{expiry.strftime('%a')} {fmt_day(expiry)}"


def disp_ticker(ticker: str) -> str:
    return "SPXW" if ticker == "SPX" else ticker


def _and_join(items: list) -> str:
    """"a", "a and b", "a, b and c"."""
    if len(items) <= 2:
        return " and ".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


def _cap(text: str) -> str:
    """Upper-case the first letter only (str.capitalize lowers the rest)."""
    return text[:1].upper() + text[1:]


def holiday_card(closures: list, today: date, back_on: date) -> str:
    """The heads-up the evening before the market is shut. Deliberately short:
    what day, why, no trades, when we are back. Nothing else.

    closures is [(date, name)] in date order, so a closure sitting next to a
    weekend reads as one message instead of two. back_on is the next real
    session, which is how the reader knows the quiet is expected rather than
    the bot being broken."""
    if not closures:
        return ""
    days = [market_calendar.day_reference(d, today) for d, _ in closures]
    names = [market_calendar.display_name(d, n) for d, n in closures]
    when = _and_join(days)
    if len(closures) == 1:
        line = f"{_cap(when)} is {names[0]}."
    elif len(set(names)) == 1:
        # one reason for the whole run: "Monday and Tuesday are hurricane."
        line = f"{_cap(when)} are {names[0]}."
    else:
        # each day with its own reason, so no day is left without one
        parts = [f"{d} is {n}" for d, n in zip(days, names)]
        line = _cap(_and_join(parts)) + "."
    back = market_calendar.day_reference(back_on, today)
    # Thanksgiving is the case that forces this: the closure notice goes out
    # Wednesday, Thursday is shut, and the short Friday would never get
    # announced at all because no session sits between it and the notice. So
    # the return day carries its own warning when it is a half day.
    if market_calendar.is_early_close(back_on):
        tail = (f"Back at it {back}, and it is a short one, the market closes "
                "at 12:00 PM CT.")
    else:
        tail = f"Back at it {back}."
    return "\n".join([
        f"📅 NO TRADING {when.upper()}",
        "",
        f"{line} The market is closed, so no trades will be sent.",
        tail,
    ])


def half_day_card(day: date, reason: str, today: date) -> str:
    """The evening-before note for a 12:00 PM CT early market close."""
    when = market_calendar.day_reference(day, today)
    return "\n".join([
        f"📅 SHORT DAY {when.upper()}",
        "",
        f"{when.capitalize()} is {reason}, so the market closes early at "
        "12:00 PM CT.",
        "Setups still go out. Everything just wraps up at noon instead of the usual 3:00 PM CT.",
    ])


def contract_str(pos) -> str:
    return f"{disp_ticker(pos.ticker)} {pos.strike:g} {pos.direction.upper()}"


def entry_window_ct(cfg) -> str:
    """The EFFECTIVE entry window as Central-time card text, e.g.
    '8:45-9:30 AM CT'. cfg holds ET times; the cards speak CT (ET minus one
    hour, both zones flip DST the same day). Rendering from cfg keeps every
    window sentence truthful after a live_params.json override."""
    def _ct(t):
        return (datetime(2000, 1, 1, t.hour, t.minute)
                - timedelta(hours=1)).strftime("%I:%M %p").lstrip("0")
    a, b = _ct(cfg.entry_start), _ct(cfg.entry_end)
    if a[-2:] == b[-2:]:
        a = a[:-3]  # both edges share AM/PM: say it once ("8:45-9:30 AM")
    return f"{a}-{b} CT"


def option_line(ticker: str, mn: dict, expiry=None, today=None) -> str:
    """One compact, scannable line for a ticker's live read, in the order:
    STOCK -> action+type (BUY CALL / BUY PUT) -> strike -> expiry -> win rate.
    `mn` is a market_tools.market_now() result; expiry is a date or None."""
    disp = disp_ticker(ticker)
    if mn.get("error"):
        return f"{disp}: not on the watchlist"
    if mn.get("note"):  # market closed / no data yet
        return f"{disp}: {mn['note'].rstrip('.').lower()}"
    setup = mn.get("live_setup")
    price = mn.get("price")
    pstr = f"${price:g}" if price is not None else "?"
    if not setup:
        if not mn.get("in_entry_window"):
            win = mn.get("entry_window_ct") or "8:45-9:30 AM CT"
            return f"{disp}  no setup yet (entry window is {win}, now {pstr})"
        mom = mn.get("momentum_15min_pct")
        mtxt = f"{mom:+.2f}%" if mom is not None else "n/a"
        return f"{disp}  no live setup (now {pstr}, 15m momentum {mtxt})"
    arrow = "📈" if setup["direction"] == "call" else "📉"
    typ = setup["direction"].upper()
    wr = setup.get("win_rate")
    wtxt = f"wins {wr:g} of 100" if wr is not None else "win rate n/a"
    flag = "✅ alert-worthy" if setup.get("would_alert") else "⚪ below the bar"
    if today is None:
        # ET, never the container date: the cloud box runs on UTC, where the
        # naive date is already tomorrow from about 8pm ET
        from zoneinfo import ZoneInfo
        today = datetime.now(ZoneInfo("America/New_York")).date()
    exp = f"  exp {expiry_str(expiry, today)}" if expiry else ""
    return f"{disp}  {arrow} BUY {typ}  {setup['strike']:g}{exp}  · {wtxt} {flag}"


ICONS = {"gold": "🪙", "forex": "💱", "stock": "📊", "crypto": "🟠"}


def fmt_price(price, kind: str, dec: int = 2) -> str:
    """One place for instrument price formatting: forex prints bare (1.0832),
    everything else gets a $, and decimals come from the read (so sub-dollar
    crypto like SHIB keeps real digits instead of rounding to $0.00)."""
    if price is None:
        return "?"
    s = f"{price:,.{dec}f}"
    return s if kind == "forex" else f"${s}"


def fmt_lvl(x, dec: int = 2) -> str:
    """A bare price level (SL/TP/risk) with thousands separators, no currency."""
    return "?" if x is None else f"{x:,.{dec}f}"


def macro_line(r: dict) -> str:
    """The compact answer for ANY non-core symbol (gold, forex, crypto, a
    looked-up stock). When the read carries a clean directional PLAN it renders
    as a trade ticket (BUY/SELL, SL, TP). When it's chop or the market's closed
    it falls back to the plain read + a 'wait' note."""
    if r.get("error"):
        return r["error"]
    if r.get("note"):
        return f"{r.get('instrument', 'that')}: {r['note']}"
    if r.get("plan"):
        return signal_card(r)
    return read_card(r)


def signal_card(r: dict) -> str:
    """The trade ticket: clean and scannable, like a real signal.
        🪙 SELL XAUUSD  @ 4,077.56
        SL: 4,081.4   (risk 3.8)
        TP: 4,069.9   (reward 7.6, 2R)
    Built only from the read's real numbers — never a fabricated level."""
    kind = r.get("kind", "stock")
    dec = r.get("decimals", 2)
    icon = ICONS.get(kind, "📊")
    sym = r.get("ticker") or r.get("instrument", "?")
    p = r["plan"]
    dot = "🟢" if p["direction"] == "BUY" else "🔴"
    verb = p["direction"]
    if kind == "stock":  # a stock is traded as options, not spot
        verb = "BUY CALLS" if p["direction"] == "BUY" else "BUY PUTS"
    lines = [f"{icon} {dot} {verb} {sym}  @ {fmt_price(p['entry'], kind, dec)}"]
    lines.append(f"SL: {fmt_lvl(p['stop'], dec)}   (risk {fmt_lvl(p['risk'], dec)})")
    if p.get("target1") is not None:
        lines.append(f"TP1: {fmt_lvl(p['target1'], dec)}   "
                     "(1R: a win here equals what the stop risks. Bank half, move stop to entry)")
    lines.append(f"TP2: {fmt_lvl(p['target'], dec)}   "
                 "(2R: twice what the stop risks. Let it run)")
    if kind == "stock":
        lines.append("(levels are on the stock; trade it as the calls/puts)")
    if r.get("asof"):
        # freshness must follow the read's actual source: an Alpaca-served
        # read is real-time, and calling it delayed would be its own lie
        fresh = ("real-time (IEX)"
                 if str(r.get("source") or "").startswith("alpaca")
                 else "~15m delayed")
        lines.append(f"price as of {r['asof']}, {fresh}, confirm live before you click.")
    why = _why_line(r)
    if why:
        lines.append(why)
    size = _size_line(r)
    if size:
        lines.append(size)
    if p.get("weak"):
        lines.append("lower conviction: this push fights the 20-day trend, go lighter.")
    conv = _conviction_line(r)
    if conv:
        lines.append(conv)
    if r.get("event_warning"):
        lines.append(r["event_warning"])
    lines.append("read only, not auto-traded. Your call.")
    return "\n".join(lines)


# plain-English readings of the FVG dict fields users would otherwise see raw
_GAP_STATE = {
    "unmitigated": "still unfilled",
    "entered": "partly refilled",
    "ce_tapped": "refilled to its midpoint",
    "filled": "fully refilled",
    "inverted": "broken through, now working the other way",
}
_GAP_ZONE = {
    "discount": "in the cheap half of the range",
    "premium": "in the expensive half of the range",
    "equilibrium": "in the middle of the range",
}


def _conviction_line(r: dict) -> str:
    """Conviction 'high' is the verified SNIPER pattern: quote the measured
    record strategy_spec reads from its report file (fvg.SNIPER_MEASURED is
    only the offline fallback). Anything below high gets no measured claim,
    so no line."""
    conf = (r.get("fvg") or {}).get("confirming")
    if r.get("conviction") == "high" and conf:
        dec = r.get("decimals", 2)
        tk = conf.get("ticket") or {}
        if all(tk.get(k) is not None for k in ("entry", "stop", "target")):
            spec = strategy_spec.get()
            return (f"SNIPER setup: wins {spec.sniper.of_100()} "
                    f"({spec.sniper.trades} replays). "
                    f"entry {fmt_lvl(tk['entry'], dec)}, "
                    f"stop {fmt_lvl(tk['stop'], dec)}, "
                    f"target {fmt_lvl(tk['target'], dec)} "
                    f"({spec.sniper_tp_txt()}: a win banks "
                    f"{spec.sniper_tp_r * 100:g}% of what the stop risks). "
                    "chart coming.")
        # high without a sniper ticket should not happen; stay honest, no
        # measured claim, just the structure in plain words
        side = "bullish" if conf["polarity"] == "bull" else "bearish"
        state = _GAP_STATE.get(conf["state"], conf["state"])
        zone = _GAP_ZONE.get(conf["pd_zone"], conf["pd_zone"])
        return (f"holds conviction: a grade {conf['grade']} {side} price gap "
                f"on the chart from {fmt_lvl(conf['bottom'], dec)} to "
                f"{fmt_lvl(conf['top'], dec)}, {state}, {zone}. chart coming.")
    return ""


def _why_line(r: dict) -> str:
    """One honest sentence on WHY, straight from the read's numbers."""
    bits = []
    mom = r.get("momentum_15min_pct")
    if mom is not None:
        bits.append(f"15m momentum {mom:+.2f}%")
    vs = r.get("vs_20day_avg")
    if vs:
        bits.append(f"{vs} the 20-day")
    return ("why: " + ", ".join(bits)) if bits else ""


def _size_line(r: dict):
    """Optional sizing. For gold the contract is well-defined (1 lot = 100 oz,
    a $1 move = $100/lot), so when the account size is known we can suggest a
    lot count that risks exactly RISK_PER_TRADE_PCT at the stop. Forex/crypto
    only get the percent framing (pip value varies by broker). A stock plan is
    traded as options, so its dollar risk is the premium, not the stop distance."""
    p = r.get("plan") or {}
    risk_pts = p.get("risk")
    if not risk_pts or risk_pts <= 0:
        return ""
    kind = r.get("kind")
    rp = config.RISK_PER_TRADE_PCT
    if kind == "stock":
        # option P&L isn't linear with the stock, so an underlying-distance stop
        # is NOT the option's dollar risk. Don't imply it is.
        return (f"your real risk is the premium you pay, size that to ~{rp:g}% of "
                "the account. the SL is where you cut the calls/puts.")
    acct = config.account_value()
    if not acct:
        return (f"size so the {fmt_lvl(risk_pts, r.get('decimals', 2))} stop costs "
                f"~{rp:g}% of your account (/setaccount to size it).")
    risk_dollars = acct * rp / 100
    if kind == "gold":
        lots = risk_dollars / (risk_pts * 100)
        if lots < 0.01:
            return (f"under a micro-lot at ~{rp:g}% of ${acct:,.0f}; gold's too big "
                    "for this account on this stop, size down or skip.")
        return (f"size: ~{lots:.2f} lots, risks ~${risk_dollars:,.0f} "
                f"({rp:g}% of ${acct:,.0f}) if the stop hits.")
    return (f"size it so the stop costs ~${risk_dollars:,.0f} ({rp:g}% of ${acct:,.0f}).")


def read_card(r: dict) -> str:
    """Plain read (no clean plan): price, day move, momentum, trend, and the
    trigger that would turn it into a trade. Used on chop or a closed market."""
    disp = r.get("instrument", "?")
    kind = r.get("kind") or ("gold" if disp == "Gold" else "forex")
    dec = r.get("decimals", 2)
    icon = ICONS.get(kind, "📊")
    head = ""
    if r.get("stale"):
        asof = r.get("asof")
        head = (f"🕒 market's closed. last session{(' ' + asof) if asof else ''}, "
                "these are reference levels, expect a gap on the open.\n")
    parts = [f"{icon} {disp}  {fmt_price(r.get('price'), kind, dec)}"]
    if r.get("day_move_pct") is not None:
        parts.append(f"{r['day_move_pct']:+.2f}% today")
    if r.get("momentum_15min_pct") is not None:
        parts.append(f"15m mom {r['momentum_15min_pct']:+.2f}%")
    if r.get("vs_20day_avg"):
        parts.append(f"{r['vs_20day_avg']} 20d avg")
    line = "  ·  ".join(parts) + "\n" + _lean(kind, r.get("bias"), r)
    if r.get("event_warning"):
        line += f"\n{r['event_warning']}"
    return head + line + "\nYour call."


def _lean(kind: str, bias: str, r: dict = None) -> str:
    """One-line directional lean from the read's momentum/trend bias."""
    if not bias or bias == "neutral":
        trig = ""
        if r:
            hi, lo = r.get("recent_session_high"), r.get("recent_session_low")
            dec = r.get("decimals", 2)
            if hi is not None and lo is not None:
                trig = (f" (flips to a trade on a 15-min push over {fmt_lvl(hi, dec)} "
                        f"or under {fmt_lvl(lo, dec)})")
        return f"⚪ no clear direction either way. Wait for a 15-min push to pick a side{trig}"
    bull = bias.startswith("bull")
    weak = bias.endswith("weak")
    side = ("CALLS" if bull else "PUTS") if kind == "stock" else ("LONG" if bull else "SHORT")
    qual = " (counter the 20-day, lighter)" if weak else " (with the 20-day trend)"
    return f"{'📈' if bull else '📉'} lean: {side}{qual}"


def size_lines(risk_pct: float, mid: float, correlated: bool):
    """Risk-based sizing: a full stop-out costs exactly risk_pct of the
    account. Returns (lines, suggested_dollars_or_None)."""
    alloc = config.suggested_alloc_pct(risk_pct)
    acct = config.account_value()
    dollars = None
    line = f"Size: ~{alloc:.1f}% of account"
    if acct:
        dollars = acct * alloc / 100
        line += f" (≈ ${dollars:,.0f}"
        if mid and mid > 0:
            n = int(dollars // (mid * 100))
            if n >= 1:
                line += f" ≈ {n} contract{'s' if n != 1 else ''}"
            else:
                line += ", under 1 contract at this price"
        line += ")"
    line += f", risking {risk_pct:g}% if stopped"
    lines = [line]
    if not acct:
        lines.append("(text /setaccount 25000 to the bot to see dollar amounts)")
    if correlated:
        lines.append("⚠️ CORRELATED, half size: a same-direction bet is already open.")
    return lines, dollars


def quote_lines(quote, est_mid: float):
    if quote is not None and quote.bid > 0:
        return [f"Quote: Bid ${quote.bid:.2f} / Ask ${quote.ask:.2f}. "
                f"Set a LIMIT order near ${quote.mid:.2f}. Never market-order.",
                f"({quote.source})"]
    if quote is not None and quote.mid > 0:
        return [f"Quote: last trade ${quote.mid:.2f} (no live bid/ask). "
                "Set a LIMIT order near it. Never market-order."]
    return [f"No live option quote available, tracking from an ESTIMATE of ${est_mid:.2f}.",
            "Check the real price in your broker. Use a LIMIT order. Never market-order."]


def why_text(setup) -> str:
    if setup.direction == "call":
        return (f"WHY: {setup.ticker} just turned UP in the last 15 minutes "
                f"({setup.mom_pct:+.2f}%). The exact pattern behind Kelechi's "
                "best trades.")
    return (f"WHY: {setup.ticker} is below its open and falling "
            f"({setup.mom_pct:+.2f}% in 15 min). The mirror of the call "
            "setup. Less proven; extra care.")


def _win_chance_line(stats: dict) -> str:
    """The chance of the win, at the TOP of the card.

    Owner instruction 2026-09-16, issue 8: he wants the percentage on the alert
    itself, not only in the small print. The footer still carries the
    provenance (which exits, which report, how many trades measured it); this
    line is just the number, read from the same stats dict so the two can never
    disagree.

    The tier follows the same rule as _winrate_footer: a new-exits number is
    shown, but the setup tier comes from the old-exits rate the gate qualified
    on, so the headline can never say BELOW THE BAR for a setup that passed.
    A live record says "live", not "tested". Display only: nothing here
    decides which setups alert."""
    if stats["source"] == "backtest_new" and stats.get("old_win_rate") is not None:
        emoji, label = tier_for(stats["old_win_rate"])
        return (f"{emoji} WIN CHANCE: {stats['win_rate']:.0f} of 100 tested, "
                f"setup tier {label}")
    emoji, label = tier_for(stats["win_rate"])
    src = "live" if stats["source"] == "live" else "tested"
    return f"{emoji} WIN CHANCE: {stats['win_rate']:.0f} of 100 {src}, {label}"


def record_line(record, ticker: str, direction: str) -> str:
    """Our own running tally for this exact setup, on every alert.

    Owner instruction 2026-09-16: he wants to see how many times this trade has
    been taken and how many of those hit, from the first one, next to the
    tested number. The tested rate says what the backtest measured; this says
    what actually happened to us. They are shown as two separate lines on
    purpose so neither can be mistaken for the other."""
    name = f"{disp_ticker(ticker)} {direction.upper()}"
    if not record:
        return (f"📒 OUR RECORD: no {name} has closed yet, so there is no rate "
                "to quote. This is the first one I am tracking.")
    if not record["trades"]:
        return (f"📒 OUR RECORD: no {name} has a graded result yet, so there is "
                f"no rate to quote. {record['ungraded']} closed without a price "
                "ever being seen.")
    line = (f"📒 OUR RECORD: {name} has hit {record['wins']} of "
            f"{record['trades']} since {record['first_date']} "
            f"({record['win_rate']:.0f} of 100).")
    if record.get("ungraded"):
        line += (f" {record['ungraded']} more closed without a price ever being "
                 "seen and are left out of that count.")
    return line


def _expected_lines(stats: dict, dollars):
    ev = stats["ev_pct"]
    line = f"💰 EXPECTED: {ev:+.1f}% per trade {stats['costs_note']}"
    if dollars:
        line += f" (≈ {dollars * ev / 100:+,.0f} dollars on this trade)"
    return [line, f"({stats['label']})"]


def _winrate_footer(stats: dict) -> str:
    if stats["source"] == "live":
        emoji, label = tier_for(stats["win_rate"])
        return (f"{emoji} Live record: wins {stats['win_rate']:.0f} of 100, {label} "
                f"({stats['trades']} real signals)")
    if stats["source"] == "backtest_new" and stats.get("old_win_rate") is not None:
        # the 70/75/80/85 tier bar belongs to the OLD-rules gate that
        # qualified this setup; the new exits trade win count for win size
        emoji, label = tier_for(stats["old_win_rate"])
        old = strategy_spec.get().old_bracket_txt()
        return (f"{emoji} Setup tier: {label}. The old {old} "
                f"exits won {stats['old_win_rate']:.0f} of 100; the new exits "
                f"win {stats['win_rate']:.0f} of 100, so they win less often "
                f"but each win is bigger ({stats['trades']} trades "
                f"{stats['start']}-{stats['end']}, prices modeled, not real fills)")
    emoji, label = tier_for(stats["win_rate"])
    # name the exits these stats were actually measured under: the old-rules
    # report has a bracket, the new-rules report has the give-back rules
    exits = (f"the old {strategy_spec.get().old_bracket_txt()} exits"
             if stats["source"] != "backtest_new"
             else f"the {strategy_spec.get().exit_plan_short()} exits")
    return (f"{emoji} Tested: wins {stats['win_rate']:.0f} of 100, {label} "
            f"({stats['trades']} trades {stats['start']}-{stats['end']}, "
            f"{exits}, prices modeled, not real fills)")


def one_contract_line(pos):
    """The exit plan for somebody holding ONE contract, in dollars.

    Half of one contract cannot be sold, so steps 1 and 2 above do not exist
    for a small account. The honest one-contract version of the same plan is:
    the whole thing comes off at the first target, and the stop is unchanged.
    Both prices are worked out from the entry price on this card, the first
    target in config and this trade's own stop, so nothing here is typed by
    hand. A resting limit sell is the one exit that still works after the
    phone goes back in the pocket.

    Returns None rather than raising: a convenience line must never be able to
    cost anybody the alert."""
    try:
        mid = float(pos.entry_mid)
        if not mid > 0:
            return None
        tp = config.TP_HALF_PCT
        stop = poslib.stop_level(pos)
        return (f"☝️ ONLY 1 CONTRACT? You cannot sell half. Put a limit sell "
                f"on all of it at ${mid * (1 + tp / 100):.2f} (+{tp:g}%). "
                f"Get out if it falls to ${mid * (1 + stop / 100):.2f} "
                f"({stop:g}%).")
    except Exception:                                           # noqa: BLE001
        return None


def entry_card(setup, pos, quote, stats: dict, risk_mode: str,
               mode_reason: str, expiry: date, today: date,
               news_lines=None, record=None) -> str:
    lines = []
    if pos.paper:
        lines.append("[PAPER] practice mode: track it, don't trade it")
    if risk_mode == "red":
        lines.append("🚨 HIGH-RISK DAY: consider sitting out. Size below is HALVED.")
    elif risk_mode == "yellow":
        lines.append(f"⚠️ CAUTION DAY: {mode_reason}")
    size, dollars = size_lines(pos.risk_pct, pos.entry_mid, pos.correlated)
    lines.append(_win_chance_line(stats))
    lines.append(record_line(record, setup.ticker, setup.direction))
    lines += _expected_lines(stats, dollars)
    lines.append("")
    arrow = "📈" if setup.direction == "call" else "📉"
    lines.append(f"{arrow} BUY {setup.direction.upper()}: "
                 f"{disp_ticker(setup.ticker)} {setup.strike:g}, "
                 f"expires {expiry_str(expiry, today)}")
    lines += quote_lines(quote, pos.entry_mid)
    lines += size
    lines.append("")
    lines.append(why_text(setup))
    for n in (news_lines or []):
        lines.append(n)
    lines.append("")
    lines.append("EXIT PLAN, I'll text you each step:")
    lines.append(f"1️⃣ SELL HALF at +{config.TP_HALF_PCT:g}%")
    gb = config.RUNNER_GIVEBACK_PCT
    lines.append(f"2️⃣ let the rest RUN. I text you to sell when its gain drops "
                 f"{gb:g} points from its peak "
                 f"({strategy_spec.get().giveback_example()})")
    lines.append(f"3️⃣ STOP: {poslib.stop_level(pos):g}% → sell everything")
    one = one_contract_line(pos)
    if one:
        lines.append(one)
    if expiry == today:
        lines.append(f"4️⃣ expires today → I warn you "
                     f"{config.EXPIRY_WARN_MINUTES} min before close")
    lines.append("")
    lines.append(_winrate_footer(stats))
    lines.append(FILL_HINT)
    lines.append("Your call.")
    return "\n".join(lines)


# W07, the optional fill lane. ONE line, on the entry card only, and it says
# out loud that ignoring it is fine. Astra section 5: do not ask the user to
# trade merely to create evidence, and never nag. An exit card gets no version
# of this: the worst moment to put a bookkeeping request in front of somebody
# is while they are closing a losing trade.
FILL_HINT = ("Optional: reply to this card with your fill, like  2 @ 1.35, "
             "and I log it. Same when you close. No reply is fine and I do "
             "not ask again.")


def fills_card(cov: dict, rows: list, unknown_n: int = 0) -> str:
    """/fills: what one person has told me their broker actually did.

    Only the caller's own rows. Two users can report on one signal and those
    are two execution experiences of ONE signal, not two trades and not each
    other's business."""
    lines = ["🧾 YOUR LOGGED FILLS",
             "Reported by you. Not the bot's modeled result, which is a "
             "different kind of number and is never added to these."]
    if not rows:
        lines.append("")
        lines.append("Nothing logged yet. Reply to any alert card with "
                     "your fill, like  2 @ 1.35, and it lands here.")
    for r in rows:
        u = r.get("me") or {}
        name = r.get("symbol") or r.get("position_id") or "trade"
        bought, sold = u.get("bought_quantity", 0), u.get("sold_quantity", 0)
        line = f"{name}: bought {bought}, sold {sold}, open {u.get('open_quantity', 0)}"
        rt = u.get("round_trip_cash_cents")
        if rt is not None:
            line += f", round trip {rt / 100:+.2f} dollars net of your fees"
        elif u.get("gross_round_trip_cash_cents") is not None:
            line += f", round trip {u['gross_round_trip_cash_cents'] / 100:+.2f} dollars before fees; fees unknown"
        elif u.get("status") == "partially_closed":
            line += ", partially closed so there is no round trip yet"
        lines.append(line)
    lines.append("")
    lines.append(f"Signals alerted: {cov.get('signals', 0)}. "
                 f"With a report: {cov.get('signals_reported', 0)}. "
                 f"No report: {unknown_n}.")
    lines.append("No report means unknown, not that nothing happened. This "
                 "lane is optional.")
    lines.append("Your call.")
    return "\n".join(lines)


def fill_help_card() -> str:
    """What /fill on its own answers. The whole interface, in five lines."""
    return "\n".join([
        "Logging a real fill is optional and it never changes a trade.",
        "Open:  reply to the alert card with  2 @ 1.35",
        "Close: reply to the exit card with  sold 2 @ 2.05",
        "Fees:  add  fees 1.30 . Time: add  at 9:47 , which I read as ET "
        "unless you say  9:47 ct . Leave it out and I record the time as "
        "unknown rather than guessing.",
        "Wrong? Reply  correction bought 3 @ 1.35 . I keep the old row and "
        "mark it superseded.",
        "See yours with /fills. Silence costs nothing.",
    ])


def _paper(pos) -> str:
    return "[PAPER] " if pos.paper else ""


def half_card(pos, ev: dict) -> str:
    return "\n".join([
        f"{_paper(pos)}💰 SELL HALF: +{config.TP_HALF_PCT:g}% target hit",
        f"{contract_str(pos)} is up {ev['pct']:+.0f}% from your "
        f"${pos.entry_mid:.2f} entry ({ev['source']}).",
        "Sell HALF now. Let the rest ride.",
        "(Only got 1 contract? Just sell it. Banking the win is the play.)",
        f"Next: I'll text you to SELL THE REST when its gain drops "
        f"{config.RUNNER_GIVEBACK_PCT:g} points from its peak.",
        "Your call.",
    ])


def trail_card(pos, ev: dict) -> str:
    half_pct = pos.half_exit["pct"] if pos.half_exit else 0.0
    return "\n".join([
        f"{_paper(pos)}🔄 LOCK IN THE RUNNER: SELL REMAINING",
        f"{contract_str(pos)}: the runner's gain dropped "
        f"{config.RUNNER_GIVEBACK_PCT:g} points from its peak. Time to bank it.",
        f"Remaining half is at {ev['pct']:+.0f}% ({ev['source']}).",
        f"Whole trade: about {ev['total_pct']:+.0f}% "
        f"(half banked at {half_pct:+.0f}%, half here).",
        "Sell the rest now.",
        "Your call.",
    ])


def stop_card(pos, ev: dict) -> str:
    lines = [
        f"{_paper(pos)}🛑 STOP: SELL EVERYTHING",
        f"{contract_str(pos)} is down {ev['pct']:+.0f}% from your "
        f"${pos.entry_mid:.2f} entry ({ev['source']}).",
        f"That hits the {poslib.stop_level(pos):g}% hard stop.",
    ]
    if pos.half_exit:
        # a runner stopped after the half: say what is left to sell and what
        # the whole trade came to, as trail_card does for the give-back (#244)
        lines.append(
            f"Half was already banked at {pos.half_exit['pct']:+.0f}%, so this "
            "sells the remaining half. Whole trade: about "
            f"{pos.weighted_final(ev['pct']):+.0f}%.")
    lines += [
        "Sell it all now. The stop is the stop. One ignored stop "
        "erases a week of wins.",
        "Your call.",
    ]
    return "\n".join(lines)


def _close_ct(day) -> str:
    """That day's real closing bell as CT card text ('3 PM CT', '12 PM CT'),
    from the same positions.close_t the expiry warning is timed by."""
    try:
        d = day if isinstance(day, date) else date.fromisoformat(str(day))
        c = poslib.close_t(d)
    except (TypeError, ValueError):
        c = poslib.CLOSE_T
    t = datetime(2000, 1, 1, c.hour, c.minute) - timedelta(hours=1)
    return (t.strftime("%I %p" if not t.minute else "%I:%M %p").lstrip("0")
            + " CT")


def expiry_card(pos, ev: dict) -> str:
    return "\n".join([
        f"{_paper(pos)}⏰ CLOSE BEFORE EXPIRY",
        f"{contract_str(pos)} expires TODAY at {_close_ct(pos.expiry)} and is still open "
        f"(now {ev['pct']:+.0f}%, {ev['source']}).",
        f"Close it in the next {config.EXPIRY_WARN_MINUTES} minutes. "
        "Same-day (0DTE) options can go to $0 at the bell.",
        "Your call.",
    ])


def morning_card(mode: str, reason: str, today: date, window_ct: str = "",
                 sniper_line: str = "") -> str:
    effects = {
        "green": f"Standard rules. Entry window {window_ct or '8:45-9:30 AM CT'}; "
                 "I'll watch every position until the close.",
        "yellow": "Setups still fire, with a warning banner. Consider smaller size.",
        "red": "HIGH-RISK DAY: consider sitting out. Any alert today is HALF size.",
    }
    lines = [
        f"{MODE_EMOJI[mode]} RISK MODE: {mode.upper()}, "
        f"{today.strftime('%A')} {fmt_day(today)}",
        reason,
        effects[mode],
    ]
    if sniper_line:  # when the chart pattern can fire, so a text is never a surprise
        lines.append(sniper_line)
    return "\n".join(lines)


def help_card() -> str:
    return "\n".join([
        f"{config.VERSION_NAME}. Commands I understand:",
        "/setaccount 25000 - set your account size (sizes cards in dollars)",
        "/risk green|yellow|red [reason] - override today's risk mode",
        "/status - risk mode, account, open positions right now",
        "/calls [ticker] - live call/put setup per stock (BUY type, strike, expiry)",
        "/signal <symbol> - clean trade ticket: BUY/SELL, entry, stop, targets "
        "(e.g. /signal spy, /signal tsla, /signal qqq)",
        "/chart <symbol> - the ticket PLUS a candlestick chart with the price "
        "gap boxed (the 'Fair Value Gap'), the entry at the gap's halfway "
        "point, and levels drawn on (e.g. /chart spy)",
        "/ask <question> - deep mode: ask me anything, even outside trading, and "
        "I'll think it through and give you a real answer",
        "/gold · /fx [pair] - read on gold or a forex pair (price, momentum, news)",
        "/<symbol> - read + plan on ANY stock, ETF, fx, gold, or crypto "
        "(e.g. /aapl /nvda /btc /eth), or just ask me for a plan on it",
        "/health - bot self-check: feed, last heartbeat, today's alerts (owner)",
        "/charges - what I cost to run, in plain words (owner)",
        "/score - your personal win/loss record (I keep it for you)",
        "/fill 2 @ 1.35 - log what you ACTUALLY got filled at, optional. Or "
        "just reply to the alert card with it. /fill on its own explains it",
        "/fills - the fills you have logged, and how many of your alerts "
        "you have not reported on",
        "/adduser - let another person in (owner only)",
        "/removeuser <chat id> - take someone's access away (owner only)",
        "/users - see who has access (owner only)",
        "/calendar - the next market holidays and half days (owner)",
        "/closed YYYY-MM-DD [reason] · /open YYYY-MM-DD - mark a surprise "
        "market closure (storm, outage), or undo it (owner)",
        "/catalysts - the market-moving events I'm watching (owner)",
        "/brain - check my AI connection right now (owner)",
        "/test - fire a fake signal through every alert type",
        "/commands - just the commands everyone can use (good to share)",
        "/help - this list",
        "",
        "Owner request controls:",
        "/requests - see open asks from Chudi/Kelechi/Ryan",
        "/approve <id> [note] · /reject <id> [note] · /done <id> - close one out "
        "(I text the person back)",
        "/backlog - open build items, ready to paste into Claude Code",
        "/reqfrom add <id> <name> - bring Kelechi/Ryan online (asks + alerts)",
        "/proposals - rule changes my nightly reviews have pitched: "
        "ok or no them (nothing changes without you)",
        "/reload - apply live_params.json edits and fresh backtest stats "
        "now, no restart needed",
        "",
        "You can also just TALK to me. Ask anything, or send a chart "
        "screenshot / PDF / CSV and I'll read it and answer like a human.",
    ])


def _line_commands(line: str) -> list:
    """The commands a help line documents: every /word before its " - "."""
    head = line.split(" - ", 1)[0]
    return re.findall(r"/[a-z]+", head)


def public_commands_card(admin_cmds) -> str:
    """The commands every member can use, derived from help_card().

    One source of truth: a line is kept unless a command it documents is in
    admin_cmds (Service.ADMIN_CMDS), so a command added to /help shows up
    here automatically, and an owner-only one never does."""
    keep = [ln for ln in help_card().split("\n")
            if ln.startswith("/")
            and not any(c in admin_cmds for c in _line_commands(ln))]
    # on this card "/help - this list" would point at the wrong list
    keep = ["/help - the full list" if ln == "/help - this list" else ln
            for ln in keep]
    return "\n".join(
        ["Commands everyone can use:"] + keep + [
            "",
            "You can also just TALK to me. Ask anything, or send a chart "
            "screenshot / PDF / CSV and I'll read it and answer like a human.",
        ])
