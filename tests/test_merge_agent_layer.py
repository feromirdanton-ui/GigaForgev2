"""Regression tests for the level-2 agent layer (LangGraph + deepagents).

The merge plan splits GigaForge in two levels and this suite guards the seam:

* the **deterministic core** (``dag.py`` contracts, ``l0/``, ``firewall/``,
  ``router.py``/``budgets.py``/``breaker.py``, ``bench/``) must stay untouched
  and keep working — those modules are imported here only to prove they still
  load and behave;
* the **agent runtime** (goal mode, ReAct, sub-agents) must run on LangGraph
  with checkpointing, ``interrupt()`` approval and event streaming.

Everything runs offline: the pipeline, verifier and model client are fakes, so
the suite is deterministic and free.
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

import pytest

from gigaforge.core.langgraph_runtime import (
    graph_state_summary,
    iter_graph_events,
    open_checkpointer,
    thread_config,
)

def test_langgraph_is_installed() -> None:
    """The base install must include the agent runtime."""
    from gigaforge.core.langgraph_runtime import require_langgraph

    require_langgraph()


# ── fakes ────────────────────────────────────────────────────────────────────
class FakeResult:
    """The subset of ``PipelineResult`` the goal graph reads."""

    def __init__(self, *, accepted: bool, changed: list[str] | None = None,
                 diff: str = "", error: str = "", tokens: int = 7, calls: int = 1) -> None:
        self.accepted = accepted
        self.status = "succeeded" if accepted else "rejected"
        self.changed_files = changed or []
        self.final_diff = diff
        self.summary = "ok" if accepted else "no change"
        self.error = error
        self.tokens = tokens
        self.calls = calls
        self.duration_ms = 1.0
        self.nodes: list[dict[str, Any]] = []


class FakePipeline:
    """Accepts on the Nth call, so a retry path can be exercised."""

    def __init__(self, *, accept_on: int = 1, changed: list[str] | None = None) -> None:
        self.accept_on = accept_on
        self.calls = 0
        self.changed = changed or ["calc.py"]
        self.prompts: list[str] = []
        self.budgets: list[int] = []

    def run(self, prompt: str, **kwargs: Any) -> FakeResult:
        self.calls += 1
        self.prompts.append(prompt)
        budget = int(kwargs.get("budget_tokens") or 0)
        self.budgets.append(budget)
        tokens = min(7, budget) if budget else 7
        if self.calls >= self.accept_on:
            return FakeResult(
                accepted=True, changed=self.changed, diff="--- a\n+++ b\n", tokens=tokens
            )
        return FakeResult(
            accepted=False, error="validator rejected the diff", tokens=tokens
        )


class OverBudgetPipeline(FakePipeline):
    """Reports more usage than the goal budget passed by the graph."""

    def run(self, prompt: str, **kwargs: Any) -> FakeResult:
        result = super().run(prompt, **kwargs)
        result.tokens = int(kwargs.get("budget_tokens") or 0) + 1
        return result


class FakeCheck:
    def __init__(self, name: str, status: str, summary: str = "") -> None:
        self.name = name
        self.status = status
        self.summary = summary
        self.required = True

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "status": self.status, "summary": self.summary,
                "required": self.required}


class FakeReport:
    def __init__(self, passed: bool | None) -> None:
        self.passed = passed
        self.checks = [FakeCheck("pytest", "passed" if passed else "failed", "1 failed")]

    def feedback(self, *, limit: int = 3500) -> str:
        return "" if self.passed else "- pytest: failed — 1 failed"

    def to_dict(self) -> dict[str, Any]:
        return {"passed": self.passed, "checks": [c.to_dict() for c in self.checks]}


class FakeVerifier:
    def __init__(self, results: list[bool | None] | None = None) -> None:
        self.results = list(results or [True])
        self.calls = 0

    def verify(self, root: Path, changed: list[str], goal: str) -> FakeReport:
        index = min(self.calls, len(self.results) - 1)
        self.calls += 1
        return FakeReport(self.results[index])


class FakeWorkspace:
    def __init__(self) -> None:
        self.root = Path("/tmp/ws")
        self.published: list[list[str]] = []

    def publish(self, changed: list[str]) -> list[str]:
        self.published.append(list(changed))
        return list(changed)


# ── plumbing ─────────────────────────────────────────────────────────────────
def test_checkpointer_is_durable_and_reopenable(tmp_path: Path) -> None:
    path = tmp_path / "graph.sqlite3"
    saver, conn = open_checkpointer(path)
    assert conn is not None
    conn.close()
    assert path.exists()
    # A second open must see the same file (that is what makes resume work).
    saver2, conn2 = open_checkpointer(path)
    assert conn2 is not None
    conn2.close()


def test_in_memory_checkpointer_has_no_connection() -> None:
    saver, conn = open_checkpointer(None)
    assert conn is None
    assert saver is not None


def test_thread_config_carries_thread_id() -> None:
    cfg = thread_config("goal-1", checkpoint_ns="x")
    assert cfg["configurable"]["thread_id"] == "goal-1"
    assert cfg["configurable"]["checkpoint_ns"] == "x"


# ── goal graph ───────────────────────────────────────────────────────────────
def _run_goal(tmp_path: Path, **kwargs: Any):
    from gigaforge.core.langgraph_goal import run_goal_graph

    pipeline = kwargs.pop("pipeline", FakePipeline())
    verifier = kwargs.pop("verifier", FakeVerifier())
    workspace = kwargs.pop("workspace", FakeWorkspace())
    return run_goal_graph(
        pipeline,
        repo_root=tmp_path,
        goal="make add() work",
        verifier=verifier,
        workspace=workspace,
        checkpoint_path=tmp_path / "cp.sqlite3",
        **kwargs,
    )


def test_goal_graph_completes_and_publishes(tmp_path: Path) -> None:
    workspace = FakeWorkspace()
    result = _run_goal(tmp_path, workspace=workspace)
    assert result.status == "completed"
    assert result.accepted is True
    assert result.published_files == ["calc.py"]
    assert workspace.published == [["calc.py"]]
    assert len(result.cycles) == 1


def test_goal_graph_retries_until_verification_passes(tmp_path: Path) -> None:
    pipeline = FakePipeline(accept_on=1)
    verifier = FakeVerifier([False, True])
    result = _run_goal(tmp_path, pipeline=pipeline, verifier=verifier)
    assert result.status == "completed"
    assert len(result.cycles) == 2
    # The second cycle's prompt must carry the first cycle's failure forward.
    assert "Previous cycle feedback" in pipeline.prompts[1]


def test_goal_graph_stops_repeating_failed_output_before_cycle_limit(tmp_path: Path) -> None:
    pipeline = FakePipeline(accept_on=99)
    result = _run_goal(tmp_path, pipeline=pipeline, max_cycles=3)
    assert pipeline.calls == 2
    assert result.status == "needs_attention"
    assert result.accepted is False
    assert "same output and failure repeated" in result.error
    assert result.cycles[0].output_fingerprint
    assert result.cycles[0].output_fingerprint == result.cycles[1].output_fingerprint


def test_goal_graph_stops_repeating_verification_failure(tmp_path: Path) -> None:
    pipeline = FakePipeline()
    result = _run_goal(
        tmp_path,
        pipeline=pipeline,
        verifier=FakeVerifier([False]),
        max_cycles=6,
    )

    assert pipeline.calls == 2
    assert len(result.cycles) == 2
    assert result.status == "needs_attention"
    assert result.cycles[0].output_fingerprint == result.cycles[1].output_fingerprint
    assert result.cycles[0].verification == result.cycles[1].verification


def test_goal_graph_shares_token_budget_across_cycles(tmp_path: Path) -> None:
    pipeline = FakePipeline(accept_on=99)

    result = _run_goal(
        tmp_path, pipeline=pipeline, max_cycles=5, budget_tokens=7
    )

    assert pipeline.calls == 1
    assert pipeline.budgets == [7]
    assert result.cycles[0].tokens == result.tokens == result.budget_tokens == 7
    assert result.status == "blocked"
    assert "budget exhausted" in result.error


def test_goal_graph_blocks_when_pipeline_exceeds_remaining_token_budget(
    tmp_path: Path,
) -> None:
    pipeline = OverBudgetPipeline(accept_on=99)
    events: list[str] = []

    result = _run_goal(
        tmp_path,
        pipeline=pipeline,
        max_cycles=5,
        budget_tokens=7,
        emit=lambda event, _payload: events.append(event),
    )

    assert pipeline.calls == 1
    assert result.status == "blocked"
    assert result.accepted is False
    assert result.tokens == 8
    assert result.budget_tokens == 7
    assert "exceeded the remaining goal token budget" in result.error
    assert "goal.budget_exceeded" in events


def test_goal_graph_resume_keeps_usage_and_accepts_a_larger_total_cap(
    tmp_path: Path,
) -> None:
    pipeline = FakePipeline(accept_on=99)
    first = _run_goal(
        tmp_path, pipeline=pipeline, max_cycles=5, budget_tokens=7
    )

    resumed = _run_goal(
        tmp_path,
        pipeline=pipeline,
        goal_id=first.goal_id,
        resume=True,
        max_cycles=5,
        budget_tokens=14,
    )

    assert pipeline.budgets == [7, 7]
    assert resumed.tokens == resumed.budget_tokens == 14
    assert resumed.status == "needs_attention"


def test_goal_graph_blocks_when_verifier_unavailable(tmp_path: Path) -> None:
    pipeline = FakePipeline()
    result = _run_goal(tmp_path, pipeline=pipeline, verifier=FakeVerifier([None]))
    assert result.status == "blocked"
    assert result.accepted is False
    assert pipeline.calls == 1


def test_goal_graph_records_engine_and_persists(tmp_path: Path) -> None:
    result = _run_goal(tmp_path)
    record = json.loads((tmp_path / ".gigaforge" / "goals" / f"{result.goal_id}.json").read_text())
    assert record["engine"] == "langgraph"
    assert record["status"] == "completed"
    assert record["schema_version"] == 1


def test_goal_graph_emits_stream_events(tmp_path: Path) -> None:
    seen: list[str] = []
    _run_goal(tmp_path, emit=lambda event, payload: seen.append(event))
    assert "goal.cycle_start" in seen
    assert "goal.verify_start" in seen
    assert "goal.publish" in seen


def test_goal_graph_interrupt_approval_apply(tmp_path: Path) -> None:
    asked: list[str] = []

    def approve(diff: str) -> bool:
        asked.append(diff)
        return True

    result = _run_goal(tmp_path, approve=approve)
    assert result.status == "completed"
    assert len(asked) == 1
    assert "calc.py" in asked[0]


def test_goal_graph_interrupt_approval_reject_does_not_publish(tmp_path: Path) -> None:
    workspace = FakeWorkspace()
    result = _run_goal(tmp_path, workspace=workspace, approve=lambda _d: False, max_cycles=2)
    assert workspace.published == []
    assert result.status == "needs_attention"
    assert "declined" in result.error


def test_goal_graph_without_gate_never_interrupts(tmp_path: Path) -> None:
    result = _run_goal(tmp_path, approve=None)
    assert result.status == "completed"


def test_goal_graph_resume_returns_completed_record(tmp_path: Path) -> None:
    from gigaforge.core.langgraph_goal import run_goal_graph

    first = _run_goal(tmp_path)
    again = run_goal_graph(
        FakePipeline(),
        repo_root=tmp_path,
        goal_id=first.goal_id,
        resume=True,
        checkpoint_path=tmp_path / "cp.sqlite3",
    )
    assert again.status == "completed"
    assert again.goal_id == first.goal_id


def test_goal_graph_rejects_empty_goal(tmp_path: Path) -> None:
    from gigaforge.core.langgraph_goal import run_goal_graph

    with pytest.raises(ValueError):
        run_goal_graph(FakePipeline(), repo_root=tmp_path, goal="  ")


def test_goal_graph_rejects_bad_cycle_limit(tmp_path: Path) -> None:
    from gigaforge.core.langgraph_goal import run_goal_graph

    with pytest.raises(ValueError):
        run_goal_graph(FakePipeline(), repo_root=tmp_path, goal="x", max_cycles=0)


def test_goal_graph_handles_pipeline_exception(tmp_path: Path) -> None:
    class Boom(FakePipeline):
        def run(self, prompt: str, **kwargs: Any) -> FakeResult:
            raise RuntimeError("provider exploded")

    result = _run_goal(tmp_path, pipeline=Boom())
    assert result.status == "failed"
    assert "provider exploded" in result.error


def test_goal_graph_state_is_json_serialisable(tmp_path: Path) -> None:
    """A SQLite checkpointer can only store JSON-safe values."""
    from gigaforge.core.langgraph_goal import build_goal_graph

    graph = build_goal_graph(
        FakePipeline(), repo_root=tmp_path, verifier=FakeVerifier(), workspace=FakeWorkspace()
    )
    config = thread_config("json-check")
    for _ in graph.stream({"goal": "x", "goal_id": "json-check", "max_cycles": 1,
                           "cycles": [], "status": "running"}, config, stream_mode="updates"):
        pass
    values = graph.get_state(config).values
    json.dumps(values, default=str)  # must not raise


# ── ReAct graph ──────────────────────────────────────────────────────────────
class FakeChatResult:
    def __init__(self, content: str) -> None:
        self.content = content
        self.usage = {"prompt_tokens": 10, "completion_tokens": 5}
        self.estimated = False
        self.finish_reason = "stop"


class FakeClient:
    """Replays a scripted list of ReAct JSON answers."""

    def __init__(self, answers: list[str]) -> None:
        self.answers = list(answers)
        self.calls = 0
        self.max_tokens: list[int] = []

    async def chat(self, model: Any, messages: Any, **kwargs: Any) -> FakeChatResult:
        index = min(self.calls, len(self.answers) - 1)
        self.calls += 1
        self.max_tokens.append(int(kwargs.get("max_tokens") or 0))
        return FakeChatResult(self.answers[index])


class FakeRouter:
    def route(self, phase: str) -> str:
        return "GigaChat"

    last_route = None


class FakeBudgets:
    def __init__(self, remaining: int = 100_000) -> None:
        self.task_remaining = remaining
        self.reservations: list[tuple[int, int]] = []

    def remaining(self, phase: str) -> int:
        return 100_000

    def task_remaining_for(self, task_id: str) -> int:
        return self.task_remaining

    def check(self, *a: Any, **k: Any) -> None:
        return None

    def commit_task(self, *a: Any, **k: Any) -> None:
        return None

    def check_overshoot(self, *a: Any, **k: Any) -> None:
        return None

    def reserve(self, *a: Any, **k: Any) -> Any:
        tokens_in, tokens_out = int(a[1]), int(a[2])
        if tokens_in + tokens_out > self.task_remaining:
            from gigaforge.client.errors import BudgetExceeded

            raise BudgetExceeded("test task budget exceeded")
        self.reservations.append((tokens_in, tokens_out))
        from tests.budget_stubs import NullClaim

        return NullClaim()


class FakeTracer:
    def trace(self, *a: Any, **k: Any) -> None:
        return None


class FakeSettings:
    budget_plan_out = 600
    budget_react_out = 1_800


class FakeTool:
    def __init__(self, name: str, output: str) -> None:
        self.name = name
        self.output = output
        self.calls = 0

    async def run(self, action_input: str, *, ctx: Any) -> str:
        self.calls += 1
        return self.output


def _react_runner(answers: list[str], tools: list[FakeTool]):
    from gigaforge.agents.react import ReActRunner, ToolRegistry

    registry = ToolRegistry()
    for tool in tools:
        registry.register(tool)
    return ReActRunner(
        FakeClient(answers),
        FakeRouter(),
        FakeBudgets(),
        FakeTracer(),
        registry=registry,
        max_steps=4,
        settings=FakeSettings(),
    )


def _react_ctx(tmp_path: Path):
    from gigaforge.agents.react import ReActContext

    return ReActContext(repo_root=tmp_path, worktree=tmp_path, index=None, sandbox=None)


def _task_state():
    from gigaforge.core.task_state import TaskState

    return TaskState(run_id="r1", task_id="t1", goal="find add")


def test_react_graph_finishes_with_plan(tmp_path: Path) -> None:
    from gigaforge.agents.langgraph_react import run_react_graph

    finish = json.dumps({
        "thought": "done",
        "action": "finish",
        "action_input": json.dumps([{"tool": "edit_function", "args": {"name": "add"}}]),
    })
    runner = _react_runner([finish], [])
    result = run_react_graph(
        runner, "find add", _task_state(), ctx=_react_ctx(tmp_path), thread_id="t-react"
    )
    assert result.finished is True
    assert result.finish_reason == "finish_action"
    assert result.plan and result.plan[0].tool == "edit_function"


def test_react_graph_runs_a_tool_then_finishes(tmp_path: Path) -> None:
    from gigaforge.agents.langgraph_react import run_react_graph

    grep = FakeTool("grep", "calc.py:3:def add")
    step = json.dumps({"thought": "look", "action": "grep", "action_input": "def add"})
    finish = json.dumps({"thought": "done", "action": "finish", "action_input": "[]"})
    runner = _react_runner([step, finish], [grep])
    result = run_react_graph(
        runner, "find add", _task_state(), ctx=_react_ctx(tmp_path), thread_id="t-react-2"
    )
    assert grep.calls == 1
    assert result.finished is True
    assert result.llm_calls == 2


def test_react_graph_uses_react_output_cap_and_remaining_task_budget(
    tmp_path: Path,
) -> None:
    from gigaforge.agents.langgraph_react import run_react_graph

    finish = json.dumps({"thought": "done", "action": "finish", "action_input": "[]"})
    runner = _react_runner([finish], [])
    runner.guards.install(runner.registry)
    trajectory = [{
        "role": "user",
        "content": runner.compose_initial_prompt("find add", _task_state()),
    }]
    trajectory.extend(runner.guards.opening_messages(trajectory))
    estimated_input = (sum(len(item["content"]) for item in trajectory) + 2) // 3
    runner._budgets.task_remaining = estimated_input + 700

    result = run_react_graph(
        runner, "find add", _task_state(), ctx=_react_ctx(tmp_path), thread_id="t-react-budget"
    )

    assert result.finish_reason == "finish_action"
    assert runner.client.max_tokens == [700]
    assert runner.budgets.reservations == [(estimated_input, 700)]


def test_react_graph_stops_at_max_steps(tmp_path: Path) -> None:
    from gigaforge.agents.langgraph_react import run_react_graph

    grep = FakeTool("grep", "nothing")
    step = json.dumps({"thought": "again", "action": "grep", "action_input": "x"})
    runner = _react_runner([step], [grep])
    result = run_react_graph(
        runner, "loop", _task_state(), ctx=_react_ctx(tmp_path), thread_id="t-react-3"
    )
    assert result.finished is False
    assert result.finish_reason == "max_steps"
    assert grep.calls == 1  # repeated observations are content-addressed
    assert result.llm_calls == 4


def test_react_graph_repairs_unparseable_answer(tmp_path: Path) -> None:
    from gigaforge.agents.langgraph_react import run_react_graph

    finish = json.dumps({"thought": "ok", "action": "finish", "action_input": "[]"})
    runner = _react_runner(["not json at all", finish], [])
    result = run_react_graph(
        runner, "x", _task_state(), ctx=_react_ctx(tmp_path), thread_id="t-react-4"
    )
    assert result.finished is True
    assert any(step.get("error") == "parse_failed" for step in result.steps)


def test_react_graph_unknown_tool_is_an_observation(tmp_path: Path) -> None:
    from gigaforge.agents.langgraph_react import run_react_graph

    bad = json.dumps({"thought": "?", "action": "nope", "action_input": ""})
    finish = json.dumps({"thought": "ok", "action": "finish", "action_input": "[]"})
    runner = _react_runner([bad, finish], [])
    result = run_react_graph(
        runner, "x", _task_state(), ctx=_react_ctx(tmp_path), thread_id="t-react-5"
    )
    assert result.finished is True


def test_react_graph_loop_breaker_nudges_are_human_messages(tmp_path: Path) -> None:
    """The breaker must inject a HumanMessage, never a system message."""
    import asyncio

    from gigaforge.agents.langgraph_react import build_react_graph
    from gigaforge.core.loop_breaker import LoopBreaker

    grep = FakeTool("grep", "nothing")
    step = json.dumps({"thought": "again", "action": "grep", "action_input": "x"})
    runner = _react_runner([step], [grep])
    graph = build_react_graph(
        runner, ctx=_react_ctx(tmp_path), state=_task_state(), breaker=LoopBreaker()
    )
    config = thread_config("t-react-nudge")

    async def _drive() -> None:
        async for _chunk in graph.astream(
            {"task": "x", "step_idx": 0, "max_steps": 4, "trajectory": [], "steps": [],
             "finished": False, "plan": [], "localization": {}, "llm_calls": 0,
             "tokens_in": 0, "tokens_out": 0, "nudges": []},
            config,
            stream_mode="updates",
        ):
            pass

    asyncio.run(_drive())
    trajectory = graph.get_state(config).values.get("trajectory") or []
    nudges = [m for m in trajectory if "[NUDGE]" in str(m.get("content") or "")]
    assert nudges, "the breaker should have injected a nudge"
    assert all(m["role"] == "user" for m in nudges)


# ── sub-agent graph ──────────────────────────────────────────────────────────
def test_subagent_graph_preserves_spawn_order(tmp_path: Path) -> None:
    import asyncio

    from gigaforge.agents.langgraph_subagents import run_subagents_graph
    from gigaforge.agents.subagents import SubAgentRunner, SubAgentSpawn

    async def factory(payload: dict[str, Any], worktree: Any, budget: int) -> dict[str, Any]:
        # Later spawns finish first, so completion order != spawn order.
        await asyncio.sleep(0.01 * (3 - int(payload["i"])))
        return {"i": payload["i"]}

    spawns = [
        SubAgentSpawn(payload={"i": i}, budget_tokens=100, worktree=tmp_path)
        for i in range(3)
    ]
    results = run_subagents_graph(
        SubAgentRunner(), spawns, factory, thread_id="t-sub"
    )
    assert [r["i"] for r in results] == [0, 1, 2]
    assert [r["spawn_index"] for r in results] == [0, 1, 2]


def test_subagent_graph_respects_configured_concurrency(tmp_path: Path) -> None:
    import threading
    import time

    from gigaforge.agents.langgraph_subagents import run_subagents_graph
    from gigaforge.core.contracts import SubAgentSpec

    class Runner:
        max_workers = 1

        def __init__(self) -> None:
            self.active = 0
            self.peak = 0
            self.lock = threading.Lock()

        def spawn_one(self, spec: Any, *, parent_ctx: Any, index: int) -> dict[str, Any]:
            with self.lock:
                self.active += 1
                self.peak = max(self.peak, self.active)
            time.sleep(0.02)
            with self.lock:
                self.active -= 1
            return {"name": spec.name, "spawn_index": index, "ok": True}

    runner = Runner()
    spawns = [
        SubAgentSpec(name=f"work-{index}", goal=f"goal {index}")
        for index in range(3)
    ]

    results = run_subagents_graph(
        runner,
        spawns,
        lambda *_args: {},
        thread_id=f"subagent-max-one-{tmp_path.name}",
    )

    assert runner.peak == 1
    assert [result.name for result in results] == ["work-0", "work-1", "work-2"]


def test_subagent_graph_empty_spawns() -> None:
    from gigaforge.agents.langgraph_subagents import run_subagents_graph
    from gigaforge.agents.subagents import SubAgentRunner

    assert run_subagents_graph(SubAgentRunner(), [], lambda *a: {}) == []


def test_subagent_graph_isolates_a_crashing_child(tmp_path: Path) -> None:
    from gigaforge.agents.langgraph_subagents import run_subagents_graph
    from gigaforge.agents.subagents import SubAgentRunner, SubAgentSpawn

    async def factory(payload: dict[str, Any], worktree: Any, budget: int) -> dict[str, Any]:
        if payload.get("boom"):
            raise RuntimeError("child died")
        return {"ok": True}

    spawns = [
        SubAgentSpawn(payload={"boom": True}, budget_tokens=10, worktree=tmp_path),
        SubAgentSpawn(payload={}, budget_tokens=10, worktree=tmp_path),
    ]
    results = run_subagents_graph(SubAgentRunner(), spawns, factory, thread_id="t-sub-crash")
    assert results[0]["killed"] is True
    assert results[1]["ok"] is True


# ── level-1 core must be untouched ───────────────────────────────────────────
def test_deterministic_core_still_loads() -> None:
    """The differentiators must not have been dragged onto LangGraph."""
    from gigaforge.bench import harness  # noqa: F401
    from gigaforge.core import breaker, budgets, contracts, dag, router  # noqa: F401
    from gigaforge.firewall import diff, slicer, validator  # noqa: F401
    from gigaforge.l0 import index, store  # noqa: F401

    assert dag.DagExecutor is not None
    assert contracts.NodeSpec is not None


def test_dag_contracts_still_enforced() -> None:
    from gigaforge.core.contracts import NodeSpec
    from gigaforge.core.dag import DagExecutor
    from gigaforge.core.errors import UnknownDependencyError

    # The executor validates in its constructor, so a malformed graph fails
    # before any node runs — that behaviour must survive the merge.
    with pytest.raises(UnknownDependencyError):
        DagExecutor([
            NodeSpec(name="a", fn=lambda ctx, inputs: {"x": 1}, provides=("x",)),
            NodeSpec(name="b", fn=lambda ctx, inputs: {"y": 2}, requires=("missing",),
                     provides=("y",)),
        ])


def test_goal_engine_switch_defaults_to_langgraph(monkeypatch: pytest.MonkeyPatch) -> None:
    from gigaforge.runtime import _langgraph_goal_enabled

    monkeypatch.delenv("GIGAFORGE_GOAL_ENGINE", raising=False)
    assert _langgraph_goal_enabled() is True
    monkeypatch.setenv("GIGAFORGE_GOAL_ENGINE", "classic")
    with pytest.raises(RuntimeError, match="classic is no longer supported"):
        _langgraph_goal_enabled()
    monkeypatch.setenv("GIGAFORGE_GOAL_ENGINE", "langgraph")
    assert _langgraph_goal_enabled() is True


def test_chat_uses_langgraph_backend_for_goal_mode() -> None:
    from gigaforge.ui.chat import LangGraphBackend, default_engine

    engine = default_engine(
        store=None,  # type: ignore[arg-type]
        goal_mode=True,
        goal_runner_factory=lambda goal, **kw: {"status": "completed"},
    )
    assert isinstance(engine.backend, LangGraphBackend)


def test_chat_keeps_pipeline_backend_for_one_shot_runs() -> None:
    from gigaforge.ui.chat import PipelineBackend, default_engine

    engine = default_engine(store=None, goal_mode=False)  # type: ignore[arg-type]
    assert isinstance(engine.backend, PipelineBackend)



def test_react_graph_accepts_finish_on_last_step(tmp_path):
    from gigaforge.agents.langgraph_react import run_react_graph
    step = json.dumps({"thought": "look", "action": "grep", "action_input": "x"})
    finish = json.dumps({"thought": "done", "action": "finish", "action_input": "[]"})
    runner = _react_runner([step, step, step, finish], [FakeTool("grep", "x.py:1:x")])
    result = run_react_graph(runner, "x", _task_state(), ctx=_react_ctx(tmp_path), thread_id="last-step")
    assert result.finished and result.finish_reason == "finish_action"
    assert result.llm_calls == 4


def test_react_graph_parse_failure_never_replays_previous_action(tmp_path):
    from gigaforge.agents.langgraph_react import run_react_graph
    tool = FakeTool("grep", "ERROR: transient")
    step = json.dumps({"thought": "look", "action": "grep", "action_input": "x"})
    finish = json.dumps({"thought": "done", "action": "finish", "action_input": "[]"})
    runner = _react_runner([step, "invalid JSON", finish], [tool])
    result = run_react_graph(runner, "x", _task_state(), ctx=_react_ctx(tmp_path), thread_id="no-replay")
    assert tool.calls == 1
    assert any("ERROR: transient" in str(m.get("content", "")) for m in result.trajectory)


def test_react_graph_parallel_is_real_and_refuses_writes(tmp_path):
    from gigaforge.agents.langgraph_react import run_react_graph
    grep, write = FakeTool("grep", "x.py:1:x"), FakeTool("write_file", "ok")
    def batch(items):
        return json.dumps({"thought": "batch", "action": "parallel", "action_input": json.dumps(items)})
    finish = json.dumps({"thought": "done", "action": "finish", "action_input": "[]"})
    runner = _react_runner([batch([{"tool": "grep", "args": "x"}, {"tool": "write_file", "args": "bad"}]), batch([{"tool": "grep", "args": "x"}, {"tool": "grep", "args": "y"}]), finish], [grep, write])
    result = run_react_graph(runner, "x", _task_state(), ctx=_react_ctx(tmp_path), thread_id="parallel-guard")
    assert write.calls == 0 and grep.calls == 2
    assert any("ERROR: [PARALLEL]" in str(m.get("content", "")) for m in result.trajectory)


@pytest.mark.parametrize('mode,expected', [('off', False), ('shadow', False), ('active', True)])
def test_adaptive_react_routes_on_evidence_only(tmp_path, monkeypatch, mode, expected):
    from gigaforge.agents.langgraph_react import run_react_graph
    from gigaforge.core.ladder import Ladder, Signals

    monkeypatch.setenv('GIGAFORGE_ADAPTIVE_REACT', mode)
    finish = json.dumps({'thought': 'done', 'action': 'finish', 'action_input': '[]'})
    runner = _react_runner(['bad json', 'bad json', finish], [])

    class Router:
        last_fallback = None
        def __init__(self):
            self.levels = []
        def decide_level(self, phase, **signals):
            return Ladder().decide(Signals(phase=phase, **signals))
        def route(self, phase, *, level=None):
            self.levels.append(level)
            return 'GigaChat-2-Max' if level is not None else 'GigaChat-2-Pro'

    router = Router()
    runner._router = router
    result = run_react_graph(runner, 'find add', _task_state(), ctx=_react_ctx(tmp_path),
                             thread_id='adaptive-mode')
    assert result.finished
    assert len(router.levels) == 3  # same route for context guard and chat
    assert (router.levels[-1] is not None) is expected
    assert result.steps[-1]['adaptive']['recommend'] is (mode != 'off')
    assert result.steps[-1]['llm_usage']['model'] == ('GigaChat-2-Max' if expected else 'GigaChat-2-Pro')


def test_goal_graph_default_checkpoint_cannot_follow_a_link(tmp_path: Path) -> None:
    from gigaforge.core.langgraph_goal import run_goal_graph

    root = tmp_path / "repo"
    goal_dir = root / ".gigaforge" / "goals"
    goal_dir.mkdir(parents=True)
    other_db = tmp_path / "other.sqlite3"
    try:
        (goal_dir / "example.graph.sqlite3").symlink_to(other_db)
    except OSError:
        pytest.skip("symlink support unavailable")
    pipeline = FakePipeline()
    with pytest.raises(ValueError, match="default Goal checkpoint path must be canonical"):
        run_goal_graph(pipeline, repo_root=root, goal="inspect", goal_id="example",
                       verifier=FakeVerifier())
    assert pipeline.calls == 0
    assert not other_db.exists() and not (goal_dir / "example.json").exists()
