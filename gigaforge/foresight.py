"""Bounded exact decision-tree planning for explicit binary predictions.

Guarantees are conditional on every chosen probe being available and on the
prediction matrix being exhaustive and correct. Cost is a declared unit,
not measured runtime, money, or a provider resource reservation.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache


@dataclass(frozen=True)
class Choice:
    index: int
    worst_remaining: int
    worst_cost: int
    states: int


def planning_options(obj: dict, limit: int, *, strategies: tuple[str, ...]) -> tuple[str, int]:
    strategy = obj.get('strategy', 'minimax')
    if type(strategy) is not str or strategy not in strategies:
        raise ValueError('invalid selection strategy')
    budget = obj.get('budget', limit)
    if type(budget) is not int or not 1 <= budget <= 64:
        raise ValueError('planning budget must be 1-64 units')
    if 'budget' in obj and strategy != 'lookahead':
        raise ValueError('planning budget requires lookahead')
    return strategy, budget


def probe_cost(item: dict, strategy: str) -> int:
    cost = item.get('cost', 1)
    if type(cost) is not int or not 1 <= cost <= 16:
        raise ValueError('probe cost must be 1-16 units')
    if 'cost' in item and strategy != 'lookahead':
        raise ValueError('probe cost requires lookahead')
    return cost


def choose(remaining: set[str], probes: list, depth: int, budget: int) -> Choice | None:
    """Minimize worst terminal cardinality, then worst total cost exactly.

    For each target cardinality solve the minimum worst-path cost by DP.
    Solving the cost for a *fixed* target avoids incorrect local lexicographic
    tie-breaking when one child dominates the other child's residual size.
    Replan after each actual result, including unavailable observations.
    """
    if not 0 <= depth <= 4 or not 0 <= budget <= 64 or len(remaining) > 6 or len(probes) > 8:
        raise ValueError('planner bounds exceeded')
    if len(remaining) <= 1 or depth == 0 or budget == 0 or not probes:
        return None
    ids = sorted(remaining)
    masks = tuple(sum(1 << i for i,h in enumerate(ids) if h in p.present) for p in probes)
    costs = tuple(p.cost for p in probes)
    if any(type(c) is not int or not 1 <= c <= 16 for c in costs):
        raise ValueError('invalid probe cost')
    full, available = (1 << len(ids))-1, (1 << len(probes))-1
    inf = 65  # maximum permitted path cost is 4 * 16 = 64
    for target in range(1,len(ids)):
        @lru_cache(maxsize=None)
        def solve(mask: int, unused: int, steps: int) -> int:
            if mask.bit_count() <= target:
                return 0
            if not steps:
                return inf
            best = inf
            for i,yes in enumerate(masks):
                if not unused & (1 << i):
                    continue
                left, right = mask & yes, mask & ~yes
                if not left or not right:
                    continue
                rest = unused ^ (1 << i)
                candidate = costs[i] + max(solve(left,rest,steps-1),solve(right,rest,steps-1))
                best = min(best,candidate)
            return best

        best = solve(full,available,depth)
        if best <= budget:
            candidates = []
            for i,yes in enumerate(masks):
                left,right = full & yes, full & ~yes
                if not left or not right:
                    continue
                rest = available ^ (1 << i)
                cost = costs[i] + max(solve(left,rest,depth-1),solve(right,rest,depth-1))
                if cost == best:
                    candidates.append((-min(left.bit_count(),right.bit_count()),i))
            _, index = min(candidates)
            states = solve.cache_info().currsize
            solve.cache_clear()
            return Choice(index,target,best,states)
        solve.cache_clear()
    return None
