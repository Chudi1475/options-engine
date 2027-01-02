"""The always-on improvement engine: Claude codes this repo better while idle.

Explicitly authorized by the owner (Chudi) on 2026-07-10: "the whole point is
to teach itself... approve it." Design reviewed in SELF_IMPROVE.md.

Runs headless Claude Code sessions in a loop. Each cycle picks ONE
high-leverage improvement (coach proposals, BACKLOG.md, lessons, code
health), implements it, verifies it offline, and commits. When the Claude
usage limit hits, it counts down exactly 5 hours 5 minutes and resumes on
its own. Safety fences, enforced by THIS wrapper, not by trust:

- scoped tools only (file tools + python + git); NO permission-skip flag
- the wrapper re-runs compile + the test suite itself and auto-reverts any
  commit that fails; the session's word is never trusted
- never deploys (deploys stay manual: `railway up --detach`), never pushes
  unless AUTO_PUSH is flipped True by the owner
- the frozen sniper constants and trading thresholds are off-limits to the
  session by prompt AND checked by the wrapper gate below
- kill switch: create a file named SELF_IMPROVE_OFF in the repo root

Install as a Scheduled Task (starts at logon, restarts if it dies): see
SELF_IMPROVE.md. Logs: logs/self_improve/<date>/.
"""

import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

REPO = Path(__file__).resolve().parent
PYEXE = str(REPO / ".venv" / "Scripts" / "python.exe")
CT = ZoneInfo("America/Chicago")

USAGE_WAIT_S = 5 * 3600 + 5 * 60   # the owner's rule: 5 hours 5 minutes
CYCLE_GAP_S = 120                  # breathe between cycles
CYCLE_TIMEOUT_S = 2 * 3600         # kill a runaway session
PAUSE_FILE = REPO / "SELF_IMPROVE_OFF"
AUTO_PUSH = False  # owner flips this to push each gated commit to origin

# files the loop must never change on its own; a commit touching them is
# reverted by the wrapper even if the tests pass
PROTECTED = {"fvg.py", "config.py", ".env", "self_improve.py"}

# scoped permissions: everything the engine needs, nothing more.
ALLOWED_TOOLS = (
    "Read Glob Grep Edit Write "
    "Bash(python:*) Bash(.venv/Scripts/python.exe:*) "
    "Bash(git add:*) Bash(git commit:*) Bash(git diff:*) "
    "Bash(git log:*) Bash(git status:*)"
)

USAGE_PATTERNS = re.compile(
    r"usage limit|session limit|rate.?limit|resets at|out of credits|"
    r"credit balance", re.IGNORECASE)

# "resets 5am", "resets at 5:30 pm", "resets 11pm (America/Chicago)" ...
RESET_STAMP = re.compile(
    r"resets(?:\s+at)?\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)", re.IGNORECASE)
PROBE_EVERY_S = 15 * 60   # fallback: knock every 15 min until the door opens
RESUME_BUFFER_S = 180     # start a touch after the stated reset, not on it

PROMPT = """You are the autonomous improvement engine for options-engine, a
live options-alert Telegram bot. You run unattended. Do exactly ONE complete,
verified improvement this session, then stop.

Pick the highest-leverage item you can FULLY finish offline, in this order:
1. An escalated proposal in data/coach_proposals.jsonl (sightings >= 3) that
   is a pure code/plumbing change (not a trading-threshold change).
2. A concrete item from BACKLOG.md you can complete now.
3. A recurring pain point in data/lessons_digest.md or reports/edge_lessons.md
   fixable by a code change (not a strategy change).
4. A real bug, a latency win, a missing test, or a clarity fix in user-facing
   text (plain language, never an em dash in user-facing strings).

Hard rules:
- NEVER modify fvg.py, config.py, .env, or self_improve.py. Trading
  thresholds and the verified sniper constants change only with a new
  verified backtest round, which you cannot run here. If your best idea
  needs one, append it to BACKLOG.md under 'needs backtest' instead.
- Never send Telegram messages, never deploy, never push, never touch git
  history (no rebase/reset/amend).
- Verify before committing: compile every file you touched with
  .venv/Scripts/python.exe -m py_compile, then run
  .venv/Scripts/python.exe test_pipeline.py, test_adduser.py,
test_no_hardcoded_stats.py, test_session_fixes.py, test_market_calendar.py,
test_instance_lease.py, test_instance_lifecycle.py and test_no_em_dash.py.
All must pass. If you change a rule number, change
it in config.py and let strategy_spec render it: never type a stat into a card,
a prompt or a doc, and run `python gen_docs.py` after a config change.
- Commit with git add <files> && git commit -m "<what and why, one line>".
- If nothing worthwhile is left, append 2-3 specific new ideas to BACKLOG.md
  and commit that instead. Never invent busywork.
"""


