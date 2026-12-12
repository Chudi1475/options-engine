#!/usr/bin/env python3
"""Daily GitHub activity for options-engine: pull requests, issues, reviews.

Run once a day by the scheduled session. No direct commits are made to the
default branch. Each day picks a date-seeded total of 30-60 actions (stable if
re-run, different day to day; leaning high until BOOST_UNTIL) and splits them at random between:

    * pull requests: push the reused daily/activity branch with one
      checkpoint line in docs/activity/YYYY-MM.md, open a PR into the default
      branch, merge it. Each PR is merged before the next opens, so the branch
      always fast-forwards.
    * review comments on those PRs (never more reviews than PRs).
    * issues: a maintenance-checkpoint issue. Linked from a PR ("Closes #N")
      when one is available, otherwise closed right away.

Idempotent per day: everything carries the `daily-activity` label, and what
was already done today is counted before doing more.

Uses the `gh` CLI (`gh api`).
"""
import argparse
import json
import random
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent.parent
GH_REPO = "Chudi1475/options-engine"
BASE = "temp-branch"
LABEL = "daily-activity"
MIN_ACTIONS = 30
MAX_ACTIONS = 60
# Until this date (UTC), days lean toward the top of the range.
BOOST_UNTIL = "2027-04-12"
PR_BRANCH = "daily/activity"
PAUSE = 3  # seconds between write calls, to stay clear of GitHub abuse limits
AUTHOR_NAME = "Chudi Duru"
AUTHOR_EMAIL = "chudid777@gmail.com"

TOPICS = [
    "doc and comment sweep",
    "config and dependency sanity check",
    "log hygiene checkpoint",
    "watchlist and defaults review",
    "test-surface review",
    "notes and TODO review",
    "repo health check",
    "routine maintenance checkpoint",
]
REVIEW_NOTES = [
    "Checked the diff: docs-only change, no runtime code touched. Looks good.",
    "Reviewed: single checkpoint line under docs/activity/, nothing else changed.",
    "Docs-only, no strategy, config or scanner files touched. Fine to merge.",
]


def sh(*args, check=True):
    r = subprocess.run(list(args), text=True, capture_output=True, cwd=REPO_DIR)
    if check and r.returncode != 0:
        sys.exit(f"{' '.join(args[:3])} failed:\n{r.stderr.strip()}")
    return r.stdout.strip()


def api(path, method="GET", **fields):
    args = ["gh", "api", "-X", method, f"repos/{GH_REPO}/{path}"]
    body = json.dumps(fields) if fields else None
    if body:
        args += ["--input", "-"]
    for attempt in range(4):
        r = subprocess.run(args, text=True, capture_output=True, input=body,
                           cwd=REPO_DIR)
        if r.returncode == 0:
            return json.loads(r.stdout) if r.stdout.strip() else {}
        print(f"gh api {method} {path} attempt {attempt + 1} failed: "
              f"{r.stderr.strip()}")
        time.sleep(5 * 2 ** attempt)
    sys.exit(f"gh api {method} {path} failed after retries.")


def git(*args):
    return sh("git", "-c", f"user.name={AUTHOR_NAME}",
              "-c", f"user.email={AUTHOR_EMAIL}", *args)


def plan(today):
    """Date-seeded split of 30-60 actions into PRs, issues and reviews.

    Before BOOST_UNTIL the total is the higher of two rolls, so most days
    land in the upper part of the range (average about 50 instead of 45).
    """
    rng = random.Random(today + "-gh-activity")
    total = rng.randint(MIN_ACTIONS, MAX_ACTIONS)
    if today < BOOST_UNTIL:
        total = max(total, rng.randint(MIN_ACTIONS, MAX_ACTIONS))
    picks = rng.choices(["pr", "issue", "review"], weights=[4, 3, 3], k=total)
    prs, issues, reviews = (picks.count(k) for k in ("pr", "issue", "review"))
    while reviews > prs:  # a review needs a PR to sit on
        reviews -= 1
        prs += 1
    if prs == 0:
        issues -= 1
        prs = 1
    return rng, total, prs, issues, reviews


def ensure_label():
    names = {l["name"] for l in api("labels?per_page=100")}
    if LABEL not in names:
        api("labels", "POST", name=LABEL, color="c5def5",
            description="Daily maintenance checkpoint")


