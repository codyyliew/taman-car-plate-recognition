---
name: prune-context
description: Find stale, wrong, duplicated or contradicting entries in the files agents load every session (CLAUDE.md files, .claude/rules, AGENTS.md, ~/.claude/memory.md, skills) by checking each claim against the code, then propose cuts and fixes. Use when context files feel long or out of date, after a large refactor or rename, monthly, or when asked to "clean up CLAUDE.md", "prune memory", "check the rules are still true", or "what in my context is stale".
---

# Prune context

Input: a repo (default: current) and/or the user's files (`~/.claude/CLAUDE.md`, `~/.claude/memory.md`, `~/.claude/skills/*`). Nothing changes until the user approves it.

## 1. Check every claim mechanically
Run `scripts/check_refs.py <file>...` on each file. It checks every backticked path, `path:line` and snake_case/CamelCase identifier against the repo (`git ls-files`, `git grep`). Every MISSING is a candidate, not a verdict: a name proposed for a future split is meant to be missing.

## 2. Check what the script cannot
For each candidate, and for every section of the file:
- **Wrong:** the code now does something else. Read it; quote the line.
- **Stale numbers:** LOC, counts or dates in backlog tables (`wc -l` the file; a file now under its ceiling leaves the backlog).
- **Duplicate:** the same rule in two files. Keep it where the repo's own rules say it belongs (root CLAUDE.md is a map; ADRs and feature docs hold detail).
- **Contradiction:** two files disagree. Say which is right, with the code as evidence.
- **Done or expired:** a temporary exception whose closing condition happened (a PR merged, a date passed). Check with `gh pr view`.
- **Not load-bearing:** derivable from the code, git log or a linter config, or an instruction the agent already follows without it.
- **Memory:** an entry in `memory.md` that a repo rule or a hook now enforces can go.

## 3. Propose
Table: `| File:line | Problem | Evidence | Proposed change (exact text or delete) |`, plus the token saving per file (`wc -c` / 4). Ask which to apply (`AskUserQuestion`, multi-select).

## 4. Apply
- User files (`~/.claude/*`): edit directly.
- Repo files: a branch via `implement-commits` (`docs(repo): ...`), PR only if the user asks.
Report what changed and the before/after size of each file.
