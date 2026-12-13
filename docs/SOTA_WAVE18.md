# Wave 18 — ForgeConvergence: verified native Goal proposals

## Scope and compatibility

Wave 18 connects the existing native Goal state machine, ForgeContinuity,
ForgeTransactions and the EVM receipt gate. It does not create another model
or scheduler. In opt-in proposal mode, an accepted Goal publishes a **new Git
proposal ref**, not a working-file change or branch update. The usual direct
Goal workspace publication remains unchanged when the policy is absent.
The proposal bridge is native-only; the reference and classic Goal paths
refuse an enabled proposal policy rather than silently publishing files.

The existing GoalState schema and workflow identity remain unchanged. The
proposal metadata lives in the existing verification field and is projected
into `GoalResult.proposal` and the JSON GoalStore report. A successful proposal
has `status=completed`, `accepted=true`, `published_files=[]`, and
`proposal.status=published`. `report_sha256` in the proposal identifies the
*pre-publication verified* report, not the subsequently updated report file.

## Configure a trusted local project

Only trusted repositories, checks, Git configuration and operators. Git
clones are not a system sandbox. Use a private, pre-existing output directory
outside the repository and a private policy JSON file outside the repository.
The source must be a clean, exact checkout of the pinned HEAD commit, including
its index. No extra files/directories (even ignored caches or dependencies)
are supported except root `.git` and `.gigaforge` metadata. Tracked
`.gigaforge` is rejected. The workspace must initially match the clean clone.
Files excluded by GoalWorkspace, symlinks, unsupported modes, binary/non-UTF-8
patches and noncanonical paths are conservatively unsupported. The continuity
snapshot limits (128 MiB / 20,000 entries per tree) also apply. Git filters that
transform changed content are refused; this does not isolate malicious Git
configuration. Only regular source files should be in scope. Keep trusted
checks/witness logic outside the candidate write scope. The tests must be
self-contained and must not consult mutable external state unless independently
controlled by the operator. Test subprocesses are not sandboxed.

Example policy `/private/gf-policy.json` (replace all paths, executable and
40/64-hex base with real values):

```json
{
  "schema": "gf-goal-proposal-v1",
  "repo": "/projects/calculator",
  "base": "0000000000000000000000000000000000000000",
  "output": "/private/gf-proposals",
  "allowed": ["calc.py"],
  "checks": [
    {"argv": ["/usr/bin/python3", "-B", "-c", "from calc import value; assert isinstance(value, int)"], "witness": false},
    {"argv": ["/usr/bin/python3", "-B", "-c", "from calc import value; assert value == 1"], "witness": true}
  ],
  "timeout": 30,
  "trust_checks": true
}
```

Find the actual base using `git -C /projects/calculator rev-parse HEAD`.
The witness must fail with exit 1 on the baseline and pass with exit 0 on the
candidate; at least one separate regression check must pass on both. At most
16 checks, 1–600 seconds timeout per command, 64 KiB policy and 4,096-character
serialized allowed scope. The witness is not selected by the model.

```dotenv
GIGAFORGE_RUNTIME_PROFILE=native
GIGAFORGE_GOAL_PROPOSAL=/private/gf-policy.json
# Set the actual 64-hex SHA-256 attested environment identity, as in Wave 16.
# GIGAFORGE_CONTINUITY_ID=...
```

```bash
gigaforge goal "Fix the failing calculation" --repo /projects/calculator \
  --goal-id reviewed-calc --budget 20000 --max-cycles 3 --review-proposal
```

CLI requires the policy and `--review-proposal` together. The prompt shows the
canonical text patch, the specific commit/ref, and the effect on Git. Only
`y` or `yes` authorizes publication; default/EOF rejects. Control characters
are escaped for terminal display. Review output is directed to stderr; JSON
result goes to stdout. API callers must supply `approve` or `gate`; this is
an explicit trusted callback, not proof a human is present. The policy's
independent checks replace the generic Goal verifier in this mode, so do not
pass a custom verifier or `--static-only`. The normal Goal authoring pipeline
is unchanged, except for a bounded prompt describing the pinned base, allowed
paths and required complete changed-file report. The allowlist is enforced
at verification, not by a new OS-level write sandbox during authoring.

## Execution protocol

1. Preflight source HEAD, clean index, actual filesystem and initial isolated
   Goal workspace against a fresh clone. Preserve original Goal budget.
2. Author using the existing pipeline, optionally existing subagent support.
   Report all paths changed relative to the original base, including previous
   cycles. The model's reported diff is not accepted as authoritative.
