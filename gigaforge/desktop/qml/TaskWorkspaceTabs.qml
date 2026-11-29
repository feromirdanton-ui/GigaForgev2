import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: root
    objectName: "agentTaskWorkspaceTabs"
    property var host
    property bool networkToggleVisible: false
    signal activated(string key)

    readonly property string activeKey: root.host ? root.host.activeWorkspaceTab : "dialog"
    readonly property var tabs: [
        { key: "dialog", title: root.host.tr("Диалог", "Dialogue"), icon: "chat", visible: true },
        { key: "plan", title: root.host.tr("План", "Plan"), icon: "plan", visible: bridge.mode !== "chat" },
        { key: "code", title: root.host.tr("Код", "Code"), icon: "code", visible: true },
        { key: "results", title: root.host.tr("Результаты", "Results"), icon: "results",
          visible: bridge.mode !== "chat"
              && (bridge.running || bridge.lastSteps.length > 0 || root.host.contextLastTaskReport !== null) },
        { key: "artifacts", title: root.host.tr("Артефакты", "Artifacts"), icon: "artifact",
          visible: bridge.mode !== "chat" && (root.host.contextTaskArtifacts || []).length > 0 }
    ]

    ThemeTokens {
        id: themeTokens
        themeName: bridge.appearanceTheme
        light: bridge.isLightTheme
        compact: bridge.density === "compact"
        motion: bridge.motionEnabled
    }

    Rectangle {
        anchors.fill: parent
        radius: themeTokens.radiusPill
        gradient: Gradient {
            GradientStop { position: 0; color: themeTokens.glassTop }
            GradientStop { position: 1; color: themeTokens.surface }
        }
        border.color: themeTokens.lineSoft

        RowLayout {
            anchors.fill: parent
            anchors.margins: 3 * root.host.densityScale
            spacing: 3 * root.host.densityScale

            Repeater {
                model: root.tabs
                delegate: Button {
                    required property var modelData
                    objectName: "workspaceTab_" + modelData.key
                    visible: modelData.visible
                    Layout.fillWidth: true
                    Layout.preferredHeight: 30 * root.host.densityScale
                    Accessible.name: modelData.title
                    ToolTip.visible: hovered && root.width < 720
                    ToolTip.text: modelData.title
                    onClicked: root.activated(modelData.key)

                    background: Rectangle {
                        radius: themeTokens.radiusPill
                        color: root.activeKey === modelData.key
                            ? themeTokens.aquaTint : parent.hovered ? themeTokens.surface2 : "transparent"
                        border.color: root.activeKey === modelData.key
                            ? themeTokens.lineStrong : "transparent"
                        Behavior on color {
                            ColorAnimation { duration: bridge.motionEnabled ? 150 : 0 }
                        }
                        Behavior on border.color {
                            ColorAnimation { duration: bridge.motionEnabled ? 150 : 0 }
                        }
                    }

                    contentItem: RowLayout {
                        spacing: 5 * root.host.densityScale
                        SmartIcon {
                            Layout.preferredWidth: 17 * root.host.densityScale
                            Layout.preferredHeight: 17 * root.host.densityScale
                            kind: modelData.icon
                            accent: root.activeKey === modelData.key
                                ? themeTokens.aquaInk : themeTokens.ink3
                            selected: root.activeKey === modelData.key
                            ring: "transparent"
                        }
                        Text {
                            text: modelData.title
                            color: root.activeKey === modelData.key ? themeTokens.ink : themeTokens.ink2
                            font.family: themeTokens.text
                            font.pixelSize: Math.round(8.5 * root.host.textScale)
                            font.bold: root.activeKey === modelData.key
                            elide: Text.ElideRight
                            Layout.fillWidth: true
                        }
                    }
                }
            }

            Button {
                objectName: "agentNetworkVisibilityButton"
                visible: root.networkToggleVisible
                Layout.preferredWidth: visible ? 104 * root.host.densityScale : 0
                Layout.preferredHeight: 30 * root.host.densityScale
                Accessible.name: bridge.agentNetworkPanelVisible
                    ? root.host.tr("Скрыть граф агентов", "Hide agent graph")
                    : root.host.tr("Показать граф агентов", "Show agent graph")
                ToolTip.visible: hovered
                ToolTip.delay: 350
                ToolTip.text: Accessible.name
                onClicked: bridge.setAgentNetworkPanelVisible(!bridge.agentNetworkPanelVisible)

                background: Rectangle {
                    radius: themeTokens.radiusPill
                    color: bridge.agentNetworkPanelVisible
                        ? themeTokens.aquaTint
                        : parent.hovered ? themeTokens.surface2 : "transparent"
                    border.color: bridge.agentNetworkPanelVisible
                        ? themeTokens.lineStrong : themeTokens.lineSoft
                    Behavior on color {
                        ColorAnimation { duration: bridge.motionEnabled ? 150 : 0 }
                    }
                }

                contentItem: RowLayout {
                    spacing: 5 * root.host.densityScale
                    SmartIcon {
                        Layout.preferredWidth: 16 * root.host.densityScale
                        Layout.preferredHeight: 16 * root.host.densityScale
                        kind: "subagents"
                        accent: bridge.agentNetworkPanelVisible
                            ? themeTokens.aqua : themeTokens.ink3
                        selected: bridge.agentNetworkPanelVisible
                        ring: "transparent"
                    }
                    Text {
                        text: bridge.agentNetworkPanelVisible
                            ? root.host.tr("Скрыть", "Hide")
                            : root.host.tr("Граф", "Graph")
                        color: bridge.agentNetworkPanelVisible ? themeTokens.ink : themeTokens.ink2
                        font.family: themeTokens.text
                        font.pixelSize: Math.round(8 * root.host.textScale)
                        font.bold: bridge.agentNetworkPanelVisible
                        elide: Text.ElideRight
                        Layout.fillWidth: true
                    }
                }
            }
        }
    }
}
