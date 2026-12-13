pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Shapes

// A single bundle for the rail, the composer gap and the empty chat. The
// 1024 × 96 paths are immutable at runtime; only the item transforms breathe.
// No Canvas, texture layer, shader effect or clock is needed in recovery mode.
Item {
    id: root
    objectName: "prismSeam"
    required property real phase
    required property real intensity
    property bool vertical: false
    property var beamPalette: []
    property color startInk: "#76FFF0"
    property color endInk: "#9E9BFF"
    readonly property bool slim: (vertical ? width : height) < 26
    enabled: false
    clip: true
    Accessible.ignored: true

    function ink(u, alpha) {
        const stops = beamPalette.length >= 2 ? beamPalette : [startInk, endInk]
        const color = Qt.color(String(stops[Math.round(u * (stops.length - 1))]))
        return Qt.rgba(color.r, color.g, color.b, alpha)
    }

    // Follow two shared waists, letting the outside fibres fan out at the
    // crests. Close the return path at both tips for a true tapered edge.
    function fibre(lane, weight) {
        const a = 38 + 46 * lane
        const b = 8 - 24 * lane
        const c = 73 + 22 * lane
        const d = 94 - 34 * lane
        const e = 10 + 37 * lane
        const f = 18 - 24 * lane
        return "M0 78 C136 " + (a - weight) + " 240 " + (b - weight)
            + " 405 " + (44 - weight) + " C543 " + (c - weight) + " 601 "
            + (d - weight) + " 723 " + (52 - weight) + " C835 " + (e - weight)
            + " 907 " + (f - weight) + " 1024 48 C907 " + (f + weight)
            + " 835 " + (e + weight) + " 723 " + (52 + weight)
            + " C601 " + (d + weight) + " 543 " + (c + weight)
            + " 405 " + (44 + weight) + " C240 " + (b + weight)
            + " 136 " + (a + weight) + " 0 78Z"
    }

    component Filaments: Shape {
        id: bundle
        required property string fibres
        width: 1024
        height: 96
        ShapePath {
            strokeWidth: -1
            fillRule: ShapePath.WindingFill
            fillGradient: LinearGradient {
                x1: 0; y1: 0; x2: 1024; y2: 0
                GradientStop { position: 0; color: root.ink(0, 0) }
                GradientStop { position: 0.14; color: root.ink(0, 0.85) }
                GradientStop { position: 0.31; color: root.ink(0.25, 1) }
                GradientStop { position: 0.55; color: root.ink(0.5, 0.84) }
                GradientStop { position: 0.72; color: root.ink(0.75, 1) }
                GradientStop { position: 0.87; color: root.ink(1, 0.78) }
                GradientStop { position: 1; color: root.ink(1, 0) }
            }
            PathSvg { path: bundle.fibres }
        }
    }

    Item {
        id: axis
        objectName: "prismAxis"
        x: root.vertical ? root.width : 0
        width: root.vertical ? root.height : root.width
        height: root.vertical ? root.width : root.height
        rotation: root.vertical ? 90 : 0
        transformOrigin: Item.TopLeft
        Item {
            width: 1024
            height: 96
            transform: Scale { xScale: axis.width / 1024; yScale: axis.height / 96 }
            Filaments {
                fibres: root.fibre(0, 15)
                opacity: root.intensity * 0.065
            }
            Filaments {
                fibres: root.fibre(0, 6)
                opacity: root.intensity * 0.12
            }
            Filaments {
                x: 18 * Math.sin(root.phase * 0.23)
                y: 3 * Math.sin(root.phase * 0.28)
                fibres: root.slim ? root.fibre(1, 3) + root.fibre(-1, 3)
                    : root.fibre(1, 0.76) + root.fibre(0.72, 0.62)
                        + root.fibre(-0.88, 0.76) + root.fibre(-1.3, 0.64)
                opacity: root.intensity * 0.51
            }
            Filaments {
                x: -12 * Math.sin(root.phase * 0.31)
                y: -3 * Math.sin(root.phase * 0.39)
                fibres: root.slim ? root.fibre(0, 4)
                    : root.fibre(-0.48, 0.83) + root.fibre(0.32, 0.8) + root.fibre(0, 1.24)
                opacity: root.intensity * (0.72 + Math.sin(root.phase * 0.35) * 0.06)
            }
        }
    }
}
