"""Navigate settings in the native, network-guarded desktop, not a mock host."""

from __future__ import annotations

import os
import runpy
import subprocess
import sys
import traceback
from pathlib import Path


def test_settings_studio(tmp_path):
    import pytest

    pytest.importorskip("PySide6.QtQuick")
    from scripts.check_offline import copy_sources, environment

    src = tmp_path / "src"
    copy_sources(Path(__file__).resolve().parents[1], src)
    env = environment(tmp_path)
    env.update(
        PYTHONPATH=os.pathsep.join((env["PYTHONPATH"], str(src))),
        GIGAFORGE_RUNTIME_PROFILE="native",
        GIGAFORGE_SKIP_MODEL_PROBE="1",
        QT_QPA_PLATFORM="offscreen",
        QT_QUICK_BACKEND="software",
        QT_QUICK_CONTROLS_STYLE="Basic",
    )
    result = subprocess.run(
        [sys.executable, str(src / "tests" / Path(__file__).name)],
        cwd=src, env=env, timeout=120, capture_output=True, encoding="utf-8",
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "QML load warning:" not in result.stderr, result.stderr
    assert "Binding loop" not in result.stderr, result.stderr
    assert not (tmp_path / "guard/network-attempt").exists()


def _launch():
    from PySide6.QtCore import QObject, QPointF, Qt, QTimer
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import qmlEngine
    from PySide6.QtQuick import QQuickWindow
    from PySide6.QtTest import QTest

    repo = Path.home() / "Workspace"
    repo.mkdir()
    app = QGuiApplication([])
    failures = []
    completed = False

    def check():
        window = next(w for w in app.topLevelWindows() if isinstance(w, QQuickWindow))
        bridge = qmlEngine(window).rootContext().contextProperty("bridge")
        bridge.setMotionEnabled(False)
        window.resize(1024, 740)
        window.requestActivate()

        def sync():
            QTest.qWait(70)

        def item(name):
            target = window.findChild(QObject, name)
            assert target is not None, name
            return target

        def click(name):
            control = item(name)
            assert control.isVisible() and control.isEnabled(), name
            point = control.mapToScene(QPointF(control.width() / 2, control.height() / 2))
            assert 0 < point.x() < window.width() and 0 < point.y() < window.height(), name
            QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, point.toPoint())
            sync()

        def key(code):
            QTest.keyClick(window, code)
            sync()

        sync()
        menu = item("settingsMenu")
        view = item("settingsScrollView")
        assert menu.property("section") == 0 and bridge.offlinePreview
        ramps = set()
        for theme in ("pearl", "graphite", "verdant", "jubilee"):
            tile = "settingsThemeButton_" + theme
            click(tile)
            assert bridge.appearanceTheme == theme and item(tile).property("selected")
            assert item("settingsThemePreview_" + theme).height() >= 48
            # A swatch, the background and its label must never disagree.
            preview = item("settingsThemeBeam_" + theme).childItems()[0]
            palette = tuple(preview.property("beamPalette").toVariant())
            assert len(palette) == 5
            assert tuple(item("livingField").property("resolvedPalette").toVariant()) == palette
            assert item("settingsLightingPalette").property("note") == item(tile).property("text")
            ramps.add(palette)
        assert len(ramps) == 4
        click("settingsDensity_compact")
        assert bridge.density == "compact"
        click("settingsDensity_airy")
        assert bridge.density == "airy"

        # Entering through the provider dialog must reveal the password input
        # below a stacked provider card, even when the previous tab was Style.
        menu.focusCredentials()
        sync()
        credential = item("settingsCredentialField")
        assert menu.property("section") == 2 and credential.hasActiveFocus()
        top = credential.mapToItem(view, QPointF(0, 0)).y()
        assert 0 <= top <= view.height() - credential.height(), (top, view.height(), credential.height())
        assert credential.property("readOnly")
        assert not item("settingsSaveCredentialsButton").isEnabled()
        assert not item("settingsTlsCheck").isEnabled()

        window.resize(1540, 980)
        bridge.setLanguage("en")
        sync()
        item("settingsTab_2").forceActiveFocus()
        key(Qt.Key_Left)
        assert menu.property("section") == 1 and item("settingsTab_1").hasActiveFocus()
        original = item("settingsLevel_intensity").property("value")
        click("settingsQuality_eco")
        assert item("settingsQuality_eco").property("selected")
        item("settingsLevel_intensity").forceActiveFocus()
        key(Qt.Key_Left)
        assert item("settingsLevel_intensity").property("value") == original - 1
        click("settingsLightMotion")
        assert not item("settingsLightMotion").property("checked")
        # A still background is not a request to disable button feedback.
        bridge.setMotionEnabled(True)
        sync()
        assert window.property("shellMotion") and not window.property("graphicsMoving")
        assert not item("settingsLevel_speed").isEnabled()
        bridge.setMotionEnabled(False)
        sync()
        click("settingsRendererDetails")
        assert item("settingsRendererStatus").property("text") == window.property("graphicsRenderer")
        assert item("settingsNativeBudget").isVisible()
        safety_position = item("safeGraphicsPreference").mapToScene(QPointF())
        click("safeGraphicsPreference")
        assert window.property("safeGraphics")
        assert item("safeGraphicsPreference").mapToScene(QPointF()) == safety_position
        assert not item("settingsLevel_speed").isEnabled()
        assert not item("settingsQuality_high").isEnabled()
        assert not item("settingsNativeBudget").isVisible()
        assert item("settingsRendererStatus").property("text") == window.property("graphicsRenderer")
        # Safe graphics keeps the palette and allows the still waves to be
        # dimmed or removed, without waking either accelerated renderer.
        intensity = item("settingsLevel_intensity")
        assert intensity.isEnabled()
        intensity.forceActiveFocus()
        key(Qt.Key_End)
        assert intensity.property("value") == 100
        key(Qt.Key_Home)
        assert intensity.property("value") == 0
        assert not item("prismSeamLoader").property("active")
        assert not window.property("graphicsMoving")
        click("settingsLightingReset")
        assert item("settingsLevel_intensity").property("value") == original
        assert item("prismSeamLoader").property("active")
        assert window.property("safeGraphics") and not item("settingsLightMotion").property("checked")
        assert not bridge.motionEnabled
        click("safeGraphicsPreference")
        assert not window.property("safeGraphics")

        item("settingsTab_1").forceActiveFocus()
        key(Qt.Key_End)
        assert menu.property("section") == 3
        previous = bridge.goalMaxCycles
        click("goalCyclesIncrementButton")
        assert bridge.goalMaxCycles == previous + 1
        click("goalCyclesDecrementButton")
        assert bridge.goalMaxCycles == previous
        item("settingsTab_3").forceActiveFocus()
        key(Qt.Key_Home)
        assert menu.property("section") == 0 and item("settingsTab_0").hasActiveFocus()
        assert not (repo / ".env").exists() and not (Path.home() / ".env").exists()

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


if __name__ == "__main__":
    _launch()
