"""Structured records produced by firewall diff validation."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from gigaforge.l0.lint import Diagnostic

from .diff import ApplyResult


@dataclass
class SignatureChange:
    """A symbol whose callable interface changed."""

    name: str
    qualified_name: str
    path: str
    kind: str
    before: str
    after: str

    def describe(self) -> str:
        return f"{self.qualified_name} ({self.path}): {self.before!r} -> {self.after!r}"

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "qualified_name": self.qualified_name,
            "path": self.path,
            "kind": self.kind,
            "before": self.before,
            "after": self.after,
        }


@dataclass
class CallerBreak:
    """A call site that a signature change left stale."""

    callee: str
    caller_name: str
    caller_path: str
    caller_line: int
    reason: str

    def describe(self) -> str:
        return f"{self.caller_path}:{self.caller_line} {self.caller_name}() calls {self.callee} — {self.reason}"

    def to_dict(self) -> dict[str, Any]:
        return {
            "callee": self.callee,
            "caller_name": self.caller_name,
            "caller_path": self.caller_path,
            "caller_line": self.caller_line,
            "reason": self.reason,
        }


@dataclass
class RepairRequest:
    """Everything the agent needs to fix its diff, in one place.

    ``text`` is the prompt-ready rendering; the structured fields exist so the
    caller can log, metric and branch on each failure class separately.
    """

    attempt: int
    reason: str
    diagnostics: list[Diagnostic] = field(default_factory=list)
    signature_changes: list[SignatureChange] = field(default_factory=list)
    caller_breaks: list[CallerBreak] = field(default_factory=list)
    missing_symbols: list[str] = field(default_factory=list)
    apply_errors: list[str] = field(default_factory=list)
    parse_error: str = ""
    files: list[str] = field(default_factory=list)
    hints: list[str] = field(default_factory=list)

    # ── rendering ────────────────────────────────────────────────────────
    @property
    def text(self) -> str:
        parts: list[str] = [f"Your diff was rejected (attempt {self.attempt}): {self.reason}."]
        if self.parse_error:
            parts.append(f"\n## Diff could not be parsed\n{self.parse_error}")
        if self.apply_errors:
            parts.append(
                "\n## The diff did not apply\n" + "\n".join(f"- {e}" for e in self.apply_errors)
            )
        fatal = [
            d for d in self.diagnostics if d.code.startswith(("E9", "F82", "GF"))
        ]
        if fatal:
            parts.append(
                "\n## Fatal diagnostics (must be fixed)\n"
                + "\n".join(f"- {d.code} {d.line}:{d.column} {d.message}" for d in fatal)
            )
        style = [d for d in self.diagnostics if d not in fatal]
        if style:
            parts.append(
                "\n## Style diagnostics (non-blocking)\n"
                + "\n".join(f"- {d.code} {d.line}:{d.column} {d.message}" for d in style[:10])
            )
        if self.signature_changes:
            parts.append(
                "\n## Signatures you changed\n"
                + "\n".join(f"- {c.describe()}" for c in self.signature_changes)
            )
        if self.caller_breaks:
            parts.append(
                "\n## Call sites you left stale (update these in the diff)\n"
                + "\n".join(f"- {b.describe()}" for b in self.caller_breaks)
            )
        if self.missing_symbols:
            parts.append(
                "\n## Referenced but not defined\n"
                + "\n".join(f"- {s}" for s in self.missing_symbols)
            )
        if self.hints:
            parts.append("\n## Do this next\n" + "\n".join(f"- {h}" for h in self.hints))
        if self.files:
            parts.append("\n## Files in your diff\n" + ", ".join(self.files))
        parts.append(
            "\nEmit the COMPLETE corrected unified diff (all files, all hunks, "
            "with correct @@ counts). Do not include prose."
        )
        return "\n".join(parts)

    def to_dict(self) -> dict[str, Any]:
        return {
            "attempt": self.attempt,
            "reason": self.reason,
            "parse_error": self.parse_error,
            "apply_errors": list(self.apply_errors),
            "diagnostics": [d.to_dict() for d in self.diagnostics],
            "signature_changes": [c.to_dict() for c in self.signature_changes],
            "caller_breaks": [b.to_dict() for b in self.caller_breaks],
            "missing_symbols": list(self.missing_symbols),
            "files": list(self.files),
            "hints": list(self.hints),
            "text": self.text,
        }


@dataclass
class Attempt:
    """The record of one validation pass."""

    attempt: int
    accepted: bool
    apply: Optional[ApplyResult] = None
    repair: Optional[RepairRequest] = None
    diagnostics: list[Diagnostic] = field(default_factory=list)
    signature_changes: list[SignatureChange] = field(default_factory=list)
    caller_breaks: list[CallerBreak] = field(default_factory=list)
    missing_symbols: list[str] = field(default_factory=list)
    rolled_back: bool = False
    changed_files: list[str] = field(default_factory=list)
    dry_run: bool = False

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "attempt": self.attempt,
            "accepted": self.accepted,
            "changed_files": list(self.changed_files),
            "diagnostics_count": len(self.diagnostics),
            "signature_changes": [c.to_dict() for c in self.signature_changes],
            "caller_breaks": [b.to_dict() for b in self.caller_breaks],
            "missing_symbols": list(self.missing_symbols),
            "rolled_back": self.rolled_back,
            "dry_run": self.dry_run,
        }
        if self.apply is not None:
            out["apply"] = self.apply.to_dict()
        if self.repair is not None:
            out["repair"] = self.repair.to_dict()
        return out


@dataclass
class ValidationOutcome:
    """The result of the whole validate-and-repair loop."""

    accepted: bool
    attempts: list[Attempt] = field(default_factory=list)
    retries_used: int = 0
    max_retries: int = 2
    applied: bool = False
    final_diff: str = ""
    changed_files: list[str] = field(default_factory=list)
    reason: str = ""

    @property
    def tries(self) -> int:
        return len(self.attempts)

    @property
    def last_repair(self) -> Optional[RepairRequest]:
        for attempt in reversed(self.attempts):
            if attempt.repair is not None:
                return attempt.repair
        return None

    def to_dict(self) -> dict[str, Any]:
        return {
            "accepted": self.accepted,
            "tries": self.tries,
            "retries_used": self.retries_used,
            "max_retries": self.max_retries,
            "applied": self.applied,
            "reason": self.reason,
            "changed_files": list(self.changed_files),
            "attempts": [a.to_dict() for a in self.attempts],
        }
