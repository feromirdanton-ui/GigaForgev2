# Wave 11 — ForgeHomeostasis v1

## Scope and design

This release continues Wave 10 from the exact distributed archive. The goal is operational self-regulation, not consciousness, self-preservation or authority beyond the assigned task. Three host-owned feedback mechanisms are implemented: (1) a request-only sensory view, (2) bounded reflex telemetry, and (3) atomic *admission* and truthful per-member feedback for parallel tool batches. There is no claim of transactional rollback of tool effects.

### Sensory coalescing

`gigaforge.homeostasis.sensory_view` inspects at most 64 recent step records. A previous full observation is replaced by a short reference only if it and the next observation are successful, consecutive calls to the same cacheable read tool with identical arguments and identical displayed values, and the later observation is an actual cache hit. The host records the message index and SHA-256 of its rendered observation; a mismatch disables coalescing. The newest full observation in a chain remains unchanged by this pass. The original state and transcript remain intact; existing context-window compaction can independently shorten the outgoing request. This is not a cache of model responses, and does not skip a newly requested action. The existing content-addressed cache still checks workspace freshness; concurrent out-of-band writes are not transactionally isolated.

### Reflex telemetry

`reflex_snapshot` emits a bounded count of consecutive failures and consecutive identical cached reads. Two or more failures produce `reconsider_failed_action`; two or more repeated cache hits produce `seek_new_evidence`. Other cases are `nominal`. These signals are advisory and do not authorize actions or force additional calls. The frame carries no raw tool results, arguments or thoughts. A partial batch outcome is distinguished from either total success or total failure. Reflex hints reach the model only when both the body and homeostasis modes are active. Shadow mode emits measurements but changes no request text. The shared ReAct nodes serve both native and LangGraph backends; the native path is tested locally.

### Parallel admission and cancellation

A malformed member no longer silently disappears. A batch is rejected as a whole before execution if any member is malformed, unknown, not read-only, or blocked by the applicable read-only and shell guards. Valid batches still execute concurrently; each member's result is retained in order, and mixed outcomes set `ok=False` with explicit `parallel_outcomes`. This is an intentional compatibility change from the previous classic loop's misleading `ok=True` for mixed results. Cooperative cancellation propagates rather than being converted to a tool error. Pending coroutine siblings are cancelled and awaited; already-completed remote requests, subprocesses or blocking threads cannot be guaranteed to roll back or stop. Existing JSON repair compatibility is retained.

## Activation

```dotenv
GIGAFORGE_REACT_ENGINE=native
GIGAFORGE_COGNITIVE_BODY=active
GIGAFORGE_HOMEOSTASIS=active
```

`off` is the default for homeostasis. `shadow` records proposed coalescing and reflex events but does not change model requests. Parallel admission and reporting fixes are unconditional, including the classic loop. The classical loop does not receive sensory coalescing or reflex frames. No new required dependencies.

## Reproduction

```sh
python -m pytest --confcutdir=tests/offline tests/offline -q
python -m pytest --noconftest tests/offline/test_homeostasis.py tests/test_homeostasis_integration.py tests/test_parallel_tools.py tests/test_forgefusion_integration.py tests/test_native_react_integration.py tests/offline/test_cognitive_body.py -q
python scripts/evaluate_homeostasis.py --out docs/homeostasis_report.json --iterations 2000
```

Full accumulated offline run: 252 passed in 139.84 s. Targeted run: 64 passed, 1 skipped (LangGraph unavailable). These suites overlap; their counts should not be added. The new targeted tests include an actual native ReAct episode with a scripted provider and real content-addressed cache, file mutation, budget reservation matching outgoing message text, malformed batch rejection, guard rejection, and cooperative cancellation. Existing test expectations for partial batches have been corrected to check both the failure and the preserved successful observation.

The synthetic benchmark in `homeostasis_report.json` uses 3, 10 and 30 reads, each with a roughly 3.3k-character observation. It reports exact request character counts and the harness's rough characters/3 token estimate, not tokenizer or provider usage. It excludes the body-frame overhead, existing context-window compaction, tool/cache I/O and network. Repeated reads show 63.8%, 86.4%, and 92.8% character reduction respectively; distinct reads are not coalesced. Thirty consecutive reads are a stress case rather than a normal default ReAct episode. This is not a quality or latency benchmark of GigaChat.

## Research context and future work

SWE-agent's agent-computer-interface work motivates improving feedback and history management; OpenHands' stuck detector is another example of monitoring repeated action/observation pairs. Our method specifically combines validated cache hits with exact request-position evidence and an immutable canonical history.

- SWE-agent: https://arxiv.org/abs/2405.15793
- OpenHands stuck detector: https://github.com/OpenHands/software-agent-sdk/blob/main/openhands-sdk/openhands/sdk/conversation/stuck_detector.py

Next: a scoped, typed multi-agent blackboard with evidence provenance and freshness; parent-visible task/resource states; prediction versus measured action effects; live A/B testing of reflex usefulness; migration of Goal only after parity tests. These are not delivered in this release. Full LangGraph parity, live GigaChat runs, real tokenizer measurements and end-to-end task-quality comparisons remain unverified. No stateful self-preservation objective is introduced.
