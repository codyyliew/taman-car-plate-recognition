---
name: cross-review
description: Adversarial review of a diff by several independent reviewers on different models, each trying to break it from a different angle. Findings are sorted into act, consider, noted and dismissed, with a reason for each. It never edits files. Use on a contested design, a risky change, before opening a PR, or when asked for a "second opinion", "cross-model review", "try to break this", or "interrogate".
---

# Cross review

Input: a diff (default `origin/main...HEAD` plus uncommitted changes) and, if there are any, the acceptance criteria and the chosen design. Read-only: never edit files, commit or push.

## 1. Pick the reviewers
Use 3 reviewers:
- Claude subagents (`Agent`, `general-purpose`) with `model` set to `sonnet` or `haiku` only, at least one of each, even if you run on one of them. Never `fable`, `opus` or another provider. The different angles in step 2 keep the two on the same model independent.

## 2. Brief them
Each reviewer gets the same material and a different angle. Give them the code, not your conclusions: no "I think it's fine", no hypothesis to confirm.
- Material: the diff (`git diff` saved to a scratch file, or the branch name and repo path), the acceptance criteria, the relevant `CLAUDE.md` and rules paths, and what the change is meant to do in one line.
- Angles (one each):
  1. Correctness: wrong outputs, edge inputs (empty, huge, unicode, concurrent, retry), error paths, off-by-one, state left behind, false positives (inputs the change now wrongly accepts), stale context from earlier turns or calls.
  2. Contracts and callers: callers not updated, wire format and schema drift, client parity, migrations, config and env, backward compatibility.
  3. Design and risk: does it fix the cause or hide the symptom, simpler alternatives, security and data exposure, performance on hot paths, what it makes harder later.
- Brief opens with `Read .claude/agent-worker.md before anything else.`
- Ask each for findings only, each proven by a run against the real code: `path:line`, the exact command (failing test, repro script, `curl`), the output it printed, the output the intent requires, and severity. Repros go in the reviewer's scratch dir or worktree. A risk they could not run is listed separately as `unrun`, never as a finding. No style nits.

Run them in parallel.

## 3. Triage
Rerun each finding's command yourself. A reviewer's confidence, or agreement between reviewers, is not evidence.
- act: you reran it, the output shows the failure, it breaks the intent, and it is in scope. It must be fixed before the PR.
- consider: a design trade-off, or an `unrun` risk you could not settle with a run either. The user decides. Never put an unproven finding in act.
- noted: real, but out of scope or already there before this change. Report it; do not fix it here.
- dismissed: wrong, with a one-line reason (e.g. "caller at x.py:40 already guards None").
Merge duplicates and note which reviewers agreed. Agreement across models raises priority; it does not replace checking.

## Report
A table `| Bucket | Finding | path:line | Command → output | Reviewers | Why |`, sorted act first. Then which reviewers and models ran. Fixing is for the caller (`self-review` or the user).
