pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// The same optical surface and rhythm across the four settings sections.
// Only its content determines minimum height; a grid may stretch the glass.
Item {
    id: group
    required property var host
    required property ThemeTokens tokens
    required property string title
    property string note: ""
    property color accent: tokens.primaryInk
    default property alias controls: body.data
    readonly property int inset: Math.round((width < 400 ? 16 : 20) * host.densityScale)
    implicitHeight: body.implicitHeight + 2 * inset

    GlassCard {
        anchors.fill: parent
        glass: true
        materialRole: "settings"
        glassTint: group.tokens.glassBottom
        inset: group.inset

        ColumnLayout {
            id: body
            width: parent.width
            spacing: Math.round(12 * group.host.densityScale)
            RowLayout {
                Layout.fillWidth: true
                spacing: 10
                Rectangle {
                    implicitWidth: 4
                    implicitHeight: 18
                    radius: 2
                    color: group.accent
                }
                Text {
                    text: group.title
                    textFormat: Text.PlainText
                    font.family: group.tokens.display
                    font.pixelSize: Math.round(14 * group.host.textScale)
                    font.weight: Font.DemiBold
                    color: group.tokens.ink
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                }
                Text {
                    visible: !!group.note
                    text: group.note
                    textFormat: Text.PlainText
                    font.family: group.tokens.mono
                    font.pixelSize: Math.round(10.5 * group.host.textScale)
                    color: group.accent
                    Layout.maximumWidth: group.width * 0.42
                    elide: Text.ElideRight
                }
            }
        }
    }
}
