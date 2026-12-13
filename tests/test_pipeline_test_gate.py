from __future__ import annotations

from types import SimpleNamespace

import pytest

from gigaforge.core.contracts import ValidateResult
from gigaforge.core.pipeline import TaskPipeline


def test_cached_fixloop_validation_still_runs_project_test_gate() -> None:
    cached = ValidateResult(
        accepted=True,
        applied=True,
        changed_files=["src/score.py"],
    )
    pipeline = SimpleNamespace(
        fixloop=SimpleNamespace(
            validator=object(),
            validate_once=lambda *args, **kwargs: None,
        ),
        test_runner=lambda: SimpleNamespace(
            passed=False,
            summary="IndentationError in src/score.py",
        ),
    )
    ctx = SimpleNamespace(
        extras={
            "fix_result": SimpleNamespace(
                iterations=[SimpleNamespace(validate=cached)]
            ),
            "dry_run": False,
            "test_gate": True,
        },
        state=SimpleNamespace(goal="Fix src/score.py"),
    )

    outcome = TaskPipeline._node_validate(
        pipeline,
        ctx,
        {"proposal": SimpleNamespace(diff="diff --git a/src/score.py")},
    )

    validation = outcome["validation"]
    assert validation.accepted is False
    assert validation.applied is True
    assert validation.changed_files == ["src/score.py"]
    assert "test suite failed" in validation.reason
    assert "IndentationError" in validation.reason


def test_accepted_validation_returns_the_applied_fixloop_diff(monkeypatch, tmp_path) -> None:
    from gigaforge.core.config import CoreConfig

    applied_diff = "normalized diff that was actually applied"
    pipeline = TaskPipeline(
        config=CoreConfig(
            db_path=str(tmp_path / "core.sqlite3"),
            trace_path=str(tmp_path / "traces" / "core.jsonl"),
            repo_root=str(tmp_path),
        )
    )
    monkeypatch.setattr(pipeline, "_repair_goal_contract", lambda *args: None)
    ctx = SimpleNamespace(
        extras={
            "self_debug": False,
            "fix_result": SimpleNamespace(accepted=True, diff=applied_diff),
        },
        state=SimpleNamespace(goal="Fix score"),
        run_id="accepted-fixloop",
    )
    try:
        outcome = pipeline._node_fix(
            ctx,
            {
                "validation": ValidateResult(
                    accepted=True, applied=True, changed_files=["src/score.py"]
                ),
                "proposal": SimpleNamespace(diff="raw proposal diff"),
            },
        )
    finally:
        pipeline.close()

    assert outcome["fixed_diff"] == applied_diff


def test_test_gate_execution_error_rejects_the_change() -> None:
    cached = ValidateResult(
        accepted=True,
        applied=True,
        changed_files=["src/score.py"],
    )

    def fail_to_run():
        raise OSError("pytest executable unavailable")

    pipeline = SimpleNamespace(
        fixloop=SimpleNamespace(
            validator=object(),
            validate_once=lambda *args, **kwargs: None,
        ),
        test_runner=fail_to_run,
        _event=lambda *args, **kwargs: None,
    )
    ctx = SimpleNamespace(
        extras={
            "fix_result": SimpleNamespace(
                iterations=[SimpleNamespace(validate=cached)]
            ),
            "dry_run": False,
            "test_gate": True,
        },
        state=SimpleNamespace(goal="Fix src/score.py"),
        run_id="test-gate-error",
    )

    outcome = TaskPipeline._node_validate(
        pipeline,
        ctx,
        {"proposal": SimpleNamespace(diff="diff --git a/src/score.py")},
    )

    validation = outcome["validation"]
    assert validation.accepted is False
    assert validation.applied is True
    assert "could not run" in validation.reason
    assert "pytest executable unavailable" in validation.reason


