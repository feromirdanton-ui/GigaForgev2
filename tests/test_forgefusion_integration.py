"""Actual native driver and workflow seams, scripted model only.

Run without global LangGraph preflight: pytest --noconftest this file.
"""
import asyncio
import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest


def frames(messages):
    return [json.loads(m["content"].splitlines()[1]) for m in messages
            if m.get("content", "").startswith("[GF_RUNTIME_FRAME v1;")]


def scripted(action, args=""):
    return json.dumps({"thought": "scripted", "action": action, "action_input": args})


@pytest.mark.parametrize("mode", ["off", "shadow", "active"])
def test_native_live_frame_and_actual_tool_feedback(tmp_path, monkeypatch, mode):
    from gigaforge.agents.langgraph_react import run_react_native_async
    from test_merge_agent_layer import FakeTool, _react_ctx, _react_runner, _task_state
    monkeypatch.setenv("GIGAFORGE_COGNITIVE_BODY", mode)
    monkeypatch.setenv("GIGAFORGE_ADAPTIVE_REACT", "off")
    monkeypatch.delenv("GIGAFORGE_NATIVE_JOURNAL", raising=False)
    monkeypatch.setenv("GIGAFORGE_NATIVE_CHECKPOINTS", "off")
    write = FakeTool("write_file", "unexpected write")
    grep = FakeTool("grep", "ERROR: failure")
    runner = _react_runner([scripted("write_file", "a.py"), scripted("grep", "x"), scripted("finish", "[]")], [write, grep])
    ctx = _react_ctx(tmp_path)
    ctx.allow_file_writes = False
    ctx.actor_role = "subagent"
    original = runner.client.chat
    seen = []
    async def record(model, messages, **kwargs):
        seen.append(list(messages))
        return await original(model, messages, **kwargs)
    runner.client.chat = record
    events = []
    result = asyncio.run(run_react_native_async(runner, "find x", _task_state(), ctx=ctx, emit=events.append))
    assert result.finished and result.llm_calls == 3 and write.calls == 0 and grep.calls == 1
    assert result.steps[0]["blocked"] and result.steps[0]["ok"] is False
    assert result.steps[1]["ok"] is False
    assert not frames(result.trajectory)
    assert len([e for e in events if e["event"] == "react.body_frame"]) == (0 if mode == "off" else 3)
    if mode != "active":
        assert all(not frames(m) for m in seen)
    else:
        assert [len(frames(m)) for m in seen] == [1, 1, 1]
        a, b, c = [frames(m)[0] for m in seen]
        assert a["actor"] == "subagent" and a["backend"] == "native" and a["requested_model"] == "GigaChat"
        assert [x["steps_left_including_this"] for x in (a,b,c)] == [4,3,2]
        assert b["recent"][-1]["status"] == "blocked"
        assert c["recent"][-1]["status"] == "failed"
        assert all("write_file" not in x["parallel_members"] for x in (a,b,c))
        for m, claim in zip(seen, runner.budgets.reservations):
            assert claim[0] == (sum(len(i.get("content") or "") for i in m)+2)//3


def test_native_dispatch_real_pipeline_and_checkpoint(tmp_path, monkeypatch):
    from gigaforge.core.strategies import ReActPlan
    from gigaforge.native_runtime import inspect_journal
    from test_merge_react_integration import _pipeline
    monkeypatch.setenv("GIGAFORGE_REACT_ENGINE", "native")
    monkeypatch.setenv("GIGAFORGE_COGNITIVE_BODY", "active")
    monkeypatch.setenv("GIGAFORGE_NATIVE_JOURNAL", str(tmp_path / "journal.sqlite"))
    monkeypatch.setenv("GIGAFORGE_NATIVE_CHECKPOINTS", "on")
    pipeline, provider = _pipeline(tmp_path)
    strategy = ReActPlan(runner_factory=pipeline._build_react_runner, max_steps=3)
    strategy.bind_run("body-product")
    outcome = strategy.plan("add email validation", "", ask=lambda *a, **k: "fallback", parse=lambda x: [x])
    assert outcome.steps == ["edit_function: validate_email", "run_tests"]
    assert frames(provider.calls[0]["messages"])[0]["backend"] == "native"
    assert inspect_journal(tmp_path / "journal.sqlite")["episodes"][-1]["state"] == "completed"
    pipeline.close()


