"""Benchmark harness — runs the pipeline against a set of task fixtures.

Gives GigaForge a MEASURABLE score (reviewer ask #3): for each task fixture,
run the pipeline with a (deterministic) FakeGigaClient, record {task, success,
llm_calls, tokens, latency, cache_hit, method}, and emit a SWE-bench-style
report (pass/fail + token cost per task).

The bench is DETERMINISTIC + FREE (no real API calls): the FakeGigaClient
returns canned responses; the L0 index, slicer, validator, sandbox, cache,
metrics, tracer, budgets, router are all real. This is the same wiring the
e2e tests use.

API:
    runner = BenchRunner()
    results: list[BenchResult] = runner.run_all()
    report: str = bench_report(results)

Each runner without an explicit ``work_root`` gets an isolated scratch root.
Callers that provide a root are responsible for not sharing it concurrently.

Doctrine:
- Context is budget. The bench records tokens per task (from the metrics DB).
- Diff is contract. Each task has an expected_diff + a test that must pass
  after the diff is applied.
- Metrics is control. The bench report IS the metric.
"""
from __future__ import annotations

import json as _json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any

from gigaforge.bench.report import bench_report  # re-export
from gigaforge.client.giga_client import ChatResult
from gigaforge.harness.generation import _SECTION_CATALOGUE

__all__ = ["BenchRunner", "BenchResult", "bench_report", "TASKS"]


class _NoTestCommand(Exception):
    """A fixture with no test command: its acceptance is the artifact check."""


@dataclass(frozen=True)
class _TestOutcome:
    passed: bool
    summary: str


# --- Task fixtures ---------------------------------------------------------


@dataclass(frozen=True)
class TaskFixture:
    """One benchmark task.

    Fields:
        name: short identifier (kebab-case).
        repo_files: {relative_path: source_text} — the initial repo state.
        task: natural-language task description.
        target_function: the symbol the pipeline should edit.
        target_file: repo-relative path of the file.
        plan_response: canned JSON for the Planner (Lite).
        code_responses: canned diff list for the Coder (Pro).
        review_responses: canned JSON list for the Reviewer (Lite).
        test_command: pytest invocation (list of args) — must pass after apply.
        expected_diff_substring: a substring that MUST appear in the applied
            diff (sanity check that the canned diff is correct).
        test_args: pytest args passed to the pipeline's sandbox.run_tests.
    """

    name: str
    repo_files: dict[str, str]
    task: str
    target_function: str
    target_file: str
    plan_response: str
    code_responses: list[str]
    review_responses: list[str]
    test_command: list[str]
    expected_diff_substring: str
    test_args: list[str] = field(default_factory=list)
    #: Canned answers for the sectional page path, keyed by section kind.
    #:
    #: A page task cannot use ``code_responses``: the sections are generated
    #: CONCURRENTLY, so a positional list would hand the hero's answer to the
    #: footer depending on which thread won.  Keying by kind makes the fixture
    #: deterministic regardless of scheduling — which is the whole point of a
    #: bench.
    section_responses: dict[str, str] = field(default_factory=dict)
    #: What the finished artifact must contain, checked on the file the run
    #: wrote.  This is the HTML analogue of ``test_command``: a page has no
    #: tests, so its acceptance is a set of structural facts.
    artifact_must_contain: tuple[str, ...] = ()
    #: Minimum size of the written artifact, in bytes.
    artifact_min_bytes: int = 0
    #: Canned prose answers, keyed by phase, for the text-product classes
    #: (``answer``, ``analysis``, ``document``).
    #:
    #: **Why a separate field.**  A text product has no diff, so
    #: ``code_responses`` cannot express it: the pipeline asks the episode to
    #: gather and then one clean call to write.  Without this the bench had five
    #: fixtures and every one of them was a patch or a page — the two classes the
    #: review named as "held up by crutches around the patch" were the two the
    #: bench could not measure at all.
    text_responses: dict[str, str] = field(default_factory=dict)
    #: Section bodies for the document pipeline, keyed by section title.
    #:
    #: **Why keyed by title and not by position.**  The document pipeline asks
    #: for one section per call, and the prompt names the section
    #: (``Write the section 'Intake' of the document ...``).  A positional list
    #: would hand the wrong body to a section as soon as the plan's order
    #: changed, and the bench would then measure the fixture's ordering rather
    #: than the pipeline's assembly.
    document_sections: dict[str, str] = field(default_factory=dict)
    #: What the finished text must contain.  The text analogue of
    #: ``artifact_must_contain``: a document has no tests, so its acceptance is a
    #: set of facts about the prose.
    text_must_contain: tuple[str, ...] = ()
    #: Minimum length of the produced text, in characters.
    text_min_chars: int = 0


# --- Task #1: classic validate_email fix (mirrors the toy repo) ------------

_TASK1_SOURCE = '''"""Toy math utilities for the GigaForge benchmark."""

import re


def add(a: int, b: int) -> int:
    """Add two integers."""
    return a + b


_EMAIL_RE = re.compile(r"^[a-z0-9]+@[a-z0-9]+\\.[a-z]{2,}$")


def validate_email(email: str) -> bool:
    """Return True iff *email* looks like a standard address.

    Buggy: rejects short TLDs like '.z'.
    """
    return bool(_EMAIL_RE.match(email))


def register_user(email: str) -> str:
    """Register a new user."""
    if not validate_email(email):
        raise ValueError(f"invalid email: {email!r}")
    return f"registered:{email}"
'''

_TASK1_TEST = '''"""Tests for math_utils — assert validate_email accepts short TLDs."""

from math_utils import validate_email


def test_short_tld():
    assert validate_email("x@y.z") is True


def test_normal_email():
    assert validate_email("foo@bar.com") is True


def test_invalid_email():
    assert validate_email("not-an-email") is False
'''

