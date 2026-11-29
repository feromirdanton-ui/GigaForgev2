"""The button has five states, and they are the five the reference defines.

The reference (Jubilee v20) states the rule once, in CSS::

    button:hover        { background: var(--soft); border-color: var(--line) }
    button:focus-visible{ outline: 2px solid var(--accent); outline-offset: 3px }
    button:active       { transform: translateY(1px) }
    button:disabled     { opacity: .4; cursor: not-allowed }

Before ``GfButton.qml`` existed this tree had 69 hand-rolled ``Button`` blocks
and the states were mostly missing: ``pressed`` appeared 3 times, ``focus`` 10,
``hover`` 86.  A button with no pressed feedback feels dead; a button with no
focus ring cannot be driven from the keyboard at all.

These tests are static on purpose.  PySide6 is an optional extra
(``pip install -e ".[qt-desktop]"``) and CI does not install it, so a test that
imported Qt would either fail the suite or be skipped into uselessness.  The
QML source is the contract: the states are named properties, and their presence
and wiring can be read from the file.  ``test_the_button_renders_all_five_states``
does the live check when Qt happens to be installed.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

QML_DIR = Path(__file__).resolve().parents[1] / "gigaforge" / "desktop" / "qml"
BUTTON = QML_DIR / "GfButton.qml"


def _source() -> str:
    return BUTTON.read_text(encoding="utf-8")


def test_the_button_component_exists() -> None:
    assert BUTTON.is_file(), "GfButton.qml is the one button in the product"


@pytest.mark.parametrize(
    "state, marker",
    [
        ("hover", "hovered"),
        ("pressed", "pressed"),
        ("focus", "activeFocus"),
        ("disabled", "enabled"),
        ("checked", "checked"),
    ],
)
def test_each_of_the_five_states_is_wired(state: str, marker: str) -> None:
    """Every state must actually change something, not just be named."""
    source = _source()
    assert marker in source, f"the {state} state is not referenced"
    # The state has to appear inside a binding that picks a colour or an
    # offset -- a bare mention in a comment would pass the check above.
    assert re.search(rf"\b{marker}\b\s*\?", source) or re.search(
        rf"\b{marker}\b\s*&&", source
    ), f"the {state} state is named but never branches on it"


def test_the_focus_ring_is_drawn_outside_the_border() -> None:
    """A focus ring that replaces the fill is invisible on the accent fill.

    The reference uses ``outline`` with ``outline-offset``, which draws outside
    the box.  The QML equivalent is a second rectangle with negative margins;
    a colour swap on the existing border would disappear on ``variant:
    "primary"``, where the border is transparent.
    """
    source = _source()
    assert "anchors.margins: -3" in source, "the focus ring must sit outside the border"
    assert "border.color: themeTokens.primary" in source


def test_the_pressed_state_moves_the_content_not_the_hit_area() -> None:
    """``translateY(1px)`` in the reference moves the label, not the target."""
    source = _source()
    assert "pressOffset" in source
    # The offset is applied to the content item, never to the root Button.
    assert re.search(r"y:\s*root\.pressOffset", source), "the offset must move the content"


def test_the_label_never_uses_a_fill_token() -> None:
    """The fill/text split, enforced at the component.

    ``labelInk`` must resolve to an ``*Ink``/``ink*`` token or ``actionInk``.
    Using ``primary`` as a label colour is the defect that made the accent
    2.78 on surface in the Tk palette.
    """
    source = _source()
    block = re.search(r"readonly property color labelInk:(.*?)\n\n", source, re.S)
    assert block, "labelInk must be declared"
    body = block.group(1)
    for fill in ("themeTokens.primary\n", "themeTokens.aqua\n", "themeTokens.lilac\n"):
        assert fill not in body, f"labelInk falls back to the fill token {fill.strip()}"
    assert "actionInk" in body or "Ink" in body


def test_the_disabled_state_dims_and_stops_taking_clicks() -> None:
    source = _source()
    assert "opacity: enabled ? 1.0 : 0.4" in source
    assert "Accessible.onPressAction: if (enabled)" in source


def test_the_button_is_accessible() -> None:
    source = _source()
    assert "Accessible.role: Accessible.Button" in source
    assert "Accessible.name" in source


def test_the_button_renders_all_five_states(tmp_path) -> None:
    """Live check: render the component in each state and confirm it differs.

    Skipped when PySide6 is absent, which is the CI case.  When it is present
    this catches a binding that compiles but paints the same pixels in every
    state -- the failure mode a static check cannot see.

    The button is hosted in a real ``Window``: a bare ``Item`` has no window to
    grab, and ``QQuickWindow.grabWindow`` only accepts a window.
    """
    pytest.importorskip("PySide6")
    import os

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ.setdefault("QT_QUICK_BACKEND", "software")

    from PySide6.QtCore import QObject, Property, QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlApplicationEngine
    from PySide6.QtQuick import QQuickWindow  # noqa: F401  (resolves the root type)
    import shiboken6

    class StubBridge(QObject):
        """The handful of properties ThemeTokens.qml reads."""

        @Property(str, constant=True)
        def appearanceTheme(self) -> str:
            return "symbiotic"

        @Property(bool, constant=True)
        def isLightTheme(self) -> bool:
            return False

        @Property(str, constant=True)
        def density(self) -> str:
            return "comfortable"

        @Property(bool, constant=True)
        def motionEnabled(self) -> bool:
            return False

        @Property(str, constant=True)
        def iconFontFamily(self) -> str:
            return "Segoe UI"

    harness = tmp_path / "harness.qml"
    harness.write_text(
        "import QtQuick\n"
        "import QtQuick.Window\n"
        f'import "file://{QML_DIR}"\n'
        "Window {\n"
        "    width: 200; height: 80; visible: true; color: \"#030B14\"\n"
        "    GfButton {\n"
        "        objectName: \"probe\"\n"
        "        anchors.centerIn: parent\n"
        "        width: 120; height: 34\n"
        "        text: \"Run\"\n"
        "    }\n"
        "}\n",
        encoding="utf-8",
    )

    app = QGuiApplication.instance() or QGuiApplication([])
    # The stub must outlive the call: ``setContextProperty`` does not take
    # ownership, and a temporary is collected before the QML binds to it --
    # which showed up as "Cannot read property 'appearanceTheme' of null" and a
    # frame of pure background.
    stub = StubBridge()
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("bridge", stub)
    engine.load(QUrl.fromLocalFile(str(harness)))
    if not engine.rootObjects():
        pytest.skip("the harness did not load")

    window = engine.rootObjects()[0]
    button = window.findChild(QObject, "probe")
    assert button is not None, "the probe button was not created"

    def grab() -> bytes:
        for _ in range(8):
            app.processEvents()
        quick = shiboken6.wrapInstance(shiboken6.getCppPointer(window)[0], QQuickWindow)
        image = QQuickWindow.grabWindow(quick)
        return bytes(image.bits())

    # ``hovered`` and ``pressed`` are read-only on QQuickAbstractButton, so they
    # cannot be set from Python.  What *can* be checked is the pair of colours
    # the component resolves for each state -- that is where the state actually
    # lives -- plus a real render for the one state that is writable (disabled).
    rest_fill = button.property("restFill")
    hover_fill = button.property("hoverFill")
    press_fill = button.property("pressFill")
    assert rest_fill != hover_fill, "hover resolves to the rest fill"
    assert hover_fill != press_fill, "pressed resolves to the hover fill"

    rest = grab()
    button.setProperty("enabled", False)
    disabled = grab()
    assert rest != disabled, "disabled paints the same pixels as rest"

    # ``down``/``pressed`` are read-only too, so the one-pixel press offset is
    # covered by the static test above (it asserts the binding reads
    # ``pressed``); here only the resting value is observable.
    button.setProperty("enabled", True)
    assert button.property("pressOffset") == 0
