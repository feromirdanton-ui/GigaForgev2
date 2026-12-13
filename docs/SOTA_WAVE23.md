# Wave 23 — ForgeCompass: goal-conditioned evidence feedback

## Scope and rationale

The existing goal-contract checker was invoked at ReAct `finish`. A model
could write an artifact, lose a requirement on its next edit, and discover
that only after attempting to finish. Worse, an exhausted correction loop
could still label the last rejected finish as `finish_action`. Wave 23 reuses
the existing artifact predicates rather than introducing a competing
interpretation of the goal.

The new mechanism is **bounded early artifact-contract feedback** in the
shared native/LangGraph ReAct workflow. It is not a general hypothesis
engine, code-test planner, proof of user intent, full verifier, or learned
value-of-information estimator. Ordinary lexical/import navigation remains
unchanged. No additional generation call or tool is introduced.

## Configuration

```dotenv
GIGAFORGE_RUNTIME_PROFILE=native
GIGAFORGE_COMPASS=active
GIGAFORGE_CONTEXT_TOOLS=on
GIGAFORGE_NAVIGATION=active
```

`off` (default) does not compute early checks. `shadow` computes/records
bounded snapshots but does not add the hint to the model request. `active`
may append a request-local hint if the existing budget and context guards
admit it. Compass does not require navigation, Cognitive Body, or
ForgePredict; it works alongside them without adding new permissions.
The classic loop does not yet emit early Compass feedback. Terminal
contract-status fixes apply to classic and shared graph execution regardless
of Compass mode. A read-only planning episode is not required to produce
an artifact; the existing downstream authoring/verification gates remain
responsible for the resulting work.

## Execution and evidence

1. Extract the existing `Requirement` objects from the task goal once, only
   when writes are enabled and mode is non-off. The existing extraction rules
   are heuristic, primarily for text/HTML artifacts. They can over- or
   under-approximate intent and may include derived completeness conditions.
2. Before the next `reason` request, inspect the previous host step. Only a
   successful reported `write_file`, `edit_file`, or `create_file` is a trigger.
   Recheck the distinct paths reported written by this episode, never all
   preexisting files. An error/blocked action does not trigger a pulse.
3. Sample bounded regular text files, rejecting traversal, sensitive path
   names, control characters, aliases/symlinks, non-regular files, malformed
   UTF-8, NUL-containing files, missing files and over-limit snapshots. Hash
   the original bytes with SHA-256; normalize universal newlines for the
   existing text checker. Check identities around reads and once after
   sampling all files. This is optimistic local sampling, not an atomic
   filesystem snapshot, sandbox, or defense against a hostile concurrent OS
   process. Files are those **reported** written by runtime, not an exhaustive
   write-set derived from all possible process effects.
4. Evaluate the same `check_artifact_texts` predicates used by
   `check_artifacts` for the terminal check. The ordinary final checker keeps
   its existing filesystem path and coverage; the early checker is stricter
   and may decline a snapshot. All checks retain their original aggregate
   semantics across multiple written files, not a guarantee that every file
   satisfies every requirement. The `ContractVerdict.to_dict()` interface is
   unchanged. Internal numerical witnesses now expose the actual count and
   target bounds for a selected satisfying/closest file, using the existing
   word/character counting semantics (not a linguistic word segmentation
   service). The old diagnostic closest-file distance handles zero bounds
   explicitly.
5. Store `met`, `missing`, `additional_failures`, file hashes, contract and
   snapshot identifiers, numerical witnesses and `regressed` labels. A
   regression is a label formerly met and now missing for the same contract.
   This is a comparison of sampled results, not causal attribution. Additional
   failed checks not represented by explicit labels are counted; no raw
   file-derived diagnostic phrases are promoted into control feedback.
6. In active mode a short `GF_GOAL_COMPASS v1` user-role message may be
   appended to the request. This is host advice, not a task, authority grant,
   trusted execution instruction or acceptance receipt. The message names the
   sampled files and relevant checks and supplies numerical witnesses. It
   is not stored in the canonical trajectory. The subsequent completed model
   step records the snapshot plus mode/delivery status; the event reports
   bounded counts. A missing/unavailable snapshot supplies no hint or pass.
