# Wave 7 — NeuroScheduler v1: Paired-Evidence Compute Allocation

Built on Wave 6. The new scheduler is integrated into the evidence-gated portfolio, with a complete training-data path, shadow mode and an explicit active mode. The normal portfolio stays `fixed` by default; standard `run`, LangGraph/ForgeKernel backend selection and EGEE defaults are unchanged. No new dependencies are required.

## 1. Design: paired replay rather than independent agent confidence

`gigaforge/neuroscheduler.py` optimizes the order and exact token caps of distinct strategies in a portfolio. A strategy/budget cell has a binary independently verified outcome for **every** task in a common training set. Different agents may succeed on the same tasks; multiplying marginal success probabilities would discard that dependence. Instead each cell stores its successful task indices as a Python integer bitset. A candidate plan is replayed over that matrix, with one atomic reservation for each concurrent batch. On a task whose batch contains a verified result, later batches are skipped unless exhaustive mode is requested. The planner uses no LLM self-confidence, learned embeddings, or live model calls.

For a feasible plan P, let N be the number of comparable tasks, W(P) the number solved by at least one candidate, and C(P) the sum of reserved caps of batches actually started across these N tasks. For remaining durable capacity R, the score is

```
W(P)/N - 0.1 * C(P)/(N*R)
```

The implementation compares the equivalent integer `10*R*W(P)-C(P)` exactly. In addition, it refuses a plan with lower observed coverage than its current fallback, even if cheaper. Equal scores retain the current fallback. This is a conservative **training-set** guard, not a statistical noninferiority guarantee. The 0.1 coefficient and minimum eight comparable tasks are fixed engineering defaults, not validated optimal values.

All distinct strategy permutations and supported discrete caps are considered (up to 4 strategies, 4 levels per strategy, 512 common tasks; at most 4! × 4^4 = 6,144 plan evaluations before budget filtering). Unsupported caps are not interpolated. The sum of the entire proposed plan must fit the durable capacity, including any batch that might be needed after a failure. The scheduler does not remove a strategy from the remaining set or repeat an already attempted strategy. In exhaustive mode all batches are charged in replay and all candidates remain eligible for the existing verified-patch ranking.

### Evidence-conditioned continuation

After a batch with independently observed, determinate verification failures (intact code, no timeout/error, exit 0 or 1 for the checks, and final failed verification), the planner can restrict the matrix to tasks with matching failures at the exact tried budgets. If at least eight comparable rows remain, the plan suffix is optimized again. If history is missing, the fallback tiers or failure cells are unsupported, the conditional sample is too small, or the fallback cannot fit the remaining budget, the existing suffix is retained. A provider exception, missing or excessive usage report, duplicate, infrastructure failure or a success in exhaustive mode disables further conditioning/optimization for that run; it does not fabricate a negative training example. A status of exit 1 is only a determinate semantic failure if the trusted check's contract actually means that. In a sequential stop-on-first-success portfolio, observing only failures may already be encoded by a good static sequence; adaptive replanning is not automatically superior.

### Integration with DRE and EGP

`gigaforge/portfolio.py` now records the scheduler mode, context, task ID, strategy fingerprint, history SHA-256 and each decision (actual remaining capacity, conditional evidence, training estimates, proposed order/caps, reason and plan count) in `portfolio.json` before the corresponding admission. The top-level `allocations` field is the equal-split baseline, while each candidate's `allocation`, `allocated_started` and `resource_envelope` report actual reservations. Candidate identifiers no longer depend on their list positions. Existing winner selection, Git isolation, allowlist, independent tests, patch integrity and model-free reverify continue to work when candidate order changes.

The SQLite envelope, not the planner, is the admission authority. Reported token savings are never reclaimed; unknown usage remains charged at the reserved amount and reported overruns increase the charge. If the next whole batch cannot fit, no next worker starts. No authoritative provider receipts, cross-portfolio global budget, monetary cap, or provider billing guarantee has been introduced. The scheduler works between full independent candidate runs, not inside a running LLM call: no mid-trajectory preemption, true successive halving of resumable trajectories, or speculative external actions are implemented. The portfolio is not a hostile-code sandbox.

Modes:

- `fixed` (default): unchanged equal allocation, original strategy order, no planning overhead beyond manifest metadata.
- `shadow`: compute and log the proposed plan but admit the original equal allocation/order. Later proposals depend on the actually observed fixed execution, not hypothetical counterfactual results.
- `adaptive`: apply the proposed plan at each admission; cold-start and unsupported cases fall back to the existing plan. Experimental opt-in only.