_TASK1_DIFF = '''--- a/math_utils.py
+++ b/math_utils.py
@@ -23,8 +23,3 @@
 def validate_email(email: str) -> bool:
-    """Return True iff *email* looks like a standard address.
-
-    Buggy: rejects short TLDs like '.z'.
-    """
-    return bool(_EMAIL_RE.match(email))
+    """Validate."""
+    return bool(re.match(r"^[a-z0-9]+@[a-z0-9]+\\.[a-z]+$", email))
'''


_TASK1_PLAN = _json.dumps(
    {"steps": [{"tool": "edit_function", "args": {"name": "validate_email"}, "done": False}]}
)
_TASK1_REVIEW_OK = _json.dumps({"verdict": "ok", "issues": []})


TASK1 = TaskFixture(
    name="toy-validate-email",
    repo_files={
        "math_utils.py": _TASK1_SOURCE,
        "tests/__init__.py": "",
        "tests/test_math_utils.py": _TASK1_TEST,
    },
    task="Fix validate_email to accept standard emails like x@y.z",
    target_function="validate_email",
    target_file="math_utils.py",
    plan_response=_TASK1_PLAN,
    code_responses=[_TASK1_DIFF],
    review_responses=[_TASK1_REVIEW_OK],
    test_command=[sys.executable, "-m", "pytest", "-q", "tests/"],
    expected_diff_substring="[a-z]+",
    test_args=["-q", "tests/"],
)


# --- Task #2: simple add() fix (off-by-one) --------------------------------

_TASK2_SOURCE = '''"""Simple arithmetic utilities."""

def add(a: int, b: int) -> int:
    """Add two integers. BUGGY: returns a - b instead of a + b."""
    return a - b


def sub(a: int, b: int) -> int:
    """Subtract b from a."""
    return a - b
'''

_TASK2_TEST = '''from math_utils import add


def test_add():
    assert add(2, 3) == 5


def test_add_zero():
    assert add(0, 0) == 0
'''

_TASK2_DIFF = '''--- a/math_utils.py
+++ b/math_utils.py
@@ -1,4 +1,4 @@
 def add(a: int, b: int) -> int:
-    """Add two integers. BUGGY: returns a - b instead of a + b."""
-    return a - b
+    """Add two integers."""
+    return a + b
'''

_TASK2_PLAN = _json.dumps(
    {"steps": [{"tool": "edit_function", "args": {"name": "add"}, "done": False}]}
)

TASK2 = TaskFixture(
    name="toy-add-fix",
    repo_files={
        "math_utils.py": _TASK2_SOURCE,
        "tests/__init__.py": "",
        "tests/test_math_utils.py": _TASK2_TEST,
    },
    task="Fix the add function so it returns a + b (currently returns a - b).",
    target_function="add",
    target_file="math_utils.py",
    plan_response=_TASK2_PLAN,
    code_responses=[_TASK2_DIFF],
    review_responses=[_TASK1_REVIEW_OK],
    test_command=[sys.executable, "-m", "pytest", "-q", "tests/"],
    expected_diff_substring="a + b",
    test_args=["-q", "tests/"],
)


# --- Task #3: rename-internal-only (no signature change) -------------------

_TASK3_SOURCE = '''"""A function with a misleading internal variable name."""

def calculate_total(price: float, qty: int) -> float:
    """Return the total price for `qty` items at `price` each.

    BUGGY: the internal variable is named 'discount' but it's actually the
    total. Rename it to 'total' for clarity (no behavior change).
    """
    discount = price * qty
    return discount
'''

_TASK3_TEST = '''from math_utils import calculate_total


def test_total():
    assert calculate_total(10.0, 3) == 30.0


def test_zero():
    assert calculate_total(0.0, 5) == 0.0
'''

_TASK3_DIFF = '''--- a/math_utils.py
+++ b/math_utils.py
@@ -3,5 +3,5 @@
     total price for `qty` items at `price` each.

     BUGGY: the internal variable is named 'discount' but it's actually the
     total. Rename it to 'total' for clarity (no behavior change).
     """
-    discount = price * qty
-    return discount
+    total = price * qty
+    return total
'''

_TASK3_PLAN = _json.dumps(
    {"steps": [{"tool": "edit_function", "args": {"name": "calculate_total"}, "done": False}]}
)

TASK3 = TaskFixture(
    name="toy-rename-internal",
    repo_files={
        "math_utils.py": _TASK3_SOURCE,
        "tests/__init__.py": "",
        "tests/test_math_utils.py": _TASK3_TEST,
    },
    task="Rename the internal variable 'discount' to 'total' for clarity.",
    target_function="calculate_total",
    target_file="math_utils.py",
    plan_response=_TASK3_PLAN,
    code_responses=[_TASK3_DIFF],
    review_responses=[_TASK1_REVIEW_OK],
    test_command=[sys.executable, "-m", "pytest", "-q", "tests/"],
    expected_diff_substring="total = price * qty",
    test_args=["-q", "tests/"],
)


# --- Task #4: too-restrictive regex fix (mirror of #1 but different shape) --

_TASK4_SOURCE = '''"""Username validation."""

import re

_USERNAME_RE = re.compile(r"^[a-z]{5,}$")


def validate_username(name: str) -> bool:
    """Return True iff name is a valid username.

    BUGGY: requires 5+ lowercase chars; rejects 'abc' (3 chars).
    Fix: accept 3+ chars.
    """
    return bool(_USERNAME_RE.match(name))
'''

_TASK4_TEST = '''from math_utils import validate_username


def test_short():
    assert validate_username("abc") is True


def test_long():
    assert validate_username("abcdef") is True
'''

_TASK4_DIFF = '''--- a/math_utils.py
+++ b/math_utils.py
@@ -3,8 +3,3 @@
 def validate_username(name: str) -> bool:
-    """Return True iff name is a valid username.
-
-    BUGGY: requires 5+ lowercase chars; rejects 'abc' (3 chars).
-    Fix: accept 3+ chars.
-    """
-    return bool(_USERNAME_RE.match(name))
+    """Validate."""
+    return bool(re.match(r"^[a-z]{3,}$", name))
'''

