pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window
import "GeniusNavigation.js" as Genius

Item {
    id: root

    property string language: "ru"
    property real textScale: 1
    property real densityScale: 1
    property string editorContents: ""
    property string activePage: "forge"
    property bool projectsExpanded: false
    property bool collapsed: false
    property bool motionEnabled: false
    property bool pendingDraft: false
    property var drafts: null
    property string draftLifetime: ""
    readonly property bool searching: historySearch.activeFocus
    signal searchDismissed()
    property string renameSessionId: ""
    property string renameTitle: ""
    signal chooseProjectRequested()
    signal newChatRequested()
    signal chatOpened()
    signal navigateRequested(string page)
    signal collapseRequested()
    signal expandRequested()
    signal hoverLabelChanged(var target, string label, bool active)

    // Only search titles already supplied by this project. Keep the editor's
    // raw text intact: trimming it on each edit would swallow word separators.
    readonly property string chatFilter: Genius.normalize(historySearch.text)
    readonly property var visibleChats: {
        const rows = bridge.chatSessions
        if (!chatFilter) return rows
        const words = chatFilter.split(/\s+/)
        return rows.filter(function(row) {
            const title = Genius.normalize(row.title)
            return words.every(function(word) { return title.includes(word) })
        })
    }
    readonly property bool shortRail: height < 710
    readonly property bool pinned: bridge.attachments.length > 0
        || bridge.synapseDraftPending === true || bridge.floatingDraftPending === true
    // Text alone can follow an ordinary chat. Never move files, task input
    // or an active IME composition. Provider changes still use the full guard.
    readonly property bool staged: pendingDraft || pinned
    readonly property bool navigationBlocked: pinned || (!!drafts && !drafts.canSwitch)
        || (pendingDraft && (!drafts || bridge.mode !== "chat"))
    readonly property bool parkedNewChat: !!drafts && drafts.has("")
    // A refresh may reorder the list. Never open a different conversation just
    // because it moved into the same position while the user was searching.
    property string highlightedId: ""
    readonly property int highlightedIndex: highlightedId
        ? visibleChats.findIndex(row => row.id === highlightedId)
        : chatFilter && visibleChats.length ? 0 : -1
    readonly property var highlightedChat: visibleChats[highlightedIndex] || null
    onChatFilterChanged: highlightedId = ""
    onHighlightedIndexChanged: {
        if (historySearch.activeFocus)
            Qt.callLater(root.revealHighlight)
    }
    readonly property var otherProjects: bridge.recentProjects.filter(function(row) {
        return !row.active
    })

    function revealHighlight() {
        if (highlightedIndex >= 0)
            chatList.positionViewAtIndex(highlightedIndex, ListView.Contain)
        else
            chatList.positionViewAtBeginning()
    }

    function focusSearch() {
        historySearch.forceActiveFocus(Qt.ShortcutFocusReason)
        historySearch.selectAll()
        revealHighlight()
    }

    function resetSearch() {
        highlightedId = ""
        historySearch.clear()
        chatList.positionViewAtBeginning()
    }

    function stepResult(step) {
        const count = visibleChats.length
        if (!count) return
        const current = highlightedIndex < 0 && step < 0 ? 0 : highlightedIndex
        highlightedId = visibleChats[(current + step + count) % count].id
    }

    function canOpen(row) {
        return !!row && !bridge.running && !navigationBlocked
    }

    function openChat(row) {
        if (!canOpen(row) || renameSessionId) return
        const sessionId = row.id
        bridge.openChatSession(sessionId)
        // The bridge may reject a missing or unreadable transcript.
        if (bridge.activeSessionId === sessionId)
            root.chatOpened()
    }

    function dateGroupLabel(key) {
        if (key === "today")
            return root.tr("СЕГОДНЯ", "TODAY")
        if (key === "yesterday")
            return root.tr("ВЧЕРА", "YESTERDAY")
        if (key === "this_week")
            return root.tr("НА ЭТОЙ НЕДЕЛЕ", "THIS WEEK")
        return root.tr("РАНЬШЕ", "EARLIER")
    }

    function beginChatRename(row) {
        if (!canOpen(row) || renameSessionId) return
        root.renameTitle = String(row.title || "")
        root.renameSessionId = row.id
    }

    function finishChatRename(commit) {
        const sessionId = root.renameSessionId
        if (!sessionId)
            return
        const title = root.renameTitle.trim()
        root.renameSessionId = ""
        root.renameTitle = ""
        const current = visibleChats.find(row => row.id === sessionId)
        if (commit && title && !bridge.running && current && current.title !== title)
            bridge.renameChatSession(sessionId, title)
    }

    ThemeTokens {
        id: themeTokens
        themeName: bridge.appearanceTheme
        light: bridge.isLightTheme
        compact: bridge.density === "compact"
    }

    // One destination control for both groups. The stripe, weight and
    // selected semantics make the current location independent of hue.
    component Destination: Button {
        id: destination
        required property var modelData
        readonly property bool current: root.activePage === modelData.key
        readonly property color accent: modelData.key === "explore" ? themeTokens.cobaltInk
            : modelData.key === "orchestrate" ? themeTokens.lilacInk
            : modelData.key === "files" ? themeTokens.amberInk
            : modelData.key === "agents" ? themeTokens.mintInk : themeTokens.primaryInk

        objectName: "sidebarDestination_" + modelData.key
        Layout.fillWidth: true
        Layout.minimumWidth: 0
        Layout.preferredHeight: (root.shortRail ? 34 : 39) * root.densityScale
        padding: 0
        leftPadding: 6
        rightPadding: 6
        Accessible.name: root.language === "en" ? modelData.labelEn : modelData.label
        Accessible.selected: current
        onClicked: root.navigateRequested(modelData.key)
        background: Rectangle {
            radius: themeTokens.radiusControl
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop {
                    position: 0
                    color: destination.current || destination.down ? themeTokens.railActive
                        : destination.hovered ? themeTokens.railHover : "transparent"
                }
                GradientStop { position: 1; color: destination.current ? themeTokens.railHover : "transparent" }
            }
            border.width: destination.visualFocus ? 2 : 1
            border.color: destination.visualFocus ? themeTokens.primaryInk
                : destination.current ? themeTokens.railLine : "transparent"
            Rectangle {
                x: 2
                anchors.verticalCenter: parent.verticalCenter
                radius: 2
                width: 3
                height: destination.current ? 19 : destination.hovered ? 9 : 0
                color: destination.accent
                Behavior on height {
                    enabled: root.motionEnabled
                    NumberAnimation { duration: 155; easing.type: Easing.OutCubic }
                }
            }
        }
        contentItem: RowLayout {
            spacing: 6
            SmartIcon {
                objectName: destination.modelData.key === "files" ? "notebookIcon" : ""
                Layout.preferredWidth: 33
                Layout.preferredHeight: 33
                kind: destination.modelData.icon
                ring: "transparent"
                accent: destination.accent
                scale: !root.motionEnabled ? 1 : destination.down ? 0.88 : destination.hovered ? 1.09 : 1
                Behavior on scale {
                    enabled: root.motionEnabled
                    NumberAnimation { duration: 130; easing.type: Easing.OutCubic }
                }
            }
            Text {
                Layout.fillWidth: true
                Layout.minimumWidth: 0
                text: destination.Accessible.name
                color: destination.current || destination.hovered ? themeTokens.railInk : themeTokens.ink2
                font.family: themeTokens.text
                font.pixelSize: Math.round(12 * root.textScale)
                font.bold: destination.current
                elide: Text.ElideRight
            }
        }
    }

    GlassCard {
        objectName: "sidebarSurface"
        materialRole: "navigation"
        anchors.fill: parent
        dark: true
        radius: Window.window && Window.window.aureaComposition === true ? themeTokens.radius : 0
        inset: 0

        ColumnLayout {
            objectName: "sidebarContent"
            anchors.fill: parent
            visible: !root.collapsed
            anchors.leftMargin: 10 * root.densityScale
            anchors.rightMargin: 11 * root.densityScale
            anchors.topMargin: 10 * root.densityScale
            anchors.bottomMargin: 10 * root.densityScale
            spacing: (root.shortRail ? 5 : 7) * root.densityScale

            RowLayout {
                objectName: "sidebarHeader"
                Layout.fillWidth: true
                spacing: 8
                Button {
                    id: newChatButton
                    objectName: "newChatButton"
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0
                    Layout.preferredHeight: 41 * root.densityScale
                    padding: 0
                    leftPadding: 8
                    rightPadding: 8
                    enabled: !bridge.running && !root.navigationBlocked
                    Accessible.name: root.parkedNewChat ? root.tr("К черновику", "Resume draft")
                        : root.tr("Новый чат", "New chat")
                    Accessible.description: root.parkedNewChat ? root.draftLifetime : "Ctrl+N"
                    ToolTip.visible: hovered || visualFocus
                    ToolTip.text: Accessible.name + " · " + Accessible.description
                    onClicked: root.newChatRequested()
                    scale: root.motionEnabled && down ? 0.96 : 1
                    Behavior on scale {
                        enabled: root.motionEnabled
                        NumberAnimation { duration: 120; easing.type: Easing.OutCubic }
                    }
                    background: Rectangle {
                        radius: themeTokens.radiusInner
                        border.color: newChatButton.visualFocus ? themeTokens.ink : themeTokens.railLine
                        border.width: newChatButton.visualFocus ? 2 : 1
                        gradient: Gradient {
                            orientation: Gradient.Horizontal
                            GradientStop {
                                position: 0
                                color: !newChatButton.enabled ? themeTokens.railHover
                                    : newChatButton.down ? themeTokens.newChatEnd : themeTokens.newChatStart
                            }
                            GradientStop {
                                position: 1
                                color: !newChatButton.enabled ? themeTokens.railLine
                                    : newChatButton.hovered ? themeTokens.newChatStart : themeTokens.newChatEnd
                                Behavior on color {
                                    enabled: root.motionEnabled
                                    ColorAnimation { duration: 160 }
                                }
                            }
                        }
                    }
                    contentItem: RowLayout {
                        spacing: 6
                        SmartIcon {
                            objectName: "newChatIcon"
                            Layout.preferredWidth: 30
                            Layout.preferredHeight: 30
                            kind: "chat"
                            accent: newChatButton.enabled ? themeTokens.actionInk : themeTokens.railInk2
                            ring: "transparent"
                        }
                        Text {
                            Layout.fillWidth: true
                            Layout.minimumWidth: 0
                            text: newChatButton.Accessible.name
                            elide: Text.ElideRight
                            color: newChatButton.enabled ? themeTokens.actionInk : themeTokens.railInk2
                            font.family: themeTokens.text
                            font.pixelSize: Math.round(12 * root.textScale)
                            font.weight: Font.Bold
                        }
                        Text {
                            visible: newChatButton.width > 145 && !root.parkedNewChat
                            text: "+"
                            color: newChatButton.enabled ? themeTokens.actionInk : themeTokens.railInk2
                            font.family: themeTokens.text
                            font.pixelSize: 20
                            Accessible.ignored: true
                        }
                    }
                }
                Button {
                    id: collapseButton
                    objectName: "collapseChatHistoryButton"
                    Layout.preferredWidth: 32
                    Layout.preferredHeight: 32
                    Accessible.name: root.tr("Скрыть боковую панель", "Hide sidebar")
                    onHoveredChanged: root.hoverLabelChanged(
                        collapseButton, Accessible.name, hovered)
                    onClicked: root.collapseRequested()
                    background: Rectangle {
                        radius: 9
                        color: parent.hovered ? themeTokens.railHover : "transparent"
                        border.color: parent.visualFocus ? themeTokens.primaryInk : "transparent"
                    }
                    contentItem: Text {
                        text: "‹"
                        color: themeTokens.railInk2
                        font.family: themeTokens.text
                        font.pixelSize: Math.round(21 * root.textScale)
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                    }
                }
            }

            ColumnLayout {
                objectName: "sidebarPrimaryNavigation"
                Layout.fillWidth: true
                spacing: 2 * root.densityScale
                Repeater {
                    model: [
                        { key: "forge", label: "Чат", labelEn: "Chat", icon: "chat" },
                        { key: "explore", label: "Deep Research", labelEn: "Deep Research", icon: "search" },
                        { key: "orchestrate", label: "Orchestrate", labelEn: "Orchestrate", icon: "plan" }
                    ]
                    delegate: Destination {}
                }
            }

            Rectangle {
                Layout.fillWidth: true
                height: 1
                color: themeTokens.navRule
            }

            ColumnLayout {
                objectName: "sidebarProjectNavigation"
                Layout.fillWidth: true
                spacing: 2 * root.densityScale
                Repeater {
                    model: [
                        { key: "files", label: "Файлы и редактор", labelEn: "Files & editor", icon: "notebook" },
                        { key: "agents", label: "Агенты", labelEn: "Agents", icon: "subagents" }
                    ]
                    delegate: Destination {}
                }
            }

            Rectangle {
                Layout.fillWidth: true
                height: 1
                color: themeTokens.navRule
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: 4
                Text {
                    text: root.tr("ПРОЕКТЫ", "PROJECTS")
                    color: themeTokens.railInk2
                    font.family: themeTokens.mono
                    font.pixelSize: Math.round(9.5 * root.textScale)
                    font.letterSpacing: 1
                    Layout.fillWidth: true
                }
                Text {
                    text: bridge.recentProjects.length
                    color: themeTokens.railInk2
                    font.family: themeTokens.mono
                    font.pixelSize: Math.round(9.5 * root.textScale)
                }
                Button {
                    id: addProjectButton
                    objectName: "addProjectButton"
                    text: "+"
                    Accessible.name: root.tr("Открыть или создать проект", "Open or create a project")
                    onHoveredChanged: root.hoverLabelChanged(
                        addProjectButton, Accessible.name, hovered)
                    enabled: !bridge.running && !bridge.terminalBusy
                    onClicked: root.chooseProjectRequested()
                    Layout.preferredWidth: 34
                    Layout.preferredHeight: 30 * root.densityScale
                    background: Rectangle {
                        radius: 9
                        color: parent.hovered ? themeTokens.railActive : themeTokens.railHover
                        border.color: parent.visualFocus ? themeTokens.primaryInk : themeTokens.railLine
                    }
                    contentItem: Text {
                        text: parent.text
                        color: themeTokens.mintInk
                        font.pixelSize: Math.round(18 * root.textScale)
                        font.weight: Font.Medium
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                    }
                }
            }

            Button {
                id: activeProjectButton
                objectName: "activeProjectButton"
                Layout.fillWidth: true
                Layout.preferredHeight: 50 * root.densityScale
                enabled: root.otherProjects.length > 0
                onClicked: root.projectsExpanded = !root.projectsExpanded
                Accessible.name: root.tr("Переключить недавние проекты", "Toggle recent projects")
                onHoveredChanged: root.hoverLabelChanged(
                    activeProjectButton, bridge.projectPath, hovered)
                background: Rectangle {
                    radius: 11
                    color: root.projectsExpanded ? themeTokens.railActive : themeTokens.railHover
                    border.color: parent.visualFocus ? themeTokens.primaryInk : root.projectsExpanded ? themeTokens.railLine : "transparent"
                }
                contentItem: RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 10
                    anchors.rightMargin: 9
                    spacing: 9
                    Rectangle {
                        Layout.preferredWidth: 28
                        Layout.preferredHeight: 28
                        radius: 9
                        color: themeTokens.railActive
                        Text {
                            anchors.centerIn: parent
                            text: "▣"
                            color: themeTokens.mintInk
                            font.pixelSize: Math.round(16 * root.textScale)
                        }
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 1
                        Text {
                            text: bridge.projectName
                            textFormat: Text.PlainText
                            color: themeTokens.railInk
                            font.family: themeTokens.text
                            font.pixelSize: Math.round(10.5 * root.textScale)
                            font.bold: true
                            elide: Text.ElideRight
                            Layout.fillWidth: true
                        }
                        Text {
                            text: root.tr("Текущий проект", "Current project")
                            color: themeTokens.railInk2
                            font.family: themeTokens.text
                            font.pixelSize: Math.round(8.5 * root.textScale)
                            Layout.fillWidth: true
                        }
                    }
                    Text {
                        text: root.otherProjects.length
                            ? root.projectsExpanded ? "⌃" : "⌄"
                            : "·"
                        color: themeTokens.railInk2
                        font.pixelSize: 15
                    }
                }
            }

            ListView {
                id: projectList
                objectName: "recentProjectList"
                Layout.fillWidth: true
                Layout.preferredHeight: root.projectsExpanded && root.otherProjects.length
                    ? Math.min(root.shortRail ? 72 : 124, Math.max(36, root.otherProjects.length * 34))
                    : 0
                visible: root.projectsExpanded && root.otherProjects.length > 0
                clip: true
                spacing: 2
                model: root.otherProjects
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

                delegate: Button {
                    id: projectRowButton
                    required property var modelData
                    required property int index
                    objectName: "projectFolder_" + index
                    width: projectList.width
                    height: 32 * root.densityScale
                    padding: 5
                    enabled: !modelData.active && !bridge.running && !bridge.terminalBusy
                    Accessible.name: modelData.name + (modelData.active ? root.tr(" · открыт", " · active") : "")
                    ToolTip.visible: (hovered || visualFocus) && (root.pendingDraft || (!!root.drafts && root.drafts.hasParked))
                    ToolTip.text: root.draftLifetime
                    onClicked: {
                        bridge.openRecentProject(modelData.path, root.editorContents)
                        root.projectsExpanded = false
                    }
                    background: Rectangle {
                        radius: 9
                        color: projectRowButton.modelData.active ? themeTokens.railActive : parent.hovered ? themeTokens.railHover : "transparent"
                        border.color: parent.visualFocus ? themeTokens.primaryInk
                            : projectRowButton.modelData.active ? themeTokens.railLine : "transparent"
                        border.width: 1
                    }
                    contentItem: RowLayout {
                        spacing: 8
                        Rectangle {
                            Layout.preferredWidth: 20
                            Layout.preferredHeight: 20
                            radius: 6
                            color: projectRowButton.modelData.active ? themeTokens.railHover : themeTokens.rail2
                            Text {
                                anchors.centerIn: parent
                                text: "▣"
                                color: projectRowButton.modelData.active ? themeTokens.mintGlow : themeTokens.railInk2
                                font.pixelSize: Math.round(11 * root.textScale)
                            }
                        }
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 0
                            Text {
                                text: projectRowButton.modelData.name
                                textFormat: Text.PlainText
                                color: projectRowButton.modelData.active ? themeTokens.railInk : themeTokens.railInk2
                                font.family: themeTokens.text
                                font.pixelSize: Math.round(9.8 * root.textScale)
                                font.bold: projectRowButton.modelData.active
                                elide: Text.ElideRight
                                Layout.fillWidth: true
                            }
                            Text {
                                text: projectRowButton.modelData.path
                                textFormat: Text.PlainText
                                color: themeTokens.railInk2
                                font.family: themeTokens.mono
                                font.pixelSize: Math.round(8 * root.textScale)
                                elide: Text.ElideMiddle
                                Layout.fillWidth: true
                            }
                        }
                    }
                }
            }

            Rectangle {
                Layout.fillWidth: true
                height: 1
                color: themeTokens.navRule
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: 4
                Text {
                    text: root.tr("ИСТОРИЯ", "HISTORY")
                    color: themeTokens.railInk2
                    font.family: themeTokens.mono
                    font.pixelSize: Math.round(9.5 * root.textScale)
                    font.letterSpacing: 1
                    Layout.fillWidth: true
                }
                Text {
                    objectName: "historyResultCount"
                    text: root.chatFilter ? root.visibleChats.length + " / " + bridge.chatSessions.length
                        : bridge.chatSessions.length
                    color: root.chatFilter ? themeTokens.primaryInk : themeTokens.railInk2
                    font.family: themeTokens.mono
                    font.pixelSize: Math.round(9.5 * root.textScale)
                }
            }

            TextField {
                id: historySearch
                objectName: "chatHistorySearch"
                Layout.fillWidth: true
                Layout.preferredHeight: Math.max(32, 34 * root.densityScale)
                placeholderText: root.tr("Найти чат…", "Find a chat…")
                Accessible.name: root.tr("Поиск по названиям чатов", "Search chat titles")
                Accessible.description: root.tr("Найдено: ", "Matches: ") + root.visibleChats.length
                    + (root.highlightedChat ? " · " + root.highlightedChat.title : "")
                    + root.tr(". Стрелки: выбрать. Enter: открыть. F2: переименовать. Esc: очистить или выйти.",
                              ". Arrows: select. Enter: open. F2: rename. Esc: clear or leave.")
                selectByMouse: true
                color: themeTokens.railInk
                placeholderTextColor: themeTokens.railInk2
                font.family: themeTokens.text
                font.pixelSize: Math.max(11, Math.round(12 * root.textScale))
                leftPadding: 30
                rightPadding: clearButton.visible ? 32 : shortcutHint.visible ? shortcutHint.width + 14 : 8
                background: Rectangle {
                    radius: themeTokens.radiusControl
                    color: themeTokens.rail2
                    border.width: historySearch.activeFocus ? 2 : 1
                    border.color: historySearch.activeFocus ? themeTokens.primaryInk : themeTokens.railLine
                }
                SmartIcon {
                    anchors.verticalCenter: parent.verticalCenter
                    x: 5
                    width: 22
                    height: 22
                    kind: "search"
                    ring: "transparent"
                    accent: historySearch.activeFocus ? themeTokens.primaryInk : themeTokens.railInk2
                }
                Text {
                    id: shortcutHint
                    anchors.right: parent.right
                    anchors.rightMargin: 10
                    anchors.verticalCenter: parent.verticalCenter
                    visible: !historySearch.activeFocus && !historySearch.text && historySearch.width > 198
                    text: "Ctrl+H"
                    color: themeTokens.railInk2
                    font.family: themeTokens.mono
                    font.pixelSize: Math.round(10 * root.textScale)
                }
                Button {
                    id: clearButton
                    objectName: "clearChatHistorySearch"
                    anchors.right: parent.right
                    anchors.rightMargin: 3
                    anchors.verticalCenter: parent.verticalCenter
                    width: 26
                    height: 26
                    visible: historySearch.text.length > 0
                    Accessible.name: root.tr("Очистить поиск", "Clear search")
                    onClicked: { root.resetSearch(); root.focusSearch() }
                    background: Rectangle {
                        radius: 8
                        color: parent.hovered ? themeTokens.railActive : "transparent"
                        border.color: parent.visualFocus ? themeTokens.primaryInk : "transparent"
                    }
                    contentItem: Text {
                        text: "×"
                        color: themeTokens.railInk
                        font.pixelSize: 16
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                    }
                }
                onAccepted: root.openChat(root.highlightedChat)
                Keys.onPressed: function(event) {
                    if (inputMethodComposing || event.modifiers !== Qt.NoModifier) return
                    if (event.key === Qt.Key_Up || event.key === Qt.Key_Down)
                        root.stepResult(event.key === Qt.Key_Down ? 1 : -1)
                    else if (event.key === Qt.Key_Escape) {
                        if (historySearch.text) root.resetSearch()
                        else root.searchDismissed()
                    } else if (event.key === Qt.Key_F2)
                        root.beginChatRename(root.highlightedChat)
                    else
                        return
                    event.accepted = true
                }
            }

            Text {
                Layout.fillWidth: true
                visible: historySearch.activeFocus && (bridge.running || root.navigationBlocked)
                wrapMode: Text.Wrap
                color: themeTokens.railInk
                font.family: themeTokens.text
                font.pixelSize: Math.max(11, Math.round(11 * root.textScale))
                text: bridge.running
                    ? root.tr("Сменить чат можно после завершения задачи.", "Wait for the task to finish before switching chats.")
                    : root.tr("Перед сменой чата сохраните черновики и уберите вложения.",
                              "Save drafts and remove attachments before switching chats.")
            }

            ListView {
                id: chatList
                objectName: "chatHistoryList"
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                spacing: 1 * root.densityScale
                model: root.visibleChats
                Accessible.name: root.tr("История чатов", "Chat history")
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                section.property: "dateGroup"
                section.criteria: ViewSection.FullString
                section.delegate: Item {
                    objectName: "chatHistoryDateSection"
                    required property string section
                    width: chatList.width
                    height: 21 * root.densityScale
                    Text {
                        anchors.left: parent.left
                        anchors.right: parent.right
                        anchors.bottom: parent.bottom
                        anchors.leftMargin: 7
                        text: root.dateGroupLabel(parent.section)
                        color: themeTokens.railInk2
                        font.family: themeTokens.mono
                        font.pixelSize: Math.max(9, Math.round(10 * root.textScale))
                        font.letterSpacing: 0.8
                        verticalAlignment: Text.AlignVCenter
                    }
                }

                delegate: Button {
                    id: chatRowButton
                    required property var modelData
                    objectName: "chatHistory_" + modelData.id
                    readonly property bool parked: !!root.drafts && root.drafts.has(modelData.id)
                    width: chatList.width
                    readonly property bool highlightedResult: historySearch.activeFocus
                        && root.highlightedChat !== null && root.highlightedChat.id === modelData.id
                    readonly property bool showRename: hovered || visualFocus || renameChatButton.hovered
                        || renameChatButton.visualFocus
                    height: Math.max(32, 35 * root.densityScale)
                    padding: 2 * root.densityScale
                    enabled: root.canOpen(modelData)
                    Accessible.name: modelData.title
                    Accessible.description: root.tr("Событий: ", "Events: ") + modelData.count
                        + root.tr(". F2: переименовать.", ". F2: rename.")
                        + (parked ? " " + root.tr("Черновик. ", "Draft. ") + root.draftLifetime : "")
                    ToolTip.visible: parked && (hovered || visualFocus) && !root.renameSessionId
                    ToolTip.delay: 450
                    ToolTip.text: root.draftLifetime
                    Accessible.selected: modelData.active
                    onClicked: root.openChat(modelData)
                    Keys.onPressed: function(event) {
                        if (event.key === Qt.Key_F2 && !root.renameSessionId) {
                            root.beginChatRename(modelData)
                            event.accepted = true
                        }
                    }
                    background: Rectangle {
                        radius: 9
                        color: chatRowButton.modelData.active ? themeTokens.railActive
                            : parent.hovered || parent.highlightedResult ? themeTokens.railHover : "transparent"
                        border.color: parent.highlightedResult || parent.visualFocus ? themeTokens.primaryInk
                            : chatRowButton.modelData.active ? themeTokens.railLine : "transparent"
                        border.width: parent.visualFocus ? 2 : 1
                        Rectangle {
                            width: 3
                            anchors.left: parent.left
                            anchors.top: parent.top
                            anchors.bottom: parent.bottom
                            radius: 2
                            color: chatRowButton.modelData.active ? themeTokens.primaryInk : "transparent"
                        }
                    }
                    contentItem: RowLayout {
                        anchors.fill: parent
                        anchors.margins: 3 * root.densityScale
                        anchors.leftMargin: 7 * root.densityScale
                        spacing: 4 * root.densityScale
                        TextField {
                            objectName: root.renameSessionId === chatRowButton.modelData.id
                                ? "renameChatTitleField" : ""
                            visible: root.renameSessionId === chatRowButton.modelData.id
                            enabled: visible && !bridge.running
                            Accessible.name: root.tr("Название чата", "Chat title")
                            maximumLength: 80
                            selectByMouse: true
                            color: themeTokens.railInk
                            font.family: themeTokens.text
                            font.pixelSize: Math.round(10.5 * root.textScale)
                            leftPadding: 5
                            rightPadding: 5
                            topPadding: 2
                            bottomPadding: 2
                            Layout.fillWidth: true
                            Layout.minimumWidth: 0
                            background: Rectangle {
                                radius: 5
                                color: themeTokens.rail2
                                border.color: parent.activeFocus
                                    ? themeTokens.primaryInk : themeTokens.railLine
                            }
                            onVisibleChanged: {
                                if (visible) {
                                    text = root.renameTitle
                                    forceActiveFocus()
                                    selectAll()
                                }
                            }
                            onTextEdited: root.renameTitle = text
                            onAccepted: root.finishChatRename(true)
                            onEditingFinished: {
                                if (visible)
                                    root.finishChatRename(true)
                            }
                            Keys.onPressed: function(event) {
                                if (inputMethodComposing) return
                                if (event.key === Qt.Key_Escape || event.key === Qt.Key_Return || event.key === Qt.Key_Enter) {
                                    event.accepted = true
                                    // Committing refreshes the model and destroys this delegate.
                                    Qt.callLater(root.focusSearch)
                                    root.finishChatRename(event.key !== Qt.Key_Escape)
                                }
                            }
                        }
                        Text {
                            objectName: "chatTitleText_" + chatRowButton.modelData.id
                            visible: root.renameSessionId !== chatRowButton.modelData.id
                            text: chatRowButton.modelData.title
                            textFormat: Text.PlainText
                            color: themeTokens.railInk
                            font.family: themeTokens.text
                            font.pixelSize: Math.max(11, Math.round(12 * root.textScale))
                            font.bold: chatRowButton.modelData.active
                            elide: Text.ElideRight
                            Layout.fillWidth: true
                            Layout.minimumWidth: 0
                        }
                        Text {
                            objectName: "chatDraftBadge_" + chatRowButton.modelData.id
                            text: chatRowButton.parked ? root.tr("Черновик", "Draft") : chatRowButton.modelData.count
                            color: chatRowButton.parked ? themeTokens.amberInk : themeTokens.railInk2
                            font.family: chatRowButton.parked ? themeTokens.text : themeTokens.mono
                            font.pixelSize: Math.round((chatRowButton.parked ? 9.5 : 8.5) * root.textScale)
                            visible: (!chatRowButton.showRename || chatRowButton.parked) && root.renameSessionId !== chatRowButton.modelData.id
                        }
                        Button {
                            id: renameChatButton
                            objectName: "renameChatButton_" + chatRowButton.modelData.id
                            Layout.preferredWidth: 25
                            Layout.preferredHeight: 25
                            visible: chatRowButton.showRename && root.renameSessionId !== chatRowButton.modelData.id
                            Accessible.name: root.tr("Переименовать чат: ", "Rename chat: ") + chatRowButton.modelData.title
                            ToolTip.visible: hovered
                            ToolTip.text: root.tr("Переименовать · F2", "Rename · F2")
                            onClicked: root.beginChatRename(chatRowButton.modelData)
                            background: Rectangle {
                                radius: 6
                                color: parent.hovered ? themeTokens.railActive : "transparent"
                                border.color: parent.visualFocus ? themeTokens.primaryInk : "transparent"
                            }
                            contentItem: Text {
                                text: bridge.iconFontFamily === "Segoe MDL2 Assets" ? "\uE70F" : "✎"
                                color: themeTokens.railInk
                                font.family: bridge.iconFontFamily
                                font.pixelSize: Math.round(13 * root.textScale)
                                horizontalAlignment: Text.AlignHCenter
                                verticalAlignment: Text.AlignVCenter
                            }
                        }
                    }
                }

                Text {
                    anchors.centerIn: parent
                    width: parent.width - 18
                    visible: chatList.count === 0
                    text: root.chatFilter
                        ? root.tr("Чатов не найдено. Esc сбросит поиск.", "No chats found. Press Esc to clear.")
                        : root.tr("Здесь появятся сохранённые диалоги проекта", "Saved project chats will appear here")
                    color: themeTokens.railInk2
                    font.family: themeTokens.text
                    font.pixelSize: Math.max(11, Math.round(11 * root.textScale))
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.WordWrap
                }
            }
        }

        Button {
            id: expandButton
            objectName: "expandChatHistoryButton"
            visible: root.collapsed
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.top: parent.top
            anchors.topMargin: 8 * root.densityScale
            width: 32
            height: 34
            Accessible.name: root.tr("Развернуть боковую панель", "Expand sidebar")
            onHoveredChanged: root.hoverLabelChanged(expandButton, Accessible.name, hovered)
            onClicked: root.expandRequested()
            background: Rectangle {
                radius: 9
                color: parent.hovered ? themeTokens.railHover : "transparent"
                border.color: parent.visualFocus ? themeTokens.primaryInk : "transparent"
            }
            contentItem: Text {
                text: "›"
                color: themeTokens.railInk2
                font.family: themeTokens.text
                font.pixelSize: Math.round(21 * root.textScale)
                horizontalAlignment: Text.AlignHCenter
                verticalAlignment: Text.AlignVCenter
            }
        }

        Rectangle {
            anchors.top: parent.top
            anchors.bottom: parent.bottom
            anchors.right: parent.right
            width: 1
            color: themeTokens.navRule
        }
    }

    function tr(ru, en) {
        return root.language === "en" ? en : ru
    }
}
