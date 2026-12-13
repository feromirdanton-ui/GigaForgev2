"""Window-local index for the 100 recent chat rows shown by the Qt bridge."""
from __future__ import annotations

import hashlib
import json
import logging
import os
from pathlib import Path
import re
import stat
from typing import Any, NamedTuple

from .qml_support import _chat_history_date_group, _read_chat_title

log = logging.getLogger("gigaforge.desktop.qml")
_LIMIT = 100
_SESSION_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")


class _Summary(NamedTuple):
    digest: bytes
    title: str
    count: int


def _summarize(raw: bytes, digest: bytes) -> _Summary:
    title = ""
    count = 0
    for line in raw.decode("utf-8").splitlines():
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict):
            continue
        count += 1
        if not title and event.get("kind") == "command":
            data = event.get("data")
            if isinstance(data, dict) and data.get("role") == "user":
                title = " ".join(str(event.get("text") or "").split())
    if len(title) > 96:
        title = title[:96] + "…"
    return _Summary(digest, title or "Новый чат", count)


def _read_transcript(path: Path, listed: os.stat_result) -> bytes:
    # Sorting separates enumeration from reading. Don't follow a replacement
    # symlink or block on a pipe swapped in during that interval.
    nofollow = getattr(os, "O_NOFOLLOW", 0)
    flags = nofollow | getattr(os, "O_NONBLOCK", 0)
    if not nofollow and path.is_symlink():
        raise OSError("chat transcript is a symbolic link")
    with open(path, "rb", opener=lambda name, mode: os.open(name, mode | flags)) as handle:
        opened = os.fstat(handle.fileno())
        if not stat.S_ISREG(opened.st_mode) or not os.path.samestat(listed, opened):
            raise OSError("chat transcript replaced during refresh")
        return handle.read()


class RecentChatHistory:
    """Reuse only parsed display metadata; never keep bodies or write an index."""

    def __init__(self) -> None:
        self._summaries: dict[Path, _Summary] = {}

    def rows(self, directory: Path, active_id: str) -> list[dict[str, Any]]:
        previous, self._summaries = self._summaries, {}
        candidates = []
        try:
            for path in directory.glob("*.jsonl"):
                if not _SESSION_ID.fullmatch(path.stem):
                    continue
                try:
                    listed = path.lstat()
                except OSError as exc:
                    log.warning("chat history could not be inspected at %s: %s", path, exc)
                    continue
                if stat.S_ISREG(listed.st_mode):
                    candidates.append((path, listed))
        except OSError as exc:
            log.warning("chat history could not be listed in %s: %s", directory, exc)
            return []

        # Stable on ties: use the same enumeration order and float timestamp
        # as the old post-parse sort. Skip unreadable entries before counting.
        candidates.sort(key=lambda pair: pair[1].st_mtime, reverse=True)
        rows = []
        for path, listed in candidates:
            try:
                raw = _read_transcript(path, listed)
                # Re-read visible bytes: same-size edits, restored mtimes and
                # changes in read permissions must be observed immediately.
                digest = hashlib.sha256(raw).digest()
                summary = previous.get(path)
                if summary is None or summary.digest != digest:
                    summary = _summarize(raw, digest)
            except (OSError, UnicodeError) as exc:
                log.warning("chat history could not be read from %s: %s", path, exc)
                continue
            self._summaries[path] = summary
            rows.append({
                "id": path.stem,
                "title": _read_chat_title(directory, path.stem) or summary.title,
                "count": summary.count,
                "updated": listed.st_mtime,
                "dateGroup": _chat_history_date_group(listed.st_mtime),
                "active": path.stem == active_id,
            })
            if len(rows) == _LIMIT:
                break
        return rows
