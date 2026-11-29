"""Fresh mixed deliverables can be planned without spending an LLM turn."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from gigaforge.core.pipeline import PipelineError, TaskPipeline
from gigaforge.core.state import TaskState


GOAL = "Create a browser app using exactly index.html and app.js. Implement and verify both files."


def _pipeline(root: Path) -> TaskPipeline:
    pipeline = TaskPipeline.__new__(TaskPipeline)
    pipeline.config = SimpleNamespace(repo_root=str(root))
    pipeline._event = lambda *_args, **_kwargs: None
    return pipeline


def test_fresh_mixed_creation_gets_a_deterministic_plan(tmp_path: Path) -> None:
    pipeline = _pipeline(tmp_path)
    state = TaskState(run_id="mixed-create", goal=GOAL)
    ctx = SimpleNamespace(run_id=state.run_id, state=state, extras={})

    result = pipeline._node_plan(ctx, {})

    assert result["plan_meta"]["strategy"] == "mixed_generation"
    assert result["plan_meta"]["files"] == ["index.html", "app.js"]
    assert "index.html" in result["plan"][0]
    assert "app.js" in result["plan"][0]


def test_fresh_mixed_files_can_be_delegated_with_exclusive_ownership(
    tmp_path: Path,
) -> None:
    pipeline = _pipeline(tmp_path)

    assert pipeline._independent_subagent_files(GOAL) == ["index.html", "app.js"]


def test_mixed_generation_is_not_split_when_a_target_already_exists(
    tmp_path: Path,
) -> None:
    (tmp_path / "app.js").write_text("// existing user file\n", encoding="utf-8")
    pipeline = _pipeline(tmp_path)

    assert pipeline._independent_subagent_files(GOAL) == []


def test_mixed_generation_contract_rejects_missing_and_empty_outputs(tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text("", encoding="utf-8")
    (tmp_path / "app.js").write_text("export function run() { return true; }\n", encoding="utf-8")
    pipeline = _pipeline(tmp_path)
    state = TaskState(run_id="mixed-contract", goal=GOAL)
    ctx = SimpleNamespace(
        state=state,
        extras={
            "task_kind": {
                "kind": "mixed",
                "artifact_paths": ["index.html"],
                "code_paths": ["app.js"],
                "edit_paths": [],
            }
        },
    )

    unmet = pipeline._check_mixed_generation_contract(ctx, ["app.js"])

    assert any("index.html" in item and "diff" in item for item in unmet)
    assert any("index.html" in item and "empty" in item for item in unmet)


def test_mixed_generation_contract_accepts_all_nonempty_outputs(tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text("<!doctype html><main>App</main>\n", encoding="utf-8")
    (tmp_path / "app.js").write_text("export function run() { return true; }\n", encoding="utf-8")
    pipeline = _pipeline(tmp_path)
    state = TaskState(run_id="mixed-complete", goal=GOAL)
    ctx = SimpleNamespace(
        state=state,
        extras={
            "task_kind": {
                "kind": "mixed",
                "artifact_paths": ["index.html"],
                "code_paths": ["app.js"],
                "edit_paths": [],
            }
        },
    )

    assert pipeline._check_mixed_generation_contract(ctx, ["index.html", "app.js"]) == []


def test_focused_creation_rejects_an_empty_file(tmp_path: Path) -> None:
    pipeline = _pipeline(tmp_path)
    pipeline.firewall = SimpleNamespace(config=None)
    pipeline._ask = lambda *_args, **_kwargs: (
        "```diff\n--- /dev/null\n+++ b/index.html\n@@ -0,0 +0,0 @@\n```"
    )
    state = TaskState(run_id="empty-create", goal="Create index.html")
    ctx = SimpleNamespace(state=state, extras={})

    try:
        pipeline._ensure_creations(ctx, "", "")
    except PipelineError as exc:
        assert "empty file" in str(exc)
    else:
        raise AssertionError("empty generated files must be rejected")
