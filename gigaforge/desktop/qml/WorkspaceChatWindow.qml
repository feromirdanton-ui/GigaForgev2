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
    // Compose the glass against its own field, not the conversation below it.
    gradient: Gradient {
        GradientStop { position: 0; color: Qt.tint(themeTokens.field, themeTokens.glassTop) }
        GradientStop { position: 1; color: Qt.tint(themeTokens.field, themeTokens.glassBottom) }
    }
    visible: root.host.chatWindowOpen
    stackLevel: root.host.chatWindowZ
    // Keep an unopened secondary view out of the hot path. After first use,
    // retain its model across hide/show so a reading position is not reset.
    property bool openedOnce: false
    onVisibleChanged: if (visible) {
        openedOnce = true
        root.host.raiseFloatingWindow("chat")
    }
    onRaiseRequested: root.host.raiseFloatingWindow("chat")
    title: root.host.tr("Рабочий чат", "Workspace chat") + " · " + bridge.projectName
    iconText: "G"
    iconFont: themeTokens.display
    accent: themeTokens.primaryInk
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

    readonly property var transcriptEvents: !openedOnce ? [] : root.host.chatTranscriptEvents.filter(function(event) {
        const data = event.data || {}
        return event.kind !== "snapshot" && (event.kind === "toolGroup" || event.kind === "command"
            || !!String(event.text || "").trim()
            || !!data.summary || !!data.status || !!data.event
        )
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
            Button {
                objectName: "floatingScrollToLatestButton"
                visible: floatingChatTranscript.count > 0 && !floatingChatTranscript.atYEnd
                Layout.preferredWidth: visible ? 28 * root.host.densityScale : 0
                Layout.preferredHeight: 28 * root.host.densityScale
                Accessible.name: root.host.tr("Прокрутить к последнему сообщению", "Scroll to latest message")
                onClicked: {
                    floatingChatTranscript.followTail = true
                    Qt.callLater(floatingChatTranscript.alignLatest)
                }
                background: Rectangle {
                    radius: themeTokens.radiusPill
                    color: parent.hovered ? themeTokens.aquaTint : themeTokens.surface2
                    border.color: themeTokens.lineStrong
                }
                contentItem: Text {
                    text: "↓"
                    color: themeTokens.primaryDeep
                    font.pixelSize: Math.round(14 * root.host.textScale)
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                }
            }
        }

        Rectangle {
            Layout.fillWidth: true
            Layout.fillHeight: true
            radius: themeTokens.radiusInner
            color: Qt.tint(themeTokens.field, themeTokens.surface2)
            border.color: themeTokens.lineSoft
            clip: true

            ListView {
                id: floatingChatTranscript
                objectName: "floatingChatTranscript"
                anchors.fill: parent
                anchors.margins: 10 * root.host.densityScale
                clip: true
                spacing: 8 * root.host.densityScale
                model: chatFloatingWindow.transcriptEvents
                property bool followTail: true
                readonly property string sessionIdentity: bridge.projectPath + "|" + bridge.activeSessionId
                onSessionIdentityChanged: {
                    followTail = true
                    Qt.callLater(alignLatest)
                }
                function alignLatest() {
                    if (visible && count && followTail && !moving) positionViewAtEnd()
                }
                onMovementStarted: followTail = false
                onMovementEnded: followTail = atYEnd
                onCountChanged: if (followTail) Qt.callLater(alignLatest)
                onHeightChanged: if (followTail) Qt.callLater(alignLatest)
                onContentHeightChanged: if (followTail) Qt.callLater(alignLatest)
                onVisibleChanged: if (followTail) Qt.callLater(alignLatest)
                delegate: Item {
                    id: floatingChatEventRow
                    required property var modelData
                    property var eventData: modelData.data || ({})
                    property bool toolGroup: modelData.kind === "toolGroup"
                    property bool activityMetaOnly: toolGroup && modelData.activityMetaOnly === true
                    property bool toolGroupExpanded: toolGroup
                        && (modelData.singleAction === true
                            || root.host.expandedToolGroups[String(modelData.groupId)] === true)
                    property bool userMessage: !toolGroup
                        && (eventData.role === "user" || modelData.kind === "command")
                    property var metrics: eventData.metrics || ({})
                    width: floatingChatTranscript.width
                    height: Math.max(18, (toolGroup ? chatMessageContent.implicitHeight : floatingMessage.height) + 2)

                    Loader {
                        id: floatingMessage
                        active: !floatingChatEventRow.toolGroup
                        width: floatingChatEventRow.width
                        sourceComponent: TranscriptMessage {
                            host: root.host
                            tokens: themeTokens
                            message: floatingChatEventRow.modelData
                            userMessage: floatingChatEventRow.userMessage
                            viewport: floatingChatTranscript
                        }
                    }

                    Column {
                        id: chatMessageContent
                        visible: floatingChatEventRow.toolGroup
                        width: floatingChatEventRow.width * 0.97
                        spacing: 5 * root.host.densityScale
                        Button {
                            objectName: "toggleFloatingToolCallsGroup_" + floatingChatEventRow.modelData.groupId
                            Accessible.name: root.host.tr(
                                "Показать или скрыть вызовы инструментов",
                                "Show or hide tool calls"
                            )
                            visible: parent.parent.toolGroup
                                && parent.parent.modelData.singleAction !== true
                                && !parent.parent.activityMetaOnly
                            width: parent.width
                            height: 24
                            onClicked: root.host.toggleToolGroup(parent.parent.modelData.groupId)
                            background: Item {}
                            contentItem: RowLayout {
                                spacing: 7
                                Text {
                                    text: root.host.chatActivityDuration(floatingChatEventRow.metrics)
                                    color: themeTokens.ink3
                                    font.family: themeTokens.text
                                    font.pixelSize: Math.round(9.5 * root.host.textScale)
                                    visible: text.length > 0
                                }
                                Text {
                                    text: root.host.chatActivityRate(floatingChatEventRow.metrics)
                                    color: themeTokens.ink4
                                    font.family: themeTokens.mono
                                    font.pixelSize: Math.round(8.5 * root.host.textScale)
                                    visible: text.length > 0
                                }
                                Text {
                                    text: root.host.tr(
                                        "Действия агента · "
                                            + (floatingChatEventRow.modelData.toolEvents || []).length,
                                        "Agent actions · "
                                            + (floatingChatEventRow.modelData.toolEvents || []).length
                                    )
                                    color: themeTokens.ink3
                                    font.family: themeTokens.text
                                    font.pixelSize: Math.round(9 * root.host.textScale)
                                    visible: root.host.chatActivityDuration(floatingChatEventRow.metrics).length === 0
                                        && root.host.chatActivityRate(floatingChatEventRow.metrics).length === 0
                                }
                                Text {
                                    text: "· " + (floatingChatEventRow.modelData.toolEvents || []).length
                                        + root.host.tr(" действий", " actions")
                                    color: themeTokens.ink4
                                    font.family: themeTokens.text
                                    font.pixelSize: Math.round(8 * root.host.textScale)
                                    visible: root.host.chatActivityDuration(floatingChatEventRow.metrics).length > 0
                                        || root.host.chatActivityRate(floatingChatEventRow.metrics).length > 0
                                    Layout.fillWidth: true
                                }
                                Text {
                                    text: "›"
                                    rotation: floatingChatEventRow.toolGroupExpanded ? 270 : 90
                                    color: themeTokens.aquaInk
                                    font.pixelSize: Math.round(12 * root.host.textScale)
                                }
                            }
                        }
                        Row {
                            visible: floatingChatEventRow.activityMetaOnly
                            spacing: 8
                            Text {
                                text: root.host.chatActivityDuration(floatingChatEventRow.metrics)
                                visible: text.length > 0
                                color: themeTokens.ink3
                                font.family: themeTokens.text
                                font.pixelSize: Math.round(9 * root.host.textScale)
                            }
                            Text {
                                text: root.host.chatActivityRate(floatingChatEventRow.metrics)
                                visible: text.length > 0
                                color: themeTokens.ink4
                                font.family: themeTokens.mono
                                font.pixelSize: Math.round(8.5 * root.host.textScale)
                            }
                        }
                        Repeater {
                            model: parent.parent.modelData.toolEvents || []
                            delegate: Column {
                                id: floatingActionRow
                                required property var modelData
                                required property int index
                                property var actionData: modelData.data || ({})
                                property bool codeDetails: ["file_edit", "terminal"].indexOf(
                                    String(actionData.action_type || "").toLowerCase()) >= 0
                                property bool detailsOpen: root.host.expandedActionDetails[
                                    String(floatingChatEventRow.modelData.groupId) + ":" + String(index)] === true
                                visible: floatingChatEventRow.toolGroupExpanded
                                width: chatMessageContent.width
                                spacing: 1
                                Button {
                                    width: parent.width
                                    height: 23 * root.host.densityScale
                                    onClicked: root.host.toggleActionDetails(
                                        floatingChatEventRow.modelData.groupId, floatingActionRow.index)
                                    background: Item {}
                                    contentItem: RowLayout {
                                        spacing: 5
                                        FileTypeIcon {
                                            path: String(floatingActionRow.actionData.path || "")
                                            kind: {
                                                const type = String(floatingActionRow.actionData.action_type || "")
                                                const action = String(floatingActionRow.actionData.action || floatingActionRow.actionData.name || "")
                                                if (type === "tool" && action === "web_search") return "search"
                                                if (type === "tool" && action === "browser") return "browser"
                                                return type
                                            }
                                            size: Math.round(17 * root.host.densityScale)
                                        }
                                        Text {
                                            text: root.host.chatActionTitle(floatingActionRow.modelData)
                                            color: themeTokens.aquaInk
                                            font.family: themeTokens.text
                                            font.pixelSize: Math.round(8.8 * root.host.textScale)
                                            elide: Text.ElideRight
                                            Layout.fillWidth: true
                                        }
                                        Text {
                                            text: floatingActionRow.actionData.status === "succeeded"
                                                ? root.host.tr("Готово", "Done")
                                                : floatingActionRow.actionData.status === "failed"
                                                    ? root.host.tr("Ошибка", "Failed")
                                                    : String(floatingActionRow.actionData.status || "")
                                            color: floatingActionRow.actionData.status === "failed"
                                                ? themeTokens.fail : themeTokens.ink4
                                            font.family: themeTokens.text
                                            font.pixelSize: Math.round(8 * root.host.textScale)
                                        }
                                        Text {
                                            text: "›"
                                            rotation: floatingActionRow.detailsOpen ? 270 : 0
                                            color: themeTokens.ink4
                                        }
                                    }
                                }
                                Text {
                                    visible: floatingActionRow.detailsOpen
                                        && root.host.formatChatActionDetails(floatingActionRow.modelData).length > 0
                                    text: root.host.formatChatActionDetails(floatingActionRow.modelData)
                                    color: themeTokens.ink4
                                    font.family: floatingActionRow.codeDetails ? themeTokens.mono : themeTokens.text
                                    font.pixelSize: Math.round(8.5 * root.host.textScale)
                                    wrapMode: Text.Wrap
                                    textFormat: Text.PlainText
                                    width: parent.width
                                    x: 14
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
                color: themeTokens.amberTint
                border.color: themeTokens.lineStrong
                Text {
                    anchors.centerIn: parent
                    text: "GOAL"
                    color: themeTokens.amberInk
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
            persistentSelection: true
            Accessible.name: root.host.tr("Сообщение или задача", "Message or task")
            Layout.fillWidth: true
            Layout.preferredHeight: 72 * root.host.densityScale
            onTextChanged: {
                if (root.host.restoringDraft) return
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
                    submitAction.submitFromField()
                    event.accepted = true
                }
            }
        }

        ComposerActions {
            id: submitAction
            host: root.host
            tokens: themeTokens
            field: floatingChatComposer
            floating: true
            onAttachmentRequested: root.attachmentFileRequested()
            onSubmitRequested: root.host.sendFloatingChatPrompt()
        }
    }
}
