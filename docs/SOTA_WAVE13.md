# Wave 13 — ForgePredict v1

## Scope

ForgePredict is the first **predictive action contract** layer for built-in ReAct text mutations. It extends Wave 12's observational coordination with a host-derived prediction of a local action's immediate byte-level effect. It does not model arbitrary environments, learn a world model, execute speculative branches, or prove that a change solves a task. It does not introduce new privileges or new model calls.

The contract is inspired by the lost-update protection of conditional updates (see RFC 9110 §13.1.1, If-Match, https://www.rfc-editor.org/rfc/rfc9110.html#section-13.1.1). Unlike a correctly implemented transactional service, the filesystem checks here are optimistic point-in-time comparisons, not atomic compare-and-swap.

## Implementation

`gigaforge.predictive_actions` implements bounded regular-file snapshots (2 MiB limit, SHA-256 of raw bytes, file metadata consistency checks, O_NOFOLLOW when available for final path components). A snapshot distinguishes an absent file from an unavailable or unstable file. The existing path, read-only, tool and shell guards remain in force. The new layer is not a security sandbox, and the original tools resolve paths before the snapshot.

- **Observation binding.** `_remember_file_read` records the SHA-256 of the fully presented, uncompressed text. In shadow/active it also captures the raw byte hash of a fresh bounded snapshot whose normalized UTF-8 text exactly matches the observation. This is a point-in-time revalidation after the read, not a byte hash collected at the original read instant. Lossy UTF-8 decoding, truncation, changed text or an unavailable snapshot cannot grant the new byte identity. Exact path keys are used; full overwrite still requires the existing read permission. Whole-file writes after edits require a fresh read; mutation attempts that may have changed a file invalidate previous read evidence. The new identity maps are episode-local and not durable checkpoints.
- **Predictive mutations.** `write_file` binds the expected initial state (prior complete read or absent target) and computes the expected output hash from the text payload and platform newline conversion. `edit_file` prepares a unique fragment replacement (or explicitly requested replace_all) from a bounded source snapshot in active mode. It checks the source identity again before writing, including byte-only changes that leave normalized text unchanged. Shadow falls back to the existing text read on an unavailable snapshot.
- **Optional explicit precondition.** Both tools accept `expected_sha256`, a lowercase SHA-256 or `"absent"` for creation. If supplied, it is enforced even when telemetry is off or shadow. An explicit hash alone cannot authorize an existing whole-file overwrite: a complete current read is also required (off mode compares normalized text and the separately supplied raw-byte hash). `read_range` and `search_context` expose raw-file hashes that can be copied into an edit contract; a range alone does not authorize full overwrite. Existing fragment matching rules still apply.
- **Postcondition.** After one execution of the original writer, a new snapshot compares actual bytes to the predicted output. A mismatch or unavailable outcome is an error in active/explicit mode, but does not mean no change occurred. No automatic retry or rollback is attempted. A failed write that may have partially modified a file is marked `write_outcome_unknown`. The comparison establishes only local byte correspondence, not syntax, semantic behavior, or code correctness.
- **Runtime integration.** The shared native/LangGraph ReAct nodes retain structured `prediction` receipts in step records and emit `react.predictive_action` events. When both predictive and body modes are active, the latest mutation statuses are included in the ephemeral `GF_RUNTIME_FRAME`; active mode also supplies a short instruction and tool feedback. Shadow mode emits receipts without model-facing prediction feedback or implicit-precondition enforcement. Explicit guards are always enforced. The classic loop also captures receipts and corrects ordinary tool-error status; it is not the selected production backend. These fixes, text-kind routing for mutation observations and read-evidence invalidation after edits are shared even when the new prediction mode is off.

Receipt keys include `action`, `precondition`, `before_sha256`, `expected_sha256`, `actual_sha256`, `status`; early refusals may only contain status and reason. `matched` is an observed byte match, not independent code acceptance. `blocked`, `mismatch`, `unavailable`, `write_outcome_unknown` have distinct meanings. Ordinary tool guards can reject calls before the prediction contract is constructed. Receipts contain hashes/metadata, not source body, but may be sensitive and should remain within the task's trusted trace scope.

## Configuration

```dotenv
GIGAFORGE_REACT_ENGINE=native
GIGAFORGE_COGNITIVE_BODY=active
GIGAFORGE_PREDICT=active
```

Modes: `off` (default, no implicit file snapshots or enforcement), `shadow` (implicit telemetry, not enforcement), `active` (implicit and explicit pre/post checks). Existing permissions cannot be expanded by a contract. Active mode rejects unverifiable or oversized sources/outputs. The existing text writer normalizes newlines as before; no atomic replacement, fsync, mandatory lock, or cross-process transaction has been added. There remains a TOCTOU gap between checks and write, and a process can modify the file after the postcondition. Path/ancestor races, hardlinks, concurrent uncooperative writers, multi-file transactions, commands, patches applied outside these two tools and external APIs are not covered. The new receipt is not a signature and does not ensure durable persistence or exactly-once.

## Verification

```sh
python -m pytest --confcutdir=tests/offline tests/offline -q
python -m pytest --noconftest tests/offline/test_predictive_actions.py tests/test_predictive_integration.py tests/test_write_file_tool.py tests/test_edit_file_tool.py tests/test_read_file_tool.py tests/test_native_react_integration.py tests/test_forgefusion_integration.py tests/test_homeostasis_integration.py tests/test_collective_integration.py tests/test_parallel_tools.py -q
python scripts/evaluate_predictive_actions.py --iterations 200 --out docs/predictive_actions_report.json
```

Accumulated offline run: 293 passed (before the final two offline tests and integration refinements). Final targeted run: 100 passed, 1 skipped (LangGraph not installed), including all 24 new offline tests and 10 new native/tool integration tests. Thus 295 unique offline tests were exercised across the two runs; counts overlap, and there was no final all-suite rerun after the refinements. Native scripted ReAct tests use actual read/write tools and an injected change between reasoning calls. Additional tests cover malformed explicit hashes, changed bytes with identical normalized text, read-only permission, lossy/partial observations, missing/oversized/special files, outcome mismatch, partial write failure and current explicit whole-file overwrite. No live GigaChat or full LangGraph parity test was run.

The sequential local benchmark performs 1,800 real filesystem operations/scenarios (200 per combination of three modes and three cases). All 200 active stale-write cases were blocked without replacing the intervening content; shadow detected all 200 but deliberately performed the legacy write, off detected none. Fresh writes and 128 KiB edits completed in all modes. The timing report gives medians and p95 of local read/mark/write or edit calls, without model/network time, and includes the injected write in the stale scenario. The active median fresh-write time was about 0.391 ms vs 0.263 ms off; 128 KiB edit 0.912 ms vs 0.269 ms off. These are local synthetic timings and not a quality/cost benchmark. The mode remains opt-in pending representative workload evaluation.

## Next architectural milestone

Typed effect receipts across the wider workflow (including subprocess and patch application); scoped read/write sets with isolated staging and validated publication; causal links between evidence addresses, actions and observed changes; scoped durable reconciliation for unknown outcomes. Future work should integrate these with ForgeKernel, Resource Envelope, EVM and ForgeCollective before introducing learned action prediction or speculative planning. No automatic replay of ambiguous actions, new privileges, or autonomous goal changes are implied. Native Goal migration and real benchmark evaluation remain open.
