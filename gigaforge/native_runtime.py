"""ForgeFlow: bounded, single-trajectory execution without a graph framework.

The runtime deliberately does not promise exactly-once external side effects.
An optional SQLite intent/outcome journal makes uncertainty inspectable.
CheckpointJournal additionally persists a cursor; explicit recovery requires
caller reconciliation of mutable collaborators. No failed node is retried.
"""
from __future__ import annotations

import contextvars
import hashlib
import inspect
import json
import os
import stat
import sqlite3
import time
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any, get_args, get_origin, get_type_hints

END = "__end__"
_writer: contextvars.ContextVar = contextvars.ContextVar("forgeflow_writer", default=None)


class NativeExecutionError(RuntimeError):
    """The episode stopped; do not retry an uncertain side effect automatically."""


def current_writer() -> Callable | None:
    return _writer.get()


def digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     allow_nan=False, separators=(",", ":")).encode()).hexdigest()


@dataclass(frozen=True)
class Transition:
    node: Callable
    route: Callable[[Mapping[str, Any]], str]


class StateReducer:
    """Use exactly the reducers declared on the existing TypedDict channels."""

    def __init__(self, schema: type):
        hints = get_type_hints(schema, include_extras=True)
        self.fields = frozenset(hints)
        self.reducers = {}
        for name, hint in hints.items():
            if get_origin(hint) is Annotated:
                reducer = get_args(hint)[-1]
                if not callable(reducer):
                    raise TypeError(f"invalid reducer for {name}")
                self.reducers[name] = reducer

    def apply(self, state: Mapping, delta: Mapping) -> dict:
        if not isinstance(delta, Mapping):
            raise TypeError("node delta must be a mapping")
        unknown = set(delta) - self.fields
        if unknown:
            raise ValueError(f"unknown state fields: {sorted(unknown)}")
        result = dict(state)
        for name, value in delta.items():
            result[name] = (self.reducers[name](result[name], value)
                            if name in self.reducers and name in result else value)
        return result


class IntentJournal:
    """SQLite journal: durable intent before node, outcome after validated delta.

    Stores node names, status, hashes and timings, never raw prompts or outputs.
    Separate episode IDs permit concurrent independent trajectories. No implicit
    resumption or cleanup of an unresolved intent is permitted.
    """

    def __init__(self, path: str | Path):
        path = Path(path).expanduser()
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, timeout=10)
        try:
            self.db.execute("PRAGMA journal_mode=WAL")
            self.db.execute("PRAGMA synchronous=FULL")
            self.db.executescript("""
                CREATE TABLE IF NOT EXISTS forgeflow_intents_v1 (
                    episode TEXT NOT NULL, seq INTEGER NOT NULL, node TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('pending','committed')),
                    input_hash TEXT NOT NULL, output_hash TEXT, next_node TEXT,
                    started_ns INTEGER NOT NULL, elapsed_ns INTEGER,
                    PRIMARY KEY(episode,seq)
                );
            """)
        except BaseException:
            self.db.close()
            raise

    def _reject_checkpoint_episode(self, episode: str) -> None:
        if (self.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='forgeflow_cursors_v2'").fetchone()
                and self.db.execute("SELECT 1 FROM forgeflow_cursors_v2 WHERE episode=?", (episode,)).fetchone()):
            raise NativeExecutionError("checkpoint episode requires checkpoint journal")

    def begin(self, episode: str, seq: int, node: str, state: Mapping) -> None:
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            self._reject_checkpoint_episode(episode)
            self.db.execute("INSERT INTO forgeflow_intents_v1 VALUES (?,?,?,'pending',?,NULL,NULL,?,NULL)",
                            (episode, seq, node, digest(state), time.time_ns()))

    def commit(self, episode: str, seq: int, state: Mapping, next_node: str,
               elapsed_ns: int) -> None:
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            self._reject_checkpoint_episode(episode)
            cursor = self.db.execute("""UPDATE forgeflow_intents_v1
                SET status='committed',output_hash=?,next_node=?,elapsed_ns=?
                WHERE episode=? AND seq=? AND status='pending'""",
                (digest(state), next_node, elapsed_ns, episode, seq))
            if cursor.rowcount != 1:
                raise NativeExecutionError("missing or already committed intent")

    def unresolved(self) -> list[tuple[str, int, str]]:
        return self.db.execute("SELECT episode,seq,node FROM forgeflow_intents_v1 "
                               "WHERE status='pending' ORDER BY episode,seq").fetchall()

    def close(self) -> None:
        self.db.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


