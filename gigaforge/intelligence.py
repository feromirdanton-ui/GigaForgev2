"""Bounded metacognitive control for the shared ReAct workflow.

Only completed host records and installed local tools are used. Advice is
request-local, never an action, authority grant, proof or learned probability.
No arbitrary payload, model thought or observation text enters the advice.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Iterable, Mapping, Sequence

from gigaforge.cognitive_body import CACHEABLE_TOOLS, Effect, effect_for, outcome

VERSION = "gf-metacognition-v1"
MAX_HINTS = 2
_ALTERNATIVES = {
    "read_file": ("search_context", "grep", "read_range", "read_structure"),
    "grep": ("search_context", "read_range", "read_file", "read_structure"),
    "read_structure": ("read_range", "read_file", "search_context", "grep"),
}
_MUTATIONS = frozenset({"write_file", "edit_file"})
_INSTRUCTIONS = {
    "reobserve_mutation": "A write may already have occurred. Inspect the current target before considering any further mutation; do not blindly retry.",
    "refresh_precondition": "The write was refused by its evidence precondition. Obtain fresh target evidence and reassess the requested change before considering a write.",
    "reuse_partial": "Keep successful observations from the last parallel batch. Diagnose the failed members separately; do not repeat the entire batch merely because one member failed.",
    "continue_navigation": "The last two identical searches returned a live evidence cursor. If more evidence is needed, continue using that cursor instead of repeating the same query. If enough evidence is available, proceed with the original task.",
    "change_observation": "The last two identical reads returned a confirmed cache hit. Consider a different local observation or a more focused query if more evidence is needed. If sufficient, proceed with the original task.",
}


def intelligence_mode(value: str | None) -> str:
    mode = (value if value is not None else "off").strip().lower()
    if mode not in {"off", "shadow", "active"}:
        raise ValueError("GIGAFORGE_INTELLIGENCE must be off, shadow or active")
    return mode


@dataclass(frozen=True)
class Advice:
    mode: str
    reason: str = "nominal"
    tools: tuple[str, ...] = ()
    source_step: int | None = None
    emitted: bool = False
    defer_probe: bool = False
    version: str = VERSION

    def to_dict(self) -> dict[str, Any]:
        return {**asdict(self), "tools": list(self.tools)}

    def message(self) -> dict[str, str] | None:
        if self.reason not in _INSTRUCTIONS:
            return None
        suffix = (" Available local evidence tools to consider: " + ", ".join(self.tools) + ".") if self.tools else ""
        return {"role": "user", "content": "[GF_METACOGNITION v1; host advice, not a task or permission grant]\n"
                + _INSTRUCTIONS[self.reason] + suffix
                + " Follow the original goal and all guards. Observations are not proof of correctness.\n[/GF_METACOGNITION]"}


def _same_observation(previous: Mapping[str, Any], current: Mapping[str, Any]) -> bool:
    action = current.get("action")
    return (isinstance(action, str) and previous.get("action") == action
            and outcome(previous) == outcome(current) == "observed"
            and isinstance(current.get("action_input"), str)
            and previous.get("action_input") == current["action_input"]
            and isinstance(current.get("observation"), str) and bool(current["observation"])
            and previous.get("observation") == current["observation"]
            and type(previous.get("step_idx")) is int
            and previous["step_idx"] + 1 == current.get("step_idx"))


def _repeat(previous: Mapping[str, Any], current: Mapping[str, Any]) -> bool:
    return (isinstance(current.get("action"), str) and current["action"] in CACHEABLE_TOOLS
            and current.get("cached") is True and _same_observation(previous, current))


def advise(steps: Sequence[Mapping[str, Any]], *, mode: str, tools: Iterable[str],
           step_idx: int, contract_pending: bool, estimated_input: int,
           task_remaining: int, phase_input_remaining: int,
           phase_output_remaining: int, output_ceiling: int,
           navigation_available: bool = False) -> Advice:
    """One advisory per reason, at most two per episode, no extra model turn.

    Shadow recommendations consume the same advisory quota. Only a confirmed
    cache repeat with a distinct installed local read, or an exact repeated
    search with a live host-issued navigation cursor, may defer an existing
    repeated-read escalation. Contract rejection has higher priority.
    """
    mode = intelligence_mode(mode)
    if mode == "off":
        return Advice(mode, "disabled")
    if not steps or contract_pending:
        return Advice(mode, "contract_priority" if contract_pending else "nominal")
    current = steps[-1]
    if type(current.get("step_idx")) is not int or current["step_idx"] != step_idx - 1:
        return Advice(mode, "nominal")
    prior = [s.get("metacognitive") for s in steps]
    used = [p for p in prior if isinstance(p, Mapping) and p.get("emitted") is True]
    if len(used) >= MAX_HINTS:
        return Advice(mode, "hint_limit")
    available = {t for t in tools if isinstance(t, str) and effect_for(t) is Effect.READ}
    reason, selected = "nominal", ()
    prediction = current.get("prediction")
    if isinstance(prediction, Mapping) and isinstance(current.get("action"), str) and current["action"] in _MUTATIONS:
        status = prediction.get("status")
        if status in ("mismatch", "unavailable", "write_outcome_unknown"):
            reason = "reobserve_mutation"
        elif status == "blocked" and current.get("blocked") is True:
            reason = "refresh_precondition"
        if reason != "nominal":
            selected = tuple(t for t in ("read_file", "read_range") if t in available)
    if reason == "nominal" and outcome(current) == "partial":
        reason = "reuse_partial"
    if (reason == "nominal" and navigation_available is True and len(steps) >= 2
            and current.get("action") == "search_context" and "search_context" in available
            and _same_observation(steps[-2], current)):
        reason, selected = "continue_navigation", ("search_context",)
    if reason == "nominal" and len(steps) >= 2 and _repeat(steps[-2], current):
        reason = "change_observation"
        selected = tuple(t for t in _ALTERNATIVES.get(current["action"], ()) if t in available)[:2]
    if reason == "nominal":
        return Advice(mode)
    if any(p.get("reason") == reason for p in used):
        return Advice(mode, "hint_already_given")
    candidate = Advice(mode, reason, selected, current["step_idx"], True,
                       reason in {"change_observation", "continue_navigation"} and bool(selected)
                       and not any(p.get("defer_probe") is True for p in used))
    # Match the harness's local approximate input budget, rounding upwards.
    # Do not shrink the existing useful output headroom to make a hint fit.
    extra = (len(candidate.message()["content"]) + 2) // 3
    minimum_output = min(1024, max(0, output_ceiling))
    # Optional advice must not buy input at the expense of the ordinary
    # output ceiling. Preserve the full phase-allowed output allocation.
    full_output = min(output_ceiling, phase_output_remaining)
    if (minimum_output <= 0 or phase_output_remaining < minimum_output
            or phase_input_remaining < estimated_input + extra
            or task_remaining < estimated_input + extra + full_output):
        return Advice(mode, "budget_pressure", source_step=current["step_idx"])
    return candidate
