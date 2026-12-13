# Wave 19 — ForgeIntelligence: evidence-conditioned metacognitive control

## Scope

Wave 19 integrates a bounded local intervention policy into the **shared**
ReAct workflow used by ForgeKernel and LangGraph. It is not a new model,
search agent, or autonomous optimizer. The existing router, tool registry,
context window, budget reservations, permission guards, adaptive probe ladder,
ForgePredict, Homeostasis and ForgeEnergetics remain authoritative. The new
controller does not invoke tools or models, allocate extra steps, grant access,
change task objectives or publish results. No real LLM quality improvement has
been measured. Cross-task transfer, learned value-of-information, hierarchical
shared energy allocation and official SWE-bench evaluation remain future work.

## Policy and integration

```
GIGAFORGE_INTELLIGENCE=off     # default, previous behavior
GIGAFORGE_INTELLIGENCE=shadow  # record recommendation, no prompt/routing change
GIGAFORGE_INTELLIGENCE=active  # request-local advice and optional probe deferral
```

Optional experiment: `GIGAFORGE_RUNTIME_PROFILE=native`,
`GIGAFORGE_ADAPTIVE_REACT=active`, `GIGAFORGE_CONTEXT_TOOLS=on`. Keep other
features fixed between comparison arms. The existing global ledger is still
checked by the selected transport. Its allocation units are not tokens or
billing; no new conversion or inferred provider prices are introduced.

The controller accepts only host-produced step records, not arbitrary model
assertions. It recognizes four cases:

| Host evidence | Recommendation | Model-routing effect |
|---|---|---|
| Two adjacent successful identical local reads, second a real cache hit | `change_observation`: consider a distinct available local read or move forward if sufficient | Defer an existing repeated-read probe once, only when another local read tool is installed |
| ForgePredict blocked mutation receipt | `refresh_precondition`: obtain current target evidence | None |
| ForgePredict mismatch/unavailable/unknown outcome | `reobserve_mutation`: inspect target, do not blindly retry | None |
| Parallel result contains both observed and failed members | `reuse_partial`: retain successful evidence, diagnose failures separately | None |

A different installed local read is an affordance, not a guarantee of higher
information gain. No network or write/execute tools are recommended. The fixed
priority table prefers complementary retrieval methods; it is not learned.
Tool arguments, file paths, observation text, hidden reasoning, and arbitrary
payload fields are not copied into the advice. A stale or missing step index
cannot trigger it. Parse errors already receive the existing format correction;
this policy does not duplicate that prompt. Outstanding explicit goal-contract
correction takes precedence. At most two recommendations per ReAct episode and
one per reason; shadow recommendations count toward this bound. A deferred
probe does not consume the old adaptive probe quota or cooldown. If the next
turn repeats the same failure, normal escalation can still be requested.

The advice is a fixed, request-local user message marked `GF_METACOGNITION v1`.
It is not appended to the canonical trajectory. The exact outgoing text is
counted by the existing local admission and context guards. Admission first
checks that the approximate input plus the full phase-allowed output ceiling
still fits; the optional advice is discarded on proactive context overflow,
restoring the original escalation decision if it had been deferred. An extra
local routing decision and potentially an additional token-count request may
occur on that exceptional path. The eventual transport remains the only
atomic shared-energy admission authority, so concurrent spending or larger
serialization can still cause refusal. Shadow estimates do not guarantee
identical behavior to active when context pressure differs.

`react.metacognitive` events, step metadata, tracer details and the existing
Harness RunLedger retain the decision; `adaptive.deferred_by_intelligence`
records actual local routing deferral. In shadow, `emitted` means a
counterfactual recommendation, not a model-facing message. No success claim
is inferred from any hint. Non-off metacognition mode and policy version are
bound into Goal continuity identity when an attested identity is configured.
The off mode preserves the old identity. No new recovery boundary is added.

## Reproducible comparison using existing EGEE

The existing genome now has four controls, with `intelligence` in
`off|shadow|active`. Default/off genome and plan SHA-256 identities are preserved
for old stored experiments. Every trial explicitly pins the mode, including
legacy off genomes. Compare one changed locus at a time; the existing paired
quality/efficiency screen, family-wise significance threshold, disjoint
train/holdout IDs, CAS promotion and explicit rollback are unchanged. No
promotion occurs merely because an evaluator exits successfully.

