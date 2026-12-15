# taman-car-plate-recognition

Plate recognition for a housing area's gates: a registered plate opens the resident gate, anything else alerts the guard. Monorepo: `backend/*` (Python: `api` on FastAPI, `plate-recognition` on the gate computer) and `frontend/*` (Next.js `admin-web`, which also serves the guard screen). Commands and run steps are in `README.md`. Each service has its own `CLAUDE.md`; the nearest one wins. `AGENTS.md` links here, so every coding agent reads the same file; agents other than Claude Code also read `.claude/rules/*.md` and find skills in `.claude/skills/` (also at `.agents/skills/`).

## Architecture

    camera (webcam | RTSP | file) ─> plate-recognition: detect + OCR ─> vote per pass ─> decide by gate type ─> actuator (simulated | relay)
    plate-recognition ── pulls registered plates (ETag) ─> api ─> Postgres
    plate-recognition ── event outbox: decisions + snapshots ─> api ─> object storage
    admin-web (committee) ── cookies ─> api           guard screen ── SSE alerts ─> api

- Gates are data: each has a type (`resident`, `visitor`, `exit`) and the type selects its rule. Resident gate opens for a registered plate and alerts otherwise; visitor gate alerts on an unregistered visitor; exit gate only logs.
- The decision path never calls the network: it reads plate-recognition's local copy of the registered list, so gates keep working offline. Events queue locally and upload when online.
- RFID stays wired in parallel at the resident gate. Nothing here may block or delay RFID.
- A low-confidence read or an ambiguous look-alike match never opens a gate.
- The roadmap is GitHub issues: one `epic` issue per epic, its tickets as sub-issues, one milestone per phase. An epic closes only when `verify-epic` passes it, and no ticket in a later phase starts while an earlier phase has an open epic.

## Rules

- Config is env vars only. `.env` is gitignored; `.env.example` is the template. A new variable goes in `.env.example`, `docker-compose.yml` and the service's `config.py`.
- CI is one workflow per service with `paths:` filters, named `backend-<service>.yml` or `frontend-<app>.yml`. Keep every Dockerfile buildable for linux/arm64 (gate computers may be ARM).
- Snapshots show vehicles and people: never commit real ones, never make them public, keep them only as long as the configured retention.
- Dependency changes, CI changes and migrations need approval first.
- Never commit or push on `main`. For any change, create a branch, commit there, push it, and open a PR with `gh pr create`.
- Every commit message and PR title is `type(scope): description` (type: feat, fix, chore, ci, docs, refactor, test, perf, build, style, revert; scope: where the change happens, e.g. `api`, `plate-recognition`, `admin-web`, `repo`), at most 72 characters. PRs merge only by squash, and the squash commit takes the PR title. Enforced by `scripts/ci/check_commit_message.py` (`.githooks/commit-msg`, `.github/workflows/pr-title.yml`).

## Code

- No comments, ever: no `#`, `//` or `/* */` comments, no docstrings or JSDoc, no commented-out code. Say it with names, types and small functions. Allowed: tool directives (`# noqa`, `# type: ignore`, `# open-payload: ok`, `// eslint-disable-next-line`, `// @ts-expect-error`) and generated Alembic files in `migrations/`. Enforced by `scripts/ci/check_python_comments.py` and the ESLint rule `local/no-comments`.
- Limits: a function is at most 40 lines, a file at most 300, at most 5 parameters or props, nesting at most 3 levels. Over a limit, extract a named function or component.
- Names say what the thing is or does, in full words; no vague names (`data`, `info`, `tmp`, `handle`). Functions are verb phrases, booleans read as questions.
- Raise on failure; never return `None` or error dicts for an error. Type every signature. Known-shape data is a pydantic model, dataclass or TypeScript type, never `dict[str, Any]` or `any`.

## Docs

- `docs/adr/` holds decisions only, one ADR per decision: context, the decision, the options rejected and why. Plans, goals and the roadmap are GitHub issues.
- A `README.md` says how to run and operate its service: commands, ports, local URLs. How the system works goes in `CLAUDE.md`, not here.
- A `CLAUDE.md` gives the big picture of its folder: a flow diagram (a code block with arrows), what it owns, and the rules the code cannot show. No file-by-file layout or function details: read the code for those. At most 60 lines. Enforced by `scripts/ci/check_context_files.py`.
