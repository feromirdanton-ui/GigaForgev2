# Wave 17 — ForgeEnergetics

## Scope

An opt-in process-shared **chat admission** ledger, built on the existing
SQLite `ResourceEnvelope` reservation and settlement rules (Wave 6). This is
not a provider invoice, a tokenizer, an authoritative dollar budget or a new
per-task phase budget. Existing local task/phase and portfolio caps remain in
place. Use separate files for portfolio envelopes and this ledger.

The local reservation for a single attempt is the UTF-8 byte length of the
canonical JSON request object (including functions/structured-output schema),
plus a positive output token ceiling and 64 units of fixed overhead. This is a
conservative engineering policy in *local allocation units*, not a proven
upper bound on tokenization or billing. A report can only increase the charge:
`charged = max(reserved, valid reported total)`; no apparent saving is recycled.
The largest valid total or sum of the prompt/completion counters observed in a
single attempt is used. Invalid/estimated/absent usage does not free capacity.

The cap is immutable through the API. A claim is committed before the provider
call, and settled afterwards. A crash leaves a pending claim; a timeout or
explicit cancellation/close with no usage leaves an unknown claim. Both retain
the entire reservation. A reported overrun can exhaust the ledger but cannot
undo attempts already admitted. No automatic claim expiry, retries of unknown
side effects, authoritative refunds or ledger resets are provided.

## Setup

Create a private directory on a trusted local filesystem outside the agent's
writable workspace (preferably outside the project). On POSIX, the DB must be
private (0600); on Windows, the operator must enforce ACLs.

```bash
mkdir -p "$HOME/.gigaforge-private"
chmod 700 "$HOME/.gigaforge-private"
python -m gigaforge.energetics init "$HOME/.gigaforge-private/energy.sqlite3" --cap 2000000
```

The command returns `GIGAFORGE_ENERGY_LEDGER` (absolute path) and
`GIGAFORGE_ENERGY_ID` (random 32 lowercase hex characters), along with the
initial allocation counters. Set both variables in the process environment or
.env before constructing the runtime; use the same path and identity for all
cooperating processes. Both absent means off. Partial configuration fails closed.
The example cap is a choice, not a recommendation for actual token expenditure.

```dotenv
GIGAFORGE_RUNTIME_PROFILE=native
GIGAFORGE_COGNITIVE_BODY=active
# Use the actual path and ID printed by init:
# GIGAFORGE_ENERGY_LEDGER=/absolute/private/energy.sqlite3
# GIGAFORGE_ENERGY_ID=<printed identity>
```

The ledger is never implicitly initialized by a client. Missing, replaced,
corrupt or wrong-identity databases cause admission failure. A client pins its
configuration at construction; a configuration change requires rebuilding the
runtime. Reinitialization at an existing path is refused. Inspect with:

```bash
python -m gigaforge.energetics inspect /absolute/private/energy.sqlite3 --id <printed-id>
```

## Integration

| Path | Admission boundary |
|---|---|
| Async legacy GigaChat HTTP | Each chat POST, including retry and auth retry |
| Async legacy GigaChat SSE | Each stream opening attempt; no retry after emitted chunks |
| GigaChat SDK | Each owned SDK chat or stream invocation, configured without SDK retries |
| OpenAI-compatible | Each non-streaming chat POST; response_format propagated |
| Older synchronous GigaChat client | Each POST including corrective function-call requests, stream settled on close |
| Native Goal recovery | Configured continuity identity includes ledger identity and verifies ledger availability |
| ReAct and phase frames | Latest bounded aggregate; no DB path, IDs, prompts or raw claims |

Runtime composition refuses custom provider implementations when the shared
ledger is enabled. Built-in HTTP chat transports disable automatic redirects
in the enabled mode. The official SDK is absent in this test environment; its
adapter and retry ownership were tested with controlled SDK doubles, not an
installed live SDK. SDK-owned internal HTTP behavior is not independently
attested. Uncontrolled injected transports can hide side effects; use stock
transports for operational enforcement.

The ledger covers generation, not OAuth, model listing, token-counting or other
network traffic. The SDK embeddings API explicitly refuses operation when the
chat ledger is enabled rather than silently bypassing it. External programs,
plugins invoked outside the composition root, sandbox/REPL subprocesses and
arbitrary HTTP calls are not mediated. This is not a security sandbox. SQLite
serialization applies only to cooperating processes sharing one local database.
The DB is not encrypted or authenticated, and trusted local operators can
modify it. Do not copy/restore an older DB as a budget reset. SQLite operations
are synchronous and scan existing claims; heavy contention or long histories
can increase latency. No cap on wall time, concurrency, money, or per-model
cost, hierarchical delegation or verified provider refunds is implemented.

## Reproduction

```bash
python -m pytest --confcutdir=tests/offline tests/offline -q
GIGAFORGE_RUNTIME_PROFILE=native python -m pytest --noconftest \
  tests/test_continuity_integration.py tests/test_forgeunity_integration.py \
  tests/test_native_react_integration.py tests/test_forgefusion_integration.py \
  tests/test_goal_workspace.py tests/test_goal_workspace_isolation.py \
  tests/test_collective_integration.py tests/test_homeostasis_integration.py \
  tests/test_predictive_integration.py tests/test_energetics_integration.py -q
python scripts/evaluate_energetics.py --iterations 300 --out docs/forgeenergetics_report.json
```

20 new stdlib/offline test cases and 16 transport/runtime integration cases.
The old offline suite passed 316/316 separately before final integration
changes; the targeted offline suite (including previous resource and body
invariants) passed 43/43. The final combined native integration passed 107
tests with one reference test skipped (LangGraph absent); the 16 new integration
cases are included in those 107. The new scenarios include real five-process admission
competition (two allowed), actual process termination with a durable pending
claim, a native ReAct trajectory with real HTTP client and mock transport,
concurrent HTTP requests, interrupted SSE, SDK doubles, and ledger identity
binding for Goal. The benchmark is local only: 300 reserve+settle pairs,
synthetic 4096-character prompt, 4769 allocation units per attempt, no model
inference, report of 100 tokens per attempt. All 300 reserves were retained and
the 301st request was denied. See the JSON for timing. No live GigaChat,
SWE-bench, full product suite or remote CI results are asserted.

## Next priority

Consolidate the verified publication path with Goal, then perform real paired
end-to-end quality/cost evaluations before changing the reference defaults.
Replace duplicate admission paths only after their equivalence is measured.
