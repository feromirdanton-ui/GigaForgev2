# Wave 8 — Cognitive Memory Fabric: Evidence-Addressed Repair Memory (EARM v1)

Wave 8 adds a dependency-free, opt-in persistent memory to the evidence-gated portfolio. It is intentionally distinct from `gigaforge.core.memory`, which stores similarity-based task outcomes for planner prefixes. Existing `run` and portfolio defaults are unchanged. EARM does not require LangGraph, Tree-sitter, embedding models, or a provider for storage or replay.

## 1. Design and trust boundary

Treat a past repair as a **candidate**, never as a proof of current correctness. The scope key is SHA-256 of a canonical JSON record containing the exact task text, canonical repository path, full pinned base commit, sorted source allowlist, ordered current check definitions (argv and witness flag), per-process timeout, an operator-defined verification environment identity, and schema version. Any change in these inputs creates a different scope. The environment label should identify dependency versions, platform, fixtures, and verifier protocol. It is not an automatically measured environment fingerprint. No semantic normalization of tasks is used, and there is no cross-commit or cross-repository replay.

The SQLite table stores a record per `(scope, resulting Git tree)`. Positive evidence includes the canonical patch bytes and SHA-256; negative evidence retains only the tree and receipt digest, not a patch. The receipt digest binds the scope, tree, patch SHA-256, baseline and candidate check records. Source records are in the original run artifacts; the DB is not a full receipt archive. Hashes are content identities, not signatures or authenticity guarantees. Repeated verification of the same tree updates the existing record and does not fabricate independent trials.

Only actual verifier outcomes in the current portfolio invocation enter memory. A successful record requires a complete valid sequence of checks; a definite failure requires intact source, no timeout or process error, a valid exit 0/1 contract, and a final failed check. Missing or indeterminate observations are not stored as semantic failures. This distinction assumes the operator's trusted commands use exit 1 for the intended failure (not setup problems). An outcome changing from pass to fail or from fail to pass marks the tree as conflicted and removes the reusable patch. Conflict remains until explicit DB removal or bounded eviction. Negative/conflicted entries are observational metadata, not directives to skip verification of a new candidate. This is not a causal inference engine.

## 2. Memory modes and replay path

- `off` (default): no memory reads or writes.
- `shadow`: after a successful baseline check, query exact-scope hints and record what might have been reused; run normal authoring, admission and verification unchanged, and learn verified/definite-negative outcomes. Storage has some overhead. A shadow hit does not demonstrate that a replay would pass today.
- `replay`: after the same baseline checks, try up to three positive, non-conflicted exact-scope patches (shortest bytes, then tree order). Verify patch size and digest, clone the pinned commit, apply the patch within the **current** source allowlist, validate canonical bytes and resulting Git tree, and execute the **current caller's** check argv. The DB never supplies executable check commands. If all checks pass, publish `winner.patch` and a compatible `portfolio.json` with `source=memory_replay`, `allocation=0`, `tokens=0`, no author invocation and no resource claim. Existing `reverify` accepts this report. Otherwise try the next hint or fall back to normal authoring. Replay never applies the patch to the source repository.

A successful replay means the supplied checks pass, not that the patch is semantically correct for every use case. A memory DB must be trusted, local, and stored outside the source repository and run output. Real Git clones are not hostile-code sandboxes; remembered source code executes indirectly through trusted verification just as fresh candidates do. Tests and their dependencies must be protected by the source allowlist and supplied by a trusted operator. Replaying a malicious patch may be dangerous even if it passes the allowlist. Do not share an untrusted DB or execute checks against an untrusted repository without external isolation. The file-permission check is not a defense against a malicious local user who can modify the containing directory.

Memory modes require a regression check and a witness which fails on the baseline and passes after repair. Matrix training disallows memory, and replay requires fixed, non-exhaustive scheduling. Use `off` on independent holdout tasks unless the explicitly preregistered experiment is evaluating memory. The ordinary scheduler, EGEE and ReAct do not automatically learn from these records. There is no cross-task transfer or learned generalization yet.

### Bounded storage and failure handling

The logical store holds at most 256 records and 32 MiB of patch payload, with each patch at most 2 MiB. In a single SQLite transaction, retain recent records with conflict markers prioritized; evict excess records. SQLite allocated file size may be larger than logical payload (including WAL/SHM and free pages). Only three bounded hints are returned. The DB is opened using WAL and `synchronous=FULL`. On POSIX, the DB and existing sidecars must be owned private regular single-link files, created at mode 0600 for a new DB. Windows needs operator-controlled filesystem ACLs. The parent directory must exist and be trusted. Task/check text is represented by hashes in the DB, but patches can contain proprietary code or sensitive information; hashes are not anonymization. Use an appropriately protected directory, backups and deletion policy. This is not encrypted storage.

