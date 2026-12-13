"""Compile the real desktop shell and test local chat history without a provider."""

from pathlib import Path

import pytest

QML = Path(__file__).resolve().parents[1] / "gigaforge" / "desktop" / "qml"


@pytest.fixture(scope="module")
def app():
    pytest.importorskip("PySide6.QtQuick")
    from PySide6.QtGui import QGuiApplication

    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("QT_QPA_PLATFORM", "offscreen")
        patch.setenv("QT_QUICK_CONTROLS_STYLE", "Basic")
        patch.setenv("QT_QUICK_BACKEND", "software")
        yield QGuiApplication.instance() or QGuiApplication([])


def test_desktop_shell_compiles(app):
    """The launcher imports all docks, even if the user only opens Overview."""
    from PySide6.QtCore import QUrl
    from PySide6.QtQml import QQmlComponent, QQmlEngine

    engine = QQmlEngine()
    component = QQmlComponent(engine, QUrl.fromLocalFile(str(QML / "Main.qml")))
    assert component.isReady(), "\n".join(error.toString() for error in component.errors())


@pytest.fixture
def history(app):
    """Use the production component and substitute just its local data boundary."""
    from PySide6.QtCore import QUrl
    from PySide6.QtQml import QQmlComponent
    from PySide6.QtQuick import QQuickView

    view = QQuickView()
    mock = QQmlComponent(view.engine())
    mock.setData(
        b"""
        import QtQml
        QtObject {
            property string appearanceTheme: "pearl"
            property bool isLightTheme: true
            property string density: "airy"
            property string iconFontFamily: "Segoe UI"
            property bool motionEnabled: false
            property bool terminalBusy: false
            property bool running: false
            property var attachments: []
            property bool synapseDraftPending: false
            property bool floatingDraftPending: false
            property string projectName: "Atlas"
            property string projectPath: "test"
            property var recentProjects: []
            property var chatSessions: []
            property string activeSessionId: ""
            property bool rejectOpen: false
            property int requests: 0
            property string renamed: ""
            function openChatSession(id) {
                ++requests
                if (!rejectOpen) activeSessionId = id
            }
            function renameChatSession(id, title) {
                renamed = id + ":" + title
                chatSessions = chatSessions.map(r => r.id === id ? Object.assign({}, r, {title: title}) : r)
            }
        }
    """,
        QUrl(),
    )
    bridge = mock.create()
    assert bridge is not None, "\n".join(error.toString() for error in mock.errors())
    titles = ["Отчёт за неделю", "Сводка и отчёт по расходам", "Смета 00001"]
    rows = [
        {"id": str(i), "title": title, "dateGroup": "today", "count": 2, "active": False}
        for i, title in enumerate(titles)
    ]
    bridge.setProperty("chatSessions", rows)
    view.rootContext().setContextProperty("bridge", bridge)
    view.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView)
    view.resize(180, 660)
    view.setSource(QUrl.fromLocalFile(str(QML / "ChatHistoryPanel.qml")))
    panel = view.rootObject()
    assert panel is not None, "\n".join(error.toString() for error in view.errors())
    view.show()
    view.requestActivate()
    app.processEvents()
    panel.focusSearch()
    app.processEvents()
    yield view, panel, bridge, rows
    view.close()
    view.setSource(QUrl())
    app.processEvents()


def _type(app, window, text):
    from PySide6.QtGui import QInputMethodEvent

    event = QInputMethodEvent()
    event.setCommitString(text)
    app.sendEvent(window.activeFocusItem(), event)
    app.processEvents()


def test_narrow_navigation_hit_targets_and_actions(app, history):
    from PySide6.QtCore import QObject, QPointF, Qt
    from PySide6.QtTest import QTest

    view, panel, _, _ = history
    requested = []
    panel.navigateRequested.connect(requested.append)
    panel.newChatRequested.connect(lambda: requested.append("new"))
    # Delegates are visual children of the rail groups, not QObject children.
    destinations = [panel.findChild(QObject, "newChatButton")]
    for name in ("sidebarPrimaryNavigation", "sidebarProjectNavigation"):
        row = panel.findChild(QObject, name)
        destinations.extend(child for child in row.childItems()
                            if child.objectName().startswith("sidebarDestination_"))
    for item in destinations:
        start = item.mapToScene(QPointF())
        assert 0 <= start.x() and start.x() + item.width() <= view.width()
        assert item.height() >= 32 and item.width() >= 100
        point = item.mapToScene(QPointF(item.width() / 2, item.height() / 2)).toPoint()
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, point)
        app.processEvents()
    assert requested == ["new", "forge", "explore", "orchestrate", "files", "agents"]


def test_keyboard_search_uses_project_titles_and_stable_ids(app, history):
    from PySide6.QtCore import QObject, QPointF, Qt
    from PySide6.QtTest import QTest

    view, panel, bridge, rows = history
    field = panel.findChild(QObject, "chatHistorySearch")
    counter = panel.findChild(QObject, "historyResultCount")
    results = panel.findChild(QObject, "chatHistoryList")
    opened = []
    panel.chatOpened.connect(lambda: opened.append(bridge.property("activeSessionId")))
    assert field.hasActiveFocus()
    _type(app, view, "ОТЧЕТ ")
    assert field.property("text").endswith(" ") and counter.property("text") == "2 / 3"
    _type(app, view, "  НЕДЕЛЮ")
    assert results.property("count") == 1
    _type(app, view, " xyz")
    assert results.property("count") == 0
    QTest.keyClick(view, Qt.Key_Return)
    assert not opened and not bridge.property("requests")

    clear = panel.findChild(QObject, "clearChatHistorySearch")
    point = clear.mapToScene(QPointF(12, 12)).toPoint()
    assert 0 < point.x() < view.width()
    QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, point)
    app.processEvents()
    assert field.hasActiveFocus() and results.property("count") == 3
    _type(app, view, "отчет")
    QTest.keyClick(view, Qt.Key_Down)
    bridge.setProperty("chatSessions", list(reversed(rows)))
    app.processEvents()
    QTest.keyClick(view, Qt.Key_Return)
    assert opened == ["1"]
    bridge.setProperty("chatSessions", rows[:1])
    app.processEvents()
    QTest.keyClick(view, Qt.Key_Return)
    assert bridge.property("requests") == 1  # Do not silently fall back to another row.


