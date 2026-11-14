"""/charges: what the bot costs, in plain words. Issue 10.

The owner asked for a full breakdown in simple language. Everything here is
read from what the bot already records: config.API_COST_FILE has one row per
paid call (purpose, tokens, and a dollar estimate when a price is configured),
and the spending switches come from config. Nothing is typed in by hand. A
dollar figure only appears when the rows carry one, and a call with no price on
file is counted and named as unpriced rather than shown as zero.

Pure reads. Never raises: a cost summary must not be able to break a command.
"""

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import config
import storage_io

ET = ZoneInfo("America/New_York")

# how far back each block of the breakdown looks, in ET calendar days
WINDOWS = (("Today", 1), ("Last 7 days", 7), ("Last 30 days", 30))

# what each kind of paid call is, said simply
PURPOSE_WORDS = {
    "chat": "answering people",
    "scheduled": "work I do on my own",
    "probe": "checking the brain is on",
}


def _row_date(row):
    """The ET calendar date a cost row belongs to, or None."""
    try:
        at = datetime.fromisoformat(str(row.get("at_utc")))
        if at.tzinfo is None:
            at = at.replace(tzinfo=timezone.utc)
        return at.astimezone(ET).date()
    except (TypeError, ValueError):
        return None


def _purpose(row) -> str:
    p = row.get("purpose")
    return p if p in ("chat", "probe") else "scheduled"


def summarize(rows, today, days: int) -> dict:
    """Totals for the `days` ET calendar days ending on `today`."""
    start = today - timedelta(days=days - 1)
    out = {"paid": 0, "failed": 0, "usd": 0.0, "priced": 0, "unpriced": 0,
           "by_purpose": {}}
    for row in rows:
        if not isinstance(row, dict):
            continue
        d = _row_date(row)
        if d is None or d < start or d > today:
            continue
        if not row.get("counted"):
            out["failed"] += 1      # the vendor never billed this one
            continue
        out["paid"] += 1
        p = _purpose(row)
        out["by_purpose"][p] = out["by_purpose"].get(p, 0) + 1
        usd = row.get("estimated_usd")
        if isinstance(usd, (int, float)) and not isinstance(usd, bool):
            out["usd"] += float(usd)
            out["priced"] += 1
        else:
            out["unpriced"] += 1
    return out


def _money(usd: float) -> str:
    # under a cent still has to read as something, not as free
    if 0 < usd < 0.01:
        return "under 1 cent"
    return f"${usd:,.2f}"


def _window_lines(label: str, s: dict) -> list:
    if not s["paid"]:
        line = f"{label}: no paid calls."
        if s["failed"]:
            line += f" {s['failed']} failed and were not charged."
        return [line]
    parts = [f"{n} {PURPOSE_WORDS[p]}"
             for p, n in sorted(s["by_purpose"].items())]
    lines = [f"{label}: {s['paid']} paid calls ({', '.join(parts)})."]
    if s["priced"] and not s["unpriced"]:
        lines.append(f"  About {_money(s['usd'])}.")
    elif s["priced"]:
        lines.append(f"  About {_money(s['usd'])} for {s['priced']} of them. "
                     f"The other {s['unpriced']} have no price on file, so "
                     "the real total is higher.")
    else:
        lines.append("  I can count these but not put dollars on them, "
                     "because no price is set.")
    if s["failed"]:
        lines.append(f"  {s['failed']} more failed and were not charged.")
    return lines


def _guard_lines() -> list:
    mode = config.api_mode()
    if mode == "off":
        first = "The brain is switched off, so I am spending nothing."
    elif mode == "ask_only":
        first = ("I only spend when a person asks me something. I never "
                 "spend on my own.")
    else:
        first = ("I spend when a person asks me something, and on my own "
                 "scheduled work too.")
    lines = [first]
    try:
        learn_on = config.learn_enabled() and mode == "full"
    except Exception:                                           # noqa: BLE001
        learn_on = None
    if learn_on is True:
        lines.append("The nightly review is on, and it costs money each "
                     "night.")
    elif learn_on is False:
        lines.append("The nightly review is off, so it costs nothing.")
    cap = config.api_daily_cap()
    if cap and mode == "full":
        lines.append(f"Work I do on my own stops at {cap} paid calls a day.")
    return lines


def charges_text(now=None) -> str:
    """The whole /charges reply."""
    try:
        today = (now or datetime.now(ET)).astimezone(ET).date()
        res = storage_io.read_jsonl(config.API_COST_FILE)
        rows = res.value if isinstance(res.value, list) else []
        lines = [
            "💵 WHAT I COST",
            "",
            "The simple version:",
            "1. Trade alerts are free. Texting you a trade costs nothing.",
            "2. The brain costs money. When someone asks me a question, the "
            "AI company charges a small fee for the answer. It comes out of "
            "your prepaid AI balance. A long question or a photo costs more "
            "than a short one.",
            "3. The server I run on is a separate bill from the hosting "
            "company. I cannot see that bill.",
            "",
            "Spending rules right now:",
        ]
        lines += _guard_lines()
        lines += ["", "What I have on record:"]
        if res.status == "unreadable":
            lines.append("I cannot open my cost log right now, so I have no "
                         "numbers to show.")
        elif not rows:
            lines.append("No paid calls on record yet.")
        else:
            for label, days in WINDOWS:
                lines += _window_lines(label, summarize(rows, today, days))
            if res.status == "corrupt":
                lines.append("Part of my cost log could not be read, so "
                             "these counts may be low.")
        lines += [
            "",
            "Dollar figures are my own estimate from each call. The real "
            "bill is the one on your AI account.",
        ]
        return "\n".join(lines)
    except Exception as e:                                      # noqa: BLE001
        return f"I could not build the cost breakdown ({e})."
