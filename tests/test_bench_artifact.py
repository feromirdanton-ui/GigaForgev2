"""The bench must measure the artifact path, not only the code path.

**The defect.**  The bench had four tasks and every one of them was a Python
bug fix.  So the bench could not see the sectional generation, the plan-derived
contract, the HTML repair or the render check at all: a regression that broke
page generation outright would have left the bench green.  A benchmark that
only covers the path you already trust is a regression test for the past, not a
measurement of the product.

It also was not wired to CI, so even those four tasks only ran when someone
remembered to run them.

These tests pin the fixture, the section-aware fake provider, and the CLI's
``--out`` contract that CI gates on.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from gigaforge.bench.harness import (
    TASKS,
    BenchFakeGigaClient,
    BenchRunner,
    TaskFixture,
    _section_kind_from_prompt,
)


class TestTheTaskSetCoversArtifacts:
    def test_there_is_an_html_task(self) -> None:
        page_tasks = [t for t in TASKS if t.section_responses]
        assert page_tasks, "the bench has no page task: the artifact path is unmeasured"

    def test_the_page_task_has_structural_acceptance(self) -> None:
        page = next(t for t in TASKS if t.section_responses)
        assert page.artifact_must_contain, "a page task needs structural facts"
        assert page.artifact_min_bytes > 0

    def test_the_page_task_has_no_test_command(self) -> None:
        """A page has no pytest run; its acceptance is the artifact check."""
        page = next(t for t in TASKS if t.section_responses)
        assert page.test_command == []

    def test_every_code_task_still_has_a_test_command(self) -> None:
        """A patch task is verified by running the suite; a text task is not.

        The original form asserted this for every fixture that was not a page,
        which quietly assumed every fixture is a patch.  The analysis and
        document fixtures are text products: their acceptance is a set of facts
        about the prose, and demanding a ``test_command`` of them would have
        forced a fake one.
        """
        for task in TASKS:
            if task.section_responses or task.text_responses:
                continue
            assert task.test_command, f"{task.name} has no way to be verified"


class TestSectionAwareFakeProvider:
    def test_the_kind_is_read_from_the_prompt(self) -> None:
        prompt = "Write ONE section of a single-file landing page: the Hero section (kind: hero)."
        assert _section_kind_from_prompt(prompt) == "hero"

    def test_an_unknown_prompt_falls_back_to_a_catalogue_word(self) -> None:
        assert _section_kind_from_prompt("write the footer please") == "footer"

    def test_an_unrecognisable_prompt_returns_empty(self) -> None:
        assert _section_kind_from_prompt("do something") == ""

    def test_answers_are_chosen_by_kind_not_position(self) -> None:
        """Concurrent sections must not get each other's answers.

        The sections run in a ThreadPoolExecutor, so a positional list would
        hand the hero's answer to the footer depending on which thread won.
        """
        import asyncio

        fixture = TaskFixture(
            name="t",
            repo_files={},
            task="t",
            target_function="",
            target_file="",
            plan_response="{}",
            code_responses=[],
            review_responses=[],
            test_command=[],
            expected_diff_substring="",
            section_responses={"hero": "HERO", "footer": "FOOTER"},
        )
        provider = BenchFakeGigaClient(fixture)

        async def ask(kind: str) -> str:
            result = await provider.chat(
                [{"role": "user", "content": f"... (kind: {kind})"}], phase="code"
            )
            return result.content

        hero = asyncio.run(ask("hero"))
        footer = asyncio.run(ask("footer"))
        # Ask for the hero again: a positional list would now be empty.
        hero_again = asyncio.run(ask("hero"))
        assert hero == "HERO"
        assert footer == "FOOTER"
        assert hero_again == "HERO"


class TestTheBenchRuns:
    def test_default_runners_get_isolated_scratch_roots(self) -> None:
        runners = [BenchRunner(), BenchRunner()]
        roots = [runner._work_root for runner in runners]
        try:
            assert roots[0] != roots[1]
        finally:
            for root in set(roots):
                root.rmdir()

    def test_all_tasks_pass(self, tmp_path: Path) -> None:
        """The bench is the product's own measurement: it must be green."""
        results = BenchRunner(work_root=tmp_path).run_all()
        failed = [(r.name, r.error) for r in results if not r.success]
        assert not failed, f"bench failures: {failed}"
        assert len(results) == len(TASKS)

    def test_the_page_task_writes_a_real_page(self, tmp_path: Path) -> None:
        results = BenchRunner(work_root=tmp_path).run_all()
        page = next(r for r in results if r.name == "page-cyberpunk-landing")
        assert page.success
        written = tmp_path / "page-cyberpunk-landing" / "repo" / "index.html"
        assert written.is_file()
        body = written.read_text(encoding="utf-8")
        assert body.count("<footer") == 1
        assert body.count("<h1") == 1
        assert body.count("<style") == 1

    def test_clean_copy_test_failure_blocks_bench_success(
        self, monkeypatch, tmp_path: Path
    ) -> None:
        from types import SimpleNamespace

        diff = """--- a/math_utils.py
+++ b/math_utils.py
@@ -1,2 +1,2 @@
 def add(a, b):
-    return a - b
+    return a + b
"""
        fixture = TaskFixture(
            name="test-gate-failure",
            repo_files={"math_utils.py": "def add(a, b):\n    return a - b\n"},
            task="Fix add",
            target_function="add",
            target_file="math_utils.py",
            plan_response="{}",
            code_responses=[],
            review_responses=[],
            test_command=[sys.executable, "-c", "raise SystemExit(1)"],
            expected_diff_substring="return a + b",
        )

        class _AcceptedPipeline:
            def __init__(self, **kwargs):
                pass

            def run(self, *args, **kwargs):
                return SimpleNamespace(
                    accepted=True,
                    final_diff=diff,
                    changed_files=["math_utils.py"],
                    cache_hit=False,
                    error="",
                )

            def close(self):
                pass

        monkeypatch.setattr(
            "gigaforge.core.pipeline.TaskPipeline", _AcceptedPipeline
        )
        result = BenchRunner(work_root=tmp_path, tasks=[fixture]).run_all()[0]

        assert result.tests_passed_after_apply is False
        assert result.success is False
        assert "exited with code 1" in result.error