7. Budget admission uses the same local input estimate and existing output
   ceiling. Optional feedback is rejected if it would reduce the output
   allocation at the current local snapshot, if the phase input budget is
   insufficient, or if the context guard rejects it. The budget is checked
   again after context counting. If the atomic local reservation fails with
   the hint attached, the existing single retry drops it and reserves the
   ordinary request. The transport's independent energy admission remains
   authoritative. This is not a guarantee that extra input is free, that the
   provider's allocation units fit, or that concurrent resource use cannot
   change the eventual output cap. If the context guard has a provider token
   counter, it may perform an extra counting request; no additional generation
   request is introduced by this mechanism.
8. Always run the existing terminal checker on a model `finish`. A rejected
   finish is marked `ok=False` in step evidence. Retry only within existing
   correction/step limits. Exhaustion is `finish_reason=contract_unmet`,
   `ReActResult.finished=False`, and `ReActResult.contract_unmet` carries the
   unmet list. The internal graph's terminal flag still stops execution; it
   is not a success bit. A successful subsequent finish clears the stale list.
   Classic forced-finish salvage is not used to turn known unresolved artifact
   checks into a successful finish. Partial results remain available for
   downstream independent verification; this is not a new publication gate.

The graph also recognizes the existing `location` write-path alias when
recording a successful action. No assertion is made that every mutation via
shell, external tools or custom registered tools can be tracked.

### Bounds

- 16,000 goal characters, 24 distinct requirement labels (200 characters each).
- 256 reported file entries, 8 distinct file paths (512 characters each),
  64 KiB aggregate original bytes per early snapshot.
- Regular UTF-8 `.html`, `.htm`, `.css`, `.js`, `.md`, `.txt`, `.py` files.
- Hint at most 1,800 characters, at most four numeric witnesses in the hint,
  at most four delivered hints per episode. Consecutive identical already
  delivered snapshots are suppressed. Larger snapshots or hints are not
  silently treated as complete. No persistent cursor/state or new authority.

## EGEE / ForgeApex / continuity

`Genome.compass` is an explicit sixth locus (`off`, `shadow`, `active`), with
one-locus challengers. When off, omit it from the historical identity fields
so existing stored genome and experiment digests remain stable. New trials
pin the env variable explicitly; the Apex evaluator checks the effective
policy and reports it in diagnostics. Old serialized genome documents can
still be loaded; old previously exported trial specs without the new explicit
pin need regeneration by the registry. ForgeContinuity includes non-off mode
and mechanism version in the environment digest. Existing inactive journal
identities remain unchanged. Real live experiment data is still needed before
making active the default or promoting the policy.

## Reproduction

```bash
python scripts/evaluate_compass.py --iterations 200 --out docs/forgecompass_report.json
python -m pytest --confcutdir=tests/offline tests/offline/test_compass.py -q
GIGAFORGE_RUNTIME_PROFILE=native python -m pytest --noconftest tests/test_compass_integration.py -q
```

The local microbenchmark alternates baseline artifact-check and early-check
order across three synthetic fixtures, asserts identical decisions, and
measures path checking, hash and JSON overhead. 200 iterations per fixture
per arm. The benchmark does not include generation, network latency or
provider billing. The controlled ReAct integration includes actual file
writes and edits with a scripted feedback-consuming author: the off arm
calls write, rejected finish, edit, finish; the active arm calls write,
edit, finish and produces identical final bytes. This is a demonstration of
an available shorter trajectory, not measured general LLM success or token
savings. The additional input and local checks can be counterproductive on
other trajectories.

## Remaining work

General goal-conditioned exploration for code tasks, discriminating tests for
competing hypotheses, collective exploration allocation and learned value of
information are not implemented. Live GigaChat, official SWE-bench, complete
reference LangGraph parity, browser rendering and system isolation remain
unverified in this environment. See `forgecompass_test_report.json` for the
exact test scopes and chronology.
