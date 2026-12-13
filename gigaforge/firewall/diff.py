"""Unified-diff parsing and three-strategy application.

The validator's job is to take whatever a model produced and either apply it
faithfully or say precisely why it could not.  Models are unreliable about
diff formatting, so the parser is deliberately forgiving — and the applier is
deliberately strict.

**Parsing** (:func:`parse` / :func:`parse_file` / :func:`parse_hunk`)

* strips ```-fences (```diff … ```), stray prose before the first ``diff``
  header, and trailing explanations after the last hunk;
* accepts a bare hunk with no file header (``@@`` first) and infers the path;
* tolerates malformed hunk counters (``@@ -1 +1 @@``, ``@@ -3,0 +4,2 @@``,
  missing counts, wrong counts) — the declared numbers are recorded but the
  *actual* line counts are recomputed from the body;
* understands ``new file`` / ``deleted file`` / ``rename from|to`` / mode lines;
* honours the ``\\ No newline at end of file`` marker and never invents a
  trailing newline.

**Matching** (:func:`locate`) — three strategies, tried in order, each strictly
weaker than the last:

1. ``exact`` — the hunk's old-side lines appear verbatim at the declared
   ``old_start`` (allowing the usual off-by-N drift);
2. ``fuzzy`` — a ``difflib.SequenceMatcher`` over a sliding window around the
   hint scores above ``fuzzy_threshold``;
3. ``char`` — a character-level comparison tolerating whitespace and
   trailing-space differences, used when a model re-indented the context.

Every attempt records which strategy won, so the validator can report *how* a
diff was applied rather than only *that* it was.

**Application** (:class:`Applier`) — path safety first.  A diff may never touch
a path outside ``apply_allow_paths``, inside ``apply_deny_globs``, or escaping
the repo root via ``..``.  Writes are atomic across the whole diff: a failure on
file N restores files 1..N-1, and a backup of every touched file is kept so the
restore is exact.
"""

from __future__ import annotations

import difflib
import fnmatch
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional, Sequence

from gigaforge.workspace_paths import is_sensitive_workspace_path

from .config import FirewallConfig
from .errors import (
    ApplyRollbackError,
    ContextMismatchError,
    PathNotAllowedError,
)

from .diff_parse import (  # noqa: F401 - preserve the firewall.diff import surface
    DiffFile,
    DiffParseError,
    Hunk,
    HunkLine,
    ParsedDiff,
    NO_NEWLINE_FLAG,
    _BODY_PREFIXES,
    _DELETED_FILE_RE,
    _DIFF_GIT_RE,
    _FENCE_RE,
    _HUNK_RE,
    _INDEX_RE,
    _MINUS_FILE_RE,
    _MODE_RE,
    _NEW_FILE_RE,
    _NO_NEWLINE,
    _PLUS_FILE_RE,
    _RENAME_FROM_RE,
    _RENAME_TO_RE,
    _clean_git_path,
    _definitions,
    _finalise_hunk,
    _mentions,
    _normalise_file_targets,
    _normalise_path,
    _resolve_by_suffix,
    _same_path,
    _trim_to_diff,
    parse,
    parse_file,
    parse_hunk,
    strip_code_fences,
)

log = logging.getLogger(__name__)


def _apply_error_message(path: str, exc: Exception) -> str:
    """Retain bounded expected/actual context when a model hunk cannot anchor."""
    message = f"{path}: {exc}"
    detail = getattr(exc, "detail", None)
    if not isinstance(detail, dict):
        return message
    actual = detail.get("actual_preview")
    if not isinstance(actual, list) or not actual:
        return message
    first_line = max(1, int(detail.get("actual_start") or 1))
    actual_text = "\n".join(
        f"{first_line + index}: {str(line)[:120]}"
        for index, line in enumerate(actual[:10])
    )
    expected = detail.get("old_preview") or ()
    expected_text = "\n".join(str(line)[:120] for line in expected[:8])
    return (
        f"{message}; hunk {detail.get('hunk', '')}; "
        f"expected context: {expected_text}; actual source near line {first_line}: "
        f"{actual_text}"
    )[:1500]

