# Wave 15 — ForgeUnity: native runtime convergence

## Scope

Wave 15 reduces orchestration duplication rather than adding another agent. The
existing Goal author/verify/approve/publish nodes and routing are shared by the
reference LangGraph implementation and a native ForgeKernel adapter. The
reference profile stays the default. No LLM inference quality improvement is
claimed without paired live evaluations.

## Selecting the runtime

```dotenv
GIGAFORGE_RUNTIME_PROFILE=native
```

This selects `native` for ReAct, subagent fan-out and Goal. Explicit
`GIGAFORGE_REACT_ENGINE`, `GIGAFORGE_SUBAGENT_ENGINE`, or `GIGAFORGE_GOAL_ENGINE`
settings override their respective profile defaults. Remove/comment old explicit
`langgraph` overrides if you intend to run entirely natively. Invalid settings
are rejected; there is no silent fallback. `reference` selects LangGraph by
default. Mixed profiles still require the reference runtime if a component
selects it. The package metadata still installs LangGraph in a normal install;
the new native CI job installs the other project dependencies separately to
exercise the actual absence of LangGraph. No additional mandatory dependencies
were added.

## Goal state and effects

* Goal uses the existing typed `GoalState`, reducers, workflow nodes and
  verifier. The native adapter runs them through `native_runtime.execute` and
  `CheckpointJournal`, with a transition bound of `2 * max_cycles + 2`.
* A new native Goal claims its canonical journal path exclusively before
  executing any node; duplicate IDs are refused. The durable journal is outside
  the disposable workspace, under `.gigaforge/goals/<goal-id>.native.sqlite3`
  in the destination repository. Its state limit is 8 MiB. On POSIX, the
  database must be private (0600); it is not encrypted.
* GoalStore is a compatibility read model with an initial and terminal record;
  the journal tracks actual node commits. A pending intent is an unknown or
  in-flight outcome, not a license to retry. Completed records can be read
  again; unfinished native goals cannot yet be automatically resumed. A
  crash during initial journal provisioning may leave a claimed ID without a
  complete record. Do not remove the journal merely to retry that ID.
* Node calls remain synchronous where the original workflow is synchronous;
  the native adapter uses a private loop, including a separate thread if the
  calling thread already hosts an event loop. This is not a distributed
  scheduler or a nonblocking rewrite of the entire pipeline.
* Goal still publishes through GoalWorkspace, not through the separate
  ForgeTransactions Git-ref publisher. The new journal does not make arbitrary
  filesystem changes, tests or remote provider calls exactly-once.

## Shared fixes

The verification step binds changed-file contents to a fingerprint before and
after verification. Publication checks the fingerprint again. If a human edits
an approved diff, its changed paths are checked before restoring files, the
edited state is independently verified again, and stale verification cannot
be reused. Invalid approval decisions and cancellation fail closed. These
checks cover declared changed paths, not all transitive dependencies or a
hostile concurrent writer. Old reference checkpoints without the new verified
fingerprint may be refused at publication; do not bypass the check.

The runtime combines internal trace emission and caller event callbacks without
passing duplicate `emit` keyword arguments. Child Goals fork planner/reviewer
objects; ReAct forks clear the prior runner, run ID and factory while preserving
configuration. Custom strategies with nested mutable state should implement
`fork_for_runtime()`; the default shallow copy does not isolate arbitrary
nested mutable objects. The legacy class name `LangGraphBackend` remains for
compatibility, but chat selects and forwards its actual backend.

## Reproduction

```bash
python -m pytest --confcutdir=tests/offline tests/offline -q
GIGAFORGE_RUNTIME_PROFILE=native python -m pytest --noconftest \
  tests/test_forgeunity_integration.py tests/test_native_react_integration.py \
  tests/test_forgefusion_integration.py tests/test_goal_workspace.py \
  tests/test_goal_workspace_isolation.py tests/test_collective_integration.py \
  tests/test_homeostasis_integration.py tests/test_predictive_integration.py -q
GIGAFORGE_RUNTIME_PROFILE=native python -m gigaforge.cli --help
python -m gigaforge.native_runtime inspect .gigaforge/goals/<goal-id>.native.sqlite3
```

On Windows PowerShell, use `$env:GIGAFORGE_RUNTIME_PROFILE = 'native'` before
running the commands. Tests use controlled author/provider outputs and real
local workspace operations. They do not measure GigaChat resolution rates,
provider cost or production LangGraph parity. Structural verification still
requires the actual grammar packages where applicable. See the accompanying
`forgeunity_report.json` for measured test counts and known blockers.

## Next priorities

1. Reconcile native Goal checkpoints with immutable workspace/effect identities,
   including explicit operator review of uncertain external effects.
2. Unify publication with ForgeTransactions for Git-based projects while
   retaining explicit authorization and preserving user changes.
3. Bind each model request and child workflow to a shared resource envelope
   and evidence ledger; distinguish reported usage from authoritative usage.
4. Reduce packaging dependency and migrate the default only after paired
   evaluation; compare full tasks (not merely transition microbenchmarks).
