"""Drive the real desktop shell with local, synthetic orchestration events."""

from __future__ import annotations

import os
import runpy
import subprocess
import sys
import traceback
from pathlib import Path
from unittest.mock import patch


def test_agent_evidence_in_desktop(tmp_path):
    import pytest

    pytest.importorskip("PySide6.QtQuick")
    from scripts.check_offline import copy_sources, environment

    src = tmp_path / "src"
    copy_sources(Path(__file__).resolve().parents[1], src)
    env = environment(tmp_path)
    env.update(
        PYTHONPATH=os.pathsep.join((env["PYTHONPATH"], str(src))),
        GIGAFORGE_RUNTIME_PROFILE="native",
        GIGAFORGE_SKIP_MODEL_PROBE="1",
        QT_QPA_PLATFORM="offscreen",
        QT_QUICK_BACKEND="software",
        QT_QUICK_CONTROLS_STYLE="Basic",
    )
    repo = tmp_path / "fixture"
    repo.mkdir()
    process = subprocess.run(
        [sys.executable, str(src / "tests" / Path(__file__).name), str(repo)],
        cwd=src,
        env=env,
        timeout=90,
        capture_output=True,
        encoding="utf-8",
    )
    assert process.returncode == 0, process.stdout + process.stderr
    assert "QML load warning:" not in process.stderr, process.stderr
    assert not (tmp_path / "guard/network-attempt").exists()


