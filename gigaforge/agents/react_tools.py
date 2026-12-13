"""Shared data types and bounded built-in tools for the ReAct runner."""
from __future__ import annotations

import asyncio
import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from gigaforge.agents.planner import json_repair
from gigaforge.core.task_state import PlanStep
from gigaforge.l0.index import L0Index

class Tool(Protocol):
    """Bounded tool protocol — invoked by the ReAct runner.

    The minimal local protocol (not the ADAPT PluginRegistry). When the ADAPT
    agent lands its PluginRegistry, ReAct should consume that instead — the
    shape is intentionally compatible (an async ``run(input) -> str`` method).
    """

    name: str

    async def run(self, action_input: str, *, ctx: ReActContext) -> str:
        """Execute the tool; return raw output (the runner compresses it)."""
        ...


@dataclass
class ToolResult:
    """One tool invocation result. ``raw`` is compressed before LLM sees it."""

    action: str
    raw: str
    compressed: dict[str, Any] = field(default_factory=dict)
    ok: bool = True
    error: str | None = None


@dataclass
class ReActContext:
    """Per-ReAct-run context: repo_root + worktree + index + sandbox."""

    repo_root: Path
    worktree: Path
    index: L0Index
    sandbox: Any  # SandboxExecutor — typed loosely to avoid circular import
    cancellation: Any = None
    allow_file_writes: bool = True
    read_files: set[str] = field(default_factory=set)
    actor_role: str = "agent"
    collective: Any = None
    read_identities: dict[str, str] = field(default_factory=dict)
    read_text_identities: dict[str, str] = field(default_factory=dict)
    prediction_receipt: dict[str, Any] | None = None
    context_navigation: Any = None


def read_only_tool_error(action: str, ctx: ReActContext) -> str | None:
    """Reject every tool that is not explicitly safe during planning."""
    if getattr(ctx, "allow_file_writes", True):
        return None
    from gigaforge.agents.observation_cache import READ_ONLY_TOOLS

    if action not in READ_ONLY_TOOLS:
        return f"ERROR: tool {action!r} is disabled during read-only planning"
    return None


async def _await_with_cancellation(awaitable: Any, cancellation: Any) -> Any:
    if cancellation is None:
        return await awaitable

    cancellation.raise_if_cancelled()
    task = asyncio.ensure_future(awaitable)
    try:
        while not task.done():
            if cancellation.cancelled:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
                cancellation.raise_if_cancelled()
            await asyncio.wait({task}, timeout=0.05)
        cancellation.raise_if_cancelled()
        return task.result()
    except BaseException:
        if not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        raise


@dataclass
class ReActResult:
    """Final result of a ReAct run."""

    plan: list[PlanStep] = field(default_factory=list)
    localization: dict[str, str] = field(default_factory=dict)
    steps: list[dict[str, Any]] = field(default_factory=list)
    finished: bool = False
    finish_reason: str = ""  # "finish_action" | "max_steps" | "budget_exceeded" | "error"
    llm_calls: int = 0
    #: The episode's own trajectory.  Carried out of the run so a caller can
    #: salvage a plan from what was actually observed when the model's finish
    #: payload is unusable — the guard drops an untargeted edit, and without
    #: this the run reports zero steps despite having the answer in hand.
    trajectory: list[dict[str, Any]] = field(default_factory=list)
    #: Files the episode wrote itself via ``write_file``.  The pipeline turns
    #: these into a diff: the coder is asked for a diff, and a file the episode
    #: already produced is invisible to it otherwise.
    written_files: list[str] = field(default_factory=list)
    #: The prose the model finished with, when it finished with prose.
    #:
    #: A ``finish`` whose ``action_input`` is not a plan is the model *answering*
    #: — and the harness threw that answer away: it synthesised a plan from the
    #: trajectory and kept nothing of what the model said.  For a goal whose
    #: output is a reply ("what is 2+2", "search the web and summarise"), that
    #: prose IS the deliverable.  Kept verbatim so the pipeline can return it.
    final_text: str = ""
    #: Why the episode ended when it ended badly.  ``finish_reason`` says
    #: *which* way it ended ("error", "budget_exceeded"); this says what
    #: happened.  Without it a caller can only report "no plan", which blames
    #: the model for a provider quota — measured live: 55 retried 429s surfaced
    #: as "did not produce an executable plan".
    error: str = ""
    contract_unmet: list[str] = field(default_factory=list)