## 2. Obtaining trusted training data

Choose distinct training and holdout task IDs in advance. Use stable versioned `--scheduler-context` describing task class, harness revision, provider/model/policy, execution environment and evaluation protocol. This label is operator-defined, not an automatically validated environment fingerprint. For a given task, hold its pinned commit, task text, allowed paths, trusted checks, timeout and parallelism fixed across budget trials. Run **all** selected budget levels on **all** training tasks, including failures. Do not select only easy or successful tasks or build history from holdout. The strategy fingerprint is SHA-256 over the exact ordered strategy prompts; it is checked on import.

For example, with three strategies and per-strategy caps of 20,000, 40,000 and 60,000 tokens, choose total budgets of 60,000, 120,000 and 180,000 respectively. For each training task and total budget run the following, changing task, paths, commands, output, ID and total as appropriate:

```sh
python -m gigaforge.portfolio "Fix the multiplication bug" \
  --repo /path/to/clean/repo --out /path/out/train-001-b120k \
  --budget 120000 --candidates 3 --parallel 1 --allow src \
  --check '["python", "-m", "pytest", "-q", "tests/test_regression.py"]' \
  --witness '["python", "-m", "pytest", "-q", "tests/test_bug.py"]' \
  --exhaustive --matrix-training --scheduler fixed \
  --scheduler-context "my-provider-model-harness-protocol-v1" --scheduler-task-id train-001
```

The source allowlist must not include the trusted test files. The regression command must exit 0 on the baseline and a valid candidate; the witness must exit 1 on the baseline and 0 after a valid fix. Ensure exit 1 actually denotes an assertion failure rather than setup problems. `--matrix-training` requires fixed/exhaustive execution, a witness, a context and task ID, and independently tests even identical Git trees (training only; normal deduplication remains). This deliberately increases training cost. The experiment is not automatically created or run by this command example; you need a configured provider, repositories and real test commands.

Build a history from the complete set of reports (list each path, or use a shell glob for a directory containing only the selected reports):

```sh
python -m gigaforge.neuroscheduler build-history \
  --context "my-provider-model-harness-protocol-v1" \
  --out training-history.json /path/out/*/portfolio.json
```

The builder requires 8–512 unique task IDs and a complete rectangular matrix over all included strategy/cap cells. It rejects duplicate reports/trials, incompatible context or strategies, reused task IDs with changed source/checks, nonexhaustive or adaptive trials, incomplete candidates, missing usage, verification infrastructure failures, inconsistent receipts and unknown outcomes. It does not silently drop trials or impute negative labels. A training attempt that fails before verification makes this strict data pipeline unsuitable until the protocol is redesigned or the dataset independently evaluated; do not retry/select only successful reports and pretend that they are unselected data. Each source report's SHA-256 is included. Reports and history are trusted operator-supplied evidence; hashes provide identity, not authentication or proof that the evaluator is honest. No automatic online learning from selectively observed outcomes is performed.

Alternatively an independent evaluator can supply the matrix directly using `gf-neuroscheduler-history-v1`, `context`, `strategy_digest`, `tasks` (unique strings), and `cells` (each with integer `strategy`, positive integer `budget` and a list `verified` of strict booleans in task order); optional `source_sha256` gives report fingerprints. Never encode unknown results as false. `python -m gigaforge.neuroscheduler strategy-digest` prints the required version fingerprint. Keep history and reports private where task IDs or logs are sensitive.

Inspect an actual recommendation before making a billed run:

```sh
python -m gigaforge.neuroscheduler preview \
  --history training-history.json --context "my-provider-model-harness-protocol-v1" \
  --budget 120000 --candidates 3 --parallel 1
```

For a new portfolio task, supply the existing task, repo, output, budget, allowed paths and checks as above, omit `--matrix-training` and `--exhaustive` for stop-on-success, and add:

```sh
--scheduler shadow --scheduler-history training-history.json \
--scheduler-context "my-provider-model-harness-protocol-v1" --scheduler-task-id holdout-001
```

The task ID must not appear in the training history; this is exact ID checking, not semantic deduplication of tasks. Switch to `--scheduler adaptive` only for an explicitly authorized experimental run. Exact baseline caps must be represented in the matrix; e.g., use total budgets divisible by candidate count if you trained with equal discrete caps. Context mismatch fails before launching any candidate. Preview and builder run without LangGraph/Tree-sitter or a provider.

