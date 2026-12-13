pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls

// The same material and static ribbon as the workspace this swatch selects.
Button {
    id: tile
    required property var host
    required property ThemeTokens tokens
    required property string theme
    property int previewHeight: 86
    readonly property bool selected: bridge.appearanceTheme === theme
    readonly property bool animate: bridge.motionEnabled && !host.safeGraphics
    objectName: "settingsThemeButton_" + theme
    implicitHeight: previewHeight + 44
    padding: 6
    hoverEnabled: true
    Accessible.name: text
    Accessible.selected: selected
    onClicked: bridge.setAppearanceTheme(theme)
    Keys.onReturnPressed: click()
    Keys.onEnterPressed: click()
    scale: down && animate ? 0.966 : hovered && animate ? 1.012 : 1
    Behavior on scale {
        enabled: tile.animate
        NumberAnimation { duration: 135; easing.type: Easing.OutCubic }
    }

    ThemeTokens {
        id: sample
        themeName: tile.theme
    }

    background: Rectangle {
        radius: tile.tokens.radiusInner
        color: tile.selected ? tile.tokens.primaryTint : tile.hovered ? tile.tokens.surface3 : tile.tokens.surface2
        border.color: tile.visualFocus ? tile.tokens.ink
            : tile.selected ? tile.tokens.primaryInk : tile.hovered ? tile.tokens.controlLine : tile.tokens.line
        border.width: tile.visualFocus || tile.selected ? 2 : 1
        Behavior on color { enabled: tile.animate; ColorAnimation { duration: 130 } }
    }
    contentItem: Item {
        Rectangle {
            id: preview
            objectName: "settingsThemePreview_" + tile.theme
            width: parent.width
            height: tile.previewHeight
            radius: Math.max(6, tile.tokens.radiusInner - 4)
            color: sample.field
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0; color: Qt.tint(sample.field, sample.primaryTint) }
                GradientStop { position: 0.5; color: sample.field2 }
                GradientStop { position: 1; color: Qt.tint(sample.field, Qt.rgba(sample.rimEnd.r, sample.rimEnd.g, sample.rimEnd.b, 0.2)) }
            }
            Loader {
                objectName: "settingsThemeBeam_" + tile.theme
                anchors.fill: parent
                anchors.margins: 2
                active: tile.visible
                sourceComponent: PrismSeam {
                    beamPalette: sample.beamPalette
                    phase: 0
                    intensity: 1.15
                }
            }
            Rectangle {
                x: 8; y: 8
                width: Math.round(parent.width * 0.23)
                height: parent.height - 16
                radius: 5
                color: sample.rail
                border.color: sample.lineStrong
                Column {
                    anchors.fill: parent
                    anchors.margins: 5
                    spacing: 5
                    Rectangle { width: parent.width; height: 5; radius: 2; color: sample.primary }
                    Rectangle { width: parent.width * 0.67; height: 3; radius: 1; color: sample.ink3; opacity: 0.6 }
                    Rectangle { width: parent.width * 0.83; height: 3; radius: 1; color: sample.ink3; opacity: 0.45 }
                }
            }
            Rectangle {
                anchors.right: parent.right
                anchors.bottom: parent.bottom
                anchors.margins: 8
                width: parent.width * 0.55
                height: Math.round(parent.height * 0.32)
                radius: 5
                color: sample.surface3
                border.color: sample.lineStrong
                Rectangle {
                    anchors.verticalCenter: parent.verticalCenter
                    anchors.left: parent.left
                    anchors.leftMargin: 7
                    width: parent.width * 0.5; height: 3; radius: 1
                    color: sample.ink2; opacity: 0.8
                }
                Rectangle {
                    anchors.verticalCenter: parent.verticalCenter
                    anchors.right: parent.right
                    anchors.rightMargin: 6
                    width: 9; height: 9; radius: 5; color: sample.primary
                }
            }
        }
        Text {
            anchors.top: preview.bottom
            anchors.bottom: parent.bottom
            anchors.left: parent.left
            anchors.leftMargin: 5
            anchors.right: tick.left
            anchors.rightMargin: 3
            verticalAlignment: Text.AlignVCenter
            text: tile.text
            textFormat: Text.PlainText
            color: tile.selected ? (tile.tokens.light ? tile.tokens.primaryDeep : tile.tokens.primaryInk) : tile.tokens.ink
            font.family: tile.tokens.text
            font.pixelSize: Math.round(11.5 * tile.host.textScale)
            font.weight: Font.DemiBold
            elide: Text.ElideRight
        }
        Rectangle {
            id: tick
            anchors.top: preview.bottom
            anchors.topMargin: 8
            anchors.right: parent.right
            anchors.rightMargin: 5
            width: 16; height: 16; radius: 8
            color: tile.selected ? tile.tokens.primary : "transparent"
            border.color: tile.selected ? tile.tokens.primary : tile.tokens.ink3
            Text {
                anchors.centerIn: parent
                text: "✓"
                visible: tile.selected
                font.pixelSize: 12
                font.bold: true
                color: tile.tokens.actionInk
                Accessible.ignored: true
            }
        }
    }
}
