"""Exercise the real local desktop shell, not just the two find controls."""

from __future__ import annotations

import json
import os
import runpy
import subprocess
import sys
import traceback
from pathlib import Path
from time import monotonic


def test_desktop_history_to_message(tmp_path):
    import pytest

    pytest.importorskip("PySide6.QtQuick")
    from scripts.check_offline import copy_sources, environment

    # The package can load .env files alongside its source and in HOME. Test a
    # private source copy in a fresh process with the offline network guard.
    root = Path(__file__).resolve().parents[1]
    src = tmp_path / "src"
    copy_sources(root, src)
    env = environment(tmp_path)
    env.update(
        PYTHONPATH=os.pathsep.join((env["PYTHONPATH"], str(src))),
        GIGAFORGE_TEST_REPO=str(tmp_path / "Atlas"),
        GIGAFORGE_RUNTIME_PROFILE="native",
        GIGAFORGE_SKIP_MODEL_PROBE="1",
        QT_QPA_PLATFORM="offscreen",
        QT_QUICK_BACKEND="software",
        QT_QUICK_CONTROLS_STYLE="Basic",
    )
    result = subprocess.run(
        [sys.executable, str(src / "tests" / Path(__file__).name)],
        cwd=src,
        env=env,
        timeout=90,
        capture_output=True,
        encoding="utf-8",
    )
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
    events = [
        {"kind": "command", "text": "Отчёт за год", "data": {"role": "user"}},
        {
            "kind": "command",
            "text": "Чек № 00001\n\nProject workspace: the selected project root.\nhidden-data",
            "data": {"role": "user"},
        },
        {"kind": "say", "text": "Позиция\n" * 90 + "Сумма по чеку 00001: 40,00 EUR."},
        {"kind": "say", "text": "Конец отчёта."},
    ]
    (chats / "report.jsonl").write_text(
        "\n".join(json.dumps(row) for row in events) + "\n", encoding="utf-8"
    )
    app = QGuiApplication([])
    failures = []
    completed = False

    def check():
        window = next(w for w in app.topLevelWindows() if isinstance(w, QQuickWindow))
        qmlEngine(window).rootContext().contextProperty("bridge").setMotionEnabled(False)
        window.resize(1024, 740)
        window.requestActivate()

        def item(name):
            result = window.findChild(QObject, name)
            assert result is not None, name
            return result

        def key(code, modifiers=Qt.NoModifier):
            QTest.keyClick(window, code, modifiers)
            app.processEvents()

        def enter(text):
            event = QInputMethodEvent()
            event.setCommitString(text)
            app.sendEvent(window.activeFocusItem(), event)
            app.processEvents()

        window.setProperty("chatHistoryVisible", False)
        key(Qt.Key_H, Qt.ControlModifier)
        assert item("chatHistorySearch").hasActiveFocus()
        enter("отчет")
        key(Qt.Key_Return)
        assert window.property("activePage") == "forge"
        assert not window.property("chatHistoryVisible")
        assert not item("forgeAgentNetwork").isVisible()
        assert item("conversationTitle").property("text") == "Отчёт за год"
        composer = item("taskComposer")
        assert composer.hasActiveFocus()
        window.setProperty("chatHistoryVisible", True)
        enter("Черновик")
        key(Qt.Key_N, Qt.ControlModifier)
        assert item("conversationTitle").property("text") == "Новый чат"
        assert not composer.property("text") and composer.hasActiveFocus()
        key(Qt.Key_H, Qt.ControlModifier)
        enter("отчет")
        key(Qt.Key_Return)
        assert composer.property("text") == "Черновик"
        assert item("conversationTitle").property("text") == "Отчёт за год"
        key(Qt.Key_F, Qt.ControlModifier)
        assert item("transcriptFindInput").hasActiveFocus()
        enter("00001")
        assert item("transcriptFindStatus").property("text").endswith("1 из 2")
        key(Qt.Key_Return)
        assert item("transcriptFindStatus").property("text").endswith("2 из 2")

        def match_in_view():
            transcript = item("chatTranscript")
            for row in transcript.property("contentItem").childItems():
                match = row.findChild(QObject, "transcriptMatchText")
                if match is not None and match.isVisible():
                    assert match.property("selectedText") == "00001"
                    glyph = match.positionToRectangle(match.property("selectionStart"))
                    y = match.mapToItem(transcript, QPointF(glyph.x(), glyph.y())).y()
                    return 0 <= y < transcript.height()
            return False

        # The SplitView may need multiple layout passes to create, measure and
        # scroll the delegate. Wait for the selected glyph, not a frame count.
        for wide in (False, True):
            if wide:
                window.resize(1540, 980)
                QTest.qWait(50)
                assert not item("forgeAgentNetwork").isVisible()
                key(Qt.Key_G, Qt.ControlModifier | Qt.ShiftModifier)
                assert item("transcriptFindInput").hasActiveFocus()
            deadline = monotonic() + 10
            while item("forgeAgentNetwork").isVisible() != wide or not match_in_view():
                assert monotonic() < deadline, "Selected text did not reach the viewport"
                QTest.qWait(10)
        key(Qt.Key_F, Qt.ControlModifier)
        enter("hidden-data")
        assert item("transcriptFindStatus").property("text") == "Совпадений нет"
        key(Qt.Key_Escape)
        assert composer.hasActiveFocus() and composer.property("text") == "Черновик"

        # Real composer: navigation alone must neither switch the mode nor send
        # the pending draft. Explicit activation must update the Qt bridge.
        selector = item("taskModeSelector")
        controls = {item.objectName(): item for item in selector.childItems()[0].childItems()}
        controls["modeButton_chat"].forceActiveFocus(Qt.TabFocusReason)
        key(Qt.Key_Right)
        assert controls["modeButton_agent"].hasActiveFocus()
        assert selector.property("mode") == "chat"
        key(Qt.Key_Return)
        assert selector.property("mode") == "agent"
        assert composer.property("text") == "Черновик"
        key(Qt.Key_Home)
        key(Qt.Key_Return)
        assert selector.property("mode") == "chat"
        assert composer.property("text") == "Черновик"

        # Resizing a *previously expanded* toolbar must collapse captions,
        # not let its old implicit minimum clip the last action. Exercise both
        # composers on the smallest desktop, with all Goal actions present.
        bridge = qmlEngine(window).rootContext().contextProperty("bridge")
        bridge.setMode("goal")
        window.resize(1024, 740)
        key(Qt.Key_C, Qt.ControlModifier | Qt.ShiftModifier)
        floating = item("floatingChatWindow")
        assert floating.isVisible()
        for density in ("compact", "airy"):
            bridge.setDensity(density)
            floating.setProperty("width", 850)
            QTest.qWait(80)
            assert item("floatingChatModeControl").property("showLabels")
            floating.setProperty("width", 350)
            QTest.qWait(80)
            assert not item("floatingChatModeControl").property("showLabels")
            for panel, names in (
                (item("taskComposerPanel"), ("taskModeSelector", "attachFileButton",
                   "subagentsButton", "goalHistoryButton", "composerSendButton")),
                (floating, ("floatingChatModeControl", "floatingAttachFileButton",
                   "floatingSubagentsButton", "floatingChatSendButton")),
            ):
                right = 0
                for name in names:
                    action = item(name)
                    assert action.isVisible() and min(action.width(), action.height()) >= 36, name
                    point = action.mapToItem(panel, QPointF(0, 0))
                    assert point.x() >= right and 0 <= point.y() <= panel.height() - action.height(), name
                    right = point.x() + action.width()
                    assert right <= panel.width(), name
            for name in ("attachFileIcon", "subagentsIcon", "floatingAttachFileIcon", "floatingSubagentsIcon"):
                icon = item(name)
                assert icon.isVisible() and icon.height() == icon.width() >= 22
            assert composer.property("text") == "Черновик" and not bridge.running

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