class CheckpointJournal(IntentJournal):
    """Opt-in durable cursor, using the same transaction as the intent commit.

    Latest JSON state only; older transitions retain hashes. The local DB is
    trusted, not authenticated. State may contain sensitive task/tool data.
    Inspection uses SQLite mode=ro without schema or journal-mode changes.
    SQLite can still create WAL/SHM sidecars or update its shared read marks.
    """

    def __init__(self, path: str | Path, *, max_state_bytes: int = 2 * 1024 * 1024,
                 retain_initial: bool = False, read_only: bool = False):
        if type(max_state_bytes) is not int or max_state_bytes <= 0:
            raise ValueError("invalid checkpoint size limit")
        path = Path(path).expanduser()
        if read_only:
            if path.resolve() != path.absolute() or not path.is_file():
                raise NativeExecutionError("checkpoint inspection requires a canonical regular file")
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
        if os.name == "posix":
            # SQLite inherits the DB mode for newly created WAL/SHM files.
            # Existing shared or non-regular files are rejected, not chmod'd.
            if not read_only:
                try:
                    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                except FileExistsError:
                    pass
                else:
                    os.close(fd)
            info = path.lstat()
            if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077:
                raise NativeExecutionError("checkpoint DB must be a private regular file (0600)")
            for suffix in ("-wal", "-shm", "-journal"):
                sidecar = Path(str(path) + suffix)
                try:
                    mode = sidecar.lstat().st_mode
                except FileNotFoundError:
                    continue
                if not stat.S_ISREG(mode) or mode & 0o077:
                    raise NativeExecutionError("checkpoint SQLite sidecar is not private")
        self.max_state_bytes = max_state_bytes
        self.retain_initial = retain_initial
        self.read_only = read_only
        if read_only:
            # One snapshot covers both read_initial and prepare. Do not use
            # immutable=1: a process crash can leave committed pages in the WAL.
            self.db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=10)
            try:
                self.db.execute("BEGIN")
            except BaseException:
                self.close()
                raise
            return
        super().__init__(path)
        try:
            self.db.execute("""CREATE TABLE IF NOT EXISTS forgeflow_cursors_v2 (
                episode TEXT PRIMARY KEY, workflow TEXT NOT NULL, bound INTEGER NOT NULL,
                start_node TEXT NOT NULL, initial_hash TEXT NOT NULL,
                seq INTEGER NOT NULL, node TEXT NOT NULL, state_json TEXT NOT NULL,
                state_hash TEXT NOT NULL)""")
            if retain_initial:
                self.db.execute("""CREATE TABLE IF NOT EXISTS forgeflow_initial_v1 (
                    episode TEXT PRIMARY KEY, state_json TEXT NOT NULL)""")
        except BaseException:
            self.close()
            raise

    def _encode(self, state: Mapping) -> tuple[str, str]:
        payload = json.dumps(state, sort_keys=True, ensure_ascii=False,
                             allow_nan=False, separators=(",", ":"))
        raw = payload.encode()
        if len(raw) > self.max_state_bytes:
            raise NativeExecutionError("checkpoint exceeds state size limit")
        if json.loads(payload) != state:
            raise NativeExecutionError("checkpoint requires JSON round-trip state")
        return payload, hashlib.sha256(raw).hexdigest()

    def prepare(self, episode: str, workflow: str, initial: dict, start: str,
                bound: int, *, resume: bool) -> tuple[dict, str, int]:
        """Return verified cursor; creating/resuming never executes a node."""
        if self.read_only and not resume:
            raise NativeExecutionError("cannot create an episode during inspection")
        payload, initial_hash = self._encode(initial)
        with self.db:
            if not self.read_only:
                self.db.execute("BEGIN IMMEDIATE")
            elif not self.db.in_transaction:
                self.db.execute("BEGIN")
            cursor = self.db.execute("SELECT workflow,bound,start_node,initial_hash,seq,node,state_json,state_hash "
                                     "FROM forgeflow_cursors_v2 WHERE episode=?", (episode,)).fetchone()
            rows = self.db.execute("SELECT seq,node,status,input_hash,output_hash,next_node "
                                   "FROM forgeflow_intents_v1 WHERE episode=? ORDER BY seq", (episode,)).fetchall()
            if not resume:
                if cursor is not None or rows:
                    raise NativeExecutionError("episode already exists; explicit recovery required")
                self.db.execute("INSERT INTO forgeflow_cursors_v2 VALUES (?,?,?,?,?,0,?,?,?)",
                                (episode, workflow, bound, start, initial_hash, start, payload, initial_hash))
                if self.retain_initial:
                    self.db.execute("INSERT INTO forgeflow_initial_v1 VALUES (?,?)", (episode, payload))
                return initial, start, 0
            if cursor is None:
                raise NativeExecutionError("no checkpoint for episode")
            if cursor[:4] != (workflow, bound, start, initial_hash):
                raise NativeExecutionError("workflow identity, initial state or bounds changed")
            seq, node, saved, saved_hash = cursor[4:]
            if any(row[2] == "pending" for row in rows):
                raise NativeExecutionError("outcome unknown or action in flight; no automatic replay")
            if len(rows) != seq or not 0 <= seq <= bound:
                raise NativeExecutionError("checkpoint history length mismatch")
            prev_hash, prev_node = initial_hash, start
            for i, (n, name, status, ih, oh, dest) in enumerate(rows):
                if (n != i or name != prev_node or status != "committed" or ih != prev_hash
                        or not oh or not dest or prev_node == END):
                    raise NativeExecutionError("checkpoint history discontinuity")
                prev_hash, prev_node = oh, dest
            if (prev_hash, prev_node) != (saved_hash, node):
                raise NativeExecutionError("checkpoint cursor mismatch")
            try:
                state = json.loads(saved)
                canonical, verified_hash = self._encode(state)
            except (ValueError, TypeError) as exc:
                raise NativeExecutionError("invalid checkpoint payload") from exc
            if canonical != saved or verified_hash != saved_hash or not isinstance(state, dict):
                raise NativeExecutionError("checkpoint integrity mismatch")
            return state, node, seq

    def read_initial(self, episode: str) -> dict:
        """Return the opt-in original state; prepare() still validates the cursor/history."""
        if not self.retain_initial:
            raise NativeExecutionError("initial-state retention not enabled")
        if self.read_only:
            present = self.db.execute(
                "SELECT count(*) FROM sqlite_master WHERE type='table' AND name IN "
                "('forgeflow_initial_v1','forgeflow_cursors_v2','forgeflow_intents_v1')"
            ).fetchone()[0]
            if present != 3:
                raise NativeExecutionError("no retained initial checkpoint")
        row = self.db.execute("SELECT i.state_json,c.initial_hash FROM forgeflow_initial_v1 i "
                              "JOIN forgeflow_cursors_v2 c USING(episode) WHERE episode=?", (episode,)).fetchone()
        if row is None:
            raise NativeExecutionError("no retained initial checkpoint")
        try:
            state = json.loads(row[0])
            canonical, checksum = self._encode(state)
        except (ValueError, TypeError) as exc:
            raise NativeExecutionError("invalid retained initial checkpoint") from exc
        if not isinstance(state, dict) or (canonical, checksum) != tuple(row):
            raise NativeExecutionError("initial checkpoint integrity mismatch")
        return state

    def begin(self, episode: str, seq: int, node: str, state: Mapping) -> None:
        _, state_hash = self._encode(state)
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            cursor = self.db.execute("SELECT seq,node,state_hash FROM forgeflow_cursors_v2 WHERE episode=?",
                                     (episode,)).fetchone()
            if cursor != (seq, node, state_hash) or node == END:
                raise NativeExecutionError("stale checkpoint cursor")
            self.db.execute("INSERT INTO forgeflow_intents_v1 VALUES (?,?,?,'pending',?,NULL,NULL,?,NULL)",
                            (episode, seq, node, state_hash, time.time_ns()))

    def commit(self, episode: str, seq: int, state: Mapping, next_node: str,
               elapsed_ns: int) -> None:
        payload, output_hash = self._encode(state)
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            pending = self.db.execute("SELECT node,input_hash FROM forgeflow_intents_v1 "
                                      "WHERE episode=? AND seq=? AND status='pending'", (episode, seq)).fetchone()
            if pending is None:
                raise NativeExecutionError("missing checkpoint intent")
            updated = self.db.execute("UPDATE forgeflow_cursors_v2 SET seq=?,node=?,state_json=?,state_hash=? "
                                      "WHERE episode=? AND seq=? AND node=? AND state_hash=? AND seq<bound",
                                      (seq+1, next_node, payload, output_hash, episode, seq, *pending))
            if updated.rowcount != 1:
                raise NativeExecutionError("checkpoint compare-and-swap failed")
            updated = self.db.execute("UPDATE forgeflow_intents_v1 SET status='committed',output_hash=?,"
                                      "next_node=?,elapsed_ns=? WHERE episode=? AND seq=? AND status='pending'",
                                      (output_hash, next_node, elapsed_ns, episode, seq))
            if updated.rowcount != 1:
                raise NativeExecutionError("checkpoint commit failed")