class TestTheCliContractCiGatesOn:
    def test_out_writes_json_and_exits_zero(self, tmp_path: Path) -> None:
        out = tmp_path / "bench.json"
        proc = subprocess.run(
            [sys.executable, "-m", "gigaforge.cli", "bench", "--out", str(out)],
            capture_output=True, text=True, timeout=600,
        )
        assert proc.returncode == 0, proc.stdout + proc.stderr
        rows = json.loads(out.read_text(encoding="utf-8"))
        assert isinstance(rows, list) and len(rows) == len(TASKS)
        assert all(row["success"] for row in rows)


def test_fixture_commands_do_not_inherit_secret_environment(tmp_path, monkeypatch):
    from gigaforge.bench.harness import _fixture_env

    for key in ("GIGAFORGE_AUTH_KEY", "OPENAI_API_KEY", "GITHUB_TOKEN", "PIP_INDEX_URL"):
        monkeypatch.setenv(key, "synthetic-credential")
    home = tmp_path / "home"
    result = subprocess.run(
        [sys.executable, "-c", "import json, os; print(json.dumps(dict(os.environ)))"],
        env=_fixture_env(home), capture_output=True, text=True, timeout=10, check=True,
    )
    child = json.loads(result.stdout)
    assert child["HOME"] == str(home)
    assert "synthetic-credential" not in result.stdout
    assert child["GIT_TERMINAL_PROMPT"] == "0"


@pytest.mark.parametrize(("name", "path"), [
    ("../escape", "ok.py"),
    ("fixture", "../outside.py"),
    ("fixture", "C:\\\\outside.py"),
    ("fixture", ".git/config"),
    ("fixture", "src/aux.txt"),
])
def test_invalid_fixture_paths_rejected_before_io(tmp_path, name, path):
    from dataclasses import replace

    root = tmp_path / "bench"
    root.mkdir()
    fixture = replace(TASKS[0], name=name, repo_files={path: "do not write"})
    result = BenchRunner(work_root=root, tasks=[fixture]).run_all()[0]
    assert not result.success and "invalid benchmark fixture" in result.error
    assert not list(root.iterdir())


def test_final_diff_is_verified_against_pre_run_snapshot(tmp_path, monkeypatch):
    from dataclasses import replace
    from types import SimpleNamespace

    path = "value.py"
    source = "value = 1\n"
    changed = "value = 2\n"
    diff = "--- a/value.py\n+++ b/value.py\n@@ -1 +1 @@\n-value = 1\n+value = 2\n"
    fixture = replace(
        TASKS[0], name="dirty-index", repo_files={path: source}, target_file=path,
        expected_diff_substring="+value = 2", test_command=[
            sys.executable, "-c", "from value import value; assert value == 2",
        ],
    )

    class AcceptedPipeline:
        def __init__(self, *, config, **kwargs):
            self.repo = Path(config.repo_root)

        def run(self, *args, **kwargs):
            (self.repo / path).write_text(changed, encoding="utf-8")
            subprocess.run(["git", "add", path], cwd=self.repo, check=True)
            return SimpleNamespace(
                accepted=True, final_diff=diff, changed_files=[path], cache_hit=False, error="",
            )

        def close(self):
            pass

    monkeypatch.setattr("gigaforge.core.pipeline.TaskPipeline", AcceptedPipeline)
    result = BenchRunner(work_root=tmp_path, tasks=[fixture]).run_all()[0]
    assert result.tests_passed_after_apply, result.error


def test_synthetic_bench_never_constructs_web_search(tmp_path, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("the synthetic benchmark must not create a web search tool")

    monkeypatch.setattr("gigaforge.agents.web_search_tool.WebSearchTool", forbidden)
    doc = next(t for t in TASKS if t.name.startswith("doc"))
    result = BenchRunner(work_root=tmp_path, tasks=[doc]).run_all()[0]
    assert result.success, result.error
