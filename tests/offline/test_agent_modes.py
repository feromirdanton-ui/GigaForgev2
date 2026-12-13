"""Mode boundaries at the public CLI, Runtime factory and both submission paths."""

import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from typer.testing import CliRunner

from gigaforge import runtime
from gigaforge.cli import app
from gigaforge.ui.chat import DirectChatBackend, LangGraphBackend, PipelineBackend, ScriptedBackend
from gigaforge.ui.loop import run_queue
from gigaforge.ui.store import UiStore


@pytest.fixture
def rt(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GIGAFORGE_RUNTIME_PROFILE", "native")
    monkeypatch.delenv("GIGAFORGE_GOAL_ENGINE", raising=False)
    client = SimpleNamespace(complete=Mock(return_value=SimpleNamespace(content="answer")))
    return runtime.Runtime(
        pipeline=SimpleNamespace(client=client, run=Mock(return_value={"accepted": False})),
        client=client,
        core_config=SimpleNamespace(default_model="test", strong_model="test"),
        store=UiStore(trace_path=tmp_path / "trace.jsonl"),
        settings=None,
        l0_store=None,
        firewall=None,
        indexer=None,
    )


def _cli(*args):
    return CliRunner().invoke(app, ["chat", "--json", *args])


def _events(result):
    return [json.loads(line) for line in result.stdout.splitlines() if line.strip()]


def test_cli_offline_never_constructs_runtime_or_claims_success(rt, monkeypatch):
    build = Mock(return_value=rt)
    monkeypatch.setattr(runtime, "build_runtime", build)
    result = _cli("--offline", "-m", "Update the layout")
    assert result.exit_code == 0, result.output
    build.assert_not_called()
    rt.client.complete.assert_not_called()
    rt.pipeline.run.assert_not_called()
    events = _events(result)
    assert events and all(event["data"]["simulated"] for event in events)
    assert not any(event["data"].get("status") == "succeeded" for event in events)
    assert "demo" in result.output.lower()


def test_cli_mode_help_and_run_are_local_not_model_prompts(rt, monkeypatch):
    build = Mock(return_value=rt)
    monkeypatch.setattr(runtime, "build_runtime", build)
    mode = _cli("-m", "/mode")
    assert mode.exit_code == 0
    assert _events(mode)[0]["data"]["mode"] == "chat"
    help_text = _events(_cli("-m", "/help"))[0]["text"]
    assert "/mode" in help_text and "/run" not in help_text
    refused = _cli("-m", "/run Update the layout")
    assert refused.exit_code != 0
    assert _events(refused)[0]["kind"] == "error"
    build.assert_not_called()
    rt.client.complete.assert_not_called()
    rt.pipeline.run.assert_not_called()


def test_cli_ordinary_question_only_reaches_chat_and_not_local_command_outputs(rt, monkeypatch):
    build = Mock(return_value=rt)
    monkeypatch.setattr(runtime, "build_runtime", build)
    local = _cli("--session-id", "shared", "-m", "/trace private-query")
    assert local.exit_code == 0 and "private-query" in local.output
    build.assert_not_called()
    answer = _cli("--session-id", "shared", "-m", "Describe the layout")
    assert answer.exit_code == 0 and _events(answer)[-1]["text"] == "answer"
    build.assert_called_once()
    rt.pipeline.run.assert_not_called()
    rt.client.complete.assert_called_once()
    messages = rt.client.complete.call_args.args[0]
    assert [m["content"] for m in messages if m["role"] != "system"] == ["Describe the layout"]


@pytest.mark.parametrize("args", [(), ("--max-goals", "0"), ("--once",), ("--queue", "goals.txt")])
def test_cli_invalid_usage_fails_before_runtime_setup(rt, monkeypatch, args):
    build = Mock(return_value=rt)
    monkeypatch.setattr(runtime, "build_runtime", build)
    assert _cli(*args).exit_code != 0
    build.assert_not_called()


def test_cli_runtime_failure_cannot_promote_a_question_to_a_task(rt, monkeypatch):
    monkeypatch.setattr(runtime, "build_runtime", Mock(side_effect=RuntimeError("private detail")))
    pipeline = Mock(return_value=iter(()))
    monkeypatch.setattr(PipelineBackend, "stream", pipeline)
    result = _cli("-m", "What does this project do?")
    pipeline.assert_not_called()
    assert result.exit_code != 0
    assert _events(result)[0]["kind"] == "error"
    assert "private detail" not in result.output


@pytest.mark.parametrize("offline", [False, True])
def test_chat_is_not_a_coding_queue_even_when_the_model_would_answer(rt, tmp_path, monkeypatch, offline):
    build = Mock(return_value=rt)
    monkeypatch.setattr(runtime, "build_runtime", build)
    result = _cli("--loop", "--once", "--queue", "goals.txt", *(["--offline"] if offline else []))
    assert result.exit_code != 0
    assert "queue" in result.output.lower()
    assert not list(tmp_path.glob("goals.txt*"))
    build.assert_not_called()


def test_queue_requires_a_task_engine_and_retains_accepted_task_state(rt, tmp_path):
    path = tmp_path / "goals.txt"
    path.write_text("Update the footer\n", encoding="utf-8")
    journal = tmp_path / "goals.txt.state.json"
    messages = []
    for engine in (rt.chat_engine(search=False), rt.chat_engine(offline=True)):
        assert run_queue(engine, queue_path=path, once=True, emit=messages.append) == 3
        assert not journal.exists()
    rt.client.complete.assert_not_called()
    rt.pipeline.run.assert_not_called()

    rt.pipeline.run.return_value = {"accepted": True, "run_id": "fixture"}
    agent = rt.chat_engine(mode="agent")
    assert run_queue(agent, queue_path=path, once=True, emit=messages.append) == 0
    record, = json.loads(journal.read_text(encoding="utf-8")).values()
    assert record["status"] == "done" and record["run_id"] == "fixture"
    assert run_queue(agent, queue_path=path, once=True, emit=messages.append) == 0
    rt.pipeline.run.assert_called_once()


@pytest.mark.parametrize(
    "requested,mode,backend",
    [
        ("chat", "chat", DirectChatBackend),
        (" agent ", "agent", PipelineBackend),
        ("task", "agent", PipelineBackend),
        ("RUN", "agent", PipelineBackend),
        ("goal", "goal", LangGraphBackend),
    ],
)
def test_mode_reports_the_actual_backend_without_starting_it(rt, requested, mode, backend):
    engine = rt.chat_engine(mode=requested)
    assert isinstance(engine.backend, backend)
    event, = engine.handle("/mode")
    assert event.kind == "say"
    assert event.data["mode"] == mode
    assert event.data["backend"] == engine.backend.name
    assert ("/run" in engine.handle("/help")[0].text) == (mode != "chat")
    rt.client.complete.assert_not_called()
    rt.pipeline.run.assert_not_called()


@pytest.mark.parametrize(
    "kwargs",
    [
        {"mode": "agnt"},
        {"mode": "chat", "goal_mode": True},
        {"mode": "agent", "goal_mode": True},
        {"mode": "goal", "goal_mode": False},
    ],
)
def test_invalid_or_contradictory_modes_do_not_silently_change_backends(rt, kwargs):
    with pytest.raises(ValueError, match="mode"):
        rt.chat_engine(**kwargs)


@pytest.mark.parametrize("mode", ["agent", "goal"])
def test_missing_provider_is_not_an_implicit_demo(rt, mode):
    rt.client = None
    with pytest.raises(RuntimeError, match="provider"):
        rt.chat_engine(mode=mode)
    demo = rt.chat_engine(mode=mode, offline=True)
    assert isinstance(demo.backend, ScriptedBackend)
    assert demo.handle("/mode")[0].data["mode"] == "demo"


def test_demo_prompts_and_output_stay_out_of_later_live_modes(rt):
    demo = rt.chat_engine(mode="chat", offline=True, session_id="shared")
    demo.handle("private preview")
    demo.handle("/trace local-only-search")
    assert all(event.data.get("simulated") for event in demo.session.events)
    rt.client.complete.assert_not_called()
    chat = rt.chat_engine(mode="chat", search=False, session_id="shared")
    chat.handle("/mode")
    chat.handle("real question")
    messages = rt.client.complete.call_args.args[0]
    assert [m["content"] for m in messages if m["role"] != "system"] == ["real question"]
    agent = rt.chat_engine(mode="agent", session_id="shared")
    agent.handle("real task")
    context = rt.pipeline.run.call_args.kwargs["conversation_context"]
    assert "real question" in context and "answer" in context
    assert "private preview" not in context and "demo" not in context.lower()
    assert "local-only-search" not in context


@pytest.mark.parametrize("mode", ["agent", "goal"])
@pytest.mark.parametrize("submission", ["blocking", "stream", "slash"])
def test_approval_is_not_disabled_by_empty_run_options(rt, mode, submission):
    goal_runner = Mock(return_value={"status": "needs_attention"})
    engine = rt.chat_engine(mode=mode, run_kwargs={"approve": None}, goal_runner_factory=goal_runner)
    gate = Mock(return_value=False)
    engine.backend.approve = gate
    if submission == "blocking":
        engine.backend.run_blocking("Update the footer")
    elif submission == "slash":
        engine.handle("/run Update the footer")
    else:
        engine.handle("Update the footer")
    run = rt.pipeline.run if mode == "agent" else goal_runner
    run.assert_called_once()
    assert run.call_args.args[0] == "Update the footer"
    assert run.call_args.kwargs["approve"] is gate
    if mode == "goal":
        assert run.call_args.kwargs["engine"] == "native"
        rt.pipeline.run.assert_not_called()
    else:
        goal_runner.assert_not_called()


@pytest.mark.parametrize("mode", ["agent", "goal"])
def test_conflicting_approval_policies_fail_before_submission(rt, mode):
    goal_runner = Mock()
    engine = rt.chat_engine(
        mode=mode,
        run_kwargs={"approve": lambda *_: True},
        goal_runner_factory=goal_runner,
    )
    engine.backend.approve = lambda *_: False
    events = engine.handle("Update the footer")
    assert len(events) == 1 and events[0].kind == "error" and "approval" in events[0].text
    with pytest.raises(ValueError, match="approval"):
        engine.backend.run_blocking("Update the footer")
    rt.pipeline.run.assert_not_called()
    goal_runner.assert_not_called()