def workflow_identity(workflow_id: str, nodes, schema: type) -> str:
    return digest({"id": workflow_id, "nodes": sorted(nodes), "fields": sorted(StateReducer(schema).fields)})


async def execute(*, nodes: Mapping[str, Transition], schema: type, initial: Mapping,
                  start: str, max_transitions: int, journal: IntentJournal | None = None,
                  episode: str | None = None, emit: Callable | None = None,
                  workflow_id: str | None = None, resume: bool = False,
                  reconcile: Callable | None = None) -> dict:
    """Execute a finite state machine with explicit routing and typed reducers.

    Nodes must return deltas and must not mutate input state. Synchronous nodes
    must be short; async nodes run on the caller's event loop. Event callbacks
    are synchronous observers; exceptions from them are not silently ignored.
    """
    if type(max_transitions) is not int or max_transitions <= 0 or start not in nodes or END in nodes:
        raise ValueError("invalid workflow bounds or start node")
    reducer = StateReducer(schema)
    state = reducer.apply({}, initial)
    if resume and (not episode or not isinstance(journal, CheckpointJournal) or reconcile is None):
        raise ValueError("resume requires explicit episode, checkpoint journal and reconciliation")
    episode = episode or uuid.uuid4().hex
    node, first_seq = start, 0
    if isinstance(journal, CheckpointJournal):
        if journal.read_only:
            raise NativeExecutionError("read-only journal cannot execute a workflow")
        if not isinstance(workflow_id, str) or not workflow_id.strip():
            raise ValueError("checkpoint mode requires a versioned workflow_id")
        identity = workflow_identity(workflow_id, nodes, schema)
        state, node, first_seq = journal.prepare(episode, identity, state, start, max_transitions, resume=resume)
        if set(state) - reducer.fields or (node != END and node not in nodes):
            raise NativeExecutionError("checkpoint schema or route mismatch")
        if resume:
            # Callers must reconcile external workspace, budgets, and other mutable
            # collaborators. No generic runtime can establish their consistency.
            proof = reconcile(json.loads(json.dumps(state)), node, first_seq)
            if inspect.isawaitable(proof):
                proof = await proof
            if proof is not True:
                raise NativeExecutionError("external state reconciliation rejected")
        if node == END:
            return state
    elif journal is not None:
        journal._reject_checkpoint_episode(episode)
        if journal.db.execute(
            "SELECT 1 FROM forgeflow_intents_v1 WHERE episode=? LIMIT 1", (episode,)
        ).fetchone():
            raise NativeExecutionError("episode already exists; inspect journal, do not replay")
    token = _writer.set(emit or (lambda _: None))
    try:
        for seq in range(first_seq, max_transitions):
            started = time.monotonic_ns()
            if journal is not None:
                journal.begin(episode, seq, node, state)
            # Never rerun a node on failure. Pending intent remains visible.
            delta = nodes[node].node(state)
            if inspect.isawaitable(delta):
                delta = await delta
            candidate = reducer.apply(state, delta)
            next_node = nodes[node].route(candidate)
            if next_node != END and next_node not in nodes:
                raise NativeExecutionError(f"invalid next node {next_node!r}")
            if journal is not None:
                journal.commit(episode, seq, candidate, next_node, time.monotonic_ns()-started)
            state = candidate
            if emit is not None:
                emit({"event": "forgeflow.transition", "episode": episode, "seq": seq,
                      "node": node, "next": next_node, "elapsed_ns": time.monotonic_ns()-started})
            if next_node == END:
                return state
            node = next_node
        raise NativeExecutionError(f"transition limit exhausted ({max_transitions})")
    finally:
        _writer.reset(token)


