"""ForgeCollective v1: batch-local, content-addressed perception hints.

Only trusted host tools publish ranges; no transcript, source body, model
claims, permissions or verification verdicts cross the board. A hint is not
proof of correctness. Recipient bytes are checked again before each frame.
The board is in-memory and scoped to one isolated production fan-out.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
import threading
from typing import Iterable

MAX_PATHS = 64
MAX_ENTRIES = 128
MAX_ACTORS = 32
MAX_FILE_BYTES = 192 * 1024
MAX_CHECKED_FILES = 8
MAX_HINTS = 4
_PATH = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.\-/]{0,159}\Z")
_SHA = re.compile(r"[0-9a-f]{64}\Z")
_SECRET = re.compile(r"(?:secret|credential|password|token|private[_-]?key|id_rsa|\.pem$|\.key$|\.pfx$|\.env(?:\.|$))", re.I)


def collective_mode(value: str | None) -> str:
    mode = (value or 'off').strip().lower()
    if mode not in {'off', 'shadow', 'active'}:
        raise ValueError('GIGAFORGE_COLLECTIVE must be off, shadow or active')
    return mode


def shareable_path(path: str) -> bool:
    return (isinstance(path, str) and bool(_PATH.fullmatch(path))
            and all(part not in {'', '.', '..'} and not part.startswith('.') for part in path.split('/'))
            and not _SECRET.search(path))


@dataclass(frozen=True, order=True)
class Range:
    path: str
    start: int
    end: int
    sha256: str

    def __post_init__(self) -> None:
        if (not shareable_path(self.path) or type(self.start) is not int or type(self.end) is not int
                or not 1 <= self.start <= self.end <= 2_000_000
                or self.end-self.start >= 200 or not isinstance(self.sha256, str)
                or not _SHA.fullmatch(self.sha256)):
            raise ValueError('invalid collective evidence range')


class Blackboard:
    def __init__(self, mode: str, paths: Iterable[str], actors: int, *, budgets: Iterable[int] | None = None,
                 predecessors: tuple[frozenset[int], ...] | None = None):
        self.mode = collective_mode(mode)
        if self.mode == 'off' or type(actors) is not int or not 1 <= actors <= MAX_ACTORS:
            raise ValueError('invalid collective batch')
        # Fail closed on excessive scope, never silently share a subset.
        allowed = set()
        for path in paths:
            if shareable_path(path):
                allowed.add(path)
                if len(allowed) > MAX_PATHS:
                    allowed.clear()
                    break
        self.paths = frozenset(allowed)
        self._states = ['pending'] * actors
        caps = tuple(budgets) if budgets is not None else (0,) * actors
        if len(caps) != actors or any(type(c) is not int or c < 0 for c in caps):
            raise ValueError("invalid collective budget declarations")
        if predecessors is not None and (len(predecessors) != actors or any(
                not isinstance(row, frozenset) or i in row or any(type(j) is not int or not 0 <= j < actors for j in row)
                for i, row in enumerate(predecessors))):
            raise ValueError("invalid collective predecessor scope")
        self._predecessors = predecessors
        self._caps = caps
        self._usage: dict[int, tuple[int, int, int]] = {}
        self._entries: dict[Range, set[int]] = {}
        self._digests: dict[str, set[str]] = {}
        self._saturated = False
        self._lock = threading.RLock()
        self._epoch = 0
        self._required: dict[int, frozenset[Range]] = {}

    def endpoint(self, actor: int | None) -> Endpoint:
        if actor is not None and (type(actor) is not int or not 0 <= actor < len(self._states)):
            raise ValueError('unknown collective actor')
        return Endpoint(self, actor)

    def start(self, actor: int) -> None:
        with self._lock:
            if self._states[actor] == 'pending':
                self._states[actor] = 'running'
                self._epoch += 1

    def finish(self, actor: int, ok: bool, *, usage=None) -> None:
        with self._lock:
            if self._states[actor] in {'pending', 'running'}:
                self._states[actor] = 'reported_ok' if ok is True else 'reported_failed'
                values = tuple(getattr(usage, k, None) for k in ('tokens', 'calls', 'cost_micros'))
                if (getattr(usage, 'usage_reported', False) is True and
                        all(type(v) is int and v >= 0 for v in values)):
                    self._usage[actor] = values
                self._epoch += 1

    def publish(self, actor: int, ref: Range) -> bool:
        with self._lock:
            if (self._states[actor] != 'running' or ref.path not in self.paths or self._saturated):
                return False
            sources = self._entries.get(ref)
            if sources is not None and actor in sources:
                return True
            if sources is None and len(self._entries) >= MAX_ENTRIES:
                # Missing a new range could hide a conflict. Disable hints,
                # rather than evicting evidence and accidentally restoring trust.
                self._saturated = True
                self._epoch += 1
                return False
            self._entries.setdefault(ref, set()).add(actor)
            self._digests.setdefault(ref.path, set()).add(ref.sha256)
            self._epoch += 1
            return True

    def required_ranges(self, actor: int, requirements: tuple) -> tuple | None:
        """Resolve required ranges without the display snapshot's hint cap.

        Only completed successful ancestors are eligible; the named producer
        must have published a covering range. Conflict detection is scoped to
        the same ancestry as ordinary collective hints.
        """
        with self._lock:
            if self.mode != 'active' or self._saturated or self._predecessors is None:
                return None
            permitted = {i for i in self._predecessors[actor] if self._states[i] == 'reported_ok'}
            paths = {req.path for _, req in requirements}
            digests: dict[str, set[str]] = {}
            for ref, sources in self._entries.items():
                if ref.path in paths and sources & permitted:
                    digests.setdefault(ref.path, set()).add(ref.sha256)
            resolved = []
            for producer, req in requirements:
                if producer not in permitted or len(digests.get(req.path, ())) != 1:
                    return None
                matches = [ref for ref, sources in self._entries.items()
                           if producer in sources and ref.path == req.path
                           and ref.start <= req.start <= req.end <= ref.end]
                if not matches:
                    return None
                resolved.append((producer, min(matches, key=lambda ref: (ref.end-ref.start, ref))))
            return tuple(resolved)

    def confirm_required(self, actor: int, requirements: tuple, expected: tuple,
                         root: Path | str) -> bool:
        """Re-read the recipient's bytes before starting any child callback."""
        if not expected or self.required_ranges(actor, requirements) != expected:
            return False
        from gigaforge.agents.context_compiler import _load
        checked = {}
        for _, ref in expected:
            if ref.path not in checked:
                try:
                    checked[ref.path], _ = _load(Path(root).resolve(), ref.path, MAX_FILE_BYTES)
                except (OSError, ValueError, RuntimeError):
                    return False
            src = checked[ref.path]
            if src is None or src.digest != ref.sha256 or ref.end > len(src.lines):
                return False
        with self._lock:
            if self.required_ranges(actor, requirements) != expected:
                return False
            self._required[actor] = frozenset(ref for _, ref in expected)
            self._epoch += 1
            return True

    def snapshot(self, actor: int | None, root: Path | str) -> dict:
        with self._lock:
            epoch = self._epoch
            if self._predecessors is None:
                conflicts = {p for p, ds in self._digests.items() if len(ds)>1}
                candidates = [(r, tuple(sorted(s - {actor}))) for r,s in self._entries.items()
                              if s - {actor} and r.path not in conflicts]
            else:
                # Directed plans expose only completed successful ancestors;
                # the parent can inspect all successful branches. A sibling's
                # provisional observations never pollute a dependent's view.
                permitted = (self._predecessors[actor] if actor is not None else
                             frozenset(range(len(self._states))))
                permitted = {i for i in permitted if self._states[i] == 'reported_ok'}
                scoped = [(r, tuple(sorted(s & permitted))) for r, s in self._entries.items() if s & permitted]
                digests: dict[str, set[str]] = {}
                for r, _ in scoped:
                    digests.setdefault(r.path, set()).add(r.sha256)
                conflicts = {p for p, ds in digests.items() if len(ds) > 1}
                candidates = [(r, slots) for r, slots in scoped if r.path not in conflicts]
            status = {state: self._states.count(state) for state in
                      ('pending','running','reported_ok','reported_failed')}
            saturated = self._saturated
            required = self._required.get(actor, frozenset())
            reported = len(self._usage)
            usage = {"reported_children": reported,
                     "unknown_terminal_children": status["reported_ok"] + status["reported_failed"] - reported,
                     "allocated_tokens": sum(self._caps) if all(self._caps) else None,
                     "reported_tokens": sum(v[0] for v in self._usage.values()),
                     "reported_calls": sum(v[1] for v in self._usage.values()),
                     "reported_cost_micros": sum(v[2] for v in self._usage.values())}
        hints = []
        stale = set()
        checked: dict[str, object] = {}
        if not saturated:
            # Required ranges first, then source count and stable address;
            # no dependence on completion order or model confidence.
            from gigaforge.agents.context_compiler import _load
            for ref, slots in sorted(candidates, key=lambda x: (x[0] not in required, -len(x[1]), x[0])):
                if ref.path not in checked:
                    if len(checked) >= MAX_CHECKED_FILES:
                        continue
                    try:
                        checked[ref.path], _ = _load(Path(root).resolve(), ref.path, MAX_FILE_BYTES)
                    except (OSError, ValueError, RuntimeError):
                        checked[ref.path] = None
                src = checked[ref.path]
                if src is None or src.digest != ref.sha256 or ref.end > len(src.lines):
                    stale.add(ref.path)
                    continue
                hints.append({'path':ref.path,'start':ref.start,'end':ref.end,
                              'sha256':ref.sha256,'peer_sources':len(slots),'peer_slots':list(slots[:4])})
                if len(hints) >= MAX_HINTS:
                    break
        with self._lock:
            changed = epoch != self._epoch
        return {'v':1, 'actor_slot':actor, 'batch_status':status, 'reported_usage':usage, 'conflicting_paths':len(conflicts),
                'stale_paths_checked':len(stale), 'saturated':saturated,
                'snapshot_changed':changed, 'hints':[] if changed else hints}


@dataclass(frozen=True)
class Endpoint:
    board: Blackboard
    actor: int | None

    @property
    def mode(self) -> str:
        return self.board.mode

    def publish_range(self, path: str, start: int, end: int, digest: str) -> bool:
        if self.actor is None:
            return False
        try:
            ref = Range(path, start, end, digest)
        except ValueError:
            return False
        return self.board.publish(self.actor, ref)

    def snapshot(self, root: Path | str) -> dict:
        return self.board.snapshot(self.actor, root)


def frame_snapshot(endpoint: Endpoint | None, root: Path | str) -> dict | None:
    return endpoint.snapshot(root) if endpoint is not None else None
