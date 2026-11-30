"""Measure per-element overflow on the real QML surface, at real sizes.

The plan's acceptance criterion is "0 overflow on 8 screens x 6 widths", and
that number has to come from the rendered tree, not from reading the code.  So
this walks the live item tree of ``Main.qml`` and, for every visible item that
draws something, compares its right/bottom edge with the edge of the nearest
clipping ancestor.

What counts as a defect:

* horizontal overflow -- always.  A horizontal scrollbar is a WCAG 1.4.10
  failure, and ``overflow: hidden`` is not a fix.
* vertical overflow -- only when the nearest clipping ancestor is *not* a
  ``Flickable``/``ListView``/``ScrollView``.  Scrolling inside a scrollable
  container is the normal way to fit tall content; content that runs off a
  fixed panel is not.

    python qa2/qml_probe.py --out qa2/base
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

PAGES = ["overview", "forge", "agents", "monitoring", "settings", "files", "explore", "orchestrate"]
WIDTHS = [1440, 1120, 900, 700, 560, 375]
HEIGHT = 900

_BRIDGE_REF = None


def _is_clipper(item) -> bool:
    """True when the item clips its children and is allowed to scroll them."""
    name = type(item).__name__
    if name in {"QQuickFlickable", "QQuickListView", "QQuickGridView", "QQuickScrollView"}:
        return True
    try:
        return bool(item.property("contentHeight") is not None and item.property("clip"))
    except Exception:
        return False


def _has_prop(item, name: str) -> bool:
    """True when the QML object really declares this property.

    Reading a property that does not exist on a QQuickItem can take the whole
    process down at the C++ level (it is not a Python exception), so the
    meta-object is asked first.
    """
    try:
        return item.metaObject().indexOfProperty(name) >= 0
    except Exception:
        return False


def _scrolls_horizontally(item) -> bool:
    """True when this item, or any ancestor, is a sideways-scrolling Flickable.

    A horizontal strip (the state bar, a tab row) legitimately has content
    wider than its viewport -- that is what the Flickable is for, and the plan
    explicitly asks for it ("Flickable with contentWidth, not overflow-x on the
    container").  Such content is reachable by dragging, so it is not an
    overflow defect; content painted outside a *non-scrolling* panel is.

    The walk goes up the whole chain because the clip we compare against is
    usually the Flickable's contentItem, which is a plain QQuickItem that only
    mirrors its Flickable's contentWidth.
    """
    node = item
    for _ in range(8):
        if node is None:
            return False
        try:
            # PySide6 reports a QML Flickable as plain ``QQuickItem``, so the
            # class name is useless here.  The property is the reliable signal:
            # only a Flickable (or its contentItem) carries contentWidth, and
            # only a sideways-scrolling one has contentWidth > width.
            if _has_prop(node, "contentWidth"):
                cw = float(node.property("contentWidth") or 0)
                if cw > float(node.width()) + 1.0:
                    return True
        except Exception:
            pass
        try:
            node = node.parentItem()
        except Exception:
            return False
    return False


def _clips(item) -> bool:
    try:
        return bool(item.property("clip"))
    except Exception:
        return False


def _visible(item) -> bool:
    try:
        if not item.isVisible():
            return False
        if item.property("opacity") is not None and float(item.property("opacity")) <= 0.01:
            return False
    except Exception:
        return False
    return True


def _draws(item) -> bool:
    """Only items that paint something can overflow visibly."""
    name = type(item).__name__
    if name in {"QQuickText", "QQuickRectangle", "QQuickImage", "QQuickItem"}:
        return True
    return False


def _cls(item) -> str:
    """The real QML class name, e.g. ``TextField_QMLTYPE_49``.

    ``type(item).__name__`` only ever returns the Python wrapper class
    (``QQuickItem``), which is why an earlier version of this probe could not
    tell a TextField's internals from a layout child.  ``metaObject()`` is the
    C++ object and knows the QML type.
    """
    try:
        return item.metaObject().className()
    except Exception:
        return ""


def _inside_text_input(item) -> bool:
    """True when ``item`` is, or sits inside, a text input control."""
    names = ("TextField", "QQuickTextField", "TextInput", "QQuickTextInput",
             "TextEdit", "QQuickTextEdit", "QQuickPlaceholderText")
    node = item
    for _ in range(10):
        if node is None:
            return False
        if _cls(node).startswith(names):
            return True
        try:
            node = node.parentItem()
        except Exception:
            return False
    return False


def _layout_child(item) -> bool:
    """True when the item's parent is a layout that positions it.

    A child of a RowLayout/ColumnLayout/GridLayout, or of a SplitView, is
    placed by that layout and its geometry is the layout's responsibility --
    so if it overflows, the layout is wrong and the QML can be fixed.  A child
    of a plain Item or of a control's internal content item is positioned by
    hand or by the control, and its overflow is not a layout defect.
    """
    try:
        parent = item.parentItem()
    except Exception:
        return False
    if parent is None:
        return False
    return _cls(parent).startswith(("QQuickRowLayout", "QQuickColumnLayout",
                                    "QQuickGridLayout", "QQuickStackLayout",
                                    "SplitView", "QQuickSplitView"))


def _chain(item, depth: int = 6) -> str:
    """A short ancestor path, so a violation can be traced back to its QML.

    Without this the report says "a 351px item inside a 341px clip" and there
    is no way to tell which of a dozen 351px items it is.
    """
    parts = []
    node = item
    for _ in range(depth):
        if node is None:
            break
        name = _cls(node).split("_QMLTYPE")[0]
        obj = ""
        try:
            obj = node.objectName() or ""
        except Exception:
            pass
        try:
            w = round(float(node.width()), 0)
        except Exception:
            w = -1
        parts.append(f"{name}{'#' + obj if obj else ''}@{w:.0f}")
        try:
            node = node.parentItem()
        except Exception:
            break
    return " < ".join(parts)


def _walk(item, parent_clip, out, depth=0):
    if depth > 60:
        return
    for child in item.childItems():
        if not _visible(child):
            continue
        try:
            x = float(child.x())
            y = float(child.y())
            w = float(child.width())
            h = float(child.height())
        except Exception:
            continue
        if w <= 0 or h <= 0:
            _walk(child, parent_clip, out, depth + 1)
            continue

        if parent_clip is not None and _draws(child):
            # Both rectangles must be expressed in the SAME coordinate system
            # before they are compared.  An earlier version of this probe used
            # each item's own ``x``/``y``, which are relative to its parent --
            # so a child at x=0 inside a panel at x=216 was compared against
            # the panel's own x=216 and reported 216px of phantom overflow.
            # That is how it "found" 332 violations on a tree that renders
            # correctly.  ``mapRectToItem`` walks the real transform chain.
            try:
                from PySide6.QtCore import QRectF
                child_rect = child.mapRectToItem(parent_clip, QRectF(0, 0, w, h))
                cx, cy = 0.0, 0.0
                cw = float(parent_clip.width())
                ch = float(parent_clip.height())
                x, y = float(child_rect.x()), float(child_rect.y())
                w, h = float(child_rect.width()), float(child_rect.height())
            except Exception:
                continue
            right_over = (x + w) - (cx + cw)
            bottom_over = (y + h) - (cy + ch)
            scrollable = _is_clipper(parent_clip)
            # What counts as a defect, precisely:
            #
            #   * content that escapes a clip it does not own, where that clip
            #     cannot scroll -- the user can never reach it.  This is the
            #     real failure (WCAG 1.4.10 reflow).
            #   * content that escapes a clip that CAN scroll -- reachable, so
            #     not a defect, but still worth counting separately.
            #
            # Content clipped by its own item (a TextField clipping its
            # placeholder, a Text with elide) is correct behaviour and is not
            # counted at all.
            if _clips(child):
                right_over = 0.0
                bottom_over = 0.0
            # Only a child that a LAYOUT placed can be a layout defect.  Qt
            # Quick's own control internals (a TextField's placeholder, a
            # ScrollBar's track) are positioned by the control, not by our
            # layout, and they legitimately extend past their parent.  Counting
            # them produced five phantom "violations" in the file pane that no
            # amount of QML could fix.
            if _inside_text_input(child):
                right_over = 0.0
                bottom_over = 0.0
            # A horizontally-scrolling Flickable's content is *supposed* to be
            # wider than its viewport -- that is the mechanism the plan asks
            # for.  Its contentItem and everything inside it are reachable by
            # dragging, so they are not overflow defects.  The walk has to start
            # at the CHILD, not at the clip: the state bar's own Flickable sits
            # *below* the panel that clips it, so looking only upward from
            # parent_clip missed it and reported the seven phases as 18
            # violations on every narrow width.
            if (_scrolls_horizontally(child)
                    or _scrolls_horizontally(parent_clip)
                    or _scrolls_horizontally(parent_clip.parentItem())):
                right_over = 0.0
            if right_over > 1.0 or (bottom_over > 1.0 and not scrollable):
                out.append({
                    "type": type(child).__name__,
                    "objectName": child.objectName() or "",
                    "text": (child.property("text") or "")[:60] if child.property("text") else "",
                    "x": round(x, 1), "y": round(y, 1),
                    "w": round(w, 1), "h": round(h, 1),
                    "rightOver": round(right_over, 1),
                    "bottomOver": round(bottom_over, 1),
                    "clipW": round(cw, 1), "clipH": round(ch, 1),
                    "scrollable": scrollable,
                    "chain": _chain(child),
                })

        # ── the second, stricter check ───────────────────────────────────────
        # A layout child that is wider than the layout itself is a defect even
        # when some ancestor clip happens to hide it: the layout has failed to
        # fit its own content, and the content is being cut.  This is the check
        # that catches a fixed-width column inside a narrow pane, which the
        # clip-based check above cannot see once the pane clips.
        if _layout_child(child) and _draws(child):
            try:
                parent = child.parentItem()
                pw = float(parent.width())
                ph = float(parent.height())
                pname = _cls(parent)
                # A SplitView child is sized by the splitter, not by a layout
                # algorithm, so only compare against real layouts.
                if pname.startswith(("QQuickRowLayout", "QQuickColumnLayout",
                                     "QQuickGridLayout", "QQuickStackLayout")):
                    # Width only.  A layout's height is content-driven, so a
                    # child taller than its layout is normal (the layout grows);
                    # a child WIDER than its layout is the reflow failure.
                    over_w = w - pw
                    if over_w > 1.0:
                        out.append({
                            "type": _cls(child),
                            "objectName": child.objectName() or "",
                            "text": (child.property("text") or "")[:60] if child.property("text") else "",
                            "x": round(float(child.x()), 1), "y": round(float(child.y()), 1),
                            "w": round(w, 1), "h": round(h, 1),
                            "rightOver": round(over_w, 1),
                            "bottomOver": 0.0,
                            "clipW": round(pw, 1), "clipH": round(ph, 1),
                            "scrollable": False,
                            "kind": "layout",
                            "chain": _chain(child),
                        })
            except Exception:
                pass

        next_clip = child if _clips(child) else parent_clip
        _walk(child, next_clip, out, depth + 1)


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
    parser.add_argument("--out", default="qa2/base")
    parser.add_argument("--theme", default="pearl")
    parser.add_argument("--widths", default=",".join(str(w) for w in WIDTHS))
    parser.add_argument("--pages", default=",".join(PAGES))
    parser.add_argument("--inspect", default="", help="objectName whose subtree to dump")
    args = parser.parse_args()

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
    app.setApplicationName("GigaForge")
    app.setOrganizationName("GigaForge")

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
    _set_theme(window, args.theme)
    window.show()

    out_dir = ROOT / args.out
    out_dir.mkdir(parents=True, exist_ok=True)

    widths = [int(w) for w in args.widths.split(",") if w.strip()]
    pages = [p for p in args.pages.split(",") if p.strip()]

    if args.inspect:
        window.setProperty("activePage", pages[0] if pages else "settings")
        window.setWidth(int(args.widths.split(",")[0]))
        window.setHeight(HEIGHT)
        for _ in range(30):
            app.processEvents()
        def _find(it, name, out):
            if it.objectName() == name:
                out.append(it)
            for c in it.childItems():
                _find(c, name, out)
        hits = []
        _find(window.contentItem(), args.inspect, hits)
        for hit in hits:
            print(f"== {args.inspect} w={hit.width():.1f} implicit={hit.property('implicitWidth')}")
            par = hit.parentItem()
            if par is not None:
                for c in par.childItems():
                    print(f"   sib {_cls(c).split('_QMLTYPE')[0]} w={c.width():.1f} impl={c.property('implicitWidth')} min={c.property('Layout.minimumWidth')} obj={c.objectName()}")
            n = hit
            for _ in range(6):
                n = n.parentItem()
                if n is None:
                    break
                print(f"   ^ {_cls(n).split('_QMLTYPE')[0]} w={n.width():.1f} impl={n.property('implicitWidth')} obj={n.objectName()}")
            def _deep(it, d=0):
                for c in it.childItems():
                    if d > 4:
                        continue
                    print("   " * (d + 1) + f"{_cls(c).split('_QMLTYPE')[0]} w={c.width():.1f} x={c.x():.1f} "
                          f"impl={c.property('implicitWidth')} fw={c.property('formWidth')}")
                    _deep(c, d + 1)
            _deep(hit)
            def _dump(it, d=0):
                for c in it.childItems():
                    if d > 3:
                        continue
                    print("  " * (d + 1) + f"{_cls(c).split('_QMLTYPE')[0]} w={c.width():.1f} "
                          f"impl={c.property('implicitWidth')} min={c.property('Layout.minimumWidth')} "
                          f"fill={c.property('Layout.fillWidth')} pad={c.property('padding')} "
                          f"lm={c.property('leftMargin')} clip={c.property('clip')} obj={c.objectName()}")
                    _dump(c, d + 1)
            _dump(hit)
        return 0

    summary = {}
    for page in pages:
        window.setProperty("activePage", page)
        for width in widths:
            window.setWidth(width)
            window.setHeight(HEIGHT)
            for _ in range(24):
                app.processEvents()
            found: list[dict] = []
            _walk(window.contentItem(), None, found)
            # The window itself is the outermost clip.
            key = f"{page}@{width}"
            summary[key] = found
            print(f"{key}: {len(found)} overflow")

    total = sum(len(v) for v in summary.values())

    # ── the checks the review said were missing ──────────────────────────
    #
    # "0 overflow" was true and meaningless: a node with width 0 is not an
    # overflow, so a state bar that had collapsed to nothing passed every
    # frame.  These three checks close that hole.
    structural = _structural_checks(window, app, pages, widths)

    (out_dir / f"probe-{args.theme}.json").write_text(
        json.dumps({"theme": args.theme, "height": HEIGHT, "total": total,
                    "frames": summary, "structural": structural},
                   ensure_ascii=False, indent=1),
        encoding="utf-8",
    )
    print(f"TOTAL {total} -> {out_dir / f'probe-{args.theme}.json'}")
    for name, problems in structural.items():
        print(f"{name}: {len(problems)} problem(s)")
        for p in problems[:8]:
            print(f"   {p}")
    return 0


# Nodes the plan names.  A missing one is a failure, not a skip: the whole
# point is that "the panel is there" must be checkable.
# (node, minimum window width at which it must be visible).  The reference
# drops the orchestration column below 900px, so requiring it at 375 would be
# asserting the opposite of the design.
REQUIRED_NODES = {
    "forge": [("forgeHero", 0), ("heroStateBar", 0), ("forgeMainArea", 0),
              ("orchestrationPanel", 900), ("graphArea", 900),
              ("graphCore", 900), ("graphFoot", 900), ("taskComposer", 0)],
    "overview": [("mainWorkspacePane", 0)],
}

# The reference's numbers, as (node, axis, expected, tolerance).
KEY_NUMBERS = [
    ("forgeHero", "h", 166, 1),
    ("heroStateBar", "h", 43, 1),
    ("chatHistoryPanel", "w", 244, 2),
    ("contextPane", "w", 302, 2),
]


def _find_named(item, name, out):
    try:
        if item.objectName() == name:
            out.append(item)
    except Exception:
        pass
    children = []
    if hasattr(item, "childItems"):
        children = item.childItems()
    elif hasattr(item, "contentItem") and item.contentItem() is not None:
        children = [item.contentItem()]
    for child in children:
        _find_named(child, name, out)


def _structural_checks(window, app, pages, widths) -> dict:
    """Zero-size nodes, required nodes, and the reference's key numbers."""
    zero: list[str] = []
    missing: list[str] = []
    numbers: list[str] = []

    for page in pages:
        window.setProperty("activePage", page)
        for width in widths:
            window.setWidth(width)
            window.setHeight(HEIGHT)
            for _ in range(20):
                app.processEvents()

            # 1. every named, visible node must have a real box -- but only
            #    where a zero box is a defect.  A progress fill at 0% is
            #    legitimately 0 wide, a Repeater is not a visual item, and a
            #    node inside a collapsed panel inherits the collapse.  The
            #    defect this check exists for is a *required* node that
            #    silently collapsed, so that is what it asserts.
            required_here = {n for n, mw in REQUIRED_NODES.get(page, []) if width >= mw}
            named: list = []
            _collect_named(window.contentItem(), named)
            for item in named:
                try:
                    if not item.isVisible():
                        continue
                    name = item.objectName()
                    if name not in required_here:
                        continue
                    if item.width() <= 0 or item.height() <= 0:
                        zero.append(f"{page}@{width}: {name} "
                                    f"{item.width():.0f}x{item.height():.0f}")
                except Exception:
                    pass

            # 2. the nodes the plan names must exist and be visible
            for name, min_width in REQUIRED_NODES.get(page, []):
                if width < min_width:
                    continue
                hits: list = []
                _find_named(window.contentItem(), name, hits)
                if not hits:
                    missing.append(f"{page}@{width}: {name} not found")
                elif not any(h.isVisible() for h in hits):
                    missing.append(f"{page}@{width}: {name} not visible")

            # 3. the reference's key numbers, at the reference's width only
            if page == "forge" and width == 1440:
                for name, axis, expected, tol in KEY_NUMBERS:
                    hits = []
                    _find_named(window.contentItem(), name, hits)
                    if not hits:
                        continue
                    got = hits[0].height() if axis == "h" else hits[0].width()
                    if abs(got - expected) > tol:
                        numbers.append(f"{name}.{axis} = {got:.0f}, expected {expected}±{tol}")

    return {"zero_sized": zero, "missing_required": missing, "key_numbers": numbers}


def _collect_named(item, out):
    try:
        if item.objectName():
            out.append(item)
    except Exception:
        pass
    children = []
    if hasattr(item, "childItems"):
        children = item.childItems()
    elif hasattr(item, "contentItem") and item.contentItem() is not None:
        children = [item.contentItem()]
    for child in children:
        _collect_named(child, out)


if __name__ == "__main__":
    raise SystemExit(main())
