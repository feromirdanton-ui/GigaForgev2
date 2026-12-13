"""Exercise the quick-jump palette and page navigation in the real offline shell."""

from __future__ import annotations

import json
import os
import runpy
import subprocess
import sys
import traceback
from pathlib import Path


def test_desktop_quick_jump(tmp_path):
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
    from PySide6.QtCore import QObject, QPointF, Qt, QTimer
    from PySide6.QtGui import QGuiApplication, QInputMethodEvent
    from PySide6.QtQml import qmlEngine
    from PySide6.QtQuick import QQuickWindow
    from PySide6.QtTest import QTest

    repo = Path(os.environ["GIGAFORGE_TEST_REPO"])
    chats = repo / ".gigaforge" / "chat"
    chats.mkdir(parents=True)
    for name, title in (("plans", "Планы"), ("report", "Отчёт за год")):
        row = {"kind": "command", "text": title, "data": {"role": "user"}}
        (chats / f"{name}.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")
    for year in ("2025", "2026"):
        (repo / year).mkdir()
        (repo / year / "Счёт 00001.txt").write_text(f"Contents {year}", encoding="utf-8")
    for n in range(63):
        (repo / f"bulk-{n:03}.txt").write_text("Fixture", encoding="utf-8")
    (repo / "binary.dat").write_bytes(b"\0not text")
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
            # Flush pending layout after a filter change before mapping the
            # target; the popup collapses when a query has no matches.
            window.grabWindow()
            assert control.isVisible() and control.isEnabled()
            middle = QPointF(control.width() / 2, control.height() / 2)
            point = control.mapToScene(middle).toPoint()
            assert 0 < point.x() < window.width() and 0 < point.y() < window.height()
            QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, point)
            app.processEvents()

        def search(text):
            key(Qt.Key_K, Qt.ControlModifier)
            assert item("commandSearch").hasActiveFocus()
            enter(text)

        def open_result():
            key(Qt.Key_Return)
            assert not item("commandPalette").property("visible")

        def blocked():
            assert item("commandResults").property("count") == 1
            key(Qt.Key_Return)
            assert item("commandSearch").hasActiveFocus()
            key(Qt.Key_Escape)

        # Ctrl+Tab changes only the filter, not focus or the original spelling.
        # This also exercises the file prefix produced by a Windows backslash.
        search(r"\ОтЧёт")
        query = item("commandSearch")
        palette = item("commandPalette")
        assert item("navigationRetry").isVisible()
        key(Qt.Key_Tab, Qt.ControlModifier)
        assert query.hasActiveFocus() and query.property("text") == "@ОтЧёт"
        assert palette.property("selectedId") == "chat:report"
        key(Qt.Key_Tab, Qt.ControlModifier | Qt.ShiftModifier)
        assert query.hasActiveFocus() and query.property("text") == "/ОтЧёт"
        click(item("navigationRetry"))
        assert query.hasActiveFocus() and query.property("text") == "ОтЧёт"
        assert palette.property("selectedId") == "chat:report" and not bridge.activeSessionId
        key(Qt.Key_Escape)

        # The result count distinguishes the displayed slice from total matches.
        # Page navigation must reveal the selection without wrapping at the ends.
        search("/bulk")
        results = item("commandResults")
        assert results.property("count") == 60 and "63" in item("navigationCount").property("text")
        window.grabWindow()
        key(Qt.Key_PageDown)
        assert 1 < palette.property("selectedIndex") < 59
        key(Qt.Key_PageDown)
        assert results.property("contentY") > results.property("originY")
        for _ in range(12):
            key(Qt.Key_PageDown)
        assert palette.property("selectedIndex") == 59 and not bridge.openPath
        for _ in range(12):
            key(Qt.Key_PageUp)
        assert palette.property("selectedIndex") == 0 and query.hasActiveFocus()
        key(Qt.Key_Escape)

        click(item("commandSearchButton"))
        assert item("commandSearch").hasActiveFocus()
        enter("no-such-item")
        assert item("commandResults").property("count") == 0
        assert item("navigationEmptyState").isVisible()
        key(Qt.Key_Return)
        assert item("commandSearch").hasActiveFocus()
        click(item("navigationRetry"))
        assert query.hasActiveFocus() and query.property("text") == ""
        assert item("commandResults").property("count") > 0
        enter("обзор")
        key(Qt.Key_A, Qt.ControlModifier)
        enter("счет")
        # Repeater delegates live in their visual parent, not the QObject tree.
        scope = next(
            c for c in item("navigationCount").parentItem().childItems()
            if c.objectName() == "navigationScope_file"
        )
        click(scope)
        assert item("commandSearch").property("text") == "/счет"
        assert item("commandResults").property("count") == 2
        # If the highlighted file disappears, do not jump to its namesake.
        old = repo / "2025" / "Счёт 00001.txt"
        other = old.with_name("temporary.txt")
        old.rename(other)
        bridge.refreshFiles()
        key(Qt.Key_Return)
        assert item("commandSearch").hasActiveFocus() and not bridge.openPath
        other.rename(old)
        bridge.refreshFiles()
        app.processEvents()
        key(Qt.Key_Down)
        key(Qt.Key_8, Qt.ControlModifier)  # No shortcuts through a modal.
        assert window.property("activePage") == "forge"
        open_result()
        editor = item("projectEditor")
        assert editor.hasActiveFocus() and editor.property("text") == "Contents 2026"
        assert bridge.openPath == "2026/Счёт 00001.txt"

        search("/binary")
        key(Qt.Key_Return)
        assert item("commandPalette").property("failure") and item("commandSearch").hasActiveFocus()
        key(Qt.Key_Escape)
        assert editor.hasActiveFocus()
        enter("unsaved")
        edits = editor.property("text")
        assert "unsaved" in edits
        search("/2025 счет")
        blocked()
        assert editor.hasActiveFocus() and editor.property("text") == edits
        key(Qt.Key_Left, Qt.AltModifier)
        assert window.property("activePage") == "forge"
        key(Qt.Key_Right, Qt.AltModifier)
        assert window.property("activePage") == "files"
        search("/2026 счет")
        open_result()
        assert editor.hasActiveFocus() and editor.property("text") == edits

        search("@отчет")
        open_result()
        composer = item("taskComposer")
        assert bridge.activeSessionId == "report" and composer.hasActiveFocus()
        enter("Черновик")
        attachment = repo / "2026" / "Счёт 00001.txt"
        bridge.attachFile(str(attachment))
        search("@планы")
        blocked()
        # Even the open chat reloads its transcript; no rows can be chosen.
        search("@отчет")
        assert not palette.property("selectedId") and "вложения" in query.property("summary")
        blocked()
        assert bridge.activeSessionId == "report" and composer.hasActiveFocus()
        bridge.removeAttachment(str(attachment))
        search("@планы")
        open_result()
        assert bridge.activeSessionId == "plans" and not composer.property("text")
        search("@отчет")
        open_result()
        assert bridge.activeSessionId == "report" and composer.property("text") == "Черновик"

        search("> settings")  # English term in the Russian UI.
        open_result()
        assert window.property("activePage") == "settings"
        search(">chatGraph")
        assert "Чат" in query.property("summary") and "вложения" not in query.property("summary")
        blocked()
        window.resize(1540, 980)
        bridge.setLanguage("en")
        app.processEvents()
        click(item("commandSearchButton"))
        enter("#planner")
        open_result()
        roles = item("geniusAgentSearch")
        assert roles.hasActiveFocus() and roles.property("text") == "planner"
        assert not bridge.running and bridge.mode == "chat"
        key(Qt.Key_Left, Qt.AltModifier)
        assert window.property("activePage") == "settings" and window.property("canGoForward")
        search("> обзор")  # Russian term in the English UI.
        open_result()
        assert window.property("activePage") == "overview" and not window.property("canGoForward")
        key(Qt.Key_2, Qt.ControlModifier)
        assert composer.hasActiveFocus() and composer.property("text") == "Черновик"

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
