"""Deterministic, checkpoint-compatible policy for bounded escalation probes.

No model calls, filesystem access, global learning or additional tools. Decisions
are derived from completed step records, not from model-reported confidence.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Mapping, Sequence

POLICY_VERSION = 'evidence-probe-v1'
_READS = frozenset({'grep', 'read_file', 'read_structure', 'search_context', 'read_range'})


def parse_mode(value: str | None) -> str:
    mode = (value if value is not None else 'shadow').strip().lower()
    if mode not in {'off', 'shadow', 'active'}:
        raise ValueError('GIGAFORGE_ADAPTIVE_REACT must be off, shadow or active')
    return mode


@dataclass(frozen=True)
class ProbeDecision:
    mode: str
    recommend: bool
    reason: str
    failure_streak: int
    repeated_reads: int
    contract_retry: int
    probes: int
    remaining: int
    required_headroom: int
    phase_input_remaining: int
    phase_output_remaining: int
    version: str = POLICY_VERSION

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _failed(step: Mapping[str, Any]) -> bool:
    return (step.get('ok') is False or bool(step.get('blocked'))
            or str(step.get('observation') or '').lstrip().startswith('ERROR:'))


def _read_signature(step: Mapping[str, Any]) -> tuple[str, str, str] | None:
    action = str(step.get('action') or '')
    obs = str(step.get('observation') or '')
    if action not in _READS or not obs or _failed(step):
        return None
    return action, str(step.get('action_input') or ''), obs


def decide_probe(steps: Sequence[Mapping[str, Any]], *, mode: str,
                 contract_retries: int, step_idx: int, remaining: int,
                 estimated_input: int, output_ceiling: int,
                 phase_input_remaining: int, phase_output_remaining: int,
                 max_probes: int = 2, cooldown: int = 2) -> ProbeDecision:
    """Allow at most two one-turn probes, separated by a baseline turn.

    Require task/phase capacity for estimated input plus a minimum useful output.
    No adaptive reduction of the output ceiling: it could truncate a patch.
    Historical shadow recommendations count as probes for counterfactual parity.
    Only *new* contract rejections are a trigger, not a stale nonzero counter.
    """
    mode = parse_mode(mode)
    streak = 0
    for step in reversed(steps):
        if not _failed(step):
            break
        streak += 1
    repeat = 0
    signature = _read_signature(steps[-1]) if steps else None
    if signature is not None:
        for step in reversed(steps):
            if _read_signature(step) != signature:
                break
            repeat += 1
    decisions = [s for s in steps if isinstance(s.get('adaptive'), Mapping)]
    probes = [s for s in decisions if s['adaptive'].get('recommend')
              and s['adaptive'].get('deferred_by_intelligence') is not True]
    last_probe = int(probes[-1].get('step_idx', -1)) if probes else -10**9
    last_contract = int(decisions[-1]['adaptive'].get('contract_retry', 0)) if decisions else 0
    minimum_output = min(1024, max(0, output_ceiling))
    headroom = max(0, estimated_input) + minimum_output
    reason = 'no_new_failure_evidence'
    if mode == 'off':
        reason = 'disabled'
    elif len(probes) >= max_probes:
        reason = 'probe_limit'
    elif step_idx - last_probe < cooldown:
        reason = 'cooldown'
    elif (remaining < headroom or minimum_output <= 0
          or phase_input_remaining < estimated_input
          or phase_output_remaining < minimum_output):
        reason = 'budget_pressure'
    elif contract_retries > last_contract:
        reason = 'new_contract_rejection'
    elif streak >= 2:
        reason = 'consecutive_failures'
    elif repeat >= 2:
        reason = 'repeated_read_observation'
    return ProbeDecision(mode, reason in {'new_contract_rejection', 'consecutive_failures',
                                         'repeated_read_observation'}, reason, streak, repeat,
                         contract_retries, len(probes), remaining, headroom,
                         phase_input_remaining, phase_output_remaining)