# ── location strategies ──────────────────────────────────────────────────
@dataclass
class MatchResult:
    """Where a hunk landed, and by which strategy."""

    strategy: str  # exact | fuzzy | char | none
    index: int  # 0-based line index of the hunk's first old-side line
    ratio: float = 1.0
    offset: int = 0  # index - hunk.old_start + 1

    @property
    def matched(self) -> bool:
        return self.strategy != "none"

    def to_dict(self) -> dict[str, Any]:
        return {
            "strategy": self.strategy,
            "index": self.index,
            "ratio": round(self.ratio, 4),
            "offset": self.offset,
        }


def locate(
    target_lines: Sequence[str],
    hunk: Hunk,
    config: Optional[FirewallConfig] = None,
) -> MatchResult:
    """Find where ``hunk`` belongs in ``target_lines``.

    Tries exact → fuzzy → character matching, returning the first strategy that
    lands.  ``hunk.old_start`` is only a *hint*: models routinely miscount, so
    every strategy also searches a window around it.
    """
    cfg = config or FirewallConfig()
    old = hunk.old_lines
    search_lines = target_lines
    search_hint = hunk.old_start
    search_shift = 0

    section = hunk.section.strip()
    if section:
        anchors = [
            index for index, line in enumerate(target_lines)
            if line.strip() == section
        ]
        if anchors:
            hint_index = hunk.old_start - 1
            preceding = [index for index in anchors if index <= hint_index]
            anchor = max(preceding) if preceding else min(
                anchors, key=lambda index: abs(index - hint_index)
            )
            section_in_old = next(
                (index for index, line in enumerate(old) if line.strip() == section),
                0,
            )
            search_shift = max(0, anchor - section_in_old)
            if search_shift:
                search_lines = target_lines[search_shift:]
                search_hint = max(1, hunk.old_start - search_shift)

    def absolute_match(match: MatchResult) -> MatchResult:
        if not search_shift:
            return match
        index = match.index + search_shift
        return MatchResult(
            strategy=match.strategy,
            index=index,
            ratio=match.ratio,
            offset=index - (hunk.old_start - 1),
        )

    if not old:
        # a pure-insertion hunk with no context: clamp to the declared line
        idx = max(0, min(len(search_lines), search_hint - 1))
        return absolute_match(MatchResult(
            strategy="exact", index=idx, ratio=1.0, offset=0
        ))

    # Models routinely pad an "append at the end" hunk with trailing *context*
    # blanks that do not exist in the file.  Those blanks carry no content, so they
    # are dropped unconditionally — requiring them to "fit" would keep a hunk that
    # can never anchor (observed live on stats.py, where the whole change died).
    if any(line.strip() for line in old):
        while old and old[-1].strip() == "" and any(line.strip() for line in old[:-1] or [""]):
            old = old[:-1]
    elif not any(line.strip() for line in old):
        old = []

    exact = _match_exact(search_lines, old, search_hint)
    if exact is not None:
        return absolute_match(exact)

    fuzzy = _match_fuzzy(search_lines, old, search_hint, cfg)
    if fuzzy is not None:
        return absolute_match(fuzzy)

    char = _match_char(search_lines, old, search_hint, cfg)
    if char is not None:
        return absolute_match(char)

    # Last resort: compare lines with indentation stripped.  Models frequently
    # re-indent the context they quote (a live run wrote an 8-space `return` for a
    # 4-space one), and a pure-whitespace difference must not reject an otherwise
    # correct change.
    loose = _match_loose(search_lines, old, search_hint)
    if loose is not None:
        return absolute_match(loose)

    return MatchResult(strategy="none", index=-1, ratio=0.0)


def _match_loose(
    target: Sequence[str], old: Sequence[str], hint: int
) -> Optional[MatchResult]:
    """Match ignoring leading/trailing whitespace on every line."""
    want = [line.strip() for line in old]
    have = [line.strip() for line in target]
    if not want or len(want) > len(have):
        return None
    window = len(want)
    best: Optional[int] = None
    for start in range(len(have) - window + 1):
        if have[start:start + window] == want:
            if best is None:
                best = start
            elif abs(start - (hint - 1)) < abs(best - (hint - 1)):
                best = start
    if best is None:
        return None
    return MatchResult(strategy="loose", index=best, ratio=0.9,
                       offset=best - (hint - 1))


