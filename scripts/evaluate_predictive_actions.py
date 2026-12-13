#!/usr/bin/env python3
"""Reproducible local ForgePredict checks; no LLM, network or concurrent races."""
from __future__ import annotations

import argparse
import asyncio
import json
import os
from pathlib import Path
import statistics
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gigaforge.agents.react_tools import (EditFileTool, ReadFileTool, ReActContext,
                                         WriteFileTool, _remember_file_read)


async def measure(root: Path, mode: str, scenario: str, iterations: int) -> dict:
    os.environ['GIGAFORGE_PREDICT'] = mode
    path = root / 'source.txt'
    samples = []
    blocked = replaced = stale_signals = 0
    for _ in range(iterations):
        ctx = ReActContext(root, root, None, None)
        initial = 'needle\n' + ('x' * (128 * 1024 - 7) if scenario == 'edit_128k' else 'small')
        path.write_text(initial, encoding='utf-8')
        if scenario == 'edit_128k':
            args = json.dumps({'path':path.name,'old_string':'needle','new_string':'change'})
            start = time.perf_counter_ns()
            result = await EditFileTool().run(args, ctx=ctx)
            elapsed = time.perf_counter_ns() - start
            expected = initial.replace('needle','change')
        else:
            args = json.dumps({'path':path.name,'content':'replacement'})
            start = time.perf_counter_ns()
            observed = await ReadFileTool().run(path.name, ctx=ctx)
            _remember_file_read(ctx, path.name, observed, observed)
            if scenario == 'stale_write':
                path.write_text('external change', encoding='utf-8')
            result = await WriteFileTool().run(args, ctx=ctx)
            elapsed = time.perf_counter_ns() - start
            expected = 'replacement'
        samples.append(elapsed / 1000)
        blocked += int(result.startswith('ERROR:'))
        replaced += int(path.read_text(encoding='utf-8') == expected)
        receipt = ctx.prediction_receipt or {}
        stale_signals += int(receipt.get('precondition') == 'stale_or_unverified_read')
        if scenario == 'stale_write' and mode == 'active':
            assert path.read_text(encoding='utf-8') == 'external change'
    expected_blocks = iterations if scenario == 'stale_write' and mode == 'active' else 0
    assert blocked == expected_blocks and replaced == iterations - expected_blocks
    assert stale_signals == (iterations if scenario == 'stale_write' and mode != 'off' else 0)
    return dict(mode=mode, scenario=scenario, iterations=iterations, blocked=blocked,
                expected_content_written=replaced, stale_signals=stale_signals,
                median_us=statistics.median(samples), p95_us=sorted(samples)[int(.95*(len(samples)-1))])


async def evaluate(iterations: int):
    old = os.environ.get('GIGAFORGE_PREDICT')
    try:
        with tempfile.TemporaryDirectory() as work:
            return [await measure(Path(work), mode, scenario, iterations)
                    for scenario in ('fresh_write','stale_write','edit_128k')
                    for mode in ('off','shadow','active')]
    finally:
        if old is None:
            os.environ.pop('GIGAFORGE_PREDICT', None)
        else:
            os.environ['GIGAFORGE_PREDICT'] = old


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--iterations', type=int, default=200)
    args = parser.parse_args()
    if not 1 <= args.iterations <= 10000:
        parser.error('iterations must be between 1 and 10000')
    report = dict(schema='gf-predict-bench-v1', iterations_per_case=args.iterations,
        scope='real local files, sequential synthetic mutation scenarios; fresh/stale writes include read and marking; '
              'stale write includes injected intervening write; edit case uses 128 KiB ASCII file; no model/network, '
              'no guarantee against concurrent TOCTOU races', cases=asyncio.run(evaluate(args.iterations)))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))

if __name__ == '__main__':
    main()
