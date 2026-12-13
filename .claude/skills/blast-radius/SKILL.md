---
name: blast-radius
description: Find what a change could break outside its own diff - callers, other services, clients, stored data, config, jobs - and prove each one is safe by running code, not by reading it. Read-only apart from scratch scripts. Use before opening a PR, after a refactor or rename, when changing a shared function, schema, event, endpoint or config, or when asked "what could this break", "blast radius", or "is this safe to ship".
---

# Blast radius

Input: a diff (default `origin/main...HEAD` plus uncommitted changes). Read-only: scratch scripts and tests go in the scratchpad, never in the repo.

## 1. List what changed at the boundaries
From the diff, list every changed thing someone else can depend on:
- Functions, classes and constants: signature, return shape, raised errors, side effects, defaults.
- Data: DB columns and tables, migrations, cache keys, stored JSON shapes, files.
- Contracts: HTTP routes and their request/response schemas, SSE events, queue messages, generated types and specs.
- Config: env vars, settings, feature flags and their defaults.
- Behaviour: timing, ordering, retries, logs and metrics other systems alert on.
Internal-only changes (a private helper with one caller in the diff) are out of scope; say so.

## 2. Find every consumer
For each item, search the whole repo, not only the changed service:
- Callers and importers (`grep -rn`, the symbol's name and its string forms, e.g. in routes, JSON keys, env names).
- Other services and clients over HTTP or SSE: every frontend app, every backend that calls it or verifies its tokens, queue consumers, e2e and QA tests.
- Data already stored: rows or cache entries written in the old shape that the new code will read.
- Jobs, crons, scripts, migrations, dashboards and alerts.
- Tests and fixtures that pin the old behaviour.
Record each consumer as `path:line`.

## 3. Prove each one is safe
For each consumer, pick the cheapest check that runs code:
- Its existing tests: run them.
- No test covers it: a scratch script or test that calls the consumer with the new behaviour (new shape, new error, missing field, old stored data).
- Cross-service or client: hit the real endpoint on the local stack, or parse a captured response with the client's own parser.
- Stored data: read a realistic old-shape record through the new code.
"I read it and it looks fine" is UNPROVEN, not safe.

## Report
`| Changed item | Consumer path:line | Check run | Result |`, with result SAFE, BROKEN (with the failure output) or UNPROVEN (why it could not be run). Lead with the BROKEN rows. Fixing is for the caller.
