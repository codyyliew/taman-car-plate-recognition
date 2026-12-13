# taman-car-plate-recognition

Plate recognition for a housing area's gates. How it works: `CLAUDE.md`. Roadmap: GitHub issues (one `epic` issue per epic, milestones per phase).

| Service | Path | Local URL |
|---|---|---|
| API (FastAPI) | `backend/api` | http://localhost:8000 (`/healthz`, `/docs`) |
| Admin web (Next.js) | `frontend/admin-web` | http://localhost:3000 |
| Plate recognition | `backend/plate-recognition` | runs on the host, not in compose |
| Postgres 17 | compose `postgres` | internal only |
| Object storage (snapshots, SeaweedFS S3) | compose `object-storage` | http://127.0.0.1:8333 (S3 API, no credentials locally until #22) |

## Run

Needs Docker, [uv](https://docs.astral.sh/uv/) and pnpm (`corepack enable`).

    cp .env.example .env              # set the passwords
    git config core.hooksPath .githooks
    docker compose up -d --build
    curl http://localhost:8000/healthz

Plate recognition, on the host so it can reach the camera:

    cd backend/plate-recognition
    API_URL=http://localhost:8000 DEVICE_KEY=<key> uv run python -m backend.main

`PLATE_DETECTOR_MODEL` and `PLATE_OCR_MODEL` pick the plate models. They download (about 11 MB) to `~/.cache/open-image-models` and `~/.cache/fast-plate-ocr` on first use, so run once online before a gate computer goes offline.
`GATES` (JSON list of gates: id, name, type `resident|visitor|exit`, camera, actuator) must be set too; `.env.example` has a three-gate example.

## Checks

Per service, as CI and `.claude/skills/agent-work/SKILL.md` run them:

    cd backend/<service> && uv sync --frozen && uv run ruff check . && uv run ruff format --check . && uv run pytest
    cd frontend/admin-web && pnpm install --frozen-lockfile && pnpm lint && pnpm test && pnpm build
    python3 scripts/ci/check_python_comments.py && python3 scripts/ci/check_context_files.py