def log_dir() -> Path:
    d = REPO / "logs" / "self_improve" / datetime.now(CT).strftime("%Y-%m-%d")
    d.mkdir(parents=True, exist_ok=True)
    return d


def say(msg: str):
    line = f"[{datetime.now(CT):%H:%M:%S}] {msg}"
    print(line, flush=True)
    try:
        with (log_dir() / "engine.log").open("a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


def read_env() -> dict:
    """Tiny KEY=VALUE parse of the repo .env (no dotenv dependency)."""
    env = {}
    try:
        for line in (REPO / ".env").read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    except OSError:
        pass
    return env


def telegram_notify(text: str):
    """Best effort; never crashes the engine."""
    env = read_env()
    token = env.get("TELEGRAM_BOT_TOKEN", "")
    chat = env.get("OWNER_CHAT_ID") or \
        (env.get("TELEGRAM_CHAT_IDS", "").split(",") or [""])[0].strip()
    if not token or not chat:
        return
    try:
        import requests
        requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                      json={"chat_id": chat, "text": text}, timeout=10)
    except Exception:
        pass


def git(*args) -> str:
    try:
        r = subprocess.run(["git"] + list(args), cwd=REPO, timeout=120,
                           capture_output=True, text=True, errors="replace")
        return (r.stdout or "") + (r.stderr or "")
    except Exception as e:
        return f"git error: {e}"


def head_commit() -> str:
    return git("rev-parse", "HEAD").strip()


def changed_files(since: str) -> list:
    out = git("diff", "--name-only", f"{since}..HEAD")
    return [f.strip() for f in out.split() if f.strip()]


