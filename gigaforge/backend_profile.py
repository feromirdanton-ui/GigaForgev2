"""One backend-selection policy for the product runtime and its child workflows.

The reference profile remains the default; native is an explicit opt-in.
Per-component settings override the profile, never an import failure.
"""
from __future__ import annotations

import os
from collections.abc import Mapping

COMPONENTS = ("react", "subagent", "goal")


def backend_plan(env: Mapping[str, str] | None = None) -> dict[str, str]:
    env = os.environ if env is None else env
    profile = (env.get("GIGAFORGE_RUNTIME_PROFILE") or "reference").strip().lower()
    if profile not in {"reference", "native"}:
        raise ValueError(f"unknown GIGAFORGE_RUNTIME_PROFILE {profile!r}")
    default = "native" if profile == "native" else "langgraph"
    result = {}
    for component in COMPONENTS:
        name = f"GIGAFORGE_{component.upper()}_ENGINE"
        choice = (env.get(name) or default).strip().lower()
        if choice == "graph":
            choice = "langgraph"
        if choice in {"classic", "legacy", "loop"}:
            raise RuntimeError(f"{name}={choice}: {choice} is no longer supported; LangGraph is required for the reference profile (or select native explicitly)")
        if choice not in {"native", "langgraph"}:
            raise ValueError(f"{name} must be native or langgraph, not {choice!r}")
        result[component] = choice
    return result


def resolve_backend(component: str, explicit: str | None = None, *, require: bool = True) -> str:
    choice = backend_plan()[component]
    if explicit:
        choice = explicit.strip().lower()
        if choice == "graph":
            choice = "langgraph"
        if choice not in {"native", "langgraph"}:
            raise ValueError(f"unsupported {component} engine {choice!r}")
    if require and choice == "langgraph":
        from gigaforge.core.langgraph_runtime import require_langgraph
        require_langgraph()
    return choice
