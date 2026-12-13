# Repository map: invalidate by indexed contents

The L0 repository outline is used when GigaForge picks files for a task with
little context. Its cache used to be keyed mainly by Git revision. A fresh
index for an uncommitted edit, another connection adding a file, or resolution
of an import/call edge could leave an unchanged Git revision and an outdated
outline. A damaged cache row could also suppress context altogether.

The index now advances a SQLite generation in the same transaction that
changes files or resolves call edges. A reader started against an older
generation cannot put that result into the current cache. The key also
includes the effective ranking and rendering options, and loading from the
cache preserves the output of the uncached build, including exact scores.
Parsing errors in cached JSON cause a rebuild; this is not database repair
or a guarantee that a concurrently refreshed index is an immutable snapshot.

## Ranking performance

The weighted PageRank kernel computes transition probabilities and dangling
nodes once per graph, keeping summation order. A matched local measurement
(Python 3.12, eight alternating pairs per graph, 8,000 symbols, CPU process
time including transition construction):

| Edges | Baseline median | Candidate median | Reduction |
| ---: | ---: | ---: | ---: |
| 12,000 | 68.0 ms | 48.2 ms | 29% |
| 96,000 | 182.9 ms | 142.0 ms | 22% |

The full score dictionaries were identical in every run. This measures the
PageRank calculation, not SQLite indexing, end-to-end UI speed, or inference.

Reproduce against the trusted local parent revision:

```console
python -m scripts.evaluate_repo_map_math --baseline 4087bb24 --pairs 8
python -I scripts/check_offline.py --suite python
```
