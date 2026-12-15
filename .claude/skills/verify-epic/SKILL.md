---
name: verify-epic
description: Gate an epic once all its tickets are closed - run a round of independent checks over the whole epic (acceptance, logic, regression, integration and e2e, UI/UX, performance, security, architecture), prove each finding, file every proven one as a ticket under the epic, and pass the epic only when a round finds nothing. Two modes - `cloud` (run by `agent-work`, no browser) and `local` (the owner's sign-off on the real stack in a browser, which closes the epic). Use from `agent-work` step 1c, or when asked to "verify epic #N", "sign off epic", or "is this epic done".
---

# Verify epic

Input: an epic issue number and a mode. `cloud` when `agent-work` runs it; `local` when the user runs it. With no number, use the oldest open `epic` issue whose sub-issues are all closed.

The phase gate depends on it: `agent-work` starts no ticket in a later phase while any epic in an earlier phase is open, and only a `local` pass closes an epic. Invoking this skill is permission to comment on and label the epic, and to create finding tickets under it; `local` mode may also close it. It never edits tracked files: fixes go through tickets.

## 1. Load
- The epic body (`## Goal`, `## Users and success`, `## Non-goals`, `## Architecture`), its comments, and its sub-issues (`gh api repos/{o}/{r}/issues/<epic>/sub_issues --paginate`). Stop if any sub-issue is open: the epic is not done.
- For each sub-issue, its acceptance criteria and the PR that closed it (`gh api repos/{o}/{r}/issues/<n>/timeline --paginate`, `closed` event's `commit_id` or the cross-referenced merged PR). The epic's change set is the union of those squash commits; list its files and the services they touch.
- Round number: 1 + the count of earlier `verify-epic: round` comments on the epic. If 3 earlier rounds filed findings, add `agent-blocked` to the epic, comment `verify-epic: held for review:` with what keeps failing, end with `@codyy6`, and stop.
- Work on a fresh checkout of `origin/main`: the gate judges what is merged, not a branch.

## 2. Perspectives
Run them in parallel from the main session (forks cannot start the agents some of them need). Each is a subagent on `sonnet` or `haiku`, alternating, whose brief opens with `Read .claude/agent-worker.md before anything else.`, then the epic number, the change set's files, every acceptance criterion, its perspective below, and the bar: findings only, each proven by a run (command, actual output, the output the intent requires, `path:line`, severity); what it could not run goes under `unrun`, never as a finding. Give each the material, never a conclusion to confirm.

| Perspective | `cloud` | `local` adds |
|---|---|---|
| Acceptance | Every criterion of every sub-issue and the epic's `## Users and success` maps to a test that exists on `main` and passes. A criterion with no test, or a test that does not assert it, is a finding. | Each criterion shown working in the running app. |
| Logic | `edge-cases` on the epic's entry points, run as one system, not ticket by ticket: state that one ticket writes and another reads. | |
| Regression | The full Checks from `agent-work` for every service, not only the touched ones; `blast-radius` on the change set; plus the gate rules in the root `CLAUDE.md` (offline decision path, RFID never delayed, low-confidence or ambiguous never opens). | The `smoke: yes` features of `.claude/verify/features.md`. |
| Integration and e2e | Each cross-service hop the epic touches, against Postgres as in CI: start `api` with `uv run`, drive it with `curl` or `httpx` the way its real caller does (plate-recognition, admin-web), assert stored state. | `verify` on the full stack (`docker compose up -d --build`): every user flow of the epic, recorded in the browser, with empty, error, loading, long-content and unauthorized states. |
| UI/UX | For each touched `frontend/<app>`: `pnpm lint`, `pnpm test`, `pnpm build`; every screen handles empty, error, loading, long content and unauthorized; labels, focus order and keyboard use; the motion rules in `.claude/rules/preferences.md`; consistency with sibling screens and `frontend-design`. | Each screen in the browser at desktop and phone width, keyboard only, and with `prefers-reduced-motion`. |
| Performance | `perf-check` on the epic's hot paths with the target load from `## Architecture`: query plans and timings on a seeded throwaway database. | `perf-check` load on the running stack. |
| Security | `security-check` in `full` mode, scoped to the change set's routes, roles and data. | |
| Architecture | `architecture-review` in `drift` mode, if the epic has `## Architecture`. | |

`local` mode runs the `local adds` column plus Acceptance and Regression again, since `main` may have moved since the `cloud` pass.

## 3. Triage
Rerun each finding's command yourself; a reviewer's confidence is not evidence. Sort as `cross-review` does: act (reran, fails, breaks the epic's intent), consider (trade-off or unrun risk you could not settle), noted (real but outside the epic, or older than it), dismissed (with the reason). Merge findings with the same cause.

## 4. File each act finding
One ticket per cause, in the `new-issue` body format (`## Reproduction` with the proving command and its output, `## Acceptance criteria` naming the test that will prove the fix, `## Scope`, `## Approved changes`, `## Context` with `Part of #<epic>` and the round):
1. Create it with the epic's milestone and label `bug`: `gh api repos/{o}/{r}/issues -f title="<Area>: <outcome>" -f body=... -F milestone=<n> -f "labels[]=bug"`.
2. Link it under the epic: `gh api repos/{o}/{r}/issues/<epic>/sub_issues -F sub_issue_id=<the new issue's id, not its number>`. The epic now has an open sub-issue, so the gate runs again once it closes.
3. Add `agent-ready` only if it meets the readiness bar in `new-issue` step 5. A fix that needs a dependency, migration or API change is never agent-ready here: say so in the round comment and end it with `@codyy6`.
Noted findings outside the epic are filed the same way, without a parent or milestone, and do not hold the epic.

## 5. Decide
Comment `verify-epic: round <k> (<mode>):` on the epic with one line per perspective (pass, findings, or unrun and why), the tickets filed, and the consider findings.
- Any act finding: the epic stays open. In `local` mode also remove `epic-needs-browser`, so the next `cloud` round runs after the fixes.
- `cloud`, no act finding: add `epic-needs-browser` and end the comment with `@codyy6`: the epic waits for the owner's `local` run.
- `local`, no act finding: show the user the consider findings and the evidence page from `verify`, and ask whether to sign off. On yes, remove `epic-needs-browser` and close the epic (`gh issue close <epic> --reason completed`). When it is the last open epic of its milestone, say that the next phase is unlocked.

## Report
Verdict (`passed`, `waiting for local sign-off`, `findings filed`, or `held`), the epic URL, the tickets filed, and what could not run.