def run_checks(files: list) -> bool:
    """The wrapper's own gate; never trust the session's word for it."""
    try:
        touched_protected = [f for f in files
                             if Path(f).name in PROTECTED]
        if touched_protected:
            say(f"gate: PROTECTED file touched: {touched_protected}")
            return False
        py = [f for f in files if f.endswith(".py") and (REPO / f).exists()]
        if py:
            r = subprocess.run([PYEXE, "-m", "py_compile"] + py, cwd=REPO,
                               timeout=120, capture_output=True, text=True)
            if r.returncode != 0:
                say(f"gate: compile failed: {r.stderr[:300]}")
                return False
        # test_review_packet_gate.py reaches the review packet's own suite,
        # which lives outside this repo. it SKIPs when no packet is on the
        # machine, so a worker without the review kit still passes the gate.
        for test in ("test_pipeline.py", "test_adduser.py",
                     "test_no_hardcoded_stats.py", "test_session_fixes.py",
                     "test_market_calendar.py", "test_review_regressions.py",
                     "test_ledger_integrity.py", "test_review_import.py",
                     "test_grading_integrity.py", "test_instance_lease.py",
                     "test_no_em_dash.py", "test_review_packet_gate.py",
                     "test_packet_provenance.py", "test_charts.py",
                     "test_exit_styles.py", "test_symbols.py",
                     # W05. Astra W00: a new test file the release command
                     # never executes cannot establish a fix. No parentheses
                     # in this tuple, ever: release_manifest._gate_tests parses
                     # it with a non-greedy stop at the first close bracket.
                     "test_storage_faults.py",
                     # W01, the five-state ownership contract.
                     "test_instance_lifecycle.py",
                     # W02, durable events: crash at every persist, send and
                     # link boundary.
                     "test_event_recovery.py",
                     # W02 follow-up, the journal's READS: an unreadable daily
                     # file, a stale index, an intent older than the retention
                     # window, and an attempt nobody ever heard back from.
                     "test_journal_integrity.py",
                     # The adversarial pass over the W05/W01/W02 batch. A green
                     # suite hid thirteen defects in scanner, telegram and
                     # storage_io: the dry run wire, the news_seen brick, the
                     # missing ACTIVE exit edges, the unscheduled replay and a
                     # delivered card with no tracked position behind it.
                     "test_batchA_regressions.py",
                     # W03, deterministic grading jobs: the declared instrument
                     # and strategy horizon Astra A21 reversed, the named
                     # denominator conventions, job versus measurement
                     # completion, the per id partition, and the retries that
                     # had no caller left to perform them.
                     "test_grading_jobs.py",
                     # W04, review isolation: the legacy lessons row two
                     # reviews both claimed, the correction whose supersede
                     # never landed, the lesson counted as derived after the
                     # disk refused it, and an honest loss verdict refused for
                     # containing the letters w i n.
                     "test_import_recovery.py",
                     # W04, billing isolation: the /brain that answered
                     # "already checking" when no worker existed, the verdict
                     # reported for a request that never left the process, and
                     # the M12 per call cost row.
                     "test_probe_dispatch.py",
                     # W06, the observation recorder: the A15 censoring where
                     # the chosen exit stops the record early, the direction
                     # versus strike controls A12 separates, a missing
                     # timestamp, a duplicate or out of order sample, a full
                     # storage queue and a restart mid observation.
                     "test_trade_recorder.py",
                     # W07, the optional manual fill journal: the duplicate
                     # reply, the ambiguous candidate, the partial close, the
                     # over close, the late correction, the silence that stays
                     # unknown rather than becoming no trade, and two users
                     # reporting one signal.
                     "test_fill_journal.py",
                     "test_completion.py", "test_research_contracts.py",
                     "test_finish_integration.py",
                     # issue 3, the hard stop: the default, the env override,
                     # the stamp at entry that keeps an open trade on its own
                     # stop, and legacy rows that reload at minus ninety.
                     "test_hard_stop.py",
                     # issue 7, trades not news: the breaking-news thread that
                     # never starts, the catalyst watch that collects nothing,
                     # the morning and entry cards with no headline line, and
                     # the earnings skip that stays on because it makes the bot
                     # pickier rather than louder.
                     "test_quiet_alerts.py",
                     # issue 8, options only: forex off the sniper roster, the
                     # gate refusing an FX symbol, and a quoted record that
                     # counts only the symbols the gate can still fire.
                     "test_options_only.py",
                     # the running per-setup tally that goes on every alert and
                     # is re-added at the end of each day, so the next card on
                     # that ticker carries a denominator including today.
                     "test_setup_record.py",
                     # the money floor: no alert on a contract under the
                     # owner's minimum premium, checked before anything is
                     # written or sent, and never fatal to a real trade.
                     "test_min_premium.py",
                     # issue 11, bigger trades: a full stop-out costs 3% of the
                     # account, correlated trades stay half size, and the size
                     # never touches which setups alert.
                     "test_trade_size.py",
                     # the live price read with the alpaca keys set, the
                     # configuration the gate strips: an undefined name there
                     # killed the monitor on every stock ticker for two months.
                     "test_feed_latest_price.py",
                     # a live alert fires between bar boundaries: the grader
                     # called that a gap on every row and graded nothing in
                     # 270 nightly passes.
                     "test_grading_entry_alignment.py",
                     # the six month review: spy calls and tsla puts only, a
                     # real bid or no alert, one alert a day, no new sniper
                     # entries, and a text to the owner when the monitor
                     # keeps failing.
                     "test_fewer_better_alerts.py",
                     # issues 9 and 10: the version name in one place, and
                     # /charges, the owner's plain-words cost breakdown built
                     # only from the cost rows the bot already writes.
                     "test_charges.py",
                     # one contract cannot be halved: the entry card gives the
                     # one-contract exit in dollars, from the entry price, the
                     # first target and the trade's own stop.
                     "test_one_contract.py", "test_live_gate.py", "test_lint_undefined_names.py", "test_setup_nan_open.py", "test_retry_failed_only.py", "test_watch_pin_read_time.py", "test_backtest_bar_close_window.py", "test_tg_failed_poll_wait.py", "test_outage_read_it.py", "test_self_improve_revert_range.py", "test_recap_bad_clock.py", "test_fill_correction_time_day.py", "test_recap_gave_up.py", "test_trade_recorder_no_manifest.py", "test_risk_nan_row.py", "test_instance_renew_busy.py", "test_recap_minutes_bad_date.py", "test_calendar_negative_cache.py", "test_recorded_risk_mode.py", "test_account_env_positive.py", "test_recap_trail_day.py", "test_fill_report_own_time_day.py", "test_recap_stop_day.py", "test_closed_past_date.py", "test_sniper_after_close.py", "test_recap_missed_day_close.py", "test_shadow_force_expire_last_pct.py", "test_weekly_tie_plural.py", "test_learn_morning_days.py", "test_earnings_stale_past.py", "test_sniper_naive_entry_ts.py", "test_chart_stale_tag.py", "test_recap_expiring_open.py", "test_holiday_closure_rebroadcast.py", "test_ticker_request_retry.py", "test_feed_reset_day.py", "test_weekly_open_carried.py", "test_broadcast_job_dup_sends.py", "test_fill_bare_pm_time.py", "test_fill_time_next_day.py", "test_analyze_day_partial.py", "test_win_chance_tier.py", "test_recap_multiday_stop.py", "test_watch_pin_holiday.py", "test_news_take_outage.py", "test_risk_gap_recheck.py", "test_ticket_examples_options.py", "test_source_commit_env.py", "test_requirements_bounded.py", "test_card_bracket_note.py", "test_risk_gate_gap_day.py", "test_gap_check_retry.py", "test_earnings_stale_beats_blind.py", "test_half_day_eod.py", "test_fill_strike_not_count.py", "test_recap_weekly_expiry.py", "test_recap_carried_close.py", "test_exit_leg_date.py", "test_sniper_stale_exit_time.py", "test_holiday_observed_name.py", "test_truth_check_exit_day.py", "test_force_expire_close_time.py", "test_stop_card_after_half.py", "test_nightly_watch_heading.py", "test_recap_tag_expiry.py", "test_throttles_fresh_boot.py", "test_replay_due_uptime.py", "test_weekly_unpriced.py", "test_coach_deferral_text.py", "test_weekly_next_session.py", "test_recap_next_session.py", "test_recap_stop_after_half.py", "test_help_lists_commands.py", "test_fill_caption_report.py", "test_fill_n_more.py", "test_expiry_str_datetime.py", "test_holiday_week_expiry.py", "test_fill_zone_hint_time.py", "test_fills_own_coverage.py", "test_fill_multi_leg.py", "test_fill_n_of_m.py", "test_fill_fee_cents.py", "test_fill_leading_dot_price.py", "test_fill_cents_price.py", "test_fill_correction_zone.py", "test_fill_sell_words.py", "test_fill_qty_strike_x.py", "test_coach_malformed_item.py", "test_coach_top_real.py", "test_downtime_half_day.py", "test_recap_legacy_half_day.py", "test_latest_price_finite.py", "test_expiry_card_close.py", "test_verdict_sign_first.py", "test_log_trade_finite.py", "test_truth_check_window.py", "test_risk_calendar_blind.py", "test_read_crypto_dash.py", "test_spec_missing_count.py", "test_split_message_utf16.py", "test_recorder_naive_stamp.py", "test_exit_shadow_label.py", "test_fill_side_nearest_verb.py", "test_option_line_et_today.py", "test_pending_sends_merge.py", "test_job_attempt_recorded.py", "test_journal_retry_by_ref.py", "test_telegram_poll_errors.py", "test_reqfrom_confirm_saved.py", "test_risk_account_confirm_saved.py", "test_user_access_confirm_saved.py", "test_closed_confirm_saved.py", "test_intake_state_skip.py", "test_chat_history_no_wipe.py", "test_trades_ledger_no_wipe.py", "test_learn_review_append.py", "test_ledger_missing_stop.py", "test_ledger_append_visible.py", "test_coach_append_visible.py", "test_coach_one_sighting_per_day.py", "test_alerts_log_no_raise.py", "test_record_alert_no_raise.py", "test_append_after_torn_line.py", "test_catalyst_ledger_torn_line.py", "test_catalyst_refresh_per_event.py", "test_reload_unwatched_setup.py", "test_earnings_lookup_visible.py", "test_fill_side_words.py", "test_report_drift_health.py", "test_proposal_numbers.py", "test_request_status_repeat.py", "test_closed_day_key.py", "test_adduser_chat_id.py", "test_account_value_finite.py", "test_calendar_cache_write.py", "test_no_price_yet.py", "test_study_wins_empty.py", "test_replay_day.py", "test_architecture_map.py", "test_catalyst_switch.py", "test_env_docs.py", "test_weekly_no_fake_zero.py", "test_history_one_sided.py", "test_source_commit_warning.py", "test_risk_news_reason.py", "test_coach_lesson_line.py", "test_runtime_versions.py", "test_public_commands.py", "test_lint_unused_imports.py", "test_news_macro_boundaries.py", "test_ticker_request_once.py", "test_speed_fixes.py", "test_exit_shadow.py"):
            r = subprocess.run([PYEXE, test], cwd=REPO, timeout=600,
                               capture_output=True, text=True, errors="replace")
            if r.returncode != 0:
                say(f"gate: {test} failed: {(r.stdout or '')[-300:]}")
                return False
        return True
    except Exception as e:
        say(f"gate error (treating as fail): {e}")
        return False


