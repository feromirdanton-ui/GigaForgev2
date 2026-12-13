"""Bounded, explicit completion dependencies for native production fan-out.

A successful predecessor is a reported outcome, not a proof of correctness.
Edges never transfer workspace mutations, transcripts, permissions or budget.
Token caps are declared allocations; ForgeEnergetics remains the transport gate.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Sequence

MAX_ACTORS = 32
MAX_TOKENS = 2**63 - 1
MAX_REQUIREMENTS = 4


@dataclass(frozen=True, order=True)
class EvidenceRequirement:
    """A required observed source range from a named direct predecessor."""
    producer: str
    path: str
    start: int
    end: int

    def __post_init__(self) -> None:
        from gigaforge.collective import Range
        if not isinstance(self.producer, str) or not self.producer.strip() or len(self.producer) > 128:
            raise ValueError('invalid evidence producer')
        # Reuse the board's address and line-limit contract.
        Range(self.path, self.start, self.end, '0' * 64)


def evidence_requirements(item: Any) -> tuple[EvidenceRequirement, ...]:
    value = item.get('requires_evidence', ()) if isinstance(item, Mapping) else getattr(item, 'requires_evidence', ())
    if not isinstance(value, (tuple, list)) or len(value) > MAX_REQUIREMENTS:
        raise ValueError('requires_evidence must contain at most four ranges')
    rows = []
    for row in value:
        if isinstance(row, Mapping) and set(row) == {'producer', 'path', 'start', 'end'}:
            row = EvidenceRequirement(**row)
        if type(row) is not EvidenceRequirement:
            raise ValueError('invalid evidence requirement')
        rows.append(row)
    if len(set(rows)) != len(rows):
        raise ValueError('duplicate evidence requirement')
    return tuple(rows)


def has_dependencies(item: Any) -> bool:
    # Validate both even if completion dependencies are already present.
    deps = dependency_names(item)
    requirements = evidence_requirements(item)
    from gigaforge.economy import energy_units, energy_max_units, energy_contingency_units, energy_live
    maximum = energy_max_units(item)
    contingency, live = energy_contingency_units(item), energy_live(item)
    return bool(energy_units(item) or maximum or contingency or live or deps or requirements)


def dependency_names(item: Any) -> tuple[str, ...]:
    value = item.get('depends_on', ()) if isinstance(item, Mapping) else getattr(item, 'depends_on', ())
    if not isinstance(value, (tuple, list)) or len(value) > MAX_ACTORS or any(
        not isinstance(v, str) or not v.strip() or len(v) > 128 for v in value
    ):
        raise ValueError('depends_on must be a bounded sequence of agent names')
    if len(set(value)) != len(value):
        raise ValueError('duplicate subagent dependency')
    return tuple(value)


@dataclass(frozen=True)
class Plan:
    prerequisites: tuple[frozenset[int], ...]
    ancestors: tuple[frozenset[int], ...]
    allocated_tokens: int
    parent_remaining: int | None
    evidence: tuple[tuple[tuple[int, EvidenceRequirement], ...], ...]

    @property
    def edges(self) -> int:
        return sum(map(len, self.prerequisites))


def compile_plan(specs: Sequence[Any], parent_ctx: Any = None) -> Plan | None:
    deps = tuple(dependency_names(s) for s in specs)
    evidence = tuple(evidence_requirements(s) for s in specs)
    from gigaforge.economy import energy_units, energy_max_units, energy_contingency_units, energy_live
    quotas = [energy_units(s) for s in specs]
    maxima = [energy_max_units(s) for s in specs]
    contingency = sum(energy_contingency_units(s) for s in specs)
    live = [energy_live(s) for s in specs]
    if (bool(contingency) != any(live) or contingency > MAX_TOKENS
            or (contingency and not all(quotas))
            or any(v and m <= q for v, m, q in zip(live, maxima, quotas))):
        raise ValueError("live energy needs a contingency pool, positive quotas and elastic maxima")
    if any(m > q and not d and not v for m, q, d, v in zip(maxima, quotas, deps, live)):
        raise ValueError("elastic energy maximum requires a direct prerequisite or live contingency")
    if any(quotas) and not all(quotas):
        raise ValueError("energy delegation requires a positive quota for every assignment")
    if not any(deps) and not any(evidence) and not any(quotas):
        return None
    if not 2 <= len(specs) <= MAX_ACTORS:
        raise ValueError('dependent fan-out needs 2–32 agents')
    # Explicit native production contract only. Do not silently coerce caps.
    from gigaforge.core.agents import _slug
    names = [s.name for s in specs]
    if any(not isinstance(n, str) or not n.strip() or len(n) > 128 for n in names):
        raise ValueError('invalid subagent name')
    if len(set(names)) != len(names) or len({_slug(n).casefold() for n in names}) != len(names):
        raise ValueError('duplicate subagent workspace identity')
    slots = {name: i for i, name in enumerate(names)}
    if any(n not in slots for row in deps for n in row):
        raise ValueError('unknown subagent dependency')
    required = tuple(frozenset(slots[n] for n in row) for row in deps)
    from gigaforge.collective import MAX_PATHS, shareable_path
    if any(evidence):
        paths = {p for s in specs for p in s.focus_paths if shareable_path(p)}
        if len(paths) > MAX_PATHS:
            raise ValueError('evidence plan exceeds collective path capacity')
    for i, row in enumerate(evidence):
        for req in row:
            if req.producer not in deps[i]:
                raise ValueError('evidence producer must be a direct prerequisite')
            if req.path not in specs[slots[req.producer]].focus_paths or req.path not in specs[i].focus_paths:
                raise ValueError('evidence path must be in both producer and consumer focus scopes')
    bound_evidence = tuple(tuple((slots[r.producer], r) for r in row) for row in evidence)
    closure: dict[int, frozenset[int]] = {}
    while len(closure) < len(specs):
        ready = [i for i, row in enumerate(required) if i not in closure and row <= closure.keys()]
        if not ready:
            raise ValueError('cyclic subagent dependencies')
        for i in ready:
            closure[i] = required[i].union(*(closure[j] for j in required[i]))
    caps = [s.budget_tokens for s in specs]
    if any(type(c) is not int or not 1 <= c <= MAX_TOKENS for c in caps) or sum(caps) > MAX_TOKENS:
        raise ValueError('dependent fan-out requires positive bounded token allocations')
    remaining = None
    if parent_ctx is not None:
        cap = parent_ctx.extras.get('budget_tokens', 0)
        if type(cap) is not int or not 0 <= cap <= MAX_TOKENS:
            raise ValueError('invalid parent token cap')
        if cap:
            counter = getattr(parent_ctx.state, 'total_tokens', None)
            if not callable(counter):
                raise ValueError('parent token usage unavailable')
            spent = counter()
            if type(spent) is not int or spent < 0:
                raise ValueError('invalid parent token usage')
            remaining = max(0, cap - spent)
            if sum(caps) > remaining:
                raise ValueError('subagent allocations exceed remaining parent token budget')
    return Plan(required, tuple(closure[i] for i in range(len(specs))), sum(caps), remaining, bound_evidence)