_TASK4_PLAN = _json.dumps(
    {"steps": [{"tool": "edit_function", "args": {"name": "validate_username"}, "done": False}]}
)

TASK4 = TaskFixture(
    name="toy-validate-username",
    repo_files={
        "math_utils.py": _TASK4_SOURCE,
        "tests/__init__.py": "",
        "tests/test_math_utils.py": _TASK4_TEST,
    },
    task="Fix validate_username to accept 3+ char usernames.",
    target_function="validate_username",
    target_file="math_utils.py",
    plan_response=_TASK4_PLAN,
    code_responses=[_TASK4_DIFF],
    review_responses=[_TASK1_REVIEW_OK],
    test_command=[sys.executable, "-m", "pytest", "-q", "tests/"],
    expected_diff_substring="[a-z]{3,}",
    test_args=["-q", "tests/"],
)


# The default task set — the bench runner uses this if no explicit list is passed.
# (Defined after TASK5, below.)


# --- Task #5: a page, not a diff ------------------------------------------
#
# The bench had four tasks and every one of them was a Python bug fix.  So the
# bench could not see the artifact path at all: the sectional generation, the
# plan-derived contract, the HTML repair, the render check — none of it was
# measured, and a regression that broke page generation outright would have
# left the bench green.  A benchmark that only covers the path you already
# trust is a regression test for the past, not a measurement of the product.
#
# This fixture is the HTML analogue of the others: the run is asked for a page,
# the fake provider answers per section, and acceptance is a set of structural
# facts about the file the run wrote.

_TASK5_HERO = (
    '<section class="hero">'
    "<h1>GigaForge</h1>"
    "<p>A harness that plans, acts and verifies its own work. It does not "
    "answer in a chat window and call that a job done: it reads the repository, "
    "writes the files, runs the tests and checks the artifact it produced "
    "before it reports success.</p>"
    "</section>"
)

_TASK5_FEATURES = (
    '<section class="features">'
    '<div class="feature-grid">'
    '<div class="feature-card"><h3>Plan</h3><p>It turns a goal into an ordered '
    "set of steps, and the plan is a checklist the harness can check rather "
    "than a paragraph the model can drift away from.</p></div>"
    '<div class="feature-card"><h3>Act</h3><p>It edits the working tree, not a '
    "transcript. Every change is a diff that either applies or does not, and "
    "the harness knows which before it claims anything.</p></div>"
    '<div class="feature-card"><h3>Verify</h3><p>It checks the artifact it '
    "built: structure, palette, landmarks and the tests that must pass after "
    "the change. A run that cannot prove its work is a run that failed.</p></div>"
    "</div></section>"
)

_TASK5_FOOTER = (
    '<footer class="footer"><p>GigaForge — an agent harness that finishes the '
    "job and shows its evidence.</p></footer>"
)

TASK5 = TaskFixture(
    name="page-cyberpunk-landing",
    repo_files={"README.md": "# demo repo\n"},
    task=(
        "Create a single-file index.html: a cyberpunk landing page about the "
        "GigaForge agent harness, with a hero, a feature grid and a footer, "
        "using cyan and magenta."
    ),
    target_function="",
    target_file="",
    plan_response=_json.dumps(
        {"steps": [{"tool": "read_structure", "args": {"path": "index.html"}}]}
    ),
    code_responses=[],
    review_responses=[_TASK1_REVIEW_OK],
    test_command=[],
    expected_diff_substring="index.html",
    section_responses={
        "hero": _TASK5_HERO,
        "features": _TASK5_FEATURES,
        "footer": _TASK5_FOOTER,
    },
    artifact_must_contain=(
        "<!DOCTYPE html",
        "<h1",
        "feature-card",
        "<footer",
        "cyan",
    ),
    artifact_min_bytes=1200,
)


# --- Task #6: analysis — a diagnosis, not a patch --------------------------
#
# The review's finding: three of the four everyday task classes were held up by
# crutches around the patch, and the bench could not measure any of them.  This
# fixture is the analysis class: the correct output is a *diagnosis*, and the
# file must be left alone.  A harness that "fixes" it has failed the task.
_TASK6_SOURCE = (
    "def mul(a, b):\n"
    "    \"\"\"Multiply two numbers.\"\"\"\n"
    "    return a + b\n"
)

TASK6 = TaskFixture(
    name="analysis-bug-diagnosis",
    repo_files={"calc.py": _TASK6_SOURCE, "README.md": "# calc\n"},
    task=(
        "Analyse calc.py and explain what is wrong with mul. Do not change any "
        "file; the answer is the diagnosis."
    ),
    target_function="mul",
    target_file="calc.py",
    plan_response=_json.dumps({"steps": []}),
    code_responses=[],
    review_responses=[_TASK1_REVIEW_OK],
    test_command=[],
    expected_diff_substring="",
    text_responses={
        "summarize": (
            "`mul(a, b)` returns `a + b`, so it adds instead of multiplying. "
            "Every caller that expects a product gets a sum: `mul(3, 4)` returns "
            "7 rather than 12. The fix is to return `a * b`."
        ),
    },
    text_must_contain=("a + b", "a * b"),
    text_min_chars=80,
)


# --- Task #7: document — prose is the product ------------------------------
#
# The document class: the deliverable is a written document, not a diff.  The
# fixture checks the prose has the sections the goal asked for and does not
# describe itself ("this section provides an overview of..."), which is the
# template failure the live runs caught.
_TASK7_DOC = """# GigaForge: how a run works

## Intake
The goal is classified before any model is called. A page goal, a patch goal, a
question and a document take different paths, and the classifier decides which
one from the goal text alone.

## Plan
The planner produces steps. A step that names a tool the harness does not have
is dropped, and a plan with no executable step is legal for a read-only task.

## Act
The executor writes a diff, a page section, or a reply. The shape is chosen by
the task class, not by the model.

## Verify
The artifact is checked against the goal: structure for a page, tests for a
patch, citations for an answer. A run that cannot prove its work has failed.
"""

