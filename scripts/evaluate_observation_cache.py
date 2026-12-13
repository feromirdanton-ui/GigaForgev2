"""Offline observation-cache microbenchmark. Run at the checkout root:

    python -m scripts.evaluate_observation_cache --iterations 21

For a matched baseline, run the same script via stdin from the old checkout:
    python - --iterations 21 < ../new-checkout/scripts/evaluate_observation_cache.py

This measures warm file fingerprints, Python allocations (not RSS) and calls
to a synthetic read callback. No model, network, or application credentials
are needed. See test_parallel_tools.py for the real ReAct dispatch test.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import tempfile
import time
import tracemalloc
from pathlib import Path

from gigaforge.agents.observation_cache import ObservationCache


def measure(cache: ObservationCache, tool: str, arg: str, iterations: int) -> dict:
    expected = cache._workspace_stamp(tool, arg)
    if expected is None:
        raise RuntimeError("could not fingerprint synthetic workspace")

    def check():
        if cache._workspace_stamp(tool, arg) != expected:
            raise RuntimeError("unstable fingerprint")

    timings = []
    for _ in range(iterations):
        start = time.perf_counter_ns()
        check()
        timings.append(time.perf_counter_ns() - start)
    # Separate run: allocation tracing distorts the wall-clock result.
    tracemalloc.start()
    try:
        check()
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    return {"median_ms": statistics.median(timings) / 1e6, "python_peak_bytes": peak}


async def duplicate_reads(root: Path) -> dict:
    cache = ObservationCache(root=root)
    path = root / "notes.txt"
    calls = 0

    async def read() -> str:
        nonlocal calls
        calls += 1
        await asyncio.sleep(0.05)  # Simulate work; elapsed time is not scored here.
        return path.read_text(encoding="utf-8")

    for revision in ("first", "final"):
        path.write_text(revision, encoding="utf-8")
        rows = await asyncio.gather(*(cache.observe("read_file", path.name, read) for _ in range(4)))
        if any(text != revision for text, _ in rows):
            raise RuntimeError("stale observation")
    return {"requested": 8, "executed": calls, "hits": cache.hits, "revisions": 2}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iterations", type=int, default=21)
    args = parser.parse_args()
    if not 1 <= args.iterations <= 100:
        parser.error("--iterations must be between 1 and 100")
    if tracemalloc.is_tracing():
        parser.error("run without pre-enabled tracemalloc to isolate the allocation measurement")

    with tempfile.TemporaryDirectory(prefix="gf-cache-") as directory:
        root = Path(directory)
        part = b"normal line 123\n" * 1024
        (root / "small.txt").write_bytes(part)
        (root / "medium.txt").write_bytes(part * 512)
        for i in range(128):
            (root / f"section{i}.txt").write_bytes(part)

        cache = ObservationCache(root=root)
        report = {
            "files": len(list(root.iterdir())),
            "bytes": sum(p.stat().st_size for p in root.iterdir()),
            "iterations": args.iterations,
            "small_file": measure(cache, "read_file", "small.txt", args.iterations),
            "medium_file": measure(cache, "read_file", "medium.txt", args.iterations),
            "whole_tree": measure(cache, "grep", "normal", args.iterations),
            "parallel": asyncio.run(duplicate_reads(root)),
        }
        print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
