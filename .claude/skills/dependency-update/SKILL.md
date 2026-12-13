---
name: dependency-update
description: Upgrade dependencies one service at a time without surprises - find what is outdated or vulnerable, read the changelogs between versions, find every use of a breaking change in this repo, get approval, bump through the lockfile, adapt the code, and prove it with the service's checks and an arm64 image build. Use when asked to "update dependencies", "bump X", "upgrade Next.js", "fix this advisory", or when an issue's `## Approved changes` names a version bump.
---

# Dependency update

Input: a package and target version, a service, an advisory, or "what is outdated". If there is none, ask.

Invoking this skill is permission to branch and commit per `implement-commits`, not to push. Dependency changes need approval (root `CLAUDE.md`): interactive, ask once with the list from step 2; in `agent-work`, only versions named in the issue's `## Approved changes` count, anything else gets a question and `agent-blocked`.

## 1. Find
- Frontends, from the app directory: `pnpm outdated`, `pnpm audit --prod`.
- Backends, from the service directory: `uv tree --outdated --depth 1`.
- Base images in each `Dockerfile` (`python:`, `node:`) and `uv`/`pnpm` versions pinned there.
Never upgrade across services in one step; each service has its own lockfile and CI workflow.

## 2. Read before bumping
For each package, read the release notes from the current to the target version (the project's GitHub releases with `gh api repos/<owner>/<repo>/releases`, or its CHANGELOG). List every breaking change, deprecation and new default. Grep this repo for each affected API. For Next.js, also read the matching guide in `node_modules/next/dist/docs/` after installing, as the frontend `CLAUDE.md` says.

Show the plan: package, from, to, patch/minor/major, each breaking change and the `path:line` it hits (or "no use found"). Group only packages that must move together (`next` with `eslint-config-next`, `react` with `react-dom`).

## 3. Bump
- Frontend: `pnpm add <pkg>@<version>` (or `-D`), never hand-editing `pnpm-lock.yaml`.
- Backend: edit the constraint in `pyproject.toml` only if it blocks the target, then `uv lock --upgrade-package <pkg>`.
- One commit per package or group: the bump plus the code changes it forces, with from/to in the message.

## 4. Prove
- Run the service's full checks as in `.claude/skills/agent-work/SKILL.md` (Checks), compared with a run on `origin/main`.
- `docker buildx build --platform linux/arm64` for each changed service; every Dockerfile must stay buildable for arm64.
- A frontend major: also drive the main flows on the local stack (`verify`).
- Run `security-check` on the diff for advisories still open.

## Report
Table `| Package | From | To | Breaking changes hit | Checks |`, anything held back and why (a major left for its own issue), and advisories still open.
