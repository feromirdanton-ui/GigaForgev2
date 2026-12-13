import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: root
    property var host
    readonly property color ink: root.host.ink
    readonly property color inkSoft: root.host.inkSoft
    readonly property color ocean: root.host.ocean
    readonly property color mint: root.host.mint
    readonly property string activeWorkspaceTab: root.host.activeWorkspaceTab
    readonly property int latestTaskReportIndex: {
        const rows = root.host && root.host.chatTranscriptEvents
            ? root.host.chatTranscriptEvents : []
        for (let index = rows.length - 1; index >= 0; index--) {
            const row = rows[index] || ({})
            if (row.kind === "say" && root.host.isTaskReport(row.data || ({})))
                return index
        }
        return -1
    }
    readonly property var latestTaskReportData: latestTaskReportIndex >= 0
        ? ((root.host.chatTranscriptEvents[latestTaskReportIndex] || {}).data || ({})) : ({})
    readonly property bool hasTaskArtifacts: (latestTaskReportData.files || []).length > 0
    readonly property real networkPanelMinimumWorkspaceWidth:
        ((bridge.mode === "chat" ? 300 : 390) + 12 + 24) * root.host.densityScale
            + (bridge.mode === "chat" ? 260 : 340)
    readonly property real headerCoreSize: 44 * root.host.densityScale
    signal projectFolderRequested()

    // Chat starts as a reading surface. The graph is always available, but
    // never squeezes the conversation into a narrow column on a small screen.
    property bool chatGraphOpen: false
    readonly property bool canSplitChat: width >= 920 && taskWorkspaceBody.height >= 330 * host.densityScale
    readonly property bool graphOnly: bridge.mode === "chat" && chatGraphOpen && !canSplitChat && !finding

    function revealConversation() {
        if (graphOnly) chatGraphOpen = false
    }

    function toggleChatGraph() {
        if (bridge.mode !== "chat") return
        if (finding && !canSplitChat) closeFind(false)
        chatGraphOpen = !chatGraphOpen
        if (!finding) {
            if (chatGraphOpen) graphToggle.forceActiveFocus(Qt.ShortcutFocusReason)
            else root.host.navigateTo("forge", true)
        }
    }

    readonly property string sessionIdentity: bridge.projectPath + "|" + bridge.activeSessionId
    readonly property string chatTitle: {
        if (bridge.mode !== "chat" || !bridge.activeSessionId) return ""
        const row = bridge.chatSessions.find(chat => chat.id === bridge.activeSessionId)
        return row ? row.title : ""
    }
    readonly property bool canFind: visible && bridge.mode === "chat" && !bridge.running && transcript.count > 0
    readonly property bool finding: findBar.opened
    readonly property bool readingTranscript: visible && transcript.count > 0 && !transcript.atYEnd
    property Item findReturnFocus: null
    property var findAnchor: null
    onSessionIdentityChanged: if (finding) closeFind(false)
    onCanFindChanged: if (!canFind && finding) closeFind(false)

    function openFind() {
        if (!canFind) return
        revealConversation()
        if (!finding) {
            // ListView estimates the height of virtualized rows. Save a row
            // and its local offset rather than an unstable global contentY.
            transcript.cancelFlick()
            const y = transcript.contentY
            let row = transcript.indexAt(1, y + 1)
            if (row < 0) row = transcript.indexAt(1, y + transcript.spacing + 1)
            const item = transcript.itemAtIndex(row)
            findAnchor = { row: row, offset: item ? y - item.y : 0,
                           follow: transcript.followTail && transcript.atYEnd, session: sessionIdentity }
            findReturnFocus = root.host.activeFocusItem
            transcript.followTail = false
        }
        findBar.open()
    }

    function closeFind(restore) {
        const anchor = findAnchor
        const previous = findReturnFocus
        findAnchor = null
        findReturnFocus = null
        findBar.reset()
        transcript.followTail = !restore || !anchor || anchor.follow
        if (!restore || !anchor) return
        if (previous && previous.visible && previous.enabled) previous.forceActiveFocus(Qt.ShortcutFocusReason)
        else findButton.forceActiveFocus(Qt.ShortcutFocusReason)
        if (anchor.follow) scrollToLatest()
        else if (anchor.row >= 0) Qt.callLater(function() {
            if (finding || sessionIdentity !== anchor.session || anchor.row >= transcript.count) return
            transcript.forceLayout()
            transcript.positionViewAtIndex(anchor.row, ListView.Beginning)
            const item = transcript.itemAtIndex(anchor.row)
            if (item) transcript.place(item.y + anchor.offset)
        })
    }

    function scrollToLatest() {
        transcript.followTail = true
        Qt.callLater(function() {
            if (!transcript.followTail) return
            if (transcript.count > 0)
                transcript.positionViewAtEnd()
            Qt.callLater(function() {
                if (!transcript.followTail) return
                const origin = Number(transcript.originY) || 0
                const end = origin + transcript.contentHeight - transcript.height
                transcript.contentY = Math.max(origin, end)
                transcript.returnToBounds()
            })
        })
    }

    function activateWorkspaceTab(key) {
        if (key === "dialog") {
            root.host.activeWorkspaceTab = "dialog"
            root.host.navigateTo("forge", false)
            root.scrollToLatest()
        } else if (key === "plan") {
            root.host.activeWorkspaceTab = "plan"
            root.host.navigateTo("orchestrate", false)
        } else if (key === "code") {
            root.host.activeWorkspaceTab = "code"
            const reportFiles = root.latestTaskReportData.files || []
            const files = reportFiles.length > 0 ? reportFiles : root.host.contextTaskArtifacts || []
            const changedFile = files.length > 0 ? String(files[0].path || "") : ""
            if (changedFile.length > 0)
                root.host.openProjectFile(changedFile)
            else
                root.host.navigateTo("files", false)
        } else if (key === "results") {
            root.host.activeWorkspaceTab = "results"
            root.host.navigateTo("forge", false)
            if (root.latestTaskReportIndex < 0) {
                root.scrollToLatest()
                return
            }
            transcript.followTail = false
            Qt.callLater(function() {
                if (root.latestTaskReportIndex >= 0)
                    transcript.positionViewAtIndex(root.latestTaskReportIndex, ListView.Contain)
            })
        } else if (key === "artifacts" && root.hasTaskArtifacts) {
            root.host.activeWorkspaceTab = "artifacts"
            if (root.host.width >= root.host.contextMinimumWindowWidth) {
                root.host.navigateTo("forge", false)
                root.host.openContextTab(0)
            } else {
                const reportFiles = root.latestTaskReportData.files || []
                const files = reportFiles.length > 0 ? reportFiles : root.host.contextTaskArtifacts || []
                const firstArtifact = files.length > 0 ? String(files[0].path || "") : ""
                if (firstArtifact.length > 0)
                    root.host.openProjectFile(firstArtifact)
                else
                    root.host.navigateTo("files", false)
            }
        }
    }

    function syncAgentNetworkPanelOrder() {
        if (!taskWorkspaceBody || taskWorkspaceBody.count < 2)
            return
        let networkIndex = -1
        let networkLastIndex = -1
        for (let index = 0; index < taskWorkspaceBody.count; index++) {
            const item = taskWorkspaceBody.itemAt(index)
            if (item === agentNetworkPanel) {
                networkIndex = index
                networkLastIndex = bridge.agentNetworkPanelOnLeft ? 0 : taskWorkspaceBody.count - 1
                break
            }
        }
        if (networkIndex >= 0 && networkIndex !== networkLastIndex)
            taskWorkspaceBody.moveItem(networkIndex, networkLastIndex)
    }

    ThemeTokens {
        id: themeTokens
        themeName: bridge.appearanceTheme
        light: bridge.isLightTheme
        compact: bridge.density === "compact"
        motion: bridge.motionEnabled
    }
    GlassCard {
        anchors.fill: parent
        objectName: "conversationPlate"
        materialRole: bridge.mode === "chat" ? "reading" : "neutral"
        glass: readingPlate
        surface: !readingPlate && themeTokens.jubileeTheme ? "#48091A27" : "transparent"
        inset: bridge.mode === "chat" ? 14 : 6
        ColumnLayout {
            anchors.fill: parent
            spacing: (bridge.mode === "chat" ? 10 : 6) * root.host.densityScale
            TranscriptFind {
                id: findBar
                events: root.host.chatTranscriptEvents
                language: root.host.lang
                textScale: root.host.textScale
                tokens: themeTokens
                Layout.fillWidth: true
                Layout.preferredHeight: Math.max(root.headerCoreSize, implicitHeight)
                onDismiss: root.closeFind(true)
                onReveal: transcript.revealMatch()
            }
            RowLayout {
                objectName: "forgeConversationHeader"
                visible: bridge.mode === "chat" && !root.finding
                Layout.fillWidth: true
                spacing: 9 * root.host.densityScale
                Text {
                    objectName: "conversationTitle"
                    textFormat: Text.PlainText
                    text: root.chatTitle || (transcript.count ? root.host.tr("Диалог", "Conversation")
                        : root.host.tr("Новый чат", "New chat"))
                    color: themeTokens.ink
                    font.family: themeTokens.display
                    font.bold: true
                    font.pixelSize: Math.round(15 * root.host.textScale)
                    elide: Text.ElideRight
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0
                    Layout.leftMargin: 6
                }
                Text {
                    visible: bridge.running && root.width >= 660
                    text: root.host.displayStatusText
                    textFormat: Text.PlainText
                    color: themeTokens.ink2
                    font.pixelSize: Math.round(10 * root.host.textScale)
                    elide: Text.ElideRight
                    Layout.maximumWidth: root.width * 0.3
                }
                Button {
                    id: findButton
                    objectName: "openTranscriptFind"
                    visible: root.canFind
                    Layout.preferredWidth: root.width < 600 ? 34 : 92
                    Layout.preferredHeight: 34
                    padding: 0
                    Accessible.name: root.host.tr("Найти в чате", "Find in chat") + " · Ctrl+F"
                    ToolTip.visible: hovered
                    ToolTip.text: Accessible.name
                    onClicked: root.openFind()
                    background: Rectangle {
                        radius: themeTokens.radiusControl
                        color: findButton.hovered ? themeTokens.primaryTint : themeTokens.surface2
                        border.width: findButton.visualFocus ? 2 : 1
                        border.color: findButton.visualFocus ? themeTokens.primaryInk : themeTokens.controlLine
                    }
                    contentItem: Item {
                        Row {
                            anchors.centerIn: parent
                            spacing: 4
                            SmartIcon {
                                width: 24
                                height: 24
                                kind: "search"
                                accent: themeTokens.primaryInk
                                ring: "transparent"
                            }
                            Text {
                                anchors.verticalCenter: parent.verticalCenter
                                visible: root.width >= 600
                                text: "Ctrl+F"
                                font.family: themeTokens.mono
                                font.pixelSize: 11
                                color: themeTokens.ink2
                            }
                        }
                    }
                }
                Button {
                    objectName: "headerScrollToLatestButton"
                    visible: transcript.count > 0 && !transcript.atYEnd && !root.graphOnly
                    Layout.preferredWidth: visible ? 30 * root.host.densityScale : 0
                    Layout.preferredHeight: 30 * root.host.densityScale
                    Accessible.name: root.host.tr("Прокрутить к последнему сообщению", "Scroll to latest message")
                    onClicked: root.scrollToLatest()
                    background: Rectangle {
                        radius: themeTokens.radiusPill
                        color: parent.hovered ? themeTokens.aquaTint : themeTokens.surface2
                        border.color: themeTokens.lineStrong
                    }
                    contentItem: Text {
                        text: "↓"
                        color: themeTokens.primaryDeep
                        font.pixelSize: Math.round(15 * root.host.textScale)
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                    }
                }
                Button {
                    id: graphToggle
                    objectName: "chatGraphToggle"
                    readonly property bool expanded: root.chatGraphOpen
                    Layout.preferredHeight: 34
                    Layout.preferredWidth: graphLabel.implicitWidth + 57
                    Accessible.name: expanded ? root.host.tr("Скрыть граф агентов", "Hide agent graph")
                        : root.host.tr("Показать граф агентов", "Show agent graph")
                    Accessible.description: "Ctrl+Shift+G"
                    Accessible.checkable: true
                    Accessible.checked: expanded
                    ToolTip.visible: hovered || visualFocus
                    ToolTip.delay: 450
                    ToolTip.text: Accessible.name + " · Ctrl+Shift+G"
                    onClicked: root.toggleChatGraph()
                    Keys.onReturnPressed: click()
                    background: Rectangle {
                        radius: themeTokens.radiusControl
                        color: graphToggle.expanded ? themeTokens.primaryTint
                            : graphToggle.hovered ? themeTokens.surface3 : themeTokens.surface2
                        border.color: graphToggle.visualFocus ? themeTokens.primaryInk : themeTokens.line
                        border.width: graphToggle.visualFocus ? 2 : 1
                    }
                    contentItem: Item {
                        Row {
                            anchors.centerIn: parent
                            spacing: 4
                            SmartIcon {
                                width: 32
                                height: width
                                kind: root.graphOnly ? "chat" : "subagents"
                                accent: graphToggle.expanded ? themeTokens.primaryInk : themeTokens.lilacInk
                                ring: "transparent"
                            }
                            Text {
                                id: graphLabel
                                anchors.verticalCenter: parent.verticalCenter
                                text: root.graphOnly ? root.host.tr("К чату", "Back to chat")
                                    : graphToggle.expanded ? root.host.tr("Скрыть граф", "Hide graph")
                                    : root.host.tr("Граф агентов", "Agent graph")
                                color: graphToggle.expanded ? themeTokens.primaryInk : themeTokens.ink2
                                font.family: themeTokens.text
                                font.pixelSize: Math.round(10.5 * root.host.textScale)
                                font.bold: graphToggle.expanded
                            }
                        }
                    }
                }
            }
            TaskWorkspaceTabs {
                objectName: "forgeWorkspaceTabs"
                visible: bridge.mode !== "chat"
                Layout.fillWidth: true
                Layout.preferredHeight: visible ? 38 * root.host.densityScale : 0
                host: root.host
                networkToggleVisible: root.width >= root.networkPanelMinimumWorkspaceWidth
                onActivated: root.activateWorkspaceTab(key)
            }
            TaskProgressStrip {
                objectName: "forgeTaskProgressStrip"
                visible: bridge.mode !== "chat" && root.host.hasCurrentTask
                Layout.fillWidth: true
                Layout.preferredHeight: visible ? 30 * root.host.densityScale : 0
                host: root.host
            }
            Rectangle {
                visible: !root.finding
                Layout.fillWidth: true
                height: 1
                color: themeTokens.rule
            }
            SplitView {
                id: taskWorkspaceBody
                objectName: "forgeTaskSplit"
                Layout.fillWidth: true
                Layout.fillHeight: true
                orientation: Qt.Horizontal
                spacing: 4 * root.host.densityScale
                handle: Rectangle {
                    objectName: "forgeTaskSplitHandle"
                    implicitWidth: 8 * root.host.densityScale
                    implicitHeight: 28 * root.host.densityScale
                    radius: width / 2
                    color: "transparent"
                    Rectangle {
                        anchors.centerIn: parent
                        width: taskWorkspaceBody.resizing ? 3 : 2
                        height: taskWorkspaceBody.resizing ? 42 : 28
                        radius: width / 2
                        color: taskWorkspaceBody.resizing ? themeTokens.aqua : themeTokens.lineStrong
                        Behavior on height {
                            NumberAnimation {
                                duration: bridge.motionEnabled ? 150 : 0
                                easing.type: Easing.OutCubic
                            }
                        }
                    }
                }
                onResizingChanged: {
                    if (!resizing && agentNetworkPanel.visible && !root.graphOnly)
                        bridge.saveAgentNetworkPanelWidth(agentNetworkPanel.width)
                }

                Item {
                    id: chatPane
                    objectName: "forgeChatPane"
                    visible: !root.graphOnly
                    SplitView.fillWidth: !root.graphOnly
                    SplitView.fillHeight: true
                    SplitView.minimumWidth: (bridge.mode === "chat" ? 300 : 390)
                        * root.host.densityScale

                    GlassCard {
                        anchors.fill: parent
                        visible: bridge.mode !== "chat"
                        inset: 0
                        glass: true
                        compositionRole: "chat"
                        glassTint: themeTokens.aquaTint
                    }

                    ListView {
                id: transcript
                objectName: "chatTranscript"
                anchors.centerIn: parent
                width: Math.max(0, Math.min(parent.width - 20 * root.host.densityScale,
                    bridge.mode === "chat" ? root.host.readingWidth : parent.width))
                height: Math.max(0, parent.height - 20 * root.host.densityScale)
                clip: true
                spacing: 9 * root.host.densityScale
                model: root.host.chatTranscriptEvents
                boundsBehavior: Flickable.StopAtBounds
                property bool followTail: true
                function place(y) {
                    const last = originY + Math.max(0, contentHeight - height)
                    contentY = Math.max(originY, Math.min(last, y))
                }
                function revealMatch() {
                    if (!findBar.hit) return
                    positionViewAtIndex(findBar.hit.row, ListView.Beginning)
                    // Resolve the current match after the delegate is created.
                    Qt.callLater(transcript.centerMatch)
                }
                function centerMatch() {
                    if (!findBar.hit) return
                    forceLayout()
                    const item = itemAtIndex(findBar.hit.row)
                    if (item) item.centerSelection()
                }
                function alignLatest() {
                    if (visible && count && followTail && !root.finding && !moving && !atYEnd)
                        positionViewAtEnd()
                }
                onWidthChanged: if (root.finding) Qt.callLater(transcript.revealMatch)
                onHeightChanged: {
                    if (root.finding) Qt.callLater(transcript.revealMatch)
                    else if (followTail) Qt.callLater(transcript.alignLatest)
                }
                onContentHeightChanged: if (followTail) Qt.callLater(transcript.alignLatest)
                onMovementStarted: followTail = false
                onMovementEnded: followTail = !root.finding && atYEnd
                onCountChanged: if (followTail) root.scrollToLatest()
                ScrollBar.vertical: ScrollBar {
                    policy: ScrollBar.AsNeeded
                    onPressedChanged: transcript.followTail = !pressed && !root.finding && transcript.atYEnd
                }
                delegate: Item {
                    id: messageRow
                    required property var modelData
                    required property int index
                    readonly property bool isMatch: !!findBar.hit && findBar.hit.row === index

                    function centerSelection() {
                        const editor = messageBubble.item && messageBubble.item.matchEditor
                        if (!isMatch || !editor) return
                        editor.select(findBar.hit.start, findBar.hit.end)
                        const glyph = editor.positionToRectangle(findBar.hit.start)
                        const point = editor.mapToItem(transcript.contentItem, glyph.x, glyph.y)
                        transcript.place(point.y - (transcript.height - glyph.height) / 2)
                    }
                    property bool fromUser: (modelData.data || {}).role === "user"
                    property bool toolGroup: modelData.kind === "toolGroup"
                    property bool activityMetaOnly: toolGroup && modelData.activityMetaOnly === true
                    property bool toolGroupExpanded: toolGroup
                        && (modelData.singleAction === true
                            || root.host.expandedToolGroups[String(modelData.groupId)] === true)
                    property var eventData: modelData.data || ({})
                    property var metrics: eventData.metrics || ({})
                    width: transcript.width
                    height: toolGroup
                        ? actionContent.height + 6 : messageBubble.height + 6
                    Behavior on height {
                        enabled: !root.finding
                        NumberAnimation {
                            duration: bridge.motionEnabled ? 170 : 0
                            easing.type: Easing.OutCubic
                        }
                    }
                    Loader {
                        id: messageBubble
                        active: !messageRow.toolGroup
                        width: Math.max(0, messageRow.width - 12) // reserve the scrollbar
                        sourceComponent: TranscriptMessage {
                            host: root.host
                            tokens: themeTokens
                            message: messageRow.modelData
                            userMessage: messageRow.fromUser
                            match: messageRow.isMatch ? findBar.hit : null
                            viewport: transcript
                        }
                    }
                    Item {
                        id: actionContent
                        visible: messageRow.toolGroup
                        x: 0
                        y: 0
                        width: Math.min(messageRow.width * 0.88, 820)
                        height: actionColumn.implicitHeight
                        ColumnLayout {
                            id: actionColumn
                            width: parent.width
                            spacing: 3 * root.host.densityScale
                            RowLayout {
                                visible: messageRow.activityMetaOnly
                                Layout.fillWidth: true
                                Layout.preferredHeight: 21 * root.host.densityScale
                                spacing: 9
                                Text {
                                    text: root.host.chatActivityDuration(messageRow.metrics)
                                    visible: text.length > 0
                                    color: themeTokens.ink3
                                    font.family: themeTokens.text
                                    font.pixelSize: Math.round(9 * root.host.textScale)
                                }
                                Text {
                                    text: root.host.chatActivityRate(messageRow.metrics)
                                    visible: text.length > 0
                                    color: themeTokens.ink4
                                    font.family: themeTokens.mono
                                    font.pixelSize: Math.round(8.5 * root.host.textScale)
                                }
                            }
                            Button {
                                objectName: "toggleToolCallsGroup_" + messageRow.modelData.groupId
                                visible: messageRow.modelData.singleAction !== true && !messageRow.activityMetaOnly
                                Accessible.name: root.host.tr("Показать или скрыть действия агента", "Show or hide agent actions")
                                Layout.fillWidth: true
                                Layout.preferredHeight: 23 * root.host.densityScale
                                onClicked: root.host.toggleToolGroup(messageRow.modelData.groupId)
                                background: Item {}
                                contentItem: RowLayout {
                                    spacing: 6
                                    Text {
                                        text: root.host.chatActivityDuration(messageRow.metrics)
                                        color: themeTokens.ink3
                                        font.family: themeTokens.text
                                        font.pixelSize: Math.round(9.5 * root.host.textScale)
                                        visible: text.length > 0
                                    }
                                    Text {
                                        text: root.host.chatActivityRate(messageRow.metrics)
                                        color: themeTokens.ink4
                                        font.family: themeTokens.mono
                                        font.pixelSize: Math.round(8.5 * root.host.textScale)
                                        visible: text.length > 0
                                    }
                                    Text {
                                        text: root.host.tr("Действия агента · ", "Agent actions · ")
                                            + (messageRow.modelData.toolEvents || []).length
                                        color: themeTokens.ink3
                                        font.family: themeTokens.text
                                        font.pixelSize: Math.round(9 * root.host.textScale)
                                        visible: root.host.chatActivityDuration(messageRow.metrics).length === 0
                                            && root.host.chatActivityRate(messageRow.metrics).length === 0
                                    }
                                    Text {
                                        text: "· " + (messageRow.modelData.toolEvents || []).length
                                            + root.host.tr(" действий", " actions")
                                        color: themeTokens.ink4
                                        font.family: themeTokens.text
                                        font.pixelSize: Math.round(8 * root.host.textScale)
                                        visible: root.host.chatActivityDuration(messageRow.metrics).length > 0
                                            || root.host.chatActivityRate(messageRow.metrics).length > 0
                                        Layout.fillWidth: true
                                    }
                                    Text {
                                        text: "›"
                                        rotation: messageRow.toolGroupExpanded ? 270 : 90
                                        color: themeTokens.ink4
                                        font.pixelSize: Math.round(10 * root.host.textScale)
                                    }
                                }
                            }
                            Repeater {
                                model: messageRow.modelData.toolEvents || []
                                delegate: ColumnLayout {
                                    id: actionRow
                                    required property var modelData
                                    required property int index
                                    property var actionData: modelData.data || ({})
                                    property bool codeDetails: ["file_edit", "terminal"].indexOf(
                                        String(actionData.action_type || "").toLowerCase()) >= 0
                                    property bool detailsOpen: root.host.expandedActionDetails[
                                        String(messageRow.modelData.groupId) + ":" + String(index)] === true
                                    visible: messageRow.toolGroupExpanded
                                    Layout.fillWidth: true
                                    spacing: 1
                                    Button {
                                        Layout.fillWidth: true
                                        Layout.preferredHeight: 23 * root.host.densityScale
                                        onClicked: root.host.toggleActionDetails(messageRow.modelData.groupId, index)
                                        background: Item {}
                                        contentItem: RowLayout {
                                            spacing: 6
                                            FileTypeIcon {
                                                path: String(actionRow.actionData.path || "")
                                                kind: {
                                                    const type = String(actionRow.actionData.action_type || "")
                                                    const action = String(actionRow.actionData.action || actionRow.actionData.name || "")
                                                    if (type === "tool" && action === "web_search") return "search"
                                                    if (type === "tool" && action === "browser") return "browser"
                                                    return type
                                                }
                                                size: Math.round(18 * root.host.densityScale)
                                            }
                                            Text {
                                                text: root.host.chatActionTitle(actionRow.modelData)
                                                color: themeTokens.aquaInk
                                                font.family: themeTokens.text
                                                font.pixelSize: Math.round(9 * root.host.textScale)
                                                elide: Text.ElideRight
                                                Layout.fillWidth: true
                                            }
                                            Text {
                                                text: actionRow.actionData.status === "succeeded"
                                                    ? root.host.tr("Готово", "Done")
                                                    : actionRow.actionData.status === "failed"
                                                        ? root.host.tr("Ошибка", "Failed")
                                                        : String(actionRow.actionData.status || "")
                                                color: actionRow.actionData.status === "failed"
                                                    ? themeTokens.fail : themeTokens.ink4
                                                font.family: themeTokens.text
                                                font.pixelSize: Math.round(8.5 * root.host.textScale)
                                            }
                                            RowLayout {
                                                spacing: 3
                                                visible: Number(actionRow.actionData.added) > 0
                                                    || Number(actionRow.actionData.removed) > 0
                                                Text {
                                                    visible: Number(actionRow.actionData.added) > 0
                                                    text: "+" + Number(actionRow.actionData.added)
                                                    color: themeTokens.mint
                                                    font.family: themeTokens.mono
                                                    font.pixelSize: Math.round(8 * root.host.textScale)
                                                }
                                                Text {
                                                    visible: Number(actionRow.actionData.removed) > 0
                                                    text: "−" + Number(actionRow.actionData.removed)
                                                    color: themeTokens.fail
                                                    font.family: themeTokens.mono
                                                    font.pixelSize: Math.round(8 * root.host.textScale)
                                                }
                                            }
                                            Text {
                                                text: "›"
                                                rotation: actionRow.detailsOpen ? 270 : 0
                                                color: themeTokens.ink4
                                                font.pixelSize: Math.round(10 * root.host.textScale)
                                            }
                                        }
                                    }
                                    Text {
                                        visible: actionRow.detailsOpen
                                            && root.host.formatChatActionDetails(actionRow.modelData).length > 0
                                        text: root.host.formatChatActionDetails(actionRow.modelData)
                                        color: themeTokens.ink4
                                        font.family: actionRow.codeDetails ? themeTokens.mono : themeTokens.text
                                        font.pixelSize: Math.round(8.5 * root.host.textScale)
                                        wrapMode: Text.Wrap
                                        textFormat: Text.PlainText
                                        Layout.fillWidth: true
                                        Layout.leftMargin: 15
                                    }
                                }
                            }
                        }
                    }
                }
                Button {
                    objectName: "scrollToLatestButton"
                    visible: bridge.mode !== "chat" && transcript.count > 0 && !transcript.atYEnd
                    anchors.right: parent.right
                    anchors.bottom: parent.bottom
                    anchors.rightMargin: 18 * root.host.densityScale
                    anchors.bottomMargin: 16 * root.host.densityScale
                    z: 20
                    width: 34 * root.host.densityScale
                    height: width
                    Accessible.name: root.host.tr("Прокрутить к последнему сообщению", "Scroll to latest message")
                    onClicked: root.scrollToLatest()
                    background: Rectangle {
                        radius: themeTokens.radiusPill
                        color: parent.hovered ? themeTokens.aqua : themeTokens.surface3
                        border.color: themeTokens.lineStrong
                    }
                    contentItem: Text {
                        text: "↓"
                        color: themeTokens.primaryDeep
                        font.pixelSize: Math.round(15 * root.host.textScale)
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                    }
                }
                        StarterPanel {
                            anchors.fill: parent
                            visible: transcript.count === 0 && !bridge.running
                            host: root.host
                            tokens: themeTokens
                            onProjectRequested: root.projectFolderRequested()
                        }
                    }
                }

                AgentNetworkPanel {
                    id: agentNetworkPanel
                    objectName: "forgeAgentNetwork"
                    host: root.host
                    showConfiguredAgentsWhenIdle: bridge.mode === "chat"
                    visible: bridge.mode === "chat" ? root.chatGraphOpen && (root.canSplitChat || root.graphOnly)
                        : root.width >= root.networkPanelMinimumWorkspaceWidth && bridge.agentNetworkPanelVisible
                    SplitView.fillWidth: root.graphOnly
                    SplitView.preferredWidth: visible
                        ? Math.min(bridge.agentNetworkPanelWidth,
                            Math.max(bridge.mode === "chat" ? 260 : 340,
                                root.width * 0.43)) : 0
                    SplitView.minimumWidth: visible
                        ? (bridge.mode === "chat" ? 260 : 340) : 0
                    SplitView.maximumWidth: root.graphOnly ? taskWorkspaceBody.width : 760
                    SplitView.fillHeight: true
                }
            }
            Connections {
                target: bridge
                function onAgentNetworkPanelPositionChanged() {
                    Qt.callLater(root.syncAgentNetworkPanelOrder)
                }
            }
            RowLayout {
                visible: bridge.running || (bridge.mode !== "chat" && root.host.hasCurrentTask)
                Layout.fillWidth: true
                spacing: 10 * root.host.densityScale
                Rectangle {
                    Layout.fillWidth: true
                    height: 2
                    color: themeTokens.recess
                    Rectangle {
                        objectName: "forgeProgressFill"
                        width: parent.width * root.host.displayProgressPercent / 100
                        height: 2
                        color: themeTokens.ember
                        Behavior on width { NumberAnimation { duration: bridge.motionEnabled ? 250 : 0 } }
                    }
                }
                Text {
                    text: root.host.displayProgress
                    color: themeTokens.mist
                    font.family: themeTokens.mono
                    font.pixelSize: Math.round(9.5 * root.host.textScale)
                    Layout.preferredWidth: 90
                    horizontalAlignment: Text.AlignRight
                }
            }
        }
    }

    Component.onCompleted: Qt.callLater(root.syncAgentNetworkPanelOrder)
}
