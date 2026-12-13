"""Qt controls for finding visible conversation text, with synthetic local events."""

from pathlib import Path

import pytest

QML = Path(__file__).resolve().parents[1] / "gigaforge" / "desktop" / "qml"


@pytest.fixture
def finder(monkeypatch):
    pytest.importorskip("PySide6.QtQuick")
    from PySide6.QtCore import QObject, QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlComponent
    from PySide6.QtQuick import QQuickView

    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("QT_QUICK_CONTROLS_STYLE", "Basic")
    monkeypatch.setenv("QT_QUICK_BACKEND", "software")
    app = QGuiApplication.instance() or QGuiApplication([])
    view = QQuickView()
    view.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView)
    view.resize(290, 84)
    theme = QQmlComponent(view.engine(), QUrl.fromLocalFile(str(QML / "ThemeTokens.qml")))
    tokens = theme.create()
    rows = [
        {"kind": "thought", "text": "Отчёт"},
        {"kind": "command", "text": "Отчёт"},
        {"kind": "command", "text": "📝\r\nОтчёт 00001, отчёт 03301", "data": {"role": "user"}},
        {"kind": "toolGroup", "text": "Отчёт"},
        {"kind": "say", "text": r"ОТЧЕТ: <b> [.*] \1", "data": {"hidden": "metadata"}},
        {"kind": "snapshot", "text": "Отчёт"},
    ]
    view.setInitialProperties({"tokens": tokens, "events": rows})
    view.setSource(QUrl.fromLocalFile(str(QML / "TranscriptFind.qml")))
    bar = view.rootObject()
    assert bar is not None, "\n".join(error.toString() for error in view.errors())
    bar.dismiss.connect(bar.reset)
    view.show()
    view.requestActivate()
    bar.open()
    app.processEvents()
    yield app, view, bar, bar.findChild(QObject, "transcriptFindInput")
    view.close()
    view.setSource(QUrl())
    app.processEvents()


def test_literal_search_uses_message_boundaries_and_original_offsets(finder):
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QInputMethodEvent
    from PySide6.QtTest import QTest

    app, view, bar, field = finder
    assert field.hasActiveFocus()
    event = QInputMethodEvent()
    event.setCommitString(" отчет ")
    app.sendEvent(field, event)
    app.processEvents()
    assert bar.property("status") == "Сообщение 1 из 2"
    # Qt uses UTF-16 indices. An emoji spans two units and CRLF becomes one.
    assert bar.property("hit").toVariant() == {"row": 2, "start": 3, "end": 8}
    QTest.keyClick(view, Qt.Key_Return, Qt.ShiftModifier)
    assert bar.property("hit").toVariant()["row"] == 4
    QTest.keyClick(view, Qt.Key_Enter)
    assert bar.property("hit").toVariant()["row"] == 2

    bar.open()
    assert field.property("selectedText") == " отчет "
    for literal in ("<b>", "[.*]", r"\1"):
        field.setProperty("text", literal)
        assert bar.property("status") == "Сообщение 1 из 1"
        assert bar.property("hit").toVariant()["row"] == 4
    field.setProperty("text", "metadata")
    assert bar.property("status") == "Совпадений нет"
    QTest.keyClick(view, Qt.Key_Escape)
    assert not bar.property("opened") and not field.property("text")


def test_compact_toolbar_navigation_and_result_invalidation(finder):
    from PySide6.QtCore import QObject, QPointF, Qt
    from PySide6.QtTest import QTest

    app, view, bar, field = finder
    bar.setProperty("language", "en")
    bar.setProperty("textScale", 1.3)
    field.setProperty("text", "отчёт")
    app.processEvents()
    assert field.width() > 100
    buttons = [
        bar.findChild(QObject, "transcriptFind" + suffix)
        for suffix in ("Previous", "Next", "Close")
    ]
    for button in buttons:
        origin = button.mapToScene(QPointF())
        assert 0 <= origin.x() <= view.width() - button.width()
        assert 0 <= origin.y() <= view.height() - button.height()
    point = buttons[1].mapToScene(QPointF(15, 15)).toPoint()
    QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, point)
    assert bar.property("status") == "Message 2 of 2"
    bar.setProperty("events", [{"kind": "say", "text": "Отчёт за год"}])
    assert bar.property("status") == "Message 1 of 1"
    bar.setProperty("events", [])
    assert bar.property("status") == "No matches"
    assert not buttons[0].isEnabled() and not buttons[1].isEnabled()
    bar.open()
    QTest.keyClick(view, Qt.Key_Tab)
    assert buttons[2].hasActiveFocus()
    QTest.keyClick(view, Qt.Key_Escape)
    assert not bar.property("opened")
