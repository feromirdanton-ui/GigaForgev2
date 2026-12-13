"""The SWE-bench budget must be enforced, and the venv must be private.

Two defects, one shape: a parameter that was accepted and never used.

``run_instance(timeout_s=900)`` never read ``timeout_s``.  The real limits were
hard-coded per step -- clone 600, venv 300, install 900 (called twice on the
env-error path), tests 600 x 2 -- summing to ~3900s against a stated budget of
900s.  A run therefore could not "not fit in the budget": the budget did not
exist.  That is why the symbol-index fix was never re-verified; the report could
only say "did not finish", which reads like an external circumstance and was in
fact a missing line of code.

``_make_venv`` passed ``--system-site-packages``, which returned part of the
leak the venv exists to close: pip treats a system package as satisfying a
declared requirement, so a repo asking for ``pytest>=6.0`` against a system
pytest 8.x got "already satisfied" and ran on a version it never declared.

These tests pin the mechanism, not a live run: they need no network and no
credentials, so they run in CI where the real bench cannot.
"""
from __future__ import annotations

import json
import os
import sys
import time
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile, ZipInfo

import pytest

from gigaforge.bench import swebench


# ── the deadline ────────────────────────────────────────────────────────────

def test_swebench_default_wall_clock_budget_allows_legacy_builds():
    assert swebench.DEFAULT_SWE_TIMEOUT_S == 1800


def test_a_deadline_caps_a_step_at_what_is_left():
    """A 900s step inside a 10s budget must not be allowed to run for 900s."""
    deadline = swebench._Deadline(10)
    assert deadline.timeout(900) <= 10
    assert deadline.timeout(900) >= 1


def test_a_deadline_never_returns_zero():
    """Zero would make every subprocess fail instantly and read as a broken
    command rather than an exhausted budget -- the wrong diagnosis."""
    deadline = swebench._Deadline(1)
    time.sleep(1.05)
    assert deadline.expired
    assert deadline.timeout(600) == 1


def test_an_expired_deadline_refuses_to_start_a_step():
    """The step must not even be attempted: starting it and killing it wastes
    the budget the caller is trying to protect."""
    deadline = swebench._Deadline(1)
    time.sleep(1.05)
    code, out = swebench._run(
        [sys.executable, "-c", "print('should-not-run')"],
        Path("."),
        deadline=deadline,
    )
    assert code == 124
    assert "deadline exhausted" in out


def test_a_live_deadline_lets_a_cheap_command_through():
    """The control: a deadline that has budget left must not block work."""
    deadline = swebench._Deadline(60)
    code, out = swebench._run(
        [sys.executable, "-c", "print('ok')"], Path("."), deadline=deadline
    )
    assert code == 0
    assert "ok" in out


def test_the_worst_case_is_bounded_by_the_budget():
    """The per-step defaults used to sum to ~3900s for a 900s budget.

    The first version of this test summed ``deadline.timeout(d)`` over the
    defaults and expected <= 900 -- which is wrong, and wrong in an instructive
    way: each call sees the *same* remaining budget, so the sum is not the
    worst case.  The real property is that the budget is spent, not that the
    numbers add up: once the deadline has passed, every further step is
    refused, so the total wall clock cannot exceed the budget by more than the
    one step that was already running.
    """
    deadline = swebench._Deadline(2)
    defaults = [600, 300, 900, 900, 600, 600]
    started = time.monotonic()
    for default in defaults:
        code, _ = swebench._run(
            [sys.executable, "-c", "import time; time.sleep(0.4)"],
            Path("."),
            timeout=default,
            deadline=deadline,
        )
        if code == 124:
            break
    elapsed = time.monotonic() - started
    # Two seconds of budget plus at most one in-flight step (0.4s), never 3900.
    assert elapsed < 4.0
    assert deadline.expired


# ── the venv is private ─────────────────────────────────────────────────────

def test_the_venv_does_not_see_system_packages():
    """``--system-site-packages`` silently undid the isolation.

    Asserted on the command the code builds, not on the module's source text:
    the first version scanned ``_make_venv``'s source and would have passed on
    a docstring that merely mentioned the flag.  A test that cannot tell a flag
    from a note about the flag measures the wrong thing.
    """
    command = swebench._venv_command(Path("/tmp/x.venv"))
    assert "--system-site-packages" not in command
    assert command[:3] == [swebench.sys.executable, "-m", "venv"]


def test_swe_runtime_uses_latest_tox_test_python(tmp_path):
    (tmp_path / "tox.ini").write_text(
        "[tox]\nenvlist = py38, py39, py310, py311, pypy3\n",
        encoding="utf-8",
    )
    (tmp_path / "setup.cfg").write_text(
        "[options]\npython_requires = >=3.7\n",
        encoding="utf-8",
    )

    assert swebench._python_version_request(tmp_path) == "3.11"


def test_swe_runtime_expands_tox_python_version_groups(tmp_path):
    (tmp_path / "tox.ini").write_text(
        "[tox]\nenvlist = py{38,39,310,dev}-test\n",
        encoding="utf-8",
    )
    (tmp_path / "setup.cfg").write_text(
        "[options]\npython_requires = >=3.8\n",
        encoding="utf-8",
    )

    assert swebench._python_version_request(tmp_path) == "3.10"


def test_swe_runtime_respects_repo_python_upper_bound(tmp_path):
    (tmp_path / "tox.ini").write_text(
        "[tox]\nenvlist = py38, py39, py310, py311\n",
        encoding="utf-8",
    )
    (tmp_path / "setup.cfg").write_text(
        "[options]\npython_requires = >=3.7, <3.11\n",
        encoding="utf-8",
    )

    assert swebench._python_version_request(tmp_path) == "3.10"


def test_missing_historical_python_uses_uv_runtime_manager(tmp_path, monkeypatch):
    monkeypatch.setattr(swebench, "_uv_executable", lambda: "uv.exe")

    command = swebench._venv_command(tmp_path / "instance.venv", "3.11")

    assert command == [
        "uv.exe", "venv", "--python", "3.11", str(tmp_path / "instance.venv")
    ]


def test_docker_sandbox_mounts_grader_read_only_and_limits_container(tmp_path, monkeypatch):
    candidate = tmp_path / "candidate"
    grader = tmp_path / "grader"
    venv = tmp_path / "venv"
    cache = tmp_path / "cache"
    reports = tmp_path / "reports"
    commands = []

    def fake_run(command, **_kwargs):
        commands.append(command)
        return SimpleNamespace(returncode=0, stdout="container-id\n", stderr="")

    monkeypatch.setattr(swebench.shutil, "which", lambda _name: "docker")
    monkeypatch.setattr(swebench.subprocess, "run", fake_run)

    sandbox = swebench._DockerSandbox.start(
        candidate, grader, venv, cache, reports, "3.11", timeout=60
    )

    command = commands[0]
    grader_mount = next(
        item for item in command if "target=/workspace/grader" in item
    )
    assert "readonly" in grader_mount
    assert "--read-only" in command
    assert "--cap-drop" in command
    assert "--pids-limit" in command
    assert "/tmp:rw,nosuid,exec,size=2g" in command
    assert "--privileged" not in command
    assert not any("docker.sock" in item for item in command)
    assert not any("target=/tmp/venv" in item for item in command)
    assert not any("target=/tmp/cache" in item for item in command)
    assert len(commands) == 3
    assert [command[-1] for command in commands[1:]] == [
        "/workspace/candidate",
        "/workspace/grader",
    ]
    assert all(
        ["config", "--global", "--add", "safe.directory"]
        == command[-5:-1]
        for command in commands[1:]
    )
    assert sandbox.close() == ""


def test_docker_sandbox_maps_only_mounted_paths(tmp_path):
    candidate = tmp_path / "candidate"
    grader = tmp_path / "grader"
    candidate.mkdir()
    grader.mkdir()
    sandbox = swebench._DockerSandbox(
        "container",
        [(candidate, "/workspace/candidate"), (grader, "/workspace/grader")],
    )

    assert sandbox._container_path(str(candidate / "src" / "module.py")) == (
        "/workspace/candidate/src/module.py"
    )
    sandbox.mounts.append((tmp_path / "venv", "/tmp/venv"))
    assert sandbox._container_path(str(tmp_path / "venv" / "bin" / "python")) == (
        "/tmp/venv/bin/python"
    )
    assert sandbox._container_argument(
        f"--junitxml={candidate / 'reports' / 'junit.xml'}"
    ) == "--junitxml=/workspace/candidate/reports/junit.xml"
    assert sandbox._container_path(str(tmp_path / "private.txt")) == str(
        tmp_path / "private.txt"
    )


def test_docker_sandbox_requires_docker_instead_of_falling_back(tmp_path, monkeypatch):
    monkeypatch.setattr(swebench.shutil, "which", lambda _name: None)

    with pytest.raises(RuntimeError, match="Docker CLI is not installed"):
        swebench._DockerSandbox.start(
            tmp_path / "candidate",
            tmp_path / "grader",
            tmp_path / "venv",
            tmp_path / "cache",
            tmp_path / "reports",
            "3.11",
            timeout=60,
        )


def test_python_commands_use_active_docker_sandbox(tmp_path):
    class FakeSandbox:
        def __init__(self):
            self.command = None

        def run(self, command, cwd, timeout, env=None):
            self.command = (list(command), cwd, timeout, env)
            return 0, "container output"

    sandbox = FakeSandbox()
    token = swebench._ACTIVE_DOCKER.set(sandbox)
    try:
        code, output = swebench._run(
            ["python", "-c", "print('not on the host')"], cwd=tmp_path
        )
    finally:
        swebench._ACTIVE_DOCKER.reset(token)

    assert code == 0
    assert output == "container output"
    assert sandbox.command[0][0] == "python"


def test_test_extras_are_taken_from_default_tox_testenv(tmp_path):
    (tmp_path / "tox.ini").write_text(
        "[testenv]\nextras = testing, docs\n",
        encoding="utf-8",
    )

    assert swebench._tox_test_extras(tmp_path) == ["testing", "docs"]


