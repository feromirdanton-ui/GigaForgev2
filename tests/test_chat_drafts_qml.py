"""Drive chat draft changes through the real Qt window with a scripted backend."""

from __future__ import annotations

import json
import os
import runpy
import subprocess
import sys
import traceback
from pathlib import Path


def test_window_local_chat_drafts(tmp_path):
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
        QT_QPA_PLATFORM="offscreen",
        QT_QUICK_BACKEND="software",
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
    from unittest.mock import patch

    from PySide6.QtCore import QObject, QPointF, Qt, QTimer
    from PySide6.QtGui import QGuiApplication, QInputMethodEvent
    from PySide6.QtQml import qmlEngine
    from PySide6.QtQuick import QQuickWindow
    from PySide6.QtTest import QTest

    repo = Path(os.environ["GIGAFORGE_TEST_REPO"])
    chats = repo / ".gigaforge" / "chat"
    chats.mkdir(parents=True)
    for name, title, reply in (
        ("plans", "План на декабрь", "Сверить счета, проверить номера и подготовить отчёт."),
        ("report", "Сводка по расходам", "Два счёта на общую сумму 40,00 EUR."),
    ):
        rows = [
            {"kind": "command", "text": title, "data": {"role": "user"}},
            {"kind": "say", "text": reply},
        ]
        (chats / f"{name}.jsonl").write_text("\n".join(map(json.dumps, rows)) + "\n", encoding="utf-8")
    app = QGuiApplication([])
    failures = []
    completed = False

    def check():
        window = next(w for w in app.topLevelWindows() if isinstance(w, QQuickWindow))
        bridge = qmlEngine(window).rootContext().contextProperty("bridge")
        bridge.setMotionEnabled(False)
        window.resize(1024, 740)
        window.requestActivate()
        app.processEvents()

        def item(name):
            result = window.findChild(QObject, name)
            assert result is not None, name
            return result

        def key(code, mods=Qt.NoModifier):
            QTest.keyClick(window, code, mods)
            app.processEvents()

        def enter(text):
            event = QInputMethodEvent()
            event.setCommitString(text)
            app.sendEvent(window.activeFocusItem(), event)
            app.processEvents()

        def click(control):
            assert control.isVisible() and control.isEnabled()
            middle = QPointF(control.width() / 2, control.height() / 2)
            point = control.mapToScene(middle).toPoint()
            assert 0 < point.x() < window.width() and 0 < point.y() < window.height()
            QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, point)
            app.processEvents()

        def history(name):
            # ListView delegates belong to its visual tree.
            target = next(row for row in item("chatHistoryList").property("contentItem").childItems()
                          if row.objectName() == f"chatHistory_{name}" and row.isVisible())
            return target

        def open_chat(name):
            click(history(name))
            # Opening refreshes the ListView; allow old delegates to retire.
            QTest.qWait(45)
            assert bridge.activeSessionId == name and main.hasActiveFocus()
            assert history(name).property("modelData")["active"]

        # A periodic snapshot refresh must not replace the focused rename
        # delegate, reset the cursor or commit text before explicit Enter.
        updates = []
        item("chatHistoryPanel").visibleChatsChanged.connect(lambda: updates.append(True))
        history("plans").forceActiveFocus()
        key(Qt.Key_F2)
        editor = window.activeFocusItem()
        assert editor.objectName() == "renameChatTitleField"
        enter("Новый план на декабрь")
        editor.setProperty("cursorPosition", 5)
        bridge.refresh()
        bridge._refresh_chat_sessions()
        app.processEvents()
        assert not updates
        assert window.activeFocusItem() is editor and editor.property("cursorPosition") == 5
        assert history("plans").property("modelData")["title"] == "План на декабрь"
        key(Qt.Key_Return)
        assert history("plans").property("modelData")["title"] == "Новый план на декабрь"
        assert len(updates) == 1

        main = item("taskComposer")
        floating = item("floatingChatComposer")
        alpha = "Не отправлять: номер 00001"
        beta = "Добавить сверку счёта 03301 в пятницу."
        extra = "Только в отдельном окне"
        open_chat("report")
        enter(alpha)
        key(Qt.Key_C, Qt.ControlModifier | Qt.ShiftModifier)
        assert floating.hasActiveFocus()
        enter(extra)
        key(Qt.Key_C, Qt.ControlModifier | Qt.ShiftModifier)
        main.select(len(alpha) - 5, len(alpha))
        open_chat("plans")
        assert not main.property("text") and not floating.property("text")
        assert not main.property("canUndo") and not floating.property("canUndo")
        row = history("report")
        badge = row.findChild(QObject, "chatDraftBadge_report")
        assert badge.isVisible() and badge.property("text") == "Черновик"
        key(Qt.Key_Z, Qt.ControlModifier)
        assert not main.property("text")
        enter(beta)
        main.setProperty("cursorPosition", 8)

        # The file behind a highlighted result may disappear before Enter.
        key(Qt.Key_K, Qt.ControlModifier)
        enter("@сводка")
        original = chats / "report.jsonl"
        missing = original.with_suffix(".missing")
        original.rename(missing)
        key(Qt.Key_Return)
        assert item("commandPalette").property("failure")
        assert bridge.activeSessionId == "plans" and main.property("text") == beta
        key(Qt.Key_Escape)
        missing.rename(original)
        open_chat("report")
        assert main.property("text") == alpha and main.property("selectedText") == "00001"
        assert floating.property("text") == extra
        open_chat("plans")
        assert main.property("text") == beta and main.property("cursorPosition") == 8

        # A draft in the unnamed slot is recoverable via New chat, even if a
        # first send failed. It cannot displace either named draft.
        key(Qt.Key_N, Qt.ControlModifier)
        assert not bridge.activeSessionId and not main.property("text")
        unsent = "Черновик без истории"
        enter(unsent)
        with patch.object(type(bridge), "_engine", side_effect=RuntimeError("test rejection")):
            key(Qt.Key_Return)
        assert not bridge.activeSessionId and main.property("text") == unsent
        open_chat("plans")
        assert main.property("text") == beta
        click(item("newChatButton"))
        assert main.property("text") == unsent and not floating.property("text")
        assert not bridge.activeSessionId and not bridge.events

        # A successful first send allocates a real ID. Only the submitting
        # field clears; its sibling stays with that newly named conversation.
        key(Qt.Key_C, Qt.ControlModifier | Qt.ShiftModifier)
        enter("Одно отправленное сообщение")
        key(Qt.Key_Return)
        for _ in range(100):
            if not bridge.running:
                break
            QTest.qWait(20)
        allocated = bridge.activeSessionId
        assert allocated and not bridge.running
        assert not floating.property("text") and main.property("text") == unsent
        key(Qt.Key_C, Qt.ControlModifier | Qt.ShiftModifier)
        key(Qt.Key_N, Qt.ControlModifier)
        assert not bridge.activeSessionId and not main.property("text") and not floating.property("text")
        open_chat(allocated)
        assert main.property("text") == unsent and not floating.property("text")

        # A new project or provider is not another conversation. Never carry
        # active or parked text, even when both projects contain the same ID.
        key(Qt.Key_N, Qt.ControlModifier)
        assert window.property("hasParkedDrafts")
        local = "http://127.0.0.1:8000/v1"
        assert not bridge.applyProvider("custom", local, "atlas")
        assert not window.property("hasParkedDrafts")
        open_chat("report")
        assert not main.property("text") and not floating.property("text")
        enter(alpha)
        assert not bridge.applyProvider("custom", local, "atlas-next")
        assert main.property("text") == alpha
        open_chat("plans")
        assert not bridge.applyProvider("custom", local.replace("8000", "8001"), "atlas-next")
        assert not window.property("hasParkedDrafts")
        open_chat("report")
        assert not main.property("text")
        enter(alpha)
        open_chat("plans")
        enter(beta)
        other = repo.parent / "Other"
        folder = other / ".gigaforge" / "chat"
        folder.mkdir(parents=True)
        (folder / "report.jsonl").write_bytes(original.read_bytes())
        bridge.selectProjectFolder(other.as_uri(), "")
        app.processEvents()
        assert bridge.projectPath == str(other) and not window.property("hasParkedDrafts")
        assert not main.property("text") and not main.property("canUndo")
        open_chat("report")
        assert not main.property("text") and not floating.property("text")

        # Network guard and the real offline transcript are both checked.
        persisted = "".join(f.read_text(encoding="utf-8") for f in chats.glob("*.jsonl"))
        assert "Одно отправленное сообщение" in persisted
        settings = {key: bridge._settings.value(key) for key in bridge._settings.allKeys()}
        for draft in (alpha, beta, extra, unsent):
            assert draft not in persisted and draft not in str(settings)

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
    sys.argv = ["gigaforge.desktop", "--offline", "--repo", str(repo), "--view", "chat"]
    try:
        runpy.run_module("gigaforge.desktop", run_name="__main__")
    except SystemExit as exc:
        assert exc.code == 0, exc.code
    assert completed, "\n".join(failures) or "The desktop closed before the check ran"


if __name__ == "__main__":
    _launch()
