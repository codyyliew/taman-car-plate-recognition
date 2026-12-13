---
name: verify
description: Prove a change works by running the repo's full stack locally and driving the real app (web in a browser, iOS on a simulator, Android on an emulator, APIs over HTTP, CLIs). Screen-records the flow from start to end, shows before vs after, and builds a local evidence page (recording, screenshots, test output, logs) that it opens for the user to cross-check. Use after implementing a change, before saying it is done or opening a PR, or when asked to "verify", "prove it's fixed", "check it works", or "test it in the app/browser/simulator/emulator".
---

# Verify

Proof comes from the running system, not from reading code. A check passes only when you ran it and saw the expected observable state. A screenshot or recording is evidence for the user to look at, not a pass by itself. Every check also needs an assertion: an element is present, text matches, a status code, no console or network errors, a log line, a DB row.

Evidence goes to `OUT=<scratchpad>/verify/<repo>-<yyyymmdd-hhmmss>/` (or `${TMPDIR:-/tmp}/verify/...` with no scratchpad), never into the repo.

## 0. Learn the repo
1. Repo root: `git rev-parse --show-toplevel`.
2. Read the root `CLAUDE.md`/`AGENTS.md` and the one nearest each changed file. They own the build, run, seed and test commands. Use them as written; never invent one.
3. List `.claude/skills/`. If the repo has a skill for launching or testing a surface (e.g. `e2e`, `playwright-cli`, `qa-env-setup`), use it for that step.
4. If the repo documents nothing for a surface, infer from manifests (`Makefile`, `docker-compose*.yml`, `package.json`, `project.yml`, `build.gradle*`, `pyproject.toml`) and say that you did.

## 1. Scope the change
- Diff: `git diff --stat $(git merge-base HEAD origin/HEAD 2>/dev/null || echo HEAD~1)` plus uncommitted changes. If the user named a feature or issue instead, scope to that.
- Map changed paths to surfaces (web, api, ios, android, extension, cli, prompt/LLM behaviour) and to features in the feature map ([references/feature-map.md](references/feature-map.md), at `<repo>/.claude/verify/features.md`). If the map is missing or a touched entry is stale, fix it and tell the user. Never commit it yourself.
- Acceptance criteria: from `investigate` or the issue. Otherwise write them now as observable checks.

## 2. Preflight
Check the tools for each surface in scope. If a tool is missing, mark that surface UNVERIFIED with the reason and the install command, and continue with the others. Ask before installing anything.

| Surface | Needs | Recorder |
|---|---|---|
| web | `playwright-cli` (or Claude in Chrome) | `playwright-cli video-start` (WebM page video) |
| api / cli | `curl`, the CLI | terminal transcript (`$OUT/*.log`) |
| ios | `xcodebuild`, `xcrun simctl`, `xcodegen` if `project.yml` | `xcrun simctl io booted recordVideo` |
| android | `$ANDROID_HOME`, `adb`, `emulator`, an AVD | `adb shell screenrecord` |

Recordings are a video of the app's own page or device, so the user can keep using the machine while it records. Never a GIF (`gif_creator`), never screenshots stitched into a GIF or slideshow. The page under test is the real local stack: never route or mock its API calls.

## 3. Run the full stack locally
1. Note what is already running (`docker compose ps`, ports) so you stop only what you start.
2. Start the whole stack with the repo's documented command (see the root `README.md` and `Makefile`; usually `docker compose up -d --build`), so every service is built from this working tree. Starting only the changed service is not enough: the point is the end-to-end chain.
3. Wait until every service is healthy (health endpoints, `docker compose ps` shows healthy). If one fails to start, capture its logs (`docker compose logs --tail=200 <svc>` → `$OUT/<svc>.log`). That is a FAIL or UNVERIFIED with the evidence; do not patch around it.
4. Confirm the running build contains the change: image creation time is after your last edit, or a version/health endpoint shows the commit, or the changed code path logs.
5. Seed what the flow needs (test account, data) the way the repo documents. Never write credentials into evidence.

## 4. Before vs after
The user needs to see that it was broken and now works.
- Bug fix: run the regression test against the base commit and against the change. Base = `git worktree add "$OUT/base" <merge-base>`, copy in only the new test, run it there: it must fail. Run it on the branch: it must pass. Save both outputs (`$OUT/test-before.txt`, `$OUT/test-after.txt`).
- User-visible bug: also record the failing flow on the base, if `investigate` did not already capture one. Run the stack from the base worktree, record, then stop it before running the branch's stack.
- New feature: "before" is the absence of the feature. One screenshot of the base is enough.

## 5. Drive and record each surface
Record one continuous video per surface, from app launch through every acceptance criterion to the final state. Start the recorder before the first action and stop it after the final assertion. Add a chapter or pause at each criterion so the user can follow it. Name recordings `<surface>-before.*` and `<surface>-after.*` so the evidence page shows them side by side.

- Web: [references/web.md](references/web.md)
- iOS: [references/ios.md](references/ios.md)
- Android: [references/android.md](references/android.md)
- API: call the real endpoint through the running stack with realistic input. Assert the status, the body shape and the side effect (DB row, event, log line). Include one failure case (bad input or no auth). Save each request and its response to `$OUT/api-<feature>.log`, with tokens redacted.
- CLI: run the real command; assert the exit code and output; save the transcript.

For every changed feature, cover the happy path plus the edge states the change can break: empty, error, loading, long content, unauthorized, offline (mobile), and other pages that share the state.

Take a screenshot at each acceptance criterion as well. Read each screenshot and describe what it shows. If it contradicts the assertion, the check fails.

## 6. Regression smoke
Run every feature marked `smoke: yes` on each surface in scope, even when the diff does not touch it. Record it in the same video or a separate short one.

## 7. Collect the rest of the evidence
Into `$OUT`:
- The test suites covering the change, with their output (`tests.txt`), compared to the baseline.
- Browser console and network output for each flow (`console.txt`, `network.txt`): no new errors.
- Service logs for the window of the run that prove the changed path ran (`logs.txt`): the structured log lines, with no secrets.
- Lint and typecheck output for the touched services.

Redact tokens, cookies, session ids, emails, system prompts and `reasoning_content` everywhere.

## 8. Show it to the user
1. Write `$OUT/results.md`: the verdict line, then a table `| Surface | Criterion | Check | Result | Evidence file |`, then what failed (exact error), what was UNVERIFIED and why, and the feature-map entries you changed.
2. Build and open the evidence page:
   ```bash
   python3 .claude/skills/verify/scripts/build_report.py "$OUT" && open -a "Google Chrome" "$OUT/index.html"
   ```
   It shows `results.md`, the recordings (before next to after), screenshots, and every text file. Chrome plays WebM; Safari and QuickTime do not.
3. Tell the user the page is open, with its absolute path, and ask them to cross-check the recording against the criteria.

## 9. Clean up
Stop only what this run started: the stack (`make down` only if it was not running before), the base worktree (`git worktree remove "$OUT/base"`), simulators, emulators, browsers. Keep `$OUT`.

## Report
Lead with the verdict: `PASS`, `FAIL`, or `PARTIAL` (some surfaces unverified). Then the evidence page path and the 2-3 lines that matter most (before vs after, anything failed or unverified).

A failure is a finding, not something to fix inside this skill. Report it. Fix it only if the user asked for fix-and-verify, then re-run the same checks and rebuild the page.