def _launch():
    from PySide6.QtCore import QObject, Qt, QTimer
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import qmlEngine
    from PySide6.QtQuick import QQuickWindow
    from PySide6.QtTest import QTest

    app = QGuiApplication([])
    failures = []
    completed = False

    def check():
        window = next(w for w in app.topLevelWindows() if isinstance(w, QQuickWindow))
        bridge = qmlEngine(window).rootContext().contextProperty("bridge")
        bridge.setMotionEnabled(False)
        bridge.setLanguage("en")
        bridge.setMode("chat")
        window.resize(1540, 980)
        window.requestActivate()
        window.navigateTo("forge", False)
        window.setProperty("chatHistoryVisible", False)

        def item(name):
            # Delegates may belong to a component's visual but not QObject tree.
            app.processEvents()
            pending = [window.contentItem()]
            while pending:
                node = pending.pop()
                if node.objectName() == name:
                    return node
                pending.extend(node.childItems())
            raise AssertionError(name)

        def press(name):
            target = item(name)
            assert target.isVisible(), name
            target.forceActiveFocus()
            QTest.keyClick(window, Qt.Key_Space)
            app.processEvents()

        def event(code, **data):
            bridge._accept_event({"kind": "step", "data": {"event": code, **data}})
            app.processEvents()

        def burst(focused, count):
            # Each event carries progress, not an unrelated full-shell refresh.
            target = item(focused)
            assert target.hasActiveFocus()
            revision = store.property("revision")
            before = len(role_updates)
            full_before = len(full_updates)
            with patch.object(bridge.ctx, "snapshot", return_value={"kpis": {"tokens": {"total": 1234}}}):
                for i in range(count):
                    bridge._accept_event({"kind": "tool", "data": {"name": "read_file"}, "text": f"Read {i}"})
                assert len(full_updates) == full_before
                assert window.property("displayStatusText") == f"Read {count - 1}"
                assert window.property("contextRunTokens") == 1234
                app.processEvents()
            assert len(role_updates) == before
            assert store.property("revision") == revision + 1
            assert target is item(focused) and target.hasActiveFocus()

        panel = item("forgeAgentNetwork")
        store = window.findChild(QObject, "agentEvidenceStore")
        assert store is not None
        initial = store.property("revision")
        roles = next(obj for obj in window.findChildren(QObject) if hasattr(obj, "filteredAgentsChanged"))
        full_updates = []
        bridge.stateChanged.connect(lambda: full_updates.append(True))
        role_updates = []
        roles.filteredAgentsChanged.connect(lambda: role_updates.append(True))
        bridge.refresh()
        assert not role_updates
        bridge.stateChanged.emit()
        app.processEvents()
        assert store.property("revision") == initial
        # Idle chat doesn't construct hidden graph nodes. The evidence store
        # stays alive and the graph is a deliberate user action.
        assert not panel.isVisible()
        assert not any(node.objectName().startswith("agentNetworkNode_")
                       for node in item("agentNetworkGraph").childItems())
        press("chatGraphToggle")
        assert panel.isVisible() and panel.property("showingConfiguredAgents")
        assert not item("agentNetworkCore").property("active")
        assert not panel.property("animateGraph")
        # Actual QML geometry: node cards, core, and optional label must not overlap.
        def bounds(node):
            return (node.x(), node.y(), node.width(), node.height())

        def separate(a, b):
            ax, ay, aw, ah = bounds(a)
            bx, by, bw, bh = bounds(b)
            return ax + aw <= bx + .01 or bx + bw <= ax + .01 or ay + ah <= by + .01 or by + bh <= ay + .01

        def check_graph_geometry():
            area = item("agentNetworkGraph")
            core = item("agentNetworkCore")
            nodes = [node for node in area.childItems()
                     if node.objectName().startswith("agentNetworkNode_") and node.isVisible()]
            assert nodes
            for i, node in enumerate(nodes):
                x, y, w, h = bounds(node)
                assert x >= -.01 and y >= -.01 and x+w <= area.width()+.01 and y+h <= area.height()+.01
                assert separate(node, core)
                assert all(separate(node, other) for other in nodes[:i])
            label = item("agentNetworkCoreLabel")
            if label.isVisible():
                assert separate(label, core)
                assert all(separate(label, node) for node in nodes)

        check_graph_geometry()
        window.resize(1024, 740)
        app.processEvents()
        if panel.isVisible() and item("agentNetworkGraph").isVisible():
            check_graph_geometry()
        window.resize(1540, 980)
        app.processEvents()
        bridge._running = True
        command = {"kind": "command", "data": {"role": "user"}}
        bridge._accept_event(command)
        event("subagents.spawn", count=7)
        assert panel.property("summary") == "Dispatched: 7"
        assert item("orchestrationParticipants").property("count") == 0

        event("subagent.start", name="reviewer", spawn_index=0)
        assert len(role_updates) == 2  # Batch and reviewer each changed once.
        event("subagent.finish", name="reviewer", spawn_index=0, ok=False, duration_ms=17)
        assert len(role_updates) == 3
        for i in range(1, 7):
            event("subagent.start", name=f"worker-{i}", spawn_index=i)
        assert item("orchestrationParticipants").property("count") == 7
        assert item("orchestrationOutcomes").property("text") == "Outcomes: 1/7"
        assert item("agentNetworkNode_0").property("stateLabel") == "Error"
        check_graph_geometry()
        assert not panel.property("animateGraph")  # Reduced motion, even while running.
        assert panel.property("pageCount") > 1
        press("agentNetworkNextPage")
        assert panel.property("graphPage") == 1
        for _ in range(panel.property("pageCount") - 1):
            press("agentNetworkNextPage")
        assert panel.property("graphPage") == 0
        press("agentNetworkNode_0")
        burst("agentNetworkNode_0", 8)
        selected = panel.property("selectedAgentId")
        assert selected
        press("chatGraphToggle")
        assert not panel.isVisible() and panel.property("selectedAgentId") == selected
        press("chatGraphToggle")
        assert panel.isVisible() and panel.property("selectedAgentId") == selected
        assert item("agentNetworkEvidence").property("text") == "subagent.finish [0] · 17 ms"
        press("agentNetworkShowTrace")
        assert item("agentNetworkFlow").property("count") == 2
        press("agentNetworkShowTrace")
        assert item("agentNetworkFlow").property("count") == 17
        press("agentNetworkTab_graph")

        window.navigateTo("orchestrate", False)
        press("orchestrationParticipant_0")
        burst("orchestrationParticipant_0", 1)
        assert item("orchestrationTraceName").property("text") == "reviewer"
        assert item("orchestrationEvents").property("count") == 2
        press("orchestrationErrorsOnly")
        assert item("orchestrationEvents").property("count") == 1
        QTest.keyClick(window, Qt.Key_Escape)
        assert item("orchestrationEvents").property("count") == 2
        assert item("orchestrationTraceName").property("text") == "reviewer"
        press("orchestrationAllEvents")
        assert item("orchestrationEvents").property("count") == 18

        # Coalescing must not carry a selection into the next same-named role.
        press("orchestrationParticipant_0")
        press("orchestrationErrorsOnly")
        bridge._accept_event(command)
        bridge._accept_event({"kind": "step", "data": {"event": "subagents.spawn", "count": 2}})
        event("subagent.start", name="reviewer", spawn_index=0)
        event("subagent.start", name="worker-1", spawn_index=1)
        assert not panel.property("selectedAgentId")
        assert item("orchestrationEvents").property("count") == 3
        assert item("orchestrationOutcomes").property("text") == "Outcomes: 0/2"
        bridge._running = False
        bridge.stateChanged.emit()
        bridge.setLanguage("ru")
        window.navigateTo("forge", False)
        assert item("agentNetworkNode_1").property("stateLabel") == "Нет итога"
        bridge._accept_event(command)
        event("subagent.start", name="demo-only", simulated=True)
        assert item("orchestrationParticipants").property("count") == 0
        assert not panel.property("selectedAgentId")
        assert panel.property("summary").startswith("Демо")
        assert item("orchestrationRunState").property("text") == "ДЕМО"

        # End-of-run state changes without a new event still reach the catalog.
        bridge._finish_run({})
        app.processEvents()
        assert all(r["status"] != "Работает" for r in bridge.agents)
        assert window.property("contextActiveAgents").toVariant()
        other = Path(bridge.projectPath).parent / "other-project"
        other.mkdir()
        bridge.selectProjectFolder(other.as_uri(), "")
        app.processEvents()
        assert Path(bridge.projectPath) == other
        assert not window.property("contextActiveAgents").toVariant()
        assert all(r["status"] == "В каталоге" for r in bridge.agents)
        assert not store.property("current").toVariant()["participants"]

    def probe():
        nonlocal completed
        try:
            check()
            completed = True
        except Exception:
            failures.append(traceback.format_exc())
        finally:
            app.quit()

    QTimer.singleShot(100, probe)
    sys.argv = ["gigaforge.desktop", "--offline", "--repo", sys.argv[1], "--view", "settings"]
    try:
        runpy.run_module("gigaforge.desktop", run_name="__main__")
    except SystemExit as exc:
        assert exc.code == 0
    assert completed, "\n".join(failures) or "The desktop closed before the check ran"


if __name__ == "__main__":
    _launch()
