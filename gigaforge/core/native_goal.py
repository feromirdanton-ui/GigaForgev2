"""Goal adapter for ForgeKernel. No separate author/verify/publish implementation.

Opt-in continuity admits only reconciled committed author boundaries.
Pending effects and prior approvals are never replayed.
"""
from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor

from gigaforge.native_runtime import CheckpointJournal, END, Transition, execute


def execute_goal(nodes, initial, *, goal_id, path, max_cycles, cancellation=None, emit=None,
                 workspace=None, resume=False, identity="", require_approval=False):
    from gigaforge.core.langgraph_goal import GoalState
    from gigaforge.core.continuity import WORKFLOW, admit, workspace_identity

    def cancelled():
        return cancellation is not None and cancellation.cancelled

    def guard(name, transition):
        def node(state):
            if cancelled():
                return {"status": "cancelled", "accepted": False,
                        "error": str(cancellation.reason or "cancelled")}
            delta = transition.node(state)
            if name == "author" and identity:
                snapshot = ""
                if delta.get("accepted") is True and delta.get("status") == "running":
                    try:
                        snapshot = workspace_identity(workspace)
                    except (OSError, ValueError):
                        pass
                if not snapshot and delta.get("accepted") is True:
                    event({"event": "goal.continuity_snapshot_unavailable", "episode": goal_id})
                delta = {**delta, "continuity_snapshot": snapshot}
            return delta

        def route(state):
            return END if state.get("status") == "cancelled" else transition.route(state)
        return Transition(node, route)

    def event(payload):
        if emit is not None:
            try:
                emit(payload["event"], payload)
            except Exception:
                pass  # telemetry is not an execution effect

    def run():
        with CheckpointJournal(path, max_state_bytes=8 * 1024 * 1024,
                               retain_initial=bool(identity)) as journal:
            return asyncio.run(execute(
                nodes={name: guard(name, t) for name, t in nodes.items()},
                schema=GoalState, initial=initial, start="author",
                max_transitions=2 * max_cycles + 2, journal=journal,
                episode=goal_id, workflow_id=WORKFLOW, emit=event, resume=resume,
                reconcile=(lambda state, node, seq: admit(
                    initial, state, node, seq, identity=identity, workspace=workspace,
                    require_approval=require_approval)) if resume else None,
            ))

    # A synchronous Goal can be invoked from an asynchronous host. The private
    # loop never takes over that host's event loop; wait for its actual outcome.
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return run()
    with ThreadPoolExecutor(max_workers=1, thread_name_prefix="forge-goal") as pool:
        from gigaforge.economy import submit_scoped
        return submit_scoped(pool, run).result()
