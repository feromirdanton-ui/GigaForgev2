"""Drive the desktop entry point with and without emergency graphics recovery."""

from __future__ import annotations

import os
import runpy
import subprocess
import sys
import traceback
from pathlib import Path

import pytest


@pytest.mark.parametrize("recovery", [False, True])
def test_workspace_shell(tmp_path, recovery):
    pytest.importorskip("PySide6.QtQuick")
    from scripts.check_offline import copy_sources, environment

    # A fresh HOME and source copy keep the desktop away from user settings,
    # credentials and project files. Use the same network guard as the Qt gate.
    src = tmp_path / "src"
    copy_sources(Path(__file__).resolve().parents[1], src)
    env = environment(tmp_path)
    env.update(
        PYTHONPATH=os.pathsep.join((env["PYTHONPATH"], str(src))),
        GIGAFORGE_TEST_REPO=str(tmp_path / "Atlas"),
        GIGAFORGE_RUNTIME_PROFILE="native",
        GIGAFORGE_SKIP_MODEL_PROBE="1",
        GIGAFORGE_SAFE_GRAPHICS="1" if recovery else "0",
        QT_QPA_PLATFORM="offscreen",
        QT_QUICK_BACKEND="invalid-before-override" if recovery else "software",
        QT_QUICK_CONTROLS_STYLE="Basic",
    )
    result = subprocess.run(
        [sys.executable, str(src / "tests" / Path(__file__).name)],
        cwd=src, env=env, timeout=120, capture_output=True, encoding="utf-8",
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "QML load warning:" not in result.stderr, result.stderr
    assert not (tmp_path / "guard/network-attempt").exists()


def _launch():
    from types import SimpleNamespace
    from unittest.mock import Mock, patch

    from PySide6.QtCore import QObject, QPointF, QSettings, Qt, QTimer
    from PySide6.QtGui import QGuiApplication, QInputMethodEvent
    from PySide6.QtQml import qmlEngine
    from PySide6.QtQuick import QQuickWindow
    from PySide6.QtTest import QTest

    repo = Path(os.environ["GIGAFORGE_TEST_REPO"])
    repo.mkdir()
    recovery = os.environ["GIGAFORGE_SAFE_GRAPHICS"] == "1"
    attachment = repo / "report.txt"
    attachment.write_text("00001", encoding="utf-8")
    app = None
    settings = QSettings("GigaForge", "GigaForge")
    settings.setValue("Jubilee/values", {"safeGraphics": False})
    settings.sync()
    # Do not initialize a real WebEngine, download runtimes or send a request.
    initialize = Mock()
    sys.modules["PySide6.QtWebEngineQuick"] = SimpleNamespace(
        QtWebEngineQuick=SimpleNamespace(initialize=initialize)
    )
    from gigaforge import runtime_dependencies

    dependencies = Mock(return_value=[])
    runtime_dependencies.ensure_goal_support_packages = dependencies
    runtime_dependencies.ensure_browser_runtime = Mock(return_value=SimpleNamespace(available=True))

    def sync():
        for _ in range(3):
            app.processEvents()

    failures = []
    completed = False

    def check():
        window = next(w for w in app.topLevelWindows() if isinstance(w, QQuickWindow))
        bridge = qmlEngine(window).rootContext().contextProperty("bridge")
        bridge.setMotionEnabled(False)
        window.resize(1024, 740)
        window.requestActivate()
        sync()

        def item(name):
            result = window.findChild(QObject, name)
            assert result is not None, name
            return result

        def key(code, mods=Qt.NoModifier):
            QTest.keyClick(window, code, mods)
            sync()

        def enter(text):
            event = QInputMethodEvent()
            event.setCommitString(text)
            app.sendEvent(window.activeFocusItem(), event)
            sync()

        def click(control):
            assert control.isVisible() and control.isEnabled()
            middle = QPointF(control.width() / 2, control.height() / 2)
            point = control.mapToScene(middle).toPoint()
            assert 0 < point.x() < window.width() and 0 < point.y() < window.height()
            QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, point)
            sync()

        def starter(index):
            return next(c for c in item("forgeStarterGrid").childItems()
                        if c.objectName() == f"forgeStarterButton_{index}")

        assert not bridge.connected and bridge.offlinePreview == recovery
        assert bridge.goalRuntimeReady == recovery and not bridge.goalRuntimeRunning
        dependencies.assert_not_called()
        assert os.environ["QT_QUICK_BACKEND"] == "software"
        assert initialize.call_count == (0 if recovery else 1)
        assert window.property("graphicsForced") == recovery
        assert window.property("safeGraphics") == recovery
        field = item("livingField")
        assert item("referencePhotonicLoader").parentItem() == field

        def welcome_geometry():
            return {
                name: (item(name).mapToScene(QPointF()), item(name).width(), item(name).height())
                for name in ("starterSignature", "starterHint", "forgeStarterGrid",
                             "chatTranscript", "taskComposerPanel", "composerSendButton")
            }

        geometry = welcome_geometry()
        palette = field.property("resolvedPalette").toVariant()
        assert item("starterSignature").isVisible()
        key(Qt.Key_F12, Qt.ControlModifier | Qt.ShiftModifier)
        key(Qt.Key_F12, Qt.ControlModifier | Qt.ShiftModifier)
        assert window.property("safeGraphics")
        assert field.property("referenceStatus") == "safe-graphics"
        QTest.qWait(600)
        assert field.property("resolvedPalette").toVariant() == palette
        assert not field.property("useGpuField") and not field.property("useReferenceField")
        assert not window.property("graphicsMoving") and not window.property("shellMotion")
        assert item("starterSignature").isVisible() and welcome_geometry() == geometry
        ribbon = item("prismWelcomeLoader")
        assert ribbon.property("active") and ribbon.childItems()[0].property("phase") == 0
        assert ribbon.childItems()[0].property("beamPalette").toVariant() == palette
        assert ribbon.mapToScene(QPointF(0, ribbon.height())).y() < item("chatWelcomeHero").mapToScene(QPointF()).y()
        settings.sync()
        assert settings.value("Jubilee/values")["safeGraphics"] == (not recovery)
        graph = item("forgeAgentNetwork")
        transcript = item("chatTranscript")
        context = item("contextPane")
        assert not graph.isVisible() and not context.isVisible()
        assert not item("pageHeading").isVisible()
        assert item("conversationTitle").isVisible()
        composer = item("taskComposer")
        send = item("composerSendButton")
        assert item("composerStatus").isVisible() and item("composerStatus").property("text") == (
            "Локальная демонстрация" if recovery else "Нет подключения"
        )
        click(starter(0))
        assert composer.hasActiveFocus() and composer.property("selectedText") == "[фрагмент кода]"
        enter("00001")
        draft = composer.property("text")
        assert "00001" in draft and not starter(1).isEnabled()
        assert not bridge.running and not bridge.events

        # On the smallest supported window the graph temporarily replaces
        # the reading pane, never the draft. Escape returns to the composer.
        toggle = item("chatGraphToggle")
        click(toggle)
        assert graph.isVisible() and not transcript.isVisible() and composer.isVisible()
        key(Qt.Key_Escape)
        assert composer.hasActiveFocus() and transcript.isVisible() and not graph.isVisible()
        assert composer.property("text") == draft
        click(item("contextToggleButton"))
        assert context.isVisible() and send.isVisible() and composer.width() > 0
        click(item("contextToggleButton"))
        assert not context.isVisible() and bridge.contextPanelVisible

        # Opening a wider window must not suddenly reduce the space for a chat.
        previous = 0
        for width, height in ((1024, 740), (1280, 800), (1540, 980), (1914, 1010)):
            window.resize(width, height)
            sync()
            assert transcript.width() > previous and transcript.height() >= 370
            previous = transcript.width()
            assert not graph.isVisible() and not context.isVisible()
        key(Qt.Key_G, Qt.ControlModifier | Qt.ShiftModifier)
        assert graph.isVisible() and transcript.isVisible() and 0 < transcript.width() < previous
        window.resize(1024, 740)
        sync()
        assert graph.isVisible() and not transcript.isVisible()
        key(Qt.Key_G, Qt.ControlModifier | Qt.ShiftModifier)
        assert composer.hasActiveFocus() and composer.property("text") == draft

        # Long multiline drafts grow to a bound, then scroll instead of
        # spilling into mode and send controls. Check the actual cursor.
        viewport = item("composerViewport")
        initial_height = viewport.height()
        key(Qt.Key_A, Qt.ControlModifier)
        enter("\n".join(f"Invoice {n:05d}" for n in range(24)))
        QTest.qWait(50)
        cursor = composer.property("cursorRectangle")
        cursor_y = composer.mapToItem(viewport, QPointF(cursor.x(), cursor.y())).y()
        assert initial_height < viewport.height() < composer.property("contentHeight")
        assert 0 <= cursor_y < viewport.height() and send.isVisible()
        key(Qt.Key_A, Qt.ControlModifier)
        enter(draft)
        assert composer.property("text") == draft and not bridge.events
        if not recovery:
            assert send.property("text") == "Настроить"
            key(Qt.Key_Return)
            dialog = item("providerDialog")
            assert dialog.property("visible") and composer.property("text") == draft
            key(Qt.Key_Escape)
            key(Qt.Key_C, Qt.ControlModifier | Qt.ShiftModifier)
            floating = item("floatingChatComposer")
            assert floating.hasActiveFocus()
            enter("03301")
            key(Qt.Key_Return)
            assert dialog.property("visible") and floating.property("text") == "03301"
            key(Qt.Key_Escape)
            key(Qt.Key_C, Qt.ControlModifier | Qt.ShiftModifier)
            assert composer.property("text") == draft
            floating.clear()
            composer.clear()
            assert not bridge.applyProvider("ollama", "http://127.0.0.1:11434/v1", "atlas-local")
            assert bridge.connected
            dependencies.assert_not_called()

        composer.clear()
        bridge.setLanguage("en")
        bridge.setMode("goal")
        window.resize(1540, 980)
        sync()
        assert item("forgeAgentNetwork").isVisible()
        assert item("heroStateValue").property("text") == ("Local demo" if recovery else "Goal setup required")
        click(starter(0))
        assert bridge.mode == "goal" and composer.property("selectedText") == "[describe a measurable outcome]"
        draft = composer.property("text")
        if not recovery:
            assert send.property("text") == "Prepare"
            key(Qt.Key_Return)
            assert send.hasActiveFocus() and composer.property("text") == draft
            dependencies.assert_not_called()
            click(send)
            for _ in range(50):
                if bridge.goalRuntimeReady:
                    break
                QTest.qWait(10)
            dependencies.assert_called_once()
        assert bridge.goalRuntimeReady and send.property("text") == "Run"
        assert composer.property("text") == draft and not bridge.running and not bridge.events

        # A rejected dispatch must not silently mark the attachment body as sent.
        bridge.setMode("chat")
        bridge.attachFile(str(attachment))
        sync()
        with patch.object(type(bridge), "_engine", side_effect=RuntimeError("test rejection")) as failed:
            click(send)
            failed.assert_called_once()
        assert composer.property("text") == draft and len(bridge.attachments) == 1
        assert bridge._attachment_tracker is None and not bridge.events

        # A local rejection and an accepted stream that fails before its first
        # reply are different. The latter clears the draft but shows the error,
        # and a deliberate re-attachment must include the original body.
        engine = Mock()
        engine.stream.side_effect = RuntimeError("synthetic stream error")
        with patch.object(type(bridge), "_engine", return_value=engine):
            for attempt in range(2):
                if attempt:
                    bridge.attachFile(str(attachment))
                    composer.setProperty("text", "Try again")
                    sync()
                click(send)
                for _ in range(100):
                    if not bridge.running:
                        break
                    QTest.qWait(10)
                assert not bridge.running and bridge.events[-1]["kind"] == "error"
                assert not composer.property("text") and not bridge.attachments
                assert bridge._attachment_tracker is None
                assert engine.stream.call_count == attempt + 1
                assert "00001" in engine.stream.call_args.args[0]

    def probe():
        nonlocal completed
        try:
            check()
            completed = True
        except Exception:
            failures.append(traceback.format_exc())
        finally:
            app.quit()

    # Let the launcher choose the renderer and create the very first Qt app.
    original_exec = QGuiApplication.exec

    def execute():
        nonlocal app
        app = QGuiApplication.instance()
        QTimer.singleShot(100, probe)
        return original_exec()

    QGuiApplication.exec = staticmethod(execute)
    sys.argv = ["gigaforge.desktop", "--repo", str(repo), "--view", "chat"]
    if recovery:
        sys.argv.append("--offline")
    try:
        runpy.run_module("gigaforge.desktop", run_name="__main__")
    except SystemExit as exc:
        assert exc.code == 0, exc.code
    assert completed, "\n".join(failures) or "The desktop closed before the check ran"


if __name__ == "__main__":
    _launch()
