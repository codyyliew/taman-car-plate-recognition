# Feature map

No features yet. Build entries per `.claude/skills/verify/references/feature-map.md` as the Phase 1 tickets land; start with the smoke flows below.

## Setup
- Stack: root `docker-compose.yml` (see `README.md` once `#2` lands).
- Camera for local runs: a webcam, a phone IP-camera stream, or a recorded clip; never real snapshots from the taman in the repo.

## Planned smoke flows
- Register a plate in admin-web, show it at the simulated resident gate, gate opens.
- Unregistered plate at the resident gate and at the visitor gate shows the matching alert on the guard screen.
- Guard adds a note to an alert; it shows in the admin event log.
