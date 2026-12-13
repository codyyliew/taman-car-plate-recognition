---
name: new-issue
description: Write GitHub issues for this repo by interviewing the user, so each one can be taken to a PR by `resolve-issue` or, unattended, by `agent-work`. Checks for duplicates, splits an epic into one-PR sub-issues with their order, and adds `agent-ready` to every issue that meets the agent's bar. Use when asked to "create an issue", "file a bug", "write up this feature", "break down epic #N", or "plan sub-issues".
---

# New issue

Input: a problem, a feature, or an epic number. If there is none, ask for it. Interactive only: it asks the user questions, so `agent-work` never runs it.

Invoking this skill is permission to create issues, sub-issue links, blocked-by links and labels in this repo. It changes no tracked file and writes no code.

## 1. Existing work and duplicates
- Search issues and PRs, open and closed: `gh issue list --state all --search "<keywords>"`, `gh pr list --state all --search "<keywords>"`.
- Grep the code for the behaviour; it may already exist.
- If an issue already covers it, stop and link it. If it partly covers it, propose extending that issue instead of a new one.

## 2. Context
Read the root `CLAUDE.md` and the `CLAUDE.md` of each component involved. Trace the current path enough to name the routes, tables, files and tests it touches (`path:line`). Read any ADR in `docs/adr/` on the area.

## 3. Interview
Ask with AskUserQuestion, at most 4 questions per round, only what the code cannot answer:
- The outcome: who notices what when it works. For a bug, the exact actual vs expected behaviour.
- The approach, when more than one is viable: offer 2-3 real options with one line of trade-off each and a recommendation. The pick goes in the issue, so the agent does not redesign it.
- Edge states the criteria must cover (empty, error, unauthorized, long input, duplicates) and what is out of scope.
- Approvals: any dependency, migration or public API or wire change the approach needs. Name each one; what the user approves here is the only approval `agent-work` gets.
Keep asking until no open question would block a design.

Epic (input is an epic, or the work needs more than one PR): if no epic issue exists, create it with the goal. If its body has no `## Slices` section, run `shape-epic` on it first and skip the rest of this step. Then create one sub-issue per slice, using the epic's sections for each body and asking only what a slice still leaves open.

## 4. Body
Title: `<Area>: <outcome>`, matching existing issues (`Admin web: import plates from CSV`). Body, in this order:
- `## Goal`: what and why, in user terms. For a bug, `## Reproduction` instead: the command or steps, actual vs expected.
- `## Approach`: the option the user picked and why. Direction only; no step lists or code.
- `## Acceptance criteria`: checkboxes. Each is observable and names the automated test that proves it (pytest, vitest or Playwright in the component's suite).
- `## Scope`: the components touched (`backend/<service>`, `frontend/<app>`) and what is out of scope.
- `## Approved changes`: each approved dependency (name, why), migration (table, operation; done through `db-change`) and API or wire change; or `None`.
- `## Context`: `path:line` references, related issues, ADRs, `Part of #<epic>`.

## 5. Readiness for agent-work
`agent-work` runs in the cloud with no local stack, no browser recording, no SMTP and no secrets, and branches every issue from `main`. An issue gets `agent-ready` only if all of these hold:
- Every criterion is provable by the Checks in `.claude/skills/agent-work/SKILL.md`, not by a manual or browser-only check.
- It is one concern and one PR, not an epic.
- It needs no edit to `.github/workflows/`, `.claude/`, any `CLAUDE.md`, CI config, `.env` or secrets.
- Every dependency, migration or API change it needs is in `## Approved changes`.
- No open question remains.
An issue that fails gets no label; tell the user which check failed so they can fix it or run it through `resolve-issue`.

## 6. Create
1. Write each body to the scratchpad and create with `gh issue create --title ... --body-file ... --label <bug|enhancement|documentation> [--label agent-ready]`. Use only labels that exist (`gh label list`).
2. Sub-issues: add `--parent <epic>`, and `--blocked-by <n>` for each blocker, in dependency order so blockers exist first. `agent-work` skips an issue while a blocker is open, so a blocked sub-issue can carry `agent-ready` from the start.
3. Check each one with `gh issue view <n>`: title, labels, parent and blockers as intended.
4. Never add AI attribution to an issue.

Report: each issue URL, whether it is agent-ready and if not why, and for an epic the order the sub-issues will be picked up.
