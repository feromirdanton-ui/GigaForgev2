import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: root
    property var host

    ThemeTokens {
        id: themeTokens
        themeName: bridge.appearanceTheme
        light: bridge.isLightTheme
        compact: bridge.density === "compact"
        motion: bridge.motionEnabled
    }

    GlassCard {
        anchors.fill: parent
        inset: 0
        ColumnLayout {
            anchors.fill: parent
            spacing: 0 * root.host.densityScale

            RowLayout {
                Layout.fillWidth: true
                Layout.margins: 16
                Text {
                    text:root.host.tr("Роли", "Roles")
                    color: themeTokens.mist
                    font.family: themeTokens.display
                    font.pixelSize: Math.round(10 * root.host.textScale)
                    font.bold: true
                    font.letterSpacing: 1.6
                    font.capitalization: Font.AllUppercase
                }
                Item { Layout.fillWidth: true }
                Text {
                    text: root.host.tr("имя · назначение · состояние", "name · role · status")
                    color: themeTokens.mist
                    font.family: themeTokens.mono
                    font.pixelSize: Math.round(9 * root.host.textScale)
                }
                Text {
                    text: bridge.agents.length
                    color: themeTokens.graphite
                    font.family: themeTokens.mono
                    font.pixelSize: Math.round(9.5 * root.host.textScale)
                    Layout.leftMargin: 10 * root.host.densityScale
                }
            }
            Rectangle {
                Layout.fillWidth: true
                height: 1
                color: themeTokens.rule
            }

            ListView {
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                spacing: 0 * root.host.densityScale
                model: bridge.agents
                delegate: Item {
                    required property var modelData
                    width: ListView.view.width
                    height: 38

                    Rectangle {
                        anchors.fill: parent
                        color: roleHover.hovered ? themeTokens.paper : "transparent"
                    }
                    Rectangle {
                        anchors.left: parent.left
                        anchors.right: parent.right
                        anchors.bottom: parent.bottom
                        height: 1
                        color: themeTokens.rule
                    }
                    HoverHandler { id: roleHover }

                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 16
                        anchors.rightMargin: 16
                        spacing: 10 * root.host.densityScale

                        Rectangle {
                            width: 18
                            height: 18
                            radius: 1
                            color: "transparent"
                            border.color: themeTokens.ruleStrong
                            border.width: 1
                            Text {
                                anchors.centerIn: parent
                                text: String(modelData.name || "?").slice(0, 1).toUpperCase()
                                color: themeTokens.graphite
                                font.family: themeTokens.display
                                font.pixelSize: Math.round(9 * root.host.textScale)
                                font.bold: true
                            }
                        }
                        Text {
                            text: modelData.name
                            color: themeTokens.ink
                            font.pixelSize: Math.round(12 * root.host.textScale)
                            Layout.preferredWidth: 128
                            elide: Text.ElideRight
                        }
                        Text {
                            text: root.host.agentRoleLabel(modelData)
                            color: themeTokens.graphite
                            font.pixelSize: Math.round(10.5 * root.host.textScale)
                            elide: Text.ElideRight
                            Layout.fillWidth: true
                        }
                        Text {
                            text: root.host.agentStatusLabel(modelData.status)
                            color: modelData.statusColor
                            font.family: themeTokens.mono
                            font.pixelSize: Math.round(9.5 * root.host.textScale)
                            Layout.preferredWidth: 96
                            horizontalAlignment: Text.AlignRight
                            elide: Text.ElideRight
                        }
                    }
                }
            }
        }
    }
}
