# Wave 20 — ForgeApex: independent benchmark execution

## Scope

Wave 19's managed EGEE registry can bind a trial to a genome and a fixed set of
names, but it does not implement a code-task evaluator. ForgeApex supplies that
missing implementation. It reuses the portfolio's Git cloning, canonical
patch admission and process checks; Wave 17's transport reservation ledger;
Wave 9's EVM acceptance receipt; and Wave 19's managed trial protocol. It does
not introduce another agent engine, memory store, or promotion policy.

This is an opt-in evaluator for **trusted local code-repair projects**. It is
not the official SWE-bench harness, a container sandbox, an attested billing
service or evidence that the new architecture improves live model quality.

## Pipeline

1. Load a bounded strict JSON catalog; require a unique task ID, pinned full
   Git commit, explicit source scope, at least one passing regression check
   and one failing bug witness. Reject exact duplicate task contracts.
2. Bind catalog content to a measured SHA-256 identity of the installed/source
   harness Python files and interpreter. External checker/meter assets can
   be pinned by SHA-256. An operator must attest the remaining environment
   (dependencies, provider/model, non-genome configuration, system tools).
3. `preflight` checks baseline contracts in fresh Git clones without creating
   a model ledger or running an author. Evaluate repeats this check, so a
   prior preflight is not a license to skip independent validation.
4. Run the existing CLI pipeline with `--no-cache`, `--budget`, separate
   per-task state and an explicitly initialized private EnergyBudget. Invoke
   Python with `-P` and the actual harness source root as `PYTHONPATH`, to avoid
   accidentally running a same-named package inside the target checkout.
   Do not expose the managed trial spec, private checker argv or expected
   test outputs in the author prompt. The model sees the task and write scope.
5. Require a completed, coherent author report and no cache hit, degraded
   operation or dead-letter entry. All metered transport attempts must have
   non-estimated, reported usage; missing/pending/unknown usage is incomplete.
   Reconcile pipeline token/call counts against the ledger, and reject total
   transport tokens exceeding the task's token cap. The energy allocation
   cap is a separate, conservative local unit limit, not a provider bill.
6. An accepted author patch is only a proposal. Apply it in a different
   clean clone, check actual changed paths and modes, retain the canonical
   patch and run trusted verification. A reported success that fails a
   check becomes a definite loss; an infrastructure error remains unknown.
   An explicitly completed `rejected` author run is a loss. Other author
   states, invalid patches, scope errors or ambiguous usage remain incomplete.
   Successful grades receive the existing EVM acceptance receipt.
7. Optional external billing adapter receives a request containing the task,
   catalog and ledger identity, reported token count, attempt count, charged
   local units, ledger snapshot digest and wall-clock author window. It must
   return a complete, request-bound integer micro-USD receipt from actual
   independent billing evidence. There is no default price or synthetic zero.
8. Recheck catalog, runtime code, pinned assets, source checkout and ledger
   after grading. Preserve per-task results and a cumulative diagnostic JSON.
   Only managed trials with every grade and usage complete and every billing
   receipt present emit an EGEE report. The registry stores the report
   including per-row evidence digests and the diagnostic digest. These are
   consistency digests, not signatures or proof of the truth of the report.

## Catalog example

Replace all paths, digests and limits with real values. The checks are
operator-controlled code. The optional `meter_argv` is `null` for diagnosis;
for EGEE it must be a command for your independent billing adapter. A task
catalog is a private file outside every source repository. Use an existing
private output parent; each output directory must be new.

```json
{
  "schema": "gf-apex-catalog-v1",
  "environment_id": "<64 lowercase hex characters, operator attestation>",
  "assets": [
    {"path": "/trusted/grade.py", "sha256": "<actual SHA-256>"}
  ],
  "meter_argv": null,
  "tasks": [
    {
      "name": "calculation-repair-001",
      "repo": "/projects/calculator",
      "base": "<full Git HEAD commit hash>",
      "goal": "Correct the multiplication boundary condition",
      "allowed": ["src/calculator.py"],
      "checks": [
        {"argv": ["/venv/bin/python", "/trusted/grade.py", "regression"], "witness": false},
        {"argv": ["/venv/bin/python", "/trusted/grade.py", "witness"], "witness": true}
      ],
      "budget": 40000,
      "energy_cap": 6000000,
      "timeout": 300
    }
  ]
}
```

`environment_id` covers actual provider deployment/model, non-genome modes,
versions/lockfiles of dependencies, system dependencies, tool configuration,
checker and billing provenance, and task selection protocol. The fingerprint
command combines the canonical catalog document with measured harness source
and Python identity; use the **command's output** as EGEE's environment hash.
This is not a fingerprint of all installed wheels, native libraries or remote
model versions. Maintain the same measured source and attested environment
for both arms and both splits. Exact duplicate task contracts are rejected;
semantic near-duplicates still require independent split design.

### Phase-aware pytest adapter

For standard Python tasks use the included adapter instead of treating raw
pytest exit code 1 as an ordinary failed test. Run it as a separate check
process, with explicit node IDs and a prespecified expected case count:

```bash
/venv/bin/python /absolute/GigaForge/gigaforge/apex_pytest.py \
  --expect-cases 1 /trusted/independent_checks.py::test_bug
```

