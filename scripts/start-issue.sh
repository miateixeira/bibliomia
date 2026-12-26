#!/usr/bin/env bash
set -euo pipefail

usage() {
  echo "Usage: $0 <issue-number> <short-slug>" >&2
  echo "Example: $0 12 workflow-bootstrap" >&2
  exit 1
}

[[ $# -eq 2 ]] || usage

issue="$1"
slug="$2"

if [[ ! "$issue" =~ ^[0-9]+$ ]]; then
  echo "error: issue number must be numeric." >&2
  exit 1
fi

if [[ ! "$slug" =~ ^[a-z0-9]+(-[a-z0-9]+)*$ ]]; then
  echo "error: slug must be lowercase kebab-case (letters, digits, single hyphens)." >&2
  exit 1
fi

repo_root="$(git rev-parse --show-toplevel)"
cd "$repo_root"

if [[ -n "$(git status --porcelain)" ]]; then
  echo "error: working tree is not clean. Commit, stash, or discard changes first." >&2
  exit 1
fi

git fetch origin --prune
git switch main
git pull --ff-only

branch="issue/${issue}-${slug}"

if git show-ref --verify --quiet "refs/heads/${branch}"; then
  echo "error: local branch ${branch} already exists." >&2
  exit 1
fi

if git ls-remote --exit-code --heads origin "${branch}" >/dev/null 2>&1; then
  echo "error: remote branch origin/${branch} already exists." >&2
  exit 1
fi

if command -v gh >/dev/null 2>&1; then
  gh issue develop "$issue" --checkout --name "$branch" --base main
else
  git switch -c "$branch" origin/main
  echo "gh not found: created local branch ${branch} without linking it to issue #${issue}."
fi

echo "Started ${branch} for issue #${issue}."
