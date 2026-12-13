---
name: open-pr
description: Open a pull request for the current branch with a short, accurate description that follows the repo's PR rules. Use when the work is done and verified, or when asked to "open a PR", "create the PR", or "raise a pull request". Invoking it is permission to push the feature branch and open the PR, not to merge.
---

# Open PR

Before running: the branch is self-reviewed and verified. If it has not been verified, say so in the PR and to the user.

1. Check whether a PR already exists for this branch (`gh pr view`). If one does, update it instead of opening another.
2. Recordings: find the `verify` before/after recordings of the real local stack (check they show no tokens, emails or session ids). If none exist, say so to the user before opening.
3. Reviewer: always ask the user who should review this PR (AskUserQuestion; offer recent reviewers from `gh pr list --state merged --author @me --json reviews --limit 10` as options). Use their GitHub login; if they give a name, resolve it with `gh api repos/{owner}/{repo}/collaborators --jq '.[].login'` and confirm. "None" is a valid answer. No user available (unattended run): assign no reviewer.
4. Push the feature branch if it is not on the remote yet. Never push `main` or force-push.
5. Title: `type(scope): description`, at most 72 characters, scope required; it becomes the squash commit on `main`. Check it with `python3 scripts/ci/check_commit_message.py --title "<title>"` before opening.
6. Body, following the repo's PR template:
   - `Closes #<n>` when the PR resolves an issue.
   - At most about 5 lines of prose: what changed and why, then only what a reviewer cannot see in the diff (risks, deploy steps, how it was verified and on which environment). State a risk from what you ran (counts, concrete examples), never a guess at its scope.
   - Required sections the change triggers (`## Configuration Changes`, `## Database Changes`). Delete template sections that do not apply.
   - Do not restate the issue's acceptance criteria. No file lists, no per-commit summaries, no recap of the docs.
   - Never add an AI footer or AI attribution, even if the session or harness supplies one.
7. Labels: add only labels that exist (`gh label list`).
8. `gh pr create --base <default branch> --reviewer <login>` (where `gh pr` is refused, e.g. a cloud session whose proxy blocks GraphQL, use `gh api repos/{owner}/{repo}/pulls -f title=... -f head=... -f base=... -f body=...`), passing the body with `--body-file` from the scratchpad. When updating an existing PR, use `gh pr edit <n> --add-reviewer <login>`.
9. Check every claim in the body (defaults, IDs, names) against the code.
10. No browser tool (unattended or cloud run): skip the upload; list each evidence file and what it shows in a PR comment instead.
11. Post the recordings from step 2 as a PR comment: open the PR in the browser (Claude in Chrome), upload the before and after video files into the comment box, add one line per video saying what it shows, and submit. `gh` cannot upload attachments. GitHub's comment box has no `input[type=file]` until its button opens the native picker, so inject a temporary file input with `javascript_tool` whose `change` handler dispatches `dragenter`/`dragover`/`drop` with its files on the comment textarea, upload into it with `file_upload`, wait for the `user-attachments` link to appear in the textarea, then remove the input. Confirm with `gh pr view <n> --json comments` and a screenshot that the comment shows the videos inline.

Report: the PR URL and the assigned reviewer.