TASK7 = TaskFixture(
    name="document-how-it-works",
    repo_files={"README.md": "# demo repo\n"},
    task=(
        "Write a short document explaining how a GigaForge run works, with "
        "sections for intake, plan, act and verify."
    ),
    target_function="",
    target_file="",
    plan_response=_json.dumps({"steps": []}),
    code_responses=[],
    review_responses=[_TASK1_REVIEW_OK],
    test_command=[],
    expected_diff_substring="",
    text_responses={"summarize": _TASK7_DOC},
    document_sections={
        "Intake": (
            "The goal is classified before any model is called. A page goal, a "
            "patch goal, a question and a document take different paths, and the "
            "classifier decides which one from the goal text alone. The verdict "
            "carries its evidence, so the ledger can show why a path was chosen "
            "instead of asserting it."
        ),
        "Plan": (
            "The planner produces steps. A step that names a tool the harness does "
            "not have is dropped, and a plan with no executable step is legal for "
            "a read-only task. For a page the plan is its sections, which the "
            "harness decides rather than the model."
        ),
        "Act": (
            "The executor writes a diff, a page section, or a reply. The shape is "
            "chosen by the task class, not by the model. A document is written one "
            "section at a time, each against the facts gathered for it, so a "
            "section cannot pad itself with invented detail."
        ),
        "Verify": (
            "The artifact is checked against the goal: structure for a page, tests "
            "for a patch, citations for an answer, and a placeholder check for a "
            "document. A run that cannot prove its work has failed, and the "
            "failure names the check that refused it."
        ),
    },
    text_must_contain=("## Intake", "## Plan", "## Act", "## Verify"),
    text_min_chars=400,
)


# The default task set — the bench runner uses this if no explicit list is passed.
TASKS: list[TaskFixture] = [TASK1, TASK2, TASK3, TASK4, TASK5, TASK6, TASK7]


def _section_kind_from_prompt(prompt: str) -> str:
    """Which section a child prompt is asking for.

    ``section_prompt`` writes ``(kind: hero)`` into the instruction, so the
    fixture can answer by kind instead of by position.  Falls back to the first
    catalogue kind the prompt names, so a prompt reworded later still resolves.
    """
    match = re.search(r"\(kind:\s*([a-z_]+)\)", prompt)
    if match:
        return match.group(1)
    low = prompt.lower()
    for kind, triggers, _heading in _SECTION_CATALOGUE:
        if any(trigger in low for trigger in triggers):
            return kind
    return ""


# --- BenchFakeClient + LooserBudgetTracker ---------------------------------


