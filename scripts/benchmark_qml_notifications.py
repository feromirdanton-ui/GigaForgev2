"""Measure event delivery through a real offscreen desktop, not provider speed or FPS.

Use the Qt gate interpreter: python -I scripts/benchmark_qml_notifications.py
Compare alternating fresh processes with this same file copied to each checkout.
delivery_cpu_ms covers synchronous bridge delivery; cpu_ms and wall_ms include
one processEvents() call per event. Comparisons, setup and fixture writes are
excluded. Counts are QML model notifications, not a count of created controls.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import time
import traceback


def measure() -> dict:
    from PySide6.QtCore import QObject, QTimer
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import qmlEngine
    from PySide6.QtQuick import QQuickWindow

    repo = Path(os.environ["HOME"]) / "synthetic"
    chats = repo / ".gigaforge" / "chat"
    chats.mkdir(parents=True)
    for i in range(96):
        path = chats / f"chat{i:03}.jsonl"
        row = {"kind": "command", "text": f"Счёт {i:05} • 40,00 EUR", "data": {"role": "user"}}
        path.write_text(json.dumps(row) + "\n", encoding="utf-8")
        os.utime(path, (1700000000 + i,) * 2)

    app = QGuiApplication([])
    results = {}
    failures = []

    def drive():
        window = next(w for w in app.topLevelWindows() if isinstance(w, QQuickWindow))
        bridge = qmlEngine(window).rootContext().contextProperty("bridge")
        # Do not let a slower sample cross more periodic telemetry deadlines.
        timer = next(t for t in window.findChildren(QObject) if t.property("interval") == 1500)
        timer.setProperty("running", False)
        bridge.setMotionEnabled(False)
        bridge.setMode("chat")
        window.resize(1540, 980)
        window.requestActivate()
        window.navigateTo("forge", False)
        window.setProperty("chatHistoryVisible", True)
        app.processEvents()
        history = window.findChild(QObject, "chatHistoryPanel")
        agents = next(obj for obj in window.findChildren(QObject) if hasattr(obj, "filteredAgentsChanged"))
        store = window.findChild(QObject, "agentEvidenceStore")
        counts = dict(chat_list_signals=0, role_list_signals=0, events=0)

        def changed(key):
            counts[key] += 1

        history.visibleChatsChanged.connect(lambda: changed("chat_list_signals"))
        agents.filteredAgentsChanged.connect(lambda: changed("role_list_signals"))
        bridge.eventsChanged.connect(lambda: changed("events"))
        tools = [
            {"kind": "tool", "data": {"name": "read_file"}, "text": f"synthetic read {i}"}
            for i in range(30)
        ]
        start = {"kind": "step", "data": {"event": "subagent.start", "name": "reviewer"}}
        end = {"kind": "step", "data": {"event": "subagent.finish", "name": "reviewer", "ok": True}}
        rows = [start, *tools, end]
        bridge._running = True
        bridge._accept_event({"kind": "command", "text": "Review", "data": {"role": "user"}})
        app.processEvents()
        assert len(bridge.chatSessions) == 96
        for key in counts:
            counts[key] = 0

        digest = hashlib.sha256()
        wall = cpu = delivery = 0
        for i, row in enumerate(rows):
            before = time.process_time_ns()
            begin = time.perf_counter_ns()
            bridge._accept_event(row)
            delivery += time.process_time_ns() - before
            app.processEvents()
            wall += time.perf_counter_ns() - begin
            cpu += time.process_time_ns() - before
            current = store.property("current").toVariant()
            assert len(current["events"]) == i + 1
            assert current["participants"][0]["state"] == ("completed" if row is end else "running")
            visible = history.property("visibleChats")
            status = window.property("displayStatusText")
            assert status == bridge.statusText
            state = [
                current, agents.property("filteredAgents").toVariant(), status,
                visible.toVariant() if hasattr(visible, "toVariant") else visible,
            ]
            digest.update(json.dumps(state, sort_keys=True).encode())
        assert counts["events"] == len(rows)
        results.update(
            counts, wall_ms=wall / 1e6, cpu_ms=cpu / 1e6,
            delivery_cpu_ms=delivery / 1e6, digest=digest.hexdigest(),
        )

    def probe():
        try:
            drive()
        except Exception:
            failures.append(traceback.format_exc())
        finally:
            app.quit()

    QTimer.singleShot(100, probe)
    sys.argv = ["gigaforge.desktop", "--offline", "--repo", str(repo), "--view", "chat"]
    try:
        runpy.run_module("gigaforge.desktop", run_name="__main__")
    except SystemExit as exc:
        assert exc.code == 0
    assert results, "\n".join(failures) or "No result"
    return results


def main():
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root / "scripts"))
    from check_offline import copy_sources, environment

    with tempfile.TemporaryDirectory(prefix="gigaforge-ui-") as directory:
        base = Path(directory)
        copy_sources(root, base / "src")
        env = environment(base)
        env.update(QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software",
                   GIGAFORGE_RUNTIME_PROFILE="native", GIGAFORGE_SKIP_MODEL_PROBE="1")
        command = "import json; from scripts.benchmark_qml_notifications import measure; print(json.dumps(measure()))"
        result = subprocess.run(
            [sys.executable, "-c", command], cwd=base / "src", env=env,
            stdout=subprocess.PIPE, check=True, timeout=90,
        )
        if (base / "guard/network-attempt").exists():
            raise RuntimeError("The benchmark attempted network access")
        print(result.stdout.decode().strip())


if __name__ == "__main__":
    main()
