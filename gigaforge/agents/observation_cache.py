"""Bounded, content-addressed observation cache, scoped to a ReAct episode.

A cache miss is preferable to a stale observation. A partial filesystem walk,
symlink, read error or budget overrun is never treated as a stable snapshot.
Single-file reads avoid scanning unrelated files; global searches are cached
only when the complete bounded workspace can be fingerprinted.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import stat
from collections.abc import Awaitable, Callable
from contextvars import ContextVar
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from gigaforge.cognitive_body import CACHEABLE_TOOLS, READ_ONLY_TOOLS

__all__ = ["ObservationCache", "CACHEABLE_TOOLS", "READ_ONLY_TOOLS"]

_BLOCK_BYTES = 64 * 1024
_IN_OBSERVATION = ContextVar("gigaforge_in_observation", default=False)


def _identity(info: os.stat_result) -> tuple[int, ...]:
    """Transient change detector only; a cache hit still requires the content digest."""
    identity = (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)
    # Windows path-stat and fd-stat expose different ctime semantics. Content
    # digests still detect same-size edits with a restored mtime.
    return identity if os.name == "nt" else (*identity, info.st_ctime_ns)


def _is_link(info: os.stat_result) -> bool:
    # Includes Windows directory junctions and other reparse points.
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def _file_digest(path: Path, info: os.stat_result) -> bytes | None:
    """Hash exactly the admitted bytes without allocating the whole scan budget."""
    flags = (os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
             | getattr(os, "O_BINARY", 0))
    fd = os.open(path, flags)
    try:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or _identity(before) != _identity(info):
            return None
        digest = hashlib.sha256()
        remaining = before.st_size
        while remaining:
            chunk = os.read(fd, min(_BLOCK_BYTES, remaining))
            if not chunk:
                return None
            digest.update(chunk)
            remaining -= len(chunk)
            del chunk  # Release before os.read allocates the next block.
        if os.read(fd, 1):  # Growth or a stream with an inaccurate reported size.
            return None
        # Reject a changed file or a replaced path, including a late symlink.
        latest = path.lstat()
        if (_is_link(latest) or _identity(latest) != _identity(before)
                or _identity(os.fstat(fd)) != _identity(before)):
            return None
        return digest.digest()
    finally:
        os.close(fd)


@dataclass
class ObservationCache:
    """One episode, with async coordination on its event loop.

    Supplying root=None retains the legacy key-only mode: no filesystem
    invalidation is possible. With a root, fresh content hashes and metadata
    checks catch ordinary edits; this is not an atomic filesystem snapshot or
    a sandbox against hostile concurrent writers.
    """

    root: Path | str | None = None
    max_entries: int = 64
    max_files: int = 2000
    max_scan_bytes: int = 32 * 1024 * 1024
    max_observation_chars: int = 100_000
    max_scan_entries: int = field(default=8192, kw_only=True)
    _entries: dict[str, tuple[str, str]] = field(default_factory=dict, init=False)
    _pending: dict[str, str | None] = field(default_factory=dict, init=False)
    _flights: dict[tuple[asyncio.AbstractEventLoop, str], asyncio.Event] = field(
        default_factory=dict, init=False, repr=False
    )
    _epoch: int = field(default=0, init=False, repr=False)
    hits: int = 0
    misses: int = 0
    bypasses: int = 0

    def _workspace_stamp(self, tool: str = "", action_input: Any = "") -> str | None:
        if self.root is None:
            return ""  # explicit rootless compatibility mode
        try:
            root = Path(self.root).resolve()
            if not root.is_dir():
                return None
        except (OSError, RuntimeError, ValueError):
            return None
        digest = hashlib.sha256(os.fsencode(root) + b"\0")
        total = count = 0

        def add(path: Path, info: os.stat_result) -> bool:
            nonlocal total, count
            if _is_link(info) or not stat.S_ISREG(info.st_mode):
                return False
            if count >= self.max_files or total + info.st_size > self.max_scan_bytes:
                return False
            body = _file_digest(path, info)
            if body is None:
                return False
            digest.update(b"F" + os.fsencode(path.relative_to(root)) + b"\0" + body)
            count += 1
            total += info.st_size
            return True

        try:
            if tool in {"read_file", "read_structure"} and isinstance(action_input, str):
                rel = action_input.strip()
                if tool == "read_structure":
                    rel = rel.strip("\"'`")
                relative = Path(rel)
                if relative.anchor or not relative.parts or ".." in relative.parts:
                    return None
                path = root
                for part in relative.parts[:-1]:
                    path /= part
                    if _is_link(path.lstat()):
                        return None
                path /= relative.name
                if root not in path.resolve().parents or not add(path, path.lstat()):
                    return None
            else:
                # os.walk materializes an entire directory before we can cap it.
                # Count folders too: even an empty directory changes grep scope.
                remaining = self.max_scan_entries
                todo = [root]
                while todo:
                    current = todo.pop()
                    before = current.lstat()
                    if _is_link(before) or not stat.S_ISDIR(before.st_mode):
                        return None
                    names = []
                    with os.scandir(current) as entries:
                        for entry in entries:
                            if remaining <= 0:
                                return None
                            remaining -= 1
                            names.append(entry.name)
                    for name in sorted(names):
                        path = current / name
                        info = path.lstat()
                        if stat.S_ISDIR(info.st_mode) and not _is_link(info):
                            digest.update(b"D" + os.fsencode(path.relative_to(root)) + b"\0")
                            todo.append(path)
                        elif not add(path, info):
                            return None
                    if _identity(current.lstat()) != _identity(before):
                        return None
        except (OSError, ValueError, RuntimeError):
            return None
        return digest.hexdigest()

    @staticmethod
    def _key(tool: str, action_input: Any) -> str:
        try:
            payload = json.dumps(action_input, sort_keys=True, ensure_ascii=False)
        except (TypeError, ValueError):
            payload = str(action_input)
        return f"{tool}\x00{payload}"

    def _lookup(self, key: str, stamp: str | None) -> str | None:
        entry = self._entries.pop(key, None)
        if stamp is not None and entry is not None and entry[0] == stamp:
            self._entries[key] = entry
            self.hits += 1
            return entry[1]
        self.misses += 1
        if stamp is None:
            self.bypasses += 1
        return None

    def _store(self, key: str, before: str | None, after: str | None, observation: str) -> None:
        if (after is None or after != before or self.max_entries <= 0
                or not isinstance(observation, str)
                or observation.lstrip().startswith("ERROR:")
                or len(observation) > self.max_observation_chars):
            return
        self._entries.pop(key, None)
        while len(self._entries) >= self.max_entries:
            self._entries.pop(next(iter(self._entries)))
        self._entries[key] = (after, observation)

    async def observe(self, tool: str, action_input: Any,
                      execute: Callable[[], Awaitable[str]]) -> tuple[str, bool]:
        """Coalesce duplicate reads, never a failure or an unchecked observation.

        The first caller owns the work; an event signals completion only. Each
        follower takes a fresh stamp before consulting the ordinary LRU. A
        cancelled follower cannot cancel the owner, and an owner's failure
        leaves followers free to execute their own calls.
        """
        if tool not in CACHEABLE_TOOLS:
            return await execute(), False
        key = self._key(tool, action_input)
        if self.max_entries <= 0:
            self._lookup(key, None)
            return await execute(), False

        epoch = self._epoch
        ticket = (asyncio.get_running_loop(), key)
        owner = None
        # A tool may itself request an observation. Never wait on its caller.
        if not _IN_OBSERVATION.get():
            active = self._flights.get(ticket)
            if active is not None:
                await active.wait()
            elif len(self._flights) < self.max_entries:
                owner = self._flights[ticket] = asyncio.Event()
        token = _IN_OBSERVATION.set(True)
        try:
            before = await asyncio.to_thread(self._workspace_stamp, tool, action_input)
            if epoch != self._epoch:
                # A pre-clear lookup must not evict a newer generation's entry.
                return await execute(), False
            hit = self._lookup(key, before)
            if hit is not None:
                return hit, True
            if before is None and owner is not None:
                owner.set()  # No stable stamp: independent calls need not wait.
            raw = await execute()
            if before is not None and epoch == self._epoch:
                after = await asyncio.to_thread(self._workspace_stamp, tool, action_input)
                if epoch == self._epoch:
                    self._store(key, before, after, raw)
            return raw, False
        finally:
            _IN_OBSERVATION.reset(token)
            if owner is not None:
                if epoch == self._epoch:
                    self._flights.pop(ticket, None)
                owner.set()

    def get(self, tool: str, action_input: Any) -> str | None:
        """Compatibility API for synchronous callers; use observe in agents."""
        if tool not in CACHEABLE_TOOLS:
            return None
        key = self._key(tool, action_input)
        if self.max_entries <= 0:
            return self._lookup(key, None)
        stamp = self._workspace_stamp(tool, action_input)
        value = self._lookup(key, stamp)
        if value is None:
            if len(self._pending) >= max(1, self.max_entries):
                self._pending.pop(next(iter(self._pending)))
            self._pending[key] = stamp
        return value

    def put(self, tool: str, action_input: Any, observation: str) -> None:
        if tool not in CACHEABLE_TOOLS or self.max_entries <= 0:
            return
        key = self._key(tool, action_input)
        stamp = self._workspace_stamp(tool, action_input)
        self._store(key, self._pending.pop(key, stamp), stamp, observation)

    def clear(self) -> None:
        self._epoch += 1
        for event in self._flights.values():
            event.set()
        self._flights.clear()
        self._entries.clear()
        self._pending.clear()

    def describe(self) -> dict[str, Any]:
        return {"entries": len(self._entries), "hits": self.hits, "misses": self.misses,
                "bypasses": self.bypasses, "cacheable_tools": sorted(CACHEABLE_TOOLS)}
