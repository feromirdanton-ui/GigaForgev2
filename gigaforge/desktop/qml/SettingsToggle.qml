pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls

// The entire labelled row is a target. Dragging, Space and checked state
// remain the native Switch's responsibility, including accessibility.
Switch {
    id: control
    required property var host
    required property ThemeTokens tokens
    readonly property bool animate: host && !host.safeGraphics && bridge.motionEnabled
    implicitHeight: Math.max(38, caption.implicitHeight + 8)
    leftPadding: 0
    rightPadding: indicator.width + 12
    topPadding: 4
    bottomPadding: 4
    hoverEnabled: true
    Accessible.name: text
    contentItem: Text {
        id: caption
        text: control.text
        textFormat: Text.PlainText
        color: control.enabled ? control.tokens.ink : control.tokens.ink3
        font.family: control.tokens.text
        font.pixelSize: Math.round(12 * control.host.textScale)
        font.weight: Font.Medium
        wrapMode: Text.Wrap
        verticalAlignment: Text.AlignVCenter
    }
    indicator: Rectangle {
        id: rail
        implicitWidth: 46
        implicitHeight: 26
        x: control.width - width - 2
        y: Math.round((control.height - height) / 2)
        radius: height / 2
        color: !control.enabled ? control.tokens.surface2
            : control.checked ? control.tokens.primary : control.tokens.field2
        border.width: control.visualFocus ? 2 : 1
        border.color: control.visualFocus ? control.tokens.ink
            : control.hovered && control.enabled ? control.tokens.primaryInk : control.tokens.lineStrong
        Behavior on color {
            enabled: control.animate
            ColorAnimation { duration: 120 }
        }
        Rectangle {
            width: 18; height: 18; radius: 9
            y: 4
            x: 4 + Math.round((rail.width - width - 8) * control.visualPosition)
            color: control.enabled && control.checked ? control.tokens.actionInk : control.tokens.ink3
            Behavior on x {
                enabled: control.animate && !control.pressed
                NumberAnimation { duration: 140; easing.type: Easing.OutCubic }
            }
        }
    }
}
