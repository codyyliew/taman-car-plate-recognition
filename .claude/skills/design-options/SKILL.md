---
name: design-options
description: Present 2-3 real options for a change, each with a before and after diagram and an honest critique (what is wrong with it, not only what is good), and wait for the user to pick. Two levels - "direction" (where the change lives and how data flows) and "solution" (concrete files, commits, tests and risks within a chosen direction). Use when a change has more than one viable approach, before implementing a non-trivial fix, or when asked for "options", "approaches", "how should we fix this".
---

# Design options

Input: what is understood about the problem (ideally the `investigate` report) and the level: `direction` or `solution`. With no level given, use `direction` if the approaches differ in structure, otherwise `solution`.

Only offer approaches you would ship. Include "no structural change" or "do nothing" when it is viable. Never invent an option to reach three. If there is only one sensible option, say so, still show its before/after diagram and critique, and ask the user to confirm.

## Diagrams: every option gets before and after
Each option has two ASCII diagrams, stacked: `BEFORE` (how it works today) and `AFTER` (how it works with this option). Every option shows both, so each one can be judged on its own.
- Draw the same components in the same positions in both, so the difference stands out.
- In AFTER, mark changes `[+ new]`, `[~ changed]`, `[- removed]`. Unchanged boxes stay plain.
- Label arrows with the protocol or payload (`HTTP POST /x`, `SSE`, `SQL`, `fn call`).
- Mark where the bug or gap sits in BEFORE (`<-- X: <what fails>`), and show in AFTER how it is resolved or where it still is.
- At most about 60 columns wide, so it fits the preview pane.
- Direction level: services, components, tables, queues. Solution level: modules, functions and files on the path, and the calls between them.

## Critique: be honest
For every option, the recommended one included:
- Pros: the concrete benefit, tied to the requirement it meets.
- Cons: at least one real weakness. Look for: what it does not fix, new failure modes, added latency or cost, a migration or rollout risk, coupling or a dependency direction it bends, more code to maintain, a test or verification gap, what it makes harder later, repo rules it strains.
- Wrong choice when: the condition under which you would reject it.
Do not soften cons or pad pros. If an option's cons outweigh its pros, say so, or drop it.

## Level: direction
Options differ in where the change lives and how data flows (which service owns it, sync or async, new table or existing one, client or server). They do not differ in code details.

## Level: solution
Inside the chosen direction only. For each, in addition to the diagrams and critique:
- Files to touch, and any new endpoint, table, migration, config or dependency.
- Commit plan (one line per commit).
- Tests to add, and how `verify` will prove it.
- Risks: migration, public API or wire format, security, rollout. Flag anything that needs sign-off under the repo rules (new dependency, schema migration, new external call, CI or deploy config, public API change).
- Size: S, M or L.

## Ask
1. Before the question, write a short comparison in the chat: one line per option with its biggest pro and its biggest con, and your recommendation with the evidence for it. Label each option `robust` (code, data or structure rules the failure out) or `patch` (makes it less likely: prompt wording, retries, a guard for the one input seen). Recommend the robust fix for the root cause. Recommend a patch only alongside a robust fix, or when none exists, and say why.
2. Use `AskUserQuestion`, one option per approach. The user may see only the dialog, so each option has to stand on its own:
   - `preview`: the BEFORE diagram, then the AFTER diagram, then `Pros:`, `Cons:` and `Wrong when:` lines (plus files and commits at the solution level).
   - `description`: what it changes, the main benefit, the main cost.
   - Put the recommendation first, labelled "(Recommended)".

STOP until the user picks. If they choose "Other" or push back, revise the diagrams and critique, and ask again.
