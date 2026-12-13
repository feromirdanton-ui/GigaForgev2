"""Exercise provider selection and history isolation in the real offline shell."""

from __future__ import annotations

import os
import runpy
import subprocess
import sys
import traceback
from pathlib import Path


def test_desktop_provider_switch(tmp_path):
    import pytest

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
        GIGAFORGE_CUSTOM_BASE_URL="https://api.example.invalid/v1",
        GIGAFORGE_CUSTOM_API_KEY="test-value-not-a-provider-key",
        QT_QPA_PLATFORM="offscreen",
        QT_QUICK_BACKEND="software",
        QT_QUICK_CONTROLS_STYLE="Basic",
    )
    result = subprocess.run(
        [sys.executable, str(src / "tests" / Path(__file__).name)],
        cwd=src, env=env, timeout=120, capture_output=True, encoding="utf-8",
    )
    assert "test-value-not-a-provider-key" not in result.stdout + result.stderr
    assert result.returncode == 0, result.stdout + result.stderr
    assert "QML load warning:" not in result.stderr, result.stderr
    assert not (tmp_path / "guard/network-attempt").exists()


def _launch():
    from PySide6.QtCore import QObject, QPointF, Qt, QTimer
    from PySide6.QtGui import QGuiApplication, QInputMethodEvent
    from PySide6.QtQml import qmlEngine
    from PySide6.QtQuick import QQuickWindow
    from PySide6.QtTest import QTest

    repo = Path(os.environ["GIGAFORGE_TEST_REPO"])
    chats = repo / ".gigaforge" / "chat"
    chats.mkdir(parents=True)
    history = chats / "report.jsonl"
    original = '{"kind":"command","text":"Отчёт","data":{"role":"user"}}\n'
    history.write_text(original, encoding="utf-8")
    attachment = repo / "report.txt"
    attachment.write_text("00001", encoding="utf-8")
    app = QGuiApplication([])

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

        presets = item("providerPresets")
        dialog = item("providerDialog")
        url = item("providerBaseUrl")
        model = item("providerModelId")
        trust = item("providerTrustOrigin")
        apply = item("applyProvider")
        composer = item("taskComposer")
        options = bridge.providerOptions
        ids = [row["id"] for row in options]
        assert "test-value-not-a-provider-key" not in repr(options)
        assert bridge.offlinePreview and not bridge.connected
        assert bridge.activeProvider == "giga"
        loopback = "http://127.0.0.1:8000/v1"
        custom = "https://api.example.invalid/v1"
        assert bridge.providerIssue("custom", custom, "atlas") == ""
        assert bridge.providerIssue("custom", custom + "x", "atlas") == "binding"
        assert bridge.providerIssue("custom", custom + "?secret=value", "atlas") == "url"
        assert bridge.providerIssue("custom", custom + "/chat/completions", "atlas") == "suffix"
        assert bridge.providerIssue("openai", custom, "atlas") == "url"
        assert bridge.providerIssue("ollama", loopback, "atlas") == "url"

        def choose(provider):
            assert presets.hasActiveFocus()
            delta = ids.index(provider) - presets.property("currentIndex")
            for _ in range(abs(delta)):
                key(Qt.Key_Down if delta > 0 else Qt.Key_Up)
            assert presets.property("currentIndex") == ids.index(provider)

        def open_palette():
            key(Qt.Key_K, Qt.ControlModifier)
            assert item("commandSearch").hasActiveFocus()
            enter("base url")
            key(Qt.Key_Return)
            assert dialog.property("visible") and presets.hasActiveFocus()

        # The old conversation, staged files and composer are never implicitly
        # sent to, or discarded for, a newly configured destination.
        bridge.openChatSession("report")
        assert bridge.activeSessionId == "report" and bridge.events
        composer.setProperty("text", "Черновик")
        click(item("settingsProviderButton"))
        choose("ollama")
        assert url.property("readOnly") and url.property("text") == "http://127.0.0.1:11434/v1"
        key(Qt.Key_Return)
        assert model.hasActiveFocus()
        enter("atlas:local")
        assert not apply.isEnabled() and "черновик" in item("providerFeedback").property("text")
        key(Qt.Key_Escape)
        assert bridge.activeProvider == "giga" and composer.property("text") == "Черновик"
        composer.setProperty("text", "")
        bridge.attachFile(str(attachment))
        assert bridge.applyProvider("custom", loopback, "atlas") == "draft"
        assert bridge.activeSessionId == "report" and len(bridge.attachments) == 1
        bridge.removeAttachment(str(attachment))

        click(item("settingsProviderButton"))
        choose("anthropic")
        assert url.property("readOnly") and url.property("text") == "https://api.anthropic.com/v1"
        assert "GIGAFORGE_ANTHROPIC_API_KEY" in item("providerKeySource").property("text")
        choose("custom")
        assert not url.property("readOnly") and not url.property("text")
        key(Qt.Key_Return)
        assert url.hasActiveFocus()
        enter("http://remote.invalid/v1")
        key(Qt.Key_Return)
        enter("atlas-local")
        key(Qt.Key_Return)
        assert trust.hasActiveFocus()
        key(Qt.Key_Space)
        assert trust.property("checked") and not apply.isEnabled()
        click(url)
        key(Qt.Key_A, Qt.ControlModifier)
        enter(loopback)
        assert not trust.property("checked") and not apply.isEnabled()
        key(Qt.Key_Return)
        key(Qt.Key_Return)
        key(Qt.Key_Space)
        assert apply.isEnabled() and bridge.activeSessionId == "report"
        bridge._engines["chat"] = object()
        bridge._attachment_tracker = object()
        bridge._pending_goal_resume_id = "old-goal"
        key(Qt.Key_Tab)
        key(Qt.Key_Tab)
        assert apply.hasActiveFocus()
        key(Qt.Key_Return)
        assert not dialog.property("visible")
        assert bridge.activeProvider == "custom" and bridge.providerBaseUrl == loopback
        assert bridge.modelName == "atlas-local" and bridge.modelChoices == ["atlas-local"]
        assert not bridge.ctx.runtime.provider_profile.has_key
        assert not bridge.activeSessionId and not bridge.events and not bridge._last_event
        assert not bridge._pending_goal_resume_id and not bridge._engines
        assert bridge._attachment_tracker is None and history.read_text(encoding="utf-8") == original
        assert bridge.offlinePreview and not bridge.connected
        bridge.setModel("stale-giga-model")
        bridge.refreshModels()
        assert bridge.modelName == "atlas-local" and not bridge.modelCatalogBusy
        assert not bridge._settings.contains("model/selected")

        window.resize(1540, 980)
        bridge.setLanguage("en")
        app.processEvents()
        click(item("modelSelectorButton"))
        assert not item("refreshModelCatalogButton").isVisible()
        click(item("modelProviderSettings"))
        assert url.property("text") == loopback and model.property("text") == "atlas-local"
        assert not trust.property("checked") and not apply.isEnabled()
        choose("openai")
        assert url.property("text") == "https://api.openai.com/v1" and not model.property("text")
        key(Qt.Key_Return)
        enter("test-model")
        assert not apply.isEnabled() and "restart" in item("providerFeedback").property("text")
        key(Qt.Key_Escape)
        assert bridge.activeProvider == "custom"
        # Deliberately reopened history survives a model-only change. A change
        # of URL within Custom is still a new destination.
        bridge.openChatSession("report")
        assert not bridge.applyProvider("custom", loopback, "atlas-next")
        assert bridge.activeSessionId == "report" and bridge.events
        assert not bridge.applyProvider("custom", loopback.replace("8000", "8001"), "atlas-next")
        assert not bridge.activeSessionId and not bridge.events
        # A synthetic key is usable only with its bound HTTPS base URL. Even
        # constructing this client must not make a connection or a DNS lookup.
        assert not bridge.applyProvider("custom", custom, "atlas-cloud")
        assert bridge.ctx.runtime.provider_profile.has_key
        assert bridge.applyProvider("custom", custom + "x", "atlas-cloud") == "binding"
        assert bridge.providerBaseUrl == custom and bridge.modelName == "atlas-cloud"
        assert "test-value-not-a-provider-key" not in repr(bridge.providerOptions)
        assert "test-value-not-a-provider-key" not in bridge.statusText
        open_palette()
        choose("giga")
        key(Qt.Key_Return)
        assert apply.hasActiveFocus()
        key(Qt.Key_Return)
        assert bridge.activeProvider == "giga" and bridge.modelName.startswith("GigaChat")
        assert not bridge.connected and history.read_text(encoding="utf-8") == original
        assert not (repo / ".env").exists() and not (Path.home() / ".env").exists()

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
    sys.argv = ["gigaforge.desktop", "--offline", "--repo", str(repo), "--view", "settings"]
    try:
        runpy.run_module("gigaforge.desktop", run_name="__main__")
    except SystemExit as exc:
        assert exc.code == 0, exc.code
    assert completed, "\n".join(failures) or "The desktop closed before the check ran"


if __name__ == "__main__":
    _launch()