# --- Built-in tools ---------------------------------------------------------


def _clean_pattern(raw: str) -> str:
    """Strip the quoting a model puts around a grep pattern.

    Measured on a live run: the model asked for ``grep`` with the argument
    ``"TODO"`` \u2014 quotes included.  ``rg`` then searched for the literal
    six-character string ``"TODO"``, found nothing, and the episode spent its
    whole step budget retrying case variants of a pattern that was never
    actually searched for.  A pattern is a pattern, not a shell word.
    """
    text = (raw or "").strip()
    for quote in ('"', "'", "`"):
        if len(text) >= 2 and text.startswith(quote) and text.endswith(quote):
            text = text[1:-1].strip()
            break
    return text


#: ``<pattern> in <path>`` / ``<pattern> --path <path>`` / ``<pattern> <path>``.
#: The tool contract tells the model to "always pass ``path`` to scope the
#: search", but the tool took a single string and had no path argument at all.
#: Measured on SWE-bench: the model asked for
#: ``def separability_matrix( in astropy/modeling/separable.py``, the whole
#: string became the pattern, nothing matched a function that is on line 66 of
#: that file, and the episode burned its budget retrying.  A contract that
#: promises an argument the tool does not accept is a harness defect, not a
#: model mistake.
_SCOPED_GREP = re.compile(
    r"^(?P<pattern>.+?)\s+(?:in|--path|-p|path=)\s+(?P<path>[^\s]+)\s*$",
    re.IGNORECASE,
)


def _python_literal(raw: str) -> dict[str, Any] | None:
    """Parse a Python dict literal a model wrote instead of JSON.

    ``ast.literal_eval`` accepts single quotes, ``True``/``None`` and trailing
    commas — all of which a model writes naturally and none of which JSON
    accepts.  Returns ``None`` when the text is not a dict literal, so the
    caller can still report a real format error.
    """
    import ast

    text = (raw or "").strip()
    if not text.startswith("{"):
        return None
    try:
        value = ast.literal_eval(text)
    except (ValueError, SyntaxError):
        return None
    return value if isinstance(value, dict) else None


def _split_grep_input(raw: str) -> tuple[str, str]:
    """``(pattern, path)`` from the several shapes a model writes.

    ``path`` is ``""`` when the input names none, which means "the whole
    worktree" — the previous behaviour.
    """
    text = _clean_pattern(raw)
    if not text:
        return "", ""
    match = _SCOPED_GREP.match(text)
    if match:
        pattern = match.group("pattern").strip().strip("\"'`")
        path = match.group("path").strip().strip("\"'`")
        # A trailing token that is not a path (no separator, no dot) is part of
        # the pattern: ``def foo in bar`` is a phrase, not a scope.
        if "/" in path or "." in path:
            return pattern, path
    return text, ""


def _remember_file_read(
    ctx: ReActContext,
    path: str,
    raw_observation: str,
    visible_observation: str,
) -> None:
    """Track reads only when the model received the complete current file."""
    from gigaforge.predictive_actions import digest, predict_mode, visible_read_identity

    root = ctx.worktree.resolve()
    target = (root / path.strip()).resolve()
    try:
        relative = target.relative_to(root).as_posix()
    except ValueError:
        return
    mode = predict_mode()
    ctx.read_text_identities.pop(relative, None)
    ctx.read_identities.pop(relative, None)
    if (
        raw_observation != visible_observation
        or raw_observation.startswith("ERROR:")
        or "\n[truncated: showing " in raw_observation
    ):
        return
    if target.is_file():
        ctx.read_files.add(relative.casefold())
        try:
            ctx.read_text_identities[relative] = digest(raw_observation.encode("utf-8"))
        except UnicodeError:
            pass
        if mode != "off":
            identity = visible_read_identity(target, raw_observation)
            if identity is not None:
                ctx.read_identities[relative] = identity


