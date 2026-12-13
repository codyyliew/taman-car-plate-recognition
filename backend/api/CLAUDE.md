# api

Cloud FastAPI backend for committee admins, the guard screen and each gate's plate-recognition service. Owns the only Postgres database.

## Flow

    admin-web (committee, guard) ── CORS + cookies ──> api (FastAPI :8000) ─> Postgres `api`
    plate-recognition ── device key ──> api: pull registered plates (ETag), push events + snapshots
    api ── snapshots ──> object storage (S3 API: SeaweedFS locally, any S3-compatible store in the cloud)
    api ── SSE alerts ──> guard screen

- Owns households, vehicles, gates, gate devices, events, notes, users and the audit log.
- Plates are stored normalised; the same normalisation as plate-recognition, so a match means the same thing in both.

## Rules

- CORS allows credentials for `ADMIN_WEB_ORIGIN` only.
- Snapshots are served only through short-lived signed URLs, never publicly.
- Schema changes go through the `db-change` skill.
