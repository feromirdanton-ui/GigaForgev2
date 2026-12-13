# GigaForge Next: a measurable baseline

This branch is a focused iteration on GigaForge 6.0.0, not a new
runtime or a claim of state-of-the-art benchmark performance. The reference
commit is `9d06e600730a53cdf758449568c5d32e0091204e`.

## Release bar

| Surface | Evidence to keep | Stop if |
| --- | --- | --- |
| Engine | Duplicate handler-call count under 1, 8 and 32 concurrent identical reads; warm and cold latency; peak memory; result parity after file edits, cancellation and transient errors | A stale observation changes the answer, a failure is reused, or non-cacheable work is coalesced |
| Desktop | Real Qt rendering in wide and compact viewports; keyboard-only search and selection; active-session and focus preservation; English and Russian; representative long histories | Navigation traps focus, selection unexpectedly switches sessions, or important controls disappear at the supported minimum width |
| Infrastructure | Clean-environment dependency resolution, deterministic offline test command, supported platform matrix, check logs with no secrets | A required check is skipped or a clean machine silently changes the test set |

## What should follow this iteration

1. **Production-path measurements.** Record cold-start duration, first-token latency,
   end-to-end p50/p95, peak resident memory, token and cost per completed task.
   Separate local runtime, model/provider, and infrastructure failures. Start
   with mocked/fixed inputs; never publish credentials or user conversations.
2. **Recovery under interruption.** Add controlled failure injection at checkpoint
   boundaries. Prove an interrupted run resumes the correct session without
   replaying approved external effects or dropping the user's work. Retain
   explicit approval boundaries.
3. **Accessibility and load.** Test the complete Windows Qt launcher, keyboard
   and screen-reader journeys, scaling, and large session histories. Measure
   interaction latency and idle CPU on the same hardware before and after.
4. **Paired comparison before ranking.** Freeze base/candidate SHAs, dependencies,
   provider/model, task set, seed where available, time/token limits, and hardware.
   Run the same tasks against both candidates and keep per-task data. Report
   correctness and resource consumption together, not a best-run screenshot.
   Do not interpret cache microbenchmarks or offline unit tests as gains in
   model quality.

Optional provider-backed and Windows visual checks are intentionally distinct
from the offline gate. An unrun check is not a pass.

## Observation cache: paired local microbenchmark

Linux, Python 3.12.16; same synthetic tree (130 files, 10,502,144 bytes)
and 21 timed warm fingerprint runs per checkout:

| Metric | Reference | Candidate |
| --- | ---: | ---: |
| Real callback invocations, two batches of four reads with an edit between them | 8 | 2 |
| Whole-tree fingerprint median | 15.39 ms | 12.39 ms |
| Whole-tree fingerprint peak Python allocation (`tracemalloc`) | 33,570,800 B | 78,368 B |

All eight reads returned the expected revision. This measures the test
callback, warm fingerprint, and Python allocations, not process RSS or
end-to-end agent throughput. The cache is not a filesystem sandbox or an atomic
snapshot. A rootless cache still cannot invalidate based on the workspace.

Run `python -m scripts.evaluate_observation_cache --iterations 21` in the
candidate checkout. From the reference checkout, feed that same script to
`python - --iterations 21` on stdin using the same interpreter and dependencies.
