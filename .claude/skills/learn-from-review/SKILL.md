---
name: learn-from-review
description: Turn the mistakes found on a PR or in a session (review comments, CI failures, the user's corrections) into changes that stop them happening again, preferring a check that fails mechanically over a note to remember. Proposes every change and applies only what the user approves. Use after a PR is reviewed or merged, after a long task, or when asked to "learn from this", "reflect", "don't make this mistake again", or "what should we change so this doesn't recur".
---

# Learn from review

Input: a PR number (default: the current branch's PR), and/or this session. Nothing is changed until the user approves it.

## 1. Collect the mistakes
- Review comments: `gh pr view <n> --comments`, `gh api repos/{owner}/{repo}/pulls/<n>/comments`, `gh api repos/{owner}/{repo}/pulls/<n>/reviews`.
- CI: failed checks on the PR and the commits that fixed them (`gh pr checks <n>`, `git log`).
- This session: where the user corrected you, rejected an approach, or had to repeat an instruction.
Keep only real mistakes: something that was wrong and was changed because of the comment. Drop questions, nits that were declined, and one-off facts about this PR. Keep a lesson only if it will still hold in six months and would change what a future agent does; drop SHAs, versions and counts that drift.

## 2. Generalise
For each mistake, write the class of mistake, not the instance ("known-shape payload typed as dict[str, Any]", not "the foo response in bar.py"). Group repeats. A mistake that appeared on 2 or more PRs, or that a reviewer called out more than once, ranks first.

## 3. Pick where the fix lives
Prefer the highest option that works, and say why each higher one did not:
1. Architecture that removes it: one owner per piece of state, one supported way per task, the wrong import made impossible, a hand-synced list replaced by one source of truth, dead code an agent would copy deleted.
2. A check that fails on its own: a type, a lint or CI script whose error names what to use instead, a test, a git hook in `.githooks/`, or a Claude Code hook in `.claude/settings.json`. If the pattern is already common, fail only on new occurrences. Repo changes go through a normal PR.
3. A repo rule: the component's `CLAUDE.md` or `.claude/rules/*`. This is shared with the team: only for team conventions, and only through a PR.
4. A skill edit: one of the repo's skills in `.claude/skills/` (e.g. a new check in `self-review`, a step in `investigate`).
5. A line in the repo's `CLAUDE.md`. Prose is last: nothing fails when an agent skips it.

Check `.claude/enforcement.md` first (create it if missing). If the rule is already there with prose as its only enforcer, this mistake is a repeat: move it up at least one level in this change, not another sentence. If a rule elsewhere already covers it, strengthen where it is applied (e.g. `self-review`) rather than writing it twice.

## 4. Propose and wait
Show a table: `| Mistake (class) | Seen on | Proposed change | Where | Why there |`, with the exact text or diff of each change. Ask which to apply (`AskUserQuestion`, multi-select).

## 5. Apply the approved ones
- Every change goes through a branch with `implement-commits`; date each new `CLAUDE.md` line's source in the commit message.
- Repo changes (checks, rules, CLAUDE.md): make them on a new branch with `implement-commits`, and open the PR only if the user asks.
- Prove every new check (type, lint, hook, test) fails on the real past mistake: run it on the commit before the fix, or on a scratch copy with the fix reverted, and keep that output. A check that passes there catches nothing; rewrite it. Run the same command the CI or hook runs.
- Update `.claude/enforcement.md`, one row per rule: `| Rule | Enforced by (level + path) | Proof it fails | Last repeat |`. Delete a row once its mistake can no longer happen.
- Report what changed, where, the fail-before output of each check, and what was skipped.
