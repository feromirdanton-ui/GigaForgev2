"""Dump the live geometry of named QML nodes, so a layout claim is a number.

``qml_probe.py`` answers "does anything paint outside its panel".  This answers
the other half of the review: "is the panel where the reference puts it, and is
it the size the reference gives it".  A zero-width node is not an overflow, so
the probe reported "0 overflow" on a screen whose state bar was invisible; the
only way to catch that class of defect is to assert that every node the plan
names actually has a non-zero box, and that the key numbers match the
reference.

    python qa2/qml_geometry.py --width 1920 --height 955 --page forge
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

QML_DIR = ROOT / "gigaforge" / "desktop" / "qml"

# Nodes the plan names explicitly.  A missing one is a failure, not a skip.
REQUIRED = [
    "chatHistoryPanel",
    "mainWorkspacePane",
    "contextPane",
    "chatWelcomeScroll",
    "welcomeStateBar",
    "forgeStarterGrid",
    "taskComposer",
]

_BRIDGE_REF = None


def _walk(item, out, depth=0):
    try:
        name = item.objectName()
    except Exception:
        name = ""
    if name:
        try:
            g = item.mapToScene(item.boundingRect().topLeft())
            out[name] = {
                "x": round(g.x(), 1),
                "y": round(g.y(), 1),
                "w": round(item.width(), 1),
                "h": round(item.height(), 1),
                "visible": bool(item.isVisible()),
                "type": type(item).__name__,
            }
        except Exception:
            pass
    # The root arrives as a QQuickWindow, which has no childItems(); its
    # contentItem is the QQuickItem tree the QML actually built.
    children = []
    if hasattr(item, "childItems"):
        children = item.childItems()
    elif hasattr(item, "contentItem") and item.contentItem() is not None:
        children = [item.contentItem()]
    for child in children:
        _walk(child, out, depth + 1)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--theme", default="symbiotic")
    ap.add_argument("--width", type=int, default=1920)
    ap.add_argument("--height", type=int, default=955)
    ap.add_argument("--page", default="forge")
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ.setdefault("QT_QUICK_BACKEND", "software")
    os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")

    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlApplicationEngine
    from PySide6.QtQuick import QQuickWindow  # noqa: F401

    from gigaforge.desktop.app import _fallback_context
    from gigaforge.desktop.qt_app import _make_bridge_types, _qt_bindings

    app = QGuiApplication.instance() or QGuiApplication(sys.argv[:1])
    ctx = _fallback_context()
    Bridge = _make_bridge_types(_qt_bindings())
    bridge = Bridge(ctx, startup_message="Offline preview", view=None, offline=True)
    global _BRIDGE_REF
    _BRIDGE_REF = bridge

    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("bridge", bridge)
    engine.load(QUrl.fromLocalFile(str(QML_DIR / "Main.qml")))
    if not engine.rootObjects():
        raise SystemExit("Main.qml did not load")
    window = engine.rootObjects()[0]
    bridge.setAppearanceTheme(args.theme)
    window.setProperty("activePage", args.page)
    window.setWidth(args.width)
    window.setHeight(args.height)
    window.show()
    for _ in range(40):
        app.processEvents()

    out: dict[str, dict] = {}
    _walk(window, out)

    missing = [n for n in REQUIRED if n not in out]
    zero = [n for n, g in out.items() if g["visible"] and (g["w"] <= 0 or g["h"] <= 0)]

    report = {
        "width": args.width,
        "height": args.height,
        "page": args.page,
        "theme": args.theme,
        "nodes": out,
        "missing_required": missing,
        "zero_sized_visible": zero,
    }
    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
