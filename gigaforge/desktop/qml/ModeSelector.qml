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

    implicitWidth: 132 * densityScale
    implicitHeight: 34 * densityScale

    readonly property var modes: [
        { key: "chat", ru: "Чат", en: "Chat" },
        { key: "agent", ru: "Агент", en: "Agent" }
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

            delegate: GfButton {
                required property var modelData
                objectName: root.objectNamePrefix + modelData.key
                Layout.preferredWidth: (modelData.key === "agent" ? 64 : 54) * root.densityScale
                Layout.fillHeight: true
                compactButton: true
                radiusToken: themeTokens.radiusPill
                // The selected mode is the checked state, so GfButton's own
                // checked/hover/pressed/focus/disabled rules apply instead of
                // the four-line background this delegate used to carry.
                checkable: true
                checked: root.mode === modelData.key
                text: root.language === "en" ? modelData.en : modelData.ru
                enabled: root.enabled && !bridge.running
                Accessible.name: root.language === "en" ? modelData.en : modelData.ru
                ToolTip.visible: hovered
                ToolTip.text: root.tr("Режим: ", "Mode: ")
                    + (root.language === "en" ? modelData.en : modelData.ru)
                onClicked: root.modeSelected(modelData.key)
            }
        }
    }

    function tr(ru, en) {
        return root.language === "en" ? en : ru
    }
}