def countdown(total_s: int, why: str):
    """The 5h05m usage-limit wait, with a live console countdown."""
    resume_at = datetime.now(CT) + timedelta(seconds=total_s)
    stamp = f"{resume_at:%I:%M %p CT}".lstrip("0")
    say(f"usage limit hit ({why[:120]}). Counting down "
        f"{total_s // 3600}h{(total_s % 3600) // 60:02d}m; resuming at {stamp}.")
    telegram_notify("🤖⏸️ Claude usage limit hit. The improvement engine is "
                    f"waiting 5h05m and resumes at {stamp}.")
    end = time.monotonic() + total_s
    tty = sys.stdout.isatty()
    last_log = 0.0
    while True:
        left = end - time.monotonic()
        if left <= 0:
            break
        h, rem = divmod(int(left), 3600)
        m, s = divmod(rem, 60)
        if tty:
            print(f"\r  resuming in {h}:{m:02d}:{s:02d}  ", end="", flush=True)
        elif time.monotonic() - last_log > 600:  # scheduled task: log/10 min
            say(f"waiting... {h}h{m:02d}m left")
            last_log = time.monotonic()
        time.sleep(min(60, max(1, left)))
    if tty:
        print()
    say("countdown done, resuming.")
    telegram_notify("🤖▶️ The 5h05m wait is over. Improvement engine is back "
                    "to making the bot better.")


