"""Open-position tracking. Every alert becomes a tracked position that
survives restarts (positions.json). This module is pure logic — no Telegram,
no data fetching — so it can be tested offline. scanner.py feeds it prices;
it answers with events to alert on.

Exit system (constants in config.py):
- SELL HALF when the option is +TP_HALF_PCT over entry mid
- then let the runner RUN: sell the remaining half when it gives back
  RUNNER_GIVEBACK_PCT points from its peak (give-back trail)
- hard stop: sell everything at the stop stamped on the position when it
  opened (config.STOP_PCT at that moment), measured from entry mid, any time
- "close before expiry" warning EXPIRY_WARN_MINUTES before the 4 PM ET close

Each position also runs a shadow simulation of the OLD rules (a single
target/stop bracket, pinned on the position at entry so the overnight
backtest re-choosing a bracket never moves the goalposts on an open shadow)
on the exact same price stream, so the weekly scoreboard can compare the two
honestly. A position closed by the new rules keeps getting marked until its
old-rules shadow also closes — otherwise the comparison would be rigged.
"""

import math
from dataclasses import dataclass, field, fields
# not called here: test_speed_fixes patches positions.asdict to prove save()
# never deep-copies rows again, so the name has to exist on this module
from dataclasses import asdict  # noqa: F401
from datetime import date, datetime, time

import config
import market_calendar
import storage_io

