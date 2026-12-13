pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// The two composers share one layout budget. Keep a complete row of icons
// even in a 350 px floating window; spend remaining space on text, not on
// shrinking the hit targets. No control is removed merely because of width.
RowLayout {
    id: bar
    required property var host
    required property ThemeTokens tokens
    required property var field
    property bool floating: false
    signal attachmentRequested()
    signal historyRequested()
    signal submitRequested()
    function submitFromField() { send.submitFromField() }

    readonly property bool motionEnabled: !host.safeGraphics && tokens.motion
        && host.jubileeVisualSettings.motion !== false
    readonly property bool allowTools: floating || host.appliedWorkspaceIntent !== "writing"
    readonly property bool showClip: allowTools || bridge.attachments.length > 0
    readonly property bool showTeam: allowTools && bridge.mode !== "chat"
    readonly property bool showHistory: !floating && bridge.mode === "goal"
    readonly property int tile: width < 440 || tokens.compact ? 36 : 40
    readonly property int toolCount: Number(showClip) + Number(showTeam) + Number(showHistory)
    readonly property int sendWidth: width < 440 ? 108 : 132
    readonly property int available: width - toolCount * tile - sendWidth - (toolCount + 2) * spacing
    readonly property int modeWidth: selector.expandedWidth <= available
        ? selector.expandedWidth : tile * 3 + 6
    readonly property bool showStatus: !floating && width >= 585
        && (!host.chatSurface || host.showConnectionState) && available - modeWidth >= 96
    readonly property int extra: available - modeWidth
        - (showStatus ? Math.min(210, Math.ceil(status.implicitWidth)) + spacing : 0)
    readonly property int clipExtra: showClip && extra >= clipAction.labelCost ? clipAction.labelCost : 0
    readonly property int teamExtra: showTeam && extra - clipExtra >= team.labelCost ? team.labelCost : 0
    readonly property int historyExtra: showHistory && extra - clipExtra - teamExtra >= history.labelCost
        ? history.labelCost : 0

    objectName: floating ? "floatingComposerActions" : "composerActions"
    // A nested RowLayout otherwise propagates the previous captions' width
    // as a minimum, preventing a shrink from ever hiding those captions.
    Layout.fillWidth: true
    Layout.minimumWidth: 0
    Layout.preferredWidth: 0
    Layout.preferredHeight: tile
    Layout.minimumHeight: tile
    spacing: width < 440 ? 4 : 7

    component Accessory: Button {
        id: action
        required property string kind
        required property string iconName
        required property color accent
        required property int extraWidth
        readonly property int labelCost: Math.ceil(caption.implicitWidth) + 10
        Layout.preferredWidth: bar.tile + extraWidth
        Layout.preferredHeight: bar.tile
        enabled: !bridge.running
        padding: 0
        hoverEnabled: true
        ToolTip.visible: hovered || visualFocus
        ToolTip.delay: 450
        ToolTip.text: Accessible.name
        Keys.onReturnPressed: function(event) { if (!event.isAutoRepeat) click() }
        background: ComposerFace {
            control: action
            tokens: bar.tokens
            accent: action.accent
            selected: action.checked
            outlined: true
            motionEnabled: bar.motionEnabled
        }
        contentItem: Item {
            Row {
                anchors.centerIn: parent
                spacing: 5
                ComposerGlyph {
                    objectName: action.iconName
                    anchors.verticalCenter: parent.verticalCenter
                    width: bar.tile <= 36 ? 22 : 24
                    height: width
                    kind: action.kind
                    ink: action.enabled ? action.accent : bar.tokens.ink3
                }
                Text {
                    id: caption
                    anchors.verticalCenter: parent.verticalCenter
                    visible: action.extraWidth > 0
                    text: action.text
                    color: action.checked ? bar.tokens.ink : bar.tokens.ink2
                    font.family: bar.tokens.text
                    font.pixelSize: Math.round(11 * bar.host.textScale)
                    font.weight: Font.DemiBold
                }
            }
            Rectangle {
                visible: action.checked
                width: 6
                height: 6
                radius: 3
                anchors.right: parent.right
                anchors.top: parent.top
                anchors.margins: 4
                color: action.accent
                border.color: bar.tokens.field
            }
        }
    }

    Item {
        objectName: bar.floating ? "floatingChatModeSelector" : "taskModeSlot"
        Layout.preferredWidth: bar.modeWidth
        Layout.preferredHeight: bar.tile
        ModeSelector {
            id: selector
            objectName: bar.floating ? "floatingChatModeControl" : "taskModeSelector"
            objectNamePrefix: bar.floating ? "floatingChatModeButton_" : "modeButton_"
            anchors.fill: parent
            mode: bridge.mode
            language: bar.host.lang
            textScale: bar.host.textScale
            densityScale: bar.host.densityScale
            motionEnabled: bar.motionEnabled
            enabled: !bridge.running
            onModeSelected: function(value) { bridge.setMode(value) }
        }
    }
    Accessory {
        id: clipAction
        objectName: bar.floating ? "floatingAttachFileButton" : "attachFileButton"
        iconName: bar.floating ? "floatingAttachFileIcon" : "attachFileIcon"
        kind: "attach"
        extraWidth: bar.clipExtra
        visible: bar.showClip
        text: bar.host.tr("Файл", "File")
        accent: bar.tokens.cobaltInk
        Accessible.name: bar.host.tr("Прикрепить файл", "Attach a file")
        onClicked: bar.attachmentRequested()
    }
    Accessory {
        id: team
        objectName: bar.floating ? "floatingSubagentsButton" : "subagentsButton"
        iconName: bar.floating ? "floatingSubagentsIcon" : "subagentsIcon"
        kind: "subagents"
        extraWidth: bar.teamExtra
        visible: bar.showTeam
        checkable: true
        checked: bridge.useSubagents
        text: bar.host.tr("Субагенты", "Subagents")
        accent: bar.tokens.lilacInk
        Accessible.name: bar.host.tr("Использовать субагентов для этой задачи", "Use subagents for this task")
        onToggled: bridge.setUseSubagents(checked)
    }
    Accessory {
        id: history
        objectName: bar.floating ? "" : "goalHistoryButton"
        iconName: "goalHistoryIcon"
        kind: "history"
        extraWidth: bar.historyExtra
        visible: bar.showHistory
        text: bar.host.tr("История", "History")
        accent: bar.tokens.amberInk
        Accessible.name: bar.host.tr("Открыть сохранённые цели проекта", "Open saved goals for this project")
        onClicked: bar.historyRequested()
    }
    Item { Layout.fillWidth: true }
    Text {
        id: status
        objectName: bar.floating ? "" : "composerStatus"
        visible: bar.showStatus
        font.family: bar.tokens.text
        text: !bridge.running && bar.host.showConnectionState
            ? bar.host.connectionLabel : bar.host.displayStatusText
        textFormat: Text.PlainText
        color: bar.tokens.ink2
        font.pixelSize: Math.round(10.5 * bar.host.textScale)
        elide: Text.ElideRight
        Layout.minimumWidth: 0
        Layout.maximumWidth: Math.min(210, Math.max(0,
            bar.available - bar.modeWidth - bar.historyExtra - bar.clipExtra - bar.teamExtra - bar.spacing))
    }
    SubmitDraftButton {
        id: send
        objectName: bar.floating ? "floatingChatSendButton" : "composerSendButton"
        host: bar.host
        tokens: bar.tokens
        field: bar.field
        motionEnabled: bar.motionEnabled
        Layout.preferredWidth: bar.sendWidth
        Layout.preferredHeight: bar.tile
        onClicked: bar.submitRequested()
    }
}