class GrepTool:
    """Repo grep, ripgrep when it is installed and pure Python otherwise.

    **Why the fallback exists.**  The tool shelled out to ``rg`` unconditionally.
    On a machine without ripgrep the subprocess raised ``FileNotFoundError``,
    which the handler turned into ``"ERROR: grep failed: ..."`` \u2014 and on a
    machine *with* it, an empty result was returned as an empty string.  In a
    live episode that combination was indistinguishable from "the marker is not
    in the repo": the model retried case variants of a pattern it never actually
    searched for, burned its whole step budget, and the plan came back empty.
    Verified in this sandbox: ``which rg`` -> not found.

    A harness tool must not depend on a binary it does not install.  ``rg`` is
    still preferred when present (it is much faster and honours ``.gitignore``);
    the Python path walks the worktree with the same skip rules.
    """

    name = "grep"

    #: Directories never worth walking.  ``rg`` skips these via ``.gitignore``;
    #: the Python path has to do it explicitly, or it greps vendored code and
    #: ``.git`` objects and returns thousands of irrelevant lines.
    _SKIP_DIRS = frozenset(
        {
            ".git", ".venv", "venv", "node_modules", "__pycache__",
            ".pytest_cache", ".ruff_cache", ".mypy_cache", "dist", "build",
            ".eggs", "site-packages",
        }
    )
    #: Files larger than this are skipped: a model does not need a 40 MB dump.
    _MAX_BYTES = 2_000_000

    async def run(self, action_input: str, *, ctx: ReActContext) -> str:
        import asyncio
        import re
        import shutil

        if not action_input or not action_input.strip():
            return "ERROR: grep needs a pattern"
        pattern, scope = _split_grep_input(action_input)
        if not pattern:
            return "ERROR: grep needs a pattern"
        # ``_split_grep_input`` only treats a trailing token as a path when it
        # looks like one (``a/b`` or ``x.py``).  A bare directory name — the
        # model writing ``grep unrelated in pkg`` — has neither separator, so
        # the whole string became the pattern and nothing matched.  Resolve it
        # against the worktree instead of guessing from punctuation: if the
        # last token names something that exists, it is the scope.
        if not scope:
            head, _, tail = pattern.rpartition(" ")
            tail = tail.strip().strip("\"'`")
            if head and tail and (ctx.worktree / tail).exists():
                # ``grep unrelated in pkg`` leaves the connector on the pattern;
                # it is syntax, not something to search for.
                head = re.sub(r"\s+(?:in|--path|-p|path=)\s*$", "", head.strip(),
                              flags=re.IGNORECASE)
                pattern, scope = head.strip(), tail
        # A scoped search is what the tool contract promises; an unscoped one
        # walks the whole worktree, which is the previous behaviour.
        root = ctx.worktree
        if scope:
            candidate = (ctx.worktree / scope).resolve()
            try:
                candidate.relative_to(ctx.worktree.resolve())
            except ValueError:
                return f"ERROR: path escapes the worktree: {scope}"
            if candidate.exists():
                root = candidate
            else:
                return f"ERROR: path not found: {scope}"

        if shutil.which("rg"):
            try:
                args = [
                    "rg", "-n", "--no-heading", "--with-filename", "--smart-case",
                    "--max-filesize", f"{self._MAX_BYTES}",
                ]
                # Keep ripgrep traversal aligned with the Python fallback.
                for directory in sorted(self._SKIP_DIRS):
                    args.extend(("--glob", f"!**/{directory}/**"))
                args.extend(("--", pattern, str(root)))
                proc = await asyncio.create_subprocess_exec(
                    *args,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )
                try:
                    stdout_b, stderr_b = await asyncio.wait_for(proc.communicate(), timeout=20)
                except (TimeoutError, asyncio.CancelledError):
                    if proc.returncode is None:
                        proc.kill()
                    await proc.wait()
                    raise
                out = (stdout_b or b"").decode("utf-8", errors="replace")
                if proc.returncode == 0:
                    return out
                if proc.returncode == 1:
                    return f"(no matches for {pattern!r} under {root})"
                detail = (stderr_b or b"").decode("utf-8", errors="replace")[:1500]
                return f"ERROR: grep failed (exit {proc.returncode}): {detail}"
            except TimeoutError:
                return "ERROR: grep timed out; narrow the search scope"
            except OSError:  # binary could not be started; use fallback
                pass

        return await asyncio.to_thread(self._py_grep, pattern, root, re)

    def _py_grep(self, pattern: str, root: Path, re_module: Any) -> str:
        """Pure-Python grep. Case-insensitive, honouring the skip list.

        ``root`` may be a *file*: the tool contract says ``grep <pattern> in
        <path>``, and a model that has already found the file scopes the search
        to it.  ``os.walk`` over a file yields nothing at all, so the scoped
        search returned "(no matches)" for a pattern that was on line 66 of the
        file it named.  Measured on ``astropy__astropy-12907``: the model
        concluded the function had been renamed, invented line numbers, and
        produced a diff whose hunks could not anchor.  One wrong answer from a
        tool cost the whole instance.
        """
        import os

        try:
            rx = re_module.compile(pattern, re_module.IGNORECASE)
        except re_module.error:
            # A malformed regex is a model mistake, not a crash: search literally.
            rx = re_module.compile(re_module.escape(pattern), re_module.IGNORECASE)

        hits: list[str] = []
        if root.is_file():
            # A single file: report the bare name, which is what the model sees
            # in the rest of the episode.
            try:
                text = root.read_text(encoding="utf-8", errors="ignore")
            except (OSError, ValueError):
                text = ""
            for lineno, line in enumerate(text.splitlines(), start=1):
                if rx.search(line):
                    hits.append(f"{root.name}:{lineno}:{line[:300]}")
            if not hits:
                return f"(no matches for {pattern!r} in {root.name})"
            return "\n".join(hits)

        for current, dirs, filenames in os.walk(root):
            # Prune before descending.  Filtering files after rglob still walks
            # every entry in node_modules and other large generated trees.
            dirs[:] = sorted(name for name in dirs if name not in self._SKIP_DIRS)
            for filename in sorted(filenames):
                if len(hits) >= 200:
                    hits.append("... (truncated at 200 matches)")
                    return "\n".join(hits)
                path = Path(current) / filename
                if path.is_symlink():
                    continue
                if any(part in self._SKIP_DIRS for part in path.parts):
                    continue
                try:
                    if path.stat().st_size > self._MAX_BYTES:
                        continue
                    text = path.read_text(encoding="utf-8", errors="ignore")
                except (OSError, ValueError):
                    continue
                for lineno, line in enumerate(text.splitlines(), start=1):
                    if rx.search(line):
                        hits.append(f"{path.relative_to(root)}:{lineno}:{line[:300]}")
                        if len(hits) >= 200:
                            return "\n".join(hits + ["... (truncated at 200 matches)"])

        if not hits:
            return f"(no matches for {pattern!r} under {root})"
        return "\n".join(hits)


