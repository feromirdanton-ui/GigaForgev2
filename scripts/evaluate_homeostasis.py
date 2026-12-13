#!/usr/bin/env python3
"""Reproducible request-only sensory microbenchmark (no LLM or network)."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import statistics
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gigaforge.homeostasis import sensory_view, reflex_snapshot


def fixture(count: int, repeated: bool):
    messages = [{"role": "user", "content": "Inspect the code and explain the issue."}]
    steps = []
    for i in range(count):
        path = "module.py" if repeated else f"module_{i}.py"
        obs = ("def compute(value):\n    return value * 2\n" * 80) + path
        wire = "Observation (text):\n" + obs
        messages.append({"role": "assistant", "content": json.dumps({"action": "read_file", "action_input": path})})
        steps.append(dict(step_idx=i, action="read_file", action_input=path, observation=obs,
                          ok=True, cached=repeated and i > 0, observation_index=len(messages),
                          observation_wire_sha256=hashlib.sha256(wire.encode()).hexdigest()))
        messages.append({"role": "user", "content": wire})
    return messages, steps


def measure(count: int, repeated: bool, iterations: int):
    messages, steps = fixture(count, repeated)
    before = sum(len(m['content']) for m in messages)
    samples = []
    for _ in range(iterations):
        start = time.perf_counter_ns()
        view = sensory_view(messages, steps)
        signal = reflex_snapshot(steps)
        samples.append(time.perf_counter_ns() - start)
    after = sum(len(m['content']) for m in view.messages)
    assert messages[-1] == view.messages[-1]
    assert before - after == view.saved_chars
    assert view.coalesced == (count - 1 if repeated else 0)
    return dict(reads=count, repeated=repeated, request_chars_before=before,
                request_chars_after=after, estimated_tokens_before=(before+2)//3,
                estimated_tokens_after=(after+2)//3, coalesced=view.coalesced,
                median_us=statistics.median(samples)/1000, signal=signal['signal'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--iterations', type=int, default=2000)
    args = parser.parse_args()
    if not 1 <= args.iterations <= 100000:
        parser.error('iterations must be between 1 and 100000')
    report = dict(schema='gf-homeostasis-bench-v1', iterations=args.iterations,
                  scope='synthetic request history; excludes frame overhead, cache I/O, model, tools and network',
                  cases=[measure(n, repeated, args.iterations) for n in (3, 10, 30) for repeated in (True, False)])
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
