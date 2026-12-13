"""Backend-neutral subagent assignment serialization."""
from __future__ import annotations

from typing import Any, Mapping
from .subagents import SubAgentSpawn
from dataclasses import asdict
from gigaforge.economy import energy_units, energy_max_units, energy_contingency_units, energy_live
from gigaforge.conductor import dependency_names, evidence_requirements, has_dependencies

def normalise_spawn(item: Any) -> dict[str, Any]:
    """Flatten either task type into one JSON-safe dict.

    Accepts a :class:`~gigaforge.core.contracts.SubAgentSpec` (the production
    type), a :class:`~gigaforge.agents.subagents.SubAgentSpawn` (the A2A type),
    or an already-flat dict.  Every field the graph needs is present in the
    result, so a node never has to guess which type it was handed.
    """
    if isinstance(item, Mapping):
        data = dict(item)
    else:
        data = {}
        for field in (
            "name", "goal", "phase", "focus_paths", "symbols", "budget_tokens",
            "use_cache", "dry_run", "max_fix_iterations", "payload", "worktree",
            "resource_files", "metadata", "shared_context",
        ):
            if hasattr(item, field):
                data[field] = getattr(item, field)
    # ``payload`` is the A2A carrier for the assignment; a spec carries it as
    # ``goal``.  Normalising here means the child node has one shape to read.
    payload = data.get("payload")
    if not isinstance(payload, Mapping):
        payload = {}
    payload = dict(payload)
    if data.get("goal") and "goal" not in payload:
        payload["goal"] = str(data.get("goal"))
    if data.get("name") and "name" not in payload:
        payload["name"] = str(data.get("name"))
    focus = data.get("focus_paths") or ()
    if focus and "focus_paths" not in payload:
        payload["focus_paths"] = list(focus)
    return {
        "name": str(data.get("name") or payload.get("name") or "agent"),
        "goal": str(data.get("goal") or payload.get("goal") or ""),
        "phase": str(data.get("phase") or "code"),
        "focus_paths": [str(p) for p in (focus or ())],
        "symbols": [str(s) for s in (data.get("symbols") or ())],
        "budget_tokens": int(data.get("budget_tokens") or 0),
        "use_cache": bool(data.get("use_cache", True)),
        "dry_run": bool(data.get("dry_run", False)),
        "max_fix_iterations": data.get("max_fix_iterations"),
        "payload": payload,
        "metadata": dict(data.get("metadata") or {}),
        "shared_context": dict(data.get("shared_context") or {}),
        "worktree": str(data.get("worktree") or ""),
        "resource_files": [str(p) for p in (data.get("resource_files") or ())],
        "depends_on": list(dependency_names(item)),
        "requires_evidence": [asdict(r) for r in evidence_requirements(item)],
        **({"energy_units": energy_units(item)} if energy_units(item) else {}),
        **({"energy_max_units": energy_max_units(item)} if energy_max_units(item) else {}),
        **({"energy_contingency_units": energy_contingency_units(item)} if energy_contingency_units(item) else {}),
        **({"energy_live": True} if energy_live(item) else {}),
    }


def _spec_from(flat: Mapping[str, Any]) -> Any:
    """Rebuild the production task type from a flattened spawn."""
    from gigaforge.core.contracts import SubAgentSpec

    return SubAgentSpec(
        name=str(flat.get("name") or "agent"),
        goal=str(flat.get("goal") or ""),
        phase=str(flat.get("phase") or "code"),
        focus_paths=tuple(flat.get("focus_paths") or ()),
        symbols=tuple(flat.get("symbols") or ()),
        budget_tokens=int(flat.get("budget_tokens") or 0),
        use_cache=bool(flat.get("use_cache", True)),
        dry_run=bool(flat.get("dry_run", False)),
        max_fix_iterations=flat.get("max_fix_iterations"),
        metadata=dict(flat.get("metadata") or {}),
        shared_context=dict(flat.get("shared_context") or {}),
        depends_on=dependency_names(flat),
        requires_evidence=evidence_requirements(flat),
        energy_units=energy_units(flat),
        energy_max_units=energy_max_units(flat),
        energy_contingency_units=energy_contingency_units(flat),
        energy_live=energy_live(flat),
    )


def _spawn_from(flat: Mapping[str, Any]) -> SubAgentSpawn:
    """Rebuild the A2A task type from a flattened spawn."""
    from pathlib import Path

    if has_dependencies(flat):
        raise ValueError("completion dependencies require native production fan-out")
    return SubAgentSpawn(
        payload=dict(flat.get("payload") or {}),
        budget_tokens=int(flat.get("budget_tokens") or 0),
        worktree=Path(str(flat.get("worktree") or ".")),
        resource_files=list(flat.get("resource_files") or []),
    )
