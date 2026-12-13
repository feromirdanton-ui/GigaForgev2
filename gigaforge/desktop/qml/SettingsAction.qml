pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls

Button {
    id: control
    required property var host
    required property ThemeTokens tokens
    property bool selected: false
    property bool prominent: false
    property color accent: tokens.primaryInk
    // Tabs sit directly on the moving field; their selected tint alone
    // cannot shield small text. Actions on a card already have a plate.
    property bool shield: false
    readonly property bool animate: host && !host.safeGraphics && bridge.motionEnabled
    readonly property color tint: Qt.rgba(accent.r, accent.g, accent.b, tokens.light ? 0.10 : 0.14)
    hoverEnabled: true
    implicitWidth: caption.implicitWidth + 26
    implicitHeight: Math.max(38, caption.implicitHeight + 12)
    padding: 0
    Accessible.selected: selected
    Accessible.name: text
    Keys.onReturnPressed: click()
    Keys.onEnterPressed: click()
    scale: down && animate ? 0.97 : 1
    Behavior on scale {
        enabled: control.animate
        NumberAnimation { duration: 105; easing.type: Easing.OutCubic }
    }
    background: Rectangle {
        radius: control.tokens.radiusControl
        readonly property color fill: !control.enabled ? control.tokens.surface
             : control.prominent ? (control.tokens.light ? control.tokens.primaryDeep : control.tokens.primary)
             : control.selected || control.down ? control.tint
             : control.hovered ? control.tokens.surface3 : control.tokens.surface2
        color: control.shield ? Qt.tint(control.tokens.readingMiddle, fill) : fill
        border.color: control.visualFocus ? control.tokens.ink
                    : control.selected || control.hovered ? control.accent : control.tokens.line
        border.width: control.visualFocus ? 2 : 1
        Behavior on color {
            enabled: control.animate
            ColorAnimation { duration: 115 }
        }
    }
    contentItem: Text {
        id: caption
        text: control.text
        textFormat: Text.PlainText
        font: control.font
        color: !control.enabled ? control.tokens.ink3
             : control.prominent ? control.tokens.actionInk
             : control.selected ? (control.tokens.light ? Qt.darker(control.accent, 1.15) : control.accent) : control.tokens.ink
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
    }
    font.family: tokens.text
    font.weight: Font.DemiBold
    font.pixelSize: Math.round(11 * host.textScale)
}
