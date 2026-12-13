# Wave 25 — ForgeCausality: paired intervention experiments

## Scope and motivation

ForgeHypothesis (Wave 24) distinguishes explicit literal predictions without
running code. ForgeCausality extends the same deterministic discriminator to
**operator-authorized counterfactual Git interventions**. It reuses the
existing Apex catalog, portfolio patch admission and check runner, and the
phase-aware check evidence classifier. It adds no model calls, no tool
capabilities to ReAct, no publishing path, no new mandatory dependency, and
no learned causal model. This is a separate, opt-in CLI/Python API, not an
automatic subagent workflow. The output is diagnostic evidence, not an Apex
success report, EGEE trial result, or ForgeTransactions acceptance receipt.

## Threat and trust boundary

The operator must trust the repositories, candidate code, check commands,
assets, local processes and external environment. A Git clone isolates
ordinary worktree changes, not malicious code, credentials, subprocesses,
network, or host files. Use an external OS sandbox for untrusted code. The
operator is responsible for a valid experimental design, protected checks,
controlled external conditions and a meaningful prediction matrix. Neither
one nor two repeated outcomes establishes a universal causal claim.

The existing Apex catalog pins the source commit, allowed paths, check
commands, declared expected baseline exits, timeout, harness runtime source
identity and optional external assets. Environment identity remains an
operator attestation. The original source must be a clean pinned checkout.
The output and plan must be outside author repositories. Checks receive the
existing sanitized `_test_env`; this is not a security sandbox. No model or
billing API is used and the catalog's generation budgets are not consumed.

## Plan

First obtain the actual catalog identity:

```bash
python -m gigaforge.apex fingerprint /private/catalog.json
```

A plan is a JSON object (`gf-causality-plan-v1`). Copy the actual fingerprint
into `catalog_sha256`, the task name from the catalog into `task`, and a real
Git diff against its pinned base into each `patch`. `check` is a zero-based
index into that task's existing checks (no executable commands in the plan).

```json
{
  "schema": "gf-causality-plan-v1",
  "catalog_sha256": "REPLACE_WITH_ACTUAL_CATALOG_IDENTITY",
  "task": "multiply",
  "hypotheses": ["correct", "wrong", "other"],
  "limit": 2,
  "repetitions": 2,
  "strategy": "minimax",
  "probes": [
    {
      "id": "fix",
      "patch": "diff --git a/calc.py b/calc.py\n--- a/calc.py\n+++ b/calc.py\n@@ -1,2 +1,2 @@\n def mul(a,b):\n-    return a+b\n+    return a*b\n",
      "check": 1,
      "passes": ["correct"]
    },
    {
      "id": "zero",
      "patch": "diff --git a/calc.py b/calc.py\n--- a/calc.py\n+++ b/calc.py\n@@ -1,2 +1,2 @@\n def mul(a,b):\n-    return a+b\n+    return 0\n",
      "check": 0,
      "passes": ["correct", "wrong"]
    }
  ]
}
```

IDs: 2–6 unique hypotheses, 1–8 unique probe IDs, ASCII letter first,
up to 16 characters, alphanumeric/underscore/hyphen. `passes` lists all
hypotheses predicting that the **candidate** check passes (exit 0); all
other hypotheses predict a definite failure (exit 1). The control is
required to match the check's fixed baseline expectation: regression=0,
witness=1. Predictions are supplied by the experimenter and are not facts.
`strategy` is optional (`minimax` default, `declared` is a control policy).
`limit` is 1–4 and cannot exceed probe count. `repetitions` is 1 or 2.
Each patch is at most 2 MiB, total patch input at most 4 MiB, plan JSON at
most 16 MiB. Duplicate keys, unrecognized fields, bad IDs and indices are
rejected. The canonical plan hash includes the selection policy if present.

Run explicitly:

```bash
python -m gigaforge.causality /private/catalog.json /private/plan.json \
  --out /private/intervention-001 --trust-local-code
```

The output directory must not already exist. On failure it is retained;
there is no automatic retry or resume. Reusing an output directory is denied,
but an operator can deliberately create a new experiment elsewhere. There is
no global registry for causal plans. The CLI returns 2 for incomplete runs;
other diagnostic outcomes (including unresolved alternatives) return 0, not
an acceptance indication. Invalid admission may fail before creating output.

