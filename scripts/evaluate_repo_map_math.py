"""Measure the weighted PageRank kernel against a local Git baseline.

    python -m scripts.evaluate_repo_map_math --baseline 4087bb24 --pairs 8

Synthetic graphs; includes construction of the transition table, excludes
fixture generation and hashing. No workspace data, provider or GPU needed.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import random
import statistics
import subprocess
import time

from gigaforge.l0.repo_map import pagerank


def previous_kernel(rev):
    source = subprocess.check_output(
        ["git", "show", f"{rev}:gigaforge/l0/repo_map.py"], text=True
    )
    module = ast.parse(source)
    old = next(node for node in module.body if isinstance(node, ast.FunctionDef)
               and node.name == "pagerank")
    namespace = {}
    code = "from __future__ import annotations\n" + ast.unparse(old)
    exec(compile(code, "<local baseline pagerank>", "exec"), namespace)
    return namespace["pagerank"]


def measure(previous, size, outgoing, pairs):
    rng = random.Random(4209)
    nodes = [f"symbol_{i}" for i in range(size)]
    edges = [(node, rng.choice(nodes), rng.choice((0.125, 0.5, 1.0, 3.75)))
             for node in nodes[:size // 2] for _ in range(outgoing)]
    expected = previous(nodes, edges)
    assert pagerank(nodes, edges) == expected
    algorithms = (previous, pagerank)
    samples = ([], [])
    for pair in range(pairs):
        for index in ((0, 1) if pair % 2 == 0 else (1, 0)):
            start = time.process_time_ns()
            actual = algorithms[index](nodes, edges)
            samples[index].append((time.process_time_ns() - start) / 1e6)
            if actual != expected:
                raise RuntimeError("A ranked score differs from the baseline")
    return {
        "nodes": size, "edges": len(edges), "pairs": pairs,
        "baseline_median_ms": statistics.median(samples[0]),
        "candidate_median_ms": statistics.median(samples[1]),
        "score_sha256": hashlib.sha256(json.dumps(expected).encode()).hexdigest(),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", required=True, help="Local Git revision")
    parser.add_argument("--pairs", type=int, default=8)
    args = parser.parse_args()
    if not 2 <= args.pairs <= 30:
        parser.error("--pairs must be between 2 and 30")
    previous = previous_kernel(args.baseline)
    print(json.dumps({
        "sparse": measure(previous, 8000, 3, args.pairs),
        "denser": measure(previous, 8000, 24, args.pairs),
    }, indent=2))


if __name__ == "__main__":
    main()
