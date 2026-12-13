"""Count native silk samples and compare every vertex to a trusted local checkout.

    # Example baseline for the Wave 11 optimization, from the repository root:
    git worktree add --detach ../gf-before 7cec0101e5f38cb6bbd0c8ceb675aa1c1cecd712
    python -I scripts/benchmark_silk.py ../gf-before

This executes native QML from both trees. No provider, WebEngine, rasterization
or timing: the result is work in one eight-strip pass, not frame rate.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
_APP = None

# Test-only method inserted into an in-memory copy of LivingField. Intercept
# moveTo and lineTo, not the sampled lanes: order and repeated points matter.
_PROBE = """
    property int sampleCount: 0
    function probe(mode) {
        width = 1024; height = 740; active = false; themeName = "jubilee"
        visualSettings = {renderer:"canvas", quality:"balanced"}
        phase = 2.14
        pointerStrength = mode === 0 ? 0 : .87
        pointerX = .76; pointerY = .156
        interactions = mode === 2 ? [{x:758,y:135,radius:118,life:.95,boost:1}] : []
        const cv = canvasField
        cv.frameFocus = mode === 3 ? {centerX:650,centerY:108,radius:145} : null
        const points = []
        const ctx = {
            beginPath() {}, closePath() {}, fill() {}, stroke() {},
            moveTo(x, y) { points.push([x, y]) },
            lineTo(x, y) { points.push([x, y]) }
        }
        sampleCount = 0
        const start = width * .46
        if (cv.liquidSilkBands) {
            cv.liquidSilkBands(ctx, cv.flowFrame(), start, width, 112, 51, -4, 8, null)
        } else {
            for (let b = -4; b < 4; ++b)
                cv.liquidSilkBand(ctx, start, width, 112, 51, b * cv.height * .008,
                    (b + 1) * cv.height * .008, b * .12, (b + 1) * .12, null)
        }
        return JSON.stringify({points, samples: sampleCount})
    }
"""


def sample(root: Path) -> list[dict]:
    global _APP

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ.setdefault("QT_QUICK_BACKEND", "software")
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlComponent, QQmlEngine
    from PySide6.QtQuick import QQuickItem

    _APP = QGuiApplication.instance() or QGuiApplication([])
    path = root / "gigaforge" / "desktop" / "qml" / "LivingField.qml"
    source = path.read_text(encoding="utf-8")
    start = source.index("{", source.index("function flowY(")) + 1
    source = source[:start] + "\n ++root.sampleCount;\n" + source[start:]
    source = source[:source.rindex("}")] + _PROBE + "}\n"
    engine = QQmlEngine()
    component = QQmlComponent(engine)
    component.setData(source.encode(), QUrl.fromLocalFile(str(path)))
    if not component.isReady():
        raise RuntimeError(component.errorString())
    field = component.create()
    if not isinstance(field, QQuickItem):
        raise RuntimeError(component.errorString())
    return [json.loads(field.probe(mode)) for mode in range(4)]


def compare(before: Path) -> None:
    old, new = sample(before), sample(ROOT)
    for mode, a, b in zip(("idle", "pointer", "click", "focus"), old, new):
        if a["points"] != b["points"] or not b["points"]:
            raise ValueError(f"{mode}: vertices changed or missing")
        digest = hashlib.sha256(json.dumps(b["points"]).encode()).hexdigest()
        print(f"{mode}: {a['samples']} -> {b['samples']} samples; "
              f"{len(b['points'])} identical vertices; sha256 {digest}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python -I scripts/benchmark_silk.py <trusted-baseline-checkout>")
    compare(Path(sys.argv[1]).resolve())