def created_today(today):
    """(issues, prs) with our label created today (UTC)."""
    items = api(f"issues?state=all&labels={LABEL}&since={today}T00:00:00Z"
                f"&per_page=100")
    items = [i for i in items if i["created_at"].startswith(today)]
    prs = [i for i in items if "pull_request" in i]
    issues = [i for i in items if "pull_request" not in i]
    return issues, prs


def reviews_on(pr_numbers):
    return sum(1 for n in pr_numbers if api(f"pulls/{n}/reviews"))


def open_pr(today, n, topic, closes):
    branch = PR_BRANCH  # reused: cloud sessions may not delete branches
    git("fetch", "-q", "origin", BASE)
    git("checkout", "-q", "-B", branch, f"origin/{BASE}")
    f = REPO_DIR / "docs" / "activity" / f"{today[:7]}.md"
    f.parent.mkdir(parents=True, exist_ok=True)
    if not f.exists():
        f.write_text(f"# Activity {today[:7]}\n\n")
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    with f.open("a") as fh:
        fh.write(f"- {ts}: {topic}\n")
    git("add", str(f))
    git("commit", "-q", "-m", f"docs: {topic} ({today})")
    git("push", "-q", "origin", f"HEAD:refs/heads/{branch}")
    body = (f"Daily checkpoint: {topic}. Docs-only, adds one line to "
            f"`{f.relative_to(REPO_DIR)}`.")
    if closes:
        body += f"\n\nCloses #{closes}"
    time.sleep(PAUSE)
    pr = api("pulls", "POST", title=f"docs: {topic} ({today})", head=branch,
             base=BASE, body=body)
    api(f"issues/{pr['number']}/labels", "POST", labels=[LABEL])
    print(f"Opened PR #{pr['number']}")
    return pr, branch


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="print the plan only")
    a = ap.parse_args()

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    rng, total, want_prs, want_issues, want_reviews = plan(today)
    print(f"Today's plan: {total} actions = {want_prs} PR(s), "
          f"{want_issues} issue(s), {want_reviews} review(s).")
    if a.dry_run:
        return

    start_branch = sh("git", "rev-parse", "--abbrev-ref", "HEAD")
    ensure_label()
    issues, prs = created_today(today)
    have_reviews = reviews_on([p["number"] for p in prs])
    print(f"Already today: {len(prs)} PR(s), {len(issues)} issue(s), "
          f"{have_reviews} review(s).")

    new_issues = []
    for _ in range(len(issues), want_issues):
        topic = rng.choice(TOPICS)
        time.sleep(PAUSE)
        iss = api("issues", "POST",
                  title=f"Maintenance checkpoint: {topic} ({today})",
                  body=f"Daily maintenance item: {topic}.", labels=[LABEL])
        print(f"Opened issue #{iss['number']}")
        new_issues.append(iss)

    reviews_left = max(0, want_reviews - have_reviews)
    try:
        for n in range(len(prs) + 1, want_prs + 1):
            topic = rng.choice(TOPICS)
            closes = new_issues.pop(0)["number"] if new_issues else None
            pr, branch = open_pr(today, n, topic, closes)
            if reviews_left:
                time.sleep(PAUSE)
                api(f"pulls/{pr['number']}/reviews", "POST",
                    event="COMMENT", body=rng.choice(REVIEW_NOTES))
                reviews_left -= 1
                print(f"Reviewed PR #{pr['number']}")
            time.sleep(PAUSE)  # also lets GitHub compute mergeability
            api(f"pulls/{pr['number']}/merge", "PUT", merge_method="merge",
                commit_title=f"Merge PR #{pr['number']}: {topic}")
            print(f"Merged PR #{pr['number']}")
    finally:
        sh("git", "checkout", "-q", start_branch, check=False)

    for iss in new_issues:  # issues not linked to a PR: close them now
        api(f"issues/{iss['number']}", "PATCH", state="closed",
            state_reason="completed")
        print(f"Closed issue #{iss['number']}")
    if reviews_left:
        print(f"Note: {reviews_left} review(s) skipped, no new PR to review.")

    sh("git", "pull", "-q", "--ff-only", "origin", BASE, check=False)
    print("Done.")


if __name__ == "__main__":
    main()
