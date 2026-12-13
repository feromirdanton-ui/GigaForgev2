# Wave 24 — ForgeHypothesis: evidence-conditioned discrimination

## Motivation and scope

ForgeNavigator provides bounded structural navigation, and ForgeCompass
provides early feedback for explicit artifact requirements. Neither decides
which observation will best distinguish competing model-supplied predictions.
Wave 24 adds a bounded, stateless hypothesis matrix tool, `probe_hypotheses`,
inside the existing tool registry. It is not a general causal inference
engine, hypothesis generator, symbolic execution system, learned value-of-
information estimator, or replacement for independent verification.

## Activation

```dotenv
GIGAFORGE_RUNTIME_PROFILE=native
GIGAFORGE_HYPOTHESIS=active
GIGAFORGE_CONTEXT_TOOLS=on
GIGAFORGE_NAVIGATION=active
```

`off` is default; `active` registers the tool and advertises the input
contract in the existing ReAct prompt. The mode is checked again by the
tool when invoked. Both native and classic ReAct integration are tested;
the shared native/LangGraph workflow uses the same registry, but the
LangGraph backend was not installed in the evaluation environment.
The tool is classified as a workspace read, not cached, not a file write
or process execution, and grants no complete-read or overwrite authority.
Existing ReAct step budgets, observation limits, read-only admission,
parallel batch admission and provider resource gates continue to apply.

## Input contract

```json
{
  "hypotheses": ["cache_path", "direct_path", "other_path"],
  "probes": [
    {"id":"p1", "path":"src/config.py", "literal":"CACHE = True",
     "present":["cache_path"]},
    {"id":"p2", "path":"src/router.py", "literal":"return direct()",
     "present":["direct_path"]}
  ],
  "limit":2
}
```

* A hypothesis ID is a model-supplied label, not a verified proposition.
  There must be 2–6 distinct IDs. IDs and probe IDs are ASCII, start with
  a letter and contain at most 16 alphanumeric, underscore or hyphen
  characters. Each probe declares one literal-presence prediction for
  every hypothesis: IDs in `present` predict presence, all others predict
  absence. If the model cannot predict a predicate for every alternative,
  it should not use that predicate in this matrix.
* Up to eight distinct `(path, literal)` predicates; at most three attempted
  probes per call (default two), including unavailable/stale attempts. Up
  to 16,384 UTF-8 bytes of input and 256 UTF-8 bytes per literal. Paths must
  be non-hidden, relative ASCII paths of up to 160 characters with an
  explicitly supported text suffix. Traversal, sensitive path names,
  duplicates, unsupported fields, malformed JSON and invalid references
  are rejected before sampling. The underlying action parser can still
  normalize model JSON before invoking tools, as in prior releases.
* Optional `sha256` on a probe is an exact expected digest of the complete
  file bytes. A mismatch yields `stale`, not false. Without a pin, the
  tool samples the current file, not a prior revision. Matching is literal,
  case-sensitive, against complete strict UTF-8 text without newline
  normalization. Comments and strings are part of the text; presence is
  not execution, semantic reachability or proof of a dependency. Absence
  means absent from that sampled file, not absent from the repository.

## Selection and evidence

For remaining alternatives `S` and a candidate predicate with predicted
presence set `P`, calculate `min(|S ∩ P|, |S \\ P|)`. This is the number of
alternatives eliminated in the worse of the two predicted outcomes, assuming
an available observation and exhaustive, correct predictions. Predicates
with score zero cannot discriminate and are skipped. Select the highest
score; ties retain input order. Recompute the score after each observation.
This is a greedy one-step heuristic, not a globally optimal decision tree.
No priors or confidence estimates are invented. The tool stops when only
one alternative is consistent, the attempt cap is reached, or no remaining
predicate distinguishes the alternatives. It does not additionally test
non-discriminating predictions or prove that the declared alternatives are
exhaustive or mutually exclusive in the real world.

The result includes the plan digest, ordered remaining and excluded IDs,
selected probe IDs and paths, byte digests, observed boolean, first match
line coordinates (if present), actual eliminations, attempt count and untried
probe IDs. The source and literal are not echoed in the observation; the
original model action already contains the literal. Coordinates count LF
line separators. For unavailable/stale samples no alternatives are excluded.
If a sampled file changes during the call, detected by optimistic metadata
checks, all accumulated eliminations are discarded.

Status meanings:

| Status | Meaning |
|---|---|
| `one_consistent` | One declared alternative remains consistent with observed predicates; not a diagnosis |
| `probe_limit` | Multiple alternatives remain and a further discriminating predicate is available |
| `no_discriminator` | Multiple alternatives remain but no unused predicate separates them |
| `incomplete` | At least one probe was unavailable or stale and ambiguity remains |
| `snapshot_changed` | Detected sample change; no retained observations or eliminations |

## Integration and limits

The regular-file sampler is extracted from ForgeCompass into `workspace_paths`
so both mechanisms share the same bounded read implementation rather than
maintaining duplicate file-admission code. The Compass wrapper retains its
existing suffix policy and behavior. Up to 64 KiB per distinct file, three
attempts per call; same-file predicates reuse only the local call sample.
Samples are not persisted or shared across agents. Repeated calls reread
current bytes. There is no autonomous shell execution, mutation, test
launch, network call, or additional generation inside the tool. A tool call
still consumes a ReAct step and its arguments/observations consume context.
The sampler is not a security sandbox, atomic filesystem snapshot, or
protection from hostile concurrent filesystem changes, aliases such as hard
links, or deliberate secret placement inside ordinary source files. It
rejects known sensitive names and symlink paths under the existing policy.

The seventh EGEE genome field `hypothesis` defaults to `off` and is omitted
from identity fields when off, preserving historical genome/plan IDs. The
new env key is explicit in the experimental pin set; regenerate old exported
trial specs from the registry before using the new Apex version. An active
policy changes ForgeContinuity's attested environment identity. No experiment
is automatically promoted. The native CI command includes the new integration
suite. No new required packages.

## Reproduction

```bash
python scripts/evaluate_hypothesis.py --iterations 100 --out docs/forgehypothesis_report.json
python -m pytest --confcutdir=tests/offline tests/offline/test_hypothesis.py -q
GIGAFORGE_RUNTIME_PROFILE=native python -m pytest --noconftest tests/test_hypothesis_integration.py -q
```

The replay uses six synthetic assignments, the same six probes and a cap of
three per assignment for both the declared-order and greedy controllers.
The comparator uses the exact same evaluator and only changes probe ordering.
There are 600 timings per mode; execution order alternates. The greedy policy
resolves all six assignments versus three for declared order, but uses 16
versus 15 attempts summed across all assignments. This is a deliberately
informative controlled corpus, not representative evidence of improved model
quality or lower token usage. See `forgehypothesis_report.json` for each
assignment and the measured timings. No live GigaChat, SWE-bench, trained
hypothesis generation or distributed hypothesis workspace was evaluated.
