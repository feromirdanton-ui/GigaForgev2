# Wave 9 — Evidence Virtual Machine (EVM v1)

Built on Wave 8. This release adds a bounded, typed interpreter for pure evidence transformations, an experimental incremental context path, and an acceptance receipt in the existing portfolio verifier. No new dependencies. It does not replace the ForgeKernel scheduler, LangGraph or the normal model reasoning loop.

## 1. Cognitive IR and two identities

`gigaforge/evidence_vm.py` implements an ordered, acyclic, single-assignment program of named input values and `Instruction(id, op, deps)` nodes. Operators have a fixed name, explicit version, typed argument list and output type. The types are exact JSON primitives/containers (text, int, bool, list, object, null). Floating-point values and non-JSON data are rejected. The interpreter checks the entire dependency/type structure before calling an operator. Forward references, duplicate IDs, cycles, unknown operations, bad signatures and resource-limit violations are rejected. Execution requires trusted registered Python functions; this is not a sandbox, and the registry has no model-provided executable code, external commands or dynamic imports.

There are two deliberately different identities:

- **Value identity** is the SHA-256 of canonical JSON bytes. Pure cache keys include operator name/version and ordered typed input value identities. A change that leaves an intermediate result equal allows downstream work to be reused (early cutoff).
- **Provenance identity** is a receipt hash including node identity, operator version, ordered dependency receipt hashes and value hashes, and the result type/digest. Provenance is recalculated even on a cache hit, so a changed source can change the terminal receipt without changing the terminal value.

These are local consistency hashes, not signatures, proof of causality, proof of semantic correctness or proof that a trusted operator actually ran. The operator must be deterministic and depend only on declared arguments; bump its version for semantic changes. The interpreter cannot enforce purity of arbitrary Python. Never register provider calls, tests, file writes, time-dependent operations or side effects as cached operators. It does not claim exactly-once effects or formal theorem proving.

The cache retains immutable serialized output values (LRU, default 1,024 entries/16 MiB, configurable to 8,192/64 MiB). Each result is decoded anew for the caller, so caller mutation cannot change cached values. Cache accounting measures serialized value payload, not total Python memory. A single value is limited to 4 MiB, graph values to 16 MiB, graph to 256 nodes and individual operator arity to 32. These are logical bounds, not preemptive CPU/memory enforcement. The in-memory cache is thread-safe; identical concurrent misses may evaluate twice. Failed executions are not cached. No persistent or cross-process cache.

```python
from gigaforge.evidence_vm import EvidenceVM, Operator, Instruction

vm = EvidenceVM((Operator('parity', '1', ('int',), 'int', lambda x: x % 2),
                 Operator('double', '1', ('int',), 'int', lambda x: x * 2)))
program = (Instruction('p', 'parity', ('x',)),
           Instruction('result', 'double', ('p',)))
a = vm.evaluate({'x': 1}, program)
b = vm.evaluate({'x': 3}, program)
assert a.value('result') == b.value('result') == 2
assert b.executed == 1 and b.reused == 1
assert a.receipts['result'] != b.receipts['result']
```

