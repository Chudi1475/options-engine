#!/bin/bash
# SessionStart hook — on each Claude Code cloud-session startup, top up the
# day's commit count on the default branch (temp-branch). All work happens in a
# throwaway `git worktree`, so it NEVER touches the session's working tree or
# the branch you're on. Idempotent per day (safe to fire on every session).
set -uo pipefail

# Read the hook payload before emitting the async directive.
input=$(cat 2>/dev/null || true)
echo '{"async": true, "asyncTimeout": 600000}'

# Everything below runs in the background; log for debugging.
exec >/tmp/session-start-commits.log 2>&1

# Cloud sessions only, and only a fresh startup (skip resume/clear/compact).
[ "${CLAUDE_CODE_REMOTE:-}" = "true" ] || exit 0
source=$(printf '%s' "$input" \
  | python3 -c 'import sys,json;print(json.load(sys.stdin).get("source",""))' \
  2>/dev/null || echo "")
[ "$source" = "startup" ] || exit 0

cd "${CLAUDE_PROJECT_DIR:-.}" || exit 0
git fetch --quiet origin temp-branch || exit 0

WTBASE=$(mktemp -d)
WT="$WTBASE/wt"
cleanup() {
  git worktree remove --force "$WT" >/dev/null 2>&1 || true
  rm -rf "$WTBASE" >/dev/null 2>&1 || true
}
trap cleanup EXIT

git worktree add --quiet --detach "$WT" origin/temp-branch || exit 0
cd "$WT" || exit 0
git config user.name "Chudi Duru"
git config user.email "chudid777@gmail.com"
python3 scripts/daily_commits.py --push --branch temp-branch