class ReadStructureTool:
    """L0 read_structure — returns skeletons (no bodies) of a file."""

    name = "read_structure"

    async def run(self, action_input: str, *, ctx: ReActContext) -> str:
        if not action_input or not action_input.strip():
            return "ERROR: read_structure needs a file path"
        rel = action_input.strip().strip("\"'`")
        root = ctx.worktree.resolve()
        path = (root / rel).resolve()
        if root not in path.parents:
            return f"ERROR: refusing to read outside the worktree: {rel}"
        if not path.is_file():
            return f"ERROR: file not found: {rel}"
        # Re-index the file so the L0 knows about it.
        try:
            ctx.index.index_file(path)
        except Exception:  # noqa: BLE001 — best-effort
            pass
        # ``Indexer.read_structure`` never existed: the tool called a method
        # that is not on the object, the handler turned the AttributeError into
        # "ERROR: tool 'read_structure' raised: 'Indexer' object has no
        # attribute 'read_structure'", and the model — correctly — concluded
        # the tool was unavailable and stopped using it.  Measured on
        # SWE-bench: the episode then read a 900-line file three times, was
        # truncated each time, and never found the function on line 66.
        #
        # The skeleton is a query, not a new index: the store already holds
        # every symbol with its line, kind, qualified name and signature.
        rows = []
        try:
            rows = ctx.index.store.symbols_in_file(rel)
        except Exception:  # noqa: BLE001 — fall back to a source scan
            rows = []
        if not rows:
            return self._scan_skeleton(path, rel)
        lines = []
        for row in rows:
            start = int(row["start_line"] or 0)
            kind = str(row["kind"] or "")
            qname = str(row["qname"] or row["name"] or "")
            signature = str(row["signature"] or "")
            lines.append(f"{start:4d} {kind:8s} {qname}  ::  {signature}")
        return "\n".join(lines)

    @staticmethod
    def _scan_skeleton(path: Path, rel: str) -> str:
        """A Python skeleton from the source, when the index has no rows.

        Deterministic and model-free: ``ast`` gives the same answer the index
        would, and a file the indexer skipped (a non-Python file, a fresh
        clone) still gets a usable outline instead of an error.
        """
        import ast

        try:
            source = path.read_text(encoding="utf-8", errors="replace")
            tree = ast.parse(source)
        except (OSError, SyntaxError):
            return f"(no structure available for {rel})"
        lines: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                kind = "class" if isinstance(node, ast.ClassDef) else "function"
                args = ""
                if not isinstance(node, ast.ClassDef):
                    args = ", ".join(a.arg for a in node.args.args)
                lines.append(
                    f"{node.lineno:4d} {kind:8s} {node.name}  ::  {node.name}({args})"
                )
        lines.sort(key=lambda line: int(line.split()[0]))
        return "\n".join(lines) if lines else f"(no symbols in {rel})"