def inspect_journal(path: str | Path) -> dict:
    """Read an existing journal without creating it or changing its state."""
    uri = Path(path).expanduser().resolve().as_uri() + "?mode=ro"
    db = sqlite3.connect(uri, uri=True, timeout=10)
    try:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN")  # consistent read snapshot across both tables
        rows = db.execute("""SELECT episode,seq,node,status,input_hash,output_hash,next_node,
            started_ns,elapsed_ns FROM forgeflow_intents_v1 ORDER BY episode,seq""").fetchall()
        cursors = (db.execute("SELECT episode,workflow,bound,seq,node,state_hash "
                              "FROM forgeflow_cursors_v2 ORDER BY episode").fetchall()
                   if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' "
                                 "AND name='forgeflow_cursors_v2'").fetchone() else [])
    finally:
        db.close()
    episodes = {}
    for row in rows:
        episodes.setdefault(row["episode"], []).append(dict(row))
    checkpoints = {row["episode"]: dict(row) for row in cursors}
    for key in checkpoints:
        episodes.setdefault(key, [])
    return {"episodes": [{"episode": key, "state": (
        "outcome_unknown" if any(r["status"] == "pending" for r in records) else
        "completed" if records and records[-1]["next_node"] == END else "incomplete"),
        "transitions": records, **({"checkpoint": checkpoints[key]} if key in checkpoints else {})}
        for key, records in episodes.items()],
        "caveat": "Pending may mean an in-flight action or interrupted execution; never automatically replay it."}


def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    inspect_cmd = sub.add_parser("inspect", help="inspect a journal (read only)")
    inspect_cmd.add_argument("journal", type=Path)
    args = parser.parse_args(argv)
    try:
        print(json.dumps(inspect_journal(args.journal), indent=2, ensure_ascii=False))
    except (sqlite3.Error, OSError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
