# Contributing to Bibliomia

Bibliomia is developed issue-by-issue: **one GitHub issue → one branch → atomic
commits → one pull request**, reviewed and merged by the maintainer. AI agents
must also follow [`AGENTS.md`](AGENTS.md), which encodes the same rules in more
detail.

The product scope and release plan live in [`docs/SPEC.md`](docs/SPEC.md);
work is tracked in [GitHub issues](https://github.com/miateixeira/bibliomia/issues)
and version [milestones](https://github.com/miateixeira/bibliomia/milestones).
The workflow was bootstrapped in issue #12.

## 1. Set up your clone

```sh
git clone https://github.com/miateixeira/bibliomia.git
cd bibliomia
./scripts/setup-dev.sh
UV_CACHE_DIR=.uv-cache uv sync --extra dev
```

`setup-dev.sh` points Git at the repository hooks in `.githooks/`:

- `pre-commit` refuses direct commits on `main`.
- `commit-msg` enforces Conventional Commit headers and the 100-character
  subject limit.
- `pre-push` refuses pushes to `main`.

The repository ruleset and GitHub merge settings enforce the same rules
remotely; local hooks are a safety net.

## 2. Start an issue branch

Pick an open, unblocked issue from a milestone. Then run:

```sh
./scripts/start-issue.sh <issue-number> <short-slug>
```

For example: `./scripts/start-issue.sh 12 workflow-bootstrap` creates
`issue/12-workflow-bootstrap` from updated `origin/main` and links it to issue
#12 with `gh issue develop`.

Rules:

- Branch pattern: `issue/<issue-number>-<lowercase-kebab-slug>`.
- One issue per branch and PR. Split oversized work into new issues instead of
  growing the branch.
- Do not start an issue while its dependencies are open.
- Never commit, push, force-push, or merge directly to `main`.
- Never merge `main` into an issue branch; rebase on `origin/main` instead.
- Start from a clean working tree; the script checks `git status --porcelain`.

## 3. Commit atomically

Use Conventional Commits:

```text
<type>(<scope>): <imperative summary>
```

Allowed types: `feat`, `fix`, `docs`, `test`, `refactor`, `chore`, `ci`,
`build`, `release`, `perf`.

Keep each commit to one logical change that leaves the repository consistent.
Run the relevant checks before committing. Do not leave WIP/fixup commits in a
PR that is ready for review — clean them up with an interactive rebase before
requesting review. After review starts, prefer review-fix commits unless the
maintainer asks for a rebase.

Subjects are capped at 100 characters by `.githooks/commit-msg`. Merge,
revert, `fixup!`, and `squash!` headers are allowed.

## 4. Open and prepare the pull request

Push your branch and open a draft PR early:

```sh
git push -u origin HEAD
gh pr create --draft --base main --fill
```

Complete `.github/pull_request_template.md`:

- Put `Closes #<issue-number>` in the PR body. `pr-policy` CI checks that this
  matches the branch.
- Summarize what changed and why.
- List verification commands/results.
- For UI changes, include screenshots or concrete browser verification notes.
- Call out risks and follow-ups.

Mark the PR **ready for review** only when the acceptance criteria are met,
commits are clean, and relevant checks pass. If you are blocked, keep it as a
draft and explain the blocker. New scope discovered along the way goes into a
new issue, not this PR.

## 5. Review, merge, and clean up

- The maintainer reviews every PR. Agents and contributors **never self-merge
  or approve their own PR**.
- Review feedback is addressed with additional commits (or a rebase when the
  maintainer asks).
- Merge method: **Rebase and merge only**. Merge commits and squash merging are
  disabled so each atomic commit lands on `main`.
- GitHub auto-deletes the remote head branch after merge.
- After merge, clean up locally:

```sh
git switch main
git pull --prune --ff-only
git branch -d issue/<number>-<slug>
```

Because rebase merge rewrites SHAs, `git branch -d` may report the branch as not
fully merged. Verify the PR is merged, then delete it with
`git branch -D issue/<number>-<slug>` if needed.

Never delete the remote branch before merge. Do not bypass hooks with
`--no-verify` unless the maintainer explicitly asks.

## 6. Checks and tooling

- `.github/workflows/pr-policy.yml` runs `pr-policy` on pull requests and
  checks the branch name, `Closes #<number>` link, and branch/issue match.
- `.github/workflows/ci.yml` runs `ruff check .`, `pytest -q`, and
  `node --check` for frontend scripts.
- `.github/workflows/publish-image.yml` calls the CI workflow as required checks
  before building or publishing the GHCR image.
- Repository rulesets require `pr-policy` and the CI check, and require the
  branch to be up to date with `main` before merging.

Local command equivalents:

```sh
UV_CACHE_DIR=.uv-cache uv run ruff check .
UV_CACHE_DIR=.uv-cache uv run pytest -q
for file in app/web/static/*.js; do node --check "$file"; done
```
