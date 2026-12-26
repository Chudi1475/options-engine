"""Exit shadow: what other take-profit rules would have banked on real trades.

Owner question 2026-11-22: winners peak far above what the bot banks (live
since 9/14: average winner peak +99%, banked +43%), and the one-contract card
sells everything at +25%. Can a different exit take more?

The recorder keeps every real quote on every position all day, so any exit
rule can be replayed on the exact price path the bot saw. This module does
that, and does NOT change any alert. It only measures.

The candidates below were picked on the 43 real-quote trades of 9/15 to 11/20
(reports/exit_shadow_replay.json, a SELECTION run, so its numbers flatter the
candidates). The honest test is trades after SHADOW_START, which no rule was
picked on. The weekly report shows those, and nothing should switch until
SHADOW_MIN_TRADES of them exist. Changing a candidate restarts that clock.
"""

import json
import statistics
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import config

SHADOW_START = "2026-11-21"   # first day no candidate was picked on
SHADOW_MIN_TRADES = 20        # out-of-sample trades before a lead is solid
SHADOW_JUDGE_DATE = "2026-12-04"  # owner asked for a call after ~2 weeks

# name -> (label, arm/half %, give-back points, fraction sold at the arm)
# fraction 1.0 = sell everything at the arm; 0.0 = sell nothing at the arm,
# trail the whole position from there. Fixed on 2026-11-22; see docstring.
CANDIDATES = {
    "one_now":     ("1 contract, sell all at +25 (today's card)", 25.0, None, 1.0),
    "one_trail20": ("1 contract, past +25 sell on a 20 pt drop", 25.0, 20.0, 0.0),
    "one_trail30": ("1 contract, past +25 sell on a 30 pt drop", 25.0, 30.0, 0.0),
    "third":       ("2+ contracts, sell a third at +25, rest on 40 pt drop",
                    25.0, 40.0, 1 / 3),
}


def simulate(pcts, stop, arm, give, frac):
    """Whole-position % for one exit rule on one price path.

    pcts  the option's % vs entry at each recorded real quote, in order
    stop  the trade's own stamped stop (e.g. -50)
    Mirrors positions.step: the stop is checked first, the arm fires once,
    the trail is points off the peak, and an unfinished path is booked at its
    last quote (the expiry close)."""
    if not pcts:
        return None
    peak, sold = None, None
    for x in pcts:
        peak = x if peak is None else max(peak, x)
        if x <= stop:
            return x if sold is None else frac * sold + (1 - frac) * x
        if sold is None:
            if x >= arm:
                if frac >= 1.0:
                    return x
                sold = x
            continue
        if give is not None and x <= peak - give:
            return frac * sold + (1 - frac) * x
    last = pcts[-1]
    return last if sold is None else frac * sold + (1 - frac) * last


def current_rule():
    """The live multi-contract plan, read from config so it tracks the bot."""
    return (config.TP_HALF_PCT, config.RUNNER_GIVEBACK_PCT, 0.5)


def paths_from_samples(rows, ids):
    """position_id -> [mark, ...] in time order, real quotes on the chosen
    contract only (model prices and empty marks are not what a fill sees)."""
    out = {}
    for r in rows:
        pid = r.get("position_id")
        if (pid in ids and r.get("contract_role") == "chosen"
                and not r.get("is_model") and r.get("mark")):
            out.setdefault(pid, []).append(
                (r.get("recorded_at_utc") or "", float(r["mark"])))
    return {k: [m for _, m in sorted(v)] for k, v in out.items()}


def eligible(p):
    return (p.final_pnl_pct is not None and p.entry_source == "quote"
            and not p.paper and p.entry_mid)


def score(positions, paths):
    """Per-rule results on the trades that have a recorded path."""
    from positions import stop_level
    arm, give, frac = current_rule()
    # the label reads the same settings the simulation runs on, so it can
    # never describe one rule while the numbers come from another
    rules = {"now": (f"bot plan today (half at +{arm:g}, rest on {give:g} pt "
                     "drop)", arm, give, frac)}
    rules.update(CANDIDATES)
    res = {k: [] for k in rules}
    used = []
    for p in positions:
        marks = paths.get(p.id)
        if not marks or not eligible(p):
            continue
        pcts = [(m / p.entry_mid - 1) * 100 for m in marks]
        used.append(p.id)
        for k, (_, arm, give, frac) in rules.items():
            res[k].append(simulate(pcts, stop_level(p), arm, give, frac))
    summary = {}
    for k, vals in res.items():
        wins = [v for v in vals if v > 0]
        summary[k] = {
            "label": rules[k][0], "trades": len(vals),
            "avg_pct": round(statistics.mean(vals), 1) if vals else None,
            "win_rate": round(100 * len(wins) / len(vals), 1) if vals else None,
            "avg_win_pct": round(statistics.mean(wins), 1) if wins else None,
        }
    return used, summary


