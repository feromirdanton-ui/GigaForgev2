# Wave 16 — ForgeContinuity: reconciled native Goal recovery

## Scope

Wave 16 makes one safe subset of native Goal recovery operational rather than
adding a separate workflow. It retains the original input alongside the cursor
in the existing ForgeKernel journal. The retained input is inserted in the
same SQLite transaction as the initial cursor. The successful author transition
commits a workspace identity and reported usage in the same transaction as its
normal result. No LangGraph is needed for this path.

This is opt-in. The reference profile remains the default. It is not generic
exactly-once execution, a provider billing ledger, a filesystem snapshot, or a
sandbox. Goal publication still uses GoalWorkspace, not ForgeTransactions.

## Enable and resume

```dotenv
GIGAFORGE_RUNTIME_PROFILE=native
# GIGAFORGE_CONTINUITY_ID=<64 lowercase hexadecimal SHA-256 characters>
```

Set `GIGAFORGE_CONTINUITY_ID` **before the first run** to a digest of a trusted
local deployment manifest that pins the actual runtime version/configuration,
provider/model and verifier configuration, external dependencies and other
relevant state (including Git identity where relevant). Do not use a secret
as the identifier; do not generate a random value or reuse an old digest if
that configuration has changed. This is a caller attestation, not automatic
measurement or cryptographic authentication of those external components.
Keep the same configuration for recovery and ensure that the prior process
and its workers are stopped. No recovery is attempted automatically.

Example CLI flow (substitute your own objective, ID, budget and verification
settings; use the same verifier settings on both invocations):

```bash
gigaforge goal "Fix the failing validation" --goal-id validation-1 --budget 20000 --max-cycles 3
python -m gigaforge.native_runtime inspect .gigaforge/goals/validation-1.native.sqlite3
# Only after interruption, and only at the supported boundary:
gigaforge goal --resume validation-1
```

An explicit native resume restores the *original* inputs, cycle count, lifetime
budget, reported usage, file/symbol focus, and approval requirement. New CLI
numeric defaults or overrides are not used to enlarge the saved allowance.
Changing the objective or adding conversation context is rejected at an
unfinished boundary. A configured approval gate cannot be removed or added on
resume; the operator must keep its actual policy consistent with the attested
environment. Approval is obtained freshly after verification. A finite budget
is based on the reported counters, not a confirmed provider invoice. Missing,
malformed, negative, or explicitly degraded subagent usage reports block
continuation. A provider may still have charged additional unreported usage;
reconcile externally before authorizing a restart. Recovery preflight checks
for required dependencies without auto-installing them.

The native Goal API also reconstructs a missing/stale/corrupt GoalStore JSON
projection from a valid terminal cursor, without an author, verifier or
publication. In the Runtime API this does not require a configured model
provider. A terminal record describes the historical execution, not a claim
that the current destination is unchanged. For example, an edit after a
completed publication is preserved. The CLI may still initialize its runtime
before dispatch. The desktop recent-goal listing continues to conservatively
mark native entries non-resumable; use explicit CLI/API recovery, not GUI
resume. Earlier journals lacking opt-in retained inputs are not migrated.

## Recovery admission

Only the boundary after a **successful committed author**, with `verify` as
next node, is allowed to perform new work. The initial input and cursor are
validated against their canonical hashes, workflow ID, schema, bounds, and the
continuous sequence of committed intent hashes. No pending intent may exist.
The original workspace manifest and project directory must exist and belong to
the destination; the workspace is not recreated. The SHA-256 identity includes
the canonical paths, exact manifest bytes, staged tree and destination tree.
The tree fingerprint includes regular file contents, relative names, modes and
directory names/modes. Only root `.git` and `.gigaforge` are excluded; their
relevant external state must be attested by the caller. Reads are bounded to
128 MiB of file contents and 20,000 entries **per tree**, plus a bounded manifest.
Symlinks and special files in the included tree are unsupported. Large projects
or environments with `.venv`/`node_modules` may exceed the bounds; the fresh run
can still proceed, but its snapshot is unavailable and it cannot be resumed.
An unavailable snapshot produces a telemetry event, not an invented hash.

The snapshot is taken before the author transition commits, and checked before
recovery and again by the runtime reconciliation callback. The SQLite intent
compare-and-swap prevents two contenders from executing the same next node.
It does not lock the entire destination against other writers; the caller must
quiesce the environment. Filesystem reads are not atomic across the whole tree,
external effects are not exactly-once, and SHA-256 does not make the local DB
an authenticated audit log. Private checkpoint files contain task state and
may contain sensitive inputs; use a trusted local filesystem. POSIX private DB
permissions are enforced by CheckpointJournal; the DB is not encrypted.

| Cursor | Recovery behavior |
|---|---|
| Committed author; next verify; accepted; matching snapshot and usage | Resume at verify; obtain fresh verification and approval |
| Committed verify; next approve | Refuse (old verification not sufficient) |
| Committed approval; next publish | Refuse (do not reuse old approval) |
| Pending intent in any phase | Refuse; inspect external outcome |
| Terminal committed cursor | Rebuild historical projection only; no new execution |
| Missing/corrupt initial state, changed tree, changed environment identity, missing workspace | Refuse |

## Reproduction

```bash
python -m pytest --confcutdir=tests/offline tests/offline -q
GIGAFORGE_RUNTIME_PROFILE=native python -m pytest --noconftest \
  tests/test_continuity_integration.py tests/test_forgeunity_integration.py \
  tests/test_native_react_integration.py tests/test_forgefusion_integration.py \
  tests/test_goal_workspace.py tests/test_goal_workspace_isolation.py \
  tests/test_collective_integration.py tests/test_homeostasis_integration.py \
  tests/test_predictive_integration.py -q
```

Actual crash tests use `os._exit(73)` in a separate process after a committed
transition or during a pending verification. Tests exercise real local
workspaces and two competing recovery processes, with controlled author and
verifier doubles (no live model calls). The offline regression passed 316/316;
it began before the final Goal-only integration changes. The final combined
native integration passed 91 tests with one reference test skipped; includes
24 new continuity tests. The full product suite and remote CI were not run.
No live provider cost/quality improvement or SWE-bench claim is made.

## Remaining work

* Reverification and fresh authorization for additional recovery boundaries;
  explicit effect reconciliation for pending actions instead of blind retry.
* Transactional Git publication integration for Goal and subagent composition.
* A globally shared authoritative resource ledger with provider receipts.
* Cross-environment evaluation, full reference parity and package simplification.
