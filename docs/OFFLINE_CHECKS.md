# Offline regression checks

The reference environment is Linux x86-64, CPython 3.12.16, Git and Node
24.24.0. Use a fresh virtual environment from the repository root:

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install --only-binary=:all: --require-hashes -r ci/offline.lock
python -m pip check
python -I scripts/check_offline.py
```

Installation may download wheels. For an offline install, add
`--no-index --find-links=/path/to/wheels` with a prefilled wheelhouse.
The runner never installs the project, a browser or missing test dependencies.

## What runs

- **Default:** `python -m gigaforge.cli agents --json` must produce a unique
  catalog with the three core roles. Then run all of `tests/offline`, the
  focused native tests listed in `scripts/check_offline.py`, and every
  `scripts/test_*.js` with Node. Use `--suite python` or `--suite js` to
  isolate a failure. The native tests include pipeline acceptance checks
  and synthetic SWE-bench budget, workspace and failure cases. No npm
  install, Docker daemon or external benchmark dataset is needed.
- **Provider protocol:** `python -I scripts/check_offline.py --suite protocol`
  runs just the offline provider subset, also included by default. Typer
  invokes the real native runtime for GigaChat `models` and `smoke` with
  the automatic startup model probe disabled. A synthetic OAuth transport
  and HTTPX mock check request order, token reuse, one refresh after 401,
  bounded chat parameters, exit codes and client cleanup. A separate
  OpenAI-compatible adapter test checks direct bearer auth, structured
  Cyrillic content, usage and errors. No real credentials, DNS, HTTP server
  or live TLS handshake are required.
- **Fixture benchmark:** `python -I scripts/check_offline.py --suite bench`
  reruns the pipeline and budget tests plus `tests/test_bench_artifact.py`,
  including the real `gigaforge bench --out` command with scripted answers.
  Use the project runtime environment with `tree-sitter` and
  `tree-sitter-python` installed. These grammars are **not** in the
  offline lock, so the complete fixture benchmark is separate from the
  default gate. It runs tests from trusted, local toy projects. It never
  requests live model mode and is not an external SWE-bench score. Do not
  sum case counts across overlapping suites.
- **Qt:** run the commands below for offscreen component checks
  (`tests/test_*_qml.py`) and the Jubilee canvas tests. This uses the
  software renderer; it does not exercise the Windows launcher or GPU. The Ubuntu
  CI job installs EGL/GL, XKB runtime libraries and a deterministic fallback font
  before importing the PySide6 wheels. Offscreen mode still loads these libraries.

```sh
python -m pip install --only-binary=:all: --require-hashes -r ci/qt.lock
python -m pip check
python -I scripts/check_offline.py --suite qt
```

A nonzero child exit, timeout, empty or inconsistent JUnit report,
unsuccessful or skipped pytest case, or an explicitly selected test module
with no executed cases fails the command. Tests use synthetic inputs, local
Git worktrees and SQLite.
The native subset exercises checkpoint recovery after deliberate subprocess
exits and uses fakes for provider traffic, including the two
`test_cli_live_commands` cases. It deliberately avoids the full runtime's
LangGraph and Chromium startup checks in `tests/conftest.py`. These locks
cover testing only. They are **not** a production install or a test of
other Python versions, live inference, model quality or the full suite.

Add `--json` to any suite for a single machine-readable success record on
stdout, with progress and test output on stderr. On failure the command
exits nonzero without a success record. For example:

```sh
python -I scripts/check_offline.py --suite python --json > /tmp/gigaforge-check.json
```

The `gigaforge.offline.v1` record identifies the suite, interpreter, pytest
counts by group, and (where exercised) CLI agent count, Node version and
JavaScript script count. `source_sha256` hashes relative paths and contents
of the copied inputs before execution, including local source edits. It is
neither a Git commit nor a dependency lock or proof of provenance.

## Isolation and maintenance

The runner copies source and UI files into a temporary directory, without
a Git checkout, local dotenv files or saved traces. Child processes get a
fresh home and an allowlisted environment. Git is limited to file transport.
Before tests, an artificial Python audit event verifies the hook rejects and
records a connection attempt without creating a socket. The hook rejects
common DNS, connect and send events and flags attempts even if caught.
Node runs in permission mode with file reads restricted to the temporary
source tree; writes and subprocesses are not granted. These are regression
guards, not a network sandbox: the Python hook cannot constrain Node,
native libraries or children replacing Python's startup path. Run only
trusted source. No provider keys are needed.

To refresh either lock, review the matching `.in` against `pyproject.toml`.
On the reference platform with uv 0.13.13:

```sh
for suite in offline qt; do
  uv pip compile "ci/$suite.in" --python-version 3.12 --only-binary=:all: \
    --generate-hashes --no-annotate --no-header --upgrade -o "ci/$suite.lock"
done
```

Review the lock diff and run both commands from a new environment.

## Matched performance comparison

Run this from a Linux checkout using the locked virtual environment above.
Both commits must be trusted and present locally. The benchmark never fetches.

```sh
python -I scripts/benchmark_offline.py \
  --baseline cf94b72666f4797e704d35ce01e44958940b915a > /tmp/gigaforge-pairs.json
```

The candidate defaults to `HEAD`; pass `--candidate FULL_SHA` to choose another
commit. The runner exports only committed Python sources into separate temporary
homes. Uncommitted application edits are **not** measured. It uses the same
current workload and interpreter on both sides, checks both `ci/offline.lock`
files against the current lock, then checks installed package versions.
The offline guard above applies. Do not run this against unreviewed code.

After one unscored warm-up per side, the default is ten pairs alternating
baseline-first and candidate-first. Use an even `--pairs` count from 2 to 50.
The JSON includes both SHAs, workload and lock hashes, environment, order
and every measured pair. Each side of a pair runs:

1. A fresh `python -m gigaforge.cli agents --json` process. Bytecode and OS
   caches are warm. CLI wall time includes launch and output parsing.
2. A fresh worker with a fixed 65-file corpus. Context retrieval must return
   the actual invoice source and content digest, with complete scan coverage.
3. The real read tool and observation cache at widths 1, 8 and 32. Each group
   sees a cold cache, a warm cache, and a same-size edit with restored mtime.
   The 123 replies must retain the exact Cyrillic text, IDs 00001 and 03301,
   and current amount (40,00 then 42,00 EUR). The handler must run exactly
   once, zero times and once per group. These are text files, not OCR tests.

Wall and CPU values are nanoseconds. CPU is child user + system time for
startup and process time including worker threads for the other stages.
Worker peak RSS is a whole-process Linux high-water mark in KiB, not a
per-operation allocation. p50 is the median; p95 is nearest rank (the maximum
for ten pairs). Percentage changes are the median of individual paired
changes, positive meaning more time or memory.

Exit 0 means the behavioral checks and any requested CPU guard passed.
Exit 2 indicates invalid or incomplete measurements, missing inputs or a
failed contract. On a controlled machine, opt into a preselected CPU budget
with e.g. `--max-cpu-regression-pct 10` and at least ten pairs of distinct
revisions. Exit 1 reports a median increase above that budget for either
startup or retrieval CPU. Timing gates are disabled by default; CI checks
the behavior and comparison logic without imposing host-speed thresholds.
Repeated local tasks do not establish significance, provider latency,
model quality or a performance ranking.
