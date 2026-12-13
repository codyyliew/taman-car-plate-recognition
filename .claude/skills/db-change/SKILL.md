---
name: db-change
description: Make a schema or data change in one service's Postgres database safely - get approval, generate the Alembic revision against a throwaway database, prove upgrade, downgrade and upgrade again, keep the running API compatible during the rollout, and confirm it on the real stack. Use when a change edits a `schema.py`, adds or alters a table, column, index or constraint, backfills data, or when asked to "add a column", "migrate", "change the schema", or "backfill".
---

# Database change

Input: the service and the change. Commands for that service live in its `CLAUDE.md` (`backend/<service>/CLAUDE.md`, "Schema change"); follow them, this skill adds the safety steps around them.

Invoking this skill is permission to branch and commit per `implement-commits`, not to push. Migrations need the user's approval (root `CLAUDE.md`): before writing one, state the table, the operation, whether it rewrites or locks the table, and whether existing rows need a backfill. Then wait.

## 1. Throwaway database
Generate and test against a database you can lose. The service's DB tests delete every row in their table, and autogenerate diffs against whatever `DATABASE_URL` points at, so never use the stack's `pgdata` volume.

    docker run --rm -d --name db-change-pg -p 55432:5432 -e POSTGRES_USER=svc -e POSTGRES_PASSWORD=svc -e POSTGRES_DB=svc postgres:17
    export DATABASE_URL=postgresql+psycopg://svc:svc@localhost:55432/svc

`migrations/env.py` loads the service's whole `Settings`, so also export every other required field in `src/backend/config.py` (any valid value), or Alembic fails with a pydantic `Field required` error. Stop it (`docker stop db-change-pg`) when done.

## 2. Write the revision
1. `uv run alembic upgrade head` on the empty database, then edit `src/backend/schema.py`.
2. Autogenerate per the service's `CLAUDE.md`. Ids are the next zero-padded number; `down_revision` is the current head (one head only: `uv run alembic heads`).
3. Read the generated file line by line. Autogenerate misses or mangles: renames (it emits drop + add, which loses data), server defaults, partial indexes, check constraints, enum changes. Fix by hand.
4. Data changes go in the same revision as the schema they need, written with `op.execute` or `sa.table`, never by importing app models (they change later and break old revisions).

## 3. Keep the running API compatible
`<service>-migrate` runs before the new API starts, so for a moment the old API runs on the new schema. Each revision must work with both the old and the new code:
- Add a column nullable or with a server default; make it `NOT NULL` in a later revision after a backfill.
- Rename or drop in two steps: ship code that stops using the old column, then drop it in a later PR.
- A new unique index or constraint: check existing rows first (`SELECT ... GROUP BY ... HAVING count(*) > 1`) and say what happens to duplicates.

## 4. Prove it
On the throwaway database, with a few rows inserted at the previous revision so the change meets real data:
- `uv run alembic upgrade head`, `uv run alembic downgrade -1`, `uv run alembic upgrade head`: all succeed, and the rows survive as intended.
- `uv run alembic check` reports no difference between `schema.py` and the database.
- `uv run ruff check . && uv run pytest` with `DATABASE_URL` still on the throwaway database.

Then on the real stack: `docker compose up -d --build`, the migrate service exits 0 (`docker compose ps -a`), and the feature that uses the change works (`verify`).

## 5. Report
The revision id, the lock or rewrite impact, the compatibility step it belongs to (expand or contract), and whether the user's existing database will migrate on its next `up` or needs anything by hand.