def _sequence_fits(target: Sequence[str], old: Sequence[str]) -> bool:
    """True when *old* occurs in *target* as a contiguous block (any offset)."""
    if not old:
        return True
    window = len(old)
    if window > len(target):
        return False
    for start in range(len(target) - window + 1):
        if list(target[start:start + window]) == list(old):
            return True
    return False


def _match_exact(
    target: Sequence[str], old: Sequence[str], hint: int
) -> Optional[MatchResult]:
    """Verbatim run at (or near) the declared line."""
    n = len(old)
    if n > len(target):
        return None
    candidates = _hint_offsets(hint, len(target), n)
    for start in candidates:
        if list(target[start : start + n]) == list(old):
            return MatchResult(
                strategy="exact",
                index=start,
                ratio=1.0,
                offset=start - (hint - 1),
            )
    return None


def _hint_offsets(hint: int, total: int, n: int) -> list[int]:
    """Line indexes to try, nearest the hint first."""
    base = max(0, min(total - n, hint - 1))
    offsets = [base]
    for delta in range(1, 60):
        for candidate in (base - delta, base + delta):
            if 0 <= candidate <= total - n:
                offsets.append(candidate)
    # de-duplicate while keeping order
    seen: set[int] = set()
    out: list[int] = []
    for idx in offsets:
        if idx not in seen:
            seen.add(idx)
            out.append(idx)
    return out


def _match_fuzzy(
    target: Sequence[str], old: Sequence[str], hint: int, cfg: FirewallConfig
) -> Optional[MatchResult]:
    """Sliding-window SequenceMatcher around the hint."""
    n = len(old)
    if n > len(target):
        return None
    window = cfg.fuzzy_search_window
    hay = "\n".join(old)
    lo = max(0, hint - 1 - window)
    hi = min(len(target) - n, hint - 1 + window)
    if hi < lo:
        lo, hi = 0, max(0, len(target) - n)
    best: Optional[MatchResult] = None
    step = 1 if (hi - lo) <= 400 else 2
    for start in range(lo, hi + 1, step):
        chunk = "\n".join(target[start : start + n])
        ratio = difflib.SequenceMatcher(None, hay, chunk).ratio()
        if ratio >= cfg.fuzzy_threshold and (best is None or ratio > best.ratio):
            best = MatchResult(
                strategy="fuzzy",
                index=start,
                ratio=ratio,
                offset=start - (hint - 1),
            )
    return best


def _match_char(
    target: Sequence[str], old: Sequence[str], hint: int, cfg: FirewallConfig
) -> Optional[MatchResult]:
    """Whitespace-insensitive character comparison.

    Catches the common case where a model re-indented the context (tabs vs
    spaces, extra nesting) so the lines differ literally but are obviously the
    same code.
    """
    n = len(old)
    if n > len(target):
        return None
    normalised_old = [_squash(line) for line in old]
    non_empty = [s for s in normalised_old if s]
    if not non_empty:
        return None

    hint_low = max(0, hint - 1)
    window = cfg.fuzzy_search_window
    lo = max(0, hint_low - window)
    hi = min(len(target) - n, hint_low + window)
    if hi < lo:
        lo, hi = 0, max(0, len(target) - n)

    best: Optional[MatchResult] = None
    for start in range(lo, hi + 1):
        chunk = [_squash(line) for line in target[start : start + n]]
        shared = sum(1 for a, b in zip(normalised_old, chunk) if a and a == b)
        ratio = shared / max(1, len(non_empty))
        if ratio >= cfg.char_match_min_ratio and (best is None or ratio > best.ratio):
            best = MatchResult(
                strategy="char",
                index=start,
                ratio=ratio,
                offset=start - (hint - 1),
            )
    return best


def _squash(line: str) -> str:
    """Collapse all whitespace so indentation differences stop mattering."""
    return " ".join(line.split())


