"""Measure the Wave 5 pair of direct QML bindings vs. one per-window store.

    python -I scripts/evaluate_agent_evidence.py --pairs 6

Use the offline + Qt locks. Both arms run the same AgentEvidence.js on the
same synthetic 250-event windows. Times cover change delivery and projection,
not fixture generation, result comparisons, painting or model execution.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import statistics
import time
from pathlib import Path

from PySide6.QtCore import Property, QCoreApplication, QEvent, QObject, QUrl, Signal, qVersion
from PySide6.QtQml import QQmlComponent, QQmlEngine

QML = Path(__file__).resolve().parents[1] / "gigaforge" / "desktop" / "qml"
ARMS = ("direct", "shared")


class Bridge(QObject):
    """Match the two notify signals and QVariantList reads used in the desktop."""

    eventsChanged = Signal()
    stateChanged = Signal()

    def __init__(self):
        super().__init__()
        self.rows = []
        self.reads = 0
        self.catalog = [
            {"name": f"worker-{i}", "role": "Review", "status": "В каталоге"} for i in range(14)
        ]

    @Property(list, notify=eventsChanged)
    def events(self):
        self.reads += 1
        return list(self.rows)

    @Property(list, notify=stateChanged)
    def agents(self):
        return self.catalog

    @Property(bool, notify=stateChanged)
    def running(self):
        return True

    def publish(self, rows):
        self.rows = rows
        self.eventsChanged.emit()
        self.stateChanged.emit()


def fixture():
    history = [{"kind": "command", "data": {"role": "user"}}]
    frames = []
    for i in range(313):
        slot = i // 2 % 14
        data = {
            "event": "subagent.finish" if i % 2 else "subagent.start",
            "name": f"worker-{slot}",
            "spawn_index": slot,
            "ok": i % 5 != 0,
            "duration_ms": i,
        }
        history.append({"kind": "step", "data": data})
        if len(history) >= 250:
            frames.append(history[-250:])
    return frames


class Probe:
    def __init__(self, arm):
        self.bridge = Bridge()
        self.engine = QQmlEngine()
        self.engine.rootContext().setContextProperty("bridge", self.bridge)
        shared = arm == "shared"
        # c2af617: both mounted views evaluated this expression independently.
        projection = (
            "store.current"
            if shared
            else "Evidence.snapshot(bridge.events, bridge.agents, bridge.running)"
        )
        store = "property QtObject store: AgentEvidenceStore { source: bridge }" if shared else ""
        code = f'''import QtQml
import "AgentEvidence.js" as Evidence
QtObject {{
    {store}
    readonly property var graph: {projection}
    readonly property var timeline: {projection}
}}'''
        self.component = QQmlComponent(self.engine)
        self.component.setData(code.encode(), QUrl.fromLocalFile(str(QML / "Probe.qml")))
        self.view = self.component.create()
        if self.view is None:
            raise RuntimeError(self.component.errorString())

    def sample(self, frames, width):
        self.bridge.publish(frames[0])
        QCoreApplication.processEvents()
        self.bridge.reads = 0
        cpu = wall = 0
        digest = hashlib.sha256()
        for start in range(1, len(frames), width):
            batch = frames[start : start + width]
            before = time.process_time_ns()
            begin = time.perf_counter_ns()
            for frame in batch:
                self.bridge.publish(frame)
            QCoreApplication.processEvents()
            wall += time.perf_counter_ns() - begin
            cpu += time.process_time_ns() - before

            # Validate both consumers at *every* drain, not just at the end.
            graph = self.view.property("graph").toVariant()
            timeline = self.view.property("timeline").toVariant()
            expected_ms = batch[-1][-1]["data"]["duration_ms"]
            if graph != timeline or graph["events"][-1]["elapsed"] != expected_ms:
                raise RuntimeError("Stale or inconsistent event projection")
            digest.update(json.dumps(graph, sort_keys=True, separators=(",", ":")).encode())
        return {"reads": self.bridge.reads, "cpu_ns": cpu, "wall_ns": wall}, digest.hexdigest()


def measure(probes, frames, width, pairs):
    expected = probes["direct"].sample(frames, width)[1]
    if probes["shared"].sample(frames, width)[1] != expected:
        raise RuntimeError("Warm-up results differ")
    samples = []
    for index in range(pairs):
        row = {"first": ARMS[index % 2]}
        for arm in ARMS if index % 2 == 0 else reversed(ARMS):
            row[arm], digest = probes[arm].sample(frames, width)
            if digest != expected:
                raise RuntimeError("Evidence changed across arms or repeats")
        if row["direct"]["reads"] < 2 * (len(frames) - 1):
            raise RuntimeError("Both direct consumers must observe the changes")
        if row["shared"]["reads"] != (len(frames) - 1) // width:
            raise RuntimeError("Shared store must read the event window once per batch")
        samples.append(row)
    medians = {
        arm: {
            key: statistics.median(sample[arm][key] for sample in samples)
            for key in ("reads", "cpu_ns", "wall_ns")
        }
        for arm in ARMS
    }
    return {"burst": width, "digest": expected, "medians": medians, "pairs": samples}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pairs", type=int, default=6)
    args = parser.parse_args()
    if not 2 <= args.pairs <= 30 or args.pairs % 2:
        parser.error("--pairs must be even and between 2 and 30")
    app = QCoreApplication([])
    frames = fixture()
    probes = {arm: Probe(arm) for arm in ARMS}
    try:
        results = [measure(probes, frames, width, args.pairs) for width in (1, 8)]
    finally:
        for probe in probes.values():
            probe.view.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    report = {
        "schema": "gigaforge.agent-evidence.v1",
        "qt": qVersion(),
        "python": platform.python_version(),
        "arch": platform.machine(),
        "events_per_sample": len(frames) - 1,
        "retained": len(frames[0]),
        "source_sha256": {
            name: hashlib.sha256((QML / name).read_bytes()).hexdigest()
            for name in ("AgentEvidence.js", "AgentEvidenceStore.qml")
        },
        "results": results,
    }
    print(json.dumps(report, indent=2))
    app.quit()


if __name__ == "__main__":
    main()
