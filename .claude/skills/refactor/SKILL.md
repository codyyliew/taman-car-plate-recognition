---
name: refactor
description: Change structure without changing behaviour - pin current behaviour with tests first, delete before adding, migrate every caller and remove the old API in the same change, and prove behaviour is unchanged. Use when asked to "refactor", "clean up", "split this file", "extract", "rename", "move", "consolidate", or to carve a file off the maintainability backlog.
---

# Refactor

Input: what to restructure and the shape it should end in. If the target shape has more than one viable form, run `design-options` at the `solution` level first.

Invoking this skill is permission to branch and commit per `implement-commits`, not to push. A refactor changes no observable behaviour. A behaviour change found on the way goes in its own commit with its own test, or is reported and left alone.

## 1. Pin the behaviour
- List the public surface the refactor touches (functions, routes, events, stored shapes) and every caller (`blast-radius` step 1-2).
- Run the covering tests and record the baseline. Where a touched behaviour has no test, add a characterization test that passes on the current code, in its own first commit.

## 2. Subtract first
Delete dead code, one-caller wrappers, unused flags and stale references on the path before restructuring. Each deletion: search its callers first; commit it alone.

## 3. Move in verifiable steps
- One mechanical step per commit (extract, move, rename), each passing lint, typecheck and the baseline tests.
- Prefer a tool over hand edits for bulk changes (`ruff`, an IDE rename, a codemod script in the scratchpad), and say which.
- New API replacing an old one: migrate every caller and delete the old one in the same change. No compatibility shim unless an external consumer (another service, a mobile client, stored data) needs it; then name that consumer.
- After any rename or move, grep the old name across code, tests, docs, CLAUDE.md files and patch targets (`mock.patch("old.path")`) and fix every hit.

## 4. Prove nothing changed
- The baseline tests pass unchanged (tests edited only for import paths).
- Run `blast-radius` on the final diff.
- File sizes: before and after `wc -l` for anything on the maintainability backlog, and update its row.

## Report
Commits, the before/after test runs, blast-radius result, any behaviour change found (committed separately or left as a note), and old names checked.
