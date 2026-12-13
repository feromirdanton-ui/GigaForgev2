# Wave 29 — ForgeEconomy: durable delegated energy quotas

## Scope

Wave 29 adds one level of explicit resource delegation to the **existing**
ForgeEnergetics SQLite ledger and native Conductor/Symbiosis production runner.
It is opt-in via `SubAgentSpec.energy_units`. The field is independent of
`budget_tokens`: the latter is the existing token allocation/report contract;
energy units are a local admission quantity (serialized UTF-8 request bytes,
explicit output-token ceiling and fixed overhead). Neither constitutes a
provider billing guarantee. No new dependencies, runtime engine, model calls,
or automatic selection of agent quotas are introduced.

## Accounting invariant

Let `C` be the immutable ledger capacity, `A` the sum of charged model claims,
`c_i` the cap of grant `i`, and `a_i` the sum of its charged claims. An open or
frozen grant holds `max(0, c_i - a_i)` units. A closed grant holds zero.

`H = sum(held_i)`; `free = max(0, C - A - H)`.

* Allocating a batch requires `A + H + sum(new_caps) <= C`. The entire batch
  succeeds or none is committed. A normal unscoped attempt requires
  `A + H + request <= C`.
* A scoped attempt requires an open grant, sufficient grant capacity and
  `A + H <= C`. It moves part of the unused hold to a normal pending claim;
  the global commitment is unchanged. Claim creation and the mapping to the
  grant are in the same `BEGIN IMMEDIATE` transaction. No resource is counted
  twice. All writers use the same SQLite transaction domain.
* Settlement uses the original ResourceEnvelope rule: the charge is at least
  the reservation, and can increase to a larger reported actual usage. A
  larger upstream report can exceed a grant or the global capacity; this is
  detected, not hidden. If global commitments exceed capacity, no more scoped
  or unscoped attempts are admitted until accounting permits them. An
  individual overdraw remains a failure of that grant even if global capacity
  is available. Unknown actual usage retains the initial charge.
* Closing a grant prevents all further reservations using it. If no claim is
  pending, only unused capacity is returned. If a claim is pending, the grant
  becomes `frozen` and retains its unused hold. A late settlement is allowed
  for the already-recorded claim but never reopens or automatically closes
  the frozen grant. A hard process crash before sealing leaves grants open
  and reserved; no automatic recovery or reuse is implemented.

The global summary retains `charged` as the sum of model claims. `remaining`
now denotes free **uncommitted** units, and `overdrawn` includes held capacity.
When any grants exist, the summary additionally reports `delegated_held` and
counts of open, closed and frozen grants. A scoped call also includes a `scope`
summary (capacity, charged, status, remaining, overdrawn, pending and unknown
attempt counts). If global commitments are overdrawn, its available remaining
is zero. Scope identifiers, paths and request bodies are absent from this
model-facing frame. `scope.remaining` can legitimately be positive while
`remaining` is zero. It is advisory telemetry; only the atomic transport gate
can authorize a new request. An in-flight request may settle after the frame
or report was generated.

## Integration and lifecycle

* `energy_units=0` is the backwards-compatible default. If any assignment
  requests a positive quota, every assignment in that fan-out must do so.
  The existing strict typed native Conductor plan validation applies, including
  2–32 agents, isolated contexts and worktrees, a clean pinned Git base and
  positive token allocations. Quota-only plans can have zero dependency edges.
  The normal codec preserves this explicit field; reference and A2A dispatch
  reject the contract rather than dropping it. Native ReAct is required for
  delegated plans. `spawn_one` is not a delegation API.
* The full batch is reserved before any child worktree is created. The host
  binds an immutable ledger identity and grant key around each child callback
  using a context variable, not child prompt text, shared mutable environment
  or reported usage. The existing transport `model_attempt` checks the bound
  ledger identity and reserves in the current scope for each actual attempt,
  including retries. The ordinary global reservation path respects holds.
* Stock thread boundaries in the core DAG (including waves and node timeouts),
  WaveScheduler, sectional generation, private native Goal loop and the
  reentrant sync/async bridge explicitly preserve the scope. Python's standard
  asyncio task/loop submission propagation covers the other native async
  path. A late cooperative worker cannot reserve after sealing. Untrusted
  arbitrary Python, custom threads, subprocesses or external provider calls
  are not sandboxed or automatically scoped; only trusted production callback
  and metered transport paths are supported. Nested fan-out inside a scope
  is explicitly refused rather than silently bypassing the quota.
* In the ready queue, every completed or skipped branch is sealed before its
  result can release a successor. `metrics['energy_quota']` is host-owned
  settlement telemetry, not a child claim. Pending, unknown or overdrawn
  attempts invalidate a reported successful delegated outcome. The collective
  board finalizes that outcome only after the durable check. A missing required
  observation or failed prerequisite skips the callback and closes its unused
  quota. The outer cleanup also seals all grants, including on exceptions.
  A sealing error aborts the plan; it never silently treats a grant as free.

