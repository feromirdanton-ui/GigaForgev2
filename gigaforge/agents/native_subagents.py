"""Native fan-out. Reuse production ownership, cleanup and A2A resource locks.

This backend deliberately has no LangGraph checkpoint/interrupt semantics.
Never fall back to another engine after a child may have executed.
"""
from __future__ import annotations

from typing import Any, Sequence


def run_subagents_native(runner: Any, spawns: Sequence[Any], agent_factory: Any,
                         *, checkpointer: Any = None, parent_ctx: Any = None,
                         parallel: bool = True) -> list[Any]:
    from gigaforge.economy import current_scope
    if current_scope.get() is not None:
        raise ValueError("nested fan-out inside delegated energy scope is unsupported")
    if checkpointer is not None:
        raise ValueError("native subagent fan-out does not accept a LangGraph checkpointer")
    if not spawns:
        return []
    from gigaforge.agents.subagent_contract import normalise_spawn, _spec_from, _spawn_from
    from gigaforge.core.sync_adapter import await_blocking

    from gigaforge.conductor import has_dependencies, compile_plan
    from gigaforge.core.contracts import SubAgentSpec
    dependencies = [has_dependencies(s) for s in spawns]
    if any(dependencies):
        from gigaforge.core.agents import SubAgentRunner as ProductionRunner
        if not isinstance(runner, ProductionRunner) or not all(isinstance(s, SubAgentSpec) for s in spawns):
            raise ValueError("completion dependencies require typed native production assignments")
        # Validate before the legacy codec can coerce a malformed token cap.
        compile_plan(spawns, parent_ctx)
    flat = [normalise_spawn(s) for s in spawns]
    if hasattr(runner, "spawn_one"):
        # Use the established production runner rather than duplicating Git
        # lifecycle, scoped assignments, result normalization and worker caps.
        from gigaforge.core.agents import _slug
        specs = [_spec_from(s) for s in flat]
        if len({_slug(s.name).casefold() for s in specs}) != len(specs):
            raise ValueError("duplicate subagent workspace identity")
        if not hasattr(runner, "spawn"):
            raise TypeError("native production fan-out requires the production spawn contract")
        return runner.spawn(specs, parent_ctx=parent_ctx, parallel=parallel, cleanup=True)

    # A2A runner preserves resource locks even when parallel=True. Duplicate
    # file names within one assignment are deduplicated to avoid self-deadlock.
    workers = getattr(runner, "max_workers", None)
    if workers is None:
        workers = getattr(getattr(runner, "settings", None), "max_parallel", len(spawns))
    limit = max(1, min(len(spawns), int(workers or 1))) if parallel else 1
    results = await_blocking(runner.run_parallel(
        [_spawn_from(s) for s in flat], agent_factory, max_concurrency=limit,
    ))
    return [{**r, "spawn_index": i} for i, r in enumerate(results)]