## 3. Evaluation

Reproduce the included synthetic evaluation and history:

```sh
python scripts/evaluate_neuroscheduler.py --out docs/neuroscheduler_synthetic_report.json \
  --history-out examples/neuroscheduler_synthetic_history.json
python -m gigaforge.neuroscheduler preview --history examples/neuroscheduler_synthetic_history.json \
  --context synthetic-v1-not-for-production --budget 300 --candidates 3 --parallel 1
```

**Do not use the example synthetic history for real tasks.** It is an artificial workload with correlated outcomes generated from latent task family, common difficulty and strategy-specific threshold noise. The training set contains 160 tasks (seed 705); two separate 1,000-task synthetic holdouts use seeds 706 and 707. All policies see the same holdout outcome matrix. Static means the initial optimized plan only; adaptive adds conditional replanning. The maximum budget is 300 artificial units; the table gives mean *reserved*, not billed tokens. This diagnostic is deliberately not a GigaChat, SWE-bench or live performance benchmark.

| Synthetic workload | Parallel | Fixed solved | Adaptive solved | Fixed mean reserved | Adaptive mean reserved |
|---|---:|---:|---:|---:|---:|
| Matching distribution | 1 | 787/1000 | 893/1000 | 227.80 | 193.75 |
| Matching distribution | 2 | 787/1000 | 893/1000 | 239.70 | 238.40 |
| Shifted task-family weights | 1 | 639/1000 | 830/1000 | 210.60 | 242.50 |
| Shifted task-family weights | 2 | 639/1000 | 830/1000 | 248.80 | 284.00 |

Sequential matching-distribution replay: +106 solved, 0 paired regressions, −14.95% mean reservation. Shifted sequential replay: +191 solved, 0 paired regressions, +15.15% mean reservation. These are properties of the constructed generator, not generalization guarantees. Parallelism reduces the possible early-stop savings. The static and adaptive results are identical in all four cases (zero changed conditional plans); unit tests exercise a conditional change on a controlled fixture, but the experiment provides no evidence of an incremental adaptive advantage. New policy promotion requires a real independent holdout; no defaults were changed. The 512-task, 4-strategy, 4-tier stress case searched 5,304 feasible ordered plans in ~10.41 ms median across 30 runs on this machine; timing is workload/hardware dependent.

Independent test command:

```sh
python -m pytest --confcutdir=tests/offline tests/offline -q
```

Tests cover matrix validation, joint outcomes, budget reallocation, conditional replay, cold start, exhaustive and parallel accounting, unsupported tiers, deterministic bounds, shadow vs active behavior using real Git/subprocess verification, reverify under changed order, unknown outcomes retaining reservations, training/holdout ID checks, duplicate-tree training verification and real training-report matrix assembly. See `WAVE7_OFFLINE_RESULTS.txt` for the final run. Product integration probe `python -m pytest --noconftest tests/test_native_react_integration.py -q` still fails on two scenarios at import (`tree_sitter_python` missing), with one skip because LangGraph is absent. No live GigaChat calls or full regression suite were executed. Existing ForgeKernel/Goal migration limitations remain.

## 4. Research and next architecture

Adaptive resource allocation and early stopping motivate this design (Li et al., Hyperband, JMLR 2018: https://jmlr.org/papers/v18/16-558.html). Offline policy evaluation is especially sensitive to selectively observed rewards (Li et al., 2011: https://arxiv.org/abs/1003.5956). NeuroScheduler v1 uses a complete paired outcome matrix and exact bounded replay, not an implementation of either algorithm or a claim of scientific novelty.

The next work should separate evidence categories (root-cause localization, contract failure, infrastructure failure, partial progress) and produce trustworthy resumable state boundaries so that compute can be moved *within* a trajectory, not just between complete candidates. A future Cognitive Memory Fabric should store versioned independent evidence and invalidate it when the source/environment changes, enabling data-conditioned planning without leaking holdout cases. A provider-aware authoritative usage ledger is necessary for reclaiming budget. The native runtime should be promoted only after full product parity and real benchmark evaluation, not on synthetic planner timings. EGEE currently governs ReAct policy genes, not these new portfolio scheduler parameters; promotion of the latter is manual and should be tested independently.
