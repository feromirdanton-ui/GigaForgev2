# Wave 27 — ForgeConductor: dependency-aware collective execution

## Scope

Native production `SubAgentRunner.spawn` now accepts explicitly dependent
`SubAgentSpec` assignments through its existing `TaskPipeline.fan_out` and
`run_subagents` interfaces. It preserves legacy independent fan-out when all
`depends_on` tuples are empty. This is completion scheduling for independent
Git worktrees, **not** a pipeline of automatically applied predecessor patches.
There is no new LLM call, engine, mandatory package, environment flag or EGEE
locus. The existing native backend must be selected. A2A and LangGraph entry
points reject dependent assignments instead of ignoring their edges.

## Admission and execution

- A dependent plan contains 2–32 typed assignments, unique names and worktree
  identities, existing dependency names, no duplicate edges and no cycles.
  Forward references are allowed. Every child has an explicit positive integer
  `budget_tokens`; the sum must fit in signed 64-bit units. If `parent_ctx`
  supplies a positive `extras['budget_tokens']`, its current `state.total_tokens()`
  must be available and the sum of child allocations must fit in the remaining
  declared parent allowance. Validation occurs before creation of worktrees.
- The production runner requires isolated contexts and actual Git worktrees.
  It checks the root with `git status --porcelain=v1 --untracked-files=all`, pins
  the current HEAD commit and creates each admitted worktree from that commit.
  Dirty tracked or nonignored untracked state is rejected; ignored files are
  not copied. This is Git's clean-checkout notion, not a byte-for-byte atomic
  snapshot of all runtime dependencies. The parent can move after admission;
  the children still use the pinned commit. No automatic publication follows.
- A single coordinator maintains pending, running and terminal slots. Ready
  tasks enter the existing bounded thread pool as soon as a slot frees up;
  no topological-layer barrier. Tie order is declaration order for currently
  ready slots. Return results in original declaration order, irrespective of
  completion order. `parallel=False` restricts the pool to one worker.
- A dependent waits until every direct prerequisite has returned explicit
  success and consistent reported usage within its declared token allocation.
  Failed prerequisites block descendants transitively, without running their
  callbacks or creating their worktrees. For a finite parent allocation,
  unconfirmed or excessive usage closes further admission even in independent
  branches. Already running tasks are not forcibly interrupted. Parent
  cancellation/deadline is checked before scheduling and again before child
  execution. A child known not to have started reports zero use; an exception
  after invocation does not imply known zero use. No automatic retry.
- `SubAgentRunner` retains ownership of worktree lifecycle and cleanup. The
  scheduled path never uses the non-Git directory-copy fallback. A failed create
  cannot remove another owned worktree. Cleanup is attempted in `finally`.
- The `subagents.conductor` trace records the pinned base, edge count, declared
  allocation, parent remaining allowance and count of skipped assignments.

## Collective evidence

With `GIGAFORGE_COLLECTIVE=active`, the existing batch-local Blackboard is
scoped for a dependent plan: a child receives ranges only from completed
successful direct or transitive prerequisites. The parent may receive ranges
from all successful branches. Range conflicts within this eligible set are
quarantined. Each range is checked against the recipient's current file bytes
and line boundaries. A sibling's provisional results are not exposed to the
dependent branch. Source bodies, transcripts, proposed patches, permissions
and automatic acceptance decisions do not cross this boundary. The original
bounded hints and epoch invalidation still apply. `shadow` computes without
injecting the hints into model messages; `off` disables evidence sharing.
Model-facing hints additionally require `GIGAFORGE_COGNITIVE_BODY=active`.

Completion edges are not requirements for any specific observation: a child
can report success without producing a range. A surviving range is a navigation
hint, not a semantic verification receipt. Dependencies must be specified by
trusted caller code; they are not inferred from paths or generated automatically
by ReAct or the product's ordinary `_subagent_diff` decomposition.

## Usage

Select `GIGAFORGE_RUNTIME_PROFILE=native` and (optionally)
`GIGAFORGE_COLLECTIVE=active` and `GIGAFORGE_COGNITIVE_BODY=active`
for model-facing navigation hints, before constructing the runtime. In trusted
Python code, using the existing pipeline object:

```python
from gigaforge.core.contracts import SubAgentSpec

specs = [
    SubAgentSpec('inspect', 'Locate the existing input contract',
                 focus_paths=('src/inputs.py',), budget_tokens=3000),
    SubAgentSpec('independent', 'Inspect the existing error handling',
                 focus_paths=('src/errors.py',), budget_tokens=3000),
    SubAgentSpec('followup', 'Investigate the input contract and propose a fix',
                 focus_paths=('src/inputs.py',), budget_tokens=4000,
                 depends_on=('inspect',)),
]
results = pipeline.fan_out(specs, parent_ctx=parent_ctx, parallel=True)
```

This example assumes those files exist and the caller owns the supplied
pipeline and parent context. It returns reported results/diffs, not a merge.
Use existing acceptance/transaction mechanisms for independent verification and
publication. In a finite parent context with 10,000 remaining reported tokens,
these declared allocations exactly fit the available allowance. The caller
still owns the normal accounting of each returned child result exactly once.

## Resource limits and remaining work

The declared child token allocations are passed through to the existing
pipeline. Parent admission is a batch-local arithmetic preflight, not an atomic
reservation of child quotas across concurrent batches/processes. The shared
ForgeEnergetics transport-level ledger, when configured, independently admits
each actual model request and preserves its reservations. No separate child
energy ledger or hierarchical partition has been implemented. Token reports
are not provider-authoritative billing, and in-flight work may exceed a reported
allocation before the overrun is known. A child returning an uncertain report
is not promoted to success. No durable DAG checkpoint, cross-process resume,
automatic cancellation of running work, automatic deduplication of equivalent
research, or transitive patch application is provided. Git worktrees are not a
security sandbox; use trusted code and execution environments.

## Reproduction

```sh
python scripts/evaluate_conductor.py --iterations 5 \
  --out docs/forgeconductor_report.json
python -m pytest --confcutdir=tests/offline tests/offline -q
GIGAFORGE_RUNTIME_PROFILE=native python -m pytest --noconftest \
  tests/test_conductor_integration.py tests/test_collective_integration.py \
  tests/test_worktree_snapshot.py -q
```

The timing comparison uses the same three callbacks and two workers. The
control is a manually staged topological barrier implemented with the existing
independent `spawn` method; it is not the previous unsupported dependent API.
Both policies obey the dependency. Callbacks sleep for 0.05, 0.25 and 0.25 s,
respectively. The independent branch is deliberately long; a ready queue can
start the follow-up while it is still running. All five paired trials alternate
order, run real Git operations and keep the source repository clean. The
measurements include Git preparation and cleanup. No LLM inference or real
provider billing is measured. See `forgeconductor_report.json` and the test
report for actual results; no SWE-bench or general quality claim is made.
