"""Qt model picker feedback using synthetic state only, without an API client."""

from pathlib import Path

import pytest

QML = Path(__file__).resolve().parents[1] / "gigaforge" / "desktop" / "qml"


@pytest.fixture
def catalog(monkeypatch):
    pytest.importorskip("PySide6.QtQuick")
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlComponent
    from PySide6.QtQuick import QQuickView

    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("QT_QUICK_CONTROLS_STYLE", "Basic")
    monkeypatch.setenv("QT_QUICK_BACKEND", "software")
    app = QGuiApplication.instance() or QGuiApplication([])
    view = QQuickView()
    view.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView)
    view.resize(245, 240)
    theme = QQmlComponent(view.engine(), QUrl.fromLocalFile(str(QML / "ThemeTokens.qml")))
    tokens = theme.create()
    view.setInitialProperties(
        {
            "tokens": tokens,
            "source": "cache",
            "connected": True,
            "problem": "",
            "refreshing": False,
            "saving": False,
            "offline": False,
            "language": "en",
            "textScale": 1.3,
        }
    )
    view.setSource(QUrl.fromLocalFile(str(QML / "ModelCatalogFeedback.qml")))
    panel = view.rootObject()
    assert panel is not None, "\n".join(error.toString() for error in view.errors())
    view.show()
    view.requestActivate()
    panel.forceActiveFocus()
    app.processEvents()
    yield view, panel
    view.close()
    view.setSource(QUrl())
    app.processEvents()


def test_source_and_refresh_state_do_not_claim_access(catalog):
    from PySide6.QtCore import QObject

    _, panel = catalog
    settings = panel.findChild(QObject, "modelConnectionSettings")
    assert panel.property("heading") == "Cached catalog"
    assert panel.property("canRefresh") and not settings.isVisible()
    panel.setProperty("source", "configured")
    assert "unverified" in panel.property("detail")
    panel.setProperty("source", "live")
    assert "configured models" in panel.property("detail")
    panel.setProperty("problem", "Provider API returned an empty model catalog")
    assert panel.property("heading") == "Empty API catalog"
    panel.setProperty("refreshing", True)
    assert panel.property("issue") == "refreshing" and not panel.property("canRefresh")
    panel.setProperty("saving", True)
    assert panel.property("issue") == "saving" and not panel.property("canRefresh")
    panel.setProperty("saving", False)
    panel.setProperty("refreshing", False)
    panel.setProperty("connected", False)
    assert settings.isVisible() and not panel.property("canRefresh")
    panel.setProperty("offline", True)
    assert panel.property("heading") == "Offline preview"
    assert not panel.property("canRefresh") and not settings.isVisible()


def test_feedback_does_not_render_or_announce_raw_provider_errors(catalog):
    from PySide6.QtCore import QObject
    from PySide6.QtGui import QAccessible

    _, panel = catalog
    accessible = QAccessible.queryAccessibleInterface(panel)
    assert accessible is not None
    private = "<b>synthetic-private-data</b>"
    for prefix, issue in (
        ("AuthError:", "access"),
        ("ConnectError: [SSL: CERTIFICATE_VERIFY_FAILED]", "tls"),
        ("RateLimitError:", "limit"),
        ("RequestTimeout:", "network"),
        ("Не удалось восстановить модель ", "selection"),
        ("Не удалось применить роли моделей:", "roles"),
        ("UnknownError:", "failure"),
    ):
        panel.setProperty("problem", prefix + private)
        assert panel.property("issue") == issue
        assert "cache" in panel.property("heading")
        assert private not in panel.property("text")
        if issue == "tls":
            assert "GIGAFORGE_CA_CERT" in panel.property("text")
        assert accessible.text(QAccessible.Text.Name) == panel.property("text")
        for label in ("modelCatalogHeading", "modelCatalogDetail"):
            assert private not in panel.findChild(QObject, label).property("text")


def test_compact_keyboard_recovery_is_explicit(catalog):
    from PySide6.QtCore import QObject, QPointF, Qt
    from PySide6.QtTest import QTest

    view, panel = catalog
    requests = []
    panel.settingsRequested.connect(lambda: requests.append(True))
    panel.setProperty("language", "ru")
    panel.setProperty("problem", "AuthError: synthetic")
    settings = panel.findChild(QObject, "modelConnectionSettings")
    assert "доступ" in panel.property("detail")
    QTest.qWait(30)  # let the wrapped text and button settle in a narrow layout
    bottom = settings.mapToScene(QPointF(settings.width(), settings.height()))
    assert 0 < bottom.x() <= view.width()
    assert 0 < bottom.y() <= panel.property("implicitHeight") <= view.height()
    assert panel.hasActiveFocus() and not requests
    QTest.keyClick(view, Qt.Key_Tab)
    assert settings.hasActiveFocus() and not requests
    QTest.keyClick(view, Qt.Key_Space)
    assert requests == [True]