## Execution semantics

1. Validate the plan identity, catalog, runtime source, assets and clean
   original base. Resolve the plan's task and explicit source allowlist.
2. Before running any test, apply **all** proposed patches using the existing
   portfolio checker in separate staging clones. Reject out-of-scope paths,
   unsupported mode changes, unappliable patches, empty trees and duplicate
   `(actual candidate tree, check argv)` pairs. Canonicalize patches, store
   them in the private output, and remove staging clones. Binary Git diff
   encodings accepted by the existing portfolio checker are not a semantic
   text-only restriction; no semantic analysis of candidate code is performed.
3. Score each remaining informative probe by the existing Wave 24 rule
   `min(|S ∩ P|, |S \ P|)`. The default chooses the highest score, ties in
   plan order. `declared` chooses the first informative probe in plan order.
   Stop at one consistent alternative, no informative probe, or probe limit.
   This is a greedy heuristic; equal execution cost is assumed in selection.
4. For each chosen probe, start a new control clone and a new candidate clone
   for each repetition. Replay the canonical patch and confirm the candidate
   tree and canonical diff. Run **only the selected pinned check**, not the
   whole acceptance suite. With two repetitions the second pair is executed
   candidate-first. The same check and timeout apply to both arms.
5. The existing `_checks` and `_check_outcome` require definite exits 0/1,
   intact tracked code/index and no timeout or execution error; the new arm
   also rechecks HEAD, index tree and tracked diff. If using pytest, use the
   existing `apex_pytest.py` adapter with explicit node IDs and expected
   case count so setup/teardown, collection errors and skips are unknown.
   Commands that use exit 1 for infrastructure errors are not valid checks.
6. Only a matching control and unanimous definite candidate outcomes across
   all repetitions allow exclusion of inconsistent predictions. A mismatch,
   unknown or nondeterministic result eliminates nothing for that probe.
   Remaining alternatives are not proof that the original set was exhaustive,
   mutually exclusive or causally correct. Non-discriminating predictions are
   not tested.
7. Validate plan, catalog, runtime, assets and original checkout before/after
   every arm and at completion. Detected global drift invalidates all
   elimination claims in the report. These are optimistic checks, not atomic
   filesystem snapshots; temporary changes between checks may evade detection.

At most `2 * limit * repetitions` check attempts (maximum 16) are admitted;
this is not a bound on elapsed wall time, subprocess tree size, disk usage,
CPU, or number of Git invocations. Each check has the catalog's per-command
wall timeout. All proposals are staged, even if not selected for execution.

## Evidence record and interruption

`diagnostic.json` is written atomically using the existing portfolio writer,
including a `pending` arm before invoking each check. A crash leaves the
report `running` with `evidence_valid=false`; do not use partial exclusions
as a completed experiment. This is not a transactional external-effect
journal and does not guarantee persistence through power loss. Output clones
and logs are retained for inspection. No refs or user files are published.

For each intervention the report stores canonical patch SHA-256, Git tree,
check index and predictions. Each arm records tree, check argv, witness
flag, exit/timeout/integrity fields, log location and SHA-256. A digest over
plan, base and completed observation binds the record, not its authenticity.
`changed` indicates a difference in the observed pass/fail outcome relative
to the control; it does not identify a unique cause or validate an entire
solution. `evidence_valid` means global identity checks completed, not all
observations succeeded; `status=incomplete` also covers unknown individual
observations. Only `observed` rows can support elimination, and no diagnostic
report can be used as an acceptance receipt. A detected global inconsistency
sets `evidence_valid=false` and restores the original remaining hypotheses;
raw rows are retained for audit only.

## Reproduction

```bash
python scripts/evaluate_causality.py --out docs/forgecausality_report.json
python -m pytest --confcutdir=tests/offline tests/offline/test_causality.py -q
```

The benchmark builds six small Git repositories with a constructed hidden
activation condition. Both policies receive identical candidate patches,
checks, hypothesis matrix and limit of three paired probes. Each probe runs
an actual control and candidate Python process in independent Git clones.
The matrix is deliberately distinguishable; this is a synthetic experiment,
not an LLM benchmark. The benchmark keeps summary metrics and observation
hashes, while temporary source and check logs are discarded at completion.
Use the CLI for persistent experiment artifacts.
