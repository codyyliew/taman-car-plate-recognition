---
name: architecture-review
description: Judge where a change should live and whether it holds up - new service or an existing one, coupling, testability, performance, scalability and running cost - with the same question cards every time, a verdict and a guard level per card, and a rough cost per option. Two modes - "intent" compares candidate directions before building; "drift" checks a built branch against the intent recorded on its epic. Use from `shape-epic`, before `add-service`, on a PR for an epic slice, or when asked "should this be a new service", "will this scale", "what will this cost", or for an "architecture review".
---

# Architecture review

Input: the mode and the target. `intent`: the problem and 2-3 candidate directions (from `shape-epic` or `design-options`). `drift`: a branch or PR, plus the `## Architecture` section of its epic. With no mode given, use `drift` if there is a diff, otherwise `intent`.

Read-only. Reads the root `CLAUDE.md`, the `CLAUDE.md` of each component involved, `docs/adr/` and `docker-compose.yml`.

## Cards
Ask each card's question against the real code and numbers, then expand it into the checks this change needs. Every card gets a verdict (pass, concern, fail) and a guard level: what stops someone breaking it tomorrow - 1 memory, 2 a reviewer, 3 a failing test or CI check, 4 the type system or structure. A level 1-2 on a card that matters is a gap; say whether to raise it.

Always ask these four:
- Placement: should this be a new service? Reasons to split: it owns data no existing service owns, it scales or fails on a different profile, it is a separate trust boundary, it deploys on a different cadence, or the user wants to learn running one. Reasons to stay: it shares a transaction or data with an existing service, the calls would be chatty, or a split would duplicate code. Here a split costs a database and role, compose entries, a CI workflow and an arm64 image (`add-service`).
- Coupling: name the one reason this part would change. If you can name a second reason owned by someone else, split it. Does it read another service's data instead of calling its API or verifying its token?
- Testability: can each behaviour be proved without the whole stack running? Hard to test means the seam is in the wrong place.
- Cost: the monthly running cost of each option - always-on containers vs scheduled or queue-driven work, Postgres storage growth, queue, egress, and any paid third party (email, LLM, maps). Show the assumptions (users, requests a day, rows a day, payload size). A price without a source is marked unverified.

Add at most two more, only if their trigger applies:
- Performance and scalability (runs on a hot path, or often at once): where does it fall over at 10x and 100x - the slowest query, a missing index, a sync call chain, a lock - and is that a measured number or a guess? Once the code exists, measure it with `perf-check`.
- Bursts (traffic can spike, e.g. a scheduled send): does it buffer through the queue, or does a spike hit a sync path?
- Availability (depends on another service or a third party): what does the user lose when that dependency is down?
- Security and privacy (auth, personal data, user input): where could untrusted input reach something it should not?

## Intent mode
Run the cards on each candidate direction. Show one table: a row per card, a column per direction, each cell `verdict / guard - one line why`, plus the cost row. Recommend the least-worst direction, not a perfect one, and close with: `favoured ___, gave up ___, because ___`. Hand the result to `design-options`; the pick and this table go into the epic's `## Architecture` section.

## Drift mode
Run the same cards on the diff. For each card compare with the epic's `## Architecture` section: same, better, or drifted, with the `path:line` that shows it. A lower guard level is drift even when the verdict still passes. Report drift as findings; do not edit code.

## Writing a card note
Use the real term (coupling, seam, back-pressure), explain it in plain words beside it, keep sentences short, and end with the question or trade-off the user should weigh.
