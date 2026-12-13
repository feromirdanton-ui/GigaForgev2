"""Unified-diff data models and tolerant parsing."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional, Sequence

from .config import FirewallConfig
from .errors import DiffParseError


_DIFF_GIT_RE = re.compile(r"^diff --git\s+(?P<a>\S+)\s+(?P<b>\S+)\s*$")
_HUNK_RE = re.compile(
    r"^@@\s+-(?P<old_start>\d+)(?:,(?P<old_count>\d+))?\s+"
    r"\+(?P<new_start>\d+)(?:,(?P<new_count>\d+))?\s*@@(?P<tail>.*)$"
)
_MINUS_FILE_RE = re.compile(r"^---\s+(?P<path>.+?)(?:\t.*)?$")
_PLUS_FILE_RE = re.compile(r"^\+\+\+\s+(?P<path>.+?)(?:\t.*)?$")
_RENAME_FROM_RE = re.compile(r"^rename from\s+(?P<src>.+)$")
_RENAME_TO_RE = re.compile(r"^rename to\s+(?P<dst>.+)$")
_NEW_FILE_RE = re.compile(r"^new file mode\s+(?P<mode>\d+)$")
_DELETED_FILE_RE = re.compile(r"^deleted file mode\s+(?P<mode>\d+)$")
_INDEX_RE = re.compile(r"^index\s+[0-9a-fA-F]+\.\.[0-9a-fA-F]+(?:\s+\d+)?$")
_MODE_RE = re.compile(r"^(?P<which>old|new) mode\s+(?P<mode>\d+)$")
_NO_NEWLINE = "\\ No newline at end of file"
_FENCE_RE = re.compile(r"^\s*(?:```+|~~~+)\s*(?P<lang>[\w+-]*)\s*$")

#: Line prefixes that carry meaning inside a hunk body.
_BODY_PREFIXES = (" ", "+", "-")
#: Sentinel used when a hunk terminator is absent.
NO_NEWLINE_FLAG = r"\ No newline at end of file"


# ── data model ───────────────────────────────────────────────────────────
@dataclass
class HunkLine:
    """One body line with its diff prefix preserved (``' '``, ``'+'``, ``'-'``)."""

    prefix: str
    text: str
    no_newline: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {"prefix": self.prefix, "text": self.text, "no_newline": self.no_newline}


@dataclass
class Hunk:
    """A parsed ``@@`` hunk."""

    old_start: int
    old_count: int
    new_start: int
    new_count: int
    lines: list[HunkLine] = field(default_factory=list)
    section: str = ""
    header: str = ""
    #: Recomputed from the body — the declared counters are frequently wrong.
    actual_old: int = 0
    actual_new: int = 0

    @property
    def counters_ok(self) -> bool:
        return self.old_count == self.actual_old and self.new_count == self.actual_new

    @property
    def old_lines(self) -> list[str]:
        """The old-side text of this hunk (context + deletions)."""
        return [ln.text for ln in self.lines if ln.prefix in (" ", "-")]

    @property
    def new_lines(self) -> list[str]:
        """The new-side text of this hunk (context + additions)."""
        return [ln.text for ln in self.lines if ln.prefix in (" ", "+")]

    def to_dict(self) -> dict[str, Any]:
        return {
            "old_start": self.old_start,
            "old_count": self.old_count,
            "new_start": self.new_start,
            "new_count": self.new_count,
            "actual_old": self.actual_old,
            "actual_new": self.actual_new,
            "section": self.section,
            "additions": sum(1 for ln in self.lines if ln.prefix == "+"),
            "deletions": sum(1 for ln in self.lines if ln.prefix == "-"),
            "lines": [ln.to_dict() for ln in self.lines],
        }


@dataclass
class DiffFile:
    """One file's worth of changes."""

    path: str
    old_path: str = ""
    status: str = "modified"  # modified | added | deleted | renamed
    hunks: list[Hunk] = field(default_factory=list)
    binary: bool = False
    mode_old: str = ""
    mode_new: str = ""
    is_new: bool = False
    #: Whole-file content for a rewrite that arrived as a 'new file' diff.
    replacement: str = ""
    is_delete: bool = False
    header_seen: bool = False

    @property
    def additions(self) -> int:
        return sum(1 for h in self.hunks for ln in h.lines if ln.prefix == "+")

    @property
    def deletions(self) -> int:
        return sum(1 for h in self.hunks for ln in h.lines if ln.prefix == "-")

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "old_path": self.old_path or self.path,
            "status": self.status,
            "binary": self.binary,
            "additions": self.additions,
            "deletions": self.deletions,
            "hunks": [h.to_dict() for h in self.hunks],
        }