def parse_reset_wait_s(out: str):
    """Pull the actual reset time out of the CLI's limit message and return
    seconds until then (+ a small buffer), or None if no stamp was given."""
    m = RESET_STAMP.search(out or "")
    if not m:
        return None
    hour = int(m.group(1)) % 12
    if m.group(3).lower() == "pm":
        hour += 12
    minute = int(m.group(2) or 0)
    now = datetime.now(CT)
    target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    return int((target - now).total_seconds()) + RESUME_BUFFER_S


def usage_is_back() -> bool:
    """One tiny probe call: succeeds only when usage has actually returned."""
    exe = shutil.which("claude")
    if not exe:
        return False
    try:
        r = subprocess.run([exe, "-p", "reply with exactly: ok"],
                           cwd=REPO, timeout=180, capture_output=True,
                           text=True, errors="replace")
        out = (r.stdout or "") + (r.stderr or "")
        return r.returncode == 0 and not USAGE_PATTERNS.search(out)
    except Exception:
        return False


def wait_for_usage(out: str):
    """Resume the moment usage is actually back: use the reset time the CLI
    printed when it gave one; otherwise probe every 15 minutes. The old
    fixed 5h05m stands only as the hard cap."""
    wait_s = parse_reset_wait_s(out)
    if wait_s is not None:
        countdown(min(wait_s, USAGE_WAIT_S + 3600),
                  "CLI said when usage resets; waiting until then")
        return
    say("limit message had no reset time; probing every 15 min instead")
    telegram_notify("🤖⏸️ Claude usage limit hit. No reset time given, so "
                    "the engine will knock every 15 minutes and resume the "
                    "moment usage is back (5h05m cap).")
    deadline = time.monotonic() + USAGE_WAIT_S
    while time.monotonic() < deadline:
        time.sleep(min(PROBE_EVERY_S, max(1, deadline - time.monotonic())))
        if usage_is_back():
            say("probe succeeded: usage is back, resuming early")
            telegram_notify("🤖▶️ Usage is back. Improvement engine resumed "
                            "ahead of the 5h05m cap.")
            return
        say("probe: still limited, next knock in 15 min")
    say("hit the 5h05m cap, resuming")
    telegram_notify("🤖▶️ 5h05m cap reached. Improvement engine resuming.")


