"""Short-lived visual acknowledgements of observed subagent lifecycle events.

These are not network transfers or measured task progress. Historical transcripts
are never replayed into this live model. All methods run on the GUI thread.
"""
from __future__ import annotations

import time
from typing import Any, Callable


class JubileeActivity:
    TTL_MS = 1500
    MAX_AGENTS = 64

    def __init__(self, clock: Callable[[], float] | None = None):
        self._clock = clock or (lambda: time.time() * 1000)
        self._marks: dict[str, dict[str, Any]] = {}
        self._seen: set[tuple[str, str, str]] = set()

    def clear(self) -> None:
        self._marks.clear()
        self._seen.clear()

    def accept(self, row: dict[str, Any]) -> bool:
        data = row.get("data")
        if row.get("kind") != "step" or not isinstance(data, dict):
            return False
        event = data.get("event")
        name = data.get("name")
        if event not in ("subagent.start", "subagent.finish") or not isinstance(name, str):
            return False
        name = name.strip()
        if not name or len(name) > 128:
            return False
        # Trace events carry a spawn index; duplicate lifecycle messages for the
        # same index must not restart the effect. Do not deduplicate unrelated
        # events with no reliable identity.
        index = data.get("spawn_index")
        stamp = str(row.get("ts") or "")
        identity = (name, str(event), f"{index}:{stamp}")
        if (index is not None or stamp) and identity in self._seen:
            return False
        if len(self._seen) >= 4096:
            return False
        if index is not None or stamp:
            self._seen.add(identity)
        now = self._clock()
        self._prune(now)
        if name not in self._marks and len(self._marks) >= self.MAX_AGENTS:
            self._marks.pop(next(iter(self._marks)))
        self._marks[name] = {"name": name, "timestamp": now,
                             "direction": "out" if event == "subagent.start" else "in",
                             "failed": event == "subagent.finish" and data.get("ok") is False}
        return True

    def _prune(self, now: float) -> None:
        self._marks = {name: mark for name, mark in self._marks.items()
                       if 0 <= now - mark["timestamp"] < self.TTL_MS}

    def snapshot(self) -> list[dict[str, Any]]:
        self._prune(self._clock())
        return [dict(mark) for mark in self._marks.values()]