New `trial-run` uses a trusted evaluator supplied by the operator. It
transactionally records one launch per `(plan_id, split, arm)` before starting
an explicit subprocess. The evaluator inherits the environment with the
registered genome overlaid and reads its private JSON spec through the
absolute path in `GIGAFORGE_TRIAL_SPEC`. That spec contains `manifest`, `tasks`
and `env` exactly as the registry's existing `trial` command returns them.
The environment SHA-256 is attested by the operator; it must match the plan.
The child must write one JSON report to stdout, with logging on stderr. The
registry validates every exact task ID, the matching manifest, boolean success,
`complete=true`, nonnegative integer token and micro-USD cost measurements.
It stores the complete validated report transactionally before returning it.
The stdout report is limited to 16 MiB when read; CLI timeout is 3600 seconds.
Trusted evaluators and repositories only: this is not an OS sandbox, does not
attest grading, and does not kill arbitrary descendant processes or enforce a
disk quota on child output. Real usage/cost and environment fidelity must be
established by an independent evaluator. Do not fabricate zero costs or treat
provider/infrastructure failures as complete grading outcomes.

A nonzero exit, timeout, invalid report or launcher crash consumes the launch.
A crash can leave `running`, meaning outcome unknown; the launcher never
re-executes it automatically. Inspection/export uses `trial-result`. If any
managed trial exists in a split, both managed arms must be complete and
submitted reports must exactly match their stored canonical JSON. Manual
submission cannot substitute for a failed or unknown managed arm. Legacy
manual evaluation is still available for splits with no managed launches;
use all four managed arms for a fully managed trial. This is local operational
protection, not protection against the trusted database owner or off-registry
experimentation. Start a new plan with fresh holdout IDs after a failed trial.

Example champion (save as `champion.json`):

```json
{"react_engine":"native","adaptive_react":"active","context_tools":"on","intelligence":"off"}
```

Use a plan with the same champion and a challenger differing only by
`"intelligence":"active"`, a fixed train list, at least 12 independently
selected holdout task IDs, actual environment digest, prespecified family size
and objective `quality` or `efficiency`. The managed launcher does not run
SWE-bench itself or supply an independent evaluator. Use your trusted benchmark
command with real independently checked outcomes. Example shell workflow:

```bash
python -m gigaforge.policy_registry experiments.sqlite3 init champion.json "$ENV_SHA256"
python -m gigaforge.policy_registry experiments.sqlite3 register plan.json
# Set PLAN_ID to the plan_id returned by register.
python -m gigaforge.policy_registry experiments.sqlite3 trial-run "$PLAN_ID" train champion "$ENV_SHA256" -- python /trusted/evaluator.py > train-champion.json
python -m gigaforge.policy_registry experiments.sqlite3 trial-run "$PLAN_ID" train challenger "$ENV_SHA256" -- python /trusted/evaluator.py > train-challenger.json
# Combine the two reports into {"champion": ..., "challenger": ...}.
python -m gigaforge.policy_registry experiments.sqlite3 train "$PLAN_ID" train-pair.json
# Only after train_passed, repeat the two trial-run commands with holdout.
# Submit the resulting pair using holdout. Promote only after independent review.
python -m gigaforge.policy_registry experiments.sqlite3 trial-result "$PLAN_ID" train challenger
```

Report example (illustrative structure; actual measurements required):

```python
# evaluator.py — interface sketch, not a benchmark implementation
import json, os
with open(os.environ['GIGAFORGE_TRIAL_SPEC']) as f:
    spec = json.load(f)
# Run the pinned independent evaluation for every exact ID in spec['tasks'].
# Emit {"manifest": spec["manifest"], "rows": actual_measured_rows}.
# Each row: name, success, tokens_total, cost_micros, complete.
```

## Verification

```bash
python scripts/evaluate_intelligence.py --iterations 2000 --out docs/forgeintelligence_replay_report.json
python -m pytest --confcutdir=tests/offline tests/offline -q
GIGAFORGE_RUNTIME_PROFILE=native python -m pytest --noconftest tests/test_intelligence_integration.py -q
```

The replay uses 12 fixed synthetic prefixes, three modes, 2,000 measurements
per combination. It measures the pure controller decision and its advisory
size, not a learning curve, task performance, model response or actual cost.
The native tests use a scripted model, actual ReAct nodes, file cache,
ForgePredict and existing ledgers; no live GigaChat credentials were used.
The managed trial tests use real child processes with synthetic reports and
exercise race, failure, abrupt launcher death, no-replay and report binding.
See `forgeintelligence_replay_report.json` for measured replay values and
`forgeintelligence_test_report.json` for regression outcomes.
