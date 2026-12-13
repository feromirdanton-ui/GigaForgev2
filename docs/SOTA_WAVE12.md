# Wave 12 — ForgeCollective v1

## Scope

Wave 12 continues the exact Wave 11 archive. The new mechanism is a **batch-local evidence blackboard**, not an unrestricted shared scratchpad, a new autonomous goal system, or a proof that a model is conscious. Its role is to improve coordinated perception across isolated production subagents and the parent workflow without mixing their histories or relaxing write permissions.

### Evidence protocol

`gigaforge.collective.Blackboard` is allocated by the native production fan-out for one batch (up to 32 children, isolated contexts, Git worktrees). The board's path scope is the union of explicitly assigned `focus_paths`, filtered to relative ASCII paths. Hidden, traversal, suspicious credential-name and noncanonical paths are excluded. This filter is conservative, not a comprehensive secret scanner or sandbox. When a child has no valid Git worktree it receives no publishing endpoint. Independent fan-outs have independent boards. The parent may inspect the most recent board within its run context after completion; the board is transient, not checkpointed or shared across runs.

Trusted host implementations of `read_range`, `search_context` and complete bounded `read_file` publish typed references: relative path, inclusive line interval and full SHA-256 of source bytes. No source body, scratchpad, natural-language conclusion or model instruction is stored in the board. Publication does not confer any read/write privilege. The publishing actor is determined by the host-issued endpoint, not by a model-supplied identity. Duplicate evidence is coalesced by source address, and peers are enumerated by batch-local slots.

Before exposing a reference, the recipient re-reads its **own** working copy through the bounded context loader, checks SHA-256 and line bounds, and excludes stale or unavailable references. Conflicting hashes for a path quarantine all references for that path for the rest of the batch. Votes cannot override that quarantine. Saturation disables all hints; changes to the board while constructing a snapshot cause hints to be suppressed for that snapshot. Snapshots are point-in-time observations, not transactional file locks. Source paths and hashes are still repository metadata and should be treated as potentially sensitive. Existing filesystem isolation is not a security sandbox.

| Bound | Value |
| --- | ---: |
| Children per board | 32 |
| Explicit shareable paths | 64 |
| Stored unique ranges | 128 |
| File size during recipient verification | 192 KiB |
| Distinct files checked per snapshot | 8 |
| Hints per frame | 4 |
| Lines per range | 200 |

### Distributed proprioception

The host tracks batch-local lifecycle (`pending`, `running`, `reported_ok`, `reported_failed`) and reported child usage, separately from independent acceptance. Runtime frames include the actor slot, aggregate child status, bounded source references, conflict/staleness indicators and reported resource totals. They never represent a successful child as an independently verified solution or a reported cost as live provider billing. A child only sees peer references matching its own source. A parent can inspect all locally matching references. Frames are ephemeral and subject to the existing body-frame character cap; optional collective metadata is dropped rather than invalidating an otherwise valid base frame.

The `SubAgentResult` contract now preserves tokens, calls, cost in micro-USD, per-phase usage and per-phase cost from the child pipeline. Both the native normalizer and LangGraph payload adapter preserve these fields. The parent accounts the phase records and only the unallocated remainder of the reported totals; missing/inconsistent reports are marked as degraded, not declared to be known zero. Child budget-overrun detection now has access to reported usage. This is report reconciliation, not provider-authoritative accounting, and does not implement a global atomic reservation across the standard task workflow. Unknown usage may still be undercounted. No result or independent acceptance policy is changed by a peer hint.

Fixed an associated worktree lifecycle bug: a failed Git worktree creation no longer triggers cleanup of an existing worktree owned by the same manager. Also preserve the worktree location for parentless isolated children. Non-Git copy fallback behavior remains legacy and does not participate in evidence sharing.

### Configuration

```dotenv
GIGAFORGE_REACT_ENGINE=native
GIGAFORGE_SUBAGENT_ENGINE=native
GIGAFORGE_COGNITIVE_BODY=active
GIGAFORGE_COLLECTIVE=active
```

`GIGAFORGE_COLLECTIVE=off` (default) does not allocate a board; `shadow` collects metadata and reports observations without inserting them into the model frame; `active` inserts locally validated metadata when the cognitive body is also active. If the cognitive body is off, there is no per-call collective frame. Native production fan-out is the implemented board allocator. LangGraph fan-out and the separate A2A runner do not allocate a board; the shared ReAct node accepts an endpoint if one was supplied. The ledger contract correction is unconditional. No new required dependencies.

### Verification and reproducible microbenchmark

```sh
python -m pytest --confcutdir=tests/offline tests/offline -q
python -m pytest --noconftest tests/test_collective_integration.py tests/test_forgefusion_integration.py tests/test_native_react_integration.py tests/test_homeostasis_integration.py tests/test_parallel_tools.py tests/offline/test_collective.py tests/offline/test_cognitive_body.py tests/offline/test_homeostasis.py -q
python scripts/evaluate_collective.py --iterations 1000 --out docs/collective_report.json
```

Full accumulated offline run: 271 passed in 136.24 s. The final targeted suite: 92 passed, 1 skipped (LangGraph unavailable); includes the collective offline tests and prior regression scenarios. Counts overlap and must not be added. The full offline run completed before the final targeted changes to usage reconciliation and integration tests; all affected collective/body and native integration scenarios were rerun in the final targeted suite. New integration tests use actual isolated Git worktrees, host tools and a scripted native ReAct provider; they exercise the active/shadow/off wire contract, local mutation, phase ledger reconciliation, LangGraph payload serialization (without the graph runtime), context isolation behavior, and preservation of an existing worktree. This is not a live GigaChat experiment.

`docs/collective_report.json` reports 1,000 snapshot measurements per scenario on eight synthetic source files of 8,280 bytes each. Locally matched evidence returns up to four references at a median 263.297 µs; eight stale files return zero references at 535.527 µs; eight conflicted paths return zero references at 3.906 µs. An active frame with four hints adds 1,168 characters (~390 tokens using the rough characters/3 estimate). These values exclude actual model/network latency, provider tokenization, and task-quality effects. The metadata overhead may outweigh any savings; the feature remains opt-in pending controlled live evaluation.

### Research context and future work

A classical blackboard architecture allows specialized workers to coordinate through shared information rather than a full broadcast of all transcripts. Recent work on LLM blackboards motivates the approach, but does not establish results for this harness. ForgeCollective deliberately differs by using only locally revalidated source addresses and host telemetry rather than unrestricted agent-generated statements.

- Google Research, *Blackboard Multi-Agent Systems for Information Discovery in Data Science*: https://research.google/pubs/blackboard-multi-agent-systems-for-information-discovery-in-data-science/

Next research directions: typed claims with independent verification and causal lineage; explicit dependency/task graph coordination; predictive action contracts comparing intended effects with observed effects; durable, scoped evidence events; unified admission/ledger across standard task and portfolio workflows; native Goal migration only after real parity tests. These are not delivered in v1. Live GigaChat and full LangGraph parity remain unverified. No benchmark superiority or SOTA status is claimed.
