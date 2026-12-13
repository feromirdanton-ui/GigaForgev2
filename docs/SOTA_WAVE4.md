# GigaForge SOTA Engineering — Wave 4: Evidence-Addressed Context Intelligence

2026-12-10. Base: GigaForge-SOTA-Wave3.zip. Package version remains 6.0.0. New exploration tools enabled in default ReAct registries, independently disableable; no claim of achieved SOTA.

## Why this wave

The existing L0 index, repo map and symbol Retriever remain valuable. The active ReAct tool contract had no ranged read despite its text compressor recommending one when a whole file was truncated. L0 symbol retrieval is not the same as ranked, addressable excerpts of the current worktree. Wave 4 adds that capability without replacing the existing index, memory, or coder slice pipeline.

## Implemented: Evidence-Addressed Context Compiler (EACC v1)

- `gigaforge/agents/context_compiler.py`: standard-library engine, fresh bounded scan of the active worktree on each call. Unicode lexical BM25 over non-overlapping 24-line passages, snake_case/CamelCase splitting, exact path affinity, stable tie-breaking. No embedding model or additional LLM call. Retains only query-term counts in passage scoring; per-file affinity computed once.
- Optional bidirectional **one-hop Python import graph** based on `ast.Import` / `ast.ImportFrom`, including relative imports, unique module aliases and simple `src/` layout. Ambiguous aliases are not guessed. This is import connectivity, not a fully resolved call/data-flow graph. Lexical retrieval covers listed text languages; graph expansion is Python-only.
- **Adaptive graph activation**: default `auto` enables expansion only for positive lexical support in fewer than three distinct top files; `graph:true` forces it and `graph:false` disables it. A graph-only excerpt is capped at one per result. The threshold is a transparent heuristic, not learned confidence; explicit hybrid can displace useful lexical excerpts, as observed in the diagnostic below.
- **Budgeted evidence selection**: deterministic novelty bonus for uncovered query terms, file diversity penalty and max two excerpts per file; select contiguous complete source lines near strongest matches. Render every excerpt with relative path, inclusive range, full SHA-256 of source bytes and reason. Total rendered payload including headers/footers is capped at 4,800 characters by default (roughly 1,200 tokens by the existing heuristic, not a provider-token guarantee). Skipped candidates are not evidence of absence. Excerpts normalize UTF-8 BOM and CRLF for display; digest covers original bytes.
- **Content-addressed evidence exclusion**: optional `seen` list of up to 64 `{path,start,end,sha256}` entries. A new search may omit an excerpt fully covered by a reference only if its file digest still matches. Changed content is eligible again. This is explicit client-carried evidence, not persistent episodic memory, and not a provider KV/delta-cache feature.
- **Exact range reads**: `read_range` reads requested 1-based inclusive lines with line numbers, source digest, EOF and truncation markers. At most 200 lines, 2 MiB input, 4,800 output chars. No partial source line is presented as complete. It never grants full-file overwrite authorization; `edit_file` still requires an exact fragment. Existing `read_file` semantics unchanged.
- **Bounded discovery**: at most 12,000 directory entries, 600 attempted eligible files, 8 MiB read, 192 KiB per indexed file, 12,000 passages, six hits by default. Hidden directories/files, common generated trees, selected sensitive filenames, symlinks, binary/non-UTF-8 files are excluded. When a `.git` marker exists, bounded `git check-ignore --stdin -z` honors ignored untracked paths; command failures fail closed. Tracked ignored files remain eligible. Direct range reads require a relative path, reject traversal/symlinks and do not read outside the root under normal non-adversarial use. The scan is not an atomic repository snapshot; concurrent file changes may make different excerpts refer to different moments. Symlink/path checks are not a hostile-code sandbox, and name filters are not a secret detector. Review repository content, prompt and traces before sending to a provider. The new tools return repository text as untrusted data; there is no guarantee against prompt injection.

## Wiring and compatibility

`ToolRegistry.install_defaults` adds `search_context` and `read_range` to both ReAct engines. Both are explicitly read-only, allowed in planning and parallel batches; they bypass the observation cache for fresh observations and are included in adaptive-policy repeated-read evidence. Text compressor selected for both, not builder diagnostics. Harness prompt describes the tools when registered. Tool UI display does not echo the raw excerpt. Trace/checkpoint data may still contain observations. Tools run bounded work in worker threads; asyncio cancellation cannot forcibly stop a thread already running, so limits are important. New tools are exploration actions, not executable finish-plan operations. Existing L0 Retriever, slice generator and memory remain unchanged.

