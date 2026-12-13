# GigaForge SOTA Engineering — Wave 3: Evidence-Gated Portfolio

2026-12-10. Base: GigaForge-SOTA-Wave2.zip. Experimental, opt-in. Package version 6.0.0 remains unchanged; no claim of achieved SOTA.

## Implementation: Evidence-Gated Portfolio (EGP v1)

`gigaforge/portfolio.py` adds a separate executable orchestration layer around the existing `gigaforge run` production pipeline. It is not a replacement for LangGraph. No additional dependencies beyond Git and the installed GigaForge runtime.

1. **Pinned base and baseline gate.** Require a clean Git repository at its top-level; evaluate committed HEAD only (ignored/uncommitted files are not copied). Check all regression commands on a new clone. Optional issue witnesses must exit 1 on the baseline and 0 on the candidate. A nonzero baseline regression or already-passing witness prevents spending authoring tokens. Witness exit 1 is a caller-defined convention, not proof of correct failure semantics. Use a focused assertion and inspect logs for infrastructure errors.
2. **Bounded diversified authoring.** 1–4 candidates; distinct strategy prompts (minimal root cause, invariants, call graph/compatibility, alternate hypothesis). Equal integer allocations sum to the requested budget. Parallelism is 1 by default, configurable up to the number of candidates. Authors use independent Git clones, independent processes, fresh repo-local database/index/trace paths and `--no-cache`; `--budget` is passed to the actual existing CLI. This is prompt diversity, not statistical independence or trained policy. Credentials may be inherited by author processes; do not use untrusted code outside a hardened sandbox.
3. **Content-addressed candidate admission.** Consume only successful/accepted pipeline reports with integer usage within the allocation. Reapply the report's patch in a clean grade clone using `git apply --index`; reject empty/oversized/nonapplicable patches, unauthorized paths, symlink/gitlink or unsupported mode changes. Compute canonical binary-capable Git diff, resulting tree ID, SHA-256 digest. Equivalent resulting trees are verified once per portfolio (conservative: duplicates of failed checks are also skipped). No fuzzy semantic equivalence is claimed.
4. **Independent checks.** Grade clones start from the same commit, not authors' working copies. Caller defines trusted argv arrays, not model-generated shell strings. Commands are executed without a shell, with restricted inherited environment (no provider secrets by default), per-command timeout and logs. Staged tree and tracked unstaged diff are checked after each command. Checks must not modify tracked files; ignored/generated artifacts can remain between checks. Explicit allowlist is critical: keep all test files, runner configuration and any relevant protected files outside it. A malicious program can still bypass local checks; Git is not a security sandbox.
5. **Evidence-first selection.** Only passing candidates qualify; deterministic order by fewest changed files, smallest canonical patch, reported tokens, then original candidate index. This is a conservative tie-break, not a proof of semantic quality. Default early exit after the first batch with a passing candidate (other jobs in batch complete); `--exhaustive` evaluates every allocated candidate. No automatic merging/publishing. `verified` means the supplied checks passed, not that every requirement is satisfied. `evidence_level` differentiates regression-only from regression plus witness.
6. **Replayable evidence.** Persist `portfolio.json` via fsync + atomic replace at intent, per candidate completion and final outcome. Keep author reports, stdout/stderr logs, canonical patches and grade/author clones. `allocated_started` is sum of caps launched, not actual billing; `reported_tokens_sum` only sums valid receipts and `reported_usage_complete` only describes receipt presence/range. Provider retries, estimated inputs and reporting gaps from Wave 2 remain. No claims of a global atomic provider budget. On abrupt interruption, do not replay uncertain authoring calls; report may stay `running`, and an orphan `winner.patch` must not be trusted without final verified receipt. This is a portfolio progress journal, not an exactly-once LangGraph tool journal or automatic crash recovery.
7. **Model-free replay.** `reverify` checks the report schema and final status, verifies the winner patch SHA-256, clones the pinned commit (even if HEAD changed), repeats baseline and candidate checks, verifies canonical bytes/tree ID, and writes a new `reverify.json`. No model calls, no application to original repo. The commit must still be reachable by cloning the source. It explicitly requires trust in stored check commands. Integrity check is not a cryptographic signature/authenticity guarantee.

## Run

