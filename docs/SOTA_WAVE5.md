# GigaForge SOTA Engineering — Wave 5: ForgeFlow + Evidence-Gated Evolution

2026-12-10. Base: GigaForge-SOTA-Wave4.zip. Package version remains 6.0.0. Two experimental mechanisms are implemented. Neither automatically replaces the deployed policy. No claim of achieved SOTA.

## Architecture decision: replace the framework only where it earns its place

The existing LangGraph integration drives three different workflows: a four-node ReAct episode, Goal orchestration (including approval interrupts and persistent threads), and subagent fan-out. These are not equivalent migration problems. The sequential ReAct graph is the narrowest seam for a controlled replacement. Rather than add a second implementation of prompts, tools, guards, budgets or routing, Wave 5 factors the current nodes into `_react_workflow` in `gigaforge/agents/langgraph_react.py`. Both the original LangGraph adapter and the new executor consume the same functions, conditional routes, state schema and reducers. The old classic loop is not silently selected.

### ForgeFlow v1 (`gigaforge/native_runtime.py`)

- A standard-library, bounded asynchronous state-machine executor, with explicit start, typed state channels, `Annotated` reducers, terminal routing and a hard transition cap. Nodes return state deltas; the runtime rejects unknown channels and destinations. Node functions must not mutate input state. Mixed sync and async nodes run on the caller's loop; sync nodes must be short.
- Context-local event writers keep concurrent episode streams independent. Native driver supports an explicit `emit` callback for events and transitions. Existing ReAct LLM usage, tool safeguards, cache, adaptive model policy and context tools remain shared. No additional LLM calls or required dependencies.
- Optional SQLite intent journal, `WAL` and `synchronous=FULL`: record a pending intent before a node runs, then commit the resulting state digest and route after successful reduction. The local database records episode ID, sequence, node, status, hashes, timestamps and duration. It does not record raw prompts or tool outputs. Hashes are not anonymization. Filesystem/SQLite durability assumptions still apply.
- If a process fails between intention and completion, the pending record remains visible. Reuse of that same episode ID is rejected; the executor never automatically re-runs a failed node. A pending intent can also represent a currently running node. The integration uses a fresh UUID per invocation (with a hashed thread prefix), so manually initiating another episode is not prevented. This is not a global action idempotency key and not an exactly-once protocol. Client-level retries and external provider behavior are outside the guarantee. No automatic recovery or replay of side-effecting calls.
- Journal does not store enough state to resume an interrupted ReAct run: guards, cache, budget tracker, tool state and workspace all need reconciliation. It is not a replacement for durable LangGraph checkpoints or approval interrupts. A LangGraph checkpointer passed to the native driver is rejected. With journaling disabled there is no persistence. Journal operations are synchronous, and hashing complete state can be costly on long trajectories; benchmark realistic workloads before enabling it broadly.
- The product dispatcher recognizes `native`; the old `langgraph` remains the default and reference backend until full parity and end-to-end evaluation. Goal and subagent execution still require LangGraph; the full application startup/dependency checker still requires it. This wave does **not** make the complete distribution installable without LangGraph/Tree-sitter.

Set before invoking a new pipeline:

```dotenv
GIGAFORGE_REACT_ENGINE=native
GIGAFORGE_ADAPTIVE_REACT=shadow
GIGAFORGE_CONTEXT_TOOLS=on
# Optional; keep outside candidate worktrees where possible:
GIGAFORGE_NATIVE_JOURNAL=.gigaforge/forgeflow.sqlite3
```

To return to reference behavior, set `GIGAFORGE_REACT_ENGINE=langgraph`. The SQLite inspection command does not create a nonexistent journal:

```bash
python -m gigaforge.native_runtime inspect .gigaforge/forgeflow.sqlite3
```

Status `completed` refers to scheduling reaching the terminal transition, not necessarily a successful task. `outcome_unknown` means at least one pending intent (in flight or interrupted); `incomplete` means the last committed route was not terminal and there is no pending node. Inspect workspace, provider records and budgets before deciding on a new run. The journal is not signed or tamper-resistant.

## EGEE v1: controlled evolution of executable policies

`gigaforge/evolution.py` defines a content-addressed, immutable `Genome` of three actual environment controls: ReAct backend (`langgraph/native`), evidence-adaptive routing (`off/shadow/active`), and context tools (`off/on`). One-locus mutation enumerates four challengers for any valid genome. It deliberately does not generate arbitrary code, edit safety controls, or change credentials. Existing `harness/evolve.py` Propose–Probe–Compose API is retained as a separate legacy experiment surface; it has not been migrated into EGEE and is not protected by its registry.

