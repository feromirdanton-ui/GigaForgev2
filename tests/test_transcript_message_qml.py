"""Exercise the shared message renderer, selection and copy in the real Qt window."""

from __future__ import annotations

import json
import os
import runpy
import subprocess
import sys
import traceback
from pathlib import Path
from time import monotonic


def test_desktop_transcript_message(tmp_path):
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
    from PySide6.QtCore import QObject, QPoint, QPointF, Qt, QTimer
    from PySide6.QtGui import QGuiApplication, QInputMethodEvent, QWheelEvent
    from PySide6.QtQml import qmlEngine
    from PySide6.QtQuick import QQuickWindow
    from PySide6.QtTest import QTest

    repo = Path(os.environ["GIGAFORGE_TEST_REPO"])
    chats = repo / ".gigaforge" / "chat"
    chats.mkdir(parents=True)
    prompt = "Сверка счетов"
    code = "id,eur\r\n00001,14\r\n03301,26"
    prose = "🧾 <b>Счета</b> и A\u00a0B"
    answer = f"{prose}\r\n\r\n```csv\r\n{code}\r\n```\r\n\r\nИтого: 40,00 EUR."
    events = [
        {
            "kind": "command",
            "text": prompt + "\n\nProject workspace: the selected project root.\nprivate",
            "data": {"role": "user", "attachments": [{"name": "выписка.pdf"}]},
        },
        {
            "kind": "say",
            "text": answer,
            "data": {"hidden": "private", "sources": [{"title": "<b>Сверка</b>", "domain": "example.invalid"}]},
        },
    ]
    (chats / "report.jsonl").write_text(
        "\n".join(json.dumps(row) for row in events) + "\n", encoding="utf-8"
    )
    history = [
        {"kind": "command", "text": "Длинная история", "data": {"role": "user"}},
        *({"kind": "say", "text": f"Страница {index}\n" * 7} for index in range(10)),
    ]
    (chats / "long.jsonl").write_text("\n".join(map(json.dumps, history)) + "\n", encoding="utf-8")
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

        def visible(parent, name):
            stack = [parent]
            matches = []
            while stack:
                node = stack.pop()
                if not node.isVisible():
                    continue
                if node.objectName() == name:
                    matches.append(node)
                stack.extend(reversed(node.childItems()))
            return matches

        def wait(predicate):
            deadline = monotonic() + 8
            while not predicate():
                assert monotonic() < deadline, "Transcript layout did not settle"
                QTest.qWait(20)

        key(Qt.Key_H, Qt.ControlModifier)
        enter("сверка")
        key(Qt.Key_Return)
        view = item("chatTranscript")
        wait(lambda: visible(view, "transcriptCode"))
        enter("Не отправлять")
        clipboard = app.clipboard()
        buttons = visible(view, "copyTranscriptMessage")
        user = next(b for b in buttons if b.property("payload") == prompt)
        assistant = next(b for b in buttons if b.property("payload") == answer)
        assert any("<b>Счета</b>" in p.property("text") for p in visible(view, "transcriptText"))
        assert not visible(view, "taskResultCard")
        user.forceActiveFocus(Qt.TabFocusReason)
        key(Qt.Key_Space)
        assert clipboard.text() == prompt
        assistant.forceActiveFocus(Qt.TabFocusReason)
        key(Qt.Key_Return)
        assert clipboard.text() == answer and not clipboard.mimeData().hasHtml()
        key(Qt.Key_Tab)
        code_button, = visible(view, "copyTranscriptCode")
        assert code_button.hasActiveFocus()
        key(Qt.Key_Space)
        assert clipboard.text() == code
        assert item("taskComposer").property("text") == "Не отправлять"

        # Displaying a snippet never changes the document searched by Ctrl+F.
        # The emoji and Windows newlines precede the target in UTF-16.
        key(Qt.Key_F, Qt.ControlModifier)
        enter("03301")
        wait(lambda: visible(view, "transcriptMatchText"))
        match, = visible(view, "transcriptMatchText")
        wait(lambda: match.property("selectedText") == "03301")
        assert not visible(view, "transcriptCode")
        key(Qt.Key_Escape)
        wait(lambda: visible(view, "transcriptCode"))
        snippet, = visible(view, "transcriptCode")
        snippet.forceActiveFocus(Qt.MouseFocusReason)
        snippet.select(7, 12)
        key(Qt.Key_C, Qt.ControlModifier)
        assert clipboard.text() == "00001"

        floating = item("floatingChatTranscript")
        assert floating.property("count") == 0  # no second delegate tree before first use
        key(Qt.Key_C, Qt.ControlModifier | Qt.ShiftModifier)
        wait(lambda: visible(floating, "transcriptCode"))
        copy, = visible(floating, "copyTranscriptCode")
        point = copy.mapToScene(QPointF(copy.width() / 2, copy.height() / 2)).toPoint()
        QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, point)
        app.processEvents()
        assert clipboard.text() == code
        assert item("taskComposer").property("text") == "Не отправлять"

        key(Qt.Key_C, Qt.ControlModifier | Qt.ShiftModifier)
        key(Qt.Key_H, Qt.ControlModifier)
        enter("длинная")
        key(Qt.Key_Return)
        wait(lambda: view.property("count") == 11 and view.property("atYEnd"))

        def read_earlier(target):
            pos = target.mapToScene(QPointF(55, target.height() / 2))
            event = QWheelEvent(
                pos, pos, QPoint(), QPoint(0, 360), Qt.NoButton,
                Qt.NoModifier, Qt.NoScrollPhase, False,
            )
            app.sendEvent(window, event)
            wait(lambda: not target.property("moving") and not target.property("atYEnd"))
            assert not target.property("followTail")

        read_earlier(view)
        window.resize(1070, 760)
        QTest.qWait(120)
        assert not view.property("atYEnd")
        key(Qt.Key_C, Qt.ControlModifier | Qt.ShiftModifier)
        wait(lambda: floating.property("count") == 11 and floating.property("atYEnd"))
        read_earlier(floating)
        item("floatingChatWindow").setWidth(365)
        QTest.qWait(120)
        assert not floating.property("atYEnd")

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


def test_fenced_previews_bound_work_and_reject_malformed_input(monkeypatch):
    import pytest

    pytest.importorskip("PySide6.QtQuick")
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlComponent, QQmlEngine

    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    app = QGuiApplication.instance() or QGuiApplication([])
    engine = QQmlEngine()
    component = QQmlComponent(engine)
    script = Path(__file__).resolve().parents[1] / "gigaforge/desktop/qml/TranscriptBlocks.js"
    component.setData(
        (f'import QtQml\nimport "{script.as_uri()}" as Blocks\n'
         'QtObject { function parts(text) { return Blocks.split(text) } }').encode(),
        QUrl(),
    )
    obj = component.create()
    assert app and obj is not None, component.errorString()
    block = "```cpp\n  int x = 1;\n```\n"
    for raw in (
        "Unclosed\n```python\nx", "```<b>\nx\n```", "```\n\n```",
        "````\nx\n````", block * 9, block + "x" * 65536, block + "```\nx",
    ):
        assert obj.parts(raw).toVariant() == []
    segments = obj.parts(block + "```\n<img>\n```").toVariant()
    assert [part["text"] for part in segments] == ["  int x = 1;", "<img>"]
    assert len(obj.parts(block * 8).toVariant()) == 8


if __name__ == "__main__":
    _launch()