This borrows established incremental computation/early cutoff ideas, not a claim of algorithmic novelty over [Adapton](https://adapton.org/) or [Build Systems à la Carte](https://www.microsoft.com/en-us/research/publication/build-systems-la-carte/).

## 2. Incremental Context Compiler

`context_compiler.context_vm()` defines two pure operators: per-file token statistics for passage BM25, and Python AST import-name extraction. `compile_context(..., vm=vm)` reuses these derived values on successive searches. It still discovers files, applies ignore rules, reads and hashes current contents, checks bounds, computes corpus statistics, resolves import aliases from the current file set, ranks, extracts and renders current excerpts on every search. It does **not** memoize a complete search result or assume mtime equality. Changing a file recomputes its affected operations; changing the module set (e.g. renaming a file) rebuilds import resolution even if the importer is unchanged. The cache is based on normalized line values and passage size or path/body; displayed file identity still uses fresh raw SHA-256. An oversized derived value falls back to the original bounded calculation. No new LLM calls.

Enable explicitly in `.env` before constructing the tool registry:

```dotenv
GIGAFORGE_CONTEXT_TOOLS=on
GIGAFORGE_EVM_CONTEXT=on
```

Default `off`: no incremental cache. With `on`, each `SearchContextTool` instance has its own 2,048-entry/24 MiB logical cache. It retains derived source token/import data in process memory; keep it within the trusted tool lifetime. The new path is opt-in because cold starts cost more and typical production query frequency is not measured. No global mutable cache is introduced. Existing `read_range`, search outputs, limits and observation cache remain unchanged.

## 3. Portfolio acceptance receipts

`gigaforge/evidence_receipts.py` evaluates a three-instruction DAG: validate baseline check outcomes, validate candidate check outcomes, then combine with an explicit scope hash. The scope includes pinned base, task, allowlist, ordered test argv/witness contracts, timeout, resulting Git tree and canonical patch SHA-256. The receipt contains scope, two predicate hashes and terminal root. It excludes operational timings/log locations; the original report preserves them. Existing `_check_outcome` enforces definite and complete successful results. The EVM does not execute external checks or derive test semantics; independent fresh Git/subprocess verification still occurs first.

All newly selected portfolio winners, including Wave 8 memory replays, now receive a `gf-evm-acceptance-v1` receipt in `portfolio.json`. An inconsistent acceptance receipt prevents new winner publication. `reverify` validates any existing receipt before executing checks, independently applies the patch at the pinned base and performs checks again, and generates a new receipt on success. A changed timeout changes the scope and receipt. Older reports without an EVM receipt can still be reverified; their new verification result includes a receipt. A receipt is not a signature, and an attacker who can rewrite a report can recompute its hashes or remove the optional legacy field. The independent reverify path and trusted inputs remain mandatory for actual acceptance. Logs, provider billing, and environment identity are not attested by this receipt.

Inspect without running stored check commands:

```sh
python -m gigaforge.evidence_receipts /path/run/portfolio.json
```

This checks receipt consistency and the current `winner.patch` byte digest; it does not apply the patch, run Git or prove the test results are authentic. The ordinary trusted `reverify` path remains the verification authority. Report commands and repositories still require trust and real sandbox isolation for hostile code.

## 4. Measured diagnostic

```sh
python scripts/evaluate_evidence_vm.py --out docs/evidence_vm_report.json
python -m pytest --confcutdir=tests/offline tests/offline -q
```

A source-only copy of GigaForge, eight previous localization queries, explicit `graph=True`, alternating cached/uncached execution order. Three phases: initial sequence (first query cold, seven warm), eight warm queries, then eight queries after appending a comment to one file. Paired outputs compared as entire `Result` objects, including scores, ranges, digests and text. All 24 pairs matched exactly. All scans reported partial coverage due to the configured limits. No LLM calls, no provider benchmark. This run overlapped the offline test suite, so timings are local diagnostics, not controlled latency certification. The evaluation does not establish a speedup for default auto graph mode or all workloads.

| Phase | Pairs equal | Uncached median | EVM median | Hits / misses |
|---|---:|---:|---:|---:|
| Initial sequence | 8/8 | 1.302 s | 0.194 s | 3255 / 465 |
| Warm | 8/8 | 1.292 s | 0.180 s | 3720 / 0 |
| One-file edit | 8/8 | 1.350 s | 0.173 s | 3718 / 2 |

First truly cold query: 1.502 s uncached vs 1.672 s EVM (about 11.3% slower). First post-edit query: 463 cached operations, 2 misses. The warm median ratio is about 7.17x. Maximum logical cache payload was 2,898,268 bytes, 467 entries. The standalone synthetic graph confirmed early cutoff and changed provenance. See JSON for each measured pair.

## 5. Boundaries and next steps

This is a static pure-operation IR and limited verification predicate graph, not yet a full cognitive language, an inference engine for model-generated hypotheses, or a scheduler of external actions. It does not implement full graph demand slicing, cross-process persistent incremental state, causal reasoning, LLM-output reuse, proof of semantic correctness or migration of Goal/subagents. No actual provider or SWE-bench performance was measured. Product integration remains blocked by missing LangGraph/Tree-sitter dependencies; the native runtime still has the same dependency constraints. Keep incremental retrieval opt-in until representative live ablations, and retain the reference path. Future work: typed effect boundaries coordinated with ForgeKernel, authenticated external verification receipts, resource admission for effectful IR, persistent dependency-aware evidence with trust and invalidation, and a controlled live benchmark protocol across backends.

## 6. Verification record

The accumulated offline suite passed 219/219 before the last two inspection/tool-switch cases were added. The final targeted EVM/context suite passed 46/46, including those two new cases. Across the overlapping runs, 221 distinct test cases passed (197 prior + 24 new); the final 221-case suite was not rerun in one command. See `WAVE9_OFFLINE_RESULTS.txt`. The product integration attempt failed at the existing LangGraph dependency guard, before any provider or ReAct scenario executed.