def test_enter_and_rename_respect_drafts_busy_state_and_open_failures(app, history):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    view, panel, bridge, _ = history
    opened = []
    panel.chatOpened.connect(lambda: opened.append(True))
    _type(app, view, "00001")
    for guard in ("running", "synapseDraftPending", "floatingDraftPending", "attachments"):
        bridge.setProperty(guard, ["example"] if guard == "attachments" else True)
        QTest.keyClick(view, Qt.Key_Return)
        QTest.keyClick(view, Qt.Key_F2)
        assert not bridge.property("requests") and not panel.property("renameSessionId")
        bridge.setProperty(guard, [] if guard == "attachments" else False)
    bridge.setProperty("rejectOpen", True)
    QTest.keyClick(view, Qt.Key_Return)
    assert bridge.property("requests") == 1 and not opened

    QTest.keyClick(view, Qt.Key_F2)
    assert view.activeFocusItem().objectName() == "renameChatTitleField"
    _type(app, view, "Отмена")
    QTest.keyClick(view, Qt.Key_Escape)
    app.processEvents()
    assert not bridge.property("renamed")
    QTest.keyClick(view, Qt.Key_F2)
    _type(app, view, "Смета 03301")
    QTest.keyClick(view, Qt.Key_Return)
    app.processEvents()
    assert bridge.property("renamed") == "2:Смета 03301"
    assert view.activeFocusItem().objectName() == "chatHistorySearch"
    assert bridge.property("requests") == 1
    QTest.keyClick(view, Qt.Key_Escape)
    assert panel.property("chatFilter") == ""


def test_real_history_switch_keeps_attachments_with_original_conversation(app, tmp_path, monkeypatch):
    import json
    from pathlib import Path

    from gigaforge.desktop.context import AppContext
    from gigaforge.desktop.qt_app import _make_bridge_types, _qt_bindings

    repo = tmp_path / "here"
    directory = repo / ".gigaforge" / "chat"
    directory.mkdir(parents=True)
    other_project = tmp_path / "other"
    other_project.mkdir()
    attachment = repo / "local-note.txt"
    attachment.write_text("synthetic 00001", encoding="utf-8")
    (directory / "first.jsonl").write_text('{"kind":"say","text":"first"}\n', encoding="utf-8")
    with (directory / "second.jsonl").open("w", encoding="utf-8") as out:
        for i in range(310):
            out.write(json.dumps({"kind":"say","text":f"Счёт № {i:05}"}) + "\n")
        out.write('{"kind":"say","data":false}\n[]\n{')
    monkeypatch.setenv("GIGAFORGE_RUNTIME_PROFILE", "native")
    ctx = AppContext.create(repo_root=str(repo), probe_models=False)
    bridge = _make_bridge_types(_qt_bindings())(ctx, offline=True)
    try:
        bridge.openChatSession("first")
        assert bridge.activeSessionId == "first"
        tracker = object()
        bridge._attachment_tracker = tracker
        bridge.attachFile(str(attachment))
        assert bridge.attachments
        bridge.newChat()
        bridge.openChatSession("second")
        bridge.selectProjectFolder(str(other_project), "")
        assert Path(bridge.projectPath) == repo
        assert bridge.activeSessionId == "first" and bridge.attachments
        assert bridge._attachment_tracker is tracker
        bridge.removeAttachment(str(attachment))
        assert not bridge.attachments

        bridge.openChatSession("missing")
        assert bridge.activeSessionId == "first" and bridge._attachment_tracker is tracker
        bridge.openChatSession("second")
        assert bridge.activeSessionId == "second" and bridge._attachment_tracker is None
        assert len(bridge.events) == 250
        assert [bridge.events[0]["text"], bridge.events[-1]["text"]] == [
            "Счёт № 00060", "Счёт № 00309",
        ]
    finally:
        bridge.shutdown()
        ctx.close()
        bridge.deleteLater()
        app.processEvents()


def test_rejected_new_chat_send_keeps_original_unnamed_slot(app, tmp_path, monkeypatch):
    from gigaforge.desktop.context import AppContext
    from gigaforge.desktop.qt_app import _make_bridge_types, _qt_bindings

    monkeypatch.setenv("GIGAFORGE_RUNTIME_PROFILE", "native")
    ctx = AppContext.create(repo_root=str(tmp_path), probe_models=False)
    bridge = _make_bridge_types(_qt_bindings())(ctx, offline=True)

    def rejected(mode):
        assert mode == "chat"
        bridge._session_id = "allocated-but-not-saved"
        bridge._engines[mode] = object()
        bridge._events = [{"kind": "say", "text": "not committed"}]
        raise RuntimeError("synthetic setup error")

    monkeypatch.setattr(bridge, "_engine", rejected)
    try:
        assert bridge.submitPrompt("unsent 00001") is False
        assert bridge.activeSessionId == "" and not bridge.running
        assert not bridge.events and not bridge.chatSessions and not bridge._engines
    finally:
        bridge.shutdown()
        ctx.close()
        bridge.deleteLater()
        app.processEvents()
