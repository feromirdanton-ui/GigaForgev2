"""Measure the actual Qt fallback sampler and the static vector fallback."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

_APP = None
QML = Path(__file__).parents[1] / "gigaforge" / "desktop" / "qml"


def test_native_silk_samples_shared_edges_once(monkeypatch):
    pytest.importorskip("PySide6.QtQuick")
    from scripts.benchmark_silk import sample

    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("QT_QUICK_BACKEND", "software")
    results = sample(QML.parents[2])
    assert len({sum(y for _, y in row["points"]) for row in results}) == 4
    for row in results:
        assert row["samples"] == 9 * 53
        points = row["points"]
        assert len(points) == 8 * 3 * 53
        # Each strip emits A forward, B in reverse, then B forward.
        # The next strip must start with exactly that same edge B.
        for start in range(0, len(points), 3 * 53):
            upper = points[start + 53:start + 106]
            stroke = points[start + 106:start + 159]
            assert upper[::-1] == stroke
            if start + 159 < len(points):
                assert points[start + 159:start + 212] == stroke


def test_prism_honors_recovery(tmp_path, monkeypatch):
    global _APP

    pytest.importorskip("PySide6.QtQuick")
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlApplicationEngine

    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    _APP = QGuiApplication.instance() or QGuiApplication([])
    source = """import QtQuick
import "HERE" as GF

Item {
    width: 1024; height: 740
    Item {
        id: workspace
        x: 220; y: 54; width: 804; height: 650
        property int spacing: 9
        Item { id: composer; x: 16; y: 522; width: 772; height: 118 }
    }
    GF.AmbientBackdrop {
        id: backdrop
        anchors.fill: parent
        fieldActive: false
        beamPalette: ["#33F2D2", "#2DA192", "#BBFFEE", "#0077FF", "#BCAAFF"]
        themeName: "jubilee"
        visualSettings: ({renderer: "canvas", quality: "balanced"})
    }
    function probe() {
        const child = name => backdrop.children.find(c => c.objectName === name)
        const field = child("livingField")
        const seam = child("prismSeamLoader")
        const gap = child("prismComposerLoader")
        field.sceneTargets = {mainWorkspacePane: workspace, taskComposerPanel: composer}
        field.phase = 2.14
        const moving = seam.active && seam.item && seam.item.phase === field.phase
        const ribbon = seam.item
        if (!ribbon) throw Error("missing seam in native mode")
        const vector = ribbon.children[0].objectName === "prismAxis"
            && ribbon.children[0].height === seam.width && ribbon.children[0].width === seam.height
        const aligned = () => gap.active && gap.item && gap.x === workspace.x + composer.x
            && gap.width === composer.width && gap.y + gap.height === workspace.y + composer.y
            && gap.height <= workspace.spacing
        backdrop.motionEnabled = false
        const still = seam.active && seam.item === ribbon && ribbon.phase === 0
        backdrop.railWidth = 38
        const inside = seam.x >= backdrop.railWidth && seam.x + seam.width <= backdrop.railWidth + 20
        backdrop.visualSettings = {renderer:"canvas", safeGraphics:true}
        backdrop.motionEnabled = true
        field.phase = 8.5
        const safe = seam.active && seam.item === ribbon && ribbon.phase === 0
            && !field.referenceRequested && !field.useReferenceField && !field.useGpuField
            && !field.shouldAnimate && field.fieldIntensity === 0 && aligned() && gap.item.phase === 0
        const material = ribbon.beamPalette[0] === "#33F2D2" && gap.item.beamPalette[4] === "#BCAAFF"
        backdrop.beamPalette = ["#993322", "#334455", "#33AA33", "#EE1111", "#ABCDFF"]
        const switched = ribbon.beamPalette[0] === "#993322" && gap.item.beamPalette[4] === "#ABCDFF"
        backdrop.visualSettings = {safeGraphics:true, intensity:40}
        const dim = ribbon.intensity === 0.4 && gap.item.intensity > 0 && gap.item.intensity < 0.4
        workspace.spacing = 6
        composer.y -= 98
        composer.x += 8
        const moved = aligned()
        composer.visible = false
        const hidden = !gap.active && !gap.item
        composer.visible = true
        backdrop.visualSettings = {safeGraphics:true, intensity:0}
        const off = !seam.active && !seam.item && !gap.active && !gap.item
        backdrop.visualSettings = {renderer:"canvas", intensity:0}
        const dark = !seam.active && !seam.item
        return JSON.stringify({moving, still, vector, inside, safe, material, switched, dim,
            moved, hidden, off, dark})
    }
}
"""
    probe = tmp_path / "field_probe.qml"
    probe.write_text(source.replace("HERE", QML.as_uri()), encoding="utf-8")
    engine = QQmlApplicationEngine()
    errors = []
    engine.warnings.connect(lambda warnings: errors.extend(str(w) for w in warnings))
    engine.load(QUrl.fromLocalFile(str(probe)))
    assert engine.rootObjects(), errors
    result = json.loads(engine.rootObjects()[0].probe())
    assert not errors, errors
    assert not [key for key, passed in result.items() if not passed], result


def test_prism_paints_only_its_gutter(tmp_path, monkeypatch):
    """The real vector must paint (not just load) and stay inside its strip."""
    global _APP

    pytest.importorskip("PySide6.QtQuick")
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlApplicationEngine
    from PySide6.QtQuick import QQuickWindow
    from PySide6.QtTest import QTest

    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("QT_QUICK_BACKEND", "software")
    _APP = QGuiApplication.instance() or QGuiApplication([])
    probe = tmp_path / "vector_probe.qml"
    probe.write_text("""import QtQuick
import "HERE" as GF

Window {
    id: view
    width: 540; height: 96
    visible: true
    color: "#0D2535"
    property real clockPhase: 0
    GF.PrismSeam {
        x: 20; y: 18; width: 500; height: 60
        phase: view.clockPhase
        intensity: 0.78
        beamPalette: ["#33F2D2", "#2DA192", "#BBFFEE", "#0077FF", "#BCAAFF"]
    }
}
""".replace("HERE", QML.as_uri()), encoding="utf-8")
    engine = QQmlApplicationEngine()
    engine.load(QUrl.fromLocalFile(str(probe)))
    window = engine.rootObjects()[0]
    assert isinstance(window, QQuickWindow)
    try:
        assert QTest.qWaitForWindowExposed(window, 2500)
        still = window.grabWindow()
        assert not still.isNull()
        assert still == window.grabWindow()
        window.setProperty("clockPhase", 4.5)
        moving = window.grabWindow()
        assert still != moving
        for image in (still, moving):
            baseline = image.pixel(0, 0)
            scale = image.devicePixelRatio()
            pixels = [(x / scale, y / scale)
                      for x in range(image.width()) for y in range(image.height())
                      if image.pixel(x, y) != baseline]
            assert len(pixels) > 500
            assert all(19 <= x <= 520 and 17 <= y <= 78 for x, y in pixels)
    finally:
        window.close()
