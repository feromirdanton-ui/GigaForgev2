"""Small, dependency-free helpers for reporting unified-diff changes."""
from __future__ import annotations

import re
from pathlib import PurePosixPath
from typing import Any


_GIT_PATH = re.compile(r"^diff --git a/(.+?) b/(.+?)$")


def file_diff_stats(diff_text: str) -> list[dict[str, Any]]:
    """Return workspace-relative per-file ``added``/``removed`` line counts.

    Counts are taken only from hunk bodies, so unified-diff headers do not add
    phantom lines.  A path with no textual hunk (for example a binary file) is
    still included with zero counts when its file header is present.
    """
    files: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None

    def finish() -> None:
        nonlocal current
        if current is not None:
            files.append(current)
            current = None

    for line in str(diff_text or "").splitlines():
        header = _GIT_PATH.match(line)
        if header:
            finish()
            path = header.group(2)
            current = {"path": path, "added": 0, "removed": 0, "preview": []}
            continue
        if line.startswith("+++ "):
            raw_path = line[4:].strip()
            if raw_path != "/dev/null":
                path = raw_path[2:] if raw_path.startswith("b/") else raw_path
                if current is None:
                    current = {"path": path, "added": 0, "removed": 0, "preview": []}
                elif not current.get("path"):
                    current["path"] = path
            continue
        if current is None:
            # Also accept bare unified diffs without a git header.
            if line.startswith("--- "):
                continue
            continue
        if line.startswith("@@"):
            current["in_hunk"] = True
        elif current.get("in_hunk") and line.startswith("+") and not line.startswith("+++"):
            current["added"] += 1
            if len(current["preview"]) < 20:
                current["preview"].append(line[:320])
        elif current.get("in_hunk") and line.startswith("-") and not line.startswith("---"):
            current["removed"] += 1
            if len(current["preview"]) < 20:
                current["preview"].append(line[:320])
    finish()

    clean: list[dict[str, Any]] = []
    seen: set[str] = set()
    for row in files:
        path = str(row.get("path") or "").strip().replace("\\", "/")
        pure = PurePosixPath(path)
        if not path or pure.is_absolute() or ":" in pure.parts[0] or ".." in pure.parts:
            continue
        if path in seen:
            continue
        seen.add(path)
        clean.append({
            "path": path,
            "added": max(0, int(row.get("added") or 0)),
            "removed": max(0, int(row.get("removed") or 0)),
            "preview": [str(line)[:320] for line in row.get("preview", [])[:20]],
        })
    return clean


def complete_file_stats(diff_text: str, changed_files: list[str] | tuple[str, ...] = ()) -> list[dict[str, Any]]:
    """Include changed paths that have no textual diff statistics."""
    rows = file_diff_stats(diff_text)
    seen = {row["path"] for row in rows}
    for raw in changed_files:
        path = str(raw or "").strip().replace("\\", "/")
        pure = PurePosixPath(path)
        if not path or path in seen or pure.is_absolute() or ":" in pure.parts[0] or ".." in pure.parts:
            continue
        seen.add(path)
        rows.append({"path": path, "added": 0, "removed": 0, "preview": []})
    return rows


__all__ = ["complete_file_stats", "file_diff_stats"]
