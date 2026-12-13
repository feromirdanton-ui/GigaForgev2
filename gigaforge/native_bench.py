"""Scheduler-only microbenchmark, not model/agent-quality or production latency."""
from __future__ import annotations

import argparse
import asyncio
import importlib.util
import json
import statistics
import tempfile
import time
from pathlib import Path
from typing import TypedDict

from gigaforge.native_runtime import CheckpointJournal, END, IntentJournal, Transition, execute


class CounterState(TypedDict):
    count: int


async def benchmark(episodes: int = 20, transitions: int = 20, repeats: int = 5) -> dict:
    if min(episodes, transitions, repeats) < 1:
        raise ValueError("positive benchmark dimensions required")

    async def step(s):
        return {"count": s["count"]+1}

    def route(s):
        return END if s["count"] >= transitions else "step"

    nodes = {"step": Transition(step, route)}

    async def native(journal=None):
        for _ in range(episodes):
            value = await execute(nodes=nodes, schema=CounterState, initial={"count": 0},
                                  start="step", max_transitions=transitions, journal=journal,
                                  workflow_id="counter/v1")
            if value != {"count": transitions}:
                raise AssertionError("native state mismatch")

    results = {}
    with tempfile.TemporaryDirectory(prefix="forgeflow_bench-") as temp:
        await native()  # untimed warmup
        for label in ("native_memory", "native_sqlite_intents", "native_sqlite_checkpoints"):
            samples = []
            for i in range(repeats):
                if label == "native_memory":
                    started = time.perf_counter_ns()
                    await native()
                    samples.append((time.perf_counter_ns()-started)/1e6)
                else:
                    journal_type = CheckpointJournal if label == "native_sqlite_checkpoints" else IntentJournal
                    with journal_type(Path(temp) / f"{label}-{i}.sqlite") as journal:
                        started = time.perf_counter_ns()
                        await native(journal)
                        samples.append((time.perf_counter_ns()-started)/1e6)
                        count = journal.db.execute("SELECT count(*) FROM forgeflow_intents_v1 WHERE status='committed'").fetchone()[0]
                        assert count == episodes*transitions and not journal.unresolved()
                        if isinstance(journal, CheckpointJournal):
                            assert journal.db.execute("SELECT count(*) FROM forgeflow_cursors_v2 WHERE node=?", (END,)).fetchone()[0] == episodes
            results[label] = {"batch_ms": samples, "median_batch_ms": statistics.median(samples),
                              "median_us_per_transition": statistics.median(samples)*1000/(episodes*transitions)}

    if importlib.util.find_spec("langgraph") is None:
        results["langgraph_memory"] = {"status": "not measured: LangGraph absent"}
    else:
        from langgraph.checkpoint.memory import InMemorySaver
        from langgraph.graph import END as LG_END, START, StateGraph
        import uuid
        graph = StateGraph(CounterState)
        graph.add_node("step", step)
        graph.add_edge(START, "step")
        graph.add_conditional_edges("step", route, {"step": "step", END: LG_END})
        async def reference(compiled):
            for _ in range(episodes):
                result = await compiled.ainvoke({"count": 0}, {"configurable": {"thread_id": uuid.uuid4().hex},
                                                             "recursion_limit": transitions+5})
                assert result == {"count": transitions}
        await reference(graph.compile(checkpointer=InMemorySaver()))
        samples = []
        for _ in range(repeats):
            compiled = graph.compile(checkpointer=InMemorySaver())
            started = time.perf_counter_ns()
            await reference(compiled)
            samples.append((time.perf_counter_ns()-started)/1e6)
        results["langgraph_memory"] = {"batch_ms": samples, "median_batch_ms": statistics.median(samples),
                                       "median_us_per_transition": statistics.median(samples)*1000/(episodes*transitions)}
    return {"episodes_per_batch": episodes, "transitions_per_episode": transitions, "repeats": repeats,
            "results": results, "caveat": "Synthetic counter only. Compilation/DB creation excluded. Native memory has no checkpoints; SQLite intent journal stores hashes; checkpoint mode also saves the latest state. LangGraph memory has different checkpoint semantics. No LLM/tools/production-quality conclusion."}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--episodes", type=int, default=20)
    parser.add_argument("--transitions", type=int, default=20)
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    result = asyncio.run(benchmark(args.episodes, args.transitions, args.repeats))
    payload = json.dumps(result, indent=2)
    if args.out:
        args.out.write_text(payload+"\n", encoding="utf-8")
    print(payload)


if __name__ == "__main__":
    main()
