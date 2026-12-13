---
name: self-review
description: Review your own branch before others see it, and fix what is real. Runs code-review at high effort, checks the diff against the acceptance criteria, the repo's PR rules and the CI gates, then fixes each real gap in its own commit, for at most 3 rounds. Use before pushing or opening a PR, or when asked to "self-review", "review my branch", or "check before I push".
---

# Self-review

Input: a branch with commits. Diff = `origin/main...HEAD`. Acceptance criteria come from `investigate` or the issue if they exist.

## Each round
1. Invoke the `code-review` skill at `high` on the branch diff.
2. First round only: run `blast-radius`, `cross-review`, `edge-cases` and `security-check` on the diff (they can run alongside `code-review`). Their BROKEN and act findings, every confirmed `edge-cases` bug and every proven `security-check` finding are gaps; take consider findings and `edge-cases` questions to the user in the final report.
3. Check the diff against:
   - The acceptance criteria: is each one met?
   - Repo PR rules: required docs, PR template sections (`## Configuration Changes`, `## Database Changes`), labels.
   - Patterns human reviewers rejected before: `dict[str, Any]` for known shapes, raw SQL, comparing env strings, hand-rolled config loading, a surface with no consumer, an identifier left stale after a rename, PR text that disagrees with the code, tests that only check prompt wording, a check on user input that reads the raw message (with text the client added) instead of the user's own words.
   - Gates vs. siblings: if the diff adds or changes a detector, gate, screen, parser or lookback, in either direction (accepts more or drops more), find sibling code that handles the same input. Confirm its safeguards are carried over (topic or relevance checks) along with its exemptions (subjects or categories it skips, such as language subjects or non-content chapters, matched on every school variant's name). A missing one is a gap.
   - The full test suite of each touched service, compared with a clean `origin/main` run as `implement-commits` step 2 says. A failure only the branch has is a gap.
   - The repo's CI gate scripts (see the repo's CLAUDE.md; here `.githooks/pre-push` and the `.github/workflows/` jobs for each touched service). Run them, don't just read them.
4. Fix each real gap in its own commit (`fix(review): ...`), following `implement-commits`. For a finding you judge wrong, write down why.

Stop when a round is clean, or after 3 rounds. If gaps remain after 3, list them.

## Report
Per round: findings, fixed or dismissed (with the reason), and the commit that fixed each one.