class ReadFileTool:
    """Read a bounded text file from the active worktree."""

    name = "read_file"
    max_chars = 20_000

    async def run(self, action_input: str, *, ctx: ReActContext) -> str:
        rel = str(action_input or "").strip()
        if not rel:
            return "ERROR: read_file needs a relative file path"
        root = ctx.worktree.resolve()
        target = (root / rel).resolve()
        if root not in target.parents:
            return f"ERROR: refusing to read outside the worktree: {rel}"
        if not target.is_file():
            return f"ERROR: file not found: {rel}"
        try:
            content = target.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            return f"ERROR: read_file failed: {exc}"
        endpoint = getattr(ctx, "collective", None)
        if endpoint is not None and rel in endpoint.board.paths and len(content) <= self.max_chars:
            # Re-read with the bounded evidence loader and match the actual
            # text returned by this tool before publishing a source reference.
            from gigaforge.agents.context_compiler import _load
            from gigaforge.collective import MAX_FILE_BYTES
            try:
                source, _ = _load(root, rel, MAX_FILE_BYTES)
                if source is not None and 0 < len(source.lines) <= 200:
                    normalized = content.replace("\r\n", "\n").replace("\r", "\n")
                    if tuple(normalized.removesuffix("\n").split("\n")) == source.lines:
                        endpoint.publish_range(rel, 1, len(source.lines), source.digest)
            except (OSError, ValueError, RuntimeError):
                pass
        if len(content) > self.max_chars:
            return (
                content[: self.max_chars]
                + f"\n[truncated: showing {self.max_chars} of {len(content)} characters]"
            )
        return content


class RunTestsTool:
    """Pytest via the existing SandboxExecutor (allowlist-enforced)."""

    name = "run_tests"

    async def run(self, action_input: str, *, ctx: ReActContext) -> str:
        # action_input may be "" or "-x tests/test_foo.py"; split on whitespace.
        raw = (action_input or "").strip()
        args = raw.split() if raw else None
        try:
            exec = await ctx.sandbox.run_tests(args)
        except Exception as exc:  # noqa: BLE001 — best-effort
            return f"ERROR: run_tests failed: {exc}"
        # A nonzero exit is not a successful observation of passing tests.
        output = exec.raw_output or "(no output)"
        if not exec.ok:
            return f"ERROR: run_tests exit={exec.returncode}, timed_out={exec.timed_out}\n{output}"
        return output