def test_workflow_actual_ask_rebuilds_frame_for_continuation(monkeypatch):
    from test_truncated_patch_completion import _pipeline, _context
    monkeypatch.setenv("GIGAFORGE_COGNITIVE_BODY", "active")
    first = "diff --git a/x.py b/x.py\n--- a/x.py\n+++ b/x.py\n@@ -1 +1 @@\n-old"
    pipeline = _pipeline([SimpleNamespace(content=first, finish_reason="length"),
                          SimpleNamespace(content="+new\n", finish_reason="stop")])
    pipeline._cognitive_actor_role = "subagent"
    ctx = _context()
    ctx.node = "act"
    result = pipeline._ask("code", "change it", ctx)
    assert result == first + "+new\n"
    assert len(pipeline.router.calls) == 2
    for _, msgs, kwargs in pipeline.router.calls:
        f, = frames(msgs)
        assert f["actor"] == "subagent" and f["interface"] == "phase_response" and f["node"] == "act"
        assert kwargs["max_tokens"] <= 800
    assert not frames(ctx.state.messages())


def test_failed_pytest_exit_is_error_even_with_no_output(tmp_path):
    from gigaforge.agents.react_tools import RunTestsTool, ReActContext
    class Sandbox:
        async def run_tests(self, args):
            return SimpleNamespace(ok=False, returncode=1, timed_out=False, raw_output="")
    ctx = ReActContext(tmp_path, tmp_path, None, Sandbox())
    assert asyncio.run(RunTestsTool().run("", ctx=ctx)).startswith("ERROR: run_tests exit=1")


def test_native_a2a_locks_and_spawn_order(tmp_path, monkeypatch):
    from gigaforge.agents.engine import run_subagents
    from gigaforge.agents.subagents import SubAgentRunner, SubAgentSpawn
    monkeypatch.setenv("GIGAFORGE_SUBAGENT_ENGINE", "native")
    runner = SubAgentRunner()
    runner.max_workers = 2
    active = set()
    peak = 0
    async def factory(payload, root, budget):
        nonlocal peak
        name = payload["resource"]
        assert name not in active
        active.add(name)
        peak = max(peak, len(active))
        await asyncio.sleep(.02)
        active.remove(name)
        return {"i": payload["i"]}
    spawns = [SubAgentSpawn(payload={"i": i, "resource": name}, budget_tokens=10,
               worktree=tmp_path, resource_files=[name, name]) for i,name in enumerate(("a","a","b","c"))]
    result = run_subagents(runner, spawns, factory)
    assert [r["i"] for r in result] == list(range(4))
    assert [r["spawn_index"] for r in result] == list(range(4))
    assert peak == 2


def test_native_git_worktrees_and_shared_facts(tmp_path, monkeypatch):
    from gigaforge.agents.engine import run_subagents
    from gigaforge.core.agents import SubAgentRunner
    from gigaforge.core.config import CoreConfig
    from gigaforge.core.contracts import SubAgentSpec, RunContext
    monkeypatch.setenv("GIGAFORGE_SUBAGENT_ENGINE", "native")
    root = tmp_path / "repo"
    root.mkdir()
    def git(*args):
        return subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, text=True).stdout
    git("init", "-q")
    (root / "a.txt").write_text("base")
    git("add", ".")
    git("-c", "user.name=test", "-c", "user.email=test@example.invalid", "commit", "-qm", "base")
    seen = []
    def body(spec, ctx):
        assert "private_parent" not in ctx.extras
        assert spec.shared_context == {"palette": "blue"}
        workspace = Path(ctx.extras["worktree"])
        assert workspace != root and (workspace / "a.txt").read_text() == "base"
        (workspace / "a.txt").write_text(spec.name)
        seen.append(workspace)
        return {"ok": True, "diff": spec.name}
    runner = SubAgentRunner(body, config=CoreConfig(repo_root=str(root)), max_workers=2)
    specs = [SubAgentSpec(name=n, goal="change", shared_context={"palette": "blue"}) for n in ("one","two")]
    parent = RunContext(run_id="parent", extras={"private_parent":"secret"})
    result = run_subagents(runner, specs, lambda *a: None, parent_ctx=parent)
    assert [r.diff for r in result] == ["one","two"] and all(r.ok for r in result)
    assert len(set(seen)) == 2 and not any(p.exists() for p in seen)
    assert (root / "a.txt").read_text() == "base"
    with pytest.raises(ValueError, match="duplicate"):
        run_subagents(runner, [specs[0], specs[0]], lambda *a: None, parent_ctx=parent)


def test_native_rejects_reference_checkpointer_before_execution(tmp_path):
    from gigaforge.agents.engine import run_subagents
    from gigaforge.agents.subagents import SubAgentRunner
    with pytest.raises(ValueError, match="checkpointer"):
        run_subagents(SubAgentRunner(), [], lambda *a: None, engine="native", checkpointer=object())