def _days(start: date, end: date):
    d = start
    while d <= end:
        if d.weekday() < 5:
            yield d.isoformat()
        d += timedelta(days=1)


def weekly_lines(book, today: date) -> list:
    """The shadow block for the weekly scoreboard. Never raises."""
    try:
        import trade_recorder
        start = date.fromisoformat(SHADOW_START)
        trades = [p for p in book.closed()
                  if eligible(p) and p.date >= SHADOW_START
                  and date.fromisoformat(p.date) <= today]
        if not trades:
            return ["EXIT TEST (higher take-profit, measuring only): no "
                    f"trades since {start.month}/{start.day} yet."]
        rows = []
        for day in _days(date.fromisoformat(min(p.date for p in trades)),
                         today):
            rows.extend(trade_recorder.read_records("samples", day))
        _, s = score(trades, paths_from_samples(rows, {p.id for p in trades}))
        n = s["now"]["trades"]
        if not n:
            return ["EXIT TEST: trades closed but no recorded quotes for them."]
        out = [f"EXIT TEST (measuring only, alerts unchanged): {n} trade"
               f"{'s' if n != 1 else ''} since {start.month}/{start.day}, "
               f"average banked per trade"]
        for k in ("now", "third", "one_now", "one_trail20", "one_trail30"):
            r = s[k]
            # no winning trade under a rule means no average win, not +0%
            avg_win = (f"{r['avg_win_pct']:+.0f}%"
                       if r["avg_win_pct"] is not None else "n/a")
            out.append(f"  {r['label']}: {r['avg_pct']:+.0f}% "
                       f"(wins {r['win_rate']:.0f}%, avg win {avg_win})")
        one = max(("one_now", "one_trail20", "one_trail30"),
                  key=lambda k: s[k]["avg_pct"])
        multi = max(("now", "third"), key=lambda k: s[k]["avg_pct"])
        judge = date.fromisoformat(SHADOW_JUDGE_DATE)
        head = ("VERDICT (2 week test done)" if today >= judge
                else f"Leading so far (verdict {judge.month}/{judge.day})")
        out.append(f"  {head}: 1 contract: {s[one]['label']}. "
                   f"2+ contracts: {s[multi]['label']}.")
        if n < SHADOW_MIN_TRADES:
            out.append(f"  Small sample: {n} trades. {SHADOW_MIN_TRADES}+ is "
                       "where a lead starts to mean something.")
        return out
    except Exception as e:                                     # noqa: BLE001
        return [f"EXIT TEST: unavailable this week ({str(e)[:80]})."]


def replay_report(recorder_dir: Path, positions_file: Path, out: Path):
    """Write the selection-run report from a recorder copy and a ledger."""
    from positions import position_from_row
    rows_raw = json.loads(Path(positions_file).read_text(encoding="utf-8"))
    book = [position_from_row(r) for r in rows_raw]
    ids = {p.id for p in book}
    rows = []
    for f in sorted(Path(recorder_dir).glob("samples-*.jsonl")):
        for line in f.read_text(encoding="utf-8").splitlines():
            try:
                rows.append(json.loads(line))
            except ValueError:
                continue
    used, summary = score(book, paths_from_samples(rows, ids))
    dates = sorted(p.date for p in book if p.id in used)
    report = {
        "kind": "SELECTION run: the candidates were picked on these trades, "
                "so these numbers flatter them. Out-of-sample starts "
                f"{SHADOW_START}.",
        "generated": datetime.now().isoformat(timespec="seconds"),
        "trades": len(used), "first": dates[0] if dates else None,
        "last": dates[-1] if dates else None, "rules": summary,
    }
    Path(out).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    if len(sys.argv) == 5 and sys.argv[1] == "--replay":
        print(json.dumps(replay_report(Path(sys.argv[2]), Path(sys.argv[3]),
                                       Path(sys.argv[4])), indent=2))
    else:
        print("usage: python exit_shadow.py --replay RECORDER_DIR "
              "POSITIONS_JSON OUT_JSON")
