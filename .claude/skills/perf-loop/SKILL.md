---
name: perf-loop
description: Improve one measured number (latency, TTFT, throughput, memory, token cost, eval score) scientifically - explain the baseline, then loop hypothesis, change, re-measure, keep or revert, one commit per accepted win. Use when asked to "make X faster", "speed up", "reduce latency/cost/memory", "hillclimb", "optimize", or to improve a metric against a target.
---

# Perf loop

Input: the metric, the target (or "as far as it goes"), and the surface. If the metric or how to measure it is unclear, ask once.

Invoking this skill is permission to branch and commit per `implement-commits`, not to push. Profile before optimizing.

## 1. Build the measurement
Write one script that measures the metric end to end on the real path (local stack, real service, captured trace) and prints the number with its spread. Keep it in the scratchpad and rerun it unchanged every round: the script is the evidence a reviewer reruns.
- Repeat runs until the spread is known (at least 5; report median and p95, not one run).
- Warm-up and caches: state whether the number is cold or warm, and keep it the same every round.

## 2. Explain the baseline before changing anything
- What limits it: CPU, I/O, network, a lock, the model, a queue. Profile (`py-spy`, `austin`, browser performance panel, Lighthouse), don't guess.
- Rule out that it measures something else: the work actually happened (the response is correct and complete, the cache was not hit by accident, the error path was not faster).
- Write the baseline: number, spread, limiter, and how the number splits across steps.

## 3. Loop
Each round:
1. One hypothesis, aimed at the current limiter, with the expected gain.
2. The smallest change that tests it.
3. Re-measure with the same script. Check correctness too (covering tests, same output).
4. Keep it only if the gain is outside the spread and correctness holds: commit it alone (`perf(scope): ...`, the before/after numbers in the message). Otherwise revert it fully and log why.
5. Re-profile: the limiter may have moved.

Stop at the target, after 3 rounds in a row with no accepted win, or when the next limiter is outside the repo (a vendor, the host). Two refuted hypotheses that share one premise: test the premise directly before a third.

## Report
Table `| Round | Hypothesis | Before | After | Kept? | Commit |`, then the final number vs baseline and target, what limits it now, and the measurement script path.