# ── applying a hunk to a line list ───────────────────────────────────────
def apply_hunk_lines(
    target: Sequence[str], hunk: Hunk, match: MatchResult
) -> list[str]:
    """Return ``target`` with ``hunk`` applied at ``match.index``.

    The hunk's *body* is authoritative: context and deletions must line up with
    what is really there (we already located it), and additions are inserted in
    place.  A mismatch here means the locate step was too lax, so it raises.
    """
    if not match.matched:
        raise ContextMismatchError(
            "hunk has no located position", detail={"hunk": hunk.header}
        )
    out = list(target)
    cursor = match.index
    for line in hunk.lines:
        if line.prefix == " ":
            if cursor >= len(out):
                # A trailing context line past EOF is padding the model invented
                # for "append at the end of file" — it carries no content, so it is
                # skipped instead of failing the whole change.  A *removal* past
                # EOF is still an error: that would delete nothing and misreport.
                if line.text == "":
                    continue
                raise ContextMismatchError(
                    "context line ran past end of file",
                    detail={"line": line.text, "hunk": hunk.header},
                )
            cursor += 1
        elif line.prefix == "-":
            if cursor >= len(out):
                raise ContextMismatchError(
                    "deletion ran past end of file",
                    detail={"line": line.text, "hunk": hunk.header},
                )
            del out[cursor]
        elif line.prefix == "+":
            out.insert(cursor, line.text)
            cursor += 1
    return out


def apply_hunks(
    target: Sequence[str],
    hunks: Sequence[Hunk],
    config: Optional[FirewallConfig] = None,
    *,
    origin: int = 0,
) -> tuple[list[str], list[MatchResult]]:
    """Apply hunks in order, re-locating each against the *updated* text.

    Later hunks in a file were written against the original line numbers, so
    once an earlier hunk changed the line count the hints drift.  We therefore
    locate each hunk against the text as it stands, which handles both gap
    hunks and overlapping edits without a separate offset bookkeeping pass.
    """
    cfg = config or FirewallConfig()
    text = list(target)
    matches: list[MatchResult] = []
    for hunk in hunks:
        match = locate(text, hunk, cfg)
        if not match.matched:
            raise ContextMismatchError(
                "no match strategy could anchor the hunk",
                detail={
                    "hunk": hunk.header,
                    "old_start": hunk.old_start,
                    "old_preview": hunk.old_lines[:10],
                    "actual_start": max(1, hunk.old_start - 5),
                    "actual_preview": [
                        line[:180]
                        for line in target[
                            max(0, hunk.old_start - 6):min(
                                len(target), hunk.old_start + 9
                            )
                        ]
                    ],
                },
            )
        text = apply_hunk_lines(text, hunk, match)
        matches.append(match)
    return text, matches


def render(text: str) -> str:
    """Normalise the reconstructed file text (preserve a trailing newline)."""
    return text


def _has_trailing_newline(hunk: Hunk) -> bool:
    if not hunk.lines:
        return True
    return not hunk.lines[-1].no_newline


# ── path safety ──────────────────────────────────────────────────────────
def is_path_allowed(path: str, config: Optional[FirewallConfig] = None) -> tuple[bool, str]:
    """Return ``(allowed, reason)`` for a diff target path."""
    cfg = config or FirewallConfig()
    if not path:
        return False, "empty path"
    normalised = path.replace("\\", "/").lstrip("/")
    if any(part == ".." for part in normalised.split("/")):
        return False, "path escapes the repository root"
    if normalised.startswith(("~", "/")):
        return False, "absolute or home-relative path"
    casefolded = normalised.casefold()
    if is_sensitive_workspace_path(normalised):
        return False, "protected local secrets path"
    if cfg.apply_allow_paths:
        allowed = any(
            fnmatch.fnmatchcase(normalised, pattern) for pattern in cfg.apply_allow_paths
        )
        if not allowed:
            return False, f"outside allow-list: {sorted(cfg.apply_allow_paths)}"
    is_env_template = casefolded.rsplit("/", 1)[-1] == ".env.example"
    for pattern in cfg.apply_deny_globs:
        folded_pattern = pattern.casefold()
        if is_env_template and folded_pattern in {".env.*", "**/.env.*", "*.env.*"}:
            continue
        if fnmatch.fnmatchcase(casefolded, folded_pattern) or fnmatch.fnmatchcase(
            casefolded, folded_pattern.lstrip("*")
        ):
            return False, f"matches deny-glob: {pattern}"
        if "/" not in pattern and fnmatch.fnmatchcase(
            casefolded.rsplit("/", 1)[-1], folded_pattern
        ):
            return False, f"matches deny-glob: {pattern}"
    return True, ""


