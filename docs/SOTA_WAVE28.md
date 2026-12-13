# Wave 28 — ForgeSymbiosis: evidence-gated collective execution

## Scope and compatibility

Wave 27 completion dependencies can now carry explicit source-observation
requirements. The new mechanism is opt-in **per assignment** through the
existing native production `SubAgentSpec` / `TaskPipeline.fan_out` interface.
Completion-only and independent assignments retain their existing scheduling
semantics. No new package, environment flag, LLM invocation, engine, or EGEE
locus is introduced. LangGraph, A2A and `spawn_one` reject evidence-dependent
assignments rather than silently dropping their contracts. The JSON-safe
subagent codec preserves each contract.

This is an observed-source **admission condition**, not an assertion that the
predecessor's conclusions are correct, a causal proof, or a full acceptance
receipt. A trusted caller explicitly selects the producer and required source
range. No model-generated `ok` or summary can satisfy it on its own.

## Contract

`EvidenceRequirement(producer, path, start, end)` specifies a named **direct**
prerequisite, a shareable relative path and an inclusive, 1-based line range.
The producer must also be listed in `depends_on`, and both assignments must
include the path in their `focus_paths`. Up to four requirements per consumer;
all must pass. Duplicate requirements, invalid addresses, secret-like/hidden
paths, ranges longer than 200 lines, absent edges, unsupported modes and
oversized collective path scopes are rejected. Existing Conductor constraints
still apply (2–32 agents, isolated Git worktrees, pinned clean base, declared
positive token budgets, valid DAG). The collective board is bounded to 64
shareable paths and 128 distinct ranges. The ordinary 192 KiB per-file limit
for recipient evidence checks is retained. A plan with a requirement needs
`GIGAFORGE_COLLECTIVE=active`; shadow/off are not sufficient for enforcement.

## Two-stage admission

1. The coordinator waits for every declared prerequisite to complete with
   explicit success and consistent usage within its allocation. It asks the
   existing batch-local Blackboard to resolve each required observation.
   The named successful producer must have published one range covering the
   entire requested interval (not a union of separately observed fragments).
   The narrowest covering range is chosen deterministically. All successful
   ancestors are considered for conflict detection: conflicting observed
   versions of a required path, or a saturated board, refuse admission.
   Other branches cannot substitute for the named producer. The coordinator
   skips a missing/conflicting requirement **before creating a worktree**.
2. After creating the recipient's isolated worktree from the pinned base,
   before the child callback is invoked, the worker re-resolves the evidence
   and reads each required file with the existing bounded source loader.
   The whole-file SHA-256 and line boundaries must match the published range.
   The board is checked again after the reads. A changed, missing, oversized,
   unsafe, or incompatible file blocks the callback. In particular, a change
   observed in the predecessor's private worktree is not implicitly transferred
   into the recipient. This check can require creating a worktree even when
   the child is then rejected.
3. The confirmed covering ranges receive priority in the existing collective
   hint snapshot. The usual freshness, scope, epoch and size checks still apply.
   To expose hints to the model, enable `GIGAFORGE_COGNITIVE_BODY=active` as
   before. Hints can still be suppressed by context limits, saturation, changed
   epochs or later file changes. Admission is not a guarantee of injection in
   every future message. The normal child result's reserved
   `metrics['conductor_evidence']` field records producer slots, paths, line
   bounds and SHA-256 of the host-confirmed ranges. Child-supplied values of
   this reserved field are discarded; this field records **admission**, not
   subsequent success or current validity. Exceptional callbacks may return
   without this normal-result metadata.
4. A rejected child returns the existing `not_started` status, explicit zero
   reported child calls/tokens, and a reason; descendants are blocked by the
   existing Conductor failure propagation. There is no model request or
   ForgeEnergetics reservation from a callback that was never invoked. The
   existing parent allowance preflight is unchanged; unspent allocations are
   not automatically recycled. In-flight unrelated branches are not cancelled.

The same `read_range`, `search_context` and eligible full-file observations
already publish host source ranges. A human/model statement about a range
cannot create a board entry. This protocol trusts the host tools and caller;
Python callbacks with direct access to the board are not adversarially sandboxed.
No code bodies, arbitrary model claims, patch application, or additional
write permissions cross the evidence boundary. Git worktrees are not OS
sandboxes. The fresh-read check is not atomic against concurrent filesystem
writers and does not guarantee validity after admission. The board remains
batch-local and in-memory.

## Usage

```dotenv
GIGAFORGE_RUNTIME_PROFILE=native
GIGAFORGE_COLLECTIVE=active
GIGAFORGE_COGNITIVE_BODY=active
```

```python
from gigaforge.core.contracts import SubAgentSpec, EvidenceRequirement

specs = [
    SubAgentSpec('inspect', 'Read lines 10–20 of src/inputs.py using read_range',
                 focus_paths=('src/inputs.py',), budget_tokens=3000),
    SubAgentSpec('followup', 'Investigate the input contract',
                 focus_paths=('src/inputs.py',), budget_tokens=4000,
                 depends_on=('inspect',),
                 requires_evidence=(EvidenceRequirement('inspect', 'src/inputs.py', 10, 20),)),
]
results = pipeline.fan_out(specs, parent_ctx=parent_ctx, parallel=True)
```

The caller owns the existing pipeline and context, and the repository must
contain the specified file/range. This returns child reports/diffs, not a merge.
Independent verification/acceptance is still required. A prerequisite that
reports success without the observation will not unlock the follow-up.

## Reproduction

```sh
python scripts/evaluate_symbiosis.py --iterations 5 \
  --out docs/forgesymbiosis_report.json
python -m pytest --confcutdir=tests/offline tests/offline -q
GIGAFORGE_RUNTIME_PROFILE=native python -m pytest --noconftest \
  tests/test_symbiosis_integration.py tests/test_conductor_integration.py \
  tests/test_collective_integration.py -q
```

The synthetic comparison runs two policies (completion-only and explicit
range requirement) in alternating order over four deliberately constructed
cases: a fresh covering observation, no observation, partial range, and
observation of private modified bytes. Five pairs per case = 20 pairs,
40 fan-out runs. Real Git worktrees, host `read_range`, SQLite and actual
GigaChat HTTP client code with an `httpx.MockTransport` are used. The child
callback issues one controlled generation request per invocation. Both
policies return the same scripted successful predecessor reports. In this
corpus, completion-only executes all 20 follow-ups; evidence-gating admits
exactly the five with a fresh covering range. Total requests 40 vs 25,
worktrees 40 vs 30 (stale observations require a recipient checkout for
validation), charged local allocation units 9280 vs 5800. See the JSON report
for timing and individual trials. No real LLM, provider billing, or benchmark
quality advantage is claimed. The completion-only control is the preserved
Wave 27 policy in the current implementation, not a separately executed
old binary.

## Remaining work

Hierarchical, durable per-actor energy partitions are **not implemented**.
ForgeEnergetics still reserves individual model requests in its shared
ledger; token allocations remain the existing batch-local preflight and
reporting limits. Also not implemented: automatic synthesis of requirement
contracts, automatic repair/retry of missing observations, deduplication of
semantic research across agents, duration-aware critical-path priorities,
durable collective checkpoint/recovery, full reference backend parity, and
live GigaChat/SWE-bench evaluation. Future work should keep the same production
runner and shared ledger, rather than duplicating their authority.
