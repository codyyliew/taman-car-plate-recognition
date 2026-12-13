# admin-web

Next.js app for committee members (households, plates, gates, event log) and the guard screen (live alerts, notes).

## Flow

    committee browser ── pages ──> admin-web (Next.js :3000) ── fetch, cookies ──> api (NEXT_PUBLIC_API_URL)
    guard tablet ── /guard ──> admin-web ── SSE alerts ──> api

- Owns no data; every read and write goes through the api.

## Rules

- Roles are enforced by the api; hiding a page is not access control.
- `NEXT_PUBLIC_API_URL` is baked in at build time (Docker build arg); change it means rebuild.
- UI motion follows `.claude/rules/preferences.md` (tokens in `src/app/globals.css`).
