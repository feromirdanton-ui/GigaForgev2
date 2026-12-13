# Wave 21 — ForgeSynapse: evidence-addressed search navigation

## Scope and design

ForgeSynapse extends the existing context compiler, ReAct prompt, metacognitive
controller and EGEE/Apex experiment controls. It adds no new execution engine,
model call, learned confidence estimator, persistent memory store or automatic
write permission. This wave addresses a specific navigation bottleneck rather
than claiming learned value of computation without a live task outcome dataset.

The previous `search_context` interface supports a manually supplied `seen`
list of path/range/SHA-256 references. Repeating the original query is not
pagination. On large ranked pools, the previous compiler also filtered `seen`
**after** limiting the selection frontier. A dense set of already observed
passages could occupy the entire frontier, concealing relevant lower-ranked
passages. The new compiler removes fully covered current-digest excerpts
before capping the selection frontier. This bug fix applies even when the new
navigation mode is off. No change to the default no-`seen` ranker is intended.
The candidate pool, graph expansion, per-file diversity limits and character
bounds remain finite; the search is not exhaustive.

## Protocol

```
GIGAFORGE_NAVIGATION=off     # default, legacy query interface
GIGAFORGE_NAVIGATION=active  # emit continuation cursors
GIGAFORGE_CONTEXT_TOOLS=on
```

Call `search_context` normally with a query string or a JSON object containing
`query` and optional `graph`. Example ReAct output (the identifier here is a
placeholder, not a valid cursor):

```json
{"thought":"Need the related implementation","action":"search_context","action_input":{"query":"validate_email","graph":true}}
```

The tool returns ordinary evidence excerpts and a small footer with a
24-character `next_cursor`. If more evidence is useful, the model may call:

```json
{"thought":"Inspect further ranked evidence","action":"search_context","action_input":{"cursor":"<actual next_cursor from observation>"}}
```

A continuation contains **only** the cursor. The original query and graph
setting are pinned; mixing cursor with `query`, `seen`, or `graph` is rejected.
A new plain query starts a new branch at the first page. Explicit nonempty
manual `seen` remains supported without automatic cursor issuance.

The cursor addresses a host-owned, episode-local immutable branch. Its state
contains the query, graph setting, page number and exact addresses of returned
excerpts (path, line interval, full-file SHA-256), not file contents, chat
history, model thoughts, executable commands or test claims. A fresh random
session salt separates episodes, and identical branch content within a
session produces a stable cursor. It is not a security capability or a signed
receipt. No cursor crosses a ReAct episode or worktree; the shared graph and
classic driver clear the local session at episode construction. Expired,
unknown and malformed cursors give a bounded error; restart the query.

Every page reruns the current bounded compiler. A prior range is excluded only
if its path and full-file digest still match and its excerpt is fully covered.
Changed bytes make the file eligible again. This is not a filesystem snapshot;
concurrent mutations can still affect a scan. The existing EVM cache may reuse
pure passage and import computations, but complete search results are not
memoized. A continuation uses the same normal permission, tool, context and
resource guards. Partial reads never authorize whole-file overwrite.

Bounds per episode:

* 16 live cursors (LRU eviction, with matching observation digests evicted).
* At most 8 pages per branch, at most 6 excerpts per page (48 returned ranges
  maximum; existing 64-reference validation remains).
* 4,800 characters for each complete search observation, including the
  continuation footer; 200 characters reserved for that footer in active mode.
* Independent immutable branches allow concurrent read-only calls. Replaying a
  valid cursor against unchanged files returns the same next page and cursor;
  it does not consume an invisible mutable offset. Cancellation cannot issue
  a cursor after the tool coroutine is cancelled; a previously launched
  bounded local worker thread may still finish its read computation.

An empty page or reached limit does not prove that the repository contains no
more relevant evidence. A narrower or fresh query, `grep` or `read_range` may
be needed. Earlier observations can be compacted out of the model's context;
restart a query to revisit them. Cursor state is not persisted in checkpoints,
so after a process restart the user/model must restart search. No new recovery
boundary is added.

## ForgeIntelligence connection

If `GIGAFORGE_INTELLIGENCE=active` and `GIGAFORGE_ADAPTIVE_REACT=active`,
consecutive successful `search_context` actions with identical input and
identical output may trigger `continue_navigation`. The controller requires a
live cursor bound to the exact SHA-256 of that host-issued observation. Text
that merely resembles a cursor cannot trigger the recommendation. Available
local tools, budget headroom, contract priority and context-window checks still
apply. The same Wave 19 request-local advice machinery can defer an existing
`repeated_read_observation` probe once. Cache-repeat and navigation advice share
one deferral opportunity and the original two-hint episode quota. If the advice
is discarded for context pressure, normal routing is restored; persistent
repetition may escalate on the next step. In shadow, only the recommendation
is recorded. No extra action or model request is launched by the advice.

The classic runner receives continuation support but not the Wave 19 shared
graph metacognition machinery. Native integration exercises both runners.
LangGraph shares the graph nodes but was not installed for the reference run.

## Experimental evolution and continuity

`Genome.navigation` is a fifth single-locus setting (`off|active`). Off is
omitted from identity fields to preserve Wave 1–20 genome and plan IDs, and
explicitly pinned in each new trial environment. Existing registered plans
can regenerate trial specs; old exported specs lacking the new explicit pin
are rejected by Apex rather than inheriting an unregistered environment value.
Apex checks the actual environment and includes navigation mode in diagnostics.
Non-off mode and protocol version are bound into the attested Goal continuity
identity; the cursor session itself is not part of durable Goal state.

For a controlled paired comparison, keep all other genome loci and external
environment factors fixed, and preregister train and holdout tasks using EGEE.
The new control is only eligible for promotion after a complete independent
Apex/EGEE evaluation with the existing quality, cost and statistical gates.
This wave performs no live comparison and no automatic promotion.

## Reproduction

```
python scripts/evaluate_navigation.py --iterations 30 \
  --out docs/forgesynapse_navigation_report.json
```

Optional `--baseline-zip /path/to/GigaForge-SOTA-Wave20.zip` loads the compiler
from a **trusted** historical archive and reproduces the frontier regression.
Do not supply an untrusted archive: this optional comparison imports Python
code from it. The report includes the baseline archive and source hashes.

The fixed corpus has 42 short files with the same lexical identifier. Three
repeated searches return six distinct ranges; manual `seen` and cursors both
return 18, including the fixture target `mod17.py`. The cursor protocol sends
85 action-input characters instead of 2,127 for manual `seen`; including tool
observations it sends 3,454 instead of 5,097 characters. These counts exclude
common opening prompt, the added navigation instruction, outer ReAct envelopes
and later context repetition; they are not provider token or cost savings.
The measured local search latency is reported rather than claimed as an
improvement. The dense fixture uses 160 already observed passages. The real
Wave 20 compiler returns no hit; the Wave 21 compiler returns `target.py`.

```
python -m pytest --confcutdir=tests/offline tests/offline -q
GIGAFORGE_RUNTIME_PROFILE=native python -m pytest --noconftest \
  tests/test_navigation_integration.py tests/test_intelligence_integration.py -q
```

Tests exercise actual files and compiler, EVM parity, immutable cursor replay,
changed bytes, session and root isolation, malformed/expired tokens, bounded
pages, cancellation, manual seen compatibility, real ReAct prompt delivery,
parallel branches, read-only authority, global deferral quota, fake cursor text,
continuity identity and EGEE/Apex pinning. They use scripted providers; no
live GigaChat, provider billing, SWE-bench or learned transfer claims are made.
