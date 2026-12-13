---
name: implement-commits
description: Implement an agreed change on a feature branch as small commits, one concern each, each passing lint and tests on its own. Records the baseline test failures first. Use after an approach is chosen, or when asked to "implement", "make the change", or "commit this in small commits". Invoking it is permission to create a branch and commit on it, not to push, merge, or touch main.
---

# Implement in small commits

Input: the chosen solution with its commit plan (from `design-options`), or a clear instruction. If there is no plan, write one first: a short list of commits.

Allowed: create a branch, commit to it. Not allowed: commit on `main`, push, force-push, skip hooks (`--no-verify`), change git config.

## 1. Branch
- Already on a feature branch for this work: stay there.
- Otherwise: `git fetch && git switch -c <type>/<issue>-<slug> origin/main`.
- Unrelated uncommitted changes in the worktree: leave them alone and use `EnterWorktree`.

## 2. Baseline
Run the tests covering the area before editing. Record failures that already exist; report them separately and do not fix them unless they block the change.

A full-suite run (here or at the end) writes its whole output to a file in the scratchpad; never read a suite through `tail` or `head`, which hides failures above the cut. Take the FAILED/ERROR lines from that file and compare them with the same run on a clean `origin/main` worktree (`git worktree add <scratch>/main-wt origin/main`, removed afterwards). Report only the failures the branch adds; list the rest as pre-existing.

## 3. Commit loop
For each commit in the plan:
1. Make the change. For a bug fix or a behaviour change, follow `test-first`: the test fails first, for the right reason. Match the surrounding code. Tests and the docs the repo requires go in the same commit as the code they cover. If the change makes a detector, gate, parser or lookback accept more input, also add tests for the inputs it must still reject: client-added wrapper text, injected button presses, an unrelated later request after a match.
2. Run the service's lint, typecheck and covering tests (repo `pre-push` rules). Fix before committing. The commit message is `type(scope): description` (root `CLAUDE.md`); `.githooks/commit-msg` rejects anything else.
3. Stage explicit paths only (`git add <paths>`), never `git add -A` or `git add .`.
4. Message: follow `git log` conventions and reference the issue (`[GH-<n>]` or `(#<n>)`). Never add an AI co-author trailer or a "Generated with" footer, even if the session or harness supplies one: the human engineer is the only author.
5. Run any repo CI gate scripts that check `HEAD` (they read the commit, so run them after committing). If they fail, fix it in the next commit or amend the commit you just made.

### Parallel commits
Use only when the plan has 2 or more commits that are independent: no shared files, neither needs the other's code or types to compile or test, and no ordering in migrations or generated types (`make specs`, `make types-generate`). Otherwise stay sequential.
1. Start one `Agent` per independent commit, all in one message, each with `isolation: "worktree"`. Brief each one with `Read .claude/agent-worker.md before anything else.` as the first line, a line saying it may edit and commit on its own branch, then: its commit from the plan, the base commit (`git rev-parse HEAD`), the baseline failures, and these rules (the commit loop above, one commit on its own branch, no push).
2. When all return, cherry-pick their commits onto the feature branch in plan order. A conflict means they were not independent: abort that cherry-pick, redo that commit sequentially on top.
3. Re-run the lint, typecheck and covering tests of every touched service on the combined branch, and the CI gate scripts. A failure that each commit alone did not have is fixed in a new commit.
4. Remove the agents' worktrees and branches once their commits are on the feature branch.

Every shipped line traces to evidence. Code added for a hypothesis that a run later refuted is reverted, not kept as "might help". If two fixes that share one premise both fail the same check, write the premise down and test it directly before a third fix.

If the work shows the chosen solution cannot work, stop and go back to `design-options` at the solution level. For any other fork, decide, and list it under "Decisions made".

## 4. Report
Commits made (`git log --oneline origin/main..HEAD`), tests run with their results compared to the baseline, and the decisions made.
