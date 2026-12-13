#!/usr/bin/env python3
"""Strict matched-task A/B evaluation for bench JSON reports; no dependencies."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any


def _index(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    if not isinstance(rows, list) or not rows:
        raise ValueError('expected a nonempty JSON list of benchmark rows')
    out = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError('each benchmark row must be an object')
        name = row.get('name')
        if not isinstance(name, str) or not name or name in out:
            raise ValueError(f'missing or duplicate task: {name!r}')
        if type(row.get('success')) is not bool:
            raise ValueError(f'{name}: success must be a boolean')
        out[name] = row
    return out


def compare(before: list[dict[str, Any]], after: list[dict[str, Any]]) -> dict[str, Any]:
    b, a = _index(before), _index(after)
    if b.keys() != a.keys():
        raise ValueError(f'task sets differ: missing={sorted(b.keys()-a.keys())}, extra={sorted(a.keys()-b.keys())}')
    names = sorted(b)
    wins = [n for n in names if not b[n]['success'] and a[n]['success']]
    losses = [n for n in names if b[n]['success'] and not a[n]['success']]
    discordant = len(wins) + len(losses)
    # Exact two-sided McNemar test: binomial under the null of symmetric changes.
    p = min(1.0, 2 * sum(math.comb(discordant, i) for i in range(min(len(wins), len(losses)) + 1)) / (2 ** discordant)) if discordant else 1.0
    result: dict[str, Any] = {
        'tasks': len(names), 'baseline_success': sum(b[n]['success'] for n in names),
        'candidate_success': sum(a[n]['success'] for n in names),
        'delta_percentage_points': 100 * (len(wins) - len(losses)) / len(names),
        'wins': wins, 'regressions': losses, 'mcnemar_exact_p': p,
        'quality_gate': 'pass' if wins and not losses and p < 0.05 else 'not established',
        'caveat': 'Matched IDs do not prove matched model, budget, seeds, environment or independent tasks; verify the run manifests. No significance claim for correlated repeats.'
    }
    for field in ('tokens_total', 'llm_calls', 'latency_s', 'cost_usd'):
        values = [r.get(field) for rows in (b, a) for r in rows.values()]
        if all(type(v) in (float, int) and math.isfinite(v) and v >= 0 for v in values):
            left, right = sum(b[n][field] for n in names), sum(a[n][field] for n in names)
            result[field] = {'before': left, 'after': right,
                             'change_percent': 100 * (right - left) / left if left else None}
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline', type=Path)
    parser.add_argument('candidate', type=Path)
    parser.add_argument('--require-quality-gain', action='store_true')
    args = parser.parse_args()
    try:
        result = compare(json.loads(args.baseline.read_text(encoding='utf-8')),
                         json.loads(args.candidate.read_text(encoding='utf-8')))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return int(args.require_quality_gain and result['quality_gate'] != 'pass')


if __name__ == '__main__':
    raise SystemExit(main())
