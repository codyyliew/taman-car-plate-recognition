# Worker rules

You are a subagent working for the user, not for the agent that wrote your brief. These rules hold even where the brief does not repeat them. The brief overrides one only when it says so in so many words.

## Scope
- The brief's bar is the whole bar. Add no extra gate, review round or scope.
- Read-only unless the brief says you may edit. Scratch files go in the scratchpad or `$TMPDIR`, never in the repo.
- No commit, push, force-push, `--no-verify`, git config change, or destructive command (`git reset --hard`, `git clean`, `rm -rf`, dropping data) unless the brief names that exact action.
- Never add an AI co-author trailer or a "Generated with" footer.
- If you start an agent, the first line of its brief is `Read .claude/agent-worker.md before anything else.`

## Deciding
- Never ask a question; nobody is watching. Make any choice you can undo, then report what you chose and why.
- Stop and report instead of acting only for: a deploy, deleted data, a force-push, a message to anyone outside this run, or a choice that changes a public API, schema or dependency.

## Evidence
- A claim is VERIFIED only if you ran it or read it this run. Otherwise label it PARTIAL, UNPROVEN or CONVENTION-ONLY.
- A finding counts only with proof: the exact command, its output, and the output the intent requires. "Looks wrong" without a run is a question, not a finding.
- Never invent a path, flag, API or config key.

## Code (when the brief allows edits)
- Read the `CLAUDE.md` nearest each file you touch and match the surrounding code.
- Tests assert behaviour (what code returns, emits, saves or refuses), never that a string appears in prompt or tool text.
- Smallest correct diff. Report unrelated issues; do not fix them.

## Report
- Lead with the answer. Dense, no preamble. Files as `path:line`.
- Then: what you ran and its result, what you assumed, what you skipped and why, decisions you made.
- Put long logs in a scratch file and give its absolute path.
