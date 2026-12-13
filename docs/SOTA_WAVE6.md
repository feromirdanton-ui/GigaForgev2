# Wave 6 — ForgeKernel v2: durable execution and resource admission

Built on Wave 5. This release adds two implemented and independently tested mechanisms, not a claim of frontier-model performance. The reference LangGraph backend remains the default. Goal and subagent orchestration still use LangGraph.

## 1. Atomic durable cursor

`gigaforge/native_runtime.py` now exposes `CheckpointJournal`, an opt-in extension of `IntentJournal`. Both backends use the same `execute()` scheduler, node functions and state reducers. In memory, there is no persistence. The original intent journal records hashes only; the new journal records the latest JSON state for every episode.

Protocol:

1. Create a unique episode with an immutable workflow identifier, initial state digest, start node and transition bound. The identifier must be versioned by the caller when node behavior, schema, reducers or dependencies change; the runtime additionally binds the set of node and state field names. This is not a hash of Python code or of the environment.
2. Before execution, acquire a SQLite `BEGIN IMMEDIATE` transaction, compare the expected cursor sequence/node/state hash, and insert a unique pending intent. Commit this transaction before invoking the node.
3. Execute once, reduce the delta, validate the route. In one SQLite transaction, update the cursor and mark the intent committed. The transaction rolls back both changes if either update fails.
4. Emit transition-completion events only after the commit. Node-level events may precede the commit. If the process crashes here, the saved state is the input for the next node, not an instruction to replay the prior one.
5. For recovery, verify contiguous history, input/output hash continuity, canonical latest state hash, workflow identity, original bound, initial state and current route. Refuse any pending intent (which may still be executing). Require an explicit `reconcile` callback returning `True` after the caller has checked/reconstructed external dependencies. Re-read the cursor via compare-and-swap before the next effect; a stale recoverer cannot execute a duplicate transition. A completed episode returns its saved result with no new node calls.

```python
import asyncio
from typing import TypedDict
from gigaforge.native_runtime import CheckpointJournal, Transition, END, execute

class State(TypedDict):
    counter: int

nodes = {"step": Transition(lambda s: {"counter": s["counter"] + 1},
                           lambda s: END if s["counter"] == 3 else "step")}

async def drive(resume=False):
    with CheckpointJournal("private-example.sqlite3") as journal:
        return await execute(nodes=nodes, schema=State, initial={"counter": 0},
                             start="step", max_transitions=3,
                             journal=journal, episode="example-001",
                             workflow_id="pure-counter/v1", resume=resume,
                             # Safe here only because the node is pure and has no
                             # external mutable collaborators. Real workflows
                             # must verify workspace, ledger, provider, guards, etc.
                             reconcile=(lambda state, node, seq: True) if resume else None)

print(asyncio.run(drive()))
# Later, in an explicit recovery process: asyncio.run(drive(resume=True))
```

This mechanism is intentionally **fail-closed**, not exactly-once delivery for external systems. A crash after an external side effect but before commit requires operator reconciliation and is not automatically replayed. A workflow with mutable resources requires the caller to validate/reconstruct them before recovery. The journal and all code accessing it are trusted; SHA-256 detects corruption/discontinuity, not adversarial rewriting of the whole DB. The reconciliation callback should be read-only/idempotent with respect to the external world and must prevent concurrent changes outside the runtime's control. It receives a copy of the saved state. Do not retry an uncertain episode under a new ID without reconciling its effects.

### Product integration

The existing native ReAct path accepts:

```dotenv
GIGAFORGE_REACT_ENGINE=native
GIGAFORGE_NATIVE_JOURNAL=.gigaforge/forgekernel-v2.sqlite3
GIGAFORGE_NATIVE_CHECKPOINTS=on
```

Use a new private DB, not an older world-readable journal. The default is `off` (hash-only journal if a journal path is supplied; memory if not). Native ReAct writes a checkpoint each committed node, but deliberately does **not** auto-resume: its runner, budgets, loop breaker, worktree and provider state still require product-level reconciliation. The product creates fresh episode IDs. The generic scheduler supports explicit resumption as shown above; the product currently supports capture/inspection only. `python -m gigaforge.native_runtime inspect path.sqlite3` shows metadata and transition status without displaying raw state; inspection is not itself a full integrity verification. The existing native integration scenario now checks checkpoint completion; full execution needs Tree-sitter grammar packages.

### Data handling

Checkpoint state contains raw task, messages and tool output. On POSIX a new file is created private (0600); existing non-regular or group/world-accessible files and sidecars are rejected. Use a private, trusted directory, and on Windows use user-only ACLs. This is not encryption, secure deletion, or protection against another privileged process. SQLite WAL/pages/backups may retain older state even though only the latest logical cursor is stored. Do not distribute or commit the database. Per-state serialized size is bounded at 2 MiB by default; an oversized initial state fails before effects, an oversized result leaves the intent pending. Total database growth across episodes is not yet capped; retention/compaction is a future task. The legacy journal cannot enter checkpoint episodes.