def claude_cmd() -> list:
    exe = shutil.which("claude")
    if not exe:
        say("claude CLI not found on PATH; cannot run. Exiting.")
        raise SystemExit(1)
    return [exe, "-p", PROMPT, "--allowedTools", ALLOWED_TOOLS]


def one_cycle(n: int) -> str:
    """Run one headless improvement session. Returns 'ok'|'limit'|'error'."""
    before = head_commit()
    logfile = log_dir() / f"cycle_{n:04d}.log"
    say(f"cycle {n}: session starting (log: {logfile.name})")
    try:
        r = subprocess.run(claude_cmd(), cwd=REPO, timeout=CYCLE_TIMEOUT_S,
                           capture_output=True, text=True, errors="replace")
        out = (r.stdout or "") + "\n" + (r.stderr or "")
    except subprocess.TimeoutExpired:
        say(f"cycle {n}: killed after {CYCLE_TIMEOUT_S // 60} min")
        return "error"
    try:
        logfile.write_text(out, encoding="utf-8")
    except OSError:
        pass
    one_cycle.last_out = out  # wait_for_usage parses the reset stamp from it

    if USAGE_PATTERNS.search(out) and (r.returncode != 0
                                       or "usage limit" in out.lower()):
        return "limit"

    after = head_commit()
    if after == before:
        say(f"cycle {n}: no commit landed")
        return "ok"
    files = changed_files(before)
    if run_checks(files):
        subject = git("log", "-1", "--format=%s").strip()
        say(f"cycle {n}: committed + gates passed: {subject}")
        telegram_notify(f"🤖✅ bot improved itself: {subject[:300]}")
        if AUTO_PUSH:
            git("push", "origin", "main")
    else:
        # revert EVERY commit the session landed, not just the last one: the
        # gate judged the whole before..after range, and the next cycle starts
        # from the revert, so an earlier commit left behind is never checked
        say(f"cycle {n}: gates FAILED, reverting {before[:8]}..{after[:8]}")
        rev = git("revert", "--no-edit", f"{before}..{after}")
        if "error" in rev.lower() or "conflict" in rev.lower():
            say(f"revert hit trouble, manual look needed: {rev[:200]}")
        telegram_notify("🤖↩️ an improvement failed its safety checks and "
                        "was rolled back automatically. Nothing broke.")
    return "ok"


def main():
    if "--dry-run" in sys.argv:
        say("dry run: exercising the machinery without invoking claude")
        env = read_env()
        say(f".env parse: token={'yes' if env.get('TELEGRAM_BOT_TOKEN') else 'no'}, "
            f"owner_chat={'yes' if (env.get('OWNER_CHAT_ID') or env.get('TELEGRAM_CHAT_IDS')) else 'no'}")
        fake = "Error: You've hit your usage limit. Your limit resets at 5am."
        assert USAGE_PATTERNS.search(fake), "usage pattern must match CLI text"
        say("usage-limit pattern matches the real CLI message: OK")
        assert not run_checks(["fvg.py"]), "protected-file gate must trip"
        say("protected-file gate trips on fvg.py: OK")
        assert run_checks([]), "empty change set must pass gates"
        say("full test-suite gate passes on clean tree: OK")
        countdown(3, "dry-run sample (3s stand-in for 18300s)")
        say("dry run complete")
        return
    say("improvement engine up. Pause anytime: create SELF_IMPROVE_OFF")
    telegram_notify("🤖 improvement engine is up: the bot now codes itself "
                    "while idle. Pause: SELF_IMPROVE_OFF file. Logs: "
                    "logs/self_improve/")
    n = 0
    while True:
        if PAUSE_FILE.exists():
            say("paused (SELF_IMPROVE_OFF exists); checking again in 5 min")
            time.sleep(300)
            continue
        n += 1
        try:
            result = one_cycle(n)
        except SystemExit:
            raise
        except Exception as e:
            say(f"cycle {n} crashed (continuing): {e}")
            result = "error"
        if result == "limit":
            wait_for_usage(getattr(one_cycle, "last_out", ""))
        else:
            time.sleep(CYCLE_GAP_S)


if __name__ == "__main__":
    main()
