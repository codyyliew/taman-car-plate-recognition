# Feature map

`<repo>/.claude/verify/features.md` is a short index telling an agent, for each user-facing feature: how a user reaches it, how the agent drives it on each surface, and what visible state proves it worked. It is a lookup table, not documentation. Keep each entry under about 10 lines.

## Entry format

```markdown
## Send chat message
- surfaces: web, ios, android
- code: web/src/features/chat/, ios/App/Features/Chat/, api/routes/chat.py
- web: /chat → type in composer [data-testid=composer] → Enter
- ios: ChatView; UI test ComposerSendUITests
- android: ChatScreen; tag "composer"
- proof: assistant bubble appears within 30s; no console/network errors; POST /api/chat → 200
- edge: empty input disabled; long message wraps; offline shows retry banner
- tests: clients/qa/tests/ui/test_chat.py
- smoke: yes
```

- `code` holds path prefixes used to match a diff to features. Keep them accurate; they drive scoping.
- `proof` must be observable (text, element, status code, log line, DB row), never "works correctly".
- `smoke: yes` only for the handful of flows that must never break (sign in, core action, payment). Usually 3 to 8 per repo.
- Put a `## Setup` section at the top: how to start the stack, test accounts or how to seed one (point to the env var names, never write credentials), base URLs, simulator and emulator names, build variants.

## Building it for a repo that has none

1. Read the CLAUDE.md files for the run commands and surfaces.
2. List entry points: web routes (router config, `app/` or `pages/` dirs), mobile screens (navigation graph, top-level Views/Screens), API routers, CLI commands.
3. Mine existing UI and e2e tests. They already encode how to drive a feature and what they assert, so reuse their selectors and test IDs.
4. Group the entry points into user-facing features, then write the entries. Start with the smoke flows and the features the current diff touches. The map can grow over later runs.
5. Report it as a new file for the user to review and commit.
