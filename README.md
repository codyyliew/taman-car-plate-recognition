# taman-car-plate-recognition

Plate recognition for a housing area's gates. How it works: `CLAUDE.md`. Roadmap: GitHub issues (one `epic` issue per epic, milestones per phase).

| Service | Path | Local URL |
|---|---|---|
| API (FastAPI) | `backend/api` | http://localhost:8000 (`/healthz`, `/docs`) |
| Admin web (Next.js) | `frontend/admin-web` | http://localhost:3000 |
| Plate recognition | `backend/plate-recognition` | runs on the host, not in compose |
| Postgres 17 | compose `postgres` | internal only |
| Object storage (snapshots, SeaweedFS S3) | compose `object-storage` | http://127.0.0.1:8333 (S3 API, credentials `OBJECT_STORAGE_ACCESS_KEY` / `OBJECT_STORAGE_SECRET_KEY` from `.env`) |

## Run

Needs Docker, [uv](https://docs.astral.sh/uv/), pnpm (`corepack enable`) and `make`.

    make                # creates .env with generated passwords, builds, starts, waits for the api
    make recognition    # plate recognition on the host (it needs the camera), using GATES from .env
    make down
    make logs
    make ps
    make hooks          # once per clone: commit-msg and pre-push hooks

`make` keeps an existing `.env`: in an older checkout, copy the `OBJECT_STORAGE_*` lines from `.env.example` into `.env` with your own secret (or delete `.env` and rerun `make env`), or `make up` fails.

`PLATE_DETECTOR_MODEL` and `PLATE_OCR_MODEL` pick the plate models. They download (about 11 MB) to `~/.cache/open-image-models` and `~/.cache/fast-plate-ocr` on first use, so run once online before a gate computer goes offline.
`GATES` in `.env` is a JSON list of gates (id, name, type `resident|visitor|exit`, camera, actuator, optional `pulse_ms` for how long the gate opens, default 1000); `.env.example` has a three-gate example. Database passwords are only read when the Postgres volume is first created: changing `API_DB_PASSWORD` later needs the volume recreated.

The first committee account comes from a one-off command (it prompts for the password); every other account is invited from the API (`POST /users` returns a one-time link that expires after 72 hours):

    docker compose exec -it api python -m backend.create_committee chair@example.com "Chair Name"

## Checks

Per service, as CI and `.claude/skills/agent-work/SKILL.md` run them:

    cd backend/<service> && uv sync --frozen && uv run ruff check . && uv run ruff format --check . && uv run pytest
    cd frontend/admin-web && pnpm install --frozen-lockfile && pnpm lint && pnpm test && pnpm build
    python3 scripts/ci/check_python_comments.py && python3 scripts/ci/check_context_files.py
