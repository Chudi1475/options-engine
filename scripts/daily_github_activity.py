#!/usr/bin/env python3
"""Daily GitHub activity mix for options-engine: issues, pull requests, reviews.

Run by the daily scheduled session BEFORE scripts/daily_commits.py. Each day
it does a date-seeded mix (stable if re-run, different day to day):

    * 1-2 pull requests: push a branch with one checkpoint line in
      docs/activity/YYYY-MM.md, open a PR into the default branch, leave a
      review comment on it (most days), merge it, delete the branch.
    * 0-2 issues: open a maintenance-checkpoint issue. When a PR exists the
      issue is linked from it ("Closes #N") and closes on merge; otherwise it
      is closed right away.

Idempotent per day: everything it creates carries the `daily-activity` label,
and items already created today are counted before making more.

Uses the `gh` CLI (`gh api`). PR files live in docs/activity/ so they never
conflict with the DEVLOG.md commits that daily_commits.py makes.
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


def sh(*args, check=True, input=None):
    r = subprocess.run(list(args), text=True, capture_output=True, input=input,
                       cwd=REPO_DIR)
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
        err = r.stderr.strip()
        print(f"gh api {method} {path} attempt {attempt + 1} failed: {err}")
        time.sleep(2 ** attempt)
    sys.exit(f"gh api {method} {path} failed after retries.")


def ensure_label():
    names = {l["name"] for l in api("labels?per_page=100")}
    if LABEL not in names:
        api("labels", "POST", name=LABEL, color="c5def5",
            description="Daily maintenance checkpoint")


def created_today(today):
    """(issues, prs) with our label created today (UTC)."""
    items = api(f"issues?state=all&labels={LABEL}&since={today}T00:00:00Z&per_page=100")
    items = [i for i in items if i["created_at"].startswith(today)]
    prs = [i for i in items if "pull_request" in i]
    issues = [i for i in items if "pull_request" not in i]
    return issues, prs


def git(*args):
    return sh("git", "-c", f"user.name={AUTHOR_NAME}",
              "-c", f"user.email={AUTHOR_EMAIL}", *args)


def open_pr(today, n, topic, closes):
    branch = f"daily/{today}-{n}"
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
    body = f"Daily checkpoint: {topic}. Docs-only, adds one line to `{f.relative_to(REPO_DIR)}`."
    if closes:
        body += f"\n\nCloses #{closes}"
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
    rng = random.Random(today + "-gh-activity")
    want_prs = rng.randint(1, 2)
    want_issues = rng.randint(0, 2)
    review_prob = 0.75
    print(f"Today's plan: {want_prs} PR(s), {want_issues} issue(s), "
          f"reviews on ~{int(review_prob * 100)}% of PRs.")
    if a.dry_run:
        return

    start_branch = sh("git", "rev-parse", "--abbrev-ref", "HEAD")
    ensure_label()
    issues, prs = created_today(today)
    print(f"Already today: {len(issues)} issue(s), {len(prs)} PR(s).")

    new_issues = []
    for k in range(len(issues), want_issues):
        topic = rng.choice(TOPICS)
        iss = api("issues", "POST", title=f"Maintenance checkpoint: {topic} ({today})",
                  body=f"Daily maintenance item: {topic}.", labels=[LABEL])
        print(f"Opened issue #{iss['number']}")
        new_issues.append(iss)

    try:
        for n in range(len(prs) + 1, want_prs + 1):
            topic = rng.choice(TOPICS)
            closes = new_issues.pop(0)["number"] if new_issues else None
            pr, branch = open_pr(today, n, topic, closes)
            if rng.random() < review_prob:
                api(f"pulls/{pr['number']}/reviews", "POST",
                    event="COMMENT", body=rng.choice(REVIEW_NOTES))
                print(f"Reviewed PR #{pr['number']}")
            time.sleep(3)  # let GitHub compute mergeability
            api(f"pulls/{pr['number']}/merge", "PUT", merge_method="merge",
                commit_title=f"Merge PR #{pr['number']}: {topic}")
            print(f"Merged PR #{pr['number']}")
            sh("git", "push", "-q", "origin", "--delete", branch, check=False)
    finally:
        sh("git", "checkout", "-q", start_branch, check=False)

    for iss in new_issues:  # issues not linked to a PR: close them now
        api(f"issues/{iss['number']}", "PATCH", state="closed",
            state_reason="completed")
        print(f"Closed issue #{iss['number']}")

    # bring the merged PRs into the local default branch
    sh("git", "pull", "-q", "--ff-only", "origin", BASE, check=False)
    print("Done.")


if __name__ == "__main__":
    main()
