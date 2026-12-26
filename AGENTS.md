# AGENTS.md — Bibliomia agent working agreement

This file is mandatory reading for AI agents working in this repository. It
works together with `README.md`, `CONTRIBUTING.md`, `docs/DEVELOPMENT.md`,
`docs/SPEC.md`, and the linked GitHub issue. If these conflict, stop and ask
the maintainer before changing anything.

## Sources of truth

- **Product scope and release plan:** [`docs/SPEC.md`](docs/SPEC.md).
- **Work items:** GitHub issues grouped by version milestones (`v0.2.0`,
  `v0.3.0`, `v1.0.0`, plus the post-1.0 backlog).
- **Immediate scope:** the linked issue's acceptance criteria. If they conflict
  with the spec, or the issue looks underspecified, ask before implementing.
- **Development guidance:** [`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md) and
  [`README.md`](README.md).
- **Decisions:** update `docs/SPEC.md` (or add a short decision note) only when
  the issue calls for it or the maintainer asks.

## Non-negotiable workflow

1. **Never work directly on `main`.**
   - Every change starts from updated `origin/main` on a branch named
     `issue/<number>-<short-slug>` for exactly one GitHub issue.
   - Start with `./scripts/start-issue.sh <issue-number> <slug>` (or
     `gh issue develop <number> --checkout --name issue/<number>-<slug> --base main`).
   - Never commit, push, force-push, or merge directly to `main`.
   - Never merge `main` into an issue branch; rebase on `origin/main` instead.

2. **One issue = one branch = one pull request.**
   - Do not mix unrelated fixes, refactors, dependency upgrades, or formatting
     churn into the branch.
   - If the work reveals new scope or an issue needs splitting, stop and ask
     the maintainer; new work needs a new issue and a new branch/PR.
   - Respect issue dependencies. Do not start a blocked issue unless the
     maintainer explicitly asks.

3. **Atomic, readable commits.**
   - Use Conventional Commits: `feat(scope): …`, `fix(scope): …`, `docs(scope): …`,
     `test(scope): …`, `refactor(scope): …`, `chore(scope): …`, `ci(scope): …`,
     `build(scope): …`, `release(scope): …`, `perf(scope): …`.
   - Keep each commit to one logical change that leaves the repo consistent;
     run the relevant checks before committing when the codebase supports them.
   - Remove WIP/fixup commits by rebasing before marking a PR ready for review.
   - After review has started, prefer additive review-fix commits over rewriting
     history unless the maintainer asks for a rebase. When history must be
     rewritten, use `git push --force-with-lease` only on the issue branch —
     never plain `--force`.

4. **Pull requests are the review gate.**
   - Push early and open a **draft PR** using the repository template. Draft PRs
     are expected while work is in progress.
   - The PR body must contain `Closes #<issue-number>` for the linked issue.
     `pr-policy` CI enforces this and the branch name.
   - Mark the PR ready for review only when acceptance criteria are met, commits
     are clean, relevant checks pass, and UI evidence (when applicable) is
     attached. If blocked, keep it as a draft and state what is blocking.
   - Report exact verification commands/results. CI is the final authority once
     a check exists.
   - **Never approve, self-merge, enable auto-merge, or close a PR to bypass
     review.** The maintainer reviews and merges all PRs.

5. **UI evidence.**
   - There is no external design gate for Bibliomia. For UI changes, include
     screenshots or concrete browser verification notes in the PR body.
   - Check mobile and desktop behavior where relevant, and report the viewport
     or browser used.

6. **After merge.**
   - The maintainer merges with **Rebase and merge**; GitHub auto-deletes the
     remote branch.
   - After the maintainer confirms the merge, switch to `main`, fast-forward
     pull with prune, delete the local issue branch, and verify the linked
     issue closed. Never delete the remote branch before merge.
   - Because rebase merge rewrites SHAs, `git branch -d` may report the local
     branch as not fully merged; verify the PR is merged, then use
     `git branch -D` if needed.

7. **Do not bypass guardrails.**
   - Do not use `git commit --no-verify`, `git push --no-verify`, or similar
     bypasses unless the maintainer explicitly instructs it for a specific
     exceptional case.
   - Run `./scripts/setup-dev.sh` in a fresh clone to enable the repository
     hooks.
   - Do not edit repository settings, rulesets, secrets, deploy keys, or
     webhooks unless the maintainer explicitly asks. The bootstrap handoff for
     issue #12 authorized the initial settings/ruleset setup.

8. **Repository hygiene and issue discipline.**
   - Never commit `.env`, `bibliomia.db*`, `.venv`, caches, credentials,
     tokens, local paths, or generated build output.
   - Do not change labels, milestones, assignees, or the scope of unrelated
     issues. Progress comments on the linked issue are fine when useful.
   - Do not mark issues closed manually; let the merged PR's closing link do it
     unless the maintainer asks otherwise.
   - Leave the working tree clean when you stop, and report the branch, PR,
     test results, and anything still blocked.

## Local checks

From the repository root:

```sh
UV_CACHE_DIR=.uv-cache uv run ruff check .
UV_CACHE_DIR=.uv-cache uv run pytest -q
for file in app/web/static/*.js; do node --check "$file"; done
```

The image publishing workflow runs the same checks through
`.github/workflows/ci.yml` before building images.

## When in doubt

Ask the maintainer before changing scope, workflow, dependencies, or repository
configuration.