Pin the adapter and the external test source in `assets` if using them in a
catalog. The grader runs with the isolated clone as cwd. Make imports resolve
against that checkout, e.g. use an appropriate trusted test configuration.
Exit 0 = all expected cases passed; 1 = at least one definite test-call
failure with successful setup/teardown; 2 = unknown. The adapter checks
selected and executed node identities, setup/call/teardown outcomes and
rejects collection errors, skips, xfail/xpass, unexpected counts, or missing
phases. It disables ambient plugin autoload and addopts; projects that require
plugins should supply their own trusted checker with the same tri-state
contract. Arbitrary check argv must also implement this contract; a raw
shell/Python error returning 1 is otherwise indistinguishable from a genuine
failed assertion. Outer check timeout applies to the whole process.

## Usage

From the release root (runtime dependencies and real provider configuration
are required for authoring):

```bash
python -m gigaforge.apex fingerprint /private/catalog.json
python -m gigaforge.apex preflight /private/catalog.json \
  --out /private/preflight-001 --trust-local-code
GIGAFORGE_RUNTIME_PROFILE=native python -m gigaforge.apex evaluate \
  /private/catalog.json --out /private/diagnosis-001 --trust-local-code \
  --task calculation-repair-001
```

Diagnostic reports deliberately have a different schema and are not usable
as EGEE reports. No meter is required for diagnosis; absent cost is JSON
`null`, not zero. Diagnostic status `complete` means grade and transport
measurements are complete, not that billing was measured. A new task budget
and energy ledger are allocated for each independent run; prior work is not
reused. Existing output directories are never overwritten. Preflight runs
baseline checks but consumes no author/model calls; it may still execute
arbitrary trusted test code.

### Managed EGEE trial

Register the full catalog (all train and holdout tasks) with the registry
using its computed identity as `environment_sha256`. Set an actual independent
meter in `meter_argv` and pin its script in `assets`. This changes the
catalog fingerprint; register only after configuring the final meter. The
operator selects the train/holdout IDs and a single-locus genome comparison
before seeing model outcomes. Follow the train/holdout/promotion process in
`SOTA_WAVE19.md`. Example invocation for a registered arm:

```bash
ENV_SHA256=$(python -m gigaforge.apex fingerprint /private/catalog.json)
GIGAFORGE_RUNTIME_PROFILE=native python -m gigaforge.policy_registry \
  /private/experiments.sqlite3 trial-run "$PLAN_ID" train champion "$ENV_SHA256" \
  -- python -m gigaforge.apex evaluate /private/catalog.json \
  --out /private/experiment-train-champion --trial --trust-local-code
```

The registry pins the genome environment; the evaluator validates its spec,
exact task selection, catalog/environment digest and actual process env. An
incomplete task invalidates the managed arm rather than filtering the failed
measurement out of the denominator. The registry consumes a started arm;
there is no automatic retry or promotion. Set the same remaining environment
for all arms. The CLI intentionally refuses `--task` with `--trial`.

### Billing adapter interface

The evaluator appends a private `meter-request.json` path to the configured
argv. The adapter's stdout (with no other output) must be exactly:

```json
{
  "request_sha256": "<canonical SHA-256 of meter request JSON>",
  "cost_micros": 12345,
  "source": "<actual independent billing source/provenance>",
  "complete": true
}
```

Use `gigaforge.evolution.fingerprint` to compute the request digest. The
number above is illustrative only. The adapter must independently reconcile
all attempts, including retries, to actual incurred micro-USD costs. It must
reject incomplete/unattributable bills; use a dedicated billing scope or a
trusted external correlation mechanism. Ledger IDs are local, not provider
request IDs. No provider billing API adapter or monetary upper bound is
implemented. The adapter is trusted; a hash does not make invented costs
true. Neither the pipeline's placeholder PriceTable nor reservation units
are used as billed costs. Explicit zero is accepted only from a complete
operator-provided receipt, e.g. a genuinely free deployment.

## Reproduction and limits

```bash
python scripts/evaluate_apex.py --out docs/forgeapex_smoke_report.json
python -m pytest --confcutdir=tests/offline tests/offline/test_apex.py -q
GIGAFORGE_RUNTIME_PROFILE=native python -m pytest --noconftest tests/test_apex_integration.py -q
```

The smoke experiment uses a controlled author and synthetic transport usage,
real Git copies and independent real pytest processes. It cannot emit EGEE
results because it has no billing adapter. The managed integration test uses
an explicit synthetic test meter and author; it validates the registry
protocol, not quality or monetary cost. A separate native integration test
uses actual ReAct nodes, file tools, ForgePredict, real HTTP client logic and
controlled HTTP responses, with a test author adapter rather than the full
production CLI. The default CLI launch path and package-shadow protection
are tested separately. No live model call, official SWE-bench grading, or
real billing measurement was made in this environment. No claim of frontier
quality or learned value of computation follows from these checks.

Trusted repositories/checks/operators only. Git clones and filtered env are
not a security sandbox: a model/tool process may read accessible files,
including the catalog or grader scripts, or use external side effects. Keep
private data and provider credentials isolated at the OS/container level.
Output contains sensitive raw patches, prompts, reports and logs; POSIX
output directories are created private (permissions on other platforms
require operator care). Source identity checks and asset hashing are not
atomic against an adversarial concurrent writer. External environment
attestation, dataset contamination, independent billing and non-deterministic
provider drift remain experimental-design responsibilities. Evaluation is
sequential, not yet interleaved/randomized paired repeated trials. Full
native/reference parity and live evaluation remain unresolved.