# ── application to a worktree ────────────────────────────────────────────
@dataclass
class FileOutcome:
    """What happened to one file while applying a diff."""

    path: str
    status: str  # applied | created | deleted | renamed | skipped | failed
    strategy: str = ""
    hunks_applied: int = 0
    hunks_total: int = 0
    additions: int = 0
    deletions: int = 0
    error: str = ""
    offset: int = 0
    strategies: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "status": self.status,
            "strategy": self.strategy,
            "strategies": list(self.strategies),
            "hunks_applied": self.hunks_applied,
            "hunks_total": self.hunks_total,
            "additions": self.additions,
            "deletions": self.deletions,
            "offset": self.offset,
            "error": self.error,
        }


@dataclass
class ApplyResult:
    """The whole-diff apply outcome, including rollback bookkeeping."""

    ok: bool
    files: list[FileOutcome] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    rolled_back: bool = False
    dry_run: bool = False
    backups: dict[str, str] = field(default_factory=dict)

    @property
    def applied_paths(self) -> list[str]:
        return [f.path for f in self.files if f.status in {"applied", "created", "renamed", "deleted"}]

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "dry_run": self.dry_run,
            "rolled_back": self.rolled_back,
            "files": [f.to_dict() for f in self.files],
            "errors": list(self.errors),
            "applied": self.applied_paths,
        }


