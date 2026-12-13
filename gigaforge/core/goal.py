"""Long-lived, verify-and-improve goal execution.

``TaskPipeline.run`` remains the fast one-shot authoring path.  ``GoalRunner``
adds an explicit outer loop: author a change, run deterministic project checks,
feed actionable failures back to the same pipeline, and stop only on verified
success, cancellation, an unavailable verifier, or a configured cycle limit.

The verifier deliberately uses a small set of built-in commands and always
invokes them without a shell. Model-authored command strings are never run.
Browser checking is provisioned automatically and is required for HTML
applications unless the caller explicitly chooses static-only verification.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess  # noqa: F401 - preserve the goal subprocess monkeypatch seam
import sys
import threading
import time
import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Callable, Optional, Sequence

from .cancellation import CancellationToken
from .goal_workspace import GoalWorkspace
from .goal_verification import (
    VerificationCheck,
    VerificationReport,
    Verifier,
    WorkspaceVerifier,
    _safe_excerpt,
)
from .diff_stats import complete_file_stats

__all__ = [
    "GoalCycle",
    "GoalResult",
    "GoalRunner",
    "GoalStore",
    "VerificationCheck",
    "VerificationReport",
    "WorkspaceVerifier",
]

_GOAL_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,79}$")
_PRUNE_DIRS = {".git", ".hg", ".svn", ".venv", "venv", "node_modules", "__pycache__", ".gigaforge"}

#: How many times a throttled cycle is retried before the goal reports that the
#: provider, not the work, is the problem.  Three retries with 5/10/20s backoff
#: covers a short quota window without hanging a run for minutes.
_MAX_TRANSIENT_RETRIES = 3








@dataclass
class GoalCycle:
    """Compact, durable summary of one author/verify/improve cycle."""

    index: int
    run_id: str
    pipeline_accepted: bool
    changed_files: list[str] = field(default_factory=list)
    summary: str = ""
    verification: Optional[dict[str, Any]] = None
    tokens: int = 0
    calls: int = 0
    duration_ms: float = 0.0
    error: str = ""
    output_fingerprint: str = ""
    diff_stats: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "run_id": self.run_id,
            "pipeline_accepted": self.pipeline_accepted,
            "changed_files": list(self.changed_files),
            "diff_stats": [dict(row) for row in self.diff_stats],
            "summary": self.summary,
            "verification": self.verification,
            "tokens": self.tokens,
            "calls": self.calls,
            "duration_ms": round(self.duration_ms, 3),
            "error": self.error,
            "output_fingerprint": self.output_fingerprint,
        }


@dataclass
class GoalResult:
    """Final result of a long-lived goal, including persisted progress."""

    goal_id: str
    goal: str
    status: str
    accepted: bool
    cycles: list[GoalCycle] = field(default_factory=list)
    tokens: int = 0
    budget_tokens: int = 0
    calls: int = 0
    started_at: str = ""
    updated_at: str = ""
    error: str = ""
    workspace_root: str = ""
    published_files: list[str] = field(default_factory=list)
    #: The reply, when the goal asked for one.  Measured live: "What is 2+2?"
    #: completed with the answer only inside ``cycles[0].summary``, so a caller
    #: reading the JSON found ``answer: None`` and had to parse a diff block to
    #: get a sentence.  A chat goal's output is the answer; it belongs at the
    #: top level, where a caller looks for it.
    answer: str = ""
    answer_citations: list[str] = field(default_factory=list)
    answer_searched: bool = False
    proposal: Optional[dict[str, Any]] = None

    @property
    def ok(self) -> bool:
        return self.status == "completed" and self.accepted

    def to_dict(self) -> dict[str, Any]:
        return {
            "goal_id": self.goal_id,
            "goal": self.goal,
            "status": self.status,
            "accepted": self.accepted,
            "cycles": [cycle.to_dict() for cycle in self.cycles],
            "tokens": self.tokens,
            "budget_tokens": self.budget_tokens,
            "calls": self.calls,
            "started_at": self.started_at,
            "updated_at": self.updated_at,
            "error": self.error,
            "workspace_root": self.workspace_root,
            "published_files": list(self.published_files),
            "answer": self.answer,
            "answer_citations": list(self.answer_citations),
            "answer_searched": self.answer_searched,
            **({"proposal": self.proposal} if self.proposal is not None else {}),
        }


class GoalStore:
    """Atomic JSON persistence for resumable local goals."""

    def __init__(self, root: Path) -> None:
        self.repo_root = Path(root).resolve()
        self.root = self.repo_root / ".gigaforge" / "goals"
        self._lock = threading.RLock()

    def load(self, goal_id: str) -> dict[str, Any]:
        path = self._path(goal_id)
        with self._lock:
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except FileNotFoundError as exc:
                raise ValueError(f"goal {goal_id!r} does not exist") from exc
            if not isinstance(payload, dict) or payload.get("schema_version") != 1:
                raise ValueError(f"goal {goal_id!r} has an unsupported state format")
            if payload.get("goal_id") != goal_id:
                raise ValueError("saved goal_id does not match the requested goal")
            if (payload.get("engine") == "native" and payload.get("workspace_root")
                    and payload["workspace_root"] != str(GoalWorkspace(self.repo_root, goal_id).root)):
                raise ValueError("saved goal belongs to another project or workspace")
            return payload

    def list_recent(self, limit: int = 50) -> list[dict[str, Any]]:
        """Return compact summaries for readable goal records, newest first.

        A damaged record should not hide the other saved goals. Ignore malformed
        JSON, symlinks and records whose ID does not match the file name; the
        full state remains available through :meth:`load` for explicit resumes.
        """
        limit = max(1, min(200, int(limit)))
        if not self.root.is_dir():
            return []

        rows: list[dict[str, Any]] = []
        for path in self.root.glob("*.json"):
            if path.is_symlink() or not path.is_file():
                continue
            try:
                record = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, UnicodeError, json.JSONDecodeError):
                continue
            if not isinstance(record, dict) or record.get("schema_version") != 1:
                continue
            goal_id = str(record.get("goal_id") or "")
            if not _GOAL_ID.fullmatch(goal_id) or path.name != f"{goal_id}.json":
                continue
            cycles = record.get("cycles")
            cycles = cycles if isinstance(cycles, list) else []
            latest = cycles[-1] if cycles and isinstance(cycles[-1], dict) else {}
            goal = str(record.get("goal") or "").strip()
            rows.append({
                "goal_id": goal_id,
                "goal": goal[:240],
                "status": str(record.get("status") or "unknown"),
                "updated_at": str(record.get("updated_at") or record.get("started_at") or ""),
                "cycle_count": len(cycles),
                "last_summary": str(latest.get("summary") or "")[:280],
                "resumable": (bool(goal) and record.get("engine") != "native"
                              and str(record.get("status") or "") != "completed"),
            })
        rows.sort(key=lambda row: row["updated_at"], reverse=True)
        return rows[:limit]

    def save(self, record: dict[str, Any]) -> None:
        goal_id = str(record.get("goal_id") or "")
        path = self._path(goal_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
        encoded = json.dumps(record, ensure_ascii=False, indent=2, default=str)
        with self._lock:
            try:
                temporary.write_text(encoded, encoding="utf-8")
                os.replace(temporary, path)
            finally:
                try:
                    temporary.unlink(missing_ok=True)
                except OSError:
                    pass

    @staticmethod
    def new_id() -> str:
        return f"goal-{datetime.now(UTC).strftime('%Y%m%dT%H%M%S')}-{uuid.uuid4().hex[:8]}"

    def _path(self, goal_id: str) -> Path:
        if not _GOAL_ID.fullmatch(str(goal_id or "")):
            raise ValueError("goal_id must contain 1-80 letters, digits, underscores, or hyphens")
        candidate = self.root / f"{goal_id}.json"
        try:
            resolved = candidate.resolve()
            resolved.relative_to(self.repo_root)
        except ValueError as exc:
            raise ValueError("goal state path escapes the repository root") from exc
        if resolved != candidate.absolute():
            raise ValueError("goal state path must be canonical")
        return candidate






class GoalRunner:
    """Keep improving one task until its workspace checks pass or it is blocked."""

    def __init__(
        self,
        pipeline: Any,
        *,
        repo_root: Path,
        verifier: Optional[Verifier] = None,
        store: Optional[GoalStore] = None,
        workspace: Optional[GoalWorkspace] = None,
    ) -> None:
        self.pipeline = pipeline
        self.repo_root = Path(repo_root).resolve()
        if not self.repo_root.is_dir():
            raise ValueError(f"repository root does not exist: {self.repo_root}")
        self.verifier: Verifier = verifier or WorkspaceVerifier()
        self.store = store or GoalStore(self.repo_root)
        self.workspace = workspace

    def run(
        self,
        goal: str = "",
        *,
        goal_id: Optional[str] = None,
        resume: bool = False,
        max_cycles: int = 8,
        max_fix_iterations: int = 2,
        use_subagents: bool = False,
        files: Sequence[str] = (),
        symbols: Sequence[str] = (),
        budget_tokens: int = 0,
        conversation_context: str = "",
        additional_context: str = "",
        approve: Optional[Callable[[str], bool]] = None,
        cancellation: Optional[CancellationToken] = None,
    ) -> GoalResult:
        """Run bounded agent cycles and persist each observation for resume."""
        if os.getenv("GIGAFORGE_GOAL_PROPOSAL", "").strip():
            raise ValueError("proposal mode requires the native Goal runtime")
        if resume and goal_id:
            self.store._path(goal_id)
            if (self.store.root / f"{goal_id}.native.sqlite3").exists():
                raise ValueError("native Goal journal exists; do not resume through the classic runner")
        max_cycles = int(max_cycles)
        if not 1 <= max_cycles <= 20:
            raise ValueError("max_cycles must be between 1 and 20")
        if max_fix_iterations < 1:
            raise ValueError("max_fix_iterations must be at least 1")
        budget_tokens = int(budget_tokens)
        if budget_tokens < 0:
            raise ValueError("budget_tokens cannot be negative")

        if resume:
            if not goal_id:
                raise ValueError("goal_id is required when resuming a goal")
            record = self.store.load(goal_id)
            saved_goal = str(record.get("goal") or "").strip()
            if goal and goal.strip() != saved_goal:
                raise ValueError("the supplied goal does not match the saved goal")
            goal = saved_goal
            if not goal:
                raise ValueError(f"goal {goal_id!r} has no saved objective")
            if record.get("status") == "completed":
                self._emit_goal_event(
                    "goal.finish", node="Goal", status="Цель уже завершена",
                    goal_id=goal_id, resumed=True,
                )
                return self._result(record)
            # A zero budget on resume means "keep the saved limit", not
            # "remove the cap". Pass a larger total allowance to extend it.
            budget_tokens = budget_tokens or int(record.get("budget_tokens") or 0)
            record["budget_tokens"] = budget_tokens
        else:
            goal = str(goal or "").strip()
            if not goal:
                raise ValueError("goal cannot be empty")
            goal_id = goal_id or self.store.new_id()
            if self._goal_exists(goal_id):
                raise ValueError(f"goal {goal_id!r} already exists; use resume")
            stamp = _now()
            record = {
                "schema_version": 1,
                "goal_id": goal_id,
                "goal": goal,
                "status": "running",
                "accepted": False,
                "cycles": [],
                "active_run_id": "",
                "active_cycle_index": 0,
                "tokens": 0,
                "budget_tokens": budget_tokens,
                "conversation_context": "",
                "calls": 0,
                "started_at": stamp,
                "updated_at": stamp,
                "error": "",
            }
            self.store.save(record)

        record["conversation_context"] = _merge_conversation_context(
            str(record.get("conversation_context") or ""),
            conversation_context,
            additional_context,
        )
        self.store.save(record)

        assert goal_id is not None
        if self.workspace is not None:
            record["workspace_root"] = str(self.workspace.root)
            self.store.save(record)

        self._emit_goal_event(
            "goal.start", node="Goal", status="Продолжаю цель" if resume else "Цель запущена",
            goal_id=goal_id, resumed=resume,
            completed_cycles=len(record.get("cycles") or []), cycle_limit=max_cycles,
        )

        runtime_issues = self._runtime_preflight()
        if runtime_issues:
            detail = "Goal runtime is not ready: " + "; ".join(runtime_issues)
            self._set_status(record, "blocked", accepted=False, error=detail)
            self.store.save(record)
            self._emit_goal_event(
                "goal.finish", node="Goal", status="Среда требует внимания",
                goal_id=goal_id, summary=detail,
            )
            return self._result(record)

        cancel = cancellation or CancellationToken()

        # A blocked verifier should be retryable after installing its runtime.
        # Re-run the last accepted artifact before asking the model for another diff.
        previous = record["cycles"][-1] if record.get("cycles") else None
        if resume and previous and previous.get("pipeline_accepted"):
            verification = previous.get("verification") or {}
            if verification.get("available") is False:
                self._emit_goal_event(
                    "goal.verify_start", node="Повторная проверка",
                    status="Проверяю сохранённый результат", goal_id=goal_id,
                    cycle_index=int(previous.get("index") or len(record["cycles"])),
                )
                resume_report = self.verifier.verify(
                    self.repo_root, previous.get("changed_files") or [], goal
                )
                previous["verification"] = resume_report.to_dict()
                self._emit_goal_event(
                    "goal.verify_finish", node="Повторная проверка",
                    status=("Проверка пройдена" if resume_report.passed is True else
                            "Проверка недоступна" if resume_report.passed is None else
                            "Проверка нашла ошибки"),
                    goal_id=goal_id,
                    cycle_index=int(previous.get("index") or len(record["cycles"])),
                    summary=_safe_excerpt(resume_report.feedback(), limit=700),
                )
                self._set_status(record, "running", error="")
                if resume_report.passed is True:
                    self._complete(record)
                    self._emit_goal_event(
                        "goal.finish", node="Goal", status="Цель завершена",
                        goal_id=goal_id, summary="Сохранённый результат прошёл проверку.",
                    )
                    return self._result(record)
                if resume_report.passed is None:
                    self._set_status(record, "blocked", accepted=False,
                                     error=resume_report.feedback() or "required verifier is unavailable")
                    self.store.save(record)
                    self._emit_goal_event(
                        "goal.finish", node="Goal", status="Цель заблокирована",
                        goal_id=goal_id, goal_status="blocked",
                        summary=_safe_excerpt(resume_report.feedback(), limit=700),
                    )
                    return self._result(record)
                self.store.save(record)

        transient_retries = 0
        for _ in range(max_cycles):
            if cancel.cancelled:
                self._set_status(record, "cancelled", error=cancel.reason or "cancelled")
                break

            tokens_used = max(0, int(record.get("tokens") or 0))
            budget_remaining = _remaining_goal_budget(budget_tokens, tokens_used)
            if budget_tokens and budget_remaining == 0:
                message = (
                    f"Goal token budget exhausted ({tokens_used}/{budget_tokens}); "
                    "increase budget_tokens to resume."
                )
                self._set_status(record, "blocked", accepted=False, error=message)
                self.store.save(record)
                self._emit_goal_event(
                    "goal.budget_exhausted",
                    node=f"Цикл {len(record.get('cycles') or []) + 1}",
                    status="Остановлено: исчерпан бюджет токенов",
                    goal_id=goal_id, tokens_used=tokens_used,
                    budget_tokens=budget_tokens,
                )
                break

            pending_run_id = str(record.get("active_run_id") or "") if resume else ""
            cycle_index = (
                int(record.get("active_cycle_index") or len(record.get("cycles") or []) + 1)
                if pending_run_id else len(record.get("cycles") or []) + 1
            )
            run_id = pending_run_id or f"{goal_id}-c{cycle_index}-{uuid.uuid4().hex[:6]}"
            feedback = self._last_feedback(record)
            task_prompt = self._cycle_prompt(goal, feedback)
            record["active_run_id"] = run_id
            record["active_cycle_index"] = cycle_index
            self._set_status(record, "running", accepted=False, error="")
            self.store.save(record)
            self._emit_goal_event(
                "goal.cycle_start", node=f"Цикл {cycle_index} из {max_cycles}",
                status="Агент вносит изменения", goal_id=goal_id,
                cycle_index=cycle_index, cycle_limit=max_cycles,
                resumed=bool(pending_run_id),
            )
            started = time.monotonic()
            try:
                result = self.pipeline.run(
                    task_prompt,
                    run_id=run_id,
                    files=files,
                    symbols=symbols,
                    budget_tokens=budget_remaining,
                    use_cache=False,
                    dry_run=False,
                    use_subagents=use_subagents,
                    react=True,
                    max_fix_iterations=max_fix_iterations,
                    approve=approve,
                    cancellation=cancel,
                    resume=bool(pending_run_id),
                    conversation_context=str(record.get("conversation_context") or ""),
                )
            except Exception as exc:  # noqa: BLE001 - preserve a resumable failure record
                record["active_run_id"] = ""
                record["active_cycle_index"] = 0
                cycle = GoalCycle(
                    index=cycle_index,
                    run_id=run_id,
                    pipeline_accepted=False,
                    summary="pipeline execution raised an exception",
                    error=f"{type(exc).__name__}: {str(exc)[:700]}",
                    duration_ms=(time.monotonic() - started) * 1000,
                )
                record.setdefault("cycles", []).append(cycle.to_dict())
                record["error"] = cycle.error
                self._set_status(
                    record,
                    "cancelled" if cancel.cancelled else "failed",
                    error=cancel.reason if cancel.cancelled else cycle.error,
                )
                self.store.save(record)
                self._emit_goal_event(
                    "goal.cycle_finish", node=f"Цикл {cycle_index}",
                    status="Изменения не завершены", goal_id=goal_id,
                    cycle_index=cycle_index,
                    summary=_safe_excerpt(cycle.error, limit=700),
                )
                break

            accepted = bool(getattr(result, "accepted", False)) and str(
                getattr(result, "status", "") or ""
            ) != "failed"
            changed = list(getattr(result, "changed_files", []) or [])
            report: Optional[VerificationReport] = None
            error = str(getattr(result, "error", "") or "")
            if accepted:
                self._emit_goal_event(
                    "goal.verify_start", node=f"Цикл {cycle_index} из {max_cycles}",
                    status="Проверяю результат", goal_id=goal_id,
                    cycle_index=cycle_index, cycle_limit=max_cycles,
                )
                report = self.verifier.verify(self.repo_root, changed, goal)
                self._emit_goal_event(
                    "goal.verify_finish", node=f"Цикл {cycle_index} из {max_cycles}",
                    status=("Проверка пройдена" if report.passed is True else
                            "Проверка недоступна" if report.passed is None else
                            "Проверка нашла ошибки"),
                    goal_id=goal_id, cycle_index=cycle_index,
                    cycle_limit=max_cycles, passed=report.passed,
                    summary=_safe_excerpt(report.feedback(), limit=700),
                )
            elif not error:
                error = self._pipeline_feedback(result)

            # A rejected cycle used to carry only the pipeline's own reason, and
            # the verifier was never consulted — so the next cycle was told
            # "rejected" and not what was wrong with the artifact.  Measured: a
            # page with a duplicated stylesheet and a stray </style> in the body
            # was rejected three cycles running, each cycle re-deriving the same
            # mistake, because nothing ever said "the body contains CSS text".
            #
            # The cheap subset runs here: syntax and the HTML audit, no test
            # suite and no browser.  It is the part that is a pure function of
            # the file, so it costs milliseconds and cannot itself fail for
            # environmental reasons.  Its findings are appended to the error,
            # which is what the next cycle reads.
            if not accepted and changed:
                cheap = self._cheap_verification(changed, goal)
                if cheap:
                    error = (error + "\n" if error else "") + cheap
                    self._emit_goal_event(
                        "goal.verify_on_reject",
                        node=f"Цикл {cycle_index} из {max_cycles}",
                        status="Проверяю отклонённый результат",
                        goal_id=goal_id, cycle_index=cycle_index,
                        summary=_safe_excerpt(cheap, limit=700),
                    )

            # A provider that is throttling us has not judged the work.  Measured
            # live: two runs in parallel exhausted the quota, every cycle failed
            # with GF-RATE-429, and the goal burned all three cycles in under a
            # minute and reported "cycle limit reached before verification
            # passed" — a statement about the work that was really a statement
            # about the quota.  A transient failure waits and retries the same
            # cycle; it does not consume one.
            if not accepted and _is_transient_provider_error(error):
                if transient_retries < _MAX_TRANSIENT_RETRIES:
                    transient_retries += 1
                    delay = min(60.0, 5.0 * (2 ** (transient_retries - 1)))
                    self._emit_goal_event(
                        "goal.rate_limited", node=f"Цикл {cycle_index} из {max_cycles}",
                        status=f"Провайдер ограничил запросы, жду {delay:.0f}с",
                        goal_id=goal_id, cycle_index=cycle_index,
                        retry=transient_retries, delay_s=delay,
                        summary=_safe_excerpt(error, limit=300),
                    )
                    record["active_run_id"] = ""
                    record["active_cycle_index"] = 0
                    self._set_status(record, "running", accepted=False, error=error)
                    self.store.save(record)
                    if _wait_or_cancel(cancel, delay):
                        self._set_status(record, "cancelled", error=cancel.reason or "cancelled")
                        break
                    continue
                self._set_status(
                    record, "blocked", accepted=False,
                    error=("the provider kept rate-limiting after "
                           f"{_MAX_TRANSIENT_RETRIES} retries; the work was not judged: "
                           + _safe_excerpt(error, limit=400)),
                )
                self.store.save(record)
                break
            transient_retries = 0

            cycle = GoalCycle(
                index=cycle_index,
                run_id=run_id,
                pipeline_accepted=accepted,
                changed_files=changed,
                diff_stats=complete_file_stats(
                    str(getattr(result, "final_diff", "") or getattr(result, "diff", "") or ""),
                    changed,
                ),
                summary=str(getattr(result, "summary", "") or "")[:1200],
                verification=report.to_dict() if report is not None else None,
                tokens=int(getattr(result, "tokens", 0) or 0),
                calls=int(getattr(result, "calls", 0) or 0),
                duration_ms=float(getattr(result, "duration_ms", 0.0) or 0.0),
                error=error[:900],
                output_fingerprint=_fingerprint_changed_files(self.repo_root, changed),
            )
            record.setdefault("cycles", []).append(cycle.to_dict())
            record["active_run_id"] = ""
            record["active_cycle_index"] = 0
            # A chat goal's output is the answer, and a caller reads it from the
            # top level of the result — not by parsing a diff block out of a
            # cycle summary.  Measured live: "What is 2+2?" completed with
            # ``answer: None`` while the sentence sat inside ``summary``.
            answer_text = str(getattr(result, "answer", "") or "")
            if answer_text:
                record["answer"] = answer_text
                record["answer_citations"] = list(
                    getattr(result, "answer_citations", []) or []
                )
                record["answer_searched"] = bool(
                    getattr(result, "answer_searched", False)
                )
            record["tokens"] = int(record.get("tokens", 0)) + cycle.tokens
            record["calls"] = int(record.get("calls", 0)) + cycle.calls
            record["updated_at"] = _now()

            if budget_tokens and cycle.tokens > budget_remaining:
                message = (
                    "Pipeline exceeded the remaining goal token budget "
                    f"({cycle.tokens}>{budget_remaining}); review usage accounting."
                )
                self._set_status(record, "blocked", accepted=False, error=message)
                self.store.save(record)
                self._emit_goal_event(
                    "goal.budget_exceeded", node=f"Цикл {cycle_index}",
                    status="Pipeline превысил оставшийся бюджет",
                    goal_id=goal_id, cycle_index=cycle_index,
                    cycle_tokens=cycle.tokens, budget_remaining=budget_remaining,
                )
                break

            self._emit_goal_event(
                "goal.cycle_finish", node=f"Цикл {cycle_index} из {max_cycles}",
                status=("Проверка пройдена" if report and report.passed is True else
                        "Нужна дополнительная доработка" if accepted and report and report.passed is False else
                        "Проверка недоступна" if report and report.passed is None else
                        "Изменения не применены"),
                goal_id=goal_id, cycle_index=cycle_index,
                cycle_limit=max_cycles, accepted=accepted,
                summary=(_safe_excerpt(report.feedback(), limit=700) if report
                         else _safe_excerpt(error, limit=700)),
            )

            previous_cycle = record["cycles"][-2] if len(record["cycles"]) >= 2 else {}
            if _repeated_failed_goal_output(cycle.to_dict(), previous_cycle):
                message = (
                    "Goal stopped after the same output and failure repeated; "
                    "review the saved workspace or change the task."
                )
                self._set_status(record, "needs_attention", accepted=False, error=message)
                self.store.save(record)
                self._emit_goal_event(
                    "goal.no_progress", node=f"Цикл {cycle_index}",
                    status="Остановлено: результат не изменился",
                    goal_id=goal_id, cycle_index=cycle_index,
                    output_fingerprint=cycle.output_fingerprint,
                )
                break

            if accepted and report is not None:
                if report.passed is True:
                    self._complete(record)
                    break
                if report.passed is None:
                    self._set_status(
                        record, "blocked", accepted=False,
                        error=report.feedback() or "one or more required verifiers are unavailable",
                    )
                    self.store.save(record)
                    break
                self._set_status(record, "running", accepted=False, error=report.feedback())
            else:
                if "declined by the user" in error.lower():
                    self._set_status(record, "needs_attention", accepted=False, error=error)
                    self.store.save(record)
                    break
                self._set_status(
                    record, "running", accepted=False,
                    error=error or "pipeline did not accept a change",
                )
            self.store.save(record)

        if record.get("status") == "running":
            last_feedback = self._last_feedback(record)
            detail = "cycle limit reached before verification passed"
            if last_feedback:
                detail += "; last cycle: " + last_feedback[:700]
            self._set_status(
                record, "needs_attention", accepted=False, error=detail,
            )
        self.store.save(record)
        final_status = str(record.get("status") or "unknown")
        self._emit_goal_event(
            "goal.finish", node="Goal",
            status={
                "completed": "Цель завершена",
                "blocked": "Цель заблокирована",
                "needs_attention": "Нужна проверка",
                "failed": "Цель завершилась с ошибкой",
                "cancelled": "Цель остановлена",
            }.get(final_status, "Цикл Goal завершён"),
            goal_id=goal_id, goal_status=final_status,
            cycle_count=len(record.get("cycles") or []),
            summary=_safe_excerpt(str(record.get("error") or ""), limit=700),
        )
        return self._result(record)

    def _emit_goal_event(self, event: str, **payload: Any) -> None:
        """Send lifecycle detail to the shared trace without risking the run."""
        trace = getattr(getattr(self.pipeline, "metrics", None), "trace", None)
        emit = getattr(trace, "event", None)
        if callable(emit):
            try:
                emit(event, **payload)
            except Exception:  # noqa: BLE001 - telemetry must never break a goal
                pass

    def _complete(self, record: dict[str, Any]) -> None:
        """Publish only a fully verified result, then mark the goal complete."""
        if self.workspace is None:
            self._set_status(record, "completed", accepted=True, error="")
            self.store.save(record)
            return

        changed_files: list[str] = []
        for cycle in record.get("cycles") or []:
            for path in cycle.get("changed_files") or []:
                if path not in changed_files:
                    changed_files.append(path)
        record["workspace_root"] = str(self.workspace.root)
        try:
            published = self.workspace.publish(changed_files)
        except Exception as exc:  # noqa: BLE001 - publication errors need an inspectable goal state
            self._set_status(
                record,
                "needs_attention",
                accepted=False,
                error=(
                    "verification passed, but publishing to the project failed: "
                    f"{type(exc).__name__}: {exc}"
                ),
            )
            self.store.save(record)
            return

        record["published_files"] = published
        record["workspace_root"] = ""
        self._set_status(record, "completed", accepted=True, error="")
        self.store.save(record)
        self.workspace.cleanup_project_copy()

    def _goal_exists(self, goal_id: str) -> bool:
        try:
            self.store.load(goal_id)
        except (ValueError, OSError, json.JSONDecodeError):
            return False
        return True

    def _runtime_preflight(self) -> tuple[str, ...]:
        """Provision verifiers before spending model calls on a Goal."""
        if not isinstance(self.verifier, WorkspaceVerifier):
            return ()
        from gigaforge.runtime_dependencies import (
            ensure_browser_runtime,
            ensure_goal_support_packages,
        )

        issues = list(ensure_goal_support_packages(auto_install=True, timeout_s=60))
        if self.verifier.require_browser:
            status = ensure_browser_runtime(auto_install=True, timeout_s=180)
            if not status.available:
                issues.append("browser runtime: " + status.detail)
        return tuple(issues)

    @staticmethod
    def _set_status(
        record: dict[str, Any],
        status: str,
        *,
        accepted: Optional[bool] = None,
        error: Optional[str] = None,
    ) -> None:
        record["status"] = status
        record["updated_at"] = _now()
        if accepted is not None:
            record["accepted"] = bool(accepted)
        if error is not None:
            record["error"] = str(error)[:1200]

    @staticmethod
    def _last_feedback(record: dict[str, Any]) -> str:
        cycles = record.get("cycles") or []
        if not cycles:
            return ""
        latest = cycles[-1]
        verification = latest.get("verification") or {}
        checks = verification.get("checks") or []
        failures = [
            f"- {check.get('name')}: {check.get('status')} — {check.get('summary', '')}"
            for check in checks
            if check.get("required") and check.get("status") == "failed"
        ]
        if failures:
            return "\n".join(failures)[:3500]
        return str(latest.get("error") or "")[:1800]

    @staticmethod
    def _cycle_prompt(goal: str, feedback: str) -> str:
        prompt = goal.strip()
        if feedback:
            prompt += (
                "\n\nLONG-LIVED GOAL MODE — CONTINUE THE EXISTING TASK. "
                "The previous cycle did not complete. Inspect the current workspace "
                "and fix the reported pipeline, patch, or execution failure before "
                "continuing. Do not repeat a rejected change unchanged. Preserve the "
                "original goal.\nPrevious cycle feedback:\n"
                f"{feedback[:3500]}"
            )
        return prompt

    def _cheap_verification(self, changed: Sequence[str], goal: str) -> str:
        """The deterministic part of verification, for a cycle that was rejected.

        Only checks that are a pure function of the file: Python syntax and the
        HTML structure audit.  No test suite (slow, and a red suite is the
        pipeline's own gate) and no browser (needs a binary that may be absent).

        Returns a short, actionable block, or ``""`` when there is nothing to
        say — an empty string is the honest answer for a rejected cycle whose
        files are structurally fine, and inventing a complaint would send the
        next cycle chasing a phantom.
        """
        try:
            from gigaforge.core.goal import WorkspaceVerifier

            verifier = WorkspaceVerifier(require_browser=False)
            root = Path(self.repo_root).resolve()
            paths = verifier._changed_paths(root, changed)
            lines: list[str] = []
            for path in paths:
                suffix = path.suffix.lower()
                if suffix == ".py" and path.is_file():
                    check = verifier._command_check(
                        "Python syntax",
                        [sys.executable, "-m", "py_compile", str(path)],
                        root,
                    )
                    if check.status == "failed":
                        lines.append(f"- {path.name}: {check.summary}")
                elif suffix in {".html", ".htm"} and path.is_file():
                    check = verifier._audit_html(root, path)
                    if check.status == "failed":
                        lines.append(f"- {path.name}: {check.summary}")
            if not lines:
                return ""
            return "Structural problems found in the rejected result:\n" + "\n".join(lines)
        except Exception as exc:  # noqa: BLE001 - a diagnostic must not break the loop
            return f"(cheap verification unavailable: {str(exc)[:160]})"

    @staticmethod
    def _pipeline_feedback(result: Any) -> str:
        if getattr(result, "error", ""):
            return str(result.error)[:1500]
        nodes = getattr(result, "nodes", []) or []
        for node in reversed(nodes):
            detail = node.get("reason") or node.get("error")
            if detail:
                return str(detail)[:1500]
        return "the pipeline did not produce an accepted change"

    @staticmethod
    def _result(record: dict[str, Any]) -> GoalResult:
        cycles = [GoalCycle(**cycle) for cycle in record.get("cycles", [])]
        return GoalResult(
            goal_id=str(record.get("goal_id") or ""),
            goal=str(record.get("goal") or ""),
            status=str(record.get("status") or "failed"),
            accepted=bool(record.get("accepted")),
            cycles=cycles,
            tokens=int(record.get("tokens", 0) or 0),
            budget_tokens=int(record.get("budget_tokens", 0) or 0),
            calls=int(record.get("calls", 0) or 0),
            started_at=str(record.get("started_at") or ""),
            updated_at=str(record.get("updated_at") or ""),
            error=str(record.get("error") or ""),
            workspace_root=str(record.get("workspace_root") or ""),
            published_files=list(record.get("published_files") or []),
            answer=str(record.get("answer") or ""),
            answer_citations=list(record.get("answer_citations") or []),
            answer_searched=bool(record.get("answer_searched")),
        )


def _is_transient_provider_error(error: str) -> bool:
    """True when the failure is the provider throttling us, not the work.

    A 429 (or a 5xx from the gateway) says nothing about the artifact.  Treating
    it as a failed cycle made a goal burn its whole cycle budget in under a
    minute and then report "cycle limit reached before verification passed" —
    a verdict on the work that was really a verdict on the quota.
    """
    low = (error or "").lower()
    return any(
        marker in low
        for marker in (
            "gf-rate-429",
            "429",
            "too many requests",
            "rate limit",
            "ratelimit",
            "gf-upstream-5",
            "502",
            "503",
            "504",
            "service unavailable",
            "temporarily unavailable",
        )
    )


def _fingerprint_changed_files(root: Path, changed_files: Sequence[str]) -> str:
    """Hash the current contents of the changed paths without following escapes.

    Goal cycles share one workspace.  Comparing only the model summary or diff
    text misses cases where different diffs produce the same tree; hashing the
    resulting files gives the no-progress guard a stable, content-based signal.
    """
    root = Path(root).resolve()
    digest = hashlib.sha256()
    paths = sorted(
        {str(raw).strip().replace("\\", "/") for raw in changed_files if str(raw).strip()}
    )
    for rel in paths:
        digest.update(rel.encode("utf-8", errors="replace"))
        digest.update(b"\0")
        relative = Path(rel)
        if relative.is_absolute() or ".." in relative.parts:
            digest.update(b"<unsafe-path>\0")
            continue
        candidate = root / relative
        try:
            resolved = candidate.resolve()
            resolved.relative_to(root)
        except (OSError, ValueError):
            digest.update(b"<outside-workspace>\0")
            continue
        if candidate.is_symlink():
            digest.update(b"<symlink>\0")
            continue
        if not resolved.is_file():
            digest.update(b"<missing>\0")
            continue
        try:
            with resolved.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(chunk)
        except OSError:
            digest.update(b"<unreadable>\0")
        digest.update(b"\0")
    return digest.hexdigest()


def _remaining_goal_budget(budget_tokens: int, tokens_used: int) -> int:
    """Return this goal's remaining allowance, keeping zero as "unlimited"."""
    budget_tokens = max(0, int(budget_tokens))
    if budget_tokens == 0:
        return 0
    return max(0, budget_tokens - max(0, int(tokens_used)))


def _repeated_failed_goal_output(
    current: Mapping[str, Any], previous: Mapping[str, Any]
) -> bool:
    """Whether two adjacent cycles produced the same failed workspace result.

    An unavailable verifier is not a failed result: callers should block or
    resume after provisioning it, rather than treating the missing tool as
    evidence that another model cycle cannot help.
    """
    def failed(cycle: Mapping[str, Any]) -> bool:
        if not bool(cycle.get("pipeline_accepted")):
            return True
        verification = cycle.get("verification")
        return isinstance(verification, dict) and verification.get("passed") is False

    fingerprint = str(current.get("output_fingerprint") or "")
    return bool(
        failed(current)
        and failed(previous)
        and fingerprint
        and fingerprint == previous.get("output_fingerprint")
        and bool(current.get("pipeline_accepted"))
        == bool(previous.get("pipeline_accepted"))
        and current.get("verification") == previous.get("verification")
        and str(current.get("error") or "") == str(previous.get("error") or "")
    )


def _wait_or_cancel(cancel: Any, delay: float) -> bool:
    """Sleep for *delay* seconds, returning True if the run was cancelled.

    ``CancellationToken`` has no ``wait``; polling it in short slices keeps a
    cancel responsive without adding a method to the token.
    """
    remaining = max(0.0, float(delay))
    while remaining > 0:
        if getattr(cancel, "cancelled", False):
            return True
        step = min(0.5, remaining)
        time.sleep(step)
        remaining -= step
    return bool(getattr(cancel, "cancelled", False))


def _merge_conversation_context(
    existing: str,
    conversation_context: str = "",
    additional_context: str = "",
    *,
    limit: int = 8000,
) -> str:
    """Keep earlier context and explicit clarifications bounded across resumes."""
    parts = [str(existing or "").strip()]
    for label, value in (
        ("Earlier conversation", conversation_context),
        ("User clarification", additional_context),
    ):
        text = str(value or "").strip()
        if text and not any(text == part or text in part for part in parts if part):
            parts.append(f"{label}:\n{text}")
    combined = "\n\n".join(part for part in parts if part)
    limit = max(0, int(limit))
    return combined[-limit:] if limit else ""






def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")
