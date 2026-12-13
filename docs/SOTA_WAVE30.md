# Wave 30 — ForgeEquilibrium: completion-bound elastic energy delegation

## Scope

Wave 30 extends the existing ForgeEconomy ledger and native Conductor runner.
The aim is to retain the protection of initial per-actor quotas while avoiding
stranded unused capacity when a successful predecessor needs less than its
allocation and a dependent task needs more. No second resource authority,
model call, new engine, environment flag, or mandatory dependency is added.
The mechanism is opt-in by an explicit `SubAgentSpec.energy_max_units` ceiling.
It is not a learned value-of-computation policy, a billing limit, or general
runtime borrowing.

## Contract and scheduling

* `energy_units` is the positive initial allocation; `energy_max_units=0`
  keeps the allocation fixed. A nonzero maximum must be a strict integer at
  least as large as the initial allocation. A maximum above the initial quota
  requires at least one named direct prerequisite. The maximum is NOT another
  reservation. The existing all-or-none initial allocation, positive token
  budgets, clean pinned base, isolated native runner, and DAG validation remain
  mandatory. The codec preserves explicit ceilings; reference and A2A dispatch
  reject delegated assignments as before. `budget_tokens` is unchanged.
* The full initial batch is reserved before any child executes. If at least one
  maximum exceeds its initial allocation, the same allocation transaction
  records immutable maxima and a random batch identity for every grant in
  `energy_grant_limits_v1`. Existing fixed allocations remain compatible.
* A successfully completed predecessor with known, in-budget child usage may
  redirect unused capacity only to still-pending direct successors with an
  elastic ceiling and no known failed prerequisite. The coordinator does not
  enlarge a running task or an unrelated branch. Cancellation or an already
  closed parent admission suppresses transfer. If multiple recipients compete,
  descending longest remaining dependency path (number of edges, not measured
  duration) determines allocation order, with spawn index breaking ties. This
  priority applies to redistribution only, not worker dispatch. Multiple
  successful predecessors may increase a pending successor before it starts.
* The transfer itself verifies the donor has no pending, unknown or overdrawn
  attempt, the ledger is solvent, and every recipient is open, unused (no
  recorded attempt) and belongs to the same elastic batch. The trusted host
  supplies completion/edge semantics; the ledger enforces batch membership,
  state, recorded maxima and atomic accounting. The host API is not an
  adversarial security boundary. Nested delegation is still unsupported.
* Evidence admission is unchanged: a successor can receive additional held
  capacity before all its required witnesses are known; it still cannot run
  unless the existing Symbiosis gate succeeds. A later blocked successor seals
  its entire unused hold normally, returning it to the free global resource.
  This can temporarily strand capacity rather than optimally reroute it.
* The existing resource frame uses the newly recorded `scope.capacity` and
  `scope.remaining`. The model cannot change those numbers. `energy_quota`
  metrics describe actual sealed allocation; host-owned `energy_redistributed`
  lists recipient names and moved units on completion. Child-supplied values
  of these metrics are discarded. No new model-facing prompt is required.

## Atomic accounting and durability

Let `C` be ledger capacity, `A` charged model attempts, `H` the sum of unused
holds of open/frozen grants. The existing free resource is `max(0,C-A-H)`.
For a clean, normally completed donor with capacity `c_d` and charge `a_d`,
its unused hold is `U=c_d-a_d`. For each eligible recipient `j` in the
coordinator's order, with current cap `c_j` and preregistered maximum `m_j`,
transfer `x_j=min(U_remaining,m_j-c_j)` and decrement `U_remaining`.
The donor is sealed and each recipient cap increases by `x_j` in **one**
`BEGIN IMMEDIATE` transaction, including audit entries in `energy_transfers_v1`
(source, recipient, units, prior_cap, new_cap). Thus:

```
0 <= sum(x_j) <= U
A' = A
H' = H - U + sum(x_j) <= H
c_j' <= m_j
```

No charged unit is released and no free global unit is captured by this
operation. The undonated remainder becomes globally free. A competing global
request cannot take a transiently released hold because no such intermediate
state is committed. A previously transferred unit may later pass down another
edge after its new owner completes; summing transfer records counts movement,
not unique units consumed. The donor's closed cap remains historical, not an
additional commitment. Sealing an already closed/frozen donor is idempotent
and cannot repeat a transfer. Any write/audit error rolls back all changes.
A crash after commit retains recipient caps and audit entries. An unfinished
or frozen donor never donates. Late settlement never reopens a frozen donor.
Unknown charges remain charged; unused holds of failed or unknown-but-settled
branches may be released globally by the prior Wave 29 close policy, but are
not redirected along edges. Reported overruns remain possible and block
admission as in Wave 29. No automatic crash recovery of open/frozen grants or
DAG resumption is added.