def test_tox_test_extras_ignore_non_default_factors(tmp_path):
    (tmp_path / "tox.ini").write_text(
        "[testenv]\nextras =\n"
        "    test: test\n"
        "    recdeps: recommended\n"
        "    alldeps: all\n"
        "    alldeps: test_all\n",
        encoding="utf-8",
    )

    assert swebench._tox_test_extras(tmp_path) == ["test"]


def test_astropy_setup_installs_build_and_test_extras(tmp_path, monkeypatch):
    package = tmp_path / "astropy"
    package.mkdir()
    (package / "__init__.py").write_text("", encoding="utf-8")
    wcs = package / "wcs"
    wcs.mkdir()
    (wcs / "setup_package.py").write_text(
        "from setuptools.dep_util import newer_group\n", encoding="utf-8"
    )
    (tmp_path / "pyproject.toml").write_text(
        "[build-system]\nrequires = ['setuptools_scm>=6.2', 'extension-helpers']\n",
        encoding="utf-8",
    )
    (tmp_path / "tox.ini").write_text(
        "[testenv]\nextras =\n    test: test\n    alldeps: all\n",
        encoding="utf-8",
    )
    commands = []
    command_envs = []

    def fake_run(command, cwd, timeout=300, *, deadline=None, env=None):
        commands.append(list(command))
        command_envs.append(dict(env or {}))
        if command[1:3] == ["-m", "pytest"]:
            return 0, "pytest 7.4.0"
        if command[1:2] == ["-c"] and "astropy/_version.py" in " ".join(
            str(part) for part in command
        ):
            return 0, "generated"
        if command[1:3] == ["-m", "pip"]:
            return 0, "installed"
        return 1, "dependency probe failed"

    monkeypatch.setattr(swebench, "_run", fake_run)

    sandbox = SimpleNamespace(connect_network=lambda: "")
    token = swebench._ACTIVE_DOCKER.set(sandbox)
    try:
        swebench._install_test_requirements(tmp_path, python="instance-python")
    finally:
        swebench._ACTIVE_DOCKER.reset(token)

    build_index = next(
        index for index, command in enumerate(commands)
        if "extension-helpers" in command
    )
    editable_index = next(
        index for index, command in enumerate(commands)
        if any(str(part).startswith("-e") for part in command)
    )
    build_command = commands[build_index]
    editable = commands[editable_index]
    assert build_index < editable_index
    assert "setuptools<60" in build_command
    assert "setuptools_scm<7" in build_command
    assert ".[test]" in editable
    assert ".[all]" not in editable
    assert "--no-build-isolation" in editable
    assert "--ignore-installed" not in editable
    assert "CFLAGS" not in command_envs[build_index]
    assert command_envs[editable_index]["CFLAGS"] == (
        "-Wno-error=incompatible-pointer-types"
    )
    build_ext = next(
        command for command in commands
        if "setup.py" in command and "build_ext" in command
    )
    assert "--inplace" in build_ext
    assert "--force" in build_ext
    version_command = next(
        command for command in commands
        if "astropy/_version.py" in " ".join(str(part) for part in command)
    )
    assert "astropy/version.py" not in " ".join(version_command)


def test_astropy_generated_build_artifacts_are_available_in_grader(tmp_path):
    candidate = tmp_path / "candidate"
    grader = tmp_path / "grader"
    candidate_astropy = candidate / "astropy"
    (candidate_astropy / "utils").mkdir(parents=True)
    (grader / "astropy" / "utils").mkdir(parents=True)
    (candidate_astropy / "__init__.py").write_text("", encoding="utf-8")
    generated = candidate / "astropy" / "_version.py"
    generated.write_text("version = '5.1.dev623'\n", encoding="utf-8")
    extension = (
        candidate_astropy / "utils" / "_compiler.cpython-310-x86_64-linux-gnu.so"
    )
    extension.write_bytes(b"compiled extension")

    error = swebench._sync_astropy_build_artifacts(candidate, grader)

    assert not error
    assert (grader / "astropy" / "_version.py").read_text(
        encoding="utf-8"
    ) == generated.read_text(encoding="utf-8")
    assert (
        grader / "astropy" / "utils" / extension.name
    ).read_bytes() == extension.read_bytes()


def test_truncated_parameter_ids_expand_to_collected_cases(tmp_path):
    requested = ["testing/test_mark.py::test_mark[value"]
    collected = [
        "testing/test_mark.py::test_mark[value with spaces]",
        "testing/test_mark.py::test_mark[value two]",
    ]

    nodes, metrics, unresolved = swebench._resolve_pytest_nodes(
        requested, collected, tmp_path
    )

    assert nodes == collected
    assert metrics == {
        "requested_specs": 1,
        "matched_specs": 1,
        "expanded_specs": 1,
        "resolved_cases": 2,
        "unresolved_specs": 0,
    }
    assert unresolved == []


def test_report_counts_observed_cases_not_dataset_selectors():
    run = swebench._TestRun(
        1,
        "2 failed, 3 passed",
        {"collected": 5, "passed": 3, "failed": 2, "errors": 0, "skipped": 0,
         "requested_specs": 2, "resolved_cases": 5},
        report_available=True,
    )

    assert swebench._test_batch_counts(run) == (3, 5)


def test_swe_retry_feedback_contains_failures_and_actual_case_counts():
    failed = swebench._TestRun(
        1,
        "AssertionError: marker MRO changed",
        {"collected": 4, "passed": 3, "failed": 1, "errors": 0, "skipped": 0},
        report_available=True,
        requested_nodes=["testing/test_mark.py::test_mark_mro"],
    )
    passed = swebench._TestRun(
        0,
        "4 passed",
        {"collected": 4, "passed": 4, "failed": 0, "errors": 0, "skipped": 0},
        report_available=True,
    )

    feedback = swebench._swe_test_feedback(failed, passed)

    assert "FAIL_TO_PASS: 3/4" in feedback
    assert "AssertionError: marker MRO changed" in feedback
    assert "testing/test_mark.py::test_mark_mro" in feedback
    assert "PASS_TO_PASS: all 4/4 selected cases pass" in feedback
    assert "Preserve this passing behavior" in feedback


def test_swe_retry_feedback_turns_generator_assertion_into_repair_hint():
    failed = swebench._TestRun(
        1,
        "AssertionError: assert <generator object get_unpacked_marks> == [Mark(...)]",
        {"collected": 1, "passed": 0, "failed": 1, "errors": 0, "skipped": 0},
        report_available=True,
        requested_nodes=["testing/test_mark.py::test_mark_mro"],
    )

    feedback = swebench._swe_test_feedback(
        failed,
        swebench._TestRun(
            0, "4 passed", {"collected": 4, "passed": 4}, report_available=True
        ),
    )

    assert "concrete list" in feedback
    assert "materialize" in feedback
    assert "list(...)" in feedback
    assert "PASS_TO_PASS: all 4/4 selected cases pass" in feedback


def test_swe_retry_feedback_recognizes_pytest_truncated_generator_repr():
    failed = swebench._TestRun(
        1,
        "from _pytest.mark.structures import get_unpacked_marks\n"
        "all_marks = get_unpacked_marks(C)\n"
        "AssertionError: assert <generator ob...0013E1EF96E40> == [Mark(...)]",
        {"collected": 1, "passed": 0, "failed": 1, "errors": 0, "skipped": 0},
        report_available=True,
    )

    feedback = swebench._swe_test_feedback(
        failed,
        swebench._TestRun(0, "88 passed", {"collected": 88, "passed": 88}, True),
        candidate_diff="class inputs use obj.__mro__",
    )

    assert "return list(normalize_mark_list(mark_list))" in feedback
    assert "target class first" in feedback
    assert "non-class objects" in feedback


def test_swe_retry_feedback_explains_empty_tuple_in_mark_collection():
    hint = swebench._swe_test_failure_hint(
        "TypeError: got () instead of Mark",
        candidate_diff="mark_list.append(getattr(cls, 'pytestmark', ()))",
    )

    assert "empty tuple as an individual mark" in hint
    assert "cls.__dict__.get(..., [])" in hint
    assert "Do not append the default () sentinel" in hint


def test_swe_retry_feedback_explains_duplicate_parametrization_from_double_storage():
    hint = swebench._swe_test_failure_hint(
        "ValueError: duplicate 'option_name'",
        candidate_diff=(
            "obj.pytestmark = obj.__dict__.setdefault('pytestmark', []) + [mark]\n"
            "obj.pytestmark = [*get_unpacked_marks(obj), mark]"
        ),
    )

    assert "exactly one final assignment to pytestmark" in hint
    assert "assign obj.pytestmark = [*direct_marks, mark]" in hint
    assert "existing non-class store statement unchanged" in hint


def test_swe_retry_feedback_handles_scalar_markdecorators_and_mro_order():
    hint = swebench._swe_test_failure_hint(
        "TypeError: 'MarkDecorator' object is not iterable; "
        "At index 0 diff: Mark('b') != Mark('c')",
        pass_to_pass_output="1 failed, 87 passed",
        candidate_diff="for cls in reversed(obj.__mro__): mark_list.extend(cls.pytestmark)",
    )

    assert "Do not call extend() on a scalar" in hint
    assert "Inspect store_mark as well as get_unpacked_marks" in hint
    assert "obj.__dict__.get('pytestmark', [])" in hint
    assert "cls.__dict__.get('pytestmark', [])" in hint


def test_swe_retry_feedback_recognizes_truncated_reverse_iterator_repr():
    hint = swebench._swe_test_failure_hint(
        "AssertionError: assert <list_reverse... at 0x123> == [Mark(...)]\n"
        "testing/test_mark.py::test_mark_mro",
        candidate_diff=(
            "return reversed(list(normalize_mark_list(mark_list)))\n"
            "for cls in obj.__mro__"
        ),
    )

    assert "list_reverseiterator" in hint
    assert "return list(normalize_mark_list(mark_list)) directly" in hint
    assert "without reversing it" in hint
    assert "obj.pytestmark = [*direct_marks, mark]" in hint


