# Wave 22 — ForgeNavigator: directional, evidence-bound import navigation

## Scope

Wave 22 extends the existing context compiler and ForgeSynapse cursor
protocol, not the execution engine or tool registry. It gives the model an
explicit bounded **one-hop static Python import candidate** navigation mode.
It does not infer a runtime call graph, data flow, causation, correctness,
learned value of information or the correct solution to the task. There is
no new model request or authority to mutate files. Off remains the default.
The old unanchored lexical/undirected search remains available.

## Protocol

Enable the existing navigation and context tools:

```dotenv
GIGAFORGE_RUNTIME_PROFILE=native
GIGAFORGE_CONTEXT_TOOLS=on
GIGAFORGE_NAVIGATION=active
GIGAFORGE_EVM_CONTEXT=on
```

First acquire a current anchor using `read_range` or `search_context` (their
output contains the full-file SHA-256). A focused search uses this form;
`<observed digest>` is a placeholder for 64 lowercase hex characters, not an
accepted value:

```json
{"action":"search_context","action_input":{"query":"calculate","focus":{"path":"pkg/controller.py","sha256":"<observed digest>","direction":"imports"}}}
```

`imports` means candidate local modules referred to by import statements in
the anchor. `importers` means files with a static import candidate resolving
to the anchor. `query` (1–4000 characters) ranks excerpts within the related
set; it does not invent an edge. Non-lexical candidate files remain eligible.
Each returned hit retains its source address, full-file digest and exact text.
Forward hits include an `anchor-import-line` witness in the anchor; reverse
hits include `import-line` and are centered on that statement's start. For
multi-line imports, read the complete statement separately if necessary.
The output header includes the anchor's path and SHA-256. A matching digest
is a current version check, not proof that the model previously read the file.

The `focus` object accepts exactly `path`, `sha256`, and `direction`. The path
must be a relative `.py`/`.pyi` path, at most 512 characters, without empty,
traversal, control-character or backslash components. Focus requires active
navigation and cannot be combined with a `graph` option. Manual `seen` still
works; an explicitly nonempty list bypasses automatic cursor creation.
Otherwise the returned `next_cursor` can be passed by itself:

```json
{"action":"search_context","action_input":{"cursor":"<actual next_cursor>"}}
```

The immutable branch pins the query, focus path, digest, direction and already
returned addresses. Existing 16-cursor / 8-page / 48-range bounds and the
4,800-character wire cap remain unchanged. A new search can change direction
or use a returned file as the next anchor. A changed/unavailable anchor fails
closed and invalidates matching focused branches in the episode (same path,
digest and direction); unrelated branches remain usable. This is a local
optimistic check, not a filesystem-wide atomic snapshot. Concurrent changes
between reads can still affect results. Cursors are not persisted across
processes. A failed parse yields partial coverage; an empty search is not
proof of absence.

## Implementation and boundedness

- One compiler, common `Limits`, discovery, Git-ignore filtering, source
  reader, ranking, excerpts, evidence addresses, novelty filter, EVM and
  collective publication path. No new tool or additional LLM call.
- Validate anchor against the discovered permitted paths and load it first.
  The existing per-file/total byte and file limits still apply (default 192
  KiB per file, 8 MiB total, 600 attempted files, 12,000 discovery entries).
- Rebuild module aliases from **all discovered permitted paths**, not only
  loaded files. If an alias maps to multiple candidates, do not guess even
  when one is outside the read budget. A truncated discovery cannot rule out
  undiscovered ambiguity.
- Forward mode parses the anchor and reads only candidate files in the
  discovered scope. Reverse mode loads bounded Python files and examines
  their AST import candidates; only passages containing a relevant statement
  start are ranked. Non-Python docs do not consume reverse scan bytes.
- The existing BM25/identifier ranking is applied to the focused corpus;
  reverse candidates center the excerpt on the import start rather than a
  lexically dense but unrelated line. At most one witness per passage is
  selected, so multiple imports in one passage may need a separate exact read.
