---
name: add-service
description: Add a new backend (FastAPI) or frontend (Next.js) service to this monorepo with every wiring point the stack needs - its own database and role, env vars, compose services, dev overlay, pre-push and a path-filtered CI workflow - copied from the closest sibling. Use when asked to "add a service", "new backend", "new app", "new API", or to split a service out.
---

# Add a service

Input: the service name, backend or frontend, what it owns, and who calls it. If where it sits in the architecture is unclear (owns data vs. calls another API, runs in the cloud vs. on the gate computer), run `design-options` at the `direction` level first.

Invoking this skill is permission to branch and commit per `implement-commits`, not to push. A new dependency and the new CI workflow need the user's approval (root `CLAUDE.md`): ask once, listing both, before writing them.

## 1. Pick the sibling
Copy the closest existing service and change only what differs. Read its `CLAUDE.md`, `Dockerfile`, `pyproject.toml` or `package.json`, and workflow first.
- Backend that owns data behind an HTTP API: `backend/api`.
- Long-running worker on the gate computer (camera, model, local state): `backend/plate-recognition`.
- Frontend: `frontend/admin-web`.
- No sibling exists yet: follow the root `CLAUDE.md` rules and say in the report that there was none.

## 2. Wiring checklist
Every row is required unless marked. Grep for the sibling's name across the repo afterwards; each hit is a place the new service probably needs too.

| Where | What |
|---|---|
| `backend/<name>/` or `frontend/<name>/` | Code, `Dockerfile` (buildable for linux/arm64), its own `CLAUDE.md` in the sibling's shape, tests. |
| `infra/postgres/init.sh` | Backend with data: `create_service_database <db> "$<DB>_DB_PASSWORD"`. One database and role per service; it never reads another's. |
| `.env.example` | `<DB>_DB_PASSWORD=change-me` and every new variable. |
| `docker-compose.yml` | An `x-<name>-env` anchor, the password on the `postgres` service, a `<name>-migrate` service (`python -m backend.migrate`) and the API depending on it with `service_completed_successfully`, no published port. |
| `docker-compose.dev.yml` | Bind mount and hot reload, as the sibling does. |
| `config.py` | Each new variable, via pydantic-settings, as the sibling does. |
| `.githooks/pre-push` | Nothing to add: it runs every `backend/*` with a `pyproject.toml` and every `frontend/*` with a `package.json`. Confirm it picks the service up. |
| `.github/workflows/<backend\|frontend>-<name>.yml` | Copy the sibling's workflow; `paths:` on the service folder and the workflow file itself. Needs approval. |
| Callers | CORS allowed origin, the caller's API URL variable, the architecture diagram in the root `CLAUDE.md`. |

## 3. Bring it up
`init.sh` runs only when the Postgres volume is created. On an existing volume, create the role and database by hand (the same three statements as `create_service_database`, run with `docker compose exec postgres psql -U postgres`) or ask before recreating the volume: recreating it deletes every service's data.

Then `docker compose up -d --build` and confirm: the migrate service exits 0, the API passes its healthcheck, and one real request through a caller works. Run `verify` for the end-to-end flow.

## 4. Report
List each checklist row as done, skipped (with reason), or needs approval. Name the manual database step if the user's volume already existed.
