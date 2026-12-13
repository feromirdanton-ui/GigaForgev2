import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Rectangle {
    id: root
    objectName: "contextPane"

    property var host
    property int selectedTab: 0
    property string memoryQuery: ""
    readonly property color ink: root.host.ink
    readonly property color inkSoft: root.host.inkSoft
    readonly property color ocean: root.host.ocean
    readonly property color mint: root.host.mint

    function openProject(path) {
        if (!path || bridge.running || bridge.terminalBusy)
            return
        bridge.openRecentProject(path, root.host.editorContents)
    }

    function selectTab(index) {
        const next = Math.max(0, Math.min(3, Math.floor(Number(index) || 0)))
        root.selectedTab = next
        if (next === 2) {
            if (!root.memoryQuery.trim() && root.host.hasCurrentTask)
                root.memoryQuery = root.host.contextTaskText
            bridge.searchMemory(root.memoryQuery)
        }
    }

    ThemeTokens {
        id: themeTokens
        themeName: bridge.appearanceTheme
        light: bridge.isLightTheme
        compact: bridge.density === "compact"
        motion: bridge.motionEnabled
    }

    visible: root.host.showContext && root.host.width >= root.host.contextMinimumWindowWidth
    SplitView.minimumWidth: 240
    SplitView.preferredWidth: Math.max(240, Math.min(380, bridge.contextPanelWidth))
    SplitView.maximumWidth: 380
    SplitView.fillHeight: true
    color: themeTokens.plate
    border.color: themeTokens.lineStrong
    border.width: 1
    radius: themeTokens.radius
    gradient: Gradient {
        GradientStop { position: 0.0; color: themeTokens.surface2 }
        GradientStop { position: 1.0; color: themeTokens.surface }
    }

    Rectangle {
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.margins: 1
        height: 1
        color: themeTokens.glassHighlight
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 12
        spacing: 10 * root.host.densityScale

        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            Text {
                text: root.host.tr("ЖИВОЙ КОНТЕКСТ", "LIVE CONTEXT")
                color: themeTokens.ink
                font.family: themeTokens.mono
                font.pixelSize: Math.round(10 * root.host.textScale)
                font.letterSpacing: 1.2
                font.capitalization: Font.AllUppercase
            }
            Item { Layout.fillWidth: true }
            Rectangle {
                width: 6
                height: 6
                radius: 3
                color: bridge.running ? themeTokens.ember : themeTokens.verified
                SequentialAnimation on opacity {
                    running: bridge.running && bridge.motionEnabled
                    loops: Animation.Infinite
                    NumberAnimation { to: 0.42; duration: 760 }
                    NumberAnimation { to: 1.0; duration: 760 }
                }
            }
        }

        RowLayout {
            id: contextTabs
            objectName: "contextTabs"
            Layout.fillWidth: true
            spacing: 4
            Repeater {
                model: [
                    {
                        ru: bridge.mode === "chat" ? "Диалог" : "Задача",
                        en: bridge.mode === "chat" ? "Chat" : "Task",
                        icon: "chat"
                    },
                    { ru: "Проект", en: "Project", icon: "notebook" },
                    { ru: "Память", en: "Memory", icon: "memory" },
                    { ru: "История", en: "History", icon: "target" }
                ]
                delegate: Button {
                    required property int index
                    required property var modelData
                    objectName: "contextTab_" + index
                    Layout.fillWidth: true
                    Layout.preferredHeight: 30 * root.host.densityScale
                    padding: 4
                    Accessible.name: root.host.tr(modelData.ru, modelData.en)
                    ToolTip.visible: hovered && root.width < 380
                    ToolTip.text: Accessible.name
                    onClicked: root.selectTab(index)
                    background: Rectangle {
                        radius: themeTokens.radiusPill
                        color: root.selectedTab === index
                            ? themeTokens.mintTint
                            : parent.hovered ? themeTokens.surface2 : "transparent"
                        border.color: root.selectedTab === index
                            ? themeTokens.lineStrong : "transparent"
                    }
                    contentItem: RowLayout {
                        spacing: 4
                        SmartIcon {
                            visible: root.width >= 380 || root.width < 300
                            Layout.preferredWidth: root.width < 380 ? 14 : 16
                            Layout.preferredHeight: root.width < 380 ? 14 : 16
                            kind: modelData.icon
                            accent: root.selectedTab === index ? themeTokens.mint : themeTokens.ink3
                            selected: root.selectedTab === index
                            ring: "transparent"
                            Layout.alignment: Qt.AlignHCenter
                        }
                        Text {
                            visible: root.width >= 300
                            text: root.host.tr(modelData.ru, modelData.en)
                            color: root.selectedTab === index ? themeTokens.ink : themeTokens.ink2
                            font.family: themeTokens.text
                            font.pixelSize: Math.round((root.width < 380 ? 8 : 9.5) * root.host.textScale)
                            font.bold: root.selectedTab === index
                            elide: Text.ElideNone
                            horizontalAlignment: Text.AlignHCenter
                            Layout.fillWidth: true
                        }
                    }
                }
            }
        }

        StackLayout {
            id: contextViews
            objectName: "contextViews"
            Layout.fillWidth: true
            Layout.fillHeight: true
            currentIndex: root.selectedTab

            // Task: live prompt, progress, budget and the meaningful execution events.
            ScrollView {
                id: taskScroll
                clip: true
                contentWidth: availableWidth
                ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                ColumnLayout {
                    width: taskScroll.availableWidth
                    spacing: 12 * root.host.densityScale

                    GlassCard {
                        materialRole: "context"
                        Layout.fillWidth: true
                        inset: 10 * root.host.densityScale
                        glass: true
                        glassTint: themeTokens.surface
                        implicitHeight: taskSummaryContent.implicitHeight
                            + inset * 2
                        ColumnLayout {
                            id: taskSummaryContent
                            anchors.fill: parent
                            spacing: 7 * root.host.densityScale
                            Text {
                                objectName: "contextTaskTitleText"
                                text: root.host.contextTaskTitle
                                color: themeTokens.mist
                                font.family: themeTokens.display
                                font.pixelSize: Math.round(9.5 * root.host.textScale)
                                font.bold: true
                                font.letterSpacing: 1.2
                                font.capitalization: Font.AllUppercase
                            }
                            Text {
                                objectName: "contextTaskPromptText"
                                text: root.host.contextTaskText
                                color: themeTokens.ink
                                font.pixelSize: Math.round(12 * root.host.textScale)
                                wrapMode: Text.WordWrap
                                maximumLineCount: 6
                                elide: Text.ElideRight
                                Layout.fillWidth: true
                            }
                            Text {
                                objectName: "contextTaskStatusText"
                                text: root.host.contextTaskStatus
                                color: themeTokens.ink3
                                font.pixelSize: Math.round(10 * root.host.textScale)
                                wrapMode: Text.WordWrap
                                Layout.fillWidth: true
                            }
                        }
                    }

                    ColumnLayout {
                        Layout.fillWidth: true
                        visible: root.host.contextProgressVisible
                        spacing: 5 * root.host.densityScale
                        Rectangle {
                            Layout.fillWidth: true
                            height: 4
                            radius: 2
                            color: themeTokens.surface3
                            Rectangle {
                                objectName: "contextProgressFill"
                                height: parent.height
                                radius: parent.radius
                                width: parent.width * root.host.displayProgressPercent / 100
                                color: root.host.displayProgressPercent >= 100
                                    ? themeTokens.mint : themeTokens.aqua
                            }
                        }
                        RowLayout {
                            Layout.fillWidth: true
                            Text {
                                text: root.host.displayProgress
                                color: themeTokens.graphite
                                font.family: themeTokens.mono
                                font.pixelSize: Math.round(9.5 * root.host.textScale)
                            }
                            Item { Layout.fillWidth: true }
                            Text {
                                text: root.host.displayRunStatus
                                color: themeTokens.mist
                                font.family: themeTokens.mono
                                font.pixelSize: Math.round(9 * root.host.textScale)
                                elide: Text.ElideRight
                                Layout.maximumWidth: 138
                            }
                        }
                    }

                    Flow {
                        Layout.fillWidth: true
                        spacing: 5 * root.host.densityScale
                        Repeater {
                            model: [
                                { value: bridge.projectName, tint: themeTokens.surface3, accent: themeTokens.graphite },
                                { value: bridge.modelName, tint: themeTokens.aquaTint, accent: themeTokens.aqua },
                                { value: String(bridge.mode || "").toUpperCase(), tint: themeTokens.mintTint, accent: themeTokens.mint }
                            ]
                            delegate: Rectangle {
                                required property var modelData
                                width: contextChipLabel.implicitWidth + 24
                                height: 22
                                radius: themeTokens.radiusPill
                                color: modelData.tint
                                border.color: themeTokens.line
                                Row {
                                    anchors.fill: parent
                                    anchors.leftMargin: 7
                                    anchors.rightMargin: 7
                                    spacing: 5
                                    Rectangle {
                                        width: 5
                                        height: 5
                                        radius: 3
                                        anchors.verticalCenter: parent.verticalCenter
                                        color: modelData.accent
                                    }
                                    Text {
                                        id: contextChipLabel
                                        text: modelData.value
                                        color: themeTokens.ink2
                                        font.family: themeTokens.mono
                                        font.pixelSize: Math.round(8.5 * root.host.textScale)
                                        anchors.verticalCenter: parent.verticalCenter
                                    }
                                }
                            }
                        }
                    }

                    GlassCard {
                        materialRole: "context"
                        Layout.fillWidth: true
                        visible: bridge.mode !== "chat"
                        inset: 10 * root.host.densityScale
                        glass: true
                        glassTint: themeTokens.surface
                        implicitHeight: usageContent.implicitHeight + inset * 2
                        ColumnLayout {
                            id: usageContent
                            anchors.fill: parent
                            spacing: 6 * root.host.densityScale
                            RowLayout {
                                Layout.fillWidth: true
                                Text {
                                    text: root.host.tr("РАСХОД ТОКЕНОВ", "TOKEN USAGE")
                                    color: themeTokens.mist
                                    font.family: themeTokens.mono
                                    font.pixelSize: Math.round(9 * root.host.textScale)
                                    font.letterSpacing: 1
                                }
                                Item { Layout.fillWidth: true }
                                Text {
                                    text: {
                                        const used = root.host.contextRunTokens
                                        const cap = root.host.contextTaskBudget
                                        const value = root.host.formatCount(used)
                                        return cap > 0
                                            ? value + " / " + root.host.formatCount(cap)
                                            : (used > 0 ? value + root.host.tr(" токенов", " tokens")
                                                         : root.host.tr("Без лимита", "Unlimited"))
                                    }
                                    color: themeTokens.ink2
                                    font.family: themeTokens.mono
                                    font.pixelSize: Math.round(9 * root.host.textScale)
                                }
                            }
                            Rectangle {
                                visible: root.host.contextTaskBudget > 0
                                Layout.fillWidth: true
                                height: 5
                                radius: 3
                                color: themeTokens.lineSoft
                                Rectangle {
                                    width: parent.width * Math.min(
                                        1, root.host.contextRunTokens / Math.max(1, root.host.contextTaskBudget))
                                    height: parent.height
                                    radius: parent.radius
                                    color: root.host.contextRunTokens >= root.host.contextTaskBudget
                                        ? themeTokens.amber : themeTokens.mint
                                }
                            }
                            Text {
                                text: root.host.tr("Лимит из настроек", "Limit from settings")
                                color: themeTokens.ink3
                                font.family: themeTokens.text
                                font.pixelSize: Math.round(9 * root.host.textScale)
                                Layout.fillWidth: true
                            }
                        }
                    }

                    GlassCard {
                        materialRole: "context"
                        objectName: "contextTaskArtifactsCard"
                        Layout.fillWidth: true
                        visible: bridge.mode !== "chat" && root.host.contextTaskArtifacts.length > 0
                        inset: 9 * root.host.densityScale
                        glass: true
                        glassTint: themeTokens.surface
                        implicitHeight: artifactContent.implicitHeight + inset * 2
                        ColumnLayout {
                            id: artifactContent
                            anchors.fill: parent
                            spacing: 4 * root.host.densityScale
                            RowLayout {
                                Layout.fillWidth: true
                                Text {
                                    text: root.host.tr("АРТЕФАКТЫ ЗАДАЧИ", "TASK ARTIFACTS")
                                    color: themeTokens.mist
                                    font.family: themeTokens.mono
                                    font.pixelSize: Math.round(9 * root.host.textScale)
                                    font.letterSpacing: 0.9
                                }
                                Item { Layout.fillWidth: true }
                                Text {
                                    text: root.host.contextTaskArtifacts.length
                                    color: themeTokens.ink3
                                    font.family: themeTokens.mono
                                    font.pixelSize: Math.round(8.5 * root.host.textScale)
                                }
                            }
                            Repeater {
                                model: root.host.contextTaskArtifacts.slice(0, 6)
                                delegate: Button {
                                    required property var modelData
                                    required property int index
                                    objectName: "contextArtifactButton_" + index
                                    Layout.fillWidth: true
                                    Layout.preferredHeight: 32 * root.host.densityScale
                                    Accessible.name: root.host.tr("Открыть файл результата: ", "Open result file: ")
                                        + String(modelData.path || "")
                                    ToolTip.visible: hovered
                                    ToolTip.text: String(modelData.path || "")
                                    onClicked: root.host.openProjectFile(modelData.path)
                                    background: Rectangle {
                                        radius: themeTokens.radiusInner
                                        color: parent.hovered ? themeTokens.surface3 : "transparent"
                                        border.color: parent.hovered ? themeTokens.line : "transparent"
                                    }
                                    contentItem: RowLayout {
                                        spacing: 6 * root.host.densityScale
                                        FileTypeIcon {
                                            path: String(modelData.path || "")
                                            size: Math.round(17 * root.host.densityScale)
                                        }
                                        Text {
                                            text: String(modelData.path || "").split(/[\\/]/).pop()
                                            color: themeTokens.ink2
                                            font.family: themeTokens.mono
                                            font.pixelSize: Math.round(8.5 * root.host.textScale)
                                            elide: Text.ElideMiddle
                                            Layout.fillWidth: true
                                        }
                                        Text {
                                            visible: Number(modelData.added) > 0
                                            text: "+" + Number(modelData.added)
                                            color: themeTokens.mint
                                            font.family: themeTokens.mono
                                            font.pixelSize: Math.round(8 * root.host.textScale)
                                            font.bold: true
                                        }
                                        Text {
                                            visible: Number(modelData.removed) > 0
                                            text: "−" + Number(modelData.removed)
                                            color: themeTokens.fail
                                            font.family: themeTokens.mono
                                            font.pixelSize: Math.round(8 * root.host.textScale)
                                            font.bold: true
                                        }
                                        Text {
                                            text: "↗"
                                            color: themeTokens.ink4
                                            font.pixelSize: Math.round(9 * root.host.textScale)
                                        }
                                    }
                                }
                            }
                        }
                    }

                    GlassCard {
                        materialRole: "context"
                        objectName: "contextActiveAgentsCard"
                        Layout.fillWidth: true
                        visible: bridge.mode !== "chat" && root.host.contextActiveAgents.length > 0
                        inset: 9 * root.host.densityScale
                        glass: true
                        glassTint: themeTokens.surface
                        implicitHeight: activeAgentsContent.implicitHeight + inset * 2
                        ColumnLayout {
                            id: activeAgentsContent
                            anchors.fill: parent
                            spacing: 4 * root.host.densityScale
                            RowLayout {
                                Layout.fillWidth: true
                                Text {
                                    text: root.host.tr("АГЕНТЫ В ЗАДАЧЕ", "TASK AGENTS")
                                    color: themeTokens.mist
                                    font.family: themeTokens.mono
                                    font.pixelSize: Math.round(9 * root.host.textScale)
                                    font.letterSpacing: 0.9
                                }
                                Item { Layout.fillWidth: true }
                                Text {
                                    text: root.host.contextActiveAgents.length
                                    color: themeTokens.ink3
                                    font.family: themeTokens.mono
                                    font.pixelSize: Math.round(8.5 * root.host.textScale)
                                }
                            }
                            Repeater {
                                model: root.host.contextActiveAgents
                                delegate: Button {
                                    required property var modelData
                                    required property int index
                                    objectName: "contextActiveAgent_" + index
                                    Layout.fillWidth: true
                                    Layout.preferredHeight: 31 * root.host.densityScale
                                    Accessible.name: root.host.tr("Открыть участника задачи: ", "Open task participant: ")
                                        + String(modelData.name || "")
                                    onClicked: root.host.navigateTo("agents", true)
                                    background: Rectangle {
                                        radius: themeTokens.radiusInner
                                        color: parent.hovered ? themeTokens.surface3 : "transparent"
                                        border.color: parent.hovered ? themeTokens.line : "transparent"
                                    }
                                    contentItem: RowLayout {
                                        spacing: 7 * root.host.densityScale
                                        SmartIcon {
                                            Layout.preferredWidth: 19
                                            Layout.preferredHeight: 19
                                            kind: "subagents"
                                            accent: themeTokens.mint
                                            selected: true
                                            ring: "transparent"
                                        }
                                        ColumnLayout {
                                            Layout.fillWidth: true
                                            spacing: 0
                                            Text {
                                                text: String(modelData.name || "")
                                                color: themeTokens.ink
                                                font.pixelSize: Math.round(9.5 * root.host.textScale)
                                                font.bold: true
                                                elide: Text.ElideRight
                                                Layout.fillWidth: true
                                            }
                                            Text {
                                                text: String(modelData.roleRu || modelData.role || "")
                                                color: themeTokens.ink3
                                                font.pixelSize: Math.round(8 * root.host.textScale)
                                                elide: Text.ElideRight
                                                Layout.fillWidth: true
                                            }
                                        }
                                        Rectangle {
                                            width: 6
                                            height: 6
                                            radius: 3
                                            color: String(modelData.statusColor || "") || themeTokens.verified
                                        }
                                        Text {
                                            text: {
                                                const status = String(modelData.status || "")
                                                if (status === "Работает") return root.host.tr("Работает", "Working")
                                                if (status === "Завершил") return root.host.tr("Завершил", "Finished")
                                                if (status === "Ошибка") return root.host.tr("Ошибка", "Error")
                                                if (status === "Есть ошибки") return root.host.tr("Есть ошибки", "Issues")
                                                return status
                                            }
                                            color: themeTokens.ink3
                                            font.pixelSize: Math.round(8 * root.host.textScale)
                                            elide: Text.ElideRight
                                            Layout.maximumWidth: 70
                                        }
                                    }
                                }
                            }
                        }
                    }

                    GlassCard {
                        materialRole: "context"
                        Layout.fillWidth: true
                        inset: 10 * root.host.densityScale
                        glass: true
                        glassTint: themeTokens.surface
                        implicitHeight: activityContent.implicitHeight + inset * 2
                        ColumnLayout {
                            id: activityContent
                            anchors.fill: parent
                            spacing: 2 * root.host.densityScale
                            RowLayout {
                                Layout.fillWidth: true
                                Layout.bottomMargin: 3
                                Text {
                                    text: root.host.contextActivityTitle
                                    color: themeTokens.mist
                                    font.family: themeTokens.display
                                    font.pixelSize: Math.round(9.5 * root.host.textScale)
                                    font.bold: true
                                    font.letterSpacing: 1.1
                                    font.capitalization: Font.AllUppercase
                                }
                                Item { Layout.fillWidth: true }
                                Text {
                                    text: taskEvents.count
                                    color: themeTokens.ink3
                                    font.family: themeTokens.mono
                                    font.pixelSize: Math.round(9 * root.host.textScale)
                                }
                            }
                            Repeater {
                                id: taskEvents
                                model: root.host.recentActivity.slice(
                                    0, root.host.height < 820 || root.width < 320 ? 6 : 8)
                                delegate: Item {
                                    required property var modelData
                                    Layout.fillWidth: true
                                    Layout.preferredHeight: root.host.height < 820 || root.width < 320 ? 38 : 44
                                    Rectangle {
                                        anchors.left: parent.left
                                        anchors.right: parent.right
                                        anchors.bottom: parent.bottom
                                        height: 1
                                        color: themeTokens.rule
                                    }
                                    RowLayout {
                                        anchors.fill: parent
                                        spacing: 8 * root.host.densityScale
                                        Rectangle {
                                            width: 6
                                            height: 6
                                            radius: 3
                                            color: modelData.kind === "error" ? themeTokens.fail
                                                 : modelData.kind === "tool" ? themeTokens.ember
                                                 : themeTokens.verified
                                        }
                                        ColumnLayout {
                                            Layout.fillWidth: true
                                            spacing: 1
                                            Text {
                                                text: {
                                                    const data = modelData.data || {}
                                                    return String(data.node || data.name
                                                        || (modelData.kind === "error"
                                                            ? root.host.tr("Ошибка", "Error")
                                                            : modelData.kind === "tool"
                                                                ? root.host.tr("Инструмент", "Tool")
                                                                : root.host.tr("Этап", "Stage")))
                                                }
                                                color: modelData.kind === "error" ? themeTokens.fail : themeTokens.ink
                                                font.pixelSize: Math.round(10.5 * root.host.textScale)
                                                font.bold: true
                                                elide: Text.ElideRight
                                                Layout.fillWidth: true
                                            }
                                            Text {
                                                text: {
                                                    const data = modelData.data || {}
                                                    return String(data.summary || modelData.text
                                                        || data.status || data.event || "")
                                                }
                                                color: themeTokens.graphite
                                                font.pixelSize: Math.round(9 * root.host.textScale)
                                                elide: Text.ElideRight
                                                Layout.fillWidth: true
                                            }
                                        }
                                    }
                                }
                            }
                            Text {
                                visible: taskEvents.count === 0
                                text: bridge.running
                                    ? root.host.tr("Подготовка задачи и контекста…", "Preparing task context…")
                                    : root.host.tr("События выполнения появятся здесь.", "Execution events will appear here.")
                                color: themeTokens.graphite
                                font.pixelSize: Math.round(10 * root.host.textScale)
                                wrapMode: Text.WordWrap
                                Layout.fillWidth: true
                                Layout.topMargin: 5
                            }
                        }
                    }
                }
            }

            // Project: live repository, model, team and recent project switcher.
            ScrollView {
                id: projectScroll
                clip: true
                contentWidth: availableWidth
                ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                ColumnLayout {
                    width: projectScroll.availableWidth
                    spacing: 10 * root.host.densityScale

                    Rectangle {
                        Layout.fillWidth: true
                        radius: themeTokens.radiusInner
                        color: themeTokens.surface2
                        border.color: themeTokens.line
                        implicitHeight: projectSummary.implicitHeight + 22
                        ColumnLayout {
                            id: projectSummary
                            anchors.left: parent.left
                            anchors.right: parent.right
                            anchors.top: parent.top
                            anchors.margins: 11
                            spacing: 7
                            Text {
                                text: bridge.projectName
                                color: themeTokens.ink
                                font.family: themeTokens.display
                                font.pixelSize: Math.round(14 * root.host.textScale)
                                font.bold: true
                                elide: Text.ElideRight
                                Layout.fillWidth: true
                            }
                            Text {
                                text: bridge.projectPath
                                color: themeTokens.ink3
                                font.family: themeTokens.mono
                                font.pixelSize: Math.round(8.5 * root.host.textScale)
                                wrapMode: Text.WrapAnywhere
                                Layout.fillWidth: true
                            }
                            Flow {
                                Layout.fillWidth: true
                                spacing: 5
                                Repeater {
                                    model: [
                                        { label: root.host.tr("файлов", "files"), value: bridge.files.length },
                                        { label: root.host.tr("ролей", "roles"), value: bridge.agents.length },
                                        { label: root.host.tr("чатов", "chats"), value: bridge.chatSessions.length }
                                    ]
                                    delegate: Rectangle {
                                        required property var modelData
                                        width: projectStatLabel.implicitWidth + 17
                                        height: 22
                                        radius: themeTokens.radiusPill
                                        color: themeTokens.surface3
                                        border.color: themeTokens.line
                                        Text {
                                            id: projectStatLabel
                                            anchors.centerIn: parent
                                            text: modelData.value + " " + modelData.label
                                            color: themeTokens.ink2
                                            font.family: themeTokens.mono
                                            font.pixelSize: Math.round(8.5 * root.host.textScale)
                                        }
                                    }
                                }
                            }
                        }
                    }

                    Button {
                        objectName: "contextOpenFilesButton"
                        Layout.fillWidth: true
                        Layout.preferredHeight: 34
                        Accessible.name: root.host.tr("Открыть файлы проекта", "Open project files")
                        text: root.host.tr("Открыть файлы проекта", "Open project files")
                        onClicked: root.host.navigateTo("files", true)
                        background: Rectangle {
                            radius: themeTokens.radiusControl
                            color: parent.hovered ? themeTokens.mintTint : themeTokens.surface2
                            border.color: themeTokens.lineStrong
                        }
                        contentItem: Text {
                            text: parent.text + "   →"
                            color: themeTokens.ink
                            font.family: themeTokens.text
                            font.pixelSize: Math.round(10 * root.host.textScale)
                            font.bold: true
                            horizontalAlignment: Text.AlignHCenter
                            verticalAlignment: Text.AlignVCenter
                        }
                    }

                    RowLayout {
                        Layout.fillWidth: true
                        Text {
                            text: root.host.tr("КОМАНДА", "TEAM")
                            color: themeTokens.mist
                            font.family: themeTokens.mono
                            font.pixelSize: Math.round(9 * root.host.textScale)
                            font.letterSpacing: 1.1
                        }
                        Item { Layout.fillWidth: true }
                        Text {
                            text: bridge.agents.length
                            color: themeTokens.ink3
                            font.family: themeTokens.mono
                            font.pixelSize: Math.round(9 * root.host.textScale)
                        }
                    }
                    Repeater {
                        model: bridge.agents.slice(0, 8)
                        delegate: Rectangle {
                            required property var modelData
                            Layout.fillWidth: true
                            height: 39
                            radius: themeTokens.radiusInner
                            color: themeTokens.surface2
                            border.color: themeTokens.line
                            RowLayout {
                                anchors.fill: parent
                                anchors.leftMargin: 9
                                anchors.rightMargin: 9
                                spacing: 8
                                Rectangle {
                                    width: 7
                                    height: 7
                                    radius: 4
                                    color: String(modelData.status || "").indexOf("Работ") >= 0
                                        ? themeTokens.verified : themeTokens.ink3
                                }
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 1
                                    Text {
                                        text: modelData.name
                                        color: themeTokens.ink
                                        font.pixelSize: Math.round(10 * root.host.textScale)
                                        font.bold: true
                                        elide: Text.ElideRight
                                        Layout.fillWidth: true
                                    }
                                    Text {
                                        text: modelData.roleRu || modelData.role || modelData.group
                                        color: themeTokens.ink3
                                        font.pixelSize: Math.round(8.5 * root.host.textScale)
                                        elide: Text.ElideRight
                                        Layout.fillWidth: true
                                    }
                                }
                                Text {
                                    text: modelData.status
                                    color: themeTokens.ink3
                                    font.pixelSize: Math.round(8 * root.host.textScale)
                                    elide: Text.ElideRight
                                    Layout.maximumWidth: 72
                                }
                            }
                        }
                    }

                    RowLayout {
                        Layout.fillWidth: true
                        Text {
                            text: root.host.tr("НЕДАВНИЕ ПРОЕКТЫ", "RECENT PROJECTS")
                            color: themeTokens.mist
                            font.family: themeTokens.mono
                            font.pixelSize: Math.round(9 * root.host.textScale)
                            font.letterSpacing: 1
                        }
                        Item { Layout.fillWidth: true }
                    }
                    Repeater {
                        model: bridge.recentProjects.filter(function(row) { return !row.active }).slice(0, 5)
                        delegate: Button {
                            required property var modelData
                            Layout.fillWidth: true
                            Layout.preferredHeight: 34
                            enabled: !bridge.running && !bridge.terminalBusy
                            Accessible.name: root.host.tr("Открыть проект ", "Open project ") + modelData.name
                            onClicked: root.openProject(modelData.path)
                            background: Rectangle {
                                radius: themeTokens.radiusInner
                                color: parent.hovered ? themeTokens.surface2 : "transparent"
                                border.color: parent.hovered ? themeTokens.line : "transparent"
                            }
                            contentItem: RowLayout {
                                spacing: 7
                                Text {
                                    text: "◫"
                                    color: themeTokens.aqua
                                    font.pixelSize: 14
                                }
                                Text {
                                    text: modelData.name
                                    color: themeTokens.ink2
                                    font.pixelSize: Math.round(9.5 * root.host.textScale)
                                    elide: Text.ElideRight
                                    Layout.fillWidth: true
                                }
                                Text {
                                    text: "→"
                                    color: themeTokens.ink3
                                    font.pixelSize: 11
                                }
                            }
                        }
                    }
                    Text {
                        visible: bridge.recentProjects.filter(function(row) { return !row.active }).length === 0
                        text: root.host.tr("Других проектов пока нет", "No other recent projects")
                        color: themeTokens.ink3
                        font.pixelSize: Math.round(9.5 * root.host.textScale)
                    }
                }
            }

            // Memory: real SQLite-backed task retrieval, with no model call or blocking UI work.
            ScrollView {
                id: memoryScroll
                clip: true
                contentWidth: availableWidth
                ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                ColumnLayout {
                    width: memoryScroll.availableWidth
                    spacing: 10 * root.host.densityScale

                    RowLayout {
                        Layout.fillWidth: true
                        Text {
                            text: root.host.tr("ОПЫТ ВЫПОЛНЕНИЯ", "TASK EXPERIENCE")
                            color: themeTokens.mist
                            font.family: themeTokens.mono
                            font.pixelSize: Math.round(9 * root.host.textScale)
                            font.letterSpacing: 1
                        }
                        Item { Layout.fillWidth: true }
                        Text {
                            text: root.host.tr(
                                bridge.memoryRecordCount + " сохранено",
                                bridge.memoryRecordCount + " saved"
                            )
                            color: themeTokens.ink3
                            font.family: themeTokens.mono
                            font.pixelSize: Math.round(8 * root.host.textScale)
                        }
                    }

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 6
                        TextField {
                            id: memorySearchField
                            Layout.fillWidth: true
                            Layout.preferredHeight: 36 * root.host.densityScale
                            text: root.memoryQuery
                            placeholderText: root.host.tr(
                                "Найти похожий прошлый запуск…",
                                "Find a similar past run…"
                            )
                            Accessible.name: placeholderText
                            selectByMouse: true
                            color: themeTokens.ink
                            placeholderTextColor: themeTokens.ink4
                            font.family: themeTokens.text
                            font.pixelSize: Math.round(9.5 * root.host.textScale)
                            leftPadding: 10
                            rightPadding: 8
                            onTextEdited: root.memoryQuery = text
                            onAccepted: bridge.searchMemory(text)
                            background: Rectangle {
                                radius: themeTokens.radiusInner
                                color: themeTokens.surface2
                                border.color: memorySearchField.activeFocus
                                    ? themeTokens.controlLine : themeTokens.line
                            }
                        }
                        Button {
                            Layout.preferredWidth: 38 * root.host.densityScale
                            Layout.preferredHeight: 36 * root.host.densityScale
                            enabled: bridge.memorySearchStatus !== "searching"
                            Accessible.name: root.host.tr("Найти похожие задачи", "Search similar tasks")
                            ToolTip.visible: hovered
                            ToolTip.text: Accessible.name
                            onClicked: {
                                root.memoryQuery = memorySearchField.text
                                bridge.searchMemory(root.memoryQuery)
                            }
                            background: Rectangle {
                                radius: themeTokens.radiusInner
                                color: parent.hovered ? themeTokens.primaryTint : themeTokens.surface2
                                border.color: themeTokens.line
                            }
                            contentItem: SmartIcon {
                                kind: "search"
                                accent: themeTokens.aquaInk
                                ring: "transparent"
                            }
                        }
                    }

                    Rectangle {
                        Layout.fillWidth: true
                        visible: bridge.memorySearchStatus !== "found"
                            && bridge.memorySearchStatus !== "searching"
                        radius: themeTokens.radiusInner
                        color: themeTokens.surface
                        border.color: themeTokens.lineSoft
                        implicitHeight: memoryEmptyText.implicitHeight + 22
                        Text {
                            id: memoryEmptyText
                            anchors.left: parent.left
                            anchors.right: parent.right
                            anchors.verticalCenter: parent.verticalCenter
                            anchors.margins: 11
                            text: {
                                switch (bridge.memorySearchStatus) {
                                case "unavailable":
                                    return root.host.tr(
                                        "Память недоступна в этом режиме запуска.",
                                        "Memory is unavailable in this runtime."
                                    )
                                case "empty":
                                    return root.host.tr(
                                        "Сохранённых результатов пока нет. Они появятся после завершённых задач.",
                                        "No saved outcomes yet. They appear after completed tasks."
                                    )
                                case "no_matches":
                                    return root.host.tr(
                                        "Похожих задач не найдено. Попробуйте изменить запрос.",
                                        "No similar tasks found. Try a different query."
                                    )
                                case "error":
                                    return root.host.tr(
                                        "Не удалось прочитать память задач.",
                                        "Could not read task memory."
                                    )
                                default:
                                    return root.host.tr(
                                        "Введите задачу, чтобы найти похожий опыт выполнения.",
                                        "Enter a task to find similar past experience."
                                    )
                                }
                            }
                            color: themeTokens.ink3
                            font.pixelSize: Math.round(9.5 * root.host.textScale)
                            wrapMode: Text.WordWrap
                        }
                    }

                    RowLayout {
                        Layout.fillWidth: true
                        visible: bridge.memorySearchStatus === "searching"
                        BusyIndicator {
                            running: visible
                            implicitWidth: 18
                            implicitHeight: 18
                        }
                        Text {
                            text: root.host.tr("Сопоставляю с сохранёнными задачами…", "Matching saved tasks…")
                            color: themeTokens.ink3
                            font.pixelSize: Math.round(9 * root.host.textScale)
                            Layout.fillWidth: true
                        }
                    }

                    Repeater {
                        model: bridge.memorySearchResults
                        delegate: Rectangle {
                            required property var modelData
                            Layout.fillWidth: true
                            radius: themeTokens.radiusInner
                            color: themeTokens.surface2
                            border.color: themeTokens.line
                            implicitHeight: memoryResultContent.implicitHeight + 20

                            ColumnLayout {
                                id: memoryResultContent
                                anchors.left: parent.left
                                anchors.right: parent.right
                                anchors.top: parent.top
                                anchors.margins: 10
                                spacing: 7

                                RowLayout {
                                    Layout.fillWidth: true
                                    Text {
                                        text: modelData.success
                                            ? root.host.tr("УСПЕШНО", "SUCCEEDED")
                                            : root.host.tr("НЕ ЗАВЕРШЕНО", "INCOMPLETE")
                                        color: modelData.success ? themeTokens.mintInk : themeTokens.redInk
                                        font.family: themeTokens.mono
                                        font.pixelSize: Math.round(8 * root.host.textScale)
                                        font.bold: true
                                    }
                                    Item { Layout.fillWidth: true }
                                    Rectangle {
                                        radius: themeTokens.radiusPill
                                        color: themeTokens.aquaTint
                                        border.color: themeTokens.lineSoft
                                        implicitWidth: similarityLabel.implicitWidth + 12
                                        implicitHeight: similarityLabel.implicitHeight + 6
                                        Text {
                                            id: similarityLabel
                                            anchors.centerIn: parent
                                            text: Math.round(Number(modelData.score || 0) * 100) + "% "
                                                + root.host.tr("сходство", "match")
                                            color: themeTokens.aquaInk
                                            font.pixelSize: Math.round(8 * root.host.textScale)
                                        }
                                    }
                                }

                                Text {
                                    text: modelData.task || ""
                                    color: themeTokens.ink
                                    font.pixelSize: Math.round(9.5 * root.host.textScale)
                                    wrapMode: Text.WordWrap
                                    maximumLineCount: 5
                                    elide: Text.ElideRight
                                    Layout.fillWidth: true
                                }

                                RowLayout {
                                    Layout.fillWidth: true
                                    spacing: 9
                                    Text {
                                        text: Number(modelData.tokens || 0).toLocaleString()
                                            + " " + root.host.tr("токенов", "tokens")
                                        color: themeTokens.ink3
                                        font.family: themeTokens.mono
                                        font.pixelSize: Math.round(8 * root.host.textScale)
                                    }
                                    Text {
                                        visible: Number(modelData.fixloop_iters || 0) > 0
                                        text: "↻ " + modelData.fixloop_iters
                                        color: themeTokens.ink3
                                        font.family: themeTokens.mono
                                        font.pixelSize: Math.round(8 * root.host.textScale)
                                    }
                                    Item { Layout.fillWidth: true }
                                    Text {
                                        text: modelData.ts || ""
                                        color: themeTokens.ink4
                                        font.family: themeTokens.mono
                                        font.pixelSize: Math.round(7.5 * root.host.textScale)
                                        elide: Text.ElideLeft
                                            Layout.maximumWidth: 96
                                    }
                                }

                                Text {
                                    visible: !modelData.success && Boolean(modelData.failed_step)
                                    text: root.host.tr("Остановка: ", "Stopped at: ") + modelData.failed_step
                                    color: themeTokens.redInk
                                    font.pixelSize: Math.round(8.5 * root.host.textScale)
                                    wrapMode: Text.WordWrap
                                    Layout.fillWidth: true
                                }

                                Button {
                                    visible: Boolean(modelData.target_file)
                                    Layout.fillWidth: true
                                    Layout.preferredHeight: 29 * root.host.densityScale
                                    Accessible.name: root.host.tr("Открыть файл ", "Open file ") + modelData.target_file
                                    onClicked: bridge.openFile(modelData.target_file)
                                    background: Rectangle {
                                        radius: themeTokens.radiusInner
                                        color: parent.hovered ? themeTokens.surface3 : themeTokens.surface
                                        border.color: themeTokens.lineSoft
                                    }
                                    contentItem: RowLayout {
                                        spacing: 6
                                        SmartIcon {
                                            Layout.preferredWidth: 14
                                            Layout.preferredHeight: 14
                                            kind: "file"
                                            accent: themeTokens.aquaInk
                                            ring: "transparent"
                                        }
                                        Text {
                                            text: modelData.target_file
                                            color: themeTokens.cobaltInk
                                            font.family: themeTokens.mono
                                            font.pixelSize: Math.round(8 * root.host.textScale)
                                            elide: Text.ElideMiddle
                                            Layout.fillWidth: true
                                        }
                                        Text { text: "↗"; color: themeTokens.ink3; font.pixelSize: 11 }
                                    }
                                }
                            }
                        }
                    }
                }
            }

            // History: actual saved Goal records and chat sessions with real resume/open actions.
            ScrollView {
                id: historyScroll
                clip: true
                contentWidth: availableWidth
                ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                ColumnLayout {
                    width: historyScroll.availableWidth
                    spacing: 10 * root.host.densityScale

                    RowLayout {
                        Layout.fillWidth: true
                        Text {
                            text: root.host.tr("СОХРАНЁННЫЕ ЦЕЛИ", "SAVED GOALS")
                            color: themeTokens.mist
                            font.family: themeTokens.mono
                            font.pixelSize: Math.round(9 * root.host.textScale)
                            font.letterSpacing: 1
                        }
                        Item { Layout.fillWidth: true }
                        Text {
                            text: bridge.goalHistory.length
                            color: themeTokens.ink3
                            font.family: themeTokens.mono
                            font.pixelSize: Math.round(9 * root.host.textScale)
                        }
                    }
                    Repeater {
                        model: bridge.goalHistory.slice(0, 8)
                        delegate: Rectangle {
                            required property var modelData
                            Layout.fillWidth: true
                            implicitHeight: goalEntry.implicitHeight + 18
                            radius: themeTokens.radiusInner
                            color: themeTokens.surface2
                            border.color: themeTokens.line
                            ColumnLayout {
                                id: goalEntry
                                anchors.left: parent.left
                                anchors.right: parent.right
                                anchors.top: parent.top
                                anchors.margins: 9
                                spacing: 5
                                Text {
                                    text: modelData.goal || root.host.tr("Цель без описания", "Untitled goal")
                                    color: themeTokens.ink
                                    font.pixelSize: Math.round(10 * root.host.textScale)
                                    font.bold: true
                                    maximumLineCount: 2
                                    elide: Text.ElideRight
                                    wrapMode: Text.WordWrap
                                    Layout.fillWidth: true
                                }
                                Text {
                                    text: root.host.goalStatusLabel(modelData.status)
                                        + root.host.tr(" · циклов ", " · cycles ")
                                        + (modelData.cycle_count || 0)
                                    color: themeTokens.ink3
                                    font.pixelSize: Math.round(8.5 * root.host.textScale)
                                    elide: Text.ElideRight
                                    Layout.fillWidth: true
                                }
                                Text {
                                    visible: !!modelData.last_summary
                                    text: modelData.last_summary || ""
                                    color: themeTokens.ink2
                                    font.pixelSize: Math.round(9 * root.host.textScale)
                                    maximumLineCount: 2
                                    elide: Text.ElideRight
                                    wrapMode: Text.WordWrap
                                    Layout.fillWidth: true
                                }
                                Button {
                                    visible: !!modelData.resumable
                                    enabled: bridge.goalRuntimeReady && !bridge.running
                                    text: root.host.tr("Продолжить цель", "Resume goal")
                                    Accessible.name: text + ": " + (modelData.goal || "")
                                    onClicked: bridge.resumeGoal(modelData.goal_id)
                                    background: Rectangle {
                                        radius: themeTokens.radiusPill
                                        color: parent.enabled ? themeTokens.mintTint : themeTokens.surface3
                                        border.color: themeTokens.line
                                    }
                                    contentItem: Text {
                                        text: parent.text + " →"
                                        color: themeTokens.ink
                                        font.pixelSize: Math.round(9 * root.host.textScale)
                                        font.bold: true
                                        horizontalAlignment: Text.AlignHCenter
                                        verticalAlignment: Text.AlignVCenter
                                    }
                                    Layout.preferredWidth: 122
                                    Layout.preferredHeight: 27
                                }
                            }
                        }
                    }
                    Text {
                        visible: bridge.goalHistory.length === 0
                        text: root.host.tr("Сохранённых целей пока нет", "No saved goals yet")
                        color: themeTokens.ink3
                        font.pixelSize: Math.round(9.5 * root.host.textScale)
                    }

                    Rectangle { Layout.fillWidth: true; height: 1; color: themeTokens.rule }

                    RowLayout {
                        Layout.fillWidth: true
                        Text {
                            text: root.host.tr("ЧАТЫ ПРОЕКТА", "PROJECT CHATS")
                            color: themeTokens.mist
                            font.family: themeTokens.mono
                            font.pixelSize: Math.round(9 * root.host.textScale)
                            font.letterSpacing: 1
                        }
                        Item { Layout.fillWidth: true }
                        Text {
                            text: bridge.chatSessions.length
                            color: themeTokens.ink3
                            font.family: themeTokens.mono
                            font.pixelSize: Math.round(9 * root.host.textScale)
                        }
                    }
                    Repeater {
                        model: bridge.chatSessions.slice(0, 12)
                        delegate: Button {
                            required property var modelData
                            Layout.fillWidth: true
                            Layout.preferredHeight: 42
                            enabled: !bridge.running && !root.host.chatSwitchBlocked
                            Accessible.name: modelData.title
                            onClicked: root.host.openHistoryEntry(modelData)
                            background: Rectangle {
                                radius: themeTokens.radiusInner
                                color: modelData.active ? themeTokens.mintTint
                                    : parent.hovered ? themeTokens.surface2 : "transparent"
                                border.color: modelData.active ? themeTokens.lineStrong : themeTokens.line
                            }
                            contentItem: RowLayout {
                                spacing: 7
                                Text {
                                    text: "◌"
                                    color: modelData.active ? themeTokens.mint : themeTokens.ink3
                                    font.pixelSize: 13
                                }
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 1
                                    Text {
                                        text: modelData.title
                                        color: themeTokens.ink
                                        font.pixelSize: Math.round(9.5 * root.host.textScale)
                                        font.bold: modelData.active
                                        elide: Text.ElideRight
                                        Layout.fillWidth: true
                                    }
                                    Text {
                                        text: (modelData.count || 0) + root.host.tr(" событий", " events")
                                        color: themeTokens.ink3
                                        font.pixelSize: Math.round(8 * root.host.textScale)
                                        elide: Text.ElideRight
                                        Layout.fillWidth: true
                                    }
                                }
                                Text {
                                    text: modelData.active ? "●" : "→"
                                    color: modelData.active ? themeTokens.verified : themeTokens.ink3
                                    font.pixelSize: 10
                                }
                            }
                        }
                    }
                    Text {
                        visible: bridge.chatSessions.length === 0
                        text: root.host.tr("Чаты появятся после первого сообщения", "Chats appear after the first message")
                        color: themeTokens.ink3
                        font.pixelSize: Math.round(9.5 * root.host.textScale)
                    }
                }
            }
        }
    }
}