class WriteFileTool:
    """Write a file into the worktree.

    **Why this tool exists.**  Without it the only way to produce a file was to
    put its whole body inside a plan step inside the ``finish`` payload — a JSON
    string inside a JSON string inside a JSON string.  A live run asking for a
    cyberpunk page produced 1.4 KB of HTML that had to survive three levels of
    escaping; it did not, the payload failed to parse four times in a row, the
    episode hit ``max_steps`` with an empty plan, and the run fell back to a
    one-shot linear answer.  The model was not wrong — the protocol was.

    With this tool the body is escaped exactly once, and the harness does the
    writing.  ``action_input`` is ``{"path": "...", "content": "..."}``; a bare
    string is accepted as the content with a path the model must supply, which
    is reported as an error rather than guessed.
    """

    name = "write_file"

    async def run(self, action_input: str, *, ctx: ReActContext) -> str:
        ctx.prediction_receipt = None
        if not ctx.allow_file_writes:
            return "ERROR: file writes are disabled during read-only planning"
        try:
            data = json.loads(action_input)
        except json.JSONDecodeError:
            try:
                data = json.loads(json_repair(action_input))
            except json.JSONDecodeError:
                return (
                    "ERROR: write_file needs JSON {\"path\": \"...\", \"content\": \"...\"}. "
                    "Escape the content once, as a normal JSON string."
                )
        if not isinstance(data, dict):
            return "ERROR: write_file needs a JSON object with 'path' and 'content'"
        rel = str(data.get("path") or data.get("file") or data.get("location") or "").strip()
        if not rel:
            return "ERROR: write_file needs a 'path'"
        content = data.get("content")
        if content is None:
            return "ERROR: write_file needs 'content'"
        if not isinstance(content, str):
            content = json.dumps(content, ensure_ascii=False, indent=2)
        target = (ctx.worktree / rel).resolve()
        root = ctx.worktree.resolve()
        # A path that escapes the worktree is a bug or an attack, never a task.
        if root not in target.parents and target != root:
            return f"ERROR: refusing to write outside the worktree: {rel}"
        relative = target.relative_to(root).as_posix().casefold()
        existed = target.exists()
        if existed and relative not in ctx.read_files:
            return (
                "ERROR: refusing to overwrite an existing file before successful "
                f"full read_file observation in this run: {rel}. If the read was "
                "truncated or compressed, use edit_file with a unique existing fragment."
            )
        from gigaforge.predictive_actions import feedback, mutation_contract, predict_mode
        mode = predict_mode()
        key = target.relative_to(root).as_posix()
        def write():
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
        try:
            error, receipt = mutation_contract(path=target, content=content, mode=mode,
                action=self.name, explicit=data.get("expected_sha256"),
                explicit_present="expected_sha256" in data,
                prior_read=ctx.read_identities.get(key), prior_text=ctx.read_text_identities.get(key),
                existed=existed, writer=write)
        except (OSError, UnicodeError) as exc:
            return f"ERROR: write_file failed: {exc}"
        ctx.prediction_receipt = receipt
        if receipt is None or receipt["status"] != "blocked":
            ctx.read_files.discard(relative)
            ctx.read_identities.pop(key, None)
            ctx.read_text_identities.pop(key, None)
        if error:
            return error
        verb = "updated" if existed else "created"
        return f"{verb} {rel} ({len(content)} bytes, {content.count(chr(10)) + 1} lines)" + feedback(receipt, mode)


class EditFileTool:
    """Replace one unique text fragment in a file inside the worktree."""

    name = "edit_file"

    async def run(self, action_input: str, *, ctx: ReActContext) -> str:
        ctx.prediction_receipt = None
        if not ctx.allow_file_writes:
            return "ERROR: file edits are disabled during read-only planning"
        try:
            data = json.loads(action_input)
        except json.JSONDecodeError:
            try:
                data = json.loads(json_repair(action_input))
            except json.JSONDecodeError:
                # A model that writes a Python dict literal — single quotes,
                # ``True``/``None`` — is not making a mistake the harness should
                # punish: the payload is unambiguous, only the quoting differs.
                # Measured on SWE-bench: three consecutive ``edit_file`` calls
                # were rejected with "needs JSON with 'path', 'old_string'…"
                # while the model had supplied exactly those three keys, and the
                # episode burned its budget re-sending the same edit.
                data = _python_literal(action_input)
                if data is None:
                    return (
                        "ERROR: edit_file needs JSON with 'path', 'old_string', "
                        "and 'new_string'"
                    )
        if not isinstance(data, dict):
            return "ERROR: edit_file needs a JSON object"
        rel = str(data.get("path") or data.get("file") or data.get("location") or "").strip()
        old = data.get("old_string")
        new = data.get("new_string")
        if not rel:
            return "ERROR: edit_file needs a 'path'"
        if not isinstance(old, str) or not old:
            return "ERROR: edit_file needs a non-empty 'old_string'"
        if not isinstance(new, str):
            return "ERROR: edit_file needs a string 'new_string'"

        root = ctx.worktree.resolve()
        target = (root / rel).resolve()
        if root not in target.parents:
            return f"ERROR: refusing to edit outside the worktree: {rel}"
        if not target.is_file():
            return f"ERROR: file not found: {rel}"
        from gigaforge.predictive_actions import feedback, mutation_contract, predict_mode, snapshot, text_view
        mode = predict_mode()
        enforce = mode == "active" or "expected_sha256" in data
        source = snapshot(target) if mode != "off" or enforce else None
        if enforce and (source is None or source.data is None):
            ctx.prediction_receipt = {"action": self.name, "status": "blocked", "precondition": "unavailable"}
            return "ERROR: ForgePredict cannot establish a bounded edit source; inspect the file before editing"
        try:
            content = text_view(source.data) if source is not None and source.data is not None else target.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            return f"ERROR: edit_file could not read {rel}: {exc}"

        matches = content.count(old)
        if matches == 0:
            return f"ERROR: old_string not found in {rel}; reread the file and use an exact fragment"
        replace_all = data.get("replace_all") is True
        if matches > 1 and not replace_all:
            return (
                f"ERROR: old_string occurs {matches} times in {rel}; "
                "use a more specific fragment or set replace_all to true"
            )
        updated = content.replace(old, new, -1 if replace_all else 1)
        try:
            error, receipt = mutation_contract(path=target, content=updated, mode=mode,
                action=self.name, explicit=data.get("expected_sha256"),
                explicit_present="expected_sha256" in data, edit_source=content,
                edit_source_identity=source.identity if source is not None else None,
                writer=lambda: target.write_text(updated, encoding="utf-8"))
        except (OSError, UnicodeError) as exc:
            return f"ERROR: edit_file failed: {exc}"
        ctx.prediction_receipt = receipt
        if receipt is None or receipt["status"] != "blocked":
            key = target.relative_to(root).as_posix()
            ctx.read_files.discard(key.casefold())
            ctx.read_identities.pop(key, None)
            ctx.read_text_identities.pop(key, None)
        if error:
            return error
        return (
            f"updated {rel} ({matches if replace_all else 1} replacement"
            f"{'s' if (matches if replace_all else 1) != 1 else ''})"
        ) + feedback(receipt, mode)


