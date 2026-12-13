"""Reproducible local admission microbenchmark; no network or model inference."""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gigaforge.energetics import EnergyBudget, ID_ENV, PATH_ENV, allocation_units, model_attempt
from gigaforge.client.errors import BudgetExceeded


def evaluate(iterations: int) -> dict:
    if iterations < 1:
        raise ValueError("iterations must be positive")
    payload = {"model": "scripted", "messages": [{"role": "user", "content": "x"*4096}],
               "max_tokens": 512, "temperature": .2}
    units = allocation_units(payload)
    original = {key: os.environ.get(key) for key in (PATH_ENV, ID_ENV)}
    try:
        with tempfile.TemporaryDirectory() as root:
            times = {}
            for mode in ("off", "durable"):
                for key in original:
                    os.environ.pop(key, None)
                budget = None
                if mode == "durable":
                    budget = EnergyBudget.initialize(Path(root)/"budget.sqlite3", iterations*units)
                    os.environ[PATH_ENV], os.environ[ID_ENV] = str(budget.path), budget.identity
                samples = []
                for _ in range(iterations):
                    start = time.perf_counter_ns()
                    with model_attempt(budget, payload) as receipt:
                        receipt.observe({"total_tokens": 100})
                    samples.append((time.perf_counter_ns()-start)/1000)
                times[mode] = {"median_us": statistics.median(samples),
                               "p95_us": sorted(samples)[max(0, int(.95*iterations)-1)]}
            assert budget is not None
            snapshot = budget.summary()
            try:
                with model_attempt(budget, payload):
                    raise AssertionError("budget overspent")
            except BudgetExceeded:
                denied = True
            return {"schema": "gf-energy-eval-v1", "iterations_per_mode": iterations,
                    "allocation_per_request": units, "simulated_reported_tokens_per_request": 100,
                    "timings": times, "final_ledger": snapshot, "next_request_denied": denied,
                    "scope": "local SQLite reserve+settle, synthetic payload, no provider or network; timings host-specific"}
    finally:
        for key, value in original.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--iterations", type=int, default=300)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    result = evaluate(args.iterations)
    args.out.write_text(json.dumps(result, indent=2)+"\n")
    print(json.dumps(result, indent=2))