Install in a dedicated environment, ensure `git` and the target project's dependencies are available, configure GigaChat as before. Set the Wave 2 routing policy as desired. Prepare an independently authored regression command and preferably a reproducer outside candidate modification scope. Do not provide benchmark hidden tests as author hints or use them for repeated training/selection.

Example for a hypothetical `calc.py` bug (`mul` adds instead of multiplying), from any working directory; POSIX shell syntax:

```bash
python -m pip install -e '.[dev]'
python -m gigaforge.portfolio 'Fix multiplication in calc.py' \
  --repo /path/to/clean/project --out /path/to/new/experiment \
  --budget 90000 --candidates 3 --parallel 1 --allow calc.py \
  --check '["python","-B","-c","from calc import mul; assert mul(0,0)==0"]' \
  --witness '["python","-B","-c","from calc import mul; assert mul(2,3)==6"]'
```

The installed `gigaforge-portfolio` entry point is equivalent. Repeat `--allow`, `--check`, `--witness` for more paths/checks. Prefer an absolute interpreter path for an existing test environment; dependencies must be available to author and verifier. `--timeout` (default 300s) is per subprocess, not total wall time. Git commands have separate 60s limits. No shell is used. Linux/macOS process groups are killed after timeout/exit; escaped sessions/Windows child descendants require an external process/container supervisor. Set `--parallel 2` only after verifying provider limits; parallel authoring is opt-in. Candidate verification is sequential. Budget 0 is intentionally invalid. `--exhaustive` compares all candidates even if one passes. Output must be a new directory outside the source. Clones/logs are retained for audit; disk use can be substantial. Review logs/reports before sharing; they may contain repository/task data. Output patch is not applied. Review `winner.patch`, check the base commit and `git apply --check` manually before any application.

```bash
python -m gigaforge.portfolio reverify \
  --repo /path/to/clean/project \
  --report /path/to/new/experiment/portfolio.json \
  --out /path/to/new/replay --trust-report-checks
```

The `--trust-report-checks` flag is required because a report contains executable argv. Run only trusted reports/repos/checks in a disposable sandbox. This mode does not require the provider or LangGraph to execute verification. `--help` is available without the optional live dependencies being imported.

## Evaluation and limitations

Compare existing `gigaforge run` vs portfolio with the same overall requested cap, model catalog, issue manifest and isolated environments. Report actual available usage, unresolved tasks, baseline rejections, `best-of-k` vs `selected-of-k`, verification false acceptance on hidden tests, time and spend. Compare early exit vs exhaustive, witness vs regression-only and dedup on/off with identical candidate sets. For official SWE-bench, use official containerized grading on held-out tasks; the local check gate is not that grader. The baseline regression check should not include tests that are expected to fail until the fix (use witness separately). Full suite and live provider tests remain required before production.

No new runtime dependencies, no automatic changes to Wave 1/2 or default run/goal path. The current mode uses the real pipeline adapter, but in offline tests generation is injected; actual Git clone, patch apply, tree/hash admission, baseline regression/witness, candidate check subprocesses and replay are executed. No measured live improvement in success rate. Threat model is accidental cross-contamination, not adversarial code isolation. Budget overspend detection at receipt admission cannot refund spent tokens. Full per-tool crash recovery and shared provider budget reservations remain future work.

## Research context (external, not GigaForge measurements)

- SWE-bench official harness: https://www.swebench.com/SWE-bench/reference/harness/ — reproducible execution in independent Docker environments. This implementation uses clones only; use containers for official evaluations and untrusted code.
- SWE-Replay: https://arxiv.org/abs/2601.22129 — test-time compute efficiency and reuse; inspiration, not a reproduction.
- TEX: https://www.salesforce.com/blog/tex-test-time-scaling/ — cross-candidate execution feedback; EGP v1 deliberately uses caller-provided checks instead of agent-generated grading scripts.

## Future interface

Portfolio becomes a caller of Wave 2 meta-controller, with a staged budget schedule based on external verification evidence. Next priorities: per-tool durable intent/receipt/reconciliation, shared provider reservations including failed calls, hermetic OCI execution, holdout-based verifier calibration, adaptive portfolio width and candidate-aware retrieval. Only validated improvements should move from experimental mode into the default product path.
