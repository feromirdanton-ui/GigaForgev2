"""Bounded runtime feedback and lossless-in-value sensory coalescing.

Only host-recorded, consecutive, successful cacheable reads are candidates.
The canonical trajectory is never modified. No external action is retried,
blocked or declared verified by this module.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any, Mapping, Sequence

from gigaforge.cognitive_body import CACHEABLE_TOOLS, outcome


def homeostasis_mode(value: str | None) -> str:
    mode = (value or 'off').strip().lower()
    if mode not in {'off', 'shadow', 'active'}:
        raise ValueError('GIGAFORGE_HOMEOSTASIS must be off, shadow or active')
    return mode


@dataclass(frozen=True)
class SensoryView:
    messages: list[dict[str, Any]]
    coalesced: int = 0
    saved_chars: int = 0


def _matched(step: Mapping[str, Any], messages: Sequence[Mapping[str, Any]]) -> bool:
    index = step.get('observation_index')
    if type(index) is not int or not 0 < index < len(messages):
        return False
    wire = messages[index].get('content')
    return (type(index) is int and 0 < index < len(messages)
            and isinstance(wire, str) and wire.startswith('Observation (')
            and messages[index].get('role') == 'user'
            and hashlib.sha256(wire.encode()).hexdigest() == step.get('observation_wire_sha256')
            and isinstance(step.get('observation'), str)
            and wire.endswith(':\n' + step['observation'])
            and step.get('action') in CACHEABLE_TOOLS
            and isinstance(step.get('action_input'), str)
            and outcome(step) == 'observed')


def sensory_view(messages: Sequence[dict[str, Any]], steps: Sequence[Mapping[str, Any]]) -> SensoryView:
    """Keep the newest full observation in every adjacent cache-hit chain.

    Compare complete displayed values, exact action inputs and host message
    positions; a cache hit has already checked workspace contents. A changed
    value, missing record, non-read action or failed guard breaks the chain.
    Replacement is done on a request-only copy, before context/budget checks.
    """
    result = list(messages)
    count = saved = 0
    tail = steps[-64:]
    for previous, current in zip(tail, tail[1:]):
        if not (_matched(previous, messages) and _matched(current, messages)):
            continue
        p, c = previous.get('step_idx'), current.get('step_idx')
        i, j = previous['observation_index'], current['observation_index']
        if (type(p) is not int or type(c) is not int or c != p + 1 or i >= j
                or current.get('cached') is not True
                or previous['action'] != current['action']
                or previous['action_input'] != current['action_input']
                or messages[i]['content'] != messages[j]['content']):
            continue
        marker = f'[GF_SENSORY_REPEAT: observation at step {p} was identical to a later cached read.]'
        size = len(messages[i]['content']) - len(marker)
        if size > 0 and result[i] is messages[i]:
            result[i] = {**messages[i], 'content': marker}
            count += 1
            saved += size
    return SensoryView(result, count, saved)


def reflex_snapshot(steps: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Small host-only signal, never copy model thoughts or tool payloads."""
    recent = steps[-4:]
    statuses = [outcome(step) for step in recent]
    failures = 0
    for status in reversed(statuses):
        if status not in {'blocked', 'failed', 'parse_error', 'unknown_tool'}:
            break
        failures += 1
    repeats = 0
    for previous, current in reversed(list(zip(recent, recent[1:]))):
        if (current.get('cached') is True and previous.get('action') in CACHEABLE_TOOLS
                and previous.get('action') == current.get('action')
                and isinstance(previous.get('action_input'), str)
                and previous.get('action_input') == current.get('action_input')
                and isinstance(previous.get('observation'), str)
                and previous.get('observation') == current.get('observation')
                and outcome(previous) == outcome(current) == 'observed'):
            repeats += 1
        else:
            break
    signal = ('reconsider_failed_action' if failures >= 2 else
              'seek_new_evidence' if repeats >= 2 else 'nominal')
    return {'signal': signal, 'consecutive_failures': failures,
            'consecutive_identical_cache_hits': repeats}
