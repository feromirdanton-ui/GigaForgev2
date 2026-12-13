from __future__ import annotations

import json
import os
from pathlib import Path

import pytest


_APP = None
QML_DIR = Path(__file__).parents[1] / "gigaforge" / "desktop" / "qml"


def _run_qml_probe(tmp_path: Path) -> dict:
    global _APP

    try:
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QGuiApplication
        from PySide6.QtQml import QQmlApplicationEngine
    except ImportError:
        pytest.skip("PySide6 is required for QML runtime checks")

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    if _APP is None:
        _APP = QGuiApplication.instance() or QGuiApplication([])

    qml_source = f'''import QtQuick
import QtQuick.Window
import "{QML_DIR.as_uri()}" as Components
import "{(QML_DIR / "JubileeReference.js").as_uri()}" as Reference

Window {{
    id: win
    width: 800
    height: 600
    visible: false
    property string reportJson: ""

    Item {{
        id: geometryTarget
        objectName: "geometryTarget"
        x: 120
        y: 80
        width: 250
        height: 130
    }}

    Components.LivingField {{
        id: field
        anchors.fill: parent
        active: false
        motionEnabled: false
        visualSettings: ({{ renderer: "canvas", quality: "eco" }})
    }}

    Component.onCompleted: {{
        const route = [[10, 20], [90, 40], [170, 15], [250, 50]]
        const cold = field.sceneRouteGeometry(route, 12)
        const warm = field.sceneRouteGeometry(route, 12)
        field.sceneTargets = ({{ geometryTarget: geometryTarget }})
        field.beginSceneRectPass()
        const sceneRectCold = field.sceneRect("geometryTarget")
        const sceneRectWarm = field.sceneRect("geometryTarget")
        field.beginSceneRectPass()
        const sceneRectNextPass = field.sceneRect("geometryTarget")
        field.themeName = "jubilee"
        field.visualSettings = Reference.applyProfile({{ motion: false }}, Reference.studioPresets[0].values)
        field.organismState = "verifying"
        const photo = field.photonicSnapshot()
        const defaults = Reference.defaults
        const ranges = Reference.ranges
        const invalid = []
        const names = []
        for (let i = 0; i < Reference.builtPresets.length; i++) {{
            const preset = Reference.builtPresets[i]
            names.push(preset.name)
            for (const key in preset.values) {{
                const value = preset.values[key]
                if (!(key in defaults))
                    invalid.push(preset.name + ": unknown " + key)
                else if (key in ranges && typeof value === "number"
                        && (value < ranges[key][0] || value > ranges[key][1]))
                    invalid.push(preset.name + ": out-of-range " + key)
            }}
        }}
        const current = field.visualSettings
        const stops = ["#EE2244", "#123456", "#ffae01", "#3555cc", "#feed80"]
        field.beamPalette = stops
        const materials = []
        for (const name of ["graphite", "verdant", "pearl", "jubilee"]) {{
            field.themeName = name
            const optics = field.photonicSnapshot().optics
            const requested = field.referenceRequested
            const nativePalette = field.resolvedPalette
            field.visualSettings = Object.assign({{}}, current, {{ safeGraphics: true }})
            const safe = !field.referenceRequested && field.referenceStatus === "safe-graphics"
                && !field.useReferenceField && !field.shouldAnimate
                && field.photonicSnapshot().optics.theme === name
            field.visualSettings = Object.assign({{}}, current, {{ intensity: 0 }})
            const off = !field.referenceRequested && field.referenceStatus === "light-off"
            field.visualSettings = current
            materials.push({{name, optics, nativePalette, requested, safe, off}})
        }}
        field.themeName = "unrecognized"
        const rejectedTheme = !field.referenceRequested && !field.photonicSnapshot().optics
        field.themeName = "jubilee"
        field.beamPalette = stops.slice(0, 4).concat(["url(ignored)"])
        const rejectedColour = !field.photonicSnapshot().optics
            && field.resolvedPalette[0] === Reference.paletteFor(current)[0]
        field.beamPalette = []
        win.reportJson = JSON.stringify({{
            materials, rejectedTheme, rejectedColour,
            hits: field.routeGeometryHits,
            misses: field.routeGeometryMisses,
            size: field.routeGeometryCacheSize,
            sameObject: cold === warm,
            sceneRectSamePass: sceneRectCold === sceneRectWarm,
            sceneRectNewPass: sceneRectCold !== sceneRectNextPass,
            sceneRect: sceneRectCold,
            names: names,
            invalidPresets: invalid,
            referenceRequested: field.referenceRequested,
            referenceActive: field.useReferenceField,
            referenceStatus: field.referenceStatus,
            unified: Reference.unifiedVisual({{renderer:"qml", sculptedAnatomy:false, motion:false}}),
            photo: photo,
            visiblePreset: Reference.studioPresets[0].name,
            focusPayload: field.photonicFocusPayload({{centerX: 70, centerY: 40, width: 100, height: 20}}),
            invalidFocus: field.photonicFocusPayload({{centerX: 70, centerY: 40}})
        }})
    }}
}}
'''
    qml_file = tmp_path / "r10_probe.qml"
    qml_file.write_text(qml_source, encoding="utf-8")

    engine = QQmlApplicationEngine()
    errors = []
    engine.warnings.connect(lambda warnings: errors.extend(str(item) for item in warnings))
    engine.load(QUrl.fromLocalFile(str(qml_file)))
    roots = engine.rootObjects()
    assert roots, "QML probe failed to load: " + "\n".join(errors)
    _APP.processEvents()

    report_json = roots[0].property("reportJson")
    assert report_json, "QML probe produced no report: " + "\n".join(errors)
    return json.loads(report_json)