Integrity or storage errors are visible in the report and degrade to normal authoring. A check with an unknown outcome is never used to store a negative observation. In the case of simultaneous runs, SQLite serializes updates; fresh independent verification remains the acceptance authority. No global exclusive replay lease is claimed. There is no automatic deletion of externally retained reports. For manual reset, stop all users of the DB and remove the DB and its SQLite sidecars.

## 3. Usage

First record evidence with a shadow run:

```sh
python -m gigaforge.portfolio "Fix multiplication" \
  --repo /path/to/clean/repo --out /path/runs/first \
  --budget 40000 --candidates 2 --parallel 1 --allow src \
  --check '["python", "-m", "pytest", "-q", "tests/test_regression.py"]' \
  --witness '["python", "-m", "pytest", "-q", "tests/test_bug.py"]' \
  --memory-mode shadow --memory-db /path/private/evidence.sqlite3 \
  --memory-context "linux-py311-lockfile-and-verifier-v1"
```

Use the exact same task, repo path, commit, allowlist, checks, timeout, and context for an intentional retry; use a new `--out` directory, and replace `--memory-mode shadow` with `--memory-mode replay`. The first run needs a configured model provider for authoring. The replay path itself needs no model if a remembered repair passes. The source repository remains untouched in both runs. Inspect counts without exposing patches:

```sh
python -m gigaforge.evidence_memory /path/private/evidence.sqlite3
```

`portfolio.json` includes mode, scope, before/after counts, hit identifiers, attempted replay outcomes/check receipts, storage or indeterminate-evidence errors, and `reused`. The usual resource envelope and reported usage counters distinguish a replay from a fresh author run. In a successful replay, there is no additional reservation or author invocation; verification still takes time and local compute. Reports can still include sensitive check commands and logs; treat them as trusted artifacts. No scheduler training matrix is populated from replay rows.

## 4. Evaluation protocol

```sh
python scripts/evaluate_evidence_memory.py --cases 6 --out docs/evidence_memory_report.json
python -m pytest --confcutdir=tests/offline tests/offline -q
```

The evaluation uses six distinct tiny Git repositories and a controlled stub author returning a known patch and 20 artificial reported tokens. Four runs per case: cold shadow, repeated off, repeated replay, and replay with changed environment identity. Real Git clone/apply and Python subprocess verification execute in every run; only authoring is injected. The order of the repeated off/replay runs alternates. Reported token values and reservation caps are synthetic, not provider usage. The experiment diagnoses exact-repeat reuse, **not** task-solving capability or cross-task transfer, and does not estimate an overall hit rate. Timing on these tiny tasks is dominated by Git and tests, not LLM cost.

Measured results from the included run (24 trials):

| Mode | Verified | Author adapter calls | Reserved units | Median seconds |
|---|---:|---:|---:|---:|
| Cold shadow | 6/6 | 6 | 6000 | 3.223 |
| Repeated off | 6/6 | 6 | 6000 | 3.242 |
| Repeated replay | 6/6 | 0 | 0 | 3.189 |
| Changed environment identity | 6/6 | 6 | 6000 | 3.271 |

All six exact-repeat replays passed; all six changed-identity requests fell back to the author. All 24 runs passed the current verifier. Do not extrapolate a general cost reduction from these deliberately repeated tasks, or infer a meaningful speedup from the small timing difference.

The offline tests cover scope invalidation, positive and negative outcomes, conflict quarantine, bounded storage, corruption handling, trusted check replay, integration with the resource envelope, reuse without authoring, independent model-free reverify, changed external state, and rejecting inappropriate modes. The full offline suite passed 197/197 tests on Python 3.13.5 (26 additional tests versus Wave 7). The full runtime still needs the project's normal dependencies and real provider evaluation; the native ReAct integration command was blocked by the test suite's LangGraph dependency guard, and the Tree-sitter grammars are also missing in this environment.

## 5. Research directions, not implemented in this wave

The design is motivated by evidence lifecycle and verified reuse; see [CTIM-Rover](https://aclanthology.org/2025.realm-1.30/), [REM](https://arxiv.org/abs/2610.27377), [TwinMem-Agent](https://doi.org/10.1145/3803437.3807664), and [Bazel remote caching](https://bazel.build/versions/7.3.0/remote/caching?hl=en). EARM is a deliberately conservative local mechanism, not a reproduction of these papers or a claim of novelty/prior-art superiority. Next, consider content-addressed, dependency-scoped evidence transfer across commits; an explicit observation/action/result graph with source anchors (not unsupported causality); typed, budgeted advisory retrieval for ReAct; and chronological holdout evaluation such as SWE-Bench-CL. Any cross-task advice must be evaluated against a no-memory baseline and must never bypass independent verification. A separate evidence VM and coordinated scheduler/EGEE learning remain future work.
