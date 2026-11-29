from __future__ import annotations

from types import SimpleNamespace

from gigaforge.core.contracts import RunContext
from gigaforge.core.pipeline import TaskPipeline
from gigaforge.core.state import TaskState


class _Router:
    config = SimpleNamespace(
        budget_for=lambda _phase: SimpleNamespace(max_output_tokens=800)
    )

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def complete(self, phase, messages, **kwargs):
        self.calls.append((phase, messages, kwargs))
        return self.responses.pop(0)


def _pipeline(responses):
    pipeline = TaskPipeline.__new__(TaskPipeline)
    pipeline.router = _Router(responses)
    pipeline._with_phase_skills = lambda _ctx, _phase, prompt: prompt
    pipeline._event = lambda *_args, **_kwargs: None
    pipeline._degraded = lambda *_args, **_kwargs: None
    return pipeline


def _context():
    state = TaskState(run_id="test", goal="change a function")
    return RunContext(
        run_id="test", state=state, extras={"budget_tokens": 8_000}
    )


def test_code_phase_continues_only_provider_truncated_diff() -> None:
    first = (
        "diff --git a/example.py b/example.py\n"
        "--- a/example.py\n+++ b/example.py\n@@ -1 +1 @@\n-old"
    )
    tail = "+new\n"
    pipeline = _pipeline([
        SimpleNamespace(content=first, finish_reason="length"),
        SimpleNamespace(content=tail, finish_reason="stop"),
    ])

    result = pipeline._ask("code", "implement the change", _context())

    assert result == first + tail
    assert len(pipeline.router.calls) == 2
    continuation_messages = pipeline.router.calls[1][1]
    assert continuation_messages[-2] == {"role": "assistant", "content": first}
    assert "Continue from its exact end" in continuation_messages[-1]["content"]


def test_truncated_answer_is_not_continued_outside_code_and_fix_phases() -> None:
    pipeline = _pipeline([
        SimpleNamespace(content="A concise answer", finish_reason="length")
    ])

    result = pipeline._ask("summarize", "summarize", _context())

    assert result == "A concise answer"
    assert len(pipeline.router.calls) == 1


def test_route_records_provider_completion_status() -> None:
    pipeline = _pipeline([
        SimpleNamespace(content="--- a/x.py\n", finish_reason="length"),
        SimpleNamespace(content="+++ b/x.py\n", finish_reason="stop"),
    ])
    ctx = _context()

    pipeline._ask("code", "implement the change", ctx)

    assert ctx.state.routing[0]["finish_reason"] == "length"
    assert ctx.state.routing[0]["truncated"] is True
    assert ctx.state.routing[0]["response_chars"] == len("--- a/x.py\n")
