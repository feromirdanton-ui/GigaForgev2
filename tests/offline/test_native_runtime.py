"""Exercise ForgeFlow using the real scheduler and real SQLite transactions."""
import asyncio
import operator
import sqlite3
import subprocess
import sys
from pathlib import Path
from typing import Annotated, TypedDict

import pytest
from gigaforge.native_runtime import (
    END, IntentJournal, NativeExecutionError, StateReducer, Transition,
    current_writer, digest, execute, inspect_journal,
)


class State(TypedDict, total=False):
    history: Annotated[list[str], operator.add]
    count: int
    action: str


def drive(nodes, **kwargs):
    opts = dict(nodes=nodes, schema=State, initial={"history": [], "count": 0},
                start="reason", max_transitions=20)
    opts.update(kwargs)
    return asyncio.run(execute(**opts))


def workflow():
    async def reason(s):
        await asyncio.sleep(0)
        current_writer()({"event": "reason"})
        return {"history": ["reason"], "count": s["count"]+1,
                "action": "finish" if s["count"] == 2 else "read"}
    return {"reason": Transition(reason, lambda s: "finish" if s["action"] == "finish" else "act"),
            "act": Transition(lambda s: {"history": ["act"]}, lambda s: "observe"),
            "observe": Transition(lambda s: {"history": ["observe"]}, lambda s: "reason"),
            "finish": Transition(lambda s: {"history": ["finish"]}, lambda s: END)}


def test_shared_reducer_preserves_delta_semantics():
    reducer = StateReducer(State)
    assert reducer.apply({"history": ["a"], "count": 1}, {"history": ["b"], "count": 2}) == {
        "history": ["a", "b"], "count": 2}
    with pytest.raises(ValueError, match="unknown state"):
        reducer.apply({}, {"typo": 1})


def test_mixed_sync_async_nodes_and_terminal_transition(tmp_path):
    path = tmp_path / "journal.sqlite"
    events = []
    with IntentJournal(path) as journal:
        result = drive(workflow(), journal=journal, episode="example", emit=events.append)
        assert journal.unresolved() == []
    assert result["count"] == 3
    assert result["history"] == ["reason", "act", "observe"]*2 + ["reason", "finish"]
    rows = inspect_journal(path)["episodes"][0]
    assert rows["state"] == "completed"
    assert len(rows["transitions"]) == 8
    assert rows["transitions"][-1]["output_hash"] == digest(result)
    assert len([e for e in events if e["event"] == "forgeflow.transition"]) == 8
    assert current_writer() is None


def test_failed_node_is_not_replayed(tmp_path):
    path = tmp_path / "journal.sqlite"
    attempts = []
    def fail(_):
        attempts.append(1)
        raise OSError("uncertain external side effect")
    nodes = {"reason": Transition(fail, lambda s: END)}
    with IntentJournal(path) as journal:
        with pytest.raises(OSError):
            drive(nodes, journal=journal, episode="failed")
        assert journal.unresolved() == [("failed", 0, "reason")]
        with pytest.raises(NativeExecutionError, match="already exists"):
            drive(nodes, journal=journal, episode="failed")
    assert attempts == [1]
    assert inspect_journal(path)["episodes"][0]["state"] == "outcome_unknown"


def test_invalid_delta_remains_pending(tmp_path):
    with IntentJournal(tmp_path / "j.sqlite") as journal:
        with pytest.raises(ValueError, match="unknown state"):
            drive({"reason": Transition(lambda s: {"typo": 1}, lambda s: END)}, journal=journal)
        assert len(journal.unresolved()) == 1


def test_invalid_route_stops_before_next_node():
    with pytest.raises(NativeExecutionError, match="invalid next node"):
        drive({"reason": Transition(lambda s: {}, lambda s: "missing")})


def test_transition_budget_is_hard(tmp_path):
    path = tmp_path / "j.sqlite"
    with IntentJournal(path) as journal:
        with pytest.raises(NativeExecutionError, match="transition limit"):
            drive({"reason": Transition(lambda s: {}, lambda s: "reason")}, max_transitions=3,
                  journal=journal)
        assert journal.unresolved() == []
    result = inspect_journal(path)["episodes"][0]
    assert result["state"] == "incomplete" and len(result["transitions"]) == 3


def test_cancellation_keeps_pending_intent(tmp_path):
    async def run():
        event = asyncio.Event()
        async def block(_):
            event.set()
            await asyncio.sleep(60)
        with IntentJournal(tmp_path / "j.sqlite") as journal:
            task = asyncio.create_task(execute(nodes={"reason": Transition(block, lambda s: END)},
                schema=State, initial={}, start="reason", max_transitions=2, journal=journal))
            await event.wait()
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            assert len(journal.unresolved()) == 1
    asyncio.run(run())


def test_process_crash_after_side_effect_is_durable(tmp_path):
    path = tmp_path / "j.sqlite"
    marker = tmp_path / "side-effect.txt"
    script = '''
import asyncio, os, sys
from pathlib import Path
from typing import TypedDict
from gigaforge.native_runtime import IntentJournal, Transition, END, execute
class S(TypedDict):
    count: int
def act(s):
    Path(sys.argv[2]).write_text("applied")
    os._exit(73)
with IntentJournal(sys.argv[1]) as j:
    asyncio.run(execute(nodes={"act":Transition(act,lambda s:END)},schema=S,initial={"count":0},start="act",max_transitions=1,journal=j,episode="crash"))
'''
    result = subprocess.run([sys.executable, "-c", script, str(path), str(marker)], timeout=15)
    assert result.returncode == 73 and marker.read_text() == "applied"
    with IntentJournal(path) as journal:
        assert journal.unresolved() == [("crash", 0, "act")]
        with pytest.raises(NativeExecutionError, match="already exists"):
            drive(workflow(), journal=journal, episode="crash")


def test_duplicate_intent_is_atomic_across_connections(tmp_path):
    path = tmp_path / "j.sqlite"
    with IntentJournal(path) as a, IntentJournal(path) as b:
        a.begin("x", 0, "reason", {})
        with pytest.raises(sqlite3.IntegrityError):
            b.begin("x", 0, "reason", {})
        assert b.unresolved() == [("x", 0, "reason")]


def test_read_only_inspection_does_not_create_database(tmp_path):
    path = tmp_path / "missing.sqlite"
    with pytest.raises(sqlite3.OperationalError):
        inspect_journal(path)
    assert not path.exists()


def test_concurrent_event_streams_do_not_cross():
    async def run():
        events = {"a": [], "b": []}
        async def drive_one(name):
            async def node(_):
                await asyncio.sleep(0)
                current_writer()({"owner": name})
                return {}
            return await execute(nodes={"start": Transition(node, lambda s: END)}, schema=State,
                initial={}, start="start", max_transitions=1, emit=events[name].append)
        await asyncio.gather(drive_one("a"), drive_one("b"))
        for name, records in events.items():
            assert [r["owner"] for r in records if "owner" in r] == [name]
        assert current_writer() is None
    asyncio.run(run())
