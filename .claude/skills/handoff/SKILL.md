---
name: handoff
description: Pause work cleanly so it can be resumed later, or resume work a previous session left. Keeps one handoff file per branch with the goal, state, next step and a decision log. Use when asked to "pause", "stop here", "save where we are", "pick up where I left off", "resume", "continue from yesterday", "take over this branch", or at the start of work on a branch that already has commits.
---

# Handoff

File: `~/.claude/handoffs/<repo>-<branch>.md` (repo = `basename $(git rev-parse --show-toplevel)`, `/` in the branch replaced by `-`). Outside the repo, so it never gets committed.

```
# <branch>
Goal: <one line, and the issue/PR link>
Updated: <date time>
## State
- Done: <phases or commits that are finished, with their check>
- In progress: <what was mid-way, uncommitted files>
- Next: <the single next action, concrete enough to start without rereading>
- Blocked on: <the user's decision or an outside fact, or none>
## Decisions
| When | Decision | Why | Evidence | Result |
```

## pause
1. Stop any process this session started (stack, emulators, background jobs), unless the user wants them left running; say which.
2. Uncommitted work: list it. Do not commit or stash unless the user asks; tell them what is uncommitted.
3. Write or update the file. "Next" must name one action, not a list.
4. Report the file path and the Next line.

## resume
1. Read the handoff file if it exists. Then rebuild the live state, which wins over the file where they differ:
   - `git status`, `git log --oneline origin/main..HEAD`, uncommitted diff.
   - The PR, if any: `gh pr view --comments`, `gh pr checks`, review threads not yet answered.
   - The issue and its acceptance criteria.
2. Run the covering tests once so the starting state is known, not assumed.
3. Write a brief: goal, what is done (verified now), what changed since the file was written (new commits, CI, review comments), and the next action.
4. If the work came from `resolve-issue`, continue from its first phase that is not done. Otherwise continue with Next, unless it needs the user's decision.