- EVM adds a pure `import_sites` operator with file path and current text as
  inputs. It caches the parse result and candidate module names + line numbers,
  not filesystem edges. Alias resolution is rebuilt each search, so mutations
  and newly discovered ambiguous aliases invalidate previous associations.
  Failed AST parsing is reported as partial; resource failures are not cached
  as successful absence. The old `imports` operator keeps its name-set output.
- Forward/reverse observations remain read-only; partial source observations
  do not grant full overwrite permission. ForgeCollective receives the same
  source-address references, not a new unverified claim or a grant of access.
- Both classic and shared native/graph ReAct use the existing prompt builder.
  Existing navigation-aware ForgeIntelligence can recommend continuing an
  issued live cursor; budget/permission/context guards remain in control.

## Limits of the static graph

The AST recognizer sees syntactic `import` and `from ... import ...` candidates
(including nested and conditional statements). Local file-name conventions
include regular paths, `src/` layout and package `__init__` aliases. The
resolver is intentionally not Python's import machinery: it does not execute
modules, distinguish an imported attribute from a possible submodule in every
case, infer dynamic imports or resolve arbitrary `sys.path`, namespace,
re-export, plugin or call semantics. A matching candidate is not a proof that
an import executes or a symbol is used. It is not a security sandbox. The
scope is restricted by existing automatic discovery and cannot recover files
outside that scope. Huge files, syntax errors, skipped names, symlinks, Git
ignored files, bounds and ambiguous modules can suppress results. The header's
coverage describes the bounded scan, not completeness of program semantics.

## Experiment and continuity

`GIGAFORGE_NAVIGATION=active` now refers to protocol `gf-navigation-v2`;
this deliberately changes active Goal continuity identity so old active
checkpoints are not silently resumed under changed behavior. Off identity is
unchanged. No additional EGEE locus is needed: the existing `navigation`
setting gates the new protocol. Apex measures source identity, so historical
and new implementations require different preregistered environment hashes.
There is no automatic promotion of the new navigation mode.

```bash
python scripts/evaluate_import_navigation.py --iterations 30 \
  --out docs/forgenavigator_report.json
```

A deterministic 149-file fixture (one controller, six outgoing targets, six
importers, 96 Python distractors, 40 Markdown distractors) compares identical
query text in auto/forced undirected/focused modes, each with and without a
warmed EVM. The focused arms additionally receive the current anchor identity
and the requested direction. Each arm has 30 repetitions; there are 360
measured calls. The initial known-anchor observation is not timed. No external
API, real LLM, provider tokenizer or independent SWE-bench task is involved.
The fixture measures static retrieval and local latency, not total task cost.
The new header/edge metadata increases observation length in this fixture.

Forward focus finds all six intended files where both legacy modes find none,
reading seven files and 334 bytes instead of 149 and 45,284. Reverse focus
finds the same six importers as legacy auto, but ranks six actual witness
passages rather than 149 general passages; cold AST parsing is slower than
legacy auto here. Warm EVM comparisons use matching warmed-cache controls.
Exact timings, output lengths, cache statistics and compiler hash are in the
JSON report. A lexical query may be better for other tasks; no universal
performance or quality improvement is claimed.

## Test reproduction

```bash
python -m pytest --confcutdir=tests/offline tests/offline -q
GIGAFORGE_RUNTIME_PROFILE=native python -m pytest --noconftest \
  tests/test_import_navigation_integration.py tests/test_navigation_integration.py -q
```

New checks cover direction, nonlexical targets, tight file/passages bounds,
source-root aliases, multi-line import witnesses, ambiguous unread aliases,
AST failures, warm EVM freshness and parity, malformed anchors, ignored and
symlinked paths, wire limits, cursor pinning and invalidation, manual novelty,
and actual scripted native/classic ReAct with permission and budget checks.
The native CI job includes the new integration file. LangGraph parity and
live GigaChat task quality were not evaluated in this environment.