class FinishTool:
    """Sentinel 'finish' tool — never actually called; the runner intercepts
    ``action == "finish"`` before invoking the registry."""

    name = "finish"

    async def run(self, action_input: str, *, ctx: ReActContext) -> str:  # pragma: no cover
        return action_input or ""


class ToolRegistry:
    """Bounded registry of tools available to ReAct.

    Built-in tools are pre-registered by :meth:`install_defaults`.
    The ADAPT agent's PluginRegistry, when it lands, can be plugged in here
    via :meth:`register` — TODO integration with ADAPT.
    """

    def __init__(self, *, sandbox: Any | None = None) -> None:
        self._tools: dict[str, Tool] = {}
        # Built-ins are registered lazily — they need a sandbox for run_tests.
        self._sandbox = sandbox

    def register(self, tool: Tool) -> None:
        self._tools[tool.name] = tool

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)

    def names(self) -> list[str]:
        return sorted(self._tools.keys())

    def install_defaults(self, *, sandbox: Any, include_web_search: bool = True) -> None:
        """Install the built-in repository tools."""
        self._sandbox = sandbox
        self.register(GrepTool())
        self.register(ReadFileTool())
        self.register(ReadStructureTool())
        # Explicit rollback switch for paired experiments against Wave 3.
        if os.environ.get("GIGAFORGE_CONTEXT_TOOLS", "on").strip().lower() != "off":
            from gigaforge.agents.context_compiler import ReadRangeTool, SearchContextTool

            self.register(ReadRangeTool())
            self.register(SearchContextTool())
        from gigaforge.hypothesis import HypothesisTool, hypothesis_mode
        if hypothesis_mode(os.getenv("GIGAFORGE_HYPOTHESIS")) == "active":
            self.register(HypothesisTool())
        self.register(RunTestsTool())
        # File changes are explicit tools, not payloads smuggled through a plan.
        self.register(WriteFileTool())
        self.register(EditFileTool())
        # The REPL is the harness's own execution surface: it reuses the
        # sandbox executor (allowlist, worktree cwd, timeout) and the Firewall,
        # so a probe costs one bounded observation instead of a new dependency.
        from gigaforge.agents.repl_tool import ReplTool

        self.register(ReplTool())
        # Web search is a harness tool, not a model feature: the harness owns
        # the budget, the cache and the honest "unavailable" answer.  Registered
        # here so it is available in every mode that builds a registry, not only
        # in the one path that happened to need it.
        if include_web_search:
            from gigaforge.agents.web_search_tool import WebSearchTool

            self.register(WebSearchTool())
        else:
            self._tools.pop("web_search", None)
        self.register(FinishTool())
