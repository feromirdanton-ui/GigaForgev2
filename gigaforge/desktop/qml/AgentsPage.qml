import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "photonic/anatomy.js" as Anatomy

Item {
    id: root
    property var host
    property alias filterText: agentSearch.text
    function focusSearch() {
        agentSearch.forceActiveFocus(Qt.ShortcutFocusReason)
        agentSearch.selectAll()
    }
    readonly property var filteredAgents: bridge.agents.filter(function(row) {
        const query = agentSearch.text.trim().toLowerCase()
        return !query || [row.name, row.role, row.roleRu, row.group, row.stage].join(" ").toLowerCase().indexOf(query) >= 0
    })

    ThemeTokens {
        id: themeTokens
        themeName: bridge.appearanceTheme
        light: bridge.isLightTheme
        compact: bridge.density === "compact"
        motion: bridge.motionEnabled
    }

    GlassCard {
        materialRole: "agents"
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
                    text: root.filteredAgents.length + " / " + bridge.agents.length
                    color: themeTokens.graphite
                    font.family: themeTokens.mono
                    font.pixelSize: Math.round(9.5 * root.host.textScale)
                    Layout.leftMargin: 10 * root.host.densityScale
                }
            }
            TextField {
                id: agentSearch
                objectName: "geniusAgentSearch"
                Accessible.name: root.host.tr("Фильтр по имени или роли", "Filter by name or role")
                Layout.fillWidth: true
                Layout.leftMargin: 16
                Layout.rightMargin: 16
                Layout.bottomMargin: 8
                placeholderText: root.host.tr("Фильтр по имени или роли…", "Filter by name or role…")
                color: themeTokens.ink
                placeholderTextColor: themeTokens.ink3
                selectByMouse: true
                background: Rectangle { radius: themeTokens.radiusControl; color: themeTokens.surface; border.color: agentSearch.activeFocus ? themeTokens.primary : themeTokens.controlLine }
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
                model: root.filteredAgents
                ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                Text {
                    anchors.centerIn: parent
                    visible: root.filteredAgents.length === 0
                    text: root.host.tr("Нет подходящих агентов", "No matching agents")
                    color: themeTokens.ink3
                    font.pixelSize: Math.round(12 * root.host.textScale)
                }
                delegate: Item {
                    id: roleRow
                    required property var modelData
                    readonly property var identity: Anatomy.agentIdentity(modelData)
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
                            border.color: root.host.sculptedAnatomy ? Qt.color(roleRow.identity.color) : themeTokens.ruleStrong
                            border.width: 1
                            AgentGlyph {
                                anchors.fill: parent
                                anchors.margins: 2
                                visible: root.host.sculptedAnatomy === true
                                agent: roleRow.modelData
                            }
                            Text {
                                visible: root.host.sculptedAnatomy !== true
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