The `ExperimentPlan` commits champion, one challenger, disjoint train/holdout task IDs, environment fingerprint, objective, and number of planned comparisons. At least 12 holdout IDs are required; this is a minimum sample rule, not a power guarantee. Reports must contain exactly the assigned tasks, matching arm/split/plan/environment fingerprints, completed outcomes, nonnegative integer tokens and cost in micro-USD. The evaluator must establish independent task units, identical model/version/seed policy, budgets, evaluator, sandbox, dataset content, source revision, price table and other runtime controls. Matching reported fingerprints do not attest the actual run.

Two preselected objectives:

| Objective | Train screen | Holdout confirmation |
|---|---|---|
| `quality` | At least one improved task, zero observed regressions, aggregate token and cost inflation at most 10% | Same rules plus two-sided exact McNemar p < 0.05/family_size |
| `efficiency` | Identical task outcomes, aggregate token savings at least 5%, no aggregate monetary cost inflation | Same rules plus two-sided exact paired sign test p < 0.05/family_size with more token wins than losses |

These thresholds are conservative engineering defaults, not proven optimal. A no-regression sample is not a noninferiority guarantee for unseen tasks. Multiple testing correction requires a genuinely preregistered family; tasks must not be correlated pseudoreplicates. A failed/incomplete provider call must not be disguised as a cheap completed task. Fake-model results must not promote a live-model policy. Cost zero is allowed for genuinely free measured executions, not a placeholder for unknown cost.

### Durable policy registry (`gigaforge/policy_registry.py`)

SQLite WAL + immediate transactions store the experiment lifecycle and append-only policy history. Initial champion is explicitly provided. Register a plan before evaluation. A task ID ever assigned to holdout cannot be reassigned to any split in another experiment in this registry; previously used training IDs cannot become holdout. Training IDs may be reused for training. This intentionally strict v1 policy reserves holdout IDs even if a candidate fails training. Train submission is immutable after a valid report; holdout submission is allowed only after train approval, and can be accepted or rejected once. `trial` prints the arm manifest, exact tasks and real environment values. Promotion checks a successful holdout plus the expected current revision and the revision at which the experiment was registered. A stale challenger cannot be activated after another promotion or rollback. Rollback appends a new revision rather than deleting history. No automatic .env mutation. `run` applies the current genome to an explicitly supplied child process after checking the caller-provided environment fingerprint. It does not independently compute the fingerprint or attest benchmark evidence.

The registry enforces consistency inside a single trusted database; it cannot prevent an evaluator from accessing holdout data early, using aliases for the same task, creating another database, or forging reports. Keep holdout definitions and execution in an independent evaluation service or trusted process. Status exposes IDs, not secret holdout contents. No automatic LLM-driven mutation, contextual bandit training, policy canary or autonomous rollout in v1. The registry does not run the benchmark itself; the evaluator runs exact assigned tasks with the supplied environment. Built-in bench has a small fixture set; use a larger held-out suite for meaningful promotion. Reports with repeated attempts need a separately preregistered aggregation rule; v1 expects one binary outcome per independent task.

### Reproducible workflow

1. Save `champion.json`:

```json
{"react_engine":"langgraph","adaptive_react":"shadow","context_tools":"on"}
```

2. Enumerate candidates and initialize a registry with a real, independently computed SHA-256 environment manifest digest:

```bash
python -m gigaforge.evolution neighbors champion.json
python -m gigaforge.policy_registry experiments.sqlite init champion.json ENVIRONMENT_SHA256
```

3. Save `plan.json` with `champion`, `challenger` (one changed control), `train` (nonempty array of actual task IDs), `holdout` (at least 12 distinct task IDs), `environment_sha256`, `family_size` (e.g. 1), `objective` (`quality` or `efficiency`). Use real suite IDs, not dummy IDs. Register and obtain the two train arm manifests:

```bash
python -m gigaforge.evolution manifest plan.json
python -m gigaforge.policy_registry experiments.sqlite register plan.json
python -m gigaforge.policy_registry experiments.sqlite trial PLAN_ID train champion
python -m gigaforge.policy_registry experiments.sqlite trial PLAN_ID train challenger
```

4. Independent evaluator executes the two arms on exactly their train tasks. Each arm report has `manifest` exactly as supplied by `trial`, and `rows` consisting of `{ "name": "actual-task-id", "success": true, "tokens_total": 1234, "cost_micros": 56, "complete": true }` (illustrative values only). `cost_micros` uses the benchmark's micro-USD convention. Combine the two arm reports in an object with keys `champion` and `challenger` and submit:

```bash
python -m gigaforge.policy_registry experiments.sqlite train PLAN_ID train_reports.json
```

5. Only if `train_passed`, get the holdout trial manifests, run independently and submit a similarly structured `holdout_reports.json`:

```bash
python -m gigaforge.policy_registry experiments.sqlite trial PLAN_ID holdout champion
python -m gigaforge.policy_registry experiments.sqlite trial PLAN_ID holdout challenger
python -m gigaforge.policy_registry experiments.sqlite holdout PLAN_ID holdout_reports.json
python -m gigaforge.policy_registry experiments.sqlite status PLAN_ID
```

Pure reproducible gate (without registry lifecycle enforcement) accepts a combined object `{ "train": <train_reports>, "holdout": <holdout_reports> }`:

```bash
python -m gigaforge.evolution evaluate plan.json paired_reports.json
```

6. After reviewing evidence, promote or rollback explicitly:

```bash
python -m gigaforge.policy_registry experiments.sqlite promote PLAN_ID --expected-revision 0
python -m gigaforge.policy_registry experiments.sqlite current
python -m gigaforge.policy_registry experiments.sqlite run ENVIRONMENT_SHA256 -- python -m gigaforge.cli stack
python -m gigaforge.policy_registry experiments.sqlite rollback 0 --expected-revision 1
```

The last two revisions are examples for the first promotion only. Read the actual revision before operating. Use `run` for an explicit trusted command; the registry does not apply the active policy to unrelated processes automatically. If environment/source/dataset changes, use a fresh registered evaluation environment and new held-out tasks; do not copy previous benchmark evidence.

## Scheduler diagnostic

```bash
python -m gigaforge.native_bench --episodes 20 --transitions 20 --repeats 5 --out scheduler.json
```

Actual local report: `docs/forgeflow_scheduler_report.json`. Five timed batches of 20 episodes × 20 transitions, simple counter only, no LLM or filesystem tools, state parity checked. Excludes compilation/DB initialization. Native memory median ~0.556 ms per batch (~1.39 µs/transition); SQLite intent journal median ~230.669 ms per batch (~577 µs/transition). The journal has different semantics from a full state checkpointer and memory mode has no durability. These results are local diagnostic timing; no production speed/quality conclusion. Script optionally measures LangGraph with in-memory checkpointing if installed. LangGraph was unavailable here, so no reference timing was obtained. No claim ForgeFlow is faster than LangGraph.

## Verification and release policy

```bash
python -m pytest --confcutdir=tests/offline tests/offline -q
python -m compileall -q gigaforge tests/offline tests/test_native_react_integration.py
# Install real runtime dependencies first, then:
python -m pytest --noconftest tests/test_native_react_integration.py -q
python -m pytest -q
```

103 offline tests (69 previous + 34 new) cover reducers, terminal and budget boundaries, invalid transitions, cancellation, concurrent event streams, real SQLite intent persistence across process termination after a file side effect, duplicate-intent rejection, paired evidence validation, cost and token limits, train/holdout lifecycle, stale promotion, rollback, and subprocess environment application. Three new product/parity test scenarios are included, but not executed successfully: native integration attempt failed at import of `tree_sitter_python`; LangGraph is also absent. Installation attempt could not obtain Tree-sitter from the package source. No GigaChat credentials/live benchmark or SWE-bench run. Full integration suite remains unverified. Keep native experimental until the same scripted tool and model trajectories match, then run paired live end-to-end evaluations. No new required packages.

## Research context and next architecture

- LangGraph functional API / fault tolerance: https://langchain-ai.github.io/langgraph/how-tos/use-functional-api/ and https://github.com/langchain-ai/docs/blob/main/src/oss/langgraph/fault-tolerance.mdx — side effects and deterministic replay are distinct from scheduling; durability requires explicit idempotency/reconciliation.
- DSPy optimizers: https://github.com/stanfordnlp/dspy/blob/main/docs/docs/learn/optimization/optimizers.md — evaluation-guided optimization. EGEE is an independent, intentionally bounded engineering implementation, not a reproduction of these optimizers.

Next: move the shared ReAct node factory into a framework-neutral module, test true backend parity and deploy only after gates; design serializable execution envelopes with durable budget reservations, workspace snapshots, explicit action reconciliation and approval state. Then evaluate migration of Goal and fan-out separately (not a mechanical port of ReAct). Add contextual strategy selection trained on trusted train telemetry, independently evaluated against fixed policies, and measured scheduler/retrieval/portfolio ablations. Expand the benchmark suite and conduct held-out live tests before any SOTA claim.
