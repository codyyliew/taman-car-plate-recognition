# Owner preferences

- Tests: never write a test that only asserts a string is present in prompt text, a tool description, a reply directive or other model-facing wording (`assert "..." in PROMPT`, `in result.content`). They add no value. Test behaviour instead (what the code outputs, emits, saves or refuses); prove a prompt change with before/after model runs in the PR, not a pin test.
- Ticket work: before starting an issue, check for an existing PR (issue cross-refs, `gh pr list --search <N>`, branch names). If one exists, link it to the issue instead of redoing the work: add `Closes #N` to the PR body so it shows under Development; for an already-merged PR, comment the PR link on the issue.
- Keep every response concise: short answers, no long reports. Applies to chat replies and write-ups. For decisions, give only what's needed to choose: the options, the recommendation, one line of why. No evidence dumps or caveat lists. Max ~5 short lines; one idea per line, no nested sections.
- UI animation: apply by default to any new or changed UI, without being asked:
  - Easing by role: enter ease-out (250ms), exit ease-in (175ms, plays before the swap, blocks clicks), in-place move or value change ease-in-out (300ms), hover/press ease (120ms). Never linear except spinners.
  - Animate only `transform`, `opacity`, `clip-path`. Bars grow with scale from their axis, size held in a `--s` var so a new value transitions, not remounts. No height/width/top animation.
  - Entrance only on first load or view switch. Refetch and filter changes must not replay it (key rows by id, keep previous data).
  - Stagger 15ms per item, capped at the 20th. Charts draw in once (~400ms).
  - `prefers-reduced-motion`: plain fade, no movement, swaps happen instantly.
  - Fixed height for views the user switches between, so nothing jumps. Skeleton to content is a fade. Move focus into new content and restore it on close.
  - Use CSS tokens/transitions, no animation library without asking.
- Commits: by default split work into small commits, one concern each (e.g. core logic + its tests, wiring/report + its tests, docs), never one commit for a whole change.
- Verify and its recordings: always test on the real local stack (`docker compose up -d --build`, real services) and record that running app in a real browser. Never verify or record with Playwright and mocked APIs.
- Every PR gets the verify recordings (before and after, real local stack) as a PR comment right after it is opened: upload the video files through GitHub's comment box in the browser (Claude in Chrome file upload) so they play inline, one line each saying what it shows. Not committed to the repo, not in the PR body; `gh` cannot upload attachments.
- PR descriptions: max ~5 lines of prose. One-line summary of what and why, then only what a reviewer cannot see in the diff (risks, deploy steps, required sections like `## Configuration Changes`). No restating the issue's acceptance criteria, no file or test lists, no docs recap.
