import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: root

    property string mode: "chat"
    property string language: "ru"
    property real textScale: 1
    property real densityScale: 1
    property string objectNamePrefix: "modeSelector_"
    signal modeSelected(string value)

    implicitWidth: 156 * densityScale
    implicitHeight: 34 * densityScale

    readonly property var modes: [
        {
            key: "chat", ru: "Чат", en: "Chat", icon: "chat",
            detailRu: "Обычный диалог", detailEn: "Conversation with GigaChat"
        },
        {
            key: "agent", ru: "Агент", en: "Agent", icon: "subagents",
            detailRu: "Одна задача с проверкой", detailEn: "One task with verification"
        },
        {
            key: "goal", ru: "Цель", en: "Goal", icon: "target",
            detailRu: "Долгий цикл до результата", detailEn: "Long-running cycle to completion"
        }
    ]

    ThemeTokens {
        id: themeTokens
        themeName: bridge.appearanceTheme
        light: bridge.isLightTheme
        compact: bridge.density === "compact"
    }

    RowLayout {
        anchors.fill: parent
        spacing: 2 * root.densityScale

        Repeater {
            model: root.modes

            delegate: Button {
                id: modeButton
                required property var modelData
                required property int index
                objectName: root.objectNamePrefix + modelData.key
                Layout.fillWidth: true
                Layout.minimumWidth: 0
                Layout.fillHeight: true
                leftPadding: 3 * root.densityScale
                rightPadding: 3 * root.densityScale
                topPadding: 2
                bottomPadding: 2
                enabled: root.enabled && !bridge.running
                readonly property color modeAccent: modelData.key === "chat"
                    ? themeTokens.aqua : modelData.key === "agent"
                        ? themeTokens.cobalt : themeTokens.mint
                Accessible.name: (root.language === "en" ? modelData.en : modelData.ru)
                    + ". " + (root.language === "en" ? modelData.detailEn : modelData.detailRu)
                ToolTip.visible: hovered
                ToolTip.text: (root.language === "en" ? modelData.en : modelData.ru)
                    + " · " + (root.language === "en" ? modelData.detailEn : modelData.detailRu)
                onClicked: root.modeSelected(modelData.key)

                background: Rectangle {
                    radius: themeTokens.radiusPill
                    color: root.mode === modelData.key
                        ? Qt.rgba(modeButton.modeAccent.r, modeButton.modeAccent.g,
                            modeButton.modeAccent.b, 0.16)
                        : parent.hovered ? themeTokens.surface2 : "transparent"
                    border.color: root.mode === modelData.key
                        ? modeButton.modeAccent
                        : parent.activeFocus ? themeTokens.lineStrong : "transparent"
                    border.width: root.mode === modelData.key || parent.activeFocus ? 1 : 0
                }

                contentItem: RowLayout {
                    spacing: 2 * root.densityScale
                    SmartIcon {
                        Layout.preferredWidth: 14 * root.densityScale
                        Layout.preferredHeight: 14 * root.densityScale
                        kind: modelData.icon
                        accent: root.mode === modelData.key ? modeButton.modeAccent : themeTokens.ink3
                        selected: root.mode === modelData.key
                        ring: "transparent"
                    }
                    Text {
                        text: root.language === "en" ? modelData.en : modelData.ru
                        color: root.mode === modelData.key ? modeButton.modeAccent : themeTokens.ink2
                        font.family: themeTokens.text
                        font.pixelSize: Math.round(9.5 * root.textScale)
                        font.bold: root.mode === modelData.key
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                        elide: Text.ElideRight
                        Layout.fillWidth: true
                    }
                }
            }
        }
    }

    function tr(ru, en) {
        return root.language === "en" ? en : ru
    }
}
