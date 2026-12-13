import QtQuick
import QtQuick.Shapes

// Local 24-unit strokes, not symbol-font glyphs or raster textures. Scale
// the whole view box so a narrow control never distorts an icon's aspect.
Item {
    id: glyph
    required property string kind
    required property color ink
    implicitWidth: 24
    implicitHeight: 24
    Accessible.ignored: true

    Shape {
        anchors.centerIn: parent
        width: 24
        height: 24
        scale: Math.min(glyph.width, glyph.height) / 24
        ShapePath {
            strokeColor: glyph.ink
            fillColor: "transparent"
            strokeWidth: 1.85
            capStyle: ShapePath.RoundCap
            joinStyle: ShapePath.RoundJoin
            PathSvg {
                path: {
                    switch (glyph.kind) {
                    case "chat":
                        return "M6 3H18Q22 3 22 7V14Q22 18 18 18H10L5 22V18Q2 17 2 14V7Q2 3 6 3Z M7 9H17 M7 13H13"
                    case "agent":
                        return "M12 2V6 M9 2H15 M6 6H18Q21 6 21 9V17Q21 20 18 20H6Q3 20 3 17V9Q3 6 6 6Z M1 12V15 M23 12V15 M8 11V13 M16 11V13 M10 16H14"
                    case "goal":
                        return "M21.5 11A9.5 9.5 0 1 1 13 2.5 M17.5 12A5.5 5.5 0 1 1 12 6.5 M12 12L17 7 M17 7V4L20 1V4H23L20 7Z"
                    case "attach":
                        return "M20.5 10.5L11.2 19.8A5.7 5.7 0 0 1 3.1 11.7L12 2.8A4 4 0 0 1 17.7 8.5L8.9 17.3A2.1 2.1 0 0 1 5.9 14.3L14.2 6"
                    case "subagents":
                        return "M12.5 7.5A3.5 3.5 0 1 1 5.5 7.5A3.5 3.5 0 1 1 12.5 7.5Z M2 20V18Q2 14 6 14H12Q16 14 16 18V20 M16 4.5A3.3 3.3 0 0 1 16 11 M18 14Q22 14.5 22 18V20"
                    case "history":
                        return "M2 5V10H7 M2.5 10A9.5 9.5 0 1 1 3 16 M12 6V12L16 14"
                    case "send":
                        return "M12 20V4 M4.5 11.5L12 4L19.5 11.5"
                    default:
                        return ""
                    }
                }
            }
        }
    }
}
