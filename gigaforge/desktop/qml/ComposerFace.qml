import QtQuick
import QtQuick.Controls

// The painted surface moves, not the hit area or the label. A quick tap
// starts compressed and eases back; no idle animation or offscreen layer.
Rectangle {
    id: face
    required property Button control
    required property ThemeTokens tokens
    required property color accent
    required property bool motionEnabled
    property bool selected: false
    property bool outlined: false

    property real pressure: control.down ? 1 : control.hovered ? 0.48 : 0
    Behavior on pressure {
        enabled: face.motionEnabled && face.visible && targetValue !== 1
        NumberAnimation { duration: 155; easing.type: Easing.OutCubic }
    }
    readonly property real tint: (selected ? 0.16 : outlined ? 0.045 : 0) + pressure * 0.105
    readonly property color edge: Qt.rgba(accent.r, accent.g, accent.b,
                                         selected ? 0.84 : (outlined ? 0.27 : 0) + pressure * 0.52)
    scale: !motionEnabled ? 1 : control.down ? 0.95 : control.hovered ? 1.025 : 1
    Behavior on scale {
        enabled: face.motionEnabled && face.visible && targetValue >= 1
        NumberAnimation { duration: 165; easing.type: Easing.OutCubic }
    }
    radius: tokens.radiusControl + 2
    border.width: control.visualFocus ? 2 : 1
    border.color: control.visualFocus ? tokens.ink : edge
    gradient: Gradient {
        GradientStop {
            position: 0
            color: Qt.rgba(face.accent.r, face.accent.g, face.accent.b, face.tint * 1.36)
        }
        GradientStop {
            position: 1
            color: Qt.rgba(face.accent.r, face.accent.g, face.accent.b, face.tint * 0.55)
        }
    }
    Rectangle {
        anchors.top: parent.top
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.topMargin: 2
        width: Math.max(0, parent.width - 22)
        height: 1
        color: face.tokens.glassHighlight
        visible: face.selected
    }
}