## 2. Durable Resource Envelope (DRE v1)

`gigaforge/resource_envelope.py` implements an immutable SQLite resource cap, atomic batch admission, unique claim IDs, pending claims and monotonic conservative charging for unverified usage. A transaction checks all existing claims before admitting a whole batch; a duplicate/over-cap batch commits none of its claims. Separate connections are serialized through `BEGIN IMMEDIATE`. Charges and reservations survive process termination. The generic API allows release of unused capacity only when a trusted caller explicitly certifies authoritative actual usage. That is a trust contract, not provider receipt validation.

Wave 3's `gigaforge.portfolio.run` now creates `resource-envelope.sqlite3` in its output directory and reserves every batch before launching candidate subprocesses. For pipeline reports, the charge is `max(reserved, valid reported actual)`; unknown reports and failed calls retain the full reservation, and a reported overrun reduces the remaining capacity. It never recycles reported savings. If the next whole batch cannot fit, no next worker starts and `stop_reason=resource_envelope_exhausted` is recorded. Accounting errors abort the run. `portfolio.json` exposes a snapshot with cap, charged, remaining, overdrawn and each claim; the SQLite file is the reservation record if the manifest lags due to a crash. `reported_tokens_sum` remains the previous metric for valid within-cap reports, not the conservative charge. Author journals are redirected to candidate-local paths if configured. Git copies are not hostile-code sandboxes.

This is scoped to one portfolio output directory, not global provider accounting. Reported usage is unverified and may undercount failed retries. An actual overrun is observed only after the worker reports it, and already-running workers cannot be unbilled. No claim is made that the provider's final invoice is bounded. The portfolio still uses fixed per-candidate limits; dynamic allocation/recycling requires authoritative receipts or a stronger provider-aware ledger. No automatic replay of interrupted portfolios is introduced.

## 3. Evaluation and reproducibility

Run independent tests:

```sh
python -m pytest --confcutdir=tests/offline tests/offline -q
python -m gigaforge.native_bench --out docs/forgekernel_scheduler_report.json
```

The `offline-kernel` CI job installs only pytest and runs the offline suite on Python 3.11–3.13; remote CI has not been run here. The full existing CI job remains intact. Local Python is 3.13.5. All 134 offline tests passed (31 additional tests versus Wave 5; 32.77 seconds in the recorded run). The benchmark uses five series of 20 episodes × 20 transitions (400 transitions per series). In this environment the median times per transition were 1.443 µs in memory, 621.458 µs for hash-only intents and 641.974 µs for checkpoints (about +3.3% over intent mode). Tiny synthetic counter state, not an agent or provider latency benchmark. The measurements vary by machine, storage, state size and workload; LangGraph is absent so no relative performance claim against it.

Tests exercise real Git/processes and SQLite, including process exit after a committed action and recovery of only the remaining suffix, failure after effect intent, concurrent recovery, corrupted hashes, transaction rollback injection, immutable transition bounds, private state files, cross-mode rejection, atomic concurrent budget claims, overrun blocking, and uncertain usage retention.

Product integration probe:

```sh
python -m pytest --noconftest tests/test_native_react_integration.py -q
```

Blocked here at import by `ModuleNotFoundError: tree_sitter_python`; LangGraph is also absent. No live GigaChat, SWE-bench, full regression suite, or reference performance comparison was executed. Do not change the default backend based on these results alone.

## 4. Architecture roadmap and decisions

- ForgeKernel: add a product-level reconciliation manifest for worktree identity, authoritative usage, tool/guard state and workflow version; then migrate Goal approval semantics and subagent scheduling with parity gates. Consider encrypted storage and retention policies.
- NeuroScheduler: use verified usage receipts to recycle only genuinely unused resource capacity; allocate by measured marginal gain and uncertainty. Keep controlled trials rather than deploy uncalibrated bandit policies.
- Cognitive Memory Fabric: record scoped evidence and counterexamples with environment/version invalidation.
- Evidence VM: link causal actions, artifacts, tests and usage with versioned provenance. Trust boundaries and independent evaluators remain explicit.
- EGEE: extend the experiment runner to evaluate runtime strategies with reproducible paired reports and external holdout. Promote only after quality/cost/latency gates, not simply microbenchmark wins.

Design references (not claims of novelty or parity): [Temporal durable execution](https://docs.temporal.io/durable-execution), [idempotency and durable execution](https://temporal.io/blog/idempotency-and-durable-execution), [SQLite transactions](https://sqlite.org/lang_transaction.html), [SQLite atomic commit](https://www.sqlite.org/atomiccommit.html). The implementation is a minimal local, evidence-first contract; it does not duplicate the capabilities of a distributed durable execution service.