@pytest.mark.parametrize("tests_passed", [True, False])
def test_test_repair_is_verified_before_pipeline_accepts_it(
    monkeypatch, tmp_path, tests_passed
) -> None:
    from gigaforge.core.config import CoreConfig
    from gigaforge.core.fixloop import FixIteration, FixLoopResult

    repaired_diff = "diff --git a/src/score.py b/src/score.py"
    repaired = FixLoopResult(
        run_id="repair",
        task="Fix score",
        accepted=True,
        iterations=[
            FixIteration(
                index=1,
                kind="repair",
                diff=repaired_diff,
                accepted=True,
                validate=ValidateResult(
                    accepted=True,
                    applied=True,
                    changed_files=["src/score.py"],
                ),
            )
        ],
        diff=repaired_diff,
    )
    pipeline = TaskPipeline(
        config=CoreConfig(
            db_path=str(tmp_path / "core.sqlite3"),
            trace_path=str(tmp_path / "traces" / "core.jsonl"),
            repo_root=str(tmp_path),
        ),
        router=object(),
        test_runner=lambda: SimpleNamespace(
            passed=tests_passed, summary="2 passed" if tests_passed else "1 failed"
        ),
    )
    monkeypatch.setattr(pipeline.fixloop, "run", lambda *args, **kwargs: repaired)
    monkeypatch.setattr(pipeline, "_repair_goal_contract", lambda *args: None)
    initial_validation = ValidateResult(
        accepted=False,
        applied=True,
        changed_files=["src/score.py"],
        reason="the test suite failed after applying the change: 1 failed",
    )
    ctx = SimpleNamespace(
        extras={
            "self_debug": False,
            "fix_result": SimpleNamespace(to_dict=lambda: {}, iterations=[]),
        },
        state=SimpleNamespace(goal="Fix score"),
        run_id="repair",
    )
    try:
        outcome = pipeline._node_fix(
            ctx,
            {
                "validation": initial_validation,
                "proposal": SimpleNamespace(diff="original diff"),
            },
        )
    finally:
        pipeline.close()

    assert outcome["fixed_diff"] == repaired_diff
    assert outcome["fixed_validation"].accepted is tests_passed
    assert outcome["fix_report"]["test_repair_verification"]["passed"] is tests_passed
    if not tests_passed:
        assert "test suite failed after repair" in ctx.extras["test_repair_error"]


def test_self_debug_uses_exported_sandbox_allowlist(monkeypatch, tmp_path) -> None:
    from gigaforge.core.config import CoreConfig
    from gigaforge.sandbox import executor
    from gigaforge.sandbox.allowlist import ALLOWED

    (tmp_path / "changed.py").write_text("value = 1\n", encoding="utf-8")
    seen = {}

    class _Sandbox:
        def __init__(self, *, worktree, allowlist):
            seen["worktree"] = worktree
            seen["allowlist"] = allowlist

        async def run_lint(self, path):
            return SimpleNamespace(
                returncode=1, stdout="", stderr="", raw_output="F821 undefined name"
            )

        async def run_tests(self):
            return SimpleNamespace(
                returncode=1, stdout="", stderr="", raw_output="1 failed: assertion"
            )

    monkeypatch.setattr(executor, "SandboxExecutor", _Sandbox)
    pipeline = TaskPipeline(
        config=CoreConfig(
            db_path=str(tmp_path / "core.sqlite3"),
            trace_path=str(tmp_path / "traces" / "core.jsonl"),
            repo_root=str(tmp_path),
        )
    )
    ctx = SimpleNamespace(
        extras={},
        state=SimpleNamespace(note_degraded=lambda **kwargs: None),
        run_id="self-debug-test",
    )
    try:
        findings = pipeline._self_debug(
            ctx, SimpleNamespace(changed_files=["changed.py"])
        )
    finally:
        pipeline.close()

    assert seen["worktree"] == tmp_path
    assert seen["allowlist"] is ALLOWED
    assert findings["lint_errors"] == ["changed.py: F821 undefined name"]
    assert findings["tests_failed"] == "1 failed: assertion"
