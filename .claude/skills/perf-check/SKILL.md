---
name: perf-check
description: Find where the system will slow down or fall over first - map the hot paths across services, scan for known bottleneck shapes, measure them on the local stack with seeded data and generated load, and rank them by the load at which each one breaks. Read-only; hands the top items to `perf-loop` or `new-issue`. Use when asked "what is the bottleneck", "will this scale", "performance check", "load test", before a launch, or from `architecture-review` once the code exists.
---

# Perf check

Input: a service, a flow, or the whole system, and the target load (users, requests a second, rows a day). With no target, ask; if the epic has a `## Architecture` section, use its assumptions.

Read-only: measurement scripts and seed data live in the scratchpad and a throwaway database, never the stack's `pgdata` volume (several test suites delete every row). This finds and ranks bottlenecks; fixing one is `perf-loop`.

## 1. Map the hot paths
From the root `CLAUDE.md` diagram and the code, list each path with how often it runs: per page view, per request, per scheduled tick, per message. Note every hop: camera frame to plate read in plate-recognition (per frame), read to gate decision (per vehicle pass; the latency a driver feels), allowlist sync (per interval), event and snapshot upload, browser to API, database queries, the SSE alert stream to the guard screen.

## 2. Scan for known shapes
For each path, look for and record with `path:line`:
- A query inside a loop (N+1), a list with no limit or pagination, a filter or sort with no index (confirm with `EXPLAIN (ANALYZE, BUFFERS)` on seeded data).
- CPU or blocking work on the request path: password hashing, a sync client or `time.sleep` inside `async def`.
- A client, engine or connection created per request instead of once; pool size against worker count.
- A call that could be cached or answered locally, or an allowlist sync that downloads the full list when nothing changed.
- plate-recognition: frames per second against CPU, model run on every frame instead of only frames with motion or a vehicle, outbox upload blocking the decision loop.
- Frontend: `"use client"` on large trees, unoptimised images, bundle size from `pnpm build`.
A shape found by reading is a suspect until step 3 measures it.

## 3. Measure
1. Start the stack (`docker compose up -d --build`). Seed a throwaway database to the target volume, and 10x of it.
2. Generate load with a small Python script using `httpx` (already a dependency of every backend) run through `uv run` in that service: a ramp of concurrent requests, recording median, p95, p99 and error rate per step. Use `oha`, `hey` or `k6` only if already installed; installing one needs approval.
3. Watch while it runs: `docker stats` for CPU and memory, `pg_stat_activity` and `pg_stat_statements` if enabled, plate-recognition outbox depth.
4. The breaking point is the load at which p95 doubles or errors appear; find which resource saturates first.
Report each number with its spread, cold or warm.

## Report
Table `| Rank | Bottleneck | Path:line | Evidence | Breaks at | Fix direction | Effort |`, ranked by the lowest breaking load first, suspects not measured listed separately. Offer to hand the top one to `perf-loop` (code fix) or `new-issue` (design change).