class BenchFakeGigaClient:
    """A :class:`~gigaforge.providers.base.Provider` wired to a fixture's answers.

    The shape is the provider contract (``chat(messages, *, model=...)``), not the
    old client one, so the benchmark drives the *same* pipeline the application
    drives.  A benchmark that exercises a parallel code path measures that path,
    not the product.
    """

    def __init__(self, fixture: TaskFixture, *, metrics_sink: Any | None = None) -> None:
        self.chat_calls: list[dict[str, Any]] = []
        self._fixture = fixture
        self.metrics_sink = metrics_sink or (lambda r: None)
        self._react_calls = 0
        self._code_responses = list(fixture.code_responses)
        self._review_responses = list(fixture.review_responses)
        #: Real token accounting for the fake transport.
        #:
        #: The bench used to report ``tokens_in = 100 * llm_calls`` \u2014 a
        #: constant multiplied by a count.  That number could not move when the
        #: prompt grew, so a regression that doubled the context per call was
        #: invisible in the one report the bench exists to produce.  The fake
        #: client now measures the messages it was actually handed, which is the
        #: same 4-chars-per-token estimate the context guard uses.
        self.usage_in = 0
        self.usage_out = 0

    def capabilities(self) -> Any:
        from gigaforge.providers.base import ProviderCapabilities

        return ProviderCapabilities(streaming=False, function_calling=False,
                                    default_model="bench-fake")

    async def chat(
        self,
        messages: list[dict[str, Any]],
        *,
        model: str = "",
        phase: str = "unknown",
        task_id: str = "",
        **kwargs: Any,
    ) -> ChatResult:
        prompt = str(messages[-1].get("content", "")) if messages else ""
        if phase == "unknown":
            phase = _phase_from_prompt(prompt)
        self.chat_calls.append({"model": model, "phase": phase, **kwargs})
        # Measure the whole request, not just the last message: the growth the
        # bench must catch is the trajectory, and the trajectory is every
        # message before the last one.
        tokens_in = sum(len(str(m.get("content", "") or "")) for m in messages) // 4 + 4
        if phase == "react":
            self._react_calls += 1
            # A text product's executor IS the ReAct episode: its ``finish``
            # prose is the deliverable.  The fake used to answer every react
            # call with a plan, so a text fixture produced no text at all and
            # the bench reported "the run produced no text" — a bench defect
            # masquerading as a harness defect.  Measured: both text fixtures
            # failed for this reason and no product code was involved.
            if self._fixture.text_responses:
                body = {
                    "thought": "The answer is ready.",
                    "action": "finish",
                    "action_input": self._fixture.text_responses.get(
                        "summarize", ""
                    ),
                }
            elif self._react_calls == 1:
                body = {
                    "thought": "Locate the target before planning.",
                    "action": "grep",
                    "action_input": self._fixture.target_function or "demo repo",
                }
            else:
                try:
                    steps = _json.loads(self._fixture.plan_response).get("steps", [])
                except (TypeError, ValueError, AttributeError):
                    steps = []
                if not steps and not self._fixture.target_file:
                    steps = [{"tool": "write_file", "args": {"path": "index.html"}}]
                body = {
                    "thought": "The target is identified; hand the executor a concrete plan.",
                    "action": "finish",
                    "action_input": steps,
                }
            content = _json.dumps(body)
        elif phase == "plan":
            content = self._fixture.plan_response
        elif phase == "react":
            # The product plans through LangGraph ReAct. Reuse the fixture's
            # structured plan as a deterministic finish action so the bench
            # exercises that runtime instead of depending on a linear planner.
            content = _json.dumps(
                {
                    "thought": "Use the fixture plan.",
                    "action": "finish",
                    "action_input": self._fixture.plan_response,
                }
            )
        elif phase == "code" and self._fixture.section_responses:
            # The sectional page path: the prompt names the section kind, so the
            # answer is chosen by kind rather than by position.  Sections run
            # concurrently, and a positional list would hand the hero's answer
            # to the footer depending on which thread won.
            kind = _section_kind_from_prompt(prompt)
            content = self._fixture.section_responses.get(kind, "")
        elif phase == "code":
            content = (
                self._code_responses.pop(0)
                if self._code_responses
                else (self._fixture.code_responses[0] if self._fixture.code_responses else "")
            )
        elif phase == "review":
            content = (
                self._review_responses.pop(0)
                if self._review_responses
                else (self._fixture.review_responses[0] if self._fixture.review_responses
                      else _TASK1_REVIEW_OK)
            )
        elif phase == "research":
            # The document pipeline's gathering stage.  The fake returns a short
            # fact list: the point of the stage is that the writer is given
            # facts, and the bench checks the assembled document, not the list.
            content = "- the harness classifies the goal first\n- the plan is computed, not asked"
        elif phase == "document":
            # One section per call; the prompt names which one.
            match = re.search(r"Write the section '([^']+)'", prompt)
            title = match.group(1) if match else ""
            content = self._fixture.document_sections.get(title, "")
        elif phase in self._fixture.text_responses:
            # A text product: the fixture answers the writing phase directly.
            content = self._fixture.text_responses[phase]
        else:
            content = ""
        tokens_out = max(1, len(content) // 4)
        self.usage_in += tokens_in
        self.usage_out += tokens_out
        self.metrics_sink(
            {
                "ts": time.time(),
                "task_id": task_id,
                "phase": phase,
                "model": model,
                "tokens_in": tokens_in,
                "tokens_out": tokens_out,
                "estimated": True,
                "latency_ms": 1,
                "retries": 0,
                "ok": True,
                "cache_hit": False,
            }
        )
        return ChatResult(
            content=content,
            usage={
                "prompt_tokens": tokens_in,
                "completion_tokens": tokens_out,
                "total_tokens": tokens_in + tokens_out,
            },
            finish_reason="stop",
            estimated=True,
        )

    async def list_models(self) -> list[dict[str, Any]]:
        return [{"id": "bench-fake"}]

    async def aclose(self) -> None:
        return None


_PHASE_HINTS = (
    ("plan", ("декомпозиц", "разложи", "decompos", "step-by-step plan")),
    ("review", ("ревьюер", "reviewer", "конституц")),
    ("summarize", ("суммар", "summar", "итог")),
    # The document pipeline's two phases.  Without these the fake inferred
    # ``code`` for both, answered with an empty ``code_responses`` entry, and
    # the assembled document was four "No content was produced" placeholders —
    # the bench then reported a 273-char document and blamed the harness.
    # ``document`` is listed before the default so "Write the section 'X'"
    # resolves to the section writer rather than to the coder.
    ("document", ("write the section",)),
    ("research", ("list the concrete facts", "facts needed to write")),
)


def _phase_from_prompt(prompt: str) -> str:
    """Infer the phase when the caller did not label the call."""
    low = prompt.lower()
    for phase, hints in _PHASE_HINTS:
        if any(hint in low for hint in hints):
            return phase
    return "code"



#: Retained as a name for external scripts that imported it.  The V2 pipeline
#: enforces budgets through ``CoreConfig``, so the benchmark no longer needs a
#: special tracker — it runs the same caps the application runs.
LooserBudgetTracker = None


# --- BenchResult + Runner --------------------------------------------------


def _bench_tokens(provider: Any, name: str) -> int:
    """A token counter from whichever provider the runner was given.

    The fake keeps ``usage_in``/``usage_out`` on itself; the real client accounts
    per call and exposes nothing by those names.  Measured live, reading them
    directly failed all five tasks with "AttributeError: 'GigaClient' object has
    no attribute 'usage_in'" — after the work was done, so a live bench could
    never report a number.

    A missing counter reports 0 rather than raising: a missing *measurement* must
    not turn a successful task into a failed one, and a zero is visibly absent.
    """
    value = getattr(provider, name, None)
    if isinstance(value, int):
        return value
    if isinstance(value, (float,)):
        return int(value)
    return 0


@dataclass
class BenchResult:
    """One task's bench outcome."""

    name: str
    task: str
    success: bool
    cache_hit: bool
    llm_calls: int
    tokens_in: int
    tokens_out: int
    latency_s: float
    applied_files: list[str] = field(default_factory=list)
    diff_substring_found: bool = False
    tests_passed_after_apply: bool = False
    method: str = ""
    error: str = ""
    #: How many independent attempts this task was given (``--repeats``).
    attempts: int = 1
    #: How many of those attempts succeeded.  ``-1`` means "not measured" — a
    #: result built directly (a test, a single ad-hoc run) has no attempt count,
    #: and reporting 0 passes for a successful run would be a lie.
    passes: int = -1
    #: What this task cost, in micro-USD.  Tokens alone do not answer the
    #: question a budget owner asks: the same token count on a different model is
    #: a different bill, and the ladder's whole point is to move between models.
    cost_micros: int = 0
    #: Cache lookups and hits for this task.  A bare ``cache_hit`` bool says
    #: whether the LAST lookup hit; the rate says whether the cache works.
    cache_hits: int = 0
    cache_lookups: int = 0

    @property
    def cost_usd(self) -> float:
        return self.cost_micros / 1_000_000

    @property
    def cache_hit_rate(self) -> float:
        if self.cache_lookups <= 0:
            return 0.0
        return self.cache_hits / self.cache_lookups

    @property
    def pass_at_k(self) -> float:
        """Fraction of attempts that succeeded, 0..1.

        **Why this exists.**  A single run of a stochastic pipeline is a coin
        flip reported as a fact.  The bench said "5/5 passed" and that number
        could not distinguish a harness that works every time from one that
        works four times in five — and the difference is the whole question for
        a harness whose output comes from a model.

        ``pass@k`` here is the empirical pass rate over ``k`` independent
        attempts: ``passes / attempts``.  It is not the unbiased estimator from
        the Codex paper (that one needs ``n > k`` samples and a combinatorial
        correction); with ``k`` attempts and no extra samples the honest number
        is the observed rate, and calling it anything else would be a claim the
        data does not support.
        """
        if self.attempts <= 0:
            return 0.0
        if self.passes < 0:
            # Not measured: the honest answer is the single run's own outcome.
            return 1.0 if self.success else 0.0
        return self.passes / self.attempts

    def to_row(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "success": self.success,
            "cache_hit": self.cache_hit,
            "llm_calls": self.llm_calls,
            "tokens_in": self.tokens_in,
            "tokens_out": self.tokens_out,
            "tokens_total": self.tokens_in + self.tokens_out,
            "latency_s": round(self.latency_s, 3),
            "tests_passed": self.tests_passed_after_apply,
            "method": self.method,
            "attempts": self.attempts,
            "passes": self.passes,
            "pass_at_k": round(self.pass_at_k, 4),
            "cost_micros": self.cost_micros,
            "cost_usd": round(self.cost_usd, 6),
            "cache_hits": self.cache_hits,
            "cache_lookups": self.cache_lookups,
            "cache_hit_rate": round(self.cache_hit_rate, 4),
            "error": self.error[:200] if self.error else "",
        }


_FIXTURE_ENV = frozenset({
    "PATH", "PATHEXT", "SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "COMSPEC",
    "LANG", "LC_ALL", "LC_CTYPE", "TMP", "TEMP", "TMPDIR",
    # Preserve the curated regression gate's Python network guard and I/O settings.
    "PYTHONPATH", "PYTHONUTF8", "PYTHONNOUSERSITE", "PYTEST_DISABLE_PLUGIN_AUTOLOAD",
    "GIT_ALLOW_PROTOCOL", "PIP_NO_INDEX", "UV_OFFLINE",
})


def _fixture_env(home: Path) -> dict[str, str]:
    """Do not directly inherit credential or app configuration variables.

    This is environment hygiene for trusted fixtures, not a process sandbox.
    """
    home.mkdir(exist_ok=True)
    env = {key: value for key, value in os.environ.items() if key.upper() in _FIXTURE_ENV}
    env.update(HOME=str(home), USERPROFILE=str(home), GIT_CONFIG_NOSYSTEM="1",
               GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0")
    return env


def _validate_fixture(fixture: TaskFixture) -> None:
    if re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,95}", fixture.name) is None:
        raise ValueError("invalid benchmark fixture name")
    win_name = PureWindowsPath(fixture.name)
    if getattr(os.path, "isreserved", lambda _: win_name.is_reserved())(fixture.name):
        raise ValueError("reserved benchmark fixture name")
    for path in fixture.repo_files:
        portable = PurePosixPath(path)
        windows = PureWindowsPath(path)
        if (
            not portable.parts or portable.is_absolute() or windows.anchor
            or "\\" in path or ".." in portable.parts
            or any(part.casefold() == ".git" for part in portable.parts)
            or any(
                any(ord(char) < 32 or char in '<>:"|?*' for char in part)
                or part.endswith((".", " "))
                or getattr(os.path, "isreserved", lambda name: PureWindowsPath(name).is_reserved())(part)
                for part in portable.parts
            )
        ):
            raise ValueError("invalid benchmark fixture path")



def _safe_rmtree(path: Path) -> None:
    if not path.exists():
        return
    import os
    import stat

    def _onerror(func, p, excinfo):
        try:
            os.chmod(p, stat.S_IWRITE)
            func(p)
        except Exception:
            pass

    try:
        shutil.rmtree(path, onerror=_onerror)
    except Exception:
        pass


class BenchRunner:
    """Runs the pipeline against a set of task fixtures; produces BenchResults."""

    def __init__(
        self,
        *,
        work_root: Path | None = None,
        tasks: list[TaskFixture] | None = None,
        repeats: int = 1,
        live: bool = False,
        budget_tokens: int = 0,
    ) -> None:
        self._work_root = (
            Path(work_root)
            if work_root is not None
            else Path(tempfile.mkdtemp(prefix="gigaforge_bench-"))
        )
        self._work_root.mkdir(parents=True, exist_ok=True)
        self._tasks = tasks if tasks is not None else list(TASKS)
        #: Independent attempts per task.  ``1`` is the default because the
        #: bench is deterministic offline; a live run passes ``--repeats k`` to
        #: measure pass@k, which is the only honest way to report a stochastic
        #: pipeline's reliability.
        self._repeats = max(1, int(repeats))
        #: Use the real provider instead of the scripted fake.
        #:
        #: **Why both exist.**  The fake proves the *wiring*: the same config,
        #: firewall, indexer and pipeline as the app, with a scripted model.  It
        #: is fast, deterministic and runs on every push.  It cannot prove the
        #: product works, because the model is a fixture — a prompt that the real
        #: model cannot follow still passes.  The live mode is the only mode that
        #: measures the thing the user experiences, so it runs nightly where a
        #: slow, flaky, paid run is acceptable and a push-time gate is not.
        self._live = bool(live)
        self._budget_tokens = max(0, int(budget_tokens))

    def run_all(self) -> list[BenchResult]:
        """Run every task fixture; return a list of BenchResult (one per task)."""
        results: list[BenchResult] = []
        for fixture in self._tasks:
            attempts: list[BenchResult] = []
            for attempt in range(self._repeats):
                try:
                    result = self._run_one(fixture, attempt=attempt)
                except Exception as exc:  # noqa: BLE001 — bench must not crash
                    result = BenchResult(
                        name=fixture.name,
                        task=fixture.task,
                        success=False,
                        cache_hit=False,
                        llm_calls=0,
                        tokens_in=0,
                        tokens_out=0,
                        latency_s=0.0,
                        error=f"{type(exc).__name__}: {exc}",
                    )
                attempts.append(result)
            # The reported result is the FIRST attempt (so a single-run bench is
            # unchanged), annotated with how many of the k attempts passed.
            head = attempts[0]
            head.attempts = len(attempts)
            head.passes = sum(1 for a in attempts if a.success)
            if head.passes < head.attempts:
                # A task that does not pass every time is not a pass: the bench
                # gate must fail on flakiness, not average it away.
                head.success = False
                if not head.error:
                    head.error = (
                        f"flaky: {head.passes}/{head.attempts} attempts passed"
                    )
            results.append(head)
        return results

    def _run_one(self, fixture: TaskFixture, *, attempt: int = 0) -> BenchResult:
        """Build the repo, run the real DAG, verify the diff + tests.

        ``attempt`` only names the scratch directory, so k independent attempts
        do not share a tree — sharing one would make attempt 2 start from
        attempt 1's result and measure nothing.
        """
        # Validate before deleting or writing anything under the scratch root.
        _validate_fixture(fixture)
        # Each task gets its own scratch dir under work_root.
        task_dir = self._work_root / (
            fixture.name if attempt == 0 else f"{fixture.name}__attempt{attempt}"
        )
        if task_dir.is_symlink() or getattr(task_dir, "is_junction", lambda: False)():
            raise ValueError("benchmark task directory is a link")
        if task_dir.exists():
            _safe_rmtree(task_dir)
        task_dir.mkdir(parents=True)
        fixture_env = _fixture_env(task_dir / "home")
        repo = task_dir / "repo"
        repo.mkdir()
        for rel_path, source in fixture.repo_files.items():
            target = repo / rel_path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(source, encoding="utf-8")

        # Snapshot fixture files before initializing Git or running the
        # pipeline. Copying an active .git could race a maintenance lock or
        # carry an altered index into the verification stage.
        verify_dir = task_dir / "verify"
        if fixture.test_command:
            shutil.copytree(repo, verify_dir)

        git = ["git", "-c", "maintenance.auto=false", "-c", "gc.auto=0",
               "-c", "user.email=t@t", "-c", "user.name=t"]
        for directory in (repo, verify_dir) if fixture.test_command else (repo,):
            for args in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "init"]):
                subprocess.run([*git, *args], cwd=directory, check=True, env=fixture_env, timeout=15)

        # The real wiring: same config, firewall, indexer and pipeline as the app,
        # with the fake provider standing in for the model.
        from gigaforge.core.config import CoreConfig
        from gigaforge.core.pipeline import TaskPipeline
        from gigaforge.core.sync_adapter import SyncChatClient
        from gigaforge.firewall import ContextFirewall
        from gigaforge.firewall.config import FirewallConfig
        from gigaforge.l0.config import L0Config
        from gigaforge.l0.indexer import Indexer
        from gigaforge.l0.store import L0Store

        cfg = CoreConfig(
            db_path=str(task_dir / "core.sqlite3"),
            trace_path=str(task_dir / "traces" / "core.jsonl"),
            repo_root=str(repo),
        )
        l0_config = L0Config.from_env(repo_root=str(repo),
                                     db_path=str(task_dir / "l0.sqlite3"))
        l0_store = L0Store(config=l0_config)
        indexer = Indexer(l0_store, config=l0_config)
        indexer.index_full()
        firewall = ContextFirewall(l0_store, config=FirewallConfig(repo_root=str(repo)))

        provider = BenchFakeGigaClient(fixture)
        if self._live:
            # The real client, built from the environment exactly as the CLI
            # builds it.  A live bench that used a different construction path
            # would measure a different product.
            from gigaforge.client.client import GigaClient
            from gigaforge.client.config import ClientConfig

            provider = GigaClient(ClientConfig.from_env())
        client = SyncChatClient(provider)

        def run_fixture_tests() -> _TestOutcome:
            cmd = list(fixture.test_command)
            if sys.platform == "win32" and cmd and cmd[0] == "python3":
                cmd[0] = sys.executable
            try:
                proc = subprocess.run(
                    cmd, cwd=repo, capture_output=True, text=True, timeout=60, env=fixture_env
                )
            except subprocess.TimeoutExpired:
                return _TestOutcome(False, "fixture tests timed out after 60 seconds")
            except OSError as exc:
                return _TestOutcome(
                    False, f"fixture test runner failed: {type(exc).__name__}: {exc}"
                )
            output = (proc.stdout or "") + (proc.stderr or "")
            lines = [line.strip() for line in output.splitlines() if line.strip()]
            summary = "\n".join(lines[-12:])[-1200:]
            return _TestOutcome(proc.returncode == 0, summary or f"exit code {proc.returncode}")

        pipeline = TaskPipeline(config=cfg, client=client, firewall=firewall,
                                indexer=indexer, allow_web_search=self._live,
                                test_runner=run_fixture_tests if fixture.test_command else None)

        started = time.monotonic()
        try:
            result = pipeline.run(
                fixture.task,
                files=(fixture.target_file,) if fixture.target_file else (),
                budget_tokens=self._budget_tokens,
            )
        finally:
            latency = time.monotonic() - started

        # Post-run verification: apply the produced diff to a fresh copy of the repo
        # and run the fixture's test command.  This is the part that cannot be faked:
        # either the diff applies and the tests pass, or the task failed.
        diff_text = str(getattr(result, "final_diff", "") or "")
        diff_substring_found = fixture.expected_diff_substring in diff_text
        tests_passed = False
        verify_error = ""
        if result.accepted and diff_text:
            # Artifact-only tasks have no fixture test to run; their
            # independent acceptance checks follow below.
            applied_ok = False
            try:
                if not fixture.test_command:
                    raise _NoTestCommand
                verify_firewall = ContextFirewall(
                    None, config=FirewallConfig(repo_root=str(verify_dir))
                )
                applied = verify_firewall.apply_diff(diff_text)
                applied_ok = bool(getattr(applied, "ok", False))
                if not applied_ok:
                    verify_error = str(getattr(applied, "error", "") or "diff did not apply")
            except _NoTestCommand:
                pass
            except Exception as exc:  # noqa: BLE001 - reported as a bench error
                applied_ok = False
                verify_error = f"{type(exc).__name__}: {exc}"
            if applied_ok:
                try:
                    cmd = list(fixture.test_command)
                    if not cmd:
                        # A page task has no test command: its acceptance is the
                        # artifact check below.  Running ``[]`` raised
                        # ``IndexError: list index out of range`` and the bench
                        # reported a successful page as an error.
                        raise _NoTestCommand
                    if sys.platform == "win32" and cmd and cmd[0] == "python3":
                        cmd[0] = sys.executable
                    proc = subprocess.run(cmd, cwd=verify_dir, capture_output=True,
                                          text=True, timeout=60, env=fixture_env)
                    tests_passed = proc.returncode == 0
                    if not tests_passed:
                        output = (proc.stdout or "") + (proc.stderr or "")
                        verify_error = (
                            output[-400:].strip()
                            or f"fixture tests exited with code {proc.returncode}"
                        )
                except _NoTestCommand:
                    tests_passed = False
                except Exception as exc:  # noqa: BLE001 - best effort
                    verify_error = f"{type(exc).__name__}: {exc}"
                    tests_passed = False

        # The call count comes from the adapter whenever there is one, because
        # only the fake records ``chat_calls``: measured live, every task failed
        # with "AttributeError: 'GigaClient' object has no attribute
        # 'chat_calls'" *after* doing its work, so a live bench could never
        # report a result.  The adapter counts what it actually sent, so the
        # number is comparable between the fake and the real provider.
        adapter = getattr(client, "calls", None)
        if isinstance(adapter, int):
            llm_calls = adapter
        else:
            llm_calls = len(getattr(provider, "chat_calls", []) or [])
        pipeline.close()
        l0_store.close()

        # A page task has no test command: its acceptance is a set of structural
        # facts about the file the run wrote.  Without this the HTML fixture
        # would report success on ``result.accepted`` alone, which is the very
        # claim the bench exists to check independently.
        artifact_ok = True
        if fixture.artifact_must_contain or fixture.artifact_min_bytes:
            written = repo / (fixture.expected_diff_substring or "index.html")
            if not written.is_file():
                artifact_ok = False
                verify_error = f"artifact not written: {written.name}"
            else:
                body = written.read_text(encoding="utf-8", errors="replace")
                missing = [needle for needle in fixture.artifact_must_contain
                           if needle not in body]
                if missing:
                    artifact_ok = False
                    verify_error = f"artifact missing: {', '.join(missing)}"
                elif len(body.encode("utf-8")) < fixture.artifact_min_bytes:
                    artifact_ok = False
                    verify_error = (
                        f"artifact is {len(body.encode('utf-8'))} bytes, "
                        f"expected at least {fixture.artifact_min_bytes}"
                    )

        # A text product has no diff and no artifact: its acceptance is a set of
        # facts about the prose the run produced.  Without this the analysis and
        # document fixtures would report success on ``result.accepted`` alone,
        # which is the claim the bench exists to check independently.
        text_ok = True
        if fixture.text_must_contain or fixture.text_min_chars:
            produced = str(getattr(result, "answer", "") or "")
            if not produced:
                text_ok = False
                verify_error = "the run produced no text"
            else:
                missing = [needle for needle in fixture.text_must_contain
                           if needle not in produced]
                if missing:
                    text_ok = False
                    verify_error = f"text missing: {', '.join(missing)}"
                elif len(produced) < fixture.text_min_chars:
                    text_ok = False
                    verify_error = (
                        f"text is {len(produced)} chars, expected at least "
                        f"{fixture.text_min_chars}"
                    )

        return BenchResult(
            name=fixture.name,
            task=fixture.task,
            success=(
                bool(result.accepted)
                and artifact_ok
                and text_ok
                and (not fixture.test_command or tests_passed)
            ),
            cache_hit=bool(result.cache_hit),
            llm_calls=llm_calls,
            # The adapter accumulates usage across calls; the fake keeps its own
            # counters.  Reading only the provider reported 0/0 for a live run.
            tokens_in=_bench_tokens(client, "usage_in") or _bench_tokens(provider, "usage_in"),
            tokens_out=_bench_tokens(client, "usage_out") or _bench_tokens(provider, "usage_out"),
            latency_s=latency,
            applied_files=list(result.changed_files),
            diff_substring_found=diff_substring_found,
            tests_passed_after_apply=tests_passed or (
                artifact_ok and bool(fixture.artifact_must_contain)
            ),
            # Cost and cache come from the run's own accounting, not from a
            # second estimate: the pipeline already prices every call against
            # the model it actually used, and re-deriving it here would be a
            # second source of truth for the same number.
            cost_micros=int(getattr(result, "cost_micros", 0) or 0),
            cache_hits=int(getattr(result, "cache_hits", 0) or 0),
            cache_lookups=int(getattr(result, "cache_lookups", 0) or 0),
            error=verify_error or str(getattr(result, "error", "") or ""),
        )