The private database is a trusted host ledger. Do not mix executable releases,
edit the database or restore stale backups. Quiesce older processes before
upgrading. Legacy ledgers can create the new tables on their first elastic
allocation; a partially present redistribution schema refuses redistribution.
No database history compaction or OS sandbox is introduced. Grant operations
scan the existing claim/grant history. The predeclared graph, grants and
coordinator must remain under trusted host control. The individual token and
cost reports remain distinct from local allocation units and actual provider
billing. SDK/external process caveats remain.

## Usage

Configure a private ForgeEnergetics ledger and native profile using the Wave 29
instructions. Example with two explicit assignments, initial holds totaling
300000 units and a maximum of 260000 for the dependent:

```python
from gigaforge.core.contracts import SubAgentSpec

specs = [
    SubAgentSpec('research', 'Inspect the input contract',
                 budget_tokens=3000, energy_units=120000,
                 focus_paths=('src/inputs.py',)),
    SubAgentSpec('followup', 'Investigate the result and propose a fix',
                 budget_tokens=4000, energy_units=180000,
                 energy_max_units=260000,
                 depends_on=('research',), focus_paths=('src/inputs.py',)),
]
results = pipeline.fan_out(specs, parent_ctx=parent_ctx, parallel=True)
```

The actual existing pipeline and context must be provided. If research spends
50000 local units, its unused 70000 can increase followup's cap to 250000,
without changing the original total commitment. This is illustrative; do not
interpret these numbers as provider tokens or recommended spending levels.
Use `python -m gigaforge.energetics inspect <path> --id <identity>` for the
global ledger summary and child `energy_quota` / `energy_redistributed` metrics
for the realized allocation. The audit table is available for trusted local
read-only diagnostics; grant keys are not model-facing.

## Reproduction and measured result

```sh
python scripts/evaluate_equilibrium.py --iterations 10 --out docs/forgeequilibrium_report.json
python -m pytest --confcutdir=tests/offline tests/offline -q
GIGAFORGE_RUNTIME_PROFILE=native python -m pytest --noconftest \
  tests/test_equilibrium_integration.py tests/test_economy_integration.py \
  tests/test_conductor_integration.py tests/test_symbiosis_integration.py \
  tests/test_energetics_integration.py -q
```

40 matched triplets (10 per constructed workload), 120 runs, rotating arm
order. Each arm uses real Git worktrees, actual HTTP client code with
`httpx.MockTransport`, SQLite, and the same two-node completion graph.
Global capacity 928 units = four 232-unit requests. Fixed/elastic initial
caps 464 each; elastic successor maximum 696. Shared and fixed controls are
preserved policies in the Wave 30 runtime, not separately executed binaries.

| Workload (attempt demand / required) | Shared | Fixed | Elastic |
| --- | ---: | ---: | ---: |
| Balanced (2/2, 2/2) | 10/10 | 10/10 | 10/10 |
| Greedy predecessor (4/2, 2/2) | 0/10 | 10/10 | 10/10 |
| Asymmetric successor (1/1, 3/3) | 10/10 | 0/10 | 10/10 |
| Root-heavy (3/3, 1/1) | 10/10 | 0/10 | 0/10 |
| Total completed pairs | 30/40 | 20/40 | 30/40 |

Elastic redistributes 2320 units in the asymmetric workload. Compared with
fixed allocation, this permits ten more pairs to complete, using ten more
requests (2320 more charged units). Compared with shared allocation, elastic
helps the greedy case but loses the root-heavy case. There is no universal
dominance, no demonstrated reduction in actual model cost, and no claim of
live performance improvement. The fourth workload was added specifically to
show the limitation of completion-bound transfers. Timing and per-run details
are in the JSON report; results measure local workload execution only.

New checks cover strict ceiling and codec validation, multi-process replay
and transfer/global-request races, process exit after commit, audit rollback,
random comparison against an independent accounting model, cascade accounting,
unknown/pending/overdraw refusal, real native ReAct resource-frame changes,
parallel join aggregation, evidence-gate preservation and structural priority.
Full or targeted regression outcomes are recorded in the test report. CI adds
the new integration file. No real GigaChat credentials or SWE-bench results
are provided; LangGraph and Tree-sitter are unavailable in the test environment.

## Next priorities

Safe, explicitly bounded expansion of a *running* root from a pre-reserved
batch contingency pool would address the new counterexample without spending
another actor's guaranteed quota. A reliable estimate of marginal value needs
actual matched outcome data, not merely an unweighted path length. Other open
items: evidence-conditioned reallocation after a rejected successor, measured
critical path scheduling, recursive delegation, durable collective recovery,
and real ForgeApex/EGEE experiments. These are not implemented in Wave 30.
