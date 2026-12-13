# Web

## Pick the driver
- Default: `playwright-cli`. It runs headless, is scriptable, records video, and gives console and network output. Use it the way the repo's own `playwright-cli` skill says if there is one. If it is not on PATH, try `npx --no-install playwright-cli --version`. If neither works, ask before installing (`npm install -g @playwright/cli@latest`), or fall back to Claude in Chrome.
- Claude in Chrome: when the flow needs the user's real logged-in browser, an extension, or an SSO you cannot script, or when `playwright-cli` is unavailable. It cannot record video and `gif_creator` is not an accepted recording: drive and assert with it, and if no page video can be made, mark the recording UNVERIFIED with the reason and tell the user. Say that you used it.
- If the repo has a Playwright or Cypress suite covering the feature, run that spec too. It is repeatable evidence.

## Recorded flow
Work out the locators first with a dry run (`open`, `snapshot`, the actions). Then record the whole scenario in one pass so the video runs from start to end.

```bash
playwright-cli open <base-url>
playwright-cli video-start "$OUT/web-after.webm"
playwright-cli video-chapter "<criterion 1>" --description="<what should happen>" --duration=1500
playwright-cli snapshot                 # element refs
playwright-cli fill <ref> "<value>"
playwright-cli click <ref>
playwright-cli snapshot                 # assert the expected text or element is now present
playwright-cli screenshot --filename="$OUT/web-<criterion>.png"
# ... one chapter per acceptance criterion, then the edge states ...
playwright-cli video-stop
playwright-cli console > "$OUT/console.txt"   # fail on errors caused by this flow
playwright-cli network > "$OUT/network.txt"   # fail on 4xx/5xx the flow should not produce
playwright-cli close
```

For a smoother recording, write the scenario as a script and run it with `playwright-cli run-code --filename <script>.js`, using `page.screencast` chapters and typed input with a delay (see the repo's `playwright-cli` video-recording reference). Name the base recording `web-before.webm`.

## What to cover
- The happy path of each changed feature, asserting on the snapshot, not only the screenshot.
- Edge states the change can break: empty, error (bad input, or stop a backend it calls), loading (slow network), long content, unauthorized (logged out, or a second user).
- Pages that share the changed state: reload, navigate to them, check that they still render correctly.
- Narrow viewport if the UI is responsive: `playwright-cli resize 390 844`, then screenshot again.
