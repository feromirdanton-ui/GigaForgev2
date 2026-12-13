# Wave 10 — ForgeFusion: Operational Embodiment

## Purpose

Treat the harness as a model-facing perception/action interface: current affordances, task role, resource counters, action outcomes and independent verification. This is operational self-modeling, not consciousness or a claim that the model experiences a body. The host remains the source of authority. The model's verbal confidence never grants permissions.

## Implementation

- `gigaforge/cognitive_body.py`: typed tool effect vocabulary, shared read/cache admission sets, bounded `GF_RUNTIME_FRAME v1`, SHA-256 identity, agent/subagent role, current step and budget snapshots, requested model and runtime backend, allowed-by-episode tools, parallel members, recent three action outcomes, contract counters. Unknown numeric counters are null. Tool outputs are not copied into the frame. The `observed` status never asserts independent verification.
- ReAct builds fresh frames immediately before requests. The frame is included in context-window checks and budget estimates. It is not appended to persistent conversation history or checkpoints as an extra message. The digest and character count are recorded as telemetry. `requested_model` denotes the requested route, not a guarantee of which provider model ultimately served it. Budget snapshots precede reservations; the admission gates remain authoritative.
- Workflow `_ask` and patch continuations expose the same schema with phase-specific response interface, role, attempt and budget counters. This is not a claim that all workflow operations have a typed execution contract. Child pipelines retain their role across ReAct and ordinary phases.
- Graph tool outcomes mark errors/blocked calls as failures, including failed parallel member observations. Nonzero or timed-out `run_tests` results are not silently treated as success. Loop analysis can see failed observations.
- Native subagent fan-out: shared backend-neutral spawn codec preserves metadata/shared context; production runner reuses existing worktree lifecycle and task isolation. A2A fan-out has bounded concurrency, deduplicated named resource locks and stable result order. It does not support LangGraph branch checkpoints; resource locks are scoped to a call and are not OS sandboxing.
- Lazy thread-local Tree-sitter Python parser removes eager grammar loading from L0 and firewall imports. Actual structural operations still require the real grammar. No AST validation is replaced with a permissive fallback.

## Modes

```dotenv
GIGAFORGE_REACT_ENGINE=native
GIGAFORGE_SUBAGENT_ENGINE=native
GIGAFORGE_COGNITIVE_BODY=active
```

All default backend choices are preserved. `off` (default) does not build/send telemetry; `shadow` builds it and records digest/size but does not send it; `active` sends one fresh frame per request. Active mode consumes input tokens. Frames are host-produced user-message telemetry, not a cryptographic security boundary or an alternative to sandbox/guards. The new flag is not yet a gene in the existing EGEE registry; schema migration and independent policy evaluation are future work.

Native ReAct and native subagent dispatch can run via their APIs without LangGraph for tested scenarios. The standard runtime/CLI preflight, Goal approvals, and chat still require LangGraph; the full project installation still requires Tree-sitter for structural operations. No automatic migration or fallback occurs after a child may have executed. Existing native ReAct checkpoint identity is bumped to `gigaforge-react/wave10-v1`; use a new episode/database for incompatible prior state. Automatic product ReAct recovery remains unsupported.

## Verification

- Previously accumulated offline suite: 221 passed in 139.19 s during this wave (before final shared codec extraction).
- Final targeted command: 24 passed, 1 skipped (13 new pure frame tests, 9 new integration tests, 2 previously existing native ReAct integration tests; reference LangGraph scenario skipped).
- Tests execute shared ReAct nodes, real production strategy dispatch and SQLite checkpoints, real Git worktrees with controlled child authors, A2A locking, and workflow request/continuation handling. Model replies are scripted, not live GigaChat.
- Full default suite collection still fails with the explicit LangGraph preflight. Reference backend parity, real grammar-dependent AST operations, Goal/CLI startup and live benchmark quality are not verified here.

```bash
python -m pytest --confcutdir=tests/offline tests/offline -q
python -m pytest --noconftest tests/test_native_react_integration.py tests/test_forgefusion_integration.py tests/offline/test_cognitive_body.py -q
python scripts/evaluate_cognitive_body.py --out docs/forgefusion_report.json
```

The microbenchmark measures only frame construction in a representative in-process scenario (5,000 samples per case). Token counts use the existing rough chars/3 estimator; they are not provider tokenization. See `forgefusion_report.json`. No quality or latency superiority is claimed.

## Next: close the perception-action loop

Evaluate active versus shadow/off on held-out tasks with matched model, tools and budget. Measure action rejection, wasted calls, repeated observation, verification pass rate, cost and latency. Add authoritative effect receipts with explicit observed/verified/unknown transitions. Extend typed contracts to every workflow/Goal and model/tool adapter. Integrate task-only native runtime composition, then prove backend parity before default migration. Add resource/evidence/memory pointers to the body protocol only when the corresponding subsystem has reliable live state; do not dump raw memory into every prompt. Unify resource reservation, cancellation and reconciliation across root and child tasks. Preserve independent verification and operator-controlled policy activation.