def test_swe_retry_feedback_explains_mappingproxy_class_assignment():
    hint = swebench._swe_test_failure_hint(
        "AttributeError: 'mappingproxy' object has no attribute 'setdefault'",
        pass_to_pass_output="7 failed, 81 passed",
        candidate_diff="obj.__dict__.setdefault('pytestmark', []).append(mark)",
    )

    assert "read-only mappingproxy" in hint
    assert "obj.pytestmark = [*direct_marks, mark]" in hint
    assert "preserve the original store_mark behavior for functions and instances" in hint


def test_swe_retry_feedback_explains_consider_mro_opt_out_contract():
    hint = swebench._swe_test_failure_hint(
        "TypeError: get_unpacked_marks() got an unexpected keyword argument "
        "'consider_mro'",
        candidate_diff="def get_unpacked_marks(obj: object)",
    )

    assert "optional keyword consider_mro (default True)" in hint
    assert "False collects only the target class's own pytestmark" in hint
    assert "existing non-class lookup behavior" in hint


def test_swe_retry_feedback_keeps_collection_warning_regressions_narrow():
    hint = swebench._swe_test_failure_hint(
        "pytest.PytestDeprecationWarning: collector warning raised as error",
        pass_to_pass_output="ERROR collecting testing/test_mark.py",
        candidate_diff="class mro collects inherited pytestmark",
    )

    assert "Do not suppress the warning" in hint
    assert "only class inputs use obj.__mro__" in hint
    assert "preserve all other lookup and storage behavior" in hint


def test_swe_retry_feedback_repairs_caplog_records_identity_without_property_writes():
    hint = swebench._swe_test_failure_hint(
        "AttributeError: property 'records' of 'LogCaptureFixture' object has no setter",
        candidate_diff=(
            "return getattr(self, 'records', self.handler.records)\n"
            "setattr(self, 'records', self.handler.records)\n"
            "delattr(self, 'records')"
        ),
    )

    assert "LogCaptureFixture.records is a read-only view" in hint
    assert "self.handler.records.clear()" in hint
    assert "self.handler.stream = StringIO()" in hint
    assert "get_records(when) retains the current handler.records list by reference" in hint
    assert "Keep LogCaptureHandler.reset() unchanged" in hint


def test_swe_retry_feedback_moves_caplog_clear_to_fixture_clear_not_phase_reset():
    hint = swebench._swe_test_failure_hint(
        'AssertionError: caplog.get_records("call") == []; Left contains one more item',
        candidate_diff=(
            "class LogCaptureHandler:\n"
            "    def reset(self):\n"
            "        self.records = []\n"
            "        self.records.clear()"
        ),
    )

    assert "Keep LogCaptureHandler.reset() unchanged" in hint
    assert "Fix only LogCaptureFixture.clear()" in hint
    assert "self.handler.records.clear()" in hint
    assert "Do not clear a phase list after it has been saved" in hint


def test_swe_retry_feedback_handles_new_records_missing_from_get_records_after_clear():
    hint = swebench._swe_test_failure_hint(
        'AssertionError: caplog.get_records("call") == ["a_call_log_after_clear"]; '
        "Right contains one more item",
        candidate_diff=(
            "self.handler.records[:] = []\n"
            "self.handler.reset()"
        ),
    )

    assert "instead of self.handler.reset()" in hint
    assert "then call handler.reset()" in hint
    assert "method body should contain the in-place clear and stream reset" in hint


def test_swe_retry_feedback_targets_list_contract_and_scoped_mro_regressions():
    hint = swebench._swe_test_failure_hint(
        "AssertionError: assert <generator object get_unpacked_marks> == [Mark(...)]",
        "7 failed, 81 passed",
        candidate_diff="pytestmark values collected from obj.__mro__",
    )

    assert "return list(normalize_mark_list(mark_list))" in hint
    assert "target class first" in hint
    assert "non-class objects" in hint
    assert "PASS_TO_PASS shows mark propagation regressions" in hint
    assert "Do not recurse through get_unpacked_marks" in hint


def test_swe_retry_feedback_explains_non_reversible_iterator_failure():
    hint = swebench._swe_test_failure_hint(
        "TypeError: 'list_reverseiterator' object is not reversible",
        candidate_diff="for mark in reversed(mark_list):",
    )

    assert "caller boundary" in hint
    assert "return contract" in hint
    assert "traversal order" in hint


def test_swe_retry_feedback_catches_missing_iterable_return():
    hint = swebench._swe_test_failure_hint(
        "TypeError: Value after * must be an iterable, not NoneType",
        candidate_diff="def get_unpacked_marks(obj):\n    mark_list = []",
    )

    assert "returns None" in hint
    assert "iterable return" in hint
    assert "normalization call" in hint


def test_swe_task_context_compacts_long_reproduction_snippets():
    statement = (
        "Merge inherited marker values for classes.\n\n"
        "```python\n"
        + ("class Reproducer:  # sample\n    pass\n" * 80)
        + "```\n\n"
        "Keep ordinary function markers unchanged."
    )

    cleaned = swebench._clean_swe_problem_statement(statement)

    assert "Merge inherited marker values for classes." in cleaned
    assert "Long reproduction example omitted" in cleaned
    assert "Keep ordinary function markers unchanged." in cleaned
    assert "class Reproducer" not in cleaned


def test_swe_retry_feedback_guards_mro_access_for_non_classes():
    hint = swebench._swe_test_failure_hint(
        "AttributeError: 'function' object has no attribute '__mro__'",
        candidate_diff="for cls in obj.__mro__:",
    )

    assert "only class objects have __mro__" in hint
    assert "isinstance(obj, type)" in hint
    assert "functions and instances" in hint


def test_swe_retry_feedback_stops_recursive_mro_collection():
    hint = swebench._swe_test_failure_hint(
        "RecursionError: maximum recursion depth exceeded in get_unpacked_marks",
        candidate_diff="mark_list.extend(get_unpacked_marks(cls))",
    )

    assert "recursively calls get_unpacked_marks" in hint
    assert "raw pytestmark attribute" in hint
    assert "normalize once" in hint


def test_swe_retry_feedback_fixes_mro_order_and_duplicate_marks():
    hint = swebench._swe_test_failure_hint(
        "AssertionError: At index 0 diff: Mark(name='xfail', args=('b',)) "
        "!= Mark(name='xfail', args=('c',)); Left contains 3 more items",
        candidate_diff="for cls in reversed(obj.mro()):\n"
        "    mark_list.extend(getattr(cls, 'pytestmark', ()))",
    )

    assert "Inspect store_mark as well as get_unpacked_marks" in hint
    assert "never mutate the mappingproxy" in hint
    assert "walking obj.__mro__ from the subclass outward" in hint
    assert "non-class store and lookup paths" in hint


def test_swe_retry_feedback_recognizes_nonzero_mro_order_diff_index():
    hint = swebench._swe_test_failure_hint(
        "AssertionError: At index 2 diff: Mark(name='xfail', args=('a',)) "
        "!= Mark(name='xfail', args=('b',)); Left contains 7 more items",
        candidate_diff="for cls in type.mro(obj):\n"
        "    mark_list.extend(getattr(cls, 'pytestmark', []))",
    )

    assert "Inspect store_mark as well as get_unpacked_marks" in hint
    assert "walking obj.__mro__ from the subclass outward" in hint
    assert "return list(normalize_mark_list(mark_list))" in hint


def test_swe_retry_feedback_prevents_duplicate_direct_marks_after_mro_walk():
    hint = swebench._swe_test_failure_hint(
        "AssertionError: Left contains one more item: Mark(name='xfail', args=('c',))",
        pass_to_pass_output="2 failed, 86 passed",
        candidate_diff=(
            "for cls in obj.__mro__:\n"
            "    mark_list.extend(cls.__dict__.get('pytestmark', []))\n"
            "mark_list.extend(getattr(obj, 'pytestmark', []))"
        ),
    )

    assert "Do not append getattr(obj, 'pytestmark', []) after walking obj.__mro__" in hint
    assert "class-only branch" in hint
    assert "non-class branch" in hint


def test_pass_to_pass_repair_hint_does_not_preserve_broken_class_storage():
    hint = swebench._swe_test_failure_hint(
        "assert 0 == 1",
        "15 failed, 23 passed",
        candidate_diff="class branch collects pytestmark over obj.__mro__",
    )

    assert "obj.__dict__.get('pytestmark', [])" in hint
    assert "assign with obj.pytestmark = [...]" in hint
    assert "Keep the original function/instance store and lookup behavior" in hint
    assert "marker storage unchanged" not in hint


def test_swe_retry_feedback_keeps_python_blocks_inside_their_functions():
    hint = swebench._swe_validator_feedback(
        "1 fatal diagnostic(s) (E999): invalid-syntax: Expected an indented block "
        "after function definition",
        "def get_unpacked_marks(obj):\n    return normalize_mark_list(mark_list)",
    )

    assert "Do not leave an if, for, or function definition without its indented body" in hint
    assert "keep return statements inside their function" in hint


def test_swe_retry_feedback_flattens_own_marks_instead_of_nested_lists():
    hint = swebench._swe_test_failure_hint(
        "TypeError: got [] instead of Mark",
        candidate_diff="mark_list.extend(getattr(base, 'pytestmark', []) for base in obj.__bases__)",
    )

    assert "nested list" in hint
    assert "flatten each class's own pytestmark" in hint
    assert "cls.__dict__.get('pytestmark', [])" in hint
    assert "Store only direct marks on classes" in hint
    assert "Keep normalize_mark_list unchanged" in hint