def test_canvas_route_geometry_cache_reuses_warm_geometry(tmp_path: Path) -> None:
    report = _run_qml_probe(tmp_path)

    assert report["hits"] == 1
    assert report["misses"] == 1
    assert report["size"] == 1
    assert report["sameObject"] is True


def test_scene_rect_cache_is_scoped_to_render_pass(tmp_path: Path) -> None:
    report = _run_qml_probe(tmp_path)

    assert report["sceneRectSamePass"] is True
    assert report["sceneRectNewPass"] is True
    assert report["sceneRect"] == {
        "x": 120,
        "y": 80,
        "width": 250,
        "height": 130,
        "right": 370,
        "bottom": 210,
        "centerX": 245,
        "centerY": 145,
    }


def test_r10_presets_use_supported_visual_settings(tmp_path: Path) -> None:
    report = _run_qml_probe(tmp_path)

    assert "Jubilee Native Signature" in report["names"]
    assert "Jubilee Native Prism" in report["names"]
    assert report["invalidPresets"] == []


def test_reference_snapshot_and_visible_harmonia_preset(tmp_path: Path) -> None:
    report = _run_qml_probe(tmp_path)
    assert report["visiblePreset"] == "Harmonia · Unified Atelier"
    assert report["referenceRequested"] is True
    assert report["referenceActive"] is False  # no WebEngine in this isolated probe
    photo = report["photo"]
    assert photo["state"] == 4
    assert photo["motion"] is False
    assert photo["semanticEnabled"] is True
    assert photo["compositionEnabled"] is True
    assert photo["smartComposition"] is True
    assert photo["spatialMorph"] is True
    assert photo["luxOptics"] is True
    assert photo["harmonia"] is True
    assert photo["activeAgents"] == []


def test_reference_focus_payload_is_finite(tmp_path: Path) -> None:
    report = _run_qml_probe(tmp_path)
    assert report["focusPayload"] == {"x": 20, "y": 30, "w": 100, "h": 20}
    assert report["invalidFocus"] is None


def test_legacy_settings_activate_unified_design(tmp_path: Path) -> None:
    report = _run_qml_probe(tmp_path)
    assert report["referenceStatus"] == "webengine-not-initialized"
    assert report["unified"]["renderer"] == "auto"
    assert report["unified"]["sculptedAnatomy"] is True
    assert report["unified"]["materialDesign"] is True
    assert report["unified"]["motion"] is False


def test_material_change_reuses_optics_and_safe_light_gates(tmp_path: Path) -> None:
    report = _run_qml_probe(tmp_path)
    assert report["photo"]["optics"] is None  # standalone, pre-material profile
    assert report["rejectedTheme"] and report["rejectedColour"]
    stops = ["#EE2244", "#123456", "#ffae01", "#3555cc", "#feed80"]
    assert {row["name"] for row in report["materials"]} == {"graphite", "verdant", "pearl", "jubilee"}
    for row in report["materials"]:
        assert row["optics"] == {"theme": row["name"], "stops": stops}
        assert row["nativePalette"] == stops
        assert row["requested"] and row["safe"] and row["off"]
