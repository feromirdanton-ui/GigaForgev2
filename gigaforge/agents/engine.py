"""Explicit execution backend dispatch; no silent fallback."""
from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

__all__ = [
    "react_engine",
    "subagent_engine",
    "run_react",
    "run_subagents",
]


def react_engine() -> str:
    from gigaforge.backend_profile import resolve_backend
    return resolve_backend("react")


def subagent_engine() -> str:
    from gigaforge.backend_profile import resolve_backend
    return resolve_backend("subagent")


def run_react(
    runner: Any,
    task: str,
    state: Any,
    *,
    ctx: Any,
    bootstrap_hint: str | None = None,
    checkpointer: Any = None,
    thread_id: str = "",
    engine: str | None = None,
) -> Any:
    """Run the selected backend, without validating an unused backend."""
    chosen = (engine or react_engine()).strip().lower()
    from gigaforge.economy import current_scope
    if current_scope.get() is not None and chosen != "native":
        raise ValueError("energy delegation requires native ReAct")
    if chosen == "native":
        from gigaforge.agents.langgraph_react import run_react_native as run
    elif chosen in {"langgraph", "graph"}:
        from gigaforge.core.langgraph_runtime import require_langgraph
        require_langgraph()
        from gigaforge.agents.langgraph_react import run_react_graph as run
    else:
        raise RuntimeError(f"unsupported ReAct engine {chosen!r}")

    return run(
        runner,
        task,
        state,
        ctx=ctx,
        bootstrap_hint=bootstrap_hint,
        checkpointer=checkpointer,
        thread_id=thread_id,
    )


def run_subagents(
    runner: Any,
    spawns: Sequence[Any],
    agent_factory: Callable[[dict[str, Any], Any, int], Any],
    *,
    checkpointer: Any = None,
    thread_id: str = "subagents",
    engine: str | None = None,
    **classic_kwargs: Any,
) -> list[Any]:
    """Run a selected sub-agent backend in spawn order."""
    from gigaforge.economy import current_scope
    if current_scope.get() is not None:
        raise ValueError("nested fan-out inside delegated energy scope is unsupported")
    chosen = (engine or subagent_engine()).strip().lower()
    if chosen == "native":
        from gigaforge.agents.native_subagents import run_subagents_native
        return run_subagents_native(
            runner, spawns, agent_factory, checkpointer=checkpointer,
            parent_ctx=classic_kwargs.get("parent_ctx"),
            parallel=classic_kwargs.get("parallel", True),
        )
    from gigaforge.conductor import has_dependencies
    if any(has_dependencies(s) for s in spawns):
        raise ValueError("completion dependencies require native production fan-out")
    if chosen not in {"langgraph", "graph"}:
        raise RuntimeError(f"unsupported sub-agent engine {chosen!r}; LangGraph is required")
    from gigaforge.core.langgraph_runtime import require_langgraph
    require_langgraph()
    from gigaforge.agents.langgraph_subagents import run_subagents_graph

    return run_subagents_graph(
        runner,
        spawns,
        agent_factory,
        checkpointer=checkpointer,
        thread_id=thread_id,
        parent_ctx=classic_kwargs.get("parent_ctx"),
    )
