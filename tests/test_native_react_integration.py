"""Product-path parity probes. Need real Tree-sitter grammar packages.

Run without LangGraph with --noconftest for the native-only cases. The reference
parity case skips if LangGraph is absent; the complete suite still requires it.
"""
import asyncio
import json

import pytest


def test_native_react_product_dispatch(tmp_path, monkeypatch):
    from gigaforge.agents.engine import react_engine
    from gigaforge.core.strategies import ReActPlan
    from test_merge_react_integration import _pipeline

    monkeypatch.setenv("GIGAFORGE_REACT_ENGINE", "native")
    monkeypatch.setenv("GIGAFORGE_ADAPTIVE_REACT", "off")
    monkeypatch.setenv("GIGAFORGE_NATIVE_JOURNAL", str(tmp_path / "native.sqlite3"))
    monkeypatch.setenv("GIGAFORGE_NATIVE_CHECKPOINTS", "on")
    assert react_engine() == "native"
    pipeline, provider = _pipeline(tmp_path)
    strategy = ReActPlan(runner_factory=pipeline._build_react_runner, max_steps=3)
    strategy.bind_run("native-product")
    outcome = strategy.plan("add email validation", "", ask=lambda *a, **k: "fallback", parse=lambda x: [x])
    assert outcome.strategy == "react"
    assert outcome.steps == ["edit_function: validate_email", "run_tests"]
    assert provider.calls and provider.calls[0]["phase"] == "react"
    from gigaforge.native_runtime import inspect_journal
    episodes = inspect_journal(tmp_path / "native.sqlite3")["episodes"]
    assert episodes and episodes[-1]["state"] == "completed"
    assert episodes[-1]["checkpoint"]["node"] == "__end__"


def _scenario(tmp_path):
    from test_merge_agent_layer import FakeTool, _react_ctx, _react_runner, _task_state
    grep = FakeTool("grep", "ERROR: transient")
    step = json.dumps({"thought": "look", "action": "grep", "action_input": "x"})
    finish = json.dumps({"thought": "done", "action": "finish", "action_input": "[]"})
    return _react_runner([step, "invalid JSON", finish], [grep]), _task_state(), _react_ctx(tmp_path), grep


def test_native_no_replay_after_parse_failure(tmp_path, monkeypatch):
    from gigaforge.agents.langgraph_react import run_react_native_async
    monkeypatch.setenv("GIGAFORGE_ADAPTIVE_REACT", "off")
    monkeypatch.delenv("GIGAFORGE_NATIVE_JOURNAL", raising=False)
    monkeypatch.setenv("GIGAFORGE_NATIVE_CHECKPOINTS", "off")
    runner, state, ctx, grep = _scenario(tmp_path)
    events = []
    result = asyncio.run(run_react_native_async(runner, "x", state, ctx=ctx, emit=events.append))
    assert result.finished and result.llm_calls == 3 and grep.calls == 1
    assert any(step.get("error") == "parse_failed" for step in result.steps)
    assert [e["node"] for e in events if e["event"] == "forgeflow.transition"] == [
        "reason", "act", "observe", "reason", "reason", "finish"]


def test_native_reference_parity_on_scripted_trajectory(tmp_path, monkeypatch):
    pytest.importorskip("langgraph")
    from gigaforge.agents.langgraph_react import run_react_graph_async, run_react_native_async
    monkeypatch.setenv("GIGAFORGE_ADAPTIVE_REACT", "off")
    monkeypatch.delenv("GIGAFORGE_NATIVE_JOURNAL", raising=False)
    monkeypatch.setenv("GIGAFORGE_NATIVE_CHECKPOINTS", "off")
    outputs = []
    for driver in (run_react_graph_async, run_react_native_async):
        runner, state, ctx, grep = _scenario(tmp_path)
        result = asyncio.run(driver(runner, "x", state, ctx=ctx))
        steps = [{**s, "llm_usage": {k: v for k, v in s.get("llm_usage", {}).items() if k != "latency_ms"}}
                 for s in result.steps]
        outputs.append((result.finished, result.finish_reason, result.llm_calls, steps, result.trajectory, grep.calls))
    assert outputs[0] == outputs[1]
