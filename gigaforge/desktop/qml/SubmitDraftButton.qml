pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Button {
    id: root
    required property var host
    required property ThemeTokens tokens
    required property var field
    readonly property bool preparing: host.needsGoalSetup
    readonly property bool setup: host.needsProvider || preparing

    function submitFromField() {
        // Enter on a draft is not permission to install optional packages.
        // Move to the explicit setup action before anything can download.
        if (!enabled) return
        if (preparing) forceActiveFocus(Qt.TabFocusReason)
        else click()
    }

    text: bridge.running ? host.tr("В работе", "Running")
        : host.needsProvider ? host.tr("Настроить", "Set up")
        : preparing ? (bridge.goalRuntimeRunning ? host.tr("Подготовка", "Preparing") : host.tr("Подготовить", "Prepare"))
        : bridge.mode === "chat" ? host.tr("Отправить", "Send") : host.tr("Запустить", "Run")
    enabled: !bridge.running && !bridge.credentialBusy && !(preparing && bridge.goalRuntimeRunning)
        && (setup || field.text.trim().length > 0 || bridge.attachments.length > 0)
    Accessible.name: host.needsProvider ? host.tr("Выбрать провайдера", "Choose provider")
        : preparing ? host.tr("Подготовить среду Goal", "Prepare Goal environment") : text
    Accessible.description: preparing ? host.connectionHint : setup
        ? host.tr("Черновик не будет отправлен.", "Your draft will not be sent.")
        : host.tr("Enter для отправки, Shift+Enter для переноса строки.", "Enter to send, Shift+Enter for a new line.")
    Keys.onReturnPressed: click()
    property bool motionEnabled: false
    readonly property bool kinetic: host.jubileeVisualSettings.spectrum === "kinetic"
    readonly property color ink: !enabled ? tokens.ink3 : setup ? tokens.primaryInk
        : kinetic ? tokens.kineticSendInk : tokens.actionInk

    hoverEnabled: true
    padding: 0
    ToolTip.visible: hovered && (setup || title.truncated)
    ToolTip.text: setup ? Accessible.description : text
    background: Rectangle {
        id: surface
        radius: root.tokens.radiusControl + 2
        scale: !root.motionEnabled ? 1 : root.down ? 0.96 : root.hovered && root.enabled ? 1.02 : 1
        Behavior on scale {
            enabled: root.motionEnabled && surface.visible && targetValue >= 1
            NumberAnimation { duration: 165; easing.type: Easing.OutCubic }
        }
        gradient: Gradient {
            orientation: Gradient.Horizontal
            GradientStop { position: 0; color: !root.enabled ? root.tokens.surface3
                : root.setup ? root.tokens.primaryTint
                : root.kinetic ? root.tokens.kineticSendStart : root.tokens.light ? root.tokens.primaryInk : root.tokens.primary }
            GradientStop { position: 0.52; color: !root.enabled ? root.tokens.surface2
                : root.setup ? root.tokens.surface2
                : root.kinetic ? root.tokens.kineticSendMiddle : root.tokens.light ? root.tokens.primaryInk : root.tokens.primary }
            GradientStop { position: 1; color: !root.enabled ? root.tokens.surface3
                : root.setup ? root.tokens.primaryTint
                : root.kinetic ? root.tokens.kineticSendEnd : root.tokens.light ? root.tokens.mintDeep : root.tokens.mint }
        }
        border.color: root.visualFocus ? root.tokens.ink : root.setup && root.enabled
            ? root.tokens.primaryInk : root.tokens.lineStrong
        border.width: root.visualFocus ? 2 : 1
        Rectangle {
            anchors.fill: parent
            anchors.margins: 2
            radius: parent.radius - 2
            color: root.down ? "#19000000" : root.hovered && root.enabled
                ? (root.tokens.light ? "#10000000" : "#1CFFFFFF") : "transparent"
            Behavior on color { enabled: root.motionEnabled; ColorAnimation { duration: 135 } }
        }
    }
    contentItem: Item {
        Row {
            anchors.centerIn: parent
            spacing: 4
            Text {
                id: title
                anchors.verticalCenter: parent.verticalCenter
                text: root.text
                width: Math.min(implicitWidth, Math.max(0, root.availableWidth - (arrow.visible ? 29 : 8)))
                color: root.ink
                font.family: root.tokens.text
                font.pixelSize: Math.round((root.width < 120 ? 10 : 11.5) * root.host.textScale)
                font.weight: Font.DemiBold
                elide: Text.ElideRight
            }
            ComposerGlyph {
                id: arrow
                visible: !root.setup && !bridge.running
                anchors.verticalCenter: parent.verticalCenter
                width: 18
                height: 18
                kind: "send"
                ink: root.ink
            }
        }
    }
}