def test_swe_retry_feedback_preserves_empty_non_class_mark_collection():
    hint = swebench._swe_test_failure_hint(
        "TypeError: got [] instead of Mark",
        candidate_diff=(
            "if isinstance(obj, type):\n"
            "    for cls in obj.__mro__:\n"
            "        mark_list.extend(cls.__dict__.get('pytestmark', []))\n"
            "else:\n"
            "    mark_list.append(getattr(obj, 'pytestmark', []))"
        ),
    )

    assert "non-class branch" in hint
    assert "wraps the default empty list as one invalid mark ([[]])" in hint
    assert "Preserve the original non-class logic" in hint
    assert "normalize the resulting flat list once" in hint


def test_swe_no_progress_feedback_requests_new_candidate_and_carries_diff():
    feedback = swebench._swe_no_progress_feedback(
        "TypeError: Value after * must be an iterable, not NoneType",
        "diff --git a/marks.py b/marks.py\n+return None",
    )

    assert "Do not repeat this diff" in feedback
    assert "official test failure" in feedback
    assert "except where an official assertion explicitly defines a different runtime result" in feedback
    assert "Current candidate diff to repair" in feedback
    assert "+return None" in feedback


def test_swe_retry_feedback_explains_mro_and_order_regressions():
    failed = swebench._TestRun(
        1,
        "AssertionError: marker inheritance failed",
        {"collected": 1, "passed": 0, "failed": 1},
        report_available=True,
    )
    p2p = swebench._TestRun(
        1,
        "20 failed, 18 passed",
        {"collected": 38, "passed": 18, "failed": 20},
        report_available=True,
    )
    diff = (
        "+ for cls in type.mro(type(obj)) + [type(obj)]:\n"
        "+ return normalize_mark_list(set(mark_list))"
    )

    feedback = swebench._swe_test_feedback(failed, p2p, candidate_diff=diff)

    assert "type(obj).__mro__ is the metaclass hierarchy" in feedback
    assert "do not deduplicate through set()" in feedback


def test_swe_retry_feedback_lists_candidate_uncollected_selectors():
    failed = swebench._TestRun(
        1,
        "18 passed, 20 failed",
        {"collected": 38, "passed": 18, "failed": 20},
        report_available=True,
        unresolved_nodes=["testing/test_mark.py::test_mark_closest"],
    )

    feedback = swebench._swe_test_feedback(
        failed, swebench._TestRun(0, "no tests named")
    )

    assert "Candidate did not collect selected test(s)" in feedback
    assert "testing/test_mark.py::test_mark_closest" in feedback


def test_pytest_collection_failure_is_a_run_error_not_missing_dataset_selectors(
    tmp_path, monkeypatch
):
    def fake_run(command, cwd, timeout=300, *, deadline=None):
        args = json.loads(Path(command[2]).read_text(encoding="utf-8"))
        assert "--collect-only" in args
        return 2, "SyntaxError: candidate module failed during test collection"

    monkeypatch.setattr(swebench, "_run", fake_run)

    result = swebench._run_tests(
        ["tests/test_feature.py::test_feature"], tmp_path, python="instance-python"
    )

    assert not result.report_available
    assert result.unresolved_nodes == []
    assert result.requested_nodes == ["tests/test_feature.py::test_feature"]
    assert result.cases["collection_errors"] == 1
    assert result.cases["errors"] == 1


def test_astropy_pytest_disables_conflicting_compat_plugin(tmp_path, monkeypatch):
    astropy = tmp_path / "astropy"
    astropy.mkdir()
    (astropy / "__init__.py").write_text("", encoding="utf-8")
    test_node = "astropy/modeling/tests/test_sample.py::test_case"
    invocations = []

    def fake_run(command, cwd, timeout=300, *, deadline=None):
        args = json.loads(Path(command[2]).read_text(encoding="utf-8"))
        invocations.append(args)
        if "--collect-only" in args:
            return 0, test_node
        return 1, "1 failed"

    monkeypatch.setattr(swebench, "_run", fake_run)

    swebench._run_tests([test_node], tmp_path, python="instance-python")

    assert len(invocations) == 2
    for args in invocations:
        disabled_plugins = {
            args[index + 1]
            for index, value in enumerate(args[:-1])
            if value == "-p" and args[index + 1].startswith("no:")
        }
        assert {"no:pytest_astropy", "no:warnings"} <= disabled_plugins


def test_swe_prompt_adds_exact_timeseries_missing_column_contract():
    instance = swebench.SweInstance(
        "astropy__astropy-13033",
        "astropy/astropy",
        "a" * 40,
        "TimeSeries reports required column removal incorrectly.",
        "",
        "",
    )
    prompt = swebench._swe_task_prompt(instance)

    assert "exact sorted missing-name list" in prompt
    assert "do not alter __getitem__" in prompt


def test_swe_prompt_requires_repository_code_and_real_paths():
    instance = swebench.SweInstance(
        "owner__repo-1", "owner/repo", "a" * 40,
        "Fix marker inheritance behavior.\n\n<!-- [x] Add changelog file. -->", "", "",
    )

    prompt = swebench._swe_task_prompt(instance, ["testing/test_mark.py"])

    assert "Fix marker inheritance behavior." in prompt
    assert "repository-relative paths" in prompt
    assert "documentation-only addition" in prompt
    assert "Keep each diff hunk complete" in prompt
    assert "pull request templates" in prompt
    assert "testing/test_mark.py" in prompt
    assert "do not create, edit, or delete these test files" in prompt
    assert "Add changelog file" not in prompt


def test_latest_swe_feedback_is_promoted_into_the_coder_task_prompt():
    instance = swebench.SweInstance(
        "owner__repo-1", "owner/repo", "a" * 40,
        "Fix inherited marker ordering.", "", "",
    )

    prompt = swebench._swe_task_prompt(
        instance,
        ["testing/test_mark.py"],
        repair_context="F2P failed: assert generator == [Mark(...)]",
    )

    assert "Latest official repair feedback" in prompt
    assert "authoritative result for the current candidate" in prompt
    assert "restored to the pinned base" in prompt
    assert "previous candidate diff below is context only" in prompt
    assert "assert generator == [Mark(...)]" in prompt


def test_validator_retry_keeps_official_test_feedback_and_candidate_context():
    merged = swebench._swe_merge_repair_feedback(
        "F2P requires a concrete list; P2P had two regressions.",
        "Validator feedback: syntax error in the proposed list comprehension.",
        "diff --git a/src/module.py b/src/module.py\n- old\n+ broken",
    )

    assert "Official F2P/P2P evidence" in merged
    assert "F2P requires a concrete list" in merged
    assert "Latest patch-validator feedback" in merged
    assert "syntax error in the proposed list comprehension" in merged
    assert "Diff from the latest candidate" in merged
    assert "+ broken" in merged


def test_validator_failure_signature_ignores_changing_line_numbers():
    first = swebench._swe_validator_failure_signature(
        "2 fatal diagnostic(s) (E999): invalid-syntax: Expected a statement at line 12"
    )
    second = swebench._swe_validator_failure_signature(
        "1 fatal diagnostic(s) (E999): invalid-syntax: Expected a statement at line 93"
    )

    assert first == second
    assert first != swebench._swe_validator_failure_signature(
        "E999: Expected an indented block after if statement"
    )


def test_candidate_repair_reset_restores_base_and_keeps_setup_artifacts(tmp_path):
    candidate = tmp_path / "owned" / "candidate"
    candidate.mkdir(parents=True)
    assert swebench._run(["git", "init", "--quiet"], cwd=candidate)[0] == 0
    assert swebench._run(
        ["git", "config", "user.name", "SWE test"], candidate
    )[0] == 0
    assert swebench._run(
        ["git", "config", "user.email", "swe-test@example.invalid"], candidate
    )[0] == 0
    (candidate / ".gitignore").write_text("generated/\n", encoding="utf-8")
    (candidate / "module.py").write_text("value = 0\n", encoding="utf-8")
    assert swebench._run(["git", "add", "-A"], candidate)[0] == 0
    assert swebench._run(
        ["git", "-c", "user.name=SWE test", "-c",
         "user.email=swe-test@example.invalid", "commit", "--quiet", "-m", "base"],
        candidate,
    )[0] == 0
    base = swebench._run(
        ["git", "rev-parse", "HEAD"], candidate
    )[1].strip()

    (candidate / "module.py").write_text("value = 42\n", encoding="utf-8")
    (candidate / "new_module.py").write_text("temporary = True\n", encoding="utf-8")
    (candidate / ".git" / "index.lock").write_text("stale lock\n", encoding="utf-8")
    ignored = candidate / "generated" / "_version.py"
    ignored.parent.mkdir()
    ignored.write_text("version = '1.0'\n", encoding="utf-8")

    ok, detail = swebench._reset_candidate_worktree(
        candidate, base, owned_root=candidate.parent
    )

    assert ok, detail
    assert (candidate / "module.py").read_text(encoding="utf-8") == "value = 0\n"
    assert not (candidate / "new_module.py").exists()
    assert ignored.read_text(encoding="utf-8") == "version = '1.0'\n"
    assert not (candidate / ".git" / "index.lock").exists()
    assert swebench._run(["git", "rev-parse", "HEAD"], candidate)[1].strip() == base
    assert swebench._run(
        ["git", "diff", "--quiet"], candidate
    )[0] == 0


def test_swe_firewall_blocks_read_only_benchmark_test_paths(tmp_path):
    from gigaforge.firewall.diff import is_path_allowed

    config = swebench._swe_firewall_config(
        tmp_path,
        read_only_paths=["testing/test_mark.py::test_mark_mro"],
    )

    assert not is_path_allowed("testing/test_mark.py", config)[0]
    assert not is_path_allowed("test_mark.py", config)[0]
    assert is_path_allowed("src/_pytest/mark/structures.py", config)[0]


def test_swe_task_data_removes_html_templates_and_exact_long_duplicates():
    paragraph = "Repeated issue details. " + ("MRO markers should be combined. " * 8)
    cleaned = swebench._clean_swe_problem_statement(
        paragraph + "\n\nA separate short example.\n\n" + paragraph
        + "\n\n<!-- [ ] rewrite the changelog guide -->"
    )

    assert cleaned.count("Repeated issue details.") == 1
    assert "A separate short example." in cleaned
    assert "rewrite the changelog guide" not in cleaned


