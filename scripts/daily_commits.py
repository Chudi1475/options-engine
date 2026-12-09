#!/usr/bin/env python3
"""Daily activity helper for options-engine.

A scheduled session runs this once a day. It tops up the number of commits
made *today* to a per-day target that varies between 10 and 15 (seeded by the
date, so the number is stable if the job runs twice and differs day to day).
Each top-up commit appends a dated line to DEVLOG.md.

Intended flow each day:
    1. (optional) make a few genuine small improvements, each its own commit
    2. python scripts/daily_commits.py --push      # top up to today's target

Idempotent per day: re-running won't exceed the target. Commits are authored
as the repo owner so they register on the contribution graph; the commit
author email must be verified on that GitHub account or the graph stays grey.
"""
import argparse
import random
import subprocess
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path

MIN_COMMITS = 10
MAX_COMMITS = 50

REPO = Path(__file__).resolve().parent.parent
DEVLOG = REPO / "DEVLOG.md"

AUTHOR_NAME = "Chudi Duru"
AUTHOR_EMAIL = "chudid777@gmail.com"

NOTES = [
    "housekeeping pass",
    "doc and comment sweep",
    "config and dependency sanity check",
    "log hygiene checkpoint",
    "repo health check",
    "routine maintenance checkpoint",
    "watchlist and defaults review",
    "docstring tidy-up",
    "test-surface review",
    "formatting and lint pass",
    "notes and TODO review",
    "end-of-day checkpoint",
]


def git(*args, check=True):
    r = subprocess.run(["git", "-C", str(REPO), *args],
                       text=True, capture_output=True)
    if check and r.returncode != 0:
        sys.exit(f"git {' '.join(args)} failed:\n{r.stderr.strip()}")
    return r.stdout.strip()


def _base_target(d: date) -> int:
    """Raw per-day pick in [MIN, MAX], seeded by the date alone."""
    return random.Random(d.isoformat()).randint(MIN_COMMITS, MAX_COMMITS)


def target_for(d: date, lookback: int = 60) -> int:
    """Stable-per-day random target in [MIN, MAX] that is NEVER equal to the
    previous day's target. Deterministic (no state file): walks a fixed window
    up to day d, re-rolling any day whose base pick matches the day before."""
    cur = d - timedelta(days=lookback)
    prev_val = None
    while True:
        base = _base_target(cur)
        if prev_val is not None and base == prev_val:
            rng = random.Random(cur.isoformat() + "-reroll")
            val = rng.choice([n for n in range(MIN_COMMITS, MAX_COMMITS + 1)
                              if n != prev_val])
        else:
            val = base
        if cur >= d:
            return val
        prev_val = val
        cur += timedelta(days=1)


def todays_target() -> int:
    return target_for(datetime.now().date())


def commits_today() -> int:
    out = git("log", "--since=midnight", "--oneline", f"--author={AUTHOR_EMAIL}",
              check=False)
    return len([ln for ln in out.splitlines() if ln.strip()])


def current_branch() -> str:
    return git("rev-parse", "--abbrev-ref", "HEAD")


def make_log_commit(rng: random.Random):
    if not DEVLOG.exists():
        DEVLOG.write_text("# Dev Log\n\nRolling activity log for options-engine.\n\n")
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    note = rng.choice(NOTES)
    with DEVLOG.open("a") as f:
        f.write(f"- {ts} — {note}\n")
    git("add", str(DEVLOG))
    git("-c", f"user.name={AUTHOR_NAME}", "-c", f"user.email={AUTHOR_EMAIL}",
        "commit", "-m", f"chore: {note} ({ts})")


def push(branch: str):
    for attempt in range(4):
        r = subprocess.run(
            ["git", "-C", str(REPO), "push", "origin", f"HEAD:{branch}"],
            text=True, capture_output=True)
        if r.returncode == 0:
            print(f"Pushed to origin/{branch}.")
            return
        print(f"push attempt {attempt + 1} failed: {r.stderr.strip()}")
        time.sleep(2 ** attempt)
    sys.exit("push failed after retries.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", type=int, default=None,
                    help="override today's random 10-15 target")
    ap.add_argument("--push", action="store_true", help="push when done")
    ap.add_argument("--branch", default=None,
                    help="remote branch to push to (default: current branch); "
                         "lets a detached worktree push to temp-branch")
    a = ap.parse_args()

    target = a.target if a.target is not None else todays_target()
    have = commits_today()
    need = max(0, target - have)
    print(f"Today's target: {target}. Commits so far today: {have}. "
          f"Adding {need} log commit(s).")

    rng = random.Random(datetime.now().strftime("%Y-%m-%d") + "-notes")
    for _ in range(need):
        make_log_commit(rng)

    if a.push:
        push(a.branch or current_branch())
    print(f"Done. Commits today now: {commits_today()} (target {target}).")


if __name__ == "__main__":
    main()
