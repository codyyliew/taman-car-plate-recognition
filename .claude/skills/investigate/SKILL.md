---
name: investigate
description: Understand a bug, issue or feature request before changing anything. Load the issue, read the relevant CLAUDE.md files, trace the code path, reproduce the failure, and write down requirements, acceptance criteria and the current architecture. Use when starting on a GitHub issue, debugging a reported failure, or when asked to "investigate", "look into", "why does X happen", or "reproduce".
---

# Investigate

Input: a GitHub issue number or URL, a bug report, an error or log, or a description. If there is none, ask for it.

This skill only reads and reproduces. It changes no tracked file. Scratch tests and scripts go in the scratchpad.

## 1. Load the context
1. Issue: `gh issue view <n> --comments` (repo from the URL or `git remote`).
2. Existing work: look for an open or merged PR already linked to the issue (`gh pr list --state all --search <n>`, the issue's cross-references, branch names). If one exists, stop and report it. Do not redo the work.
3. Read the repo's `CLAUDE.md`, the `CLAUDE.md` of every component on the path, and any rules file for this kind of work.

## 2. Trace
Follow the path the report describes from entry point to storage or output: routes, services, cross-service calls, tables, events. Read the code; do not guess. Find every caller of anything you suspect.

Then find why the suspect code is the way it is, before proposing to change it: `git log -L <start>,<end>:<file>` or `git blame -w` on the lines, the PR that added them (`gh pr list --state merged --search <sha>`, `gh pr view <n> --comments`), its linked issue, and any ADR or feature doc that mentions it. A guard or odd branch often fixed an earlier bug; note it so the fix does not bring that bug back.

## 3. Reproduce (bugs)
Reproduce before explaining. Prefer a failing test in the repo's test style, run with the repo's test command. Otherwise use a minimal command (`curl`, script, CLI call) or a browser flow (`verify`). Compare with `main` when the bug may be branch-specific.

Confirm the cause with runtime evidence, not by reading: a log line, a debugger or scratch-print value, or a change in the failing input that flips the result. A plausible cause you have not observed is a hypothesis; label it that way. "Inconclusive" is not a confirmed cause and not a pass.
If you cannot reproduce it, say so and state what evidence the explanation rests on.

## 4. Report
A question with no bug or change behind it ("how does X work", "why is Y like this"): skip step 3, answer it, back each claim with `path:line` or the PR that made it, mark inferences, say what the code and history do not answer, and stop there.

Otherwise keep it short:
- Cause (bugs): the exact `path:line` and why it fails, with the reproduction output and the runtime evidence (or marked as a hypothesis).
- History: why the code is like this (PR or issue link) and what any fix must not break.
- Requirements: a numbered list, marked stated or inferred.
- Acceptance criteria: observable checks that prove a fix (used later by `verify`).
- Current architecture of the affected path: an ASCII diagram, at most about 60 columns wide. Boxes for components and tables, arrows labelled with the protocol or payload.
- Open questions. If one blocks the design, ask it and wait.
