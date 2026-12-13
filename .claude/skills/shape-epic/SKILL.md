---
name: shape-epic
description: Shape an epic before any of it is built - grill the user on the whole system, critique it from several perspectives, research competitors and the concepts involved, pick a direction, and cut it into ordered one-PR slices written into the epic issue. Hands the slices to `new-issue`. Use when `new-issue` finds an unshaped epic, or when asked to "shape", "scope", "break down" or "think through" an epic or big feature.
---

# Shape epic

Input: an epic issue number, or an idea for one. If there is none, ask for it.

Invoking this skill is permission to edit the epic issue's body and to run web research. It changes no tracked file and writes no code; implementation starts only after `new-issue` creates the sub-issues.

An epic is shaped when its body has a `## Slices` section. If it already has one, say so and hand it to `new-issue`.

## 1. Load
Read the epic and its comments, existing sub-issues, the root `CLAUDE.md`, the `CLAUDE.md` of each component it may touch, and every ADR in `docs/adr/`. Note what the code already does in this area (`path:line`).

## 2. Grill
Ask with AskUserQuestion, at most 4 questions per round, as many rounds as it takes. Cover:
- Problem and users: who it is for, what they do today, what success looks like and how it would be measured.
- Scope: the smallest version worth shipping, what is explicitly out, what can wait.
- System: where it lives in the architecture, which services and databases it touches, what crosses a service boundary, what data it stores and for how long.
- Failure and trust: what happens when a dependency is down, who may see or change what, abuse cases, personal data.
- Cost and operations: what runs on a schedule or a queue, what it costs to run, what needs watching.
- Learning: what the user wants to learn by building it, since that can outweigh the simplest option.
Challenge vague or conflicting answers with one follow-up each. Stop only when you can state the goal, users, success measure and non-goals without guessing.

## 3. Perspectives
Critique the shaped idea in one or two lines each from: the end user, the maintainer, security and privacy, operations and cost, and the learning goal. Show the conflicts between them and ask the user to resolve each one.

## 4. Research
Use `anthropic-skills:deep-research` if available, otherwise WebSearch in extended mode. Search in generic terms; never put the user's name, repo or private details in a query.
- Competitors and prior art: 3-5 products or open-source projects doing this. For each: what it does, what to copy, what to avoid, with a link.
- Learning: the concepts and technology the approach needs, the accepted practice, common pitfalls, and 2-4 sources worth reading.
Mark anything you could not confirm from a source as unverified. Show the findings and ask whether they change any answer from step 2.

## 5. Direction
List 2-3 candidate directions, including staying in an existing service when that is viable. Run `architecture-review` in `intent` mode on them, then `design-options` at the `direction` level with the grill answers, research and review table as input. Wait for the pick.

## 6. Slices
Cut the chosen direction into thin slices, each one concern, one PR and useful on its own, in dependency order. For each: title (`<Area>: <outcome>`), one line of scope, its blockers, and any dependency, migration or API change it needs. The first slice also records the direction as an ADR in `docs/adr/`. Wait for the user to confirm or change the list.

## 7. Write the epic
Keep the user's existing text and add, in this order: `## Goal`, `## Users and success`, `## Non-goals`, `## Competitors` (takeaways with links), `## Learning` (sources), `## Direction` (the pick and the rejected options, one line each), `## Architecture` (the review table and trade-off line), `## Slices` (the confirmed numbered list). Show the body, then `gh issue edit <n> --body-file <scratchpad file>`.

Then invoke `new-issue` on the epic to create the slices as sub-issues. Report: the epic URL, the direction picked, and what `new-issue` created.