3. Materialize declared paths in a fresh pinned clone. Compare the entire
   resulting filesystem tree to the isolated Goal workspace, rejecting hidden
   changes and unsupported paths. Derive canonical Git patch, effective write
   set and tree; ensure changed blobs match the actual source bytes.
4. Use `transactions.run(publish=False)` to independently reproduce the exact
   tree and patch, run trusted baseline and candidate checks, derive EVM receipt
   and retain the prepared immutable commit. Definite candidate exit-1 failure
   (consistent complete prefix, intact tree, no infrastructure error) may
   trigger another bounded Goal cycle; unknown/timeout/mutation blocks.
5. Store report identity, canonical patch, workspace snapshot, policy identity
   and evidence in the existing verified Goal checkpoint. The approval node
   shows the canonical patch, not the model-reported diff. The proposed edit
   decision is not supported: start a new Goal with a new verified patch.
6. After approval, recheck policy, complete workspace/destination snapshot,
   source index, report hash, patch hash, EVM receipt and prepared commit
   parent/tree/diff. Import verified objects and create the proposal ref via
   the same existing `transactions._publish_ref` Git CAS primitive. No repeat
   check execution or extra LLM call is required for publication. The ref
   creation verifies HEAD against the pinned base and requires a new ref.
   The current checkout, branch, and index are not updated by publication.
7. Project `proposal` metadata into the normal Goal result. Keep the workspace,
   transaction artifacts and check logs for inspection. Each verification
   cycle has its own output directory under `<output>/<goal-id>/cycle-NN/`.
   There is no automatic garbage collection of these artifacts.

The result is a Git **proposal**, not an automatic merge. Inspect it using:

```bash
git -C /projects/calculator show refs/gigaforge/transactions/reviewed-calc
```

## Recovery and inspection

The exact policy file path and contents are bound into the continuity identity,
which already binds the Wave 17 resource ledger if configured. Removing or
changing the policy cannot silently downgrade an unfinished proposal Goal to
direct publication. Quiesce previous processes and use the original manifest
and approval policy for recovery. A committed author boundary remains resumable:

```bash
gigaforge goal --repo /projects/calculator --resume reviewed-calc --review-proposal
```

No new recovery boundaries are introduced. A pending publish intent still
blocks re-execution. In particular, if the process dies after ref creation but
before the Goal transition is committed, inspect the transaction report and
native journal separately; never rerun the publication automatically:

```bash
python -m gigaforge.transactions inspect --repo /projects/calculator \
  --report /private/gf-proposals/reviewed-calc/cycle-01/transaction.json
python -m gigaforge.native_runtime inspect \
  /projects/calculator/.gigaforge/goals/reviewed-calc.native.sqlite3
```

`transactions.inspect` now recomputes the receipt and patch hash as well as
checking the actual ref/commit/parent/tree. It requires the retained patch.
This is local consistency, not authenticated evidence. A valid terminal Goal
cursor reconstructs the historical JSON report without model, tests or Git
publication. Changes made to the current checkout after completion are not
rolled back. If a transaction was attempted but the Goal reports a failure,
inspect the transaction journal for the actual publication outcome; the Goal
may only contain the earlier prepared verification metadata.

## Boundaries

- This is not a distributed transaction across SQLite and Git. The atomic
  external effect is the create-only Git ref transaction. A pending Goal
  publish transition is deliberately not automatically reconciled to terminal.
- Filesystem snapshots are bounded non-atomic reads; cancellation is
  cooperative and there is a race after the final check. Quiesce other
  writers. Git HEAD/ref CAS prevents stale-base ref publication but does not
  lock working files against arbitrary external writers. No checkout writes
  are performed by the proposal publication primitive.
- Trusted local reports/hashes are not signatures or provider attestations.
  The prepared-publication API is not an approval or replay endpoint by itself;
  its caller must serialize execution and retain authorization/evidence.
- Full native fan-out composition through separate transaction fragments is
  not newly implemented here. The Goal bridge verifies the final composed
  workspace as one fragment; it cannot infer individual authorship.
- No automatic merge, hostile-code sandbox, GUI workflow or cross-provider
  billing unification. No default backend change. No live GigaChat, SWE-bench
  or comparative SOTA claims.

## Validation

See `forgeconvergence_report.json` and the native CI job for exact local test
results. Tests use controlled authors, actual Git repositories and subprocess
checks; process death is injected after committed author / ref creation /
terminal publication. The independent checks execute real Python code. No API
credentials or model calls are needed for these scenarios.