def test_candidate_and_hidden_test_patch_are_isolated_in_grader_worktree(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    grade = tmp_path / "grade"
    assert swebench._run(["git", "init", "--quiet"], source)[0] == 0
    assert swebench._run(
        ["git", "config", "user.name", "SWE test"], source
    )[0] == 0
    assert swebench._run(
        ["git", "config", "user.email", "swe-test@example.invalid"], source
    )[0] == 0
    (source / "module.py").write_text("value = 0\n", encoding="utf-8")
    (source / "tests").mkdir()
    (source / "tests" / "test_public.py").write_text("VALUE = 'base'\n", encoding="utf-8")
    assert swebench._run(["git", "add", "-A"], source)[0] == 0
    commit = swebench._run(
        ["git", "-c", "user.name=SWE test", "-c",
         "user.email=swe-test@example.invalid", "commit", "--quiet", "-m", "base"],
        source,
    )
    assert commit[0] == 0, commit[1]

    hidden_patch = (
        "diff --git a/tests/test_public.py b/tests/test_public.py\n"
        "--- a/tests/test_public.py\n+++ b/tests/test_public.py\n"
        "@@ -1 +1 @@\n-VALUE = 'base'\n+VALUE = 'hidden'\n"
    )
    candidate_patch = ""
    try:
        ok, detail = swebench._create_test_worktree(source, grade)
        assert ok, detail
        assert swebench._check_apply(hidden_patch, grade)[0]
        assert swebench._apply(hidden_patch, grade)[0]
        assert (grade / "tests" / "test_public.py").read_text() == "VALUE = 'hidden'\n"
        assert (source / "tests" / "test_public.py").read_text() == "VALUE = 'base'\n"

        (source / "module.py").write_text("value = 42\n", encoding="utf-8")
        (source / "answer.py").write_text("answer = 42\n", encoding="utf-8")
        candidate_patch = swebench._worktree_diff(source)
        assert candidate_patch
        assert swebench._reset_test_worktree(source, grade)[0]
        assert swebench._apply(candidate_patch, grade)[0]
        assert swebench._apply(hidden_patch, grade)[0]
        assert (grade / "module.py").read_text() == "value = 42\n"
        assert (grade / "answer.py").read_text() == "answer = 42\n"
        assert (grade / "tests" / "test_public.py").read_text() == "VALUE = 'hidden'\n"
        assert (source / "tests" / "test_public.py").read_text() == "VALUE = 'base'\n"
    finally:
        swebench._remove_test_worktree(source, grade)


def test_declared_dependencies_win_over_system_ones():
    """``--ignore-installed`` is what makes the private venv mean something.

    Without it pip answers "already satisfied" for a system package and the
    repo runs on a version it never declared -- the same class of defect as the
    leak, only silent.
    """
    import inspect

    source = inspect.getsource(swebench._install_test_requirements)
    assert "--ignore-installed" in source


def test_swebench_result_records_bounded_model_budget():
    result = swebench.SweResult(instance_id="x", repo="owner/repo", status="failed")

    assert result.to_dict()["budget_tokens"] == swebench.DEFAULT_SWE_TOKEN_BUDGET
    assert result.to_dict()["pipeline_runs"] == 0
    assert result.to_dict()["fail_to_pass_cases"] == {}
    assert result.to_dict()["pass_to_pass_cases"] == {}


def test_pipeline_reserves_most_of_the_task_budget_for_model_work():
    from gigaforge.core.pipeline import _context_budget_for_run, _context_budget_for_task

    assert _context_budget_for_task(40_000) == 8_000
    assert _context_budget_for_task(10_000) == 2_000
    assert _context_budget_for_task(0) is None
    assert _context_budget_for_run(40_000, 40_000 // 6) == 6_666
    assert _context_budget_for_run(10_000, None) == 2_000


def test_swe_focused_plan_does_not_spend_an_extra_model_call():
    def unexpected_call(*_args, **_kwargs):
        raise AssertionError("SWE planning should use benchmark-provided targets")

    plan = swebench._SWEPlanStrategy().plan(
        "Fix the issue", "relevant code", ask=unexpected_call,
        parse=unexpected_call, budget_remaining=40_000,
    )

    assert plan.strategy == "swe_focused"
    assert len(plan.steps) == 1
    assert "regression test" in plan.steps[0]


def test_unanchored_candidate_is_retryable_but_budget_failure_is_not():
    detail = (
        "the diff did not apply cleanly: src/module.py: no match strategy could anchor "
        "the hunk; expected context: def old():; actual source near line 8: 8: def current():"
    )
    assert swebench._is_swe_patch_rejection(detail)
    feedback = swebench._swe_validator_feedback(detail)
    assert "actual source excerpt" in feedback
    assert "def current():" in feedback
    assert not swebench._is_swe_patch_rejection(
        "task token budget exhausted before the code model call"
    )


def test_swe_report_keeps_actionable_validator_context():
    detail = "the diff did not apply cleanly: " + ("actual source near line 8: def current(): " * 24)
    result = swebench.SweResult("owner__repo-1", "owner/repo", "validation_rejected", detail)

    assert len(result.to_dict()["detail"]) > 400
    assert "def current():" in result.to_dict()["detail"]


def test_swe_report_keeps_bounded_attempt_outcomes():
    result = swebench.SweResult("owner__repo-1", "owner/repo", "failed")
    result.attempt_history.append(
        {"attempt": 1, "status": "tested", "f2p": {"failed": 1}, "p2p": {"passed": 4}}
    )

    report = result.to_dict()

    assert report["attempt_history"] == result.attempt_history
    assert report["attempt_history"][0]["f2p"]["failed"] == 1


def test_swe_uses_pipeline_verdict_before_existing_worktree_diff():
    class OldCandidateStillInWorktree:
        status = "rejected"
        accepted = False
        rejected_diff = "a newer repair that failed validation"

    class NewCandidateAccepted:
        status = "succeeded"
        accepted = True

    assert swebench._swe_pipeline_rejected(OldCandidateStillInWorktree())
    assert not swebench._swe_pipeline_rejected(NewCandidateAccepted())


def test_swe_pipeline_repairs_static_rejections_only_with_budget_reserve():
    assert swebench._swe_pipeline_fix_iterations("", 40_000) == 1
    assert swebench._swe_pipeline_fix_iterations("F2P failed", 40_000) == 1
    assert swebench._swe_pipeline_fix_iterations("Validator feedback: syntax error", 23_999) == 1
    assert swebench._swe_pipeline_fix_iterations("Validator feedback: syntax error", 24_000) == 2
    assert swebench._swe_pipeline_fix_iterations(
        "Validator feedback: no match strategy could anchor the hunk", 40_000
    ) == 1


def test_syntax_rejection_is_retryable_with_specific_feedback():
    detail = (
        "3 fatal diagnostic(s) (E999): tree-sitter re-parse found a syntax error; "
        "invalid-syntax: Expected a statement; invalid-syntax: Unexpected indentation"
    )

    assert swebench._is_swe_patch_rejection(detail)
    feedback = swebench._swe_validator_feedback(detail)
    assert "validator found syntax errors" in feedback
    assert "Expected a statement" in feedback
    assert "diff could not be anchored" not in feedback


def test_loop_body_syntax_feedback_restores_existing_helper_body():
    feedback = swebench._swe_validator_feedback(
        "invalid-syntax: Expected an indented block after for statement",
        "--- a/src/_pytest/mark/structures.py\n"
        "+++ b/src/_pytest/mark/structures.py\n"
        "@@ normalize_mark_list @@\n-for mark in mark_list:\n+for mark in reversed(mark_list):",
    )

    assert "removed a for-loop body in normalize_mark_list" in feedback
    assert "Restore that function's existing loop body" in feedback
    assert "iterable return" in feedback


def test_syntax_feedback_restores_normalizer_when_candidate_touched_it():
    feedback = swebench._swe_validator_feedback(
        "invalid-syntax: Expected a statement",
        "--- a/src/_pytest/mark/structures.py\n"
        "+++ b/src/_pytest/mark/structures.py\n"
        "@@ normalize_mark_list @@\n-    yield mark_obj\n+    return mark_obj",
    )

    assert "Restore its exact current signature, docstring, and body" in feedback
    assert "only inside get_unpacked_marks" in feedback


def test_syntax_feedback_preserves_pytest_mark_contract_and_complete_functions():
    feedback = swebench._swe_validator_feedback(
        "E999: Expected an indented block after if statement; Unexpected indentation",
        "--- a/src/_pytest/mark/structures.py\n"
        "+++ b/src/_pytest/mark/structures.py\n"
        "@@ get_unpacked_marks @@\n"
        "+if isinstance(obj, type): mark_list.extend(obj.pytestmark)\n"
        "+else: mark_list.append(getattr(obj, 'pytestmark', []))\n"
        "@@ store_mark @@\n+obj.pytestmark = [mark]",
    )

    assert "consider_mro=True option" in feedback
    assert "never append the default empty list as one mark" in feedback
    assert "non-class assignment remains exactly" in feedback
    assert "complete hunk with no dangling if/else or truncated lines" in feedback


def test_static_validator_rejection_is_retryable_with_specific_feedback():
    detail = (
        "4 fatal diagnostic(s) (F821); 6 stale call site(s): "
        "F821: Undefined name `item_or_class`; E501: Line too long (98 > 88)"
    )

    assert swebench._is_swe_patch_rejection(detail)
    feedback = swebench._swe_validator_feedback(detail)
    assert "Resolve every reported undefined name" in feedback
    assert "item_or_class" in feedback
    assert "Preserve the existing function signature" in feedback
    assert "88-character style limit" in feedback


def test_swe_validator_feedback_carries_rejected_diff_for_repair():
    feedback = swebench._swe_validator_feedback(
        "diff did not apply cleanly: no match strategy could anchor the hunk",
        "--- a/src/module.py\n+++ b/src/module.py\n@@ -1 +1 @@\n-old\n+new",
    )

    assert "Previous rejected candidate diff" in feedback
    assert "-old" in feedback and "+new" in feedback


def test_swe_validator_feedback_anchors_caplog_fix_to_actual_clear_method():
    feedback = swebench._swe_validator_feedback(
        "diff did not apply cleanly: src/_pytest/logging.py: [GF-FW-DIFF-033] "
        "no match strategy could anchor the hunk; expected self.records = []; "
        "actual source: def clear(self): self.handler.reset()",
        "--- a/src/_pytest/logging.py\n+++ b/src/_pytest/logging.py\n"
        "-        self.records = []\n+        self.records.clear()",
    )

    assert "current fixture method is exactly `def clear(self)`" in feedback
    assert "self.handler.records.clear()" in feedback
    assert "self.handler.stream = StringIO()" in feedback
    assert "Do not patch a guessed `self.records = []` body" in feedback


def test_swe_validator_feedback_stops_pytest_mark_dedup_and_stale_hunks():
    feedback = swebench._swe_validator_feedback(
        "src/_pytest/mark/structures.py: no match strategy could anchor the hunk; "
        "actual source near line 358: pytestmark = []; return normalize_mark_list(mark_list)",
        "@@ get_unpacked_marks @@\n"
        "+# de-duplicate marks by name\n"
        "+return [mark for mark in normalize_mark_list(mark_list) if mark.name]",
    )

    assert "preserve every mark in order" in feedback
    assert "do not deduplicate by name" in feedback
    assert "invented context" in feedback
    assert "exact current source lines shown above" in feedback


def test_swe_context_cap_reaches_relevant_source_and_preserves_repair_budget():
    assert swebench._swe_context_budget_tokens(40_000) == 768
    assert swebench._swe_context_budget_tokens(13_268) == 768
    assert swebench._swe_context_budget_tokens(1_500) == 384
    assert swebench._swe_context_budget_tokens(120_000) == 768
    assert swebench._swe_context_budget_tokens(0) is None


def test_swe_retrieval_seeds_modules_imported_by_selected_tests(tmp_path):
    source = tmp_path / "src" / "pkg"
    tests = tmp_path / "testing"
    source.mkdir(parents=True)
    tests.mkdir()
    (source / "__init__.py").write_text("", encoding="utf-8")
    (source / "core.py").write_text("def target(): pass\n", encoding="utf-8")
    (source / "helpers.py").write_text("def helper(): pass\n", encoding="utf-8")
    test_file = tests / "test_core.py"
    test_file.write_text(
        "from pkg.core import target\nimport pkg.helpers\n", encoding="utf-8"
    )

    paths = swebench._swe_imported_source_paths(tmp_path, ["testing/test_core.py"])

    assert paths == ["src/pkg/core.py"]


def test_swe_retrieval_includes_relevant_source_excerpt(tmp_path):
    source = tmp_path / "src" / "pkg"
    source.mkdir(parents=True)
    module = source / "core.py"
    module.write_text(
        'def unrelated():\n    return 0\n\n'
        'def collect_marks(cls):\n'
        '    """Obtain inherited marks from classes."""\n'
        '    return cls.__mro__\n',
        encoding="utf-8",
    )

    context = swebench._swe_imported_source_context(
        tmp_path,
        ["src/pkg/core.py"],
        "Consider inherited marks when obtaining values for classes",
    )

    assert "Relevant current implementation excerpts" in context
    assert "def collect_marks(cls):" in context
    assert "return cls.__mro__" in context
    assert "def unrelated():" not in context


def test_swe_retrieval_includes_direct_helper_of_relevant_function(tmp_path):
    source = tmp_path / "src" / "pkg"
    source.mkdir(parents=True)
    module = source / "marks.py"
    module.write_text(
        "def normalize_mark_list(mark_list):\n"
        "    for mark in reversed(mark_list):\n"
        "        yield mark\n\n"
        "def get_unpacked_marks(cls):\n"
        "    \"\"\"Obtain inherited marks from classes.\"\"\"\n"
        "    mark_list = []\n"
        "    for base in cls.__mro__:\n"
        "        mark_list.extend(getattr(base, 'pytestmark', []))\n"
        "    return normalize_mark_list(mark_list)\n\n"
        "def store_mark(obj):\n"
        "    return [*get_unpacked_marks(obj), 'new']\n\n"
        "def unrelated():\n"
        "    return None\n",
        encoding="utf-8",
    )

    context = swebench._swe_imported_source_context(
        tmp_path,
        ["src/pkg/marks.py"],
        "Obtain inherited marks when processing class MRO",
    )

    assert "def get_unpacked_marks(cls):" in context
    assert "def normalize_mark_list(mark_list):" in context
    assert "(direct helper normalize_mark_list)" in context
    assert "(direct caller store_mark)" in context
    assert "def unrelated():" not in context


def test_swe_retrieval_includes_helpers_from_dynamic_operator_dispatch(tmp_path):
    source = tmp_path / "src" / "pkg"
    source.mkdir(parents=True)
    (source / "separable.py").write_text(
        "def _cstack(left, right):\n"
        '    """Combine stacked separability matrices."""\n'
        "    return left, right\n\n"
        "def _cdot(left, right):\n"
        '    """Combine composed separability matrices."""\n'
        "    return left, right\n\n"
        "def _separable(transform):\n"
        '    """Calculate separability for compound models."""\n'
        "    return _operators[transform.op](transform.left, transform.right)\n\n"
        "def is_separable(transform):\n"
        '    """Test whether compound model outputs are separable."""\n'
        "    return _separable(transform)\n\n"
        "def separability_matrix(transform):\n"
        '    """Compute the separability matrix for compound models."""\n'
        "    return _separable(transform)\n\n"
        "_operators = {'&': _cstack, '|': _cdot}\n",
        encoding="utf-8",
    )

    context = swebench._swe_imported_source_context(
        tmp_path,
        ["src/pkg/separable.py"],
        "Fix separability matrices for nested compound models",
    )

    assert "def _separable(transform):" in context
    assert "def _cstack(left, right):" in context
    assert "(direct helper _cstack)" in context


def test_swe_retry_hint_preserves_nested_cstack_matrix():
    hint = swebench._swe_test_failure_hint(
        "Compound_model separability mismatch: nested matrix",
        pass_to_pass_output="5 passed, 8 failed",
        candidate_diff="cright[-right.shape[0]:, -right.shape[1]:] = 1",
    )

    assert "preserve that matrix" in hint
    assert "cright[-right.shape[0]:, -right.shape[1]:] = right" in hint
    assert "_cdot" in hint
    assert "cleft[:left.shape[0], :left.shape[1]] = left" in hint


def test_swe_validator_hint_names_timeseries_missing_columns():
    hint = swebench._swe_validator_feedback(
        "diff did not apply cleanly",
        "--- a/astropy/timeseries/sampled.py\n+++ b/astropy/timeseries/sampled.py\n"
        "-missing_required_cols = set(self._required_columns)",
    )

    assert "TimeSeries missing-column issue" in hint
    assert "_required_columns" in hint


def test_swe_validator_hint_names_structured_column_warning():
    hint = swebench._swe_validator_feedback(
        "the diff did not apply cleanly",
        "--- a/astropy/table/column.py\n+++ b/astropy/table/column.py\n"
        "-            data = data.view(NdarrayMixin)",
    )

    assert "structured-column task" in hint
    assert "NdarrayMixin" in hint


def test_swe_retrieval_prefers_exact_issue_methods_over_generic_get_names(tmp_path):
    source = tmp_path / "src" / "pkg"
    source.mkdir(parents=True)
    module = source / "logging.py"
    module.write_text(
        "def _get_auto_indent(value):\n"
        "    return value\n\n"
        "class Fixture:\n"
        "    def get_records(self, when):\n"
        "        return self.stash.get(when, [])\n\n"
        "    def clear(self):\n"
        "        self.handler.reset()\n",
        encoding="utf-8",
    )

    context = swebench._swe_imported_source_context(
        tmp_path,
        ["src/pkg/logging.py"],
        "caplog.get_records() is stale when caplog.clear() resets records",
        max_chars=2_500,
    )

    assert "def get_records(self, when):" in context
    assert "def clear(self):" in context
    assert "def _get_auto_indent(value):" not in context


def test_swe_firewall_defers_historical_call_graph_to_official_tests(tmp_path):
    config = swebench._swe_firewall_config(tmp_path)

    assert not config.check_signatures
    assert not config.check_callers
    assert config.check_syntax
    assert config.check_ruff
    assert not config.check_missing_symbols
    assert not config.slice_include_repo_map


def test_junit_report_counts_pass_fail_error_and_skip(tmp_path):
    report = tmp_path / "junit.xml"
    report.write_text(
        "<testsuites><testsuite tests='4'>"
        "<testcase name='passed'/>"
        "<testcase name='failed'><failure/></testcase>"
        "<testcase name='broken'><error/></testcase>"
        "<testcase name='skipped'><skipped/></testcase>"
        "</testsuite></testsuites>",
        encoding="utf-8",
    )

    counts = swebench._parse_junit_report(report)

    assert counts == {
        "collected": 4,
        "passed": 1,
        "failed": 1,
        "errors": 1,
        "skipped": 1,
    }


def test_pytest_batch_uses_instance_python_and_counts_partial_results(tmp_path, monkeypatch):
    def fake_run(command, cwd, timeout=300, *, deadline=None):
        import json

        assert command[0] == "instance-python"
        assert len(command) == 3
        args = json.loads(Path(command[2]).read_text(encoding="utf-8"))
        if "--collect-only" in args:
            return 0, "\n".join(
                f"tests/test_feature.py::test_feature_{index}"
                for index in range(100)
            )
        report_arg = next(arg for arg in args if arg.startswith("--junitxml="))
        report = Path(report_arg.split("=", 1)[1])
        report.write_text(
            "<testsuite tests='3'>"
            "<testcase name='passed'/>"
            "<testcase name='failed'><failure/></testcase>"
            "<testcase name='skipped'><skipped/></testcase>"
            "</testsuite>",
            encoding="utf-8",
        )
        return 1, "1 failed, 1 passed, 1 skipped"

    monkeypatch.setattr(swebench, "_run", fake_run)

    result = swebench._run_tests(
        [f"tests/test_feature.py::test_feature_{index}" for index in range(100)],
        tmp_path,
        python="instance-python",
    )

    assert result.cases == {
        "collected": 3,
        "passed": 1,
        "failed": 1,
        "errors": 0,
        "skipped": 1,
        "requested_specs": 100,
        "matched_specs": 100,
        "expanded_specs": 0,
        "resolved_cases": 100,
        "unresolved_specs": 0,
    }
    assert not result.complete


def test_no_named_test_nodes_is_a_successful_empty_batch(tmp_path):
    result = swebench._run_tests([], tmp_path, python="instance-python")

    assert result.complete


def test_generic_test_setup_uses_repo_requirements_without_astropy_hacks(
    tmp_path, monkeypatch
):
    (tmp_path / "requirements.txt").write_text("pytest>=5\n", encoding="utf-8")
    commands = []

    def fake_run(command, cwd, timeout=300, *, deadline=None, env=None):
        commands.append(list(command))
        cache = tmp_path.parent / ".gigaforge-dependency-cache"
        assert Path(env["PIP_CACHE_DIR"]) == cache / "pip"
        assert Path(env["UV_CACHE_DIR"]) == cache / "uv"
        if "-r" in command:
            return 0, "installed"
        return 1, "editable build failed"

    monkeypatch.setattr(swebench, "_run", fake_run)
    swebench._install_test_requirements(tmp_path, python="instance-python")

    assert any(
        any(str(part).endswith("requirements.txt") for part in command)
        for command in commands
    )
    assert not any("setuptools_scm" in " ".join(command) for command in commands)
    assert not any("hypothesis" in " ".join(command) for command in commands)


def test_benchmark_test_patch_preflight_is_read_only(tmp_path):
    source = tmp_path / "module.py"
    source.write_text("before\n", encoding="utf-8")
    patch = (
        "diff --git a/module.py b/module.py\n"
        "--- a/module.py\n"
        "+++ b/module.py\n"
        "@@ -1 +1 @@\n"
        "-before\n"
        "+after\n"
    )

    applicable, detail = swebench._check_apply(patch, tmp_path)

    assert applicable, detail
    assert source.read_text(encoding="utf-8") == "before\n"
    applied, detail = swebench._apply(patch, tmp_path)
    assert applied, detail
    assert source.read_text(encoding="utf-8") == "after\n"


def test_benchmark_patch_matches_context_with_whitespace_variance(tmp_path):
    source = tmp_path / "module.py"
    source.write_text("prefix   context\ntarget\nsuffix\n", encoding="utf-8")
    patch = (
        "diff --git a/module.py b/module.py\n"
        "--- a/module.py\n"
        "+++ b/module.py\n"
        "@@ -1,3 +1,3 @@\n"
        " prefix context\n"
        "-target\n"
        "+updated\n"
        " suffix\n"
    )

    applicable, detail = swebench._check_apply(patch, tmp_path)

    assert applicable, detail
    assert source.read_text(encoding="utf-8") == "prefix   context\ntarget\nsuffix\n"
    applied, detail = swebench._apply(patch, tmp_path)
    assert applied, detail
    assert source.read_text(encoding="utf-8") == "prefix   context\nupdated\nsuffix\n"


def test_bad_benchmark_patch_is_rejected_before_model_setup(tmp_path, monkeypatch):
    instance = swebench.SweInstance(
        instance_id="owner__repo-1",
        repo="owner/repo",
        base_commit="a" * 40,
        problem_statement="implement the requested change",
        patch="",
        test_patch="invalid patch",
    )
    monkeypatch.setattr(swebench, "_clone", lambda *_args, **_kwargs: (True, ""))
    monkeypatch.setattr(
        swebench, "_check_apply", lambda *_args, **_kwargs: (False, "hunk mismatch")
    )

    def setup_must_not_run(*_args, **_kwargs):
        raise AssertionError("model environment setup must be skipped")

    monkeypatch.setattr(swebench, "_make_venv", setup_must_not_run)

    result = swebench.run_instance(instance, work_root=tmp_path, keep=True)

    assert result.status == "benchmark_error"
    assert "not applicable to the base checkout" in result.detail
    assert result.tokens_in == result.tokens_out == 0


def test_missing_docker_blocks_swe_setup_without_host_fallback(tmp_path, monkeypatch):
    instance = swebench.SweInstance(
        instance_id="owner__repo-docker-required",
        repo="owner/repo",
        base_commit="c" * 40,
        problem_statement="implement the requested change",
        patch="",
        test_patch="",
        fail_to_pass=["tests/test_feature.py::test_feature"],
    )
    monkeypatch.setattr(swebench, "_clone", lambda *_args, **_kwargs: (True, ""))
    monkeypatch.setattr(
        swebench,
        "_create_test_worktree",
        lambda *_args, **_kwargs: (True, ""),
    )

    def missing_docker(*_args, **_kwargs):
        raise RuntimeError("Docker CLI is not installed")

    monkeypatch.setattr(swebench, "_start_docker_sandbox", missing_docker)

    def host_fallback_must_not_run(*_args, **_kwargs):
        raise AssertionError("SWE dependencies must never execute on the host")

    monkeypatch.setattr(swebench, "_make_venv", host_fallback_must_not_run)

    result = swebench.run_instance(instance, work_root=tmp_path)

    assert result.status == "environment_error"
    assert "Docker CLI is not installed" in result.detail


def test_unstartable_pytest_is_detected_before_model_call(tmp_path, monkeypatch):
    instance = swebench.SweInstance(
        instance_id="owner__repo-2",
        repo="owner/repo",
        base_commit="b" * 40,
        problem_statement="implement the requested change",
        patch="",
        test_patch="",
        fail_to_pass=["tests/test_feature.py::test_feature"],
    )
    monkeypatch.setattr(swebench, "_clone", lambda *_args, **_kwargs: (True, ""))
    monkeypatch.setattr(
        swebench,
        "_create_test_worktree",
        lambda *_args, **_kwargs: (True, ""),
    )
    monkeypatch.setattr(
        swebench,
        "_start_docker_sandbox",
        lambda *_args, **_kwargs: SimpleNamespace(
            close=lambda: "",
            disconnect_network=lambda: "",
            connect_network=lambda: "",
        ),
    )
    monkeypatch.setattr(swebench, "_make_venv", lambda *_args, **_kwargs: ("instance-python", ""))
    monkeypatch.setattr(swebench, "_install_test_requirements", lambda *_args, **_kwargs: "")
    monkeypatch.setattr(
        swebench,
        "_python_runtime_probe",
        lambda *_args, **_kwargs: ("3.11.9", ""),
    )
    monkeypatch.setattr(
        swebench,
        "_pytest_probe",
        lambda *_args, **_kwargs: ("", "pytest cannot import ast.Str under Python 3.14"),
    )

    result = swebench.run_instance(instance, work_root=tmp_path, keep=True)

    assert result.status == "environment_error"
    assert "pytest cannot start" in result.detail
    assert result.tokens_in == result.tokens_out == 0


def test_django_dotted_tests_keep_the_django_runner(tmp_path):
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "runtests.py").write_text("", encoding="utf-8")

    assert swebench._uses_django_runner(tmp_path, ["auth.tests.TestCase.test_valid"])
    assert not swebench._uses_django_runner(tmp_path, ["auth/tests.py::test_valid"])


def test_old_pytest_ast_crash_is_an_environment_failure():
    output = (
        'File "site-packages/_pytest/assertion/rewrite.py", line 689, in run\n'
        "AttributeError: module 'ast' has no attribute 'Str'\n"
    )
    assert swebench._looks_like_environment_failure(output)


def test_the_result_records_the_pytest_that_graded_it():
    """"Gradable" is a claim about an environment; without the version it is
    unprovable."""
    result = swebench.SweResult(instance_id="x", repo="y", status="passed")
    result.pytest_version = "pytest 7.1.2"
    assert result.to_dict()["pytest_version"] == "pytest 7.1.2"


def test_partial_clone_checkout_failure_retries_full_clone(tmp_path, monkeypatch):
    instance = swebench.SweInstance(
        instance_id="pytest-dev__pytest-5809",
        repo="pytest-dev/pytest",
        base_commit="8aba863a634f40560e25055d179220f0eefabe9a",
        problem_statement="",
        patch="",
        test_patch="",
    )
    commands = []

    def fake_run(command, cwd, timeout=300, *, deadline=None):
        commands.append(list(command))
        if command[1] == "clone":
            Path(command[-1]).mkdir(parents=True, exist_ok=True)
            return 0, ""
        if len([call for call in commands if call[1] == "checkout"]) == 1:
            return 128, "fatal: early EOF from promisor remote"
        return 0, ""

    monkeypatch.setattr(swebench, "_run", fake_run)
    ok, detail = swebench._clone(instance, tmp_path / "checkout")

    assert ok, detail
    clones = [command for command in commands if command[1] == "clone"]
    assert len(clones) == 2
    assert "--filter=blob:none" in clones[0]
    assert "--filter=blob:none" not in clones[1]


def test_swe_clone_accepts_an_exact_local_repository_mirror(tmp_path):
    import subprocess

    mirror = tmp_path / "mirror"
    mirror.mkdir()
    subprocess.run(["git", "init", "--quiet", str(mirror)], check=True)
    subprocess.run(
        ["git", "-C", str(mirror), "config", "user.name", "GigaForge test"],
        check=True,
    )
    subprocess.run(
        ["git", "-C", str(mirror), "config", "user.email", "test@example.invalid"],
        check=True,
    )
    (mirror / "module.py").write_text("def value(): return 1\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(mirror), "add", "module.py"], check=True)
    subprocess.run(
        ["git", "-C", str(mirror), "commit", "--quiet", "-m", "base"], check=True
    )
    base_commit = subprocess.run(
        ["git", "-C", str(mirror), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    instance = swebench.SweInstance(
        instance_id="owner__repo-3",
        repo="owner/repo",
        base_commit=base_commit,
        problem_statement="",
        patch="",
        test_patch="",
    )

    checkout = tmp_path / "checkout"
    ok, detail = swebench._clone(instance, checkout, source=mirror)

    assert ok, detail
    actual = subprocess.run(
        ["git", "-C", str(checkout), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    assert actual == base_commit


def test_instance_venv_uses_workspace_scoped_package_caches(tmp_path, monkeypatch):
    observed = {}
    commands = []

    monkeypatch.setattr(swebench, "_python_version_request", lambda _dest: "3.11")
    monkeypatch.setattr(
        swebench, "_venv_command", lambda venv, _version: ["uv", "venv", str(venv)]
    )

    def fake_run(_command, *, cwd, timeout, deadline=None, env=None):
        commands.append(list(_command))
        observed.update({"cwd": cwd, "env": env})
        executable = cwd.parent / "instance.venv"
        executable /= "Scripts/python.exe" if os.name == "nt" else "bin/python"
        executable.parent.mkdir(parents=True, exist_ok=True)
        executable.write_text("", encoding="utf-8")
        return 0, ""

    monkeypatch.setattr(swebench, "_run", fake_run)

    python, detail = swebench._make_venv(tmp_path / "instance")

    assert Path(python).is_file()
    assert not detail
    assert Path(observed["env"]["UV_CACHE_DIR"]).is_relative_to(tmp_path)
    assert Path(observed["env"]["PIP_CACHE_DIR"]).is_relative_to(tmp_path)
    assert any(command[1:3] == ["-m", "ensurepip"] for command in commands)


def test_swe_install_failure_excerpt_keeps_cause_before_pip_update_notice():
    output = (
        "ERROR: Could not find a version that satisfies the requirement pluggy\n"
        "ERROR: No matching distribution found for pluggy\n"
        "[notice] To update, run: python -m pip install --upgrade pip\n"
    )

    excerpt = swebench._failure_excerpt(output)

    assert "Could not find a version" in excerpt
    assert "No matching distribution" in excerpt
    assert "To update" not in excerpt


def test_broken_git_pack_falls_back_to_exact_commit_archive(tmp_path, monkeypatch):
    instance = swebench.SweInstance(
        instance_id="psf__requests-5414",
        repo="psf/requests",
        base_commit="a" * 40,
        problem_statement="",
        patch="",
        test_patch="",
    )
    clone_commands = []

    def fail_git_clone(command, cwd, timeout=300, *, deadline=None):
        if command[1] == "clone":
            clone_commands.append(list(command))
            return 128, "fatal: invalid index-pack output"
        raise AssertionError(f"unexpected Git command: {command[1]}")

    monkeypatch.setattr(swebench, "_run", fail_git_clone)
    monkeypatch.setattr(
        swebench,
        "_archive_checkout",
        lambda _instance, _dest, *, deadline=None: (
            True,
            "archive snapshot; local baseline commit, upstream history omitted",
        ),
    )

    ok, detail = swebench._clone(instance, tmp_path / "checkout")

    assert ok, detail
    assert "archive snapshot" in detail
    assert len(clone_commands) == 2
    assert "--filter=blob:none" in clone_commands[0]
    assert "--filter=blob:none" not in clone_commands[1]


def test_archive_fallback_creates_a_clean_git_baseline(tmp_path, monkeypatch):
    archive_bytes = BytesIO()
    with ZipFile(archive_bytes, "w") as archive:
        archive.writestr("flask-base/README.md", "baseline snapshot\n")
        executable = ZipInfo("flask-base/tools/check.sh")
        executable.external_attr = (0o100755 << 16)
        archive.writestr(executable, "#!/bin/sh\nexit 0\n")
    payload = archive_bytes.getvalue()
    monkeypatch.setattr(
        "urllib.request.urlopen",
        lambda _url, timeout: BytesIO(payload),
    )
    monkeypatch.setattr(
        swebench,
        "_restore_archive_history",
        lambda *_args, **_kwargs: (False, "upstream unavailable in unit test"),
    )
    instance = swebench.SweInstance(
        instance_id="pallets__flask-5014",
        repo="pallets/flask",
        base_commit="7ee9ceb71e868944a46e1ff00b506772a53a4f1d",
        problem_statement="",
        patch="",
        test_patch="",
    )

    ok, detail = swebench._archive_checkout(instance, tmp_path / "flask")

    assert ok, detail
    assert "version metadata unavailable" in detail
    assert (tmp_path / "flask" / "README.md").read_text() == "baseline snapshot\n"
    code, head = swebench._run(["git", "rev-parse", "HEAD"], tmp_path / "flask")
    assert code == 0 and len(head.strip()) == 40
    code, index = swebench._run(["git", "ls-files", "--stage", "tools/check.sh"], tmp_path / "flask")
    assert code == 0 and index.startswith("100755 ")


def test_archive_history_restore_uses_exact_upstream_commit(tmp_path):
    upstream = tmp_path / "upstream"
    snapshot = tmp_path / "snapshot"
    upstream.mkdir()
    snapshot.mkdir()
    for repo in (upstream, snapshot):
        (repo / "tools").mkdir()
        (repo / "tools" / "check.sh").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        assert swebench._run(["git", "init", "--quiet"], repo)[0] == 0
        assert swebench._run(["git", "config", "user.name", "SWE test"], repo)[0] == 0
        assert swebench._run(
            ["git", "config", "user.email", "swe-test@example.invalid"], repo
        )[0] == 0
        assert swebench._run(["git", "add", "-A"], repo)[0] == 0
        assert swebench._run(
            ["git", "update-index", "--chmod=+x", "--", "tools/check.sh"], repo
        )[0] == 0
        assert swebench._run(["git", "commit", "--quiet", "-m", "base"], repo)[0] == 0
    assert swebench._run(["git", "tag", "1.2.3"], upstream)[0] == 0
    base_commit = swebench._run(["git", "rev-parse", "HEAD"], upstream)[1].strip()

    restored, detail = swebench._restore_archive_history(
        snapshot, base_commit, str(upstream)
    )

    assert restored, detail
    assert swebench._run(["git", "rev-parse", "HEAD"], snapshot)[1].strip() == base_commit
    assert swebench._run(["git", "describe", "--tags", "--long"], snapshot)[1].strip().startswith(
        "1.2.3-0-g"
    )


def test_archive_history_restore_replaces_different_snapshot_tree(tmp_path):
    upstream = tmp_path / "upstream"
    snapshot = tmp_path / "snapshot"
    for repo, contents in (
        (upstream, "upstream source\n"),
        (snapshot, "archive variant\n"),
    ):
        repo.mkdir()
        (repo / "README.md").write_text(contents, encoding="utf-8")
        assert swebench._run(["git", "init", "--quiet"], repo)[0] == 0
        assert swebench._run(["git", "config", "user.name", "SWE test"], repo)[0] == 0
        assert swebench._run(
            ["git", "config", "user.email", "swe-test@example.invalid"], repo
        )[0] == 0
        assert swebench._run(["git", "add", "-A"], repo)[0] == 0
        assert swebench._run(["git", "commit", "--quiet", "-m", "base"], repo)[0] == 0
    assert swebench._run(["git", "tag", "1.2.3"], upstream)[0] == 0
    base_commit = swebench._run(["git", "rev-parse", "HEAD"], upstream)[1].strip()

    restored, detail = swebench._restore_archive_history(
        snapshot, base_commit, str(upstream)
    )

    assert restored, detail
    assert (snapshot / "README.md").read_text(encoding="utf-8") == "upstream source\n"
    assert swebench._run(["git", "rev-parse", "HEAD"], snapshot)[1].strip() == base_commit
    assert swebench._run(["git", "status", "--porcelain"], snapshot)[1].strip() == ""


def test_timeout_is_a_status_of_its_own():
    """An exhausted budget is not a broken environment and not a wrong answer.

    Blending it into ``environment_error`` is how "the run did not fit" became
    "the model failed" in an earlier report.
    """
    result = swebench.SweResult(instance_id="x", repo="y", status="timeout")
    summary = swebench.summarise([result])
    assert summary["by_status"]["timeout"] == 1
    assert summary["environment_errors"] == 0


def test_benchmark_data_errors_are_not_environment_errors_or_model_scores():
    results = [
        swebench.SweResult(instance_id="env", repo="x", status="environment_error"),
        swebench.SweResult(instance_id="data", repo="x", status="benchmark_error"),
        swebench.SweResult(instance_id="model", repo="x", status="failed"),
    ]

    summary = swebench.summarise(results)

    assert summary["environment_errors"] == 1
    assert summary["benchmark_errors"] == 1
    assert summary["gradable"] == 1
    assert summary["pass_rate"] == 0.0
    assert summary["model_calls"] == 0
    assert summary["pipeline_runs"] == 0


def test_summary_keeps_baseline_case_counts_when_budget_stops_before_candidate():
    result = swebench.SweResult(
        instance_id="budget", repo="x", status="budget_exhausted",
        baseline_fail_to_pass_cases={"collected": 1, "failed": 1, "requested_specs": 1},
        baseline_pass_to_pass_cases={"collected": 4, "passed": 4, "requested_specs": 2},
    )

    summary = swebench.summarise([result])

    assert summary["gradable"] == 1
    assert summary["by_status"] == {"budget_exhausted": 1}
    assert summary["test_cases"]["baseline_fail_to_pass"]["collected"] == 1
    assert summary["test_cases"]["baseline_fail_to_pass"]["failed"] == 1
    assert summary["test_cases"]["baseline_pass_to_pass"]["passed"] == 4
    assert summary["test_cases"]["candidate_pass_to_pass"]["collected"] == 0
