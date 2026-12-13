# Wave 26 — ForgeForesight: bounded decision-tree lookahead

## Scope

Wave 24 literal hypothesis probing and Wave 25 paired Git interventions
previously chose a binary discriminator by its immediate worst-case number of
eliminated hypotheses. Wave 26 adds an explicit `lookahead` strategy to both
existing interfaces. There is one shared planner (`gigaforge.foresight`), no
new execution engine, privilege, provider call, external package, or automatic
publication. Existing plans retain their identifiers and default selection
strategy. The strategy is selected per request, not by a new environment flag
or EGEE genome locus. ForgeApex still fingerprints the changed harness source.

## Objective and algorithm

The matrix lists 2–6 alternative IDs and at most eight binary predictions.
For a remaining set S, unused probes P, horizon d and a target residual k,
compute the minimum worst-path declared cost:

```
F(S, P, d, k) = 0                            if |S| <= k
F(S, P, 0, k) = infinity                     otherwise
F(S, P, d, k) = min over discriminating q:
    cost(q) + max(F(S_yes, P-q, d-1, k),
                  F(S_no,  P-q, d-1, k))
```

Search increasing k and choose the smallest feasible k for which F is within
remaining budget; ties prefer minimum worst-path cost, then immediate minimax
elimination, then declaration order. Memoization uses bitmasks of hypotheses
and unused probes. Computing cost for a *fixed target* avoids a misleading
local lexicographic optimization where one child dominates the other child's
residual size. No subjective priors or learned probabilities are supplied.

The first choice is exactly optimal for this finite model of binary available
predicates, given horizon, budget, declared costs and supplied predictions.
The algorithm does not establish that the predictions are accurate or complete.
After each actual result it replans using the remaining hard limits. This
receding-horizon execution can use more cost on an easy branch than the
previous decision's projected minimum worst cost, to improve the residual on
that branch. The projected cost is therefore the cost of the selected
optimization model at that decision, not a global promised total. The declared
budget and original attempt limit remain enforced throughout. Unavailable,
stale or inconsistent observations consume their declared cost but do not
exclude hypotheses; theoretical binary-outcome guarantees no longer apply.

The objective is worst residual size, not maximum fraction of fully resolved
worlds, mean cost, real wall time or monetary spend. The deliberately
constructed counterexample in the benchmark exposes this distinction.

## Interfaces

Use `GIGAFORGE_HYPOTHESIS=active` to enable the existing read-only tool
`probe_hypotheses`. Classic and native ReAct use the same tool. Example JSON
arguments (the paths and literals must refer to the current project):

```json
{
  "hypotheses": ["A", "B", "C"],
  "strategy": "lookahead",
  "limit": 2,
  "budget": 3,
  "probes": [
    {"id":"first","path":"src/config.py","literal":"CACHE=True","present":["A"],"cost":1},
    {"id":"second","path":"src/router.py","literal":"direct()","present":["B"],"cost":2}
  ]
}
```

For ForgeCausality, use the existing `gf-causality-plan-v1` format (see
Wave 25). Set `strategy` to `lookahead`, add optional top-level `budget`,
and optional `cost` to each intervention. The catalog identity, patch
admission, checks, scope, isolation, trust flag, repetitions and receipts
are unchanged. For example:

```
python -m gigaforge.causality /private/catalog.json /private/plan.json \
  --out /private/intervention-026 --trust-local-code
```

- `budget`: integer 1–64; default is the attempt limit.
- `cost`: integer 1–16 per attempted probe, default 1. In Causality this is
  for the whole paired experiment including repetitions, not per subprocess.
- Cost/budget fields are rejected on legacy strategies rather than silently
  ignored. Literal tool still limits attempts to 3; Causality to 4, with up to
  two repetitions, so at most 16 check subprocesses as before.
- Report fields for lookahead include `budget`, `spent`, and per-observation
  `cost`, `projected_worst_remaining`, `projected_worst_cost`. `budget_limit`
  means that discriminators remain but the current budget cannot admit a
  further informative probe. Failed admission and source drift retain the
  existing diagnostic semantics. No new read/overwrite authority is granted.
- The Causality preflight admits and canonicalizes **all** proposed patches
  even if some are too expensive to execute. The declared budget limits probe
  attempts, not preflight, filesystem I/O, elapsed time, API tokens, or billing.
- Git isolation is not a security sandbox. All Causality code and checks must
  be trusted. No experiment becomes a complete acceptance receipt merely
  because one prediction survived.

## Reproduction

```
python scripts/evaluate_foresight.py --iterations 200 \
  --out docs/forgeforesight_report.json
python -m pytest --confcutdir=tests/offline tests/offline -q
GIGAFORGE_RUNTIME_PROFILE=native python -m pytest --noconftest \
  tests/test_hypothesis_integration.py -q
```

The planner is checked against an independent exhaustive tree enumerator
on 250 seeded matrices with varying costs and horizons. Real file and Git
checks, read-only ReAct integration and strict input validation are tested.
The benchmark uses six constructed worlds and real independent checks, not
representative coding tasks. No GigaChat or SWE-bench performance claim is
made. See the JSON reports for measured results and actual regression scope.
