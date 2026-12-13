---
name: edge-cases
description: Hunt for bugs in a change by testing the inputs and states beyond the happy and sad path - boundaries, empty and huge values, encodings, duplicates, ordering, concurrency, retries, partial failure, auth and time - and running each one. Reports bugs with a failing test as proof. Use after implementing a change, before a PR, on a parser, validator, gate, money/quota path or state machine, or when asked to "test edge cases", "try to break it", "find bugs", or "what inputs break this".
---

# Edge cases

Input: a diff (default `origin/main...HEAD`), a function, an endpoint or a flow. This skill only runs code: probes go in the scratchpad. Tracked files change only when the user asks to keep a test.

Different from `blast-radius` (who else the change can break) and `cross-review` (reviewers arguing). This one feeds inputs to the changed code and watches what happens.

## 1. Map the input space
For each changed entry point list its inputs (arguments, request fields, headers, stored state, env/config, time, clock, the other side's responses) and what the code promises about each. Read the types, validators and the DB schema: a constraint there is an oracle.

## 2. Generate cases per input
Go down the list and keep the cases that apply. Skip one only with a reason.
- **Size and boundary:** empty, one, max, max+1, min-1, zero, negative, very large, off-by-one around every `<`/`<=`, limit and page size.
- **Absent and malformed:** missing, `null`/`None`, wrong type, extra fields, duplicate keys, truncated JSON, wrong content type.
- **Text:** whitespace only, leading/trailing spaces, mixed case, non-Latin scripts (Chinese, Arabic), emoji and combining characters, RTL, zero-width, very long, SQL/HTML/markdown/fence characters, text that the client wraps or prefixes.
- **Numbers and money:** float rounding, currency precision, overflow, NaN, string numbers with separators.
- **Time:** timezone (local vs UTC), DST elsewhere, midnight and month end, leap day, clock skew, expired and not-yet-valid tokens.
- **Collections and order:** duplicates, unsorted, reversed, one item failing in a batch, pagination edges (last page, item deleted between pages).
- Input that names several of a thing (two dates, ids or recipients) read by code that keeps only the first match.
- **State:** first use, repeated call (idempotency), call after delete, stale cache, two versions of a record, feature flag off/on, user without the right role or tenant.
- **Concurrency and retries:** two requests at once, a retry after a timeout that actually succeeded, cancel mid-stream, reconnect/resume.
- **Dependencies:** downstream slow, 4xx, 5xx, malformed body, empty body, partial SSE stream.
For a widened check (a detector, gate or parser that now accepts more), add the inputs it must still reject.

## 3. Run them
- Unit level: parametrised tests in the repo's style (`pytest.mark.parametrize`, `it.each`). Use property-based testing only if the repo already depends on it (`hypothesis`, `fast-check`); never add the dependency.
- API level: `curl` against the local stack. UI level: `verify` or `playwright-cli`.
- Concurrency: fire requests together (`asyncio.gather`, `xargs -P`), then check stored state, not only the responses.
Record each case: input, expected (from the oracle), actual, PASS/FAIL. A case you could not run is `NOT RUN: <reason>`, never a pass.

## 4. Confirm each failure
A failure is a bug only when the expected behaviour comes from a stated contract (type, schema, docstring, acceptance criterion, sibling code, the user). Otherwise list it as a question. Shrink each bug to the smallest input that still fails.

## Report
- Bugs: `path:line`, the smallest failing input, expected vs actual, the failing test (scratchpad path), severity.
- Questions: behaviours with no stated contract.
- Coverage: a table of input x category with PASS/FAIL/NOT RUN/skipped(reason).
Offer to add the failing tests to the repo through `test-first`.