CLOSE_T = time(16, 0)
_warn = 16 * 60 - int(config.EXPIRY_WARN_MINUTES)
WARN_T = time(_warn // 60, _warn % 60)


def close_t(d) -> time:
    """The closing bell for that ET date: CLOSE_T normally, 13:00 on a half
    day. A 0DTE contract dies when the market shuts, so on the Friday after
    Thanksgiving the fixed 16:00 rule keeps an already-expired position open
    for three hours and then books its 'expiry close' against a mark that went
    stale at lunch."""
    try:
        return market_calendar.session_close(d)
    except (AttributeError, TypeError, ValueError):
        return CLOSE_T


def warn_t(d) -> time:
    """The close-it-before-expiry warning, EXPIRY_WARN_MINUTES before that
    day's real bell rather than always before 16:00."""
    c = close_t(d)
    m = max(c.hour * 60 + c.minute - int(config.EXPIRY_WARN_MINUTES), 0)
    return time(m // 60, m % 60)


@dataclass
class Position:
    id: str
    date: str                  # YYYY-MM-DD opened (ET)
    time_et: str               # HH:MM:SS opened
    ticker: str
    direction: str             # call | put
    right: str                 # C | P
    strike: float
    expiry: str                # YYYY-MM-DD
    entry_mid: float
    entry_source: str          # "quote" | "estimate"
    entry_bid: float = 0.0
    entry_ask: float = 0.0
    est_entry: float = 0.0     # model price at entry — the estimate-based P&L
                               # baseline, so estimates compare model-to-model
                               # (a BS estimate vs a real quote mid is apples
                               # to oranges and would fire false stops)
    spot_at_signal: float = 0.0
    mom_pct: float = 0.0
    risk_pct: float = 1.0
    correlated: bool = False
    paper: bool = False
    risk_mode: str = "green"
    stats_note: str = ""
    win_rate_quoted: float = 0.0
    ev_quoted: float = 0.0
    state: str = "open"        # open | half_sold | closed
    half_exit: dict = None     # {time, pct, mark}
    final_exit: dict = None    # {time, pct, mark, reason} — pct is the remaining leg
    final_pnl_pct: float = None  # weighted whole-position result
    mfe_pct: float = None      # max favorable excursion (best % seen); None until
                               # the first mark, so a pure-loser reports its real
                               # (negative) peak instead of a fake 0%
    mae_pct: float = None      # max adverse excursion (worst % seen)
    last_mark_is_model: bool | None = None
    last_mark_basis: str | None = None
    last_mark: float = None
    last_mark_pct: float = None
    last_mark_source: str = ""
    last_mark_time: str = ""
    expiry_warned: bool = False
    old_bracket: dict = None   # the old-rules bracket live AT ENTRY, pinned so
                               # the shadow is judged against the rules it was
                               # opened under — the overnight backtest re-choosing
                               # a bracket must not move the goalposts on an open
                               # shadow. None on legacy records: step() falls back
                               # to the caller's current bracket (old behavior).
    old_rules: dict = field(default_factory=lambda: {
        "status": "open", "exit_pct": None, "exit_reason": None, "exit_time": None})
    stop_pct: float = field(default_factory=lambda: config.STOP_PCT)
                               # the hard stop live AT ENTRY, pinned for the same
                               # reason old_bracket is: a config change or a deploy
                               # must never move the stop on a trade that is
                               # already open. A row saved before this field
                               # existed has no stop_pct: position_from_row gives
                               # an open one LEGACY_STOP_PCT, the stop it opened
                               # under, and a closed one None (no stamp).
    # W02 identity. Three ids with three different jobs, carried on the row so
    # a delivered card, the observation behind it and this position name each
    # other instead of being matched afterwards by guessing on a clock.
    #   candidate_id  the OBSERVATION this came from
    #   decision_id   the strategy's one commitment. Two observations of the
    #                 same setup are not permission to fire twice, so this is
    #                 also the key add() dedups on.
    #   intent_id     the durable journal record that was written before the
    #                 card was sent
    # Rows written before these existed simply lack them and _parse_file's
    # allowed-key filter already tolerates that, so there is no migration.
    candidate_id: str = ""
    decision_id: str = ""
    intent_id: str = ""

    def pct_of(self, mark: float) -> float:
        return (mark / self.entry_mid - 1) * 100 if self.entry_mid else 0.0

    def weighted_final(self, remaining_pct: float) -> float:
        """Whole-position % result: half banked at the half-exit, half at the end."""
        if self.half_exit:
            return round(0.5 * self.half_exit["pct"] + 0.5 * remaining_pct, 2)
        return round(remaining_pct, 2)

    def expires_on(self) -> date:
        return date.fromisoformat(self.expiry)

    def setup_key(self) -> str:
        return f"{self.ticker}:{self.direction}"


# The old-rules shadow bracket used when the report's own bracket is missing
# or unreadable. Defined once here (scanner, recap and strategy_spec all read
# it) so the fallback can never disagree with itself across files. The VALUE is
# unchanged from the copies it replaces; the normal path still prefers the
# bracket in reports/backtest_results.json.
DEFAULT_OLD_BRACKET = {"target_pct": 15, "stop_pct": -60}

# The hard stop any position still OPEN from before stop_pct existed was opened
# under. config.STOP_PCT defaulted to -90 for every row that can still be open
# and no deployment overrode it, so a legacy open position keeps -90 until it
# closes instead of picking up whatever the config says on the day it reloads.
# Closed legacy rows are history from several stop eras (-30, -70, -90), so
# they get no stamp at all rather than a number they may never have run under.
LEGACY_STOP_PCT = -90.0


def stamped_stop(pos):
    """The stop stamped on this position at entry, or None when there is no
    usable stamp: a closed row from before stamps existed, or a malformed hand
    edited value (NaN, a bool, zero, a gain, text). A stamp at or below -100
    is unusable too: no option mark goes under zero, so it could never fire."""
    v = getattr(pos, "stop_pct", None)
    if (isinstance(v, (int, float)) and not isinstance(v, bool)
            and math.isfinite(v) and -100 < v < 0):
        return float(v)
    return None


def mark_text(pos, digits: int = 0) -> str:
    """The position's latest P&L% as card text, e.g. "+12%", or "no price
    yet" before the bot has priced it once. last_mark_pct is None until the
    first mark, and showing that as +0% claims a flat result nobody saw."""
    pct = pos.last_mark_pct
    if pct is None:
        return "no price yet"
    return f"{pct:+.{digits}f}%"


def stop_level(pos) -> float:
    """The hard stop this position is judged under: its stamp. With no usable
    stamp it falls back to the live config rather than to no stop at all."""
    s = stamped_stop(pos)
    return config.STOP_PCT if s is None else s


def position_from_row(row: dict) -> Position:
    """A Position rebuilt from a saved row (positions.json or a journal intent).

    Unknown keys are dropped, so one schema evolved row can never crash a boot.
    A row with no stop_pct was saved before the stop was stamped per position.
    If it is still open it gets LEGACY_STOP_PCT rather than the dataclass
    default, because the default is today's config and that would move the
    stop on an open trade. If it is closed it gets None, so the durable row
    never claims a stop it did not run under. Every loader goes through here so
    the two can never disagree."""
    allowed = {f.name for f in fields(Position)}
    kw = {k: v for k, v in row.items() if k in allowed}
    if "stop_pct" not in kw:
        kw["stop_pct"] = None if kw.get("state") == "closed" else LEGACY_STOP_PCT
    return Position(**kw)


def valid_bracket(b) -> bool:
    """A usable old-rules bracket: a dict with real finite numbers on both
    legs. bool IS an int to isinstance, and json.loads parses NaN/Infinity
    into floats, so a hand-edited positions.json or report can smuggle legs
    that compare nonsensically (True/False) or never (NaN); every reader of
    a bracket from disk funnels through this one test and falls back."""
    def _num(v):
        return (isinstance(v, (int, float)) and not isinstance(v, bool)
                and math.isfinite(v))
    return (isinstance(b, dict) and _num(b.get("target_pct"))
            and _num(b.get("stop_pct")))


def step(pos: Position, now: datetime, mark: float, mark_source: str,
         est_pct, flipped: bool, old_bracket: dict, comparable: bool = True) -> list:
    """Advance one polling cycle. Returns a list of event dicts to alert on.

    mark       — best current option price (quote mid, else estimate)
    est_pct    — estimate-based P&L%, floors the stop ONLY on non-comparable
                 cycles (a comparable quote outranks it). None if unavailable.
    flipped    — has the 15-min momentum measure turned against the trade?
    comparable — is `mark` priced the same WAY as entry (quote-vs-quote or
                 est-vs-est)? When False (a real quote on an estimate entry, or
                 only an estimate on a quote entry) the mark/entry ratio is
                 apples-to-oranges, so the ONLY trustworthy signal is the
                 model-to-model est_pct: it still drives the stop and the expiry
                 events, but it must NOT trip the +25% half off a fake number.
    """
    events = []
    ts = now.strftime("%H:%M:%S")
    # the leg's own ET date: a multi-day position can exit on a later day than
    # it opened, and a time alone cannot say which (#254)
    day = now.date().isoformat()
    pct = round(pos.pct_of(mark), 2)
    # effective P&L% for decisions: the mark ratio when comparable, else the
    # model-to-model estimate (fall back to the mark only if no estimate exists)
    eff = pct if comparable else (est_pct if est_pct is not None else pct)

    if pos.state != "closed":
        pos.last_mark = mark
        pos.last_mark_pct = eff
        pos.last_mark_source, pos.last_mark_time = mark_source, ts
        # peak/trough track ONLY comparable cycles, so the give-back trail below
        # can't read a model-baseline eff against a quote-baseline peak and fake
        # a give-back (or inflate the MFE).
        if comparable:
            pos.mfe_pct = pct if pos.mfe_pct is None else max(pos.mfe_pct, pct)
            pos.mae_pct = pct if pos.mae_pct is None else min(pos.mae_pct, pct)

        # the hard stop fires off the REAL quote when we have a comparable one;
        # the realized-vol model estimate only governs when the quote is missing
        # or non-comparable. On elevated-IV 0DTE days the model runs far more
        # negative than the true option, and min(eff, est) let it stop winners
        # out early even while a fresh live quote sat well above the stop.
        stop_trigger = eff if comparable else (
            min(eff, est_pct) if est_pct is not None else eff)
        # judged against the stop stamped at entry, never today's config, so a
        # deploy that moves STOP_PCT cannot sell a trade the old stop was holding
        stop = stop_level(pos)
        if stop_trigger <= stop:
            pos.final_exit = {"date": day, "time": ts, "pct": eff, "mark": mark, "reason": "stop"}
            pos.final_pnl_pct = pos.weighted_final(eff)
            pos.state = "closed"
            events.append({"type": "stop", "pct": eff, "source": mark_source,
                           "stop_pct": stop})
        elif pos.state == "open" and comparable and pct >= config.TP_HALF_PCT:
            pos.half_exit = {"date": day, "time": ts, "pct": pct, "mark": mark}
            pos.state = "half_sold"
            events.append({"type": "sell_half", "pct": pct, "source": mark_source})
        elif pos.state == "half_sold" and comparable:
            # let the runner RUN (half already banked at +25%): sell it only when
            # it gives back RUNNER_GIVEBACK_PCT points from its peak. Comparable
            # cycles only, and pct-vs-pct-peak, so a cross-baseline (estimate-vs-
            # quote) cycle can never manufacture a phantom give-back. This still
            # captures the big continuation days the old flip trail cut short.
            peak = pos.mfe_pct if pos.mfe_pct is not None else pct
            if pct <= peak - config.RUNNER_GIVEBACK_PCT:
                pos.final_exit = {"date": day, "time": ts, "pct": pct, "mark": mark,
                                  "reason": "runner give-back"}
                pos.final_pnl_pct = pos.weighted_final(pct)
                pos.state = "closed"
                events.append({"type": "runner_trail", "pct": pct,
                               "total_pct": pos.final_pnl_pct, "source": mark_source})

    # old-rules shadow on the same prices (for the honest weekly comparison).
    # Only advance it on a comparable mark — a cross-source ratio would rig it.
    # Judged against the bracket pinned at entry when the position carries one:
    # a multi-day weekly opened under +15/-60 must not be graded the next day
    # under a bracket the overnight backtest re-chose. A missing or malformed
    # pin (legacy records) falls back to the caller's current bracket.
    o = pos.old_rules
    if comparable and o["status"] == "open":
        # the shadow keeps its own last seen price: after a NEW-rules stop
        # last_mark_pct freezes at the stop, but the shadow is still open and
        # an offline bell must settle it at what IT last saw (_force_expire).
        o["last_pct"], o["last_time"] = pct, ts
        b = pos.old_bracket if valid_bracket(pos.old_bracket) else old_bracket
        if pct <= b["stop_pct"]:
            o.update(status="closed", exit_pct=pct, exit_reason="old stop", exit_time=ts)
        elif pct >= b["target_pct"]:
            o.update(status="closed", exit_pct=pct, exit_reason="old target", exit_time=ts)

    expires_today = pos.expires_on() == now.date()
    if (expires_today and pos.state != "closed" and not pos.expiry_warned
            and now.time() >= warn_t(now.date())):
        pos.expiry_warned = True
        events.append({"type": "expiry_warn", "pct": eff, "source": mark_source})

    if expires_today and now.time() >= close_t(now.date()):
        if pos.state != "closed":
            pos.final_exit = {"date": day, "time": ts, "pct": eff, "mark": mark,
                              "reason": "expiry close"}
            pos.final_pnl_pct = pos.weighted_final(eff)
            pos.state = "closed"
        if o["status"] == "open":
            o.update(status="closed", exit_pct=(pct if comparable else eff),
                     exit_reason="old time stop", exit_time=ts)
    return events


def _may_write() -> bool:
    """True when this copy owns the shared volume and may publish the book.

    Imported lazily on purpose: this is the position model and it must not grow
    an import-time dependency on the transport (same rule sniper_book follows).
    A transport that is not loaded at all means nothing has declared a
    stand-down, so the answer is yes and a one-shot tool behaves as before."""
    try:
        import telegram
        return bool(telegram.may_write_shared_state())
    except Exception:
        return True


def _row(p) -> dict:
    """One position as the dict that goes into positions.json.

    dataclasses.asdict deep-copies every nested dict on every row, and save()
    runs every 15 s while a trade is open, so on the 261-row book that copy
    was about half of each save. Position has no nested dataclasses, only
    plain dicts that json writes the same either way, so a shallow dict gives
    byte-identical output for half the work."""
    return {f.name: getattr(p, f.name) for f in fields(p)}


class PositionBook:
    def __init__(self, path=None):
        self.path = path or config.POSITIONS_FILE
        self.positions = []
        # the status of the LAST read of positions.json: "ok", "missing",
        # "unreadable" or "corrupt". _parse_file returning None cannot say
        # which, and a promotion needs to know: a missing book is a fact, an
        # unreadable one is a mystery and is not permission to resume.
        self.last_read_status = "missing"
        self.load()

    def _parse_file(self):
        """The file's rows, or None when there is nothing trustworthy to read.

        None means "leave what you have", never "the book is empty". That
        distinction only matters to reload(): at boot the book is empty either
        way, so this is behavior-identical there, but on a promotion an
        unreadable file must not be allowed to look like a closed book.
        last_read_status carries WHICH of the untrustworthy answers it was."""
        res = storage_io.read_json(self.path)
        self.last_read_status = res.status
        if not res.usable:
            return None
        raw = res.value
        if not isinstance(raw, list):
            self.last_read_status = "corrupt"
            return None
        # parse each record on its own and filter unknown keys, so ONE bad /
        # legacy / schema-evolved record can never crash the whole bot on boot
        # and silently drop every live position from monitoring
        out = []
        for p in raw:
            try:
                out.append(position_from_row(p))
            except (TypeError, ValueError, AttributeError) as e:
                rid = p.get("id") if isinstance(p, dict) else repr(p)
                print(f"skipping unloadable position record {rid}: {e}")
        return out

    def parse_snapshot(self):
        """The file's rows as TEMPORARY objects, plus what the read was worth.

        Returns (status, rows) where status is one of:
            "ok"          the file parsed, rows are its contents
            "absent"      there is no file, which is a real and clean state.
                          A fresh volume has no positions.json and must still
                          be allowed to boot.
            "unreadable"  the file is there and could not be turned into rows

        Nothing on the instance is touched, and that is the whole point. A
        promotion has to parse and validate EVERY mandatory store before any of
        them replaces memory, so a book that parses beside a sniper ledger that
        does not can never leave half the world installed (Astra section 3:
        promotion is all or nothing)."""
        rows = self._parse_file()
        if rows is not None:
            return "ok", rows
        if self.last_read_status == "missing":
            return "absent", []
        return "unreadable", []

    def install(self, rows):
        """Replace memory with an already parsed and already validated
        snapshot, MERGING anything only this copy knows about.

        Split out of reload() so a caller can parse first, check that every
        other mandatory store parsed too, and only then commit. Same merge rule
        reload documents, for the same reason."""
        known = {p.id for p in rows}
        merged = list(rows)
        for p in self.positions:
            if p.id not in known:
                merged.append(p)
                known.add(p.id)
        self.positions = merged

    def load(self):
        parsed = self._parse_file()
        if parsed is None:
            return
        self.positions = parsed

    def reload(self):
        """Re-read the file and MERGE it over what is in memory.

        load() only ever ran in __init__, and the daemon builds one book for
        the life of the process. that is fine while one copy owns the file and
        wrong the moment two share a volume: a copy that booted, lost the
        singleton lease and sat in standby is still holding the snapshot it
        read at BOOT, so its first save() after promoting erases every row the
        copy that WAS active opened meanwhile, and those positions stop being
        watched for their stop, their half and their give-back with nobody
        told. so anything on disk wins (the active copy is the one that was
        marking it), and a row only this copy knows is kept rather than
        dropped, because losing a live position is the same money bug pointing
        the other way. ids are the join; a file that is missing or unreadable
        leaves memory exactly as it was.

        Nothing is mutated until the parse has actually succeeded. Emptying the
        list first and then calling load() made the docstring above a lie: a
        missing file returned early and a bad one raised, and either way the
        book was left EMPTY rather than untouched. _promote swallows exceptions
        out of here (a bad row must never leave a promotion mute), so that
        empty book would have gone straight to save() and erased the winner's
        open rows, which is the exact money bug reload exists to prevent."""
        disk = self._parse_file()
        if disk is None:
            return
        self.install(disk)

    def save(self) -> bool:
        """Publish the book through the shared protocol. Returns whether the
        bytes actually landed.

        This used to retry a denied replace exactly once and let an ENOSPC out
        of the staging write straight through to the caller, so a full volume
        raised out of the middle of a scan and a second WinError 5 lost the
        book. storage_io retries a bounded number of times, reports a full
        disk as a status instead of an exception, and never leaves an orphan
        staging file behind."""
        if not _may_write():
            # not this copy's file to write. the gag stops the cards, not the
            # writes, so the ownership question has to be asked down here at
            # the publish as well as at the caller: a copy that is standing by,
            # still recovering, or blocked on unknown ownership would otherwise
            # put ITS snapshot over the owner's open rows, and those positions
            # stop being watched for their stop, their half and their give back
            # with nobody told. This used to be a call site check in scanner,
            # which is one forgotten call away from the same bug.
            return False
        res = storage_io.write_json(self.path,
                                    [_row(p) for p in self.positions])
        if not res.ok:
            print(f"PositionBook.save: could NOT persist {self.path.name}: "
                  f"{res.status} {res.error}")
        return bool(res.ok)

    def find_by_decision(self, decision_id: str):
        """The position opened for one strategy decision, or None.

        The join replay needs: after a crash between the durable intent and
        this book, recovery has to ask "is there already a position for that
        decision" and get a definite answer, rather than inferring one from a
        card that may or may not have gone out."""
        if not decision_id:
            return None
        for p in self.positions:
            if getattr(p, "decision_id", "") == decision_id:
                return p
        return None

    def add(self, pos: Position) -> bool:
        """Track a new position. Returns whether it reached the disk: a
        position only this process knows about stops being monitored the
        moment the process does.

        Idempotent on decision_id. A crash between the journal append and this
        call leaves an intent that replay re-applies, and without this check
        that replay would open a SECOND position for one decision, doubling a
        modeled trade off a recovery. A row with no decision_id (every legacy
        row, and every dry run) behaves exactly as before."""
        prior = self.find_by_decision(getattr(pos, "decision_id", ""))
        if prior is not None:
            return True     # already tracked for this decision; nothing to do
        self.positions.append(pos)
        return self.save()

    def needs_monitoring(self, today: date) -> list:
        """Positions that still need price updates: open ones, plus closed
        ones whose old-rules shadow is still open. Positions past expiry get
        force-settled instead (bot was offline at their close).

        load() guarantees one bad record can't crash startup; that guarantee has
        to hold at runtime too. expires_on() (parses self.expiry) and
        old_rules[...] can still raise on a constructible-but-malformed record
        (e.g. a blank/invalid expiry, old_rules==null), and this runs OUTSIDE
        scanner's per-position try/except — so a single bad row would otherwise
        drop EVERY live position from price/exit monitoring. Guard per record."""
        out = []
        for p in self.positions:
            try:
                if p.state == "closed" and p.old_rules["status"] != "open":
                    continue
                if p.expires_on() < today:
                    self._force_expire(p)
                    continue
                out.append(p)
            except Exception as e:
                print(f"skipping unmonitorable position {getattr(p, 'id', '?')}: {e}")
        return out

    def _force_expire(self, p: Position, save: bool = True):
        """Settle a position whose expiry passed while the bot was offline,
        using the last price it ever saw (labeled as such). If it was NEVER
        marked, do NOT invent a 0% result — that fabricates a breakeven/loss on
        the scoreboard (honesty rule). Settle it 'not graded' and leave
        final_pnl_pct None so closed()/live_stats exclude it. save=False
        settles in memory only (the nightly review grades a settled view
        without touching positions.json)."""
        # that day's real bell, not a fixed 16:00: a half day closes at 13:00
        # and the settle must not record a close that never happened (#246)
        try:
            ts = close_t(p.expires_on()).strftime("%H:%M:%S")
        except (TypeError, ValueError):
            ts = "16:00:00"
        try:
            day = p.expires_on().isoformat()   # the settle is as of that bell
        except (TypeError, ValueError, AttributeError):
            day = None
        if p.state != "closed":
            if p.last_mark_pct is None:  # no price ever seen -> ungraded
                p.final_exit = {
                    "date": day, "time": ts, "pct": None,
                    "mark": p.last_mark if p.last_mark is not None else p.entry_mid,
                    "reason": "expired untracked (no price ever seen; not graded)"}
                p.final_pnl_pct = None
            else:
                p.final_exit = {"date": day, "time": ts, "pct": p.last_mark_pct,
                                "mark": p.last_mark,
                                "reason": "expired (bot offline at close; last known price)"}
                p.final_pnl_pct = p.weighted_final(p.last_mark_pct)
            p.state = "closed"
        if p.old_rules["status"] == "open":
            # the shadow's own last comparable price; records saved before it
            # was tracked lack last_pct and fall back to the position's mark
            last_pct = p.old_rules.get("last_pct")
            if last_pct is None:
                last_pct = p.last_mark_pct if p.last_mark_pct is not None else 0.0
            p.old_rules.update(status="closed", exit_pct=last_pct,
                               exit_reason="old time stop (last known)", exit_time=ts)
        if save:
            self.save()

    def settle_overdue(self, day, now: datetime, save: bool = True) -> list:
        """Force-settle positions from `day` that are still open even though
        their expiry-day 16:00 ET close has passed (the bot was down at the
        bell), so an after-hours grader (the nightly review) sees the same
        settled truth the next session's needs_monitoring would produce.
        needs_monitoring only settles strictly-past days because on expiry
        day itself step() settles at the close with a real mark; a review
        running at 21:00 on that same day needs the >= 16:00 case too. `now`
        must be ET. save=False settles in memory only, so a --dry-run stays
        write-free and the daytime monitoring path remains the one writer.
        Same per-record guard as needs_monitoring: one malformed record
        (unparseable expiry) must never abort the sweep. Returns the settled
        positions."""
        settled = []
        for p in self.for_date(day):
            try:
                if p.state == "closed":
                    continue
                exp = p.expires_on()
                if exp < now.date() or (exp == now.date()
                                        and now.time() >= close_t(exp)):
                    self._force_expire(p, save=save)
                    settled.append(p)
            except Exception as e:
                print(f"skipping unsettleable position "
                      f"{getattr(p, 'id', '?')}: {e}")
        return settled

    def open_same_direction(self, direction: str) -> bool:
        return any(p.state != "closed" and p.direction == direction
                   for p in self.positions)

    def opened_today(self, today: date) -> set:
        return {p.ticker for p in self.positions if p.date == str(today)}

    def closed(self) -> list:
        return [p for p in self.positions if p.final_pnl_pct is not None]

    def settled(self) -> list:
        """Every position that closed, graded or not. closed() is the graded
        subset everything statistical reads; this is for counting the ones
        that closed without a price ever being seen (issue #56)."""
        return [p for p in self.positions if p.state == "closed"]

    def for_date(self, day) -> list:
        return [p for p in self.positions if p.date == str(day)]
