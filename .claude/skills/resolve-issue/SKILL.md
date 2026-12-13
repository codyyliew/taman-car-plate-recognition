---
name: resolve-issue
description: Take a GitHub issue all the way to a verified PR by running the phase skills in order, with two points where it waits for the user to choose. Use when the user says "resolve issue", "fix issue #N", "/resolve-issue <issue>", or hands over an issue URL or number to be taken to a PR.
---

# Resolve issue

Input: a GitHub issue number or URL, or a pasted description. If there is none, ask for it.

Invoking this skill is the user's explicit request to create a branch, commit, run the local stack, push that branch, and open a PR. It is not permission to commit on or push to `main`, force-push, skip hooks, merge, or deploy anywhere.

Run the phases in order by invoking each skill. It waits for the user at exactly two points: Gate 1 and Gate 2. After Gate 2, run to the end without asking, except for the blockers each skill names.

Ledger: at the start, put every phase below into the session's task list, word for word (if there is no task tool, keep the checklist in your progress messages). Mark each one done only when its finish condition is met: investigate has a confirmed cause or a stated hypothesis, each gate has the user's pick, the commits pass their checks, self-review finished a clean round, verify says PASS, the PR is open. Never delete a phase. If you skip one, keep it listed as `skip: <reason>` and repeat the reason in the final report. When the user says "continue", resume from the first phase that is not done.

Decision log: from the first phase, keep `~/.claude/handoffs/<repo>-<branch>.md` per the `handoff` skill. Append one row to its Decisions table for each choice made without the user (what, why, evidence, result), at the moment it is made. If the session is interrupted, `handoff resume` picks up from it.

1. `investigate`: if a PR already exists for the issue, link it to the issue and stop. Its acceptance criteria are the bar for every later phase.
2. `design-options` at the `direction` level. Gate 1: wait for the pick.
3. `design-options` at the `solution` level, inside the chosen direction. Gate 2: wait for the pick.
4. `implement-commits` with the chosen commit plan.
5. `self-review` (it runs `blast-radius` and `cross-review` in its first round).
6. `verify` on the full local stack, for each acceptance criterion and the edge states. It records the flow, shows before vs after, and opens the evidence page for the user.
   - On a failure, go back to step 4 (fix in a new commit), then 5, then verify again (6).
   - Stop and report the evidence if the same failure survives 3 loops, or if the cause is outside the repo (the stack won't start, infra, a missing secret).
7. `open-pr`, only after step 6 passes. Link or summarise the verify evidence in the PR's verification line.

Final report, in a few lines: the PR URL, the verify verdict and the evidence page path, the consider findings from `cross-review`, decisions made without the user, and anything skipped. After the PR has been reviewed, suggest running `learn-from-review` on it.