@dataclass
class ParsedDiff:
    """The full parse result plus the diagnostics the validator needs."""

    files: list[DiffFile] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    stripped_fences: bool = False
    dropped_preamble_lines: int = 0

    @property
    def ok(self) -> bool:
        return bool(self.files) and any(f.hunks or f.binary or f.is_delete for f in self.files)

    @property
    def paths(self) -> list[str]:
        return [f.path for f in self.files]

    def hunk_count(self) -> int:
        return sum(len(f.hunks) for f in self.files)

    def to_dict(self) -> dict[str, Any]:
        return {
            "files": [f.to_dict() for f in self.files],
            "warnings": list(self.warnings),
            "stripped_fences": self.stripped_fences,
            "dropped_preamble_lines": self.dropped_preamble_lines,
            "files_count": len(self.files),
            "hunk_count": self.hunk_count(),
        }


# ── fence stripping ──────────────────────────────────────────────────────
def strip_code_fences(text: str) -> tuple[str, bool]:
    """Remove ``` / ~~~ fences, keeping only the fenced body.

    Returns ``(clean_text, stripped)``.  A diff is usually the single fenced
    block in a model's reply, so when at least one fence is found we prefer the
    *largest* fenced body that looks like a diff; otherwise we fall back to the
    whole text with any fence lines removed.
    """
    if "```" not in text and "~~~" not in text:
        return text, False

    lines = text.splitlines()
    blocks: list[list[str]] = []
    current: Optional[list[str]] = None
    fence_count = 0
    outside: list[str] = []

    for line in lines:
        match = _FENCE_RE.match(line)
        if match:
            fence_count += 1
            if current is None:
                current = []
            else:
                blocks.append(current)
                current = None
            continue
        if current is not None:
            current.append(line)
        else:
            outside.append(line)
    if current is not None:  # unterminated fence: treat the tail as a block
        blocks.append(current)

    if not blocks:
        # only stray fence markers; drop them and scan the remainder
        return "\n".join(outside), True

    def looks_like_diff(block: Sequence[str]) -> int:
        text_block = "\n".join(block)
        score = 0
        if _DIFF_GIT_RE.search(text_block):
            score += 3
        if "@@" in text_block:
            score += 2
        if text_block.startswith(("---", "+++", "@@", "diff ")):
            score += 2
        score += min(2, sum(1 for ln in block if ln[:1] in _BODY_PREFIXES) // 5)
        return score

    best = max(blocks, key=lambda b: (looks_like_diff(b), len(b)))
    if looks_like_diff(best) == 0 and outside:
        # no fenced block is diff-like; fall back to everything minus fences
        merged = "\n".join([*outside])
        return merged, True
    return "\n".join(best), True


def _trim_to_diff(text: str) -> tuple[str, int]:
    """Drop prose before the first diff-ish line; return ``(text, dropped)``."""
    lines = text.splitlines()
    start = None
    for idx, line in enumerate(lines):
        if (
            _DIFF_GIT_RE.match(line)
            or line.startswith("--- ")
            or _HUNK_RE.match(line)
            or _INDEX_RE.match(line)
        ):
            start = idx
            break
    if start is None:
        return text, 0
    return "\n".join(lines[start:]), start


# ── parsing ──────────────────────────────────────────────────────────────
def parse(text: str, config: Optional[FirewallConfig] = None, *, path_hint: str = "") -> ParsedDiff:
    """Parse a unified diff, tolerating fences, prose and bad counters."""
    cfg = config or FirewallConfig()
    result = ParsedDiff()
    if not text or not text.strip():
        raise DiffParseError("empty diff", detail={"reason": "empty"})

    body = text
    if cfg.strip_code_fences:
        body, stripped = strip_code_fences(body)
        result.stripped_fences = stripped
    body, dropped = _trim_to_diff(body)
    result.dropped_preamble_lines = dropped

    lines = body.splitlines()
    current: Optional[DiffFile] = None
    current_hunk: Optional[Hunk] = None
    pending_old = ""
    pending_new = ""

    def close_hunk() -> None:
        nonlocal current_hunk
        if current is not None and current_hunk is not None:
            _finalise_hunk(current_hunk)
            current.hunks.append(current_hunk)
        current_hunk = None

    def close_file() -> None:
        nonlocal current
        close_hunk()
        if current is not None:
            result.files.append(current)
        current = None

    for raw in lines:
        line = raw.rstrip("\n")

        header = _DIFF_GIT_RE.match(line)
        if header:
            close_file()
            a = _clean_git_path(header.group("a"))
            b = _clean_git_path(header.group("b"))
            current = DiffFile(path=b or a, old_path=a, header_seen=True)
            continue

        minus = _MINUS_FILE_RE.match(line)
        if minus and not line.startswith("---@"):
            # Remember the old path even when no ``diff --git`` header opened the
            # section.  Models usually emit a bare ``--- a`` / ``+++ b`` pair; the
            # old path is the only thing that tells an edit apart from a creation.
            pending_old = _clean_git_path(minus.group("path"))
            if current is not None and not current.header_seen and not current.path:
                current.path = pending_old
            continue

        plus = _PLUS_FILE_RE.match(line)
        if plus:
            pending_new = _clean_git_path(plus.group("path"))
            if current is None:
                # a bare ``--- / +++`` pair with no ``diff --git`` header
                current = DiffFile(path=pending_new, old_path=pending_old)
            elif not current.path or current.path == current.old_path:
                current.path = pending_new
                current.old_path = pending_old or current.old_path
            continue

        rename_from = _RENAME_FROM_RE.match(line)
        if rename_from and current is not None:
            current.old_path = rename_from.group("src").strip()
            current.status = "renamed"
            continue
        rename_to = _RENAME_TO_RE.match(line)
        if rename_to and current is not None:
            current.path = rename_to.group("dst").strip()
            current.status = "renamed"
            continue

        if _NEW_FILE_RE.match(line) and current is not None:
            current.is_new = True
            current.status = "added"
            continue
        if _DELETED_FILE_RE.match(line) and current is not None:
            current.is_delete = True
            current.status = "deleted"
            continue
        mode = _MODE_RE.match(line)
        if mode and current is not None:
            if mode.group("which") == "old":
                current.mode_old = mode.group("mode")
            else:
                current.mode_new = mode.group("mode")
            continue
        if _INDEX_RE.match(line) or line.startswith("similarity index"):
            continue
        if line.startswith("Binary files ") or line.startswith("GIT binary patch"):
            if current is not None:
                current.binary = True
                result.warnings.append(f"binary file skipped: {current.path}")
            continue

        hunk_match = _HUNK_RE.match(line)
        if hunk_match:
            close_hunk()
            if current is None:
                # a bare hunk: synthesise a file from the hint
                if not path_hint:
                    raise DiffParseError(
                        "hunk without a file header and no path hint",
                        detail={"line": line},
                    )
                current = DiffFile(path=path_hint, old_path=path_hint)
            current_hunk = Hunk(
                old_start=int(hunk_match.group("old_start")),
                old_count=int(hunk_match.group("old_count") or 1),
                new_start=int(hunk_match.group("new_start")),
                new_count=int(hunk_match.group("new_count") or 1),
                section=hunk_match.group("tail").strip(),
                header=line,
            )
            continue

        if current_hunk is not None:
            if line == _NO_NEWLINE or line.rstrip() == _NO_NEWLINE:
                if current_hunk.lines:
                    current_hunk.lines[-1].no_newline = True
                continue
            if not line:
                # an empty line inside a hunk body means a context blank line
                current_hunk.lines.append(HunkLine(prefix=" ", text=""))
                continue
            prefix = line[0]
            if prefix in _BODY_PREFIXES:
                current_hunk.lines.append(HunkLine(prefix=prefix, text=line[1:]))
                continue
            if prefix == "\\":
                continue
            # Anything else terminates the hunk (prose, next header, ...).
            close_hunk()
            continue

        # outside any hunk — ignore, but remember it as a warning when it is not
        # obviously structural
        if current is not None and line.strip() and not line.startswith(("---", "+++")):
            if len(result.warnings) < 20:
                result.warnings.append(f"ignored line: {line[:120]}")

    close_file()
    _normalise_file_targets(result, config)
    if not result.files:
        raise DiffParseError("no file sections found in diff", detail={"reason": "no_files"})
    return result


def _normalise_file_targets(parsed: ParsedDiff, config: Optional[FirewallConfig] = None) -> None:
    """Repair the two header mistakes models make most often.

    Models routinely write ``--- index1.html`` / ``+++ index1_new.html`` when they
    mean "edit index1.html", and they append a creation hunk (``@@ -0,0 +1,N @@``)
    under an existing file's header when they mean "create index2.html".  Both were
    observed on a live HTML task and both made an otherwise correct diff
    unapplicable — the run ended "not applied" with no file touched.

    A third, costlier mistake: the model prefixes every path with the repository's
    own folder name (``_site_demo/index.html``) after seeing that name in a prompt.
    The applier then creates *a nested copy of the repository* and the user sees
    "task done" with no files where they asked.  Absolute paths that point inside
    the root are rewritten relative for the same reason.

    Rules, in order:

    * every hunk is a pure insertion and the ``+++`` path differs -> the ``+++``
      path is the *new file* (creation);
    * otherwise, if the ``---`` path is not ``/dev/null`` and differs from ``+++``,
      the ``---`` path wins: the diff edits the file it started from, and the
      ``+++`` name was invented;
    * ``--- /dev/null`` always means "create the ``+++`` path".
    """
    root: Optional[Path] = None
    raw_root = str(getattr(config, "repo_root", "") or "") if config is not None else ""
    if raw_root:
        root = Path(raw_root)

    for diff_file in parsed.files:
        _normalise_path(diff_file, config, parsed)
        old_path = (diff_file.old_path or "").strip()
        new_path = (diff_file.path or "").strip()
        if not new_path:
            continue
        # Any diff that *declares* a new file while the file exists is a rewrite in
        # disguise — whether it used `/dev/null` or `new file mode`, and whatever the
        # parser made of the old side.  Accept it as a whole-file replacement when no
        # top-level definition of the existing file disappears.
        declares_new = bool(diff_file.is_new) or diff_file.status == "added"
        if declares_new and root is not None and (root / new_path).is_file():
            body = "\n".join(
                line.text for hunk in diff_file.hunks for line in hunk.lines
                if line.prefix in {"+", " "}
            )
            old_text = (root / new_path).read_text(encoding="utf-8", errors="replace")
            lost = [name for name in _definitions(old_text) if not _mentions(body, name)]
            if body.strip() and not lost:
                diff_file.status = "modified"
                diff_file.is_new = False
                diff_file.path = new_path
                diff_file.replacement = body
                parsed.warnings.append(
                    f"{new_path}: whole-file replacement (the diff declared a new "
                    "file, but it already exists)")
                continue
            parsed.warnings.append(
                f"{new_path}: 'new file' header for an existing file (would drop "
                f"{', '.join(lost[:3]) or 'everything'}) — send an edit diff instead")
            continue
        if old_path in {"/dev/null", "dev/null"}:
            # A model that "fills a stub" often sends `new file mode` / `/dev/null`
            # for a file that already exists.  That is a replacement, and refusing it
            # rejected every attempt of a live "implement the stubs" goal.  It is
            # accepted as a whole-file rewrite, but only when no top-level definition
            # of the existing file disappears — a rewrite must never delete code.
            if root is not None and (root / new_path).is_file():
                body = "\n".join(
                    line.text for hunk in diff_file.hunks for line in hunk.lines
                    if line.prefix in {"+", " "}
                )
                old_text = (root / new_path).read_text(encoding="utf-8", errors="replace")
                lost = [name for name in _definitions(old_text) if not _mentions(body, name)]
                if body.strip() and not lost:
                    diff_file.status = "modified"
                    diff_file.is_new = False
                    diff_file.replacement = body
                    parsed.warnings.append(
                        f"{new_path}: whole-file replacement (header said 'new file', "
                        "but the file exists)")
                else:
                    parsed.warnings.append(
                        f"{new_path}: 'new file' header for an existing file "
                        f"(would drop {', '.join(lost[:3]) or 'everything'}) — send an "
                        "edit diff instead")
            continue
        if _same_path(old_path, new_path):
            continue
        pure_insertion = bool(diff_file.hunks) and all(
            h.old_count == 0 and not h.old_lines for h in diff_file.hunks
        )
        if pure_insertion:
            diff_file.status = "added"
            diff_file.is_new = True
            # A model that "fills a stub" often sends `new file mode` / `/dev/null`
            # for a file that already exists.  That is a replacement, and refusing
            # it rejected every attempt of a live "implement the stubs" goal.
            # It is accepted as a whole-file rewrite, but only when no definition of
            # the existing file disappears — a rewrite must never delete code.
            if root is not None:
                target = root / new_path
                try:
                    exists = target.is_file()
                except OSError:
                    exists = False
                if exists:
                    body = "\n".join(
                        line.text for hunk in diff_file.hunks for line in hunk.lines
                        if line.prefix in {"+", " "}
                    )
                    old_text = target.read_text(encoding="utf-8", errors="replace")
                    lost = [name for name in _definitions(old_text)
                            if not _mentions(body, name)]
                    if body.strip() and not lost:
                        diff_file.status = "modified"
                        diff_file.is_new = False
                        diff_file.replacement = body
                        parsed.warnings.append(
                            f"{new_path}: whole-file replacement (the header said "
                            f"'new file' but the file exists)")
                        continue
                    parsed.warnings.append(
                        f"{new_path}: 'new file' header for an existing file "
                        f"(would drop {', '.join(lost[:3]) or 'everything'}) — "
                        "send an edit diff instead")
            continue
        # A pure-insertion hunk (`@@ -0,0 ...`) inside a file that also has real
        # edits belongs to *another* file the model forgot to open a header for.
        # Keeping it would append the other file's content to this one.
        stray = [h for h in diff_file.hunks if h.old_start == 0 and not h.old_lines]
        if stray and len(stray) < len(diff_file.hunks):
            diff_file.hunks = [h for h in diff_file.hunks if h not in stray]
            parsed.warnings.append(
                f"dropped {len(stray)} creation hunk(s) merged into {old_path}; "
                "each file needs its own 'diff --git' block"
            )
        # The file was renamed in the header but the body edits the original:
        # keep the original path so the hunks can anchor.
        parsed.warnings.append(
            f"edited {old_path} although the header named {new_path}"
        )
        diff_file.path = old_path
        diff_file.status = "modified"
        diff_file.is_new = False


def _normalise_path(diff_file: DiffFile, config: Optional[FirewallConfig],
                    parsed: ParsedDiff) -> None:
    """Rewrite a path that cannot be right: absolute-inside-root or repo-prefixed."""
    root = Path(str(getattr(config, "repo_root", "") or "")).resolve() if config else None
    patch_note = ""
    for attr in ("path", "old_path"):
        raw = str(getattr(diff_file, attr) or "").strip()
        if not raw:
            continue
        fixed = raw.replace("\\", "/")
        if fixed in {"/dev/null", "dev/null"}:
            continue
        candidate = Path(fixed)
        if candidate.is_absolute():
            if root is not None:
                try:
                    fixed = str(candidate.resolve().relative_to(root)).replace("\\", "/")
                    patch_note = "absolute path made repo-relative"
                except ValueError:
                    patch_note = "path points outside the repository"
        if root is not None and not Path(fixed).is_absolute():
            parts = fixed.lstrip("./").split("/")
            # ``_site_demo/index.html`` when the repo itself is ``_site_demo``.
            if len(parts) > 1 and parts[0].lower() == root.name.lower():
                fixed = "/".join(parts[1:])
                patch_note = "stripped a leading repository-folder segment"
            # A traceback in the issue names the file by its *installed* path:
            # ``/home/bbt/.virtualenvs/ispnext/lib/python3.6/site-packages/
            # django/db/utils.py``.  The model copies that path into the diff
            # header, and the applier then tries to create a directory tree
            # named ``home/bbt/...`` inside the repository.  Measured on
            # django__django-10554: the run burned its whole code budget on a
            # path that could never exist.  The file is in the repo under a
            # suffix of that path, so resolve it by suffix — deterministically,
            # and only when exactly one file matches.
            resolved = _resolve_by_suffix(fixed, root)
            if resolved and resolved != fixed:
                patch_note = f"resolved an installed path to {resolved}"
                fixed = resolved
        setattr(diff_file, attr, fixed)
    if patch_note:
        parsed.warnings.append(
            f"{diff_file.path}: {patch_note} (the model copied the folder name or "
            "an absolute path into the diff header)"
        )


def _resolve_by_suffix(path: str, root: Path) -> str:
    """Map an installed-file path onto the repository file it names.

    ``home/bbt/.virtualenvs/ispnext/lib/python3.6/site-packages/django/db/
    utils.py`` is not a repository path, but its tail is: ``django/db/utils.py``.
    The longest tail that exists in the repository wins, and only when exactly
    one file matches — a guess between two candidates would be worse than the
    error it replaces.
    """
    if not path or not root or not root.is_dir():
        return ""
    parts = [p for p in path.replace("\\", "/").split("/") if p and p != "."]
    if len(parts) < 2:
        return ""
    # Try the longest tail first: ``django/db/utils.py`` before ``db/utils.py``.
    for start in range(0, len(parts) - 1):
        tail = "/".join(parts[start:])
        candidate = root / tail
        if candidate.is_file():
            return tail
    # No exact tail: look for a unique file with the same basename and the same
    # last directory, which is what a site-packages path usually leaves.
    if len(parts) >= 2:
        wanted_dir, wanted_name = parts[-2], parts[-1]
        matches = [
            p.relative_to(root).as_posix()
            for p in root.rglob(wanted_name)
            if p.is_file() and p.parent.name == wanted_dir
            and not any(part in {".git", "node_modules", "__pycache__"} for part in p.parts)
        ]
        if len(matches) == 1:
            return matches[0]
    return ""


def _definitions(text: str) -> list[str]:
    """Top-level names a file defines (functions/classes), in order."""
    names: list[str] = []
    for line in text.splitlines():
        if line[:1].isspace():
            continue
        stripped = line.strip()
        for prefix in ("async def ", "def ", "class "):
            if stripped.startswith(prefix):
                name = stripped[len(prefix):].split("(", 1)[0].split(":", 1)[0].strip()
                if name and name.isidentifier() and name not in names:
                    names.append(name)
                break
    return names


def _mentions(text: str, name: str) -> bool:
    return re.search(rf"\b{re.escape(name)}\b", text) is not None


def _same_path(left: str, right: str) -> bool:
    return left.replace("\\", "/").lstrip("./").lower() == right.replace(
        "\\", "/"
    ).lstrip("./").lower()


def parse_file(text: str, config: Optional[FirewallConfig] = None) -> DiffFile:
    """Parse a single-file diff, raising when it contains more than one file."""
    parsed = parse(text, config)
    if len(parsed.files) != 1:
        raise DiffParseError(
            f"expected exactly one file, found {len(parsed.files)}",
            detail={"paths": parsed.paths},
        )
    return parsed.files[0]


def parse_hunk(text: str, config: Optional[FirewallConfig] = None) -> Hunk:
    """Parse a lone hunk (``@@`` first, no file header)."""
    cfg = config or FirewallConfig()
    body = text
    if cfg.strip_code_fences:
        body, _ = strip_code_fences(body)
    lines = body.splitlines()
    while lines and not _HUNK_RE.match(lines[0]):
        lines.pop(0)
    if not lines:
        raise DiffParseError("no @@ header found", detail={"reason": "no_hunk"})
    match = _HUNK_RE.match(lines[0])
    assert match is not None  # guarded by the loop above
    hunk = Hunk(
        old_start=int(match.group("old_start")),
        old_count=int(match.group("old_count") or 1),
        new_start=int(match.group("new_start")),
        new_count=int(match.group("new_count") or 1),
        section=match.group("tail").strip(),
        header=lines[0],
    )
    for line in lines[1:]:
        if _HUNK_RE.match(line):
            break
        if line.rstrip() == _NO_NEWLINE:
            if hunk.lines:
                hunk.lines[-1].no_newline = True
            continue
        if not line:
            hunk.lines.append(HunkLine(prefix=" ", text=""))
            continue
        if line[0] in _BODY_PREFIXES:
            hunk.lines.append(HunkLine(prefix=line[0], text=line[1:]))
    _finalise_hunk(hunk)
    return hunk


def _finalise_hunk(hunk: Hunk) -> None:
    """Recompute the real line counts from the body."""
    hunk.actual_old = sum(1 for ln in hunk.lines if ln.prefix in (" ", "-"))
    hunk.actual_new = sum(1 for ln in hunk.lines if ln.prefix in (" ", "+"))


def _clean_git_path(value: str) -> str:
    """Strip ``a/`` / ``b/`` prefixes, quotes and ``/dev/null``."""
    path = value.strip().strip('"')
    if path in {"/dev/null", "dev/null"}:
        return ""
    if path.startswith(("a/", "b/")) and len(path) > 2:
        return path[2:]
    return path
