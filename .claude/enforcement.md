# Rule enforcement ledger

Maintained by `learn-from-review`. One row per rule. Prose-only rows are candidates to move up a level when they repeat.

| Rule | Enforced by (level + path) | Proof it fails | Last repeat |
|---|---|---|---|
| No AI attribution in commits, PRs, issues or comments | hook: `.claude/hooks/no-ai-attribution.py` | — | — |
| Known-shape data typed, never `dict[str, Any]` | hook: `.claude/hooks/typed-payloads.py` (blocks a push adding it in non-test Python; escape `# open-payload: ok <reason>`); prose: `.claude/rules/engineering.md`, `self-review` | blocks a scratch-repo push adding `list[dict[str, Any]]` in `app/models.py` | — |
| Lint and format pass before push | git hook: `.githooks/pre-push`; CI per service in `.github/workflows/` | — | — |
| No tests that only assert a string in prompt/tool text | prose: `.claude/rules/preferences.md`, `test-first`, `self-review` | — | — |
| PR description max ~5 lines | prose: `.claude/rules/preferences.md`, `open-pr` | — | — |
| Verify on the real local stack, recorded as a browser-tab video | prose: `.claude/rules/preferences.md`, `verify` | — | — |
| Never commit or push on `main` | prose: `CLAUDE.md` | — | — |
| Commit messages and PR titles are `type(scope): description`; squash merge only | settings: repo allows only squash, squash title = PR title; CI: `.github/workflows/pr-title.yml`; git hook: `.githooks/commit-msg`; both run `scripts/ci/check_commit_message.py` | rejects `feat: no scope` and `chore: bad` (hook exit 1) | — |
| No comments or docstrings in code | CI + git hook: `scripts/ci/check_python_comments.py`, ESLint `local/no-comments` in both frontends | flags `# why` and docstrings in `scripts/ci/test_checks.py`; ESLint flags a probe `// explain things` | — |
| Every `CLAUDE.md` has a flow diagram and is at most 60 lines; every `AGENTS.md` has a `CLAUDE.md` beside it | CI + git hook: `scripts/ci/check_context_files.py` | — | — |
| Docs are decisions only (ADRs); plans are GitHub issues | prose: `CLAUDE.md` Docs | — | — |