Set `GIGAFORGE_CONTEXT_TOOLS=off` in the environment or `.env` before constructing a new default registry to disable both tools. Default `on`. This is a rollback switch for the feature, not byte-identical Wave 3 prompt restoration; use the actual Wave 3 archive for strict paired full-harness benchmarking. Custom registries are not automatically expanded.

Examples (tool action_input is a string containing JSON when structured):

```json
{"thought":"Locate the failing symbol","action":"search_context","action_input":"validateEmailAddress empty input"}
```

```json
{"thought":"Read the exact implementation","action":"read_range","action_input":"{\"path\":\"src/validator.py\",\"start\":40,\"end\":75}"}
```

`search_context` also accepts `{"query":"...","graph":true,"seen":[{"path":"src/validator.py","start":40,"end":75,"sha256":"<64 lowercase hex characters>"}]}` as its structured input. Use returned digest, not a guessed one. Use grep or exact reads for exhaustive investigation.

## Reproducible retrieval-only ablation

```bash
python scripts/evaluate_context.py --repo . --source-dir gigaforge \
  --cases docs/context_eval_cases.json --out context_report.json
```

The script copies just `gigaforge/` to a temporary directory, preserving relative paths; gold query files, tests and docs outside that directory are not searched. For each of eight hand-written localization queries with nine known line targets, compare lexical-only, forced hybrid and auto using the same budgets. File recall means any rendered hit in the target file; line recall means the actual target line is in a rendered excerpt. Report `docs/context_eval_report.json` records actual ranges and elapsed times. On the local source-only run:

| Mode | File recall | Exact line recall | Median elapsed | Mean chars |
|---|---:|---:|---:|---:|
| Lexical | 9/9 | 6/9 | 0.575s | 4748.2 |
| Forced hybrid | 9/9 | 4/9 | 1.213s | 4740.8 |
| Auto | 9/9 | 6/9 | 0.567s | 4748.2 |

All eight cases report partial coverage; the source caps deliberately exclude some content. This is a small non-held-out diagnostic, not statistical evidence of general superiority or model quality. Auto did not expand in these dense queries. Controlled offline sparse-query fixtures demonstrate that import-only dependencies can be retrieved when lexical-only misses them. The exploratory whole-worktree run (which also included the evaluation manifest/tests/docs) had different results: 8/9 vs 9/9 file recall, 6/9 vs 5/9 line recall for lexical vs forced hybrid. Prefer the source-only report to avoid direct gold-manifest contamination. Timing is local, sequential, no warm-up or randomized order, not production latency. No token usage or live model outcomes were measured.

## Verification

```bash
python -m pytest --confcutdir=tests/offline tests/offline -q
python -m compileall -q gigaforge scripts/evaluate_context.py tests/offline
# After installing the project's runtime dependencies:
python -m pytest -q tests/test_write_file_tool.py
python -m pytest -q
```

69 offline tests passed (46 previous + 23 new), including exact middle range of a 900-line file, invalid range rejection, digest consistency, path traversal/symlink rejection, real Git ignore behavior, sparse import graph retrieval, ambiguous imports, fresh content after mutation, evidence exclusion, deterministic output, bounds, and async tool adapters. One new runtime integration test and updated existing prompt assertions are included, but not executed: this environment lacks LangGraph and Tree-sitter dependencies. No live GigaChat, SWE-bench, or full production-path benchmark. No new required Python packages. Before deploying, evaluate paired full-harness outcomes, context selection quality, latency, cost and hidden-test acceptance on held-out tasks. Do not equate retrieval recall with task solve rate.

## Research context (inspiration, not reproduction)

- RepoCoder (EMNLP 2023): https://aclanthology.org/2023.emnlp-main.151/ — iterative repository-level retrieval and generation.
- GraphCoder (2024): https://arxiv.org/abs/2406.07003 — graph-based context retrieval for repository-level code completion.
- RANGER (2025): https://arxiv.org/abs/2509.25257 — graph-enhanced repository retrieval combined with lexical baselines.

## Next: Wave 5 and unresolved context work

Define a versioned policy experiment registry; record evidence, outcomes and cost per policy arm; select candidate policies on training tasks and promote only against independent holdout gates, with deterministic rollback. Add persistent content-addressed index and scoped invalidation, typed evidence memory of failed/successful hypotheses, richer symbol/call resolution, and a shared context budget across ReAct/portfolio. The current EACC intentionally rebuilds bounded lexical/AST state on each call; a persistent index, semantic embeddings, automatic context delta transmission, and hierarchical episodic memory are not implemented in this wave.
