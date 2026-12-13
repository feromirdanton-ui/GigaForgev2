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
    readonly property bool canChangeMode: enabled && !bridge.running
    property bool motionEnabled: false
    readonly property int glyphSize: densityScale < 1 ? 22 : 24
    readonly property int labelSize: Math.round(11.5 * textScale)
    readonly property int expandedWidth: 3 * Math.ceil(glyphSize + 6 + longest.advanceWidth + 18) + 6
    // Keep the visual identities intact at every width, including 350 px
    // floating chats. Collapse the labels as a group rather than clipping.
    readonly property bool showLabels: width >= expandedWidth

    TextMetrics {
        id: longest
        text: root.language === "en" ? "Agent" : "Агент"
        font.family: themeTokens.text
        font.pixelSize: root.labelSize
        font.weight: Font.DemiBold
    }
    signal modeSelected(string value)

    Accessible.role: Accessible.Grouping
    Accessible.name: tr("Режим работы", "Work mode")

    function moveFocus(index) {
        const count = modeButtons.count
        if (!canChangeMode || count === 0)
            return
        const destination = modeButtons.itemAt((index + count) % count)
        if (destination)
            destination.forceActiveFocus(Qt.TabFocusReason)
    }

    implicitWidth: expandedWidth
    implicitHeight: densityScale < 1 ? 36 : 40

    readonly property var modes: [
        {
            key: "chat", ru: "Чат", en: "Chat", icon: "chat",
            detailRu: "Диалог и ответы на вопросы", detailEn: "Conversation and answers"
        },
        {
            key: "agent", ru: "Агент", en: "Agent", icon: "agent",
            detailRu: "Одна задача, с проверкой результата", detailEn: "One task with result verification"
        },
        {
            key: "goal", ru: "Цель", en: "Goal", icon: "goal",
            detailRu: "Работа в несколько циклов с заданными лимитами", detailEn: "Multi-cycle work within configured limits"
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
        spacing: 3

        Repeater {
            id: modeButtons
            model: root.modes

            delegate: Button {
                id: modeButton
                required property var modelData
                required property int index
                objectName: root.objectNamePrefix + modelData.key
                Layout.fillWidth: true
                Layout.minimumWidth: 0
                Layout.preferredWidth: 1
                Layout.fillHeight: true
                padding: 0
                hoverEnabled: true
                enabled: root.canChangeMode
                readonly property bool selectedMode: root.mode === modelData.key
                focusPolicy: selectedMode ? Qt.StrongFocus : Qt.ClickFocus
                readonly property color modeAccent: modelData.key === "chat"
                    ? themeTokens.primaryInk : modelData.key === "agent"
                        ? themeTokens.lilacInk : themeTokens.amberInk
                readonly property string modeLabel: root.language === "en" ? modelData.en : modelData.ru
                readonly property string modeDescription: root.language === "en" ? modelData.detailEn : modelData.detailRu
                Accessible.role: Accessible.RadioButton
                Accessible.name: modeLabel
                Accessible.description: modeDescription
                Accessible.checkable: true
                Accessible.checked: selectedMode
                ToolTip.visible: hovered || visualFocus
                ToolTip.delay: activeFocus ? 800 : 450
                ToolTip.text: modeLabel + " · " + modeDescription
                onClicked: if (!selectedMode) root.modeSelected(modelData.key)
                Keys.onPressed: function(event) {
                    if (event.modifiers & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier))
                        return
                    if (event.key === Qt.Key_Left || event.key === Qt.Key_Right) {
                        root.moveFocus(index + (event.key === Qt.Key_Left ? -1 : 1))
                    } else if (event.key === Qt.Key_Home) {
                        root.moveFocus(0)
                    } else if (event.key === Qt.Key_End) {
                        root.moveFocus(root.modes.length - 1)
                    } else if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) {
                        if (!event.isAutoRepeat && !selectedMode)
                            root.modeSelected(modelData.key)
                    } else {
                        return
                    }
                    event.accepted = true
                }

                background: ComposerFace {
                    control: modeButton
                    tokens: themeTokens
                    accent: modeButton.modeAccent
                    selected: modeButton.selectedMode
                    motionEnabled: root.motionEnabled
                }
                contentItem: Item {
                    Row {
                        anchors.centerIn: parent
                        spacing: 6
                        ComposerGlyph {
                            objectName: modeButton.objectName + "_glyph"
                            anchors.verticalCenter: parent.verticalCenter
                            width: root.glyphSize
                            height: width
                            kind: modeButton.modelData.icon
                            ink: modeButton.enabled ? modeButton.modeAccent : themeTokens.ink3
                        }
                        Text {
                            visible: root.showLabels
                            anchors.verticalCenter: parent.verticalCenter
                            text: modeButton.modeLabel
                            color: modeButton.selectedMode ? themeTokens.ink : themeTokens.ink2
                            font.family: themeTokens.text
                            font.pixelSize: root.labelSize
                            font.weight: Font.DemiBold
                        }
                    }
                }
            }
        }
    }

    function tr(ru, en) {
        return root.language === "en" ? en : ru
    }
}
