---
name: test-first
description: Write the test before the code and prove it fails for the right reason, then make it pass with the smallest change, then refactor. Use for any bug fix (the regression test must fail on the unfixed code) and any new or changed behaviour, when asked to "do TDD", "write the test first", "red green", or when implement-commits makes a behaviour change.
---

# Test first

Input: one behaviour to add or one bug to fix, with its acceptance criterion. Several behaviours: one cycle each.

## Cycle
1. **Pick the seam.** Find the closest existing test file for the code under change and copy its style, fixtures and naming. Test behaviour (what the code returns, emits, saves or refuses), never wording in prompts or tool descriptions.
2. **Red.** Write one test for the behaviour. Run only that test.
   - It must fail. A test that passes before the change proves nothing: rewrite it until it fails.
   - It must fail for the right reason: the assertion on the behaviour, not an import error, a typo, a missing fixture or a timeout. Read the failure message and say why it is the right one.
   - Bug fix: run it on the unfixed code and keep the failing output for the PR (`verification.md`: fails before, passes after).
3. **Green.** Make the smallest change that passes the test. No extra branches for cases no test covers.
4. **Run the neighbours.** Run the test file and the service's covering tests. Compare with the baseline `implement-commits` recorded; any new failure is yours.
5. **Refactor.** Remove duplication you just added; keep tests green. Then commit test and code together, per `implement-commits`.

## Stop and report instead
- The behaviour cannot be reached from a test without heavy mocking of the unit itself: say so and propose the seam (an injected collaborator) before writing code.
- The test needs a live model, external service or real money: use the repo's deterministic seam (respx, `page.route`, fakes) or move the proof to `verify`.

## Report
Per cycle: the test name, the red output (one line, the assertion), the green run, and the commit.