## Compatibility and operational boundaries

Use one current harness version for every writer of the configured ledger.
The grant tables are created atomically on the first successful delegation;
existing claims, capacity and ledger identity are unchanged. Legacy databases
without grant tables continue to work. A partially present grant schema fails
closed. **Earlier executable releases must not write a delegated ledger**:
their reserve path does not know about held capacity. This is a trusted host
ledger, not an adversarial database security boundary. Do not mix releases,
edit the database manually, restore stale copies, or bypass the built-in
metered clients. Before deployment quiesce older processes. Frozen/open grants
remain diagnostic obligations after an interruption; no operator-facing grant
reclamation, nested hierarchy, dynamic transfer, learned scheduling or DAG
resumption has been implemented. Retain the ledger and use a new budget only
with explicit operator authorization. SQLite accounting scans stored claims
and grants; history is not compacted in this wave. Git worktrees are not OS
sandboxes. Existing provider caveats (SDK-internal retries, external billing)
continue to apply.

## Usage

Initialize a private ledger outside the repository if needed:

```sh
mkdir -p "$HOME/.gigaforge-private"
chmod 700 "$HOME/.gigaforge-private"
python -m gigaforge.energetics init "$HOME/.gigaforge-private/energy.sqlite3" --cap 2000000
```

Set the returned absolute path and random identity in the runtime environment:

```dotenv
GIGAFORGE_RUNTIME_PROFILE=native
GIGAFORGE_COGNITIVE_BODY=active
GIGAFORGE_COLLECTIVE=active
# GIGAFORGE_ENERGY_LEDGER=<absolute private ledger path>
# GIGAFORGE_ENERGY_ID=<identity from init>
```

Remove old explicit engine overrides that conflict with the native profile.
Use the existing native pipeline API with separately selected allocations:

```python
from gigaforge.core.contracts import SubAgentSpec

specs = [
    SubAgentSpec('research', 'Inspect the input contract',
                 budget_tokens=3000, energy_units=120000,
                 focus_paths=('src/inputs.py',)),
    SubAgentSpec('followup', 'Investigate the result and propose a fix',
                 budget_tokens=4000, energy_units=180000,
                 depends_on=('research',), focus_paths=('src/inputs.py',)),
]
results = pipeline.fan_out(specs, parent_ctx=parent_ctx, parallel=True)
```

These are illustrative caps, not recommended provider token budgets. The
existing pipeline and parent context must be supplied by the caller. Quotas
can be combined with `requires_evidence`; no predecessor patch is implicitly
applied. Individual grants cannot borrow unused units from another grant in
this version. Use the existing ledger inspector to see global commitments:

```sh
python -m gigaforge.energetics inspect /absolute/path/energy.sqlite3 --id <ledger-id>
```

## Evaluation and reproducibility

```sh
python scripts/evaluate_economy.py --iterations 10 --out docs/forgeeconomy_report.json
python -m pytest --confcutdir=tests/offline tests/offline -q
GIGAFORGE_RUNTIME_PROFILE=native python -m pytest --noconftest \
  tests/test_economy_integration.py tests/test_energetics_integration.py \
  tests/test_conductor_integration.py tests/test_symbiosis_integration.py -q
```

Thirty pairs (10 per constructed workload), identical two-node completion DAG,
real worktrees, local SQLite and stock HTTP transport using `httpx.MockTransport`.
Global capacity 928 units (four 232-unit attempts); delegated caps 464 units per
agent. In the balanced workload both policies complete 10/10 batches with 40
requests. In the greedy workload the first callback attempts four requests but
requires only two; the shared policy completes 0/10 batches, delegated 10/10,
both with 40 requests and 9280 charged units. In the asymmetric workload the
first requires one request and the second requires three; shared completes
10/10 batches, equal delegated quotas complete 0/10 (30 vs 40 requests, 6960 vs
9280 charged units). Across all three selected workloads neither dominates.
The delegated mode is slower locally in this small corpus, including the cost
of quota allocation/sealing. See the JSON for exact timing and per-trial rows.
No claim is made about live quality, token savings, or actual API charges.

New checks include actual multiprocess allocation races and mixed reservation
races, hard process exit, frozen and late-settled grants, random state-machine
comparison against an independent accounting model, actual native ReAct frame
updates, scope propagation across real DAG worker threads and the sync bridge,
parallel siblings, failed evidence admission, overrun/unknown usage rejection,
and a pending transport call at branch completion. Native CI includes the new
integration file. Full test results and exclusions are recorded separately.

Future priorities: explicit safe resizing of an open grant from released
capacity, critical-path prioritization with measured costs, and durable
collective recovery. No automatic transfers or grant reuse on crash yet.
