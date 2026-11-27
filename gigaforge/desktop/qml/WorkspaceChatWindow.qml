import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

FloatingWindow {
    id: root
    property var host
    property alias inputField: floatingChatComposer
    readonly property color ink: root.host.ink
    readonly property color inkSoft: root.host.inkSoft
    readonly property color ocean: root.host.ocean
    readonly property color mint: root.host.mint
    signal attachmentFileRequested()
    objectName: "floatingChatWindow"

    ThemeTokens {
        id: themeTokens
        themeName: bridge.appearanceTheme
        light: bridge.isLightTheme
        compact: bridge.density === "compact"
        motion: bridge.motionEnabled
    }
    visible: root.host.chatWindowOpen
    stackLevel: root.host.chatWindowZ
    onVisibleChanged: if (visible) root.host.raiseFloatingWindow("chat")
    onRaiseRequested: root.host.raiseFloatingWindow("chat")
    title: root.host.tr("Рабочий чат", "Workspace chat") + " · " + bridge.projectName
    iconText: "\uE8BD"
    iconFont: "Segoe MDL2 Assets"
    accent: themeTokens.aqua
    closeLabel: root.host.tr("Закрыть чат", "Close chat")
    minimizeLabel: root.host.tr("Свернуть чат", "Minimize chat")
    maximizeLabel: root.host.tr("Развернуть чат", "Maximize chat")
    minWidth: 350
    minHeight: 300
    maxWidth: Math.max(350, root.host.width - 24)
    maxHeight: Math.max(300, root.host.height - 70)
    width: Math.min(Math.max(minWidth, root.host.chatWindowGeometry[2]), root.host.width - 32)
    height: Math.min(Math.max(minHeight, root.host.chatWindowGeometry[3]), root.host.height - 94)
    x: root.host.chatWindowGeometry[0] < 0
        ? Math.max(16, root.host.width - width - 30)
        : Math.max(16, Math.min(root.host.chatWindowGeometry[0], root.host.width - width - 16))
    y: root.host.chatWindowGeometry[1] < 0
        ? 66
        : Math.max(54, Math.min(root.host.chatWindowGeometry[1], root.host.height - height - 52))
    onCloseRequested: root.host.chatWindowOpen = false
    onMinimizeRequested: root.host.chatWindowOpen = false
    onGeometryCommitted: function(x, y, width, height) {
        bridge.saveFloatingChatGeometry(x, y, width, height)
    }

    readonly property var transcriptEvents: root.host.chatTranscriptEvents.filter(function(event) {
        const data = event.data || {}
        return event.kind === "toolGroup" || event.kind === "command" || !!String(event.text || "").trim()
            || !!data.summary || !!data.status || !!data.event
    })

    ColumnLayout {
        anchors.fill: parent
        spacing: 8 * root.host.densityScale

        RowLayout {
            Layout.fillWidth: true
            spacing: 7 * root.host.densityScale
            Rectangle {
                width: 7
                height: 7
                radius: 4
                color: bridge.running ? themeTokens.aqua : themeTokens.mint
            }
            Text {
                Layout.fillWidth: true
                text: bridge.running
                    ? root.host.tr("Задача выполняется", "Task in progress")
                    : root.host.lang === "en"
                        ? ({ chat: "Chat", agent: "Agent run", goal: "Goal" }[bridge.mode] || bridge.mode)
                        : ({ chat: "Разговор", agent: "Запуск агента", goal: "Цель Goal" }[bridge.mode] || bridge.mode)
                color: themeTokens.ink3
                font.family: themeTokens.text
                font.pixelSize: Math.round(10 * root.host.textScale)
                elide: Text.ElideRight
            }
            Text {
                text: root.host.tr("Общий поток событий", "Shared live transcript")
                color: themeTokens.ink4
                font.family: themeTokens.text
                font.pixelSize: Math.round(9 * root.host.textScale)
            }
        }

        Rectangle {
            Layout.fillWidth: true
            Layout.fillHeight: true
            radius: themeTokens.radiusInner
            color: themeTokens.light ? "#F3FFFFFF" : themeTokens.surface2
            border.color: themeTokens.lineSoft
            clip: true

            ListView {
                id: floatingChatTranscript
                anchors.fill: parent
                anchors.margins: 10 * root.host.densityScale
                clip: true
                spacing: 8 * root.host.densityScale
                model: chatFloatingWindow.transcriptEvents
                onCountChanged: Qt.callLater(function() { positionViewAtEnd() })
                delegate: Rectangle {
                    id: floatingChatEventRow
                    required property var modelData
                    property var eventData: modelData.data || ({})
                    property bool toolGroup: modelData.kind === "toolGroup"
                    property bool toolGroupExpanded: toolGroup
                        && root.host.expandedToolGroups[String(modelData.groupId)] === true
                    property bool userMessage: !toolGroup
                        && (eventData.role === "user" || modelData.kind === "command")
                    width: floatingChatTranscript.width
                    height: Math.max(42, chatMessageContent.implicitHeight + 18)
                    radius: themeTokens.radiusInner
                    color: userMessage ? themeTokens.primaryTint : themeTokens.surface2
                    border.color: userMessage ? themeTokens.lineStrong : themeTokens.lineSoft

                    Column {
                        id: chatMessageContent
                        anchors.fill: parent
                        anchors.margins: 9 * root.host.densityScale
                        spacing: 4 * root.host.densityScale
                        Text {
                            visible: !parent.parent.toolGroup
                            text: parent.parent.userMessage
                                ? root.host.tr("ВЫ", "YOU")
                                : String(parent.parent.eventData.role || parent.parent.eventData.node
                                    || parent.parent.modelData.kind || "GigaForge").toUpperCase()
                            color: parent.parent.userMessage ? themeTokens.primary : themeTokens.aquaInk
                            font.family: themeTokens.text
                            font.pixelSize: Math.round(8.5 * root.host.textScale)
                            font.bold: true
                            font.letterSpacing: 0.7
                        }
                        Button {
                            objectName: "toggleFloatingToolCallsGroup_" + floatingChatEventRow.modelData.groupId
                            Accessible.name: root.host.tr(
                                "Показать или скрыть вызовы инструментов",
                                "Show or hide tool calls"
                            )
                            visible: parent.parent.toolGroup
                            width: parent.width
                            height: 24
                            onClicked: root.host.toggleToolGroup(parent.parent.modelData.groupId)
                            background: Item {}
                            contentItem: RowLayout {
                                Text {
                                    text: root.host.tr(
                                        "Вызовы инструментов · "
                                            + (floatingChatEventRow.modelData.toolEvents || []).length,
                                        "Tool calls · "
                                            + (floatingChatEventRow.modelData.toolEvents || []).length
                                    )
                                    color: themeTokens.ink2
                                    font.pixelSize: Math.round(9.5 * root.host.textScale)
                                    font.bold: true
                                    Layout.fillWidth: true
                                }
                                Text {
                                    text: floatingChatEventRow.toolGroupExpanded ? "⌃" : "⌄"
                                    color: themeTokens.aquaInk
                                    font.pixelSize: Math.round(12 * root.host.textScale)
                                }
                            }
                        }
                        Text {
                            id: messageBody
                            visible: !parent.parent.toolGroup
                            width: parent.width
                            text: String(parent.parent.modelData.text
                                || parent.parent.eventData.summary
                                || parent.parent.eventData.status
                                || parent.parent.eventData.event || "")
                            color: themeTokens.ink2
                            font.family: themeTokens.text
                            font.pixelSize: Math.round(10.5 * root.host.textScale)
                            wrapMode: Text.Wrap
                            maximumLineCount: 9
                            elide: Text.ElideRight
                        }
                        Repeater {
                            model: parent.parent.modelData.toolEvents || []
                            delegate: Column {
                                required property var modelData
                                visible: floatingChatEventRow.toolGroupExpanded
                                width: chatMessageContent.width
                                spacing: 2
                                Text {
                                    text: String((modelData.data || {}).name
                                        || root.host.tr("Инструмент", "Tool"))
                                    color: themeTokens.aquaInk
                                    font.family: themeTokens.mono
                                    font.pixelSize: Math.round(8.5 * root.host.textScale)
                                    elide: Text.ElideRight
                                    width: parent.width
                                }
                                Text {
                                    visible: !!modelData.text
                                    text: String(modelData.text || "")
                                    color: themeTokens.ink3
                                    font.pixelSize: Math.round(9 * root.host.textScale)
                                    wrapMode: Text.Wrap
                                    width: parent.width
                                }
                            }
                        }
                    }
                }
            }

            ColumnLayout {
                anchors.centerIn: parent
                width: Math.min(parent.width - 36, 270)
                spacing: 7
                visible: floatingChatTranscript.count === 0
                Item {
                    Layout.preferredWidth: 36
                    Layout.preferredHeight: 36
                    Layout.alignment: Qt.AlignHCenter
                    Rectangle {
                        width: 25
                        height: 25
                        radius: 13
                        anchors.centerIn: parent
                        color: themeTokens.aquaTint
                        border.color: themeTokens.lineStrong
                    }
                    Rectangle {
                        width: 8
                        height: 8
                        radius: 4
                        anchors.centerIn: parent
                        color: themeTokens.aqua
                    }
                    Rectangle {
                        width: 4
                        height: 4
                        radius: 2
                        anchors.right: parent.right
                        anchors.top: parent.top
                        anchors.rightMargin: 4
                        anchors.topMargin: 4
                        color: themeTokens.lime
                    }
                }
                Text {
                    text: root.host.tr("Начните с вопроса или задачи", "Start with a question or task")
                    color: themeTokens.ink2
                    font.family: themeTokens.text
                    font.pixelSize: Math.round(12 * root.host.textScale)
                    font.bold: true
                    horizontalAlignment: Text.AlignHCenter
                    Layout.fillWidth: true
                }
                Text {
                    text: root.host.tr("Сообщения здесь синхронизированы с основным рабочим пространством.",
                                    "Messages here stay in sync with the main workspace.")
                    color: themeTokens.ink3
                    font.family: themeTokens.text
                    font.pixelSize: Math.round(9.5 * root.host.textScale)
                    wrapMode: Text.WordWrap
                    horizontalAlignment: Text.AlignHCenter
                    Layout.fillWidth: true
                }
            }
        }

        RowLayout {
            objectName: "floatingGoalModeBadge"
            visible: bridge.mode === "goal"
            Layout.fillWidth: true
            Layout.preferredHeight: 24 * root.host.densityScale
            spacing: 7 * root.host.densityScale
            Rectangle {
                Layout.preferredWidth: 54 * root.host.densityScale
                Layout.preferredHeight: 21 * root.host.densityScale
                radius: themeTokens.radiusPill
                color: themeTokens.mintTint
                border.color: themeTokens.lineStrong
                Text {
                    anchors.centerIn: parent
                    text: "GOAL"
                    color: themeTokens.primaryDeep
                    font.family: themeTokens.text
                    font.pixelSize: Math.round(8.5 * root.host.textScale)
                    font.bold: true
                    font.letterSpacing: 0.7
                }
            }
            Text {
                text: root.host.tr(
                    "Цель активна · результат будет проверен",
                    "Goal active · the outcome will be verified"
                )
                color: themeTokens.ink3
                font.family: themeTokens.text
                font.pixelSize: Math.round(9 * root.host.textScale)
                elide: Text.ElideRight
                Layout.fillWidth: true
            }
            Button {
                objectName: "floatingLeaveGoalModeButton"
                Layout.preferredWidth: 24 * root.host.densityScale
                Layout.preferredHeight: 22 * root.host.densityScale
                text: "×"
                Accessible.name: root.host.tr("Вернуться в чат", "Return to Chat")
                onClicked: bridge.setMode("chat")
                background: Rectangle {
                    radius: themeTokens.radiusPill
                    color: parent.hovered ? themeTokens.surface3 : "transparent"
                }
                contentItem: Text {
                    text: parent.text
                    color: themeTokens.ink3
                    font.family: themeTokens.text
                    font.pixelSize: Math.round(14 * root.host.textScale)
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                }
            }
        }

        AttachmentChips {
            objectName: "floatingAttachmentChips"
            visible: bridge.attachments.length > 0
            Layout.fillWidth: true
            Layout.preferredHeight: visible ? 26 * root.host.densityScale : 0
            attachments: bridge.attachments
            language: root.host.lang
            densityScale: root.host.densityScale
            textScale: root.host.textScale
            onRemoveRequested: function(path) { bridge.removeAttachment(path) }
        }

        TextArea {
            id: floatingChatComposer
            objectName: "floatingChatComposer"
            Accessible.name: root.host.tr("Сообщение или задача", "Message or task")
            Layout.fillWidth: true
            Layout.preferredHeight: 72 * root.host.densityScale
            onTextChanged: {
                const cleaned = bridge.consumeGoalCommand(text)
                if (cleaned !== text) {
                    text = cleaned
                    cursorPosition = text.length
                }
            }
            placeholderText: bridge.mode === "chat"
                ? root.host.tr("Сообщение… · /goal для цели", "Message… · /goal for Goal mode")
                : root.host.tr("Опишите задачу или желаемый результат…", "Describe the task or outcome…")
            placeholderTextColor: themeTokens.ink3
            color: themeTokens.ink
            font.family: themeTokens.text
            font.pixelSize: Math.round(11.5 * root.host.textScale)
            wrapMode: TextEdit.Wrap
            selectByMouse: true
            background: Rectangle {
                radius: themeTokens.radiusInner
                color: parent.activeFocus ? themeTokens.surface2 : "transparent"
                border.color: "transparent"
                border.width: 0
            }
            Keys.onPressed: function(event) {
                if (event.key === Qt.Key_Return && !(event.modifiers & Qt.ShiftModifier)) {
                    root.host.sendFloatingChatPrompt()
                    event.accepted = true
                }
            }
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 5 * root.host.densityScale
            Item {
                objectName: "floatingChatModeSelector"
                Layout.preferredWidth: 140 * root.host.densityScale
                Layout.preferredHeight: 34 * root.host.densityScale
                ModeSelector {
                    objectName: "floatingChatModeControl"
                    objectNamePrefix: "floatingChatModeButton_"
                    anchors.fill: parent
                    mode: bridge.mode
                    language: root.host.lang
                    textScale: root.host.textScale * root.host.densityScale
                    densityScale: root.host.densityScale
                    enabled: !bridge.running
                    onModeSelected: function(value) { bridge.setMode(value) }
                }
            }
            Button {
                objectName: "floatingAttachFileButton"
                Layout.preferredWidth: 44 * root.host.densityScale
                Layout.preferredHeight: 40 * root.host.densityScale
                enabled: !bridge.running
                Accessible.name: root.host.tr("Прикрепить файл", "Attach a file")
                ToolTip.visible: hovered
                ToolTip.text: Accessible.name
                onClicked: root.attachmentFileRequested()
                background: Rectangle {
                    radius: themeTokens.radiusControl
                    color: parent.hovered ? themeTokens.surface2 : "transparent"
                }
                contentItem: SmartIcon {
                    objectName: "floatingAttachFileIcon"
                    anchors.centerIn: parent
                    width: 28 * root.host.densityScale
                    height: 28 * root.host.densityScale
                    kind: "attach"
                    accent: themeTokens.ink3
                    ring: "transparent"
                }
            }
            Item { Layout.fillWidth: true }
            Button {
                objectName: "floatingSubagentsButton"
                visible: bridge.mode !== "chat"
                enabled: !bridge.running
                checkable: true
                checked: bridge.useSubagents
                Layout.preferredWidth: 44 * root.host.densityScale
                Layout.preferredHeight: 40 * root.host.densityScale
                Accessible.name: root.host.tr("Использовать субагентов", "Use subagents")
                ToolTip.visible: hovered
                ToolTip.text: Accessible.name
                onToggled: bridge.setUseSubagents(checked)
                background: Rectangle {
                    radius: themeTokens.radiusControl
                    color: parent.checked ? themeTokens.primaryTint
                        : parent.hovered ? themeTokens.surface2 : "transparent"
                    border.color: parent.checked ? themeTokens.lineStrong : "transparent"
                }
                contentItem: SmartIcon {
                    objectName: "floatingSubagentsIcon"
                    anchors.centerIn: parent
                    width: 28 * root.host.densityScale
                    height: 28 * root.host.densityScale
                    kind: "subagents"
                    accent: parent.checked ? themeTokens.primaryDeep : themeTokens.ink3
                    selected: parent.checked
                    ring: "transparent"
                }
            }
            Button {
                objectName: "floatingChatSendButton"
                text: bridge.running ? root.host.tr("Выполняется", "Working") : root.host.tr("Отправить", "Send")
                Layout.preferredHeight: 38 * root.host.densityScale
                enabled: (floatingChatComposer.text.trim().length > 0 || bridge.attachments.length > 0)
                    && !bridge.running
                Accessible.name: text
                onClicked: root.host.sendFloatingChatPrompt()
                background: Rectangle {
                    radius: themeTokens.radiusPill
                    color: parent.enabled ? themeTokens.primary : themeTokens.surface
                    border.color: parent.enabled ? themeTokens.lineStrong : themeTokens.line
                }
                contentItem: Text {
                    text: parent.text + (bridge.running ? "" : "  ↑")
                    color: parent.enabled ? themeTokens.actionInk : themeTokens.ink4
                    font.family: themeTokens.text
                    font.pixelSize: Math.round(9.5 * root.host.textScale)
                    font.bold: true
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                    leftPadding: 10
                    rightPadding: 10
                }
            }
        }
    }
}
