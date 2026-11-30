"""Grab a real frame of the QML surface, at a real size, for visual review.

``qml_render_audit.py`` measures pixels; this one is for looking at them.  It
exists because the audit's own grab came back 800x800 no matter what
``--width`` said: ``ApplicationWindow`` under the offscreen platform keeps the
size it was constructed with unless the resize is followed by a layout pass,
so the frame was a crop of the top-left corner rather than the window.

    python scripts/qml_shot.py --theme symbiotic --out /tmp/shot.png
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

QML_DIR = Path(__file__).resolve().parents[1] / "gigaforge" / "desktop" / "qml"

_BRIDGE_REF = None


def _set_theme(root, theme: str) -> bool:
    if root is None:
        return False
    if root.property("themeName") is not None and root.property("field") is not None:
        root.setProperty("themeName", theme)
        root.setProperty("light", theme == "pearl")
        return True
    for child in root.children():
        if _set_theme(child, theme):
            return True
    return False


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--theme", default="pearl")
    parser.add_argument("--width", type=int, default=1540)
    parser.add_argument("--height", type=int, default=980)
    parser.add_argument("--page", default="")
    parser.add_argument("--out", required=True)
    args = parser.parse_args()

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ.setdefault("QT_QUICK_BACKEND", "software")
    os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")

    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlApplicationEngine
    # Imported before the engine loads: PySide6 only resolves a QML-created
    # ``ApplicationWindow`` to ``QQuickWindow`` when the QtQuick module has
    # already been imported in Python.  Without this the root object arrives as
    # a bare ``QWindow`` and cannot be grabbed.
    from PySide6.QtQuick import QQuickWindow  # noqa: F401

    from gigaforge.desktop.app import _fallback_context
    from gigaforge.desktop.qt_app import _make_bridge_types, _qt_bindings

    app = QGuiApplication.instance() or QGuiApplication(sys.argv[:1])
    app.setApplicationName("GigaForge")
    app.setOrganizationName("GigaForge")

    ctx = _fallback_context()
    Bridge = _make_bridge_types(_qt_bindings())
    bridge = Bridge(ctx, startup_message="Offline preview", view=None, offline=True)

    # Keep a Python reference for the whole run.  ``setContextProperty`` does
    # not take ownership, so a local ``bridge`` is collected as soon as the
    # function's frame is reused -- every child component then reads
    # ``bridge.appearanceTheme`` off a null and falls back to its own defaults,
    # which is how an earlier version of this script produced a frame that
    # looked plausible and measured nothing.
    global _BRIDGE_REF
    _BRIDGE_REF = bridge

    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("bridge", bridge)
    engine.load(QUrl.fromLocalFile(str(QML_DIR / "Main.qml")))
    if not engine.rootObjects():
        raise SystemExit("Main.qml did not load")

    window = engine.rootObjects()[0]
    # Set the theme through the bridge, not by poking the token object.  Every
    # child component instantiates its own ThemeTokens bound to
    # ``bridge.appearanceTheme``, so setting the root's copy left the panels on
    # the previous palette -- the frame came back with a dark field and pale
    # panels, which is not a state the product can be in.
    bridge.setAppearanceTheme(args.theme)
    _set_theme(window, args.theme)
    if args.page:
        window.setProperty("activePage", args.page)

    # Resize, then let the layout settle.  One processEvents pass is not enough:
    # the SplitView and the StackLayout both re-run their bindings on the next
    # frame, and grabbing before that yields the pre-resize geometry.
    window.setWidth(args.width)
    window.setHeight(args.height)
    window.show()
    for _ in range(30):
        app.processEvents()

    # ``ApplicationWindow`` reaches Python as a plain ``QWindow``, so neither the
    # instance nor the static ``QQuickWindow.grabWindow`` accepts it.  Re-wrap
    # the same C++ pointer as a ``QQuickWindow`` -- the object really is one,
    # only the binding's type information is lost.
    import shiboken6

    quick = shiboken6.wrapInstance(shiboken6.getCppPointer(window)[0], QQuickWindow)
    image = QQuickWindow.grabWindow(quick)
    if hasattr(image, "toImage"):
        image = image.toImage()
    if image.isNull():
        raise SystemExit("empty frame")
    image.save(args.out)
    print(f"wrote {args.out} {image.width()}x{image.height()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