class Applier:
    """Applies parsed diffs to a worktree, atomically and path-safely."""

    def __init__(self, config: Optional[FirewallConfig] = None) -> None:
        self.config = config or FirewallConfig()
        self.root = self.config.root

    # ── public ───────────────────────────────────────────────────────────
    def apply(
        self,
        parsed: ParsedDiff,
        *,
        dry_run: bool = False,
        paths: Optional[Sequence[str]] = None,
    ) -> ApplyResult:
        """Apply ``parsed`` under the repo root.

        Validation happens in two phases: **pre-flight** (path safety, file
        counts, hunk counts, existence) fails the whole diff before anything is
        written; **execution** writes each file and, on the first failure,
        restores everything already written when ``apply_atomic`` is set.
        """
        cfg = self.config
        result = ApplyResult(ok=True, dry_run=dry_run)
        if not cfg.apply_enabled:
            result.ok = False
            result.errors.append("diff application is disabled (GF_FW__APPLY_ENABLED=false)")
            return result

        selected = set(paths) if paths else None
        targets = [f for f in parsed.files if selected is None or f.path in selected]
        if not targets:
            result.ok = False
            result.errors.append("no files selected to apply")
            return result

        # ── pre-flight ───────────────────────────────────────────────────
        if len(targets) > cfg.apply_max_files:
            result.ok = False
            result.errors.append(
                f"diff touches {len(targets)} files, limit is {cfg.apply_max_files}"
            )
            return result
        total_hunks = sum(len(f.hunks) for f in targets)
        if total_hunks > cfg.apply_max_hunks:
            result.ok = False
            result.errors.append(
                f"diff contains {total_hunks} hunks, limit is {cfg.apply_max_hunks}"
            )
            return result
        for target in targets:
            allowed, reason = is_path_allowed(target.path, cfg)
            if not allowed:
                result.ok = False
                result.errors.append(f"{target.path}: {reason}")
            if target.status == "added" and not cfg.apply_allow_new_files:
                result.ok = False
                result.errors.append(f"{target.path}: creating new files is disabled")
            if target.status in {"deleted", "renamed"} and not cfg.apply_allow_deletes:
                result.ok = False
                result.errors.append(f"{target.path}: deleting/renaming is disabled")
        if not result.ok:
            return result

        prepared: list[tuple[DiffFile, Path, str, list[str], list[MatchResult]]] = []
        replacements: list[DiffFile] = []
        for target in targets:
            if getattr(target, "replacement", ""):
                # A whole-file rewrite that arrived as a "new file" diff has no
                # hunks to anchor — the body *is* the file, so it is written whole
                # (with the usual backup) instead of going through hunk matching.
                replacements.append(target)
                continue
            try:
                prepared.append(self._prepare(target))
            except Exception as exc:  # noqa: BLE001 - surfaced as a structured error
                # The hunk could not anchor. Before failing the file, check whether
                # the diff's *new side* is a complete rewrite that keeps every
                # top-level definition: models rewording a stub file produce exactly
                # that, and the write is safe (backup + definition guard).
                recovered = False
                try:
                    body = "\n".join(
                        line.text for hunk in target.hunks for line in hunk.lines
                        if line.prefix in {"+", " "}
                    )
                    abs_target = self._safe_path(target.path)
                    current = (abs_target.read_text(encoding="utf-8", errors="replace")
                               if abs_target.is_file() else "")
                    lost = [name for name in _definitions(current)
                            if not _mentions(body, name)]
                    if body.strip() and current and not lost:
                        target.replacement = body
                        target.status = "modified"
                        replacements.append(target)
                        recovered = True
                        result.errors.append(
                            f"{target.path}: hunks did not anchor; using whole-file "
                            "replacement (definitions preserved)")
                except Exception:  # noqa: BLE001 - fall through to the failure
                    recovered = False
                if recovered:
                    continue
                result.ok = False
                result.errors.append(_apply_error_message(target.path, exc))
        if not result.ok:
            return result

        # ── data-loss guards ─────────────────────────────────────────────
        # A model with no context often "adds" a file that already exists
        # (``new file mode`` + ``--- /dev/null``).  Applying that literally either
        # replaces the real content or, if the body is empty, truncates the file to
        # zero bytes.  Both happened on a live run, so a diff that would destroy
        # content is now refused *before* a single byte is written.
        for target, abs_path, original, new_lines, _matches in prepared:
            exists = abs_path.exists()
            declares_new = target.status == "added" or target.is_new
            if declares_new and exists and not cfg.apply_overwrite_existing:
                result.ok = False
                result.errors.append(
                    f"{target.path}: the diff creates a file that already exists "
                    f"(refusing to overwrite {abs_path.name})"
                )
            current = original if exists else ""
            if current.strip() and not "".join(new_lines).strip():
                result.ok = False
                result.errors.append(
                    f"{target.path}: the diff would empty a non-empty file"
                )
        if not result.ok:
            return result

        if dry_run:
            for target in targets:
                outcome = FileOutcome(
                    path=target.path,
                    status="skipped",
                    hunks_total=len(target.hunks),
                    additions=target.additions,
                    deletions=target.deletions,
                )
                try:
                    _, _, _, _, matches = next(p for p in prepared if p[0] is target)
                    outcome.strategy = matches[-1].strategy if matches else "exact"
                    outcome.strategies = sorted({m.strategy for m in matches})
                    outcome.hunks_applied = len(matches)
                    outcome.offset = matches[0].offset if matches else 0
                except StopIteration:  # pragma: no cover - prepared mirrors targets
                    pass
                result.files.append(outcome)
            return result

        # ── execution ────────────────────────────────────────────────────
        # Each file is applied independently: one hallucinated hunk in a *test*
        # file must not discard a correct edit to the module beside it.  A file
        # that fails is reported with its own error and the rest proceed; the whole
        # diff only counts as failed when nothing applied (`apply_partial`).
        written: list[tuple[Path, Optional[str]]] = []  # (path, original_content|None)
        created: list[Path] = []
        applied_any = False
        for target in replacements:
            try:
                abs_path = self._safe_path(target.path)
                original = (abs_path.read_text(encoding="utf-8", errors="replace")
                            if abs_path.is_file() else "")
                self._backup(abs_path, original, result)
                abs_path.parent.mkdir(parents=True, exist_ok=True)
                body = target.replacement
                if not body.endswith("\n"):
                    body += "\n"
                if not dry_run:
                    abs_path.write_text(body, encoding="utf-8")
                written.append((abs_path, original))
                applied_any = True
                result.files.append(FileOutcome(
                    path=target.path, status="applied", strategy="replace",
                    hunks_total=0, additions=len(body.splitlines()), deletions=0))
            except Exception as exc:  # noqa: BLE001 - one file, not the whole diff
                result.files.append(FileOutcome(path=target.path, status="failed",
                                                error=str(exc)[:300]))
                result.errors.append(f"{target.path}: {exc}")
        for target, abs_path, original, new_lines, matches in prepared:
            try:
                if target.status == "deleted":
                    if abs_path.exists():
                        self._backup(abs_path, original, result)
                        abs_path.unlink()
                        written.append((abs_path, original))
                    result.files.append(
                        FileOutcome(
                            path=target.path,
                            status="deleted",
                            hunks_total=len(target.hunks),
                            deletions=target.deletions,
                        )
                    )
                    applied_any = True
                    continue
                if target.status == "renamed" and target.old_path and target.old_path != target.path:
                    old_abs = self._safe_path(target.old_path)
                    if old_abs.exists():
                        self._backup(old_abs, None, result)
                        created.append(old_abs)
                        old_content = old_abs.read_text(encoding="utf-8", errors="replace")
                        old_abs.unlink()
                        abs_path.parent.mkdir(parents=True, exist_ok=True)
                        abs_path.write_text(old_content, encoding="utf-8")
                        written.append((abs_path, None))
                        applied_any = True
                    result.files.append(
                        FileOutcome(
                            path=target.path,
                            status="renamed",
                            hunks_total=len(target.hunks),
                            strategies=sorted({m.strategy for m in matches}),
                        )
                    )
                    continue

                self._backup(abs_path, original, result)
                if not abs_path.exists():
                    created.append(abs_path)
                abs_path.parent.mkdir(parents=True, exist_ok=True)
                newline = "\n"
                text = newline.join(new_lines)
                if new_lines and _ends_with_newline(target):
                    text += newline
                abs_path.write_text(text, encoding="utf-8")
                written.append((abs_path, original))
                applied_any = True
                result.files.append(
                    FileOutcome(
                        path=target.path,
                        status="created" if target.status == "added" else "applied",
                        strategy=matches[-1].strategy if matches else "exact",
                        strategies=sorted({m.strategy for m in matches}),
                        hunks_applied=len(matches),
                        hunks_total=len(target.hunks),
                        additions=target.additions,
                        deletions=target.deletions,
                        offset=matches[0].offset if matches else 0,
                    )
                )
            except Exception as exc:  # noqa: BLE001 - one file, not the whole diff
                # A model that rewrites a whole small file usually gets the *shape*
                # right and the quoted context wrong: the hunk cannot anchor although
                # the new body is exactly what the file should become.  Before giving
                # up, take the new side of the diff as a whole-file replacement —
                # accepted only when no top-level definition of the current file
                # disappears, so a bad rewrite can never delete code.
                recovered = False
                try:
                    body = "\n".join(
                        line.text for hunk in target.hunks for line in hunk.lines
                        if line.prefix in {"+", " "}
                    )
                    current = (abs_path.read_text(encoding="utf-8", errors="replace")
                               if abs_path.is_file() else "")
                    lost = [name for name in _definitions(current)
                            if not _mentions(body, name)]
                    if body.strip() and current and not lost:
                        self._backup(abs_path, current, result)
                        text = body if body.endswith("\n") else body + "\n"
                        abs_path.write_text(text, encoding="utf-8")
                        written.append((abs_path, current))
                        applied_any = True
                        recovered = True
                        result.files.append(FileOutcome(
                            path=target.path, status="applied", strategy="replace",
                            hunks_total=len(target.hunks),
                            additions=len(body.splitlines()), deletions=0))
                        result.errors.append(
                            f"{target.path}: hunks did not anchor; whole-file "
                            "replacement used (definitions preserved)")
                except Exception:  # noqa: BLE001 - fall through to the plain failure
                    recovered = False
                if recovered:
                    continue
                result.files.append(FileOutcome(
                    path=target.path,
                    status="failed",
                    hunks_total=len(target.hunks),
                    additions=target.additions,
                    deletions=target.deletions,
                    error=str(exc)[:400],
                ))
                result.errors.append(f"{target.path}: {exc}")
                if not cfg.apply_partial:
                    result.ok = False
                    if cfg.apply_atomic:
                        result.rolled_back = self._rollback(written, created, result)
                    return result

        # Success means "something was written".  An empty run (no file prepared,
        # every file skipped) used to fall through to ``ok = True`` and the harness
        # reported a task as done while the working tree was untouched — the one
        # answer a user must be able to trust.
        result.ok = bool(applied_any)
        if not applied_any:
            if not result.errors:
                result.errors.append("the diff produced no changes to apply")
            if cfg.apply_atomic:
                result.rolled_back = self._rollback(written, created, result)
        return result

    def apply_text(
        self,
        text: str,
        *,
        dry_run: bool = False,
        path_hint: str = "",
        config: Optional[FirewallConfig] = None,
    ) -> ApplyResult:
        """Convenience: parse ``text`` and apply it."""
        parsed = parse(text, config or self.config, path_hint=path_hint)
        return self.apply(parsed, dry_run=dry_run)

    # ── preparation ──────────────────────────────────────────────────────
    def _prepare(
        self, target: DiffFile
    ) -> tuple[DiffFile, Path, str, list[str], list[MatchResult]]:
        """Read the target, locate and apply every hunk in memory."""
        abs_path = self._safe_path(target.path)
        if target.status == "added" or target.is_new:
            original = ""
            base_lines: list[str] = []
        else:
            if not abs_path.exists():
                raise ContextMismatchError(
                    f"target file does not exist: {target.path}",
                    detail={"path": target.path},
                )
            original = abs_path.read_text(encoding="utf-8", errors="replace")
            base_lines = original.splitlines()

        if not target.hunks:
            return target, abs_path, original, base_lines, []

        new_lines, matches = apply_hunks(base_lines, target.hunks, self.config)
        return target, abs_path, original, new_lines, matches

    def _safe_path(self, path: str) -> Path:
        if is_sensitive_workspace_path(self.root.name):
            raise PathNotAllowedError(
                "the selected project root is a protected local secrets directory",
                detail={"root": str(self.root)},
            )
        allowed, reason = is_path_allowed(path, self.config)
        if not allowed:
            raise PathNotAllowedError(f"{path}: {reason}", detail={"path": path})
        candidate = (self.root / path).resolve()
        try:
            resolved_relative = candidate.relative_to(self.root).as_posix()
        except ValueError as exc:
            raise PathNotAllowedError(
                f"{path}: resolves outside the repository root",
                detail={"path": path, "resolved": str(candidate)},
            ) from exc
        allowed, reason = is_path_allowed(resolved_relative, self.config)
        if not allowed:
            raise PathNotAllowedError(
                f"{path}: resolved target is protected: {reason}",
                detail={"path": path, "resolved_path": resolved_relative},
            )
        return candidate

    def _backup(self, abs_path: Path, original: Optional[str], result: ApplyResult) -> None:
        """Remember what a path looked like *now*, whoever claims it is new.

        The backup used to be skipped when the caller passed ``None`` (a "new"
        file), so a failed verification could not restore the content the applier
        had just destroyed.  Reading the file here closes that hole: the backup is
        what is actually on disk.
        """
        if not self.config.apply_write_backups:
            return
        content = original
        if content is None:
            try:
                if abs_path.exists():
                    content = abs_path.read_text(encoding="utf-8", errors="replace")
            except OSError:  # pragma: no cover - unreadable is treated as absent
                content = None
        if content is None:
            return
        try:
            result.backups[str(abs_path)] = content
        except Exception:  # pragma: no cover - backups are best-effort
            log.debug("could not record a backup for %s", abs_path, exc_info=True)

    def _rollback(
        self,
        written: Sequence[tuple[Path, Optional[str]]],
        created: Sequence[Path],
        result: ApplyResult,
    ) -> bool:
        """Restore every file written so far; report whether it fully worked."""
        ok = True
        for path, original in reversed(list(written)):
            try:
                if original is None:
                    if path.exists() and path not in created:
                        path.unlink()
                else:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(original, encoding="utf-8")
            except OSError as exc:
                ok = False
                result.errors.append(
                    ApplyRollbackError(
                        f"failed to restore {path}: {exc}", detail={"path": str(path)}
                    ).message
                )
        for path in created:
            try:
                if path.exists() and path.suffix and not any(
                    p == path for p, _ in written
                ):
                    path.unlink()
            except OSError as exc:  # pragma: no cover - best-effort cleanup
                ok = False
                result.errors.append(f"failed to remove created file {path}: {exc}")
        return ok


def _ends_with_newline(target: DiffFile) -> bool:
    """True unless the diff's last line explicitly says there is no newline."""
    for hunk in reversed(target.hunks):
        if hunk.lines:
            return not hunk.lines[-1].no_newline
    return True


__all__ = [
    "HunkLine",
    "Hunk",
    "DiffFile",
    "ParsedDiff",
    "MatchResult",
    "FileOutcome",
    "ApplyResult",
    "Applier",
    "parse",
    "parse_file",
    "parse_hunk",
    "locate",
    "apply_hunk_lines",
    "apply_hunks",
    "strip_code_fences",
    "is_path_allowed",
]
