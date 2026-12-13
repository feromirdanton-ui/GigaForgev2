# Wave 14 — ForgeTransactions v1

## Scope and design

ForgePredict v1 checks individual file mutations, but its checks are not atomic filesystem CAS. ForgeTransactions adds a separate, opt-in **commit-scoped staging and publication protocol**. It does not replace the ordinary ReAct writer, Goal approval, or default subagent merge. It integrates with the existing portfolio winner and EVM acceptance receipt, and exposes a manifest interface for composing explicitly scoped fragments from agents or other trusted producers.

The conservative read set is the complete pinned source commit. A fragment's effective write set is measured from the change in staged Git trees, not inferred from a model's description. The planner applies up to 16 fragments in an isolated clone, rejects overlaps (including case-folded and ancestor/descendant collisions), unsupported file modes, protected paths, out-of-scope writes and invalid SHA-256 identities. The entire transaction is rejected if one fragment is invalid. No automatic rebase, fuzzy apply, partial publication or conflict resolution is performed. The total input and final canonical patch are each limited to 2 MiB.

The composed tree is verified as a unit using the same baseline/witness/regression checks as the portfolio engine. A baseline witness must exit 1; candidate witnesses and regression checks must exit 0. Checks are trusted argv executed without a shell in independent baseline and staged candidate clones. The existing portfolio integrity gate checks for tracked tree changes. The accepted immutable tree, canonical patch digest, baseline and candidate records, and verification contract are linked by the EVM receipt. This is a consistency receipt, not a signature, proof of general correctness, or attestation of the test executor. The actual tests are re-run even for a previously accepted portfolio winner. A new prepared commit has the pinned base as its sole parent and is retained in the staging clone's private ref.

## Publication protocol

1. Validate source identity, scope, fragments, digests and destination name. Require a Git working-tree root and a new output directory outside the source and Git metadata.
2. Stage all fragments, measure each tree delta, and produce `composed.patch` and a structured record of intermediate tree identities.
3. Independently test baseline and composed candidate. Produce the EVM receipt and commit. Without `--publish`, stop here; no source refs are modified.
4. With explicit publication, import the prepared commit object into the source object database without fetching tags, moving branches, or writing FETCH_HEAD. Revalidate imported parent/tree. Persist `publication_intent` before the ref update.
5. Use one Git `update-ref --stdin` transaction to verify HEAD still equals the pinned base and create `refs/gigaforge/transactions/<name>` only if it does not exist. See https://git-scm.com/docs/git-update-ref. This is a Git-ref CAS, not a filesystem CAS. HEAD, index, checked-out files and ordinary branch refs are never updated by this operation.
6. Record `published` after success. On interrupted/failed publication command, mark `publication_unknown` where possible. If the process crashes before this, the durable intent remains. `inspect` reads the named ref and verifies its commit/tree/parent, reporting `observed_published`, `conflict`, or `not_observed`. It never retries publication, updates refs or executes checks. These are point-in-time observations, not proof that a ref was never created/deleted later.

The receipt JSON is replaced atomically, with fsync of the file and, on POSIX, the containing directory. The source Git object database and this separate journal do not form one atomic storage transaction. No exactly-once claim is made for arbitrary effects. Failed publication may leave unreferenced Git objects; Git's normal GC policy applies. A dirty source checkout is not used as input or modified, and is not included in the proposed commit. HEAD identity is checked at admission and in the ref transaction, not the cleanliness of the user's worktree. The proposal is deliberately separate from branch integration; an operator must review and explicitly integrate it through normal Git operations.

## Usage

Portfolio winner publication (requires Wave 9+ EVM receipt):

```sh
python -m gigaforge.portfolio publish --repo /path/repo \
  --report /path/portfolio/portfolio.json --name reviewed-fix \
  --out /path/new-publication --trust-checks
```

This explicit command re-runs the report's stored checks. Trust both the source repository and report. Use `python -m gigaforge.transactions portfolio` with the same arguments but without `--publish` for stage-only execution. Both paths use the same verifier. They do not invoke the LLM.

Composition of independently authored fragments (each patch must target the pinned base, with disjoint effective writes):

```json
{
  "schema": "gf-transaction-input-v1",
  "base": "<full git commit SHA>",
  "task": "Fix both components",
  "allowed": ["src/a.py", "src/b.py"],
  "checks": [
    {"argv": ["python", "-m", "pytest", "tests/regression.py"], "witness": false},
    {"argv": ["python", "tests/witness.py"], "witness": true}
  ],
  "fragments": [
    {"name": "a", "patch": "a.patch", "allowed": ["src/a.py"], "sha256": "<digest>"},
    {"name": "b", "patch": "b.patch", "allowed": ["src/b.py"], "sha256": "<digest>"}
  ]
}
```

Replace placeholders, paths and commands with actual local values. Witnesses must use the exit-code contract described above. Paths to patch files are relative to the manifest or absolute. Check argv and manifests are trusted operator inputs, not model-supplied authorization. To prepare (no source publication) or explicitly publish:

```sh
python -m gigaforge.transactions compose --repo /path/repo \
  --manifest /path/input.json --name composed-fix --out /path/new-run --trust-checks
# Add --publish to that command to create the proposal ref after verification.
python -m gigaforge.transactions inspect --repo /path/repo \
  --report /path/new-run/transaction.json
```

Inspect an actual published proposal with `git show refs/gigaforge/transactions/composed-fix`. Output must be a new directory. No source branch integration is implied.

## Boundaries

- The mechanism is local, Git-backed, and explicitly invoked. The production subagent merge and Goal pipeline have not migrated to it. A fragment's write set is its effective tree delta; this is not instrumentation of arbitrary reads/writes or an information-flow proof. Entire-commit admission is conservative and may reject otherwise safe work after unrelated commits. No transitive dependency learning or automatic conflict resolution is implemented.
- Git clones and trusted test subprocesses are not security sandboxes. A hostile repo, configuration, executable, test or OS process can escape ordinary workspace isolation. Use OS-level isolation for untrusted workloads. The existing test integrity gate is limited to tracked state; untracked test artifacts, external dependencies and machine state are not fully captured. `--trust-checks` is an explicit consent to execute local argv, not a sandbox.
- Receipt and source repositories must be trusted. SHA-256 is integrity addressing, not a signature. Ref observations are not permanent and malicious local modifications are out of scope. The protocol is not a distributed transaction, filesystem multi-file atomic commit, or a mechanism to overwrite a live checkout. No cross-platform parity or live GigaChat performance claim is made.

## Verification

```sh
python -m pytest --confcutdir=tests/offline tests/offline/test_transactions.py -q
python -m pytest --confcutdir=tests/offline tests/offline -q
```

See `forge_transactions_report.json` for the actual test-run status of this release. The experiments use real Git objects, actual subprocess checks, concurrent publishers and an injected process termination. No model calls are needed for composition/publication. No SWE-bench or live provider benchmark was run.

## Next architectural milestone

Bring the existing subagent/Goal output path into the same staged contract through an explicit adapter with committed-base provenance and shared verification. Then expand the unified effect journal to commands, provider requests and artifact publication with per-effect reconciliation, without pretending that arbitrary external effects support atomic commit. Prioritize a dependency-complete CI and measured end-to-end comparisons over additional speculative layers.

Final verification: 295 pre-existing offline tests passed (139.98 s), and the final separate run of all 21 new transaction tests passed (43.55 s), for 316 unique offline tests. An earlier targeted run was interrupted by the execution environment and is not included in this count. The full dependency-complete product suite and live provider tests were not run.
