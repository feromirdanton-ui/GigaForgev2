import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: root
    objectName: "overviewPage"
    property var host
    property var dashboardPanelOrder: bridge.dashboardPanelOrder
    readonly property bool compactTaskLayout: width < 980 || root.host.height < 820
    readonly property bool taskMode: bridge.mode === "agent" || bridge.mode === "goal"
    readonly property bool hasChatContext: bridge.mode === "chat" && root.host.hasCurrentTask
    readonly property var latestTaskReport: {
        const events = bridge.events
        for (let i = events.length - 1; i >= 0; i--) {
            const row = events[i] || ({})
            const data = row.data || ({})
            if (row.kind === "say" && data.completion_report === true
                    && root.host.isTaskReport(data))
                return data
        }
        return null
    }
    readonly property bool hasTaskProgress: root.taskMode
        && (bridge.running || bridge.lastSteps.length > 0)
    readonly property bool hasTaskContext: root.taskMode
        && (root.hasTaskProgress || root.latestTaskReport !== null)
    readonly property var latestTaskFiles: bridge.mode !== "chat"
        && latestTaskReport && latestTaskReport.accepted
        ? (latestTaskReport.files || []) : []
    readonly property bool hasLatestTaskFiles: latestTaskFiles.length > 0
    readonly property var taskParticipants: taskMode
        ? root.host.contextActiveAgents.slice(0, 4) : []
    property var firstTaskArtifactButton: null

    clip: true

    function moveDashboardPanel(from, to) {
        const next = dashboardPanelOrder.slice()
        const moved = next.splice(from, 1)[0]
        next.splice(to, 0, moved)
        bridge.setDashboardPanelOrder(next)
    }

    ThemeTokens {
        id: themeTokens
        themeName: bridge.appearanceTheme
        light: bridge.isLightTheme
        compact: bridge.density === "compact"
        motion: bridge.motionEnabled
    }

    ScrollView {
        id: overviewScroll
        anchors.fill: parent
        clip: true
        contentWidth: availableWidth
        ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

        ColumnLayout {
            width: overviewScroll.availableWidth
            spacing: (root.compactTaskLayout ? 8 : 12) * root.host.densityScale

            // ── текущая задача ───────────────────────────────
            Component {
                id: taskPanelComponent
            GlassCard {
                anchors.fill: parent
                Layout.fillWidth: true
                Layout.preferredHeight: root.hasTaskProgress
                    ? (root.compactTaskLayout ? 164 : 224)
                    : (root.compactTaskLayout ? 128 : 162)
                inset: 0
                glass: true
                glassTint: themeTokens.mintGlass
                accent: bridge.mode === "chat" ? themeTokens.primary
                      : bridge.running ? themeTokens.aqua
                      : (root.host.displayProgressPercent >= 100 ? themeTokens.mintDeep : themeTokens.primary)

                ColumnLayout {
                    anchors.fill: parent
                    anchors.margins: root.compactTaskLayout ? 14 : 18
                    spacing: 0 * root.host.densityScale

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 12 * root.host.densityScale

                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 3 * root.host.densityScale
                            Text {
                                text: bridge.mode === "chat"
                                    ? (root.hasChatContext
                                        ? root.host.tr("ТЕКУЩИЙ ДИАЛОГ", "CURRENT CHAT")
                                        : root.host.tr("НОВЫЙ ДИАЛОГ", "NEW CHAT"))
                                    : bridge.running
                                        ? root.host.tr("ТЕКУЩАЯ РАБОТА", "CURRENT WORK")
                                        : root.latestTaskReport !== null
                                            ? root.host.tr("ПОСЛЕДНЯЯ ЗАДАЧА", "LATEST TASK")
                                            : root.hasTaskContext
                                            ? root.host.tr("ПОСЛЕДНИЙ ЗАПУСК", "LATEST RUN")
                                            : root.host.tr("ГОТОВО К СТАРТУ", "READY TO START")
                                color: themeTokens.ink2
                                font.family: themeTokens.mono
                                font.pixelSize: Math.round(10 * root.host.textScale)
                                font.letterSpacing: 1.4
                            }
                            Text {
                                id: overviewTaskTitle
                                text: root.host.contextTaskText
                                color: themeTokens.ink
                                font.family: themeTokens.display
                                font.pixelSize: Math.round((root.compactTaskLayout ? 16 : 18) * root.host.textScale)
                                font.bold: true
                                font.letterSpacing: -0.3
                                wrapMode: Text.WordWrap
                                elide: Text.ElideRight
                                maximumLineCount: root.compactTaskLayout ? 3 : 2
                                Layout.fillWidth: true
                                Accessible.name: root.host.contextTaskText
                                ToolTip.visible: taskTitleHover.hovered
                                ToolTip.text: root.host.contextTaskText
                                ToolTip.delay: 600
                                HoverHandler {
                                    id: taskTitleHover
                                }
                            }
                            Text {
                                text: bridge.projectName + " · " + bridge.files.length + root.host.tr(" файлов", " files")
                                visible: !root.compactTaskLayout
                                color: themeTokens.ink2
                                font.family: themeTokens.mono
                                font.pixelSize: Math.round(10 * root.host.textScale)
                                elide: Text.ElideRight
                                Layout.fillWidth: true
                            }
                        }

                        Rectangle {
                            readonly property bool good: root.taskMode && !bridge.running
                                && (root.host.displayProgressPercent >= 100
                                    || (root.latestTaskReport !== null && root.latestTaskReport.accepted))
                            Layout.preferredHeight: 22
                            Layout.preferredWidth: stateLabel.implicitWidth + 16
                            radius: themeTokens.radiusControl
                            color: bridge.mode === "chat" ? themeTokens.primaryTint
                                : bridge.running ? themeTokens.aquaTint
                                : (good ? themeTokens.mintDeep : themeTokens.surface3)
                            border.color: bridge.mode === "chat" ? themeTokens.lineStrong
                                : bridge.running ? "#BFE0E7"
                                : (good ? themeTokens.mintDeep : themeTokens.line)
                            border.width: 1
                            Text {
                                id: stateLabel
                                anchors.centerIn: parent
                                text: bridge.mode === "chat" ? root.host.tr("ДИАЛОГ", "CHAT")
                                      : bridge.running ? root.host.tr("ИДЁТ ВЫПОЛНЕНИЕ", "RUNNING")
                                      : (root.host.displayProgressPercent >= 100
                                            || (root.latestTaskReport !== null && root.latestTaskReport.accepted)
                                            ? root.host.tr("ЗАВЕРШЕНО", "COMPLETED")
                                      : root.host.tr("ОЖИДАНИЕ", "IDLE"))
                                color: bridge.mode === "chat" ? themeTokens.primaryDeep
                                    : bridge.running ? themeTokens.aquaInk
                                    : (parent.good ? themeTokens.actionInk : themeTokens.ink3)
                                font.family: themeTokens.mono
                                font.pixelSize: Math.round(10 * root.host.textScale)
                                font.letterSpacing: 0.8
                            }
                        }
                        Button {
                            objectName: "overviewOpenRunButton"
                            visible: root.hasTaskProgress
                            text: root.host.tr("Ход запуска", "View run")
                            onClicked: root.host.navigateTo("orchestrate", false)
                            background: Rectangle {
                                radius: themeTokens.radiusPill
                                color: parent.hovered ? themeTokens.surface3 : "transparent"
                                border.color: themeTokens.line
                            }
                            contentItem: Text {
                                text: parent.text
                                color: themeTokens.primaryDeep
                                font.family: themeTokens.text
                                font.pixelSize: Math.round(9.5 * root.host.textScale)
                                horizontalAlignment: Text.AlignHCenter
                                verticalAlignment: Text.AlignVCenter
                                leftPadding: 8
                                rightPadding: 8
                            }
                        }
                    }

                    Text {
                        visible: !root.hasTaskContext && !root.hasChatContext && bridge.mode !== "chat"
                        text: root.host.tr(
                            "Опишите задачу или выберите быстрый старт ниже.",
                            "Describe a task or choose a quick start below."
                        )
                        color: themeTokens.ink2
                        font.family: themeTokens.text
                        font.pixelSize: Math.round(12 * root.host.textScale)
                        wrapMode: Text.WordWrap
                        maximumLineCount: 2
                        elide: Text.ElideRight
                        Layout.fillWidth: true
                        Layout.topMargin: 8 * root.host.densityScale
                    }

                    RowLayout {
                        visible: !root.hasTaskContext && !root.hasChatContext && bridge.mode !== "chat"
                        Layout.fillWidth: true
                        Layout.preferredHeight: 34 * root.host.densityScale
                        Layout.topMargin: 10 * root.host.densityScale
                        spacing: 6 * root.host.densityScale
                        Repeater {
                            model: [
                                {
                                    titleRu: "Карта проекта",
                                    titleEn: "Project map",
                                    promptRu: "Изучи структуру проекта: выдели ключевые модули, точки входа и связи между ними. Ничего не изменяй; подготовь краткую карту с путями к файлам.",
                                    promptEn: "Explore the project structure: identify key modules, entry points, and how they connect. Do not change anything; prepare a concise map with file paths.",
                                    tone: themeTokens.cobalt
                                },
                                {
                                    titleRu: "Проверить изменения",
                                    titleEn: "Review changes",
                                    promptRu: "Проведи обзор текущих изменений проекта. Найди возможные ошибки и риски, укажи файлы и строки. Ничего не изменяй.",
                                    promptEn: "Review the current project changes. Identify possible bugs and risks with file and line references. Do not modify files.",
                                    tone: themeTokens.amber
                                },
                                {
                                    titleRu: "План улучшений",
                                    titleEn: "Improvement plan",
                                    promptRu: "Проанализируй проект и составь приоритетный план улучшений с обоснованием. Ничего не изменяй.",
                                    promptEn: "Analyze the project and create a prioritized improvement plan with rationale. Do not modify anything.",
                                    tone: themeTokens.lilac
                                }
                            ]
                            delegate: Button {
                                id: suggestedTaskButton
                                required property var modelData
                                Layout.fillWidth: true
                                Layout.preferredHeight: 34 * root.host.densityScale
                                Accessible.name: root.host.tr("Подготовить задачу: ", "Prepare task: ")
                                    + (root.host.lang === "en" ? modelData.titleEn : modelData.titleRu)
                                ToolTip.visible: hovered
                                ToolTip.text: root.host.lang === "en" ? modelData.promptEn : modelData.promptRu
                                ToolTip.delay: 650
                                onClicked: root.host.prepareSuggestedTask(
                                    root.host.lang === "en" ? modelData.promptEn : modelData.promptRu)
                                background: Rectangle {
                                    radius: themeTokens.radiusPill
                                    color: suggestedTaskButton.hovered ? themeTokens.surface3 : themeTokens.surface2
                                    border.color: suggestedTaskButton.hovered ? themeTokens.lineStrong : themeTokens.lineSoft
                                    Behavior on color {
                                        ColorAnimation { duration: bridge.motionEnabled ? 140 : 0; easing.type: Easing.OutCubic }
                                    }
                                }
                                contentItem: RowLayout {
                                    spacing: 7 * root.host.densityScale
                                    Rectangle {
                                        Layout.preferredWidth: 7
                                        Layout.preferredHeight: 7
                                        radius: themeTokens.radiusPill
                                        color: modelData.tone
                                    }
                                    Text {
                                        text: root.host.lang === "en" ? modelData.titleEn : modelData.titleRu
                                        color: suggestedTaskButton.hovered ? themeTokens.ink : themeTokens.ink2
                                        font.family: themeTokens.text
                                        font.pixelSize: Math.round(9.5 * root.host.textScale)
                                        font.bold: suggestedTaskButton.hovered
                                        elide: Text.ElideRight
                                        Layout.fillWidth: true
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

                    Button {
                        id: continueChatButton
                        objectName: "overviewContinueChatButton"
                        visible: bridge.mode === "chat"
                        Layout.fillWidth: true
                        Layout.preferredHeight: 34 * root.host.densityScale
                        Layout.topMargin: 9 * root.host.densityScale
                        text: root.hasChatContext
                            ? root.host.tr("Продолжить диалог", "Continue conversation")
                            : root.host.tr("Открыть чат", "Open chat")
                        Accessible.name: text
                        onClicked: root.host.navigateTo("forge", true)
                        background: Rectangle {
                            radius: themeTokens.radiusPill
                            color: parent.hovered ? themeTokens.primary : themeTokens.primaryTint
                            border.color: themeTokens.lineStrong
                            Behavior on color {
                                ColorAnimation { duration: bridge.motionEnabled ? 150 : 0; easing.type: Easing.OutCubic }
                            }
                        }
                        contentItem: RowLayout {
                            spacing: 7
                            SmartIcon {
                                Layout.preferredWidth: 17
                                Layout.preferredHeight: 17
                                kind: "chat"
                                selected: true
                                accent: themeTokens.primaryDeep
                                ring: "transparent"
                            }
                            Text {
                                text: continueChatButton.text
                                color: themeTokens.primaryDeep
                                font.family: themeTokens.text
                                font.pixelSize: Math.round(9.5 * root.host.textScale)
                                font.bold: true
                                Layout.fillWidth: true
                            }
                            Text { text: "→"; color: themeTokens.primaryDeep; font.pixelSize: 11 }
                        }
                    }

                    Button {
                        id: openLatestReportButton
                        objectName: "overviewOpenLatestReportButton"
                        visible: root.taskMode && root.latestTaskReport !== null && !root.hasTaskProgress
                        Layout.fillWidth: true
                        Layout.preferredHeight: 32 * root.host.densityScale
                        Layout.topMargin: 9 * root.host.densityScale
                        text: root.host.tr("Открыть отчёт задачи", "Open task report")
                        Accessible.name: text
                        onClicked: root.host.navigateTo("forge", false)
                        background: Rectangle {
                            radius: themeTokens.radiusPill
                            color: parent.hovered ? themeTokens.surface3 : themeTokens.surface2
                            border.color: themeTokens.lineStrong
                        }
                        contentItem: Text {
                            text: openLatestReportButton.text + "  →"
                            color: themeTokens.primaryDeep
                            font.family: themeTokens.text
                            font.pixelSize: Math.round(9 * root.host.textScale)
                            font.bold: true
                            horizontalAlignment: Text.AlignHCenter
                            verticalAlignment: Text.AlignVCenter
                        }
                    }

                    Text {
                        text: root.host.displayStatusText
                        visible: root.hasTaskProgress && (bridge.running
                            || ["failed", "cancelled"].indexOf(
                                String(bridge.lastRunStatus || "").toLowerCase()) >= 0)
                        color: themeTokens.ink2
                        font.pixelSize: Math.round(12 * root.host.textScale)
                        wrapMode: Text.WordWrap
                        maximumLineCount: 2
                        elide: Text.ElideRight
                        Layout.fillWidth: true
                        Layout.topMargin: 8 * root.host.densityScale
                    }

                    Item {
                        objectName: "overviewRunProgress"
                        Layout.fillWidth: true
                        visible: root.hasTaskProgress
                        Layout.preferredHeight: visible ? 22 : 0
                        Layout.topMargin: visible ? 6 * root.host.densityScale : 0
                        Rectangle {
                            anchors.left: parent.left
                            anchors.right: parent.right
                            anchors.top: parent.top
                            height: 3
                            radius: 2
                            color: themeTokens.surface3
                        }
                        Rectangle {
                            anchors.left: parent.left
                            anchors.top: parent.top
                            width: parent.width * root.host.displayProgressPercent / 100
                            height: 3
                            radius: 2
                            color: root.host.displayProgressPercent >= 100 ? themeTokens.mint : themeTokens.aqua
                        }
                        Text {
                            anchors.right: parent.right
                            anchors.top: parent.top
                            anchors.topMargin: 6
                            text: root.host.displayProgress
                            color: themeTokens.ink3
                            font.family: themeTokens.mono
                            font.pixelSize: Math.round(9 * root.host.textScale)
                        }
                    }

                }
            }
            }

            // ── двери сред ──────────────────────────────────
            Component {
                id: environmentPanelComponent
                RowLayout {
                    anchors.fill: parent
                    anchors.rightMargin: 42 * root.host.densityScale
                    Layout.fillWidth: true
                    Layout.preferredHeight: (root.compactTaskLayout ? 42 : 58) * root.host.densityScale
                    spacing: 10 * root.host.densityScale

                    Repeater {
                        model: [
                            { key: "forge", titleRu: "Чат", titleEn: "Chat",
                              detailRu: bridge.chatSessions.length + " диалогов",
                              detailEn: bridge.chatSessions.length + " chats" },
                            { key: "explore", titleRu: "Исследование", titleEn: "Explore",
                              detailRu: bridge.researchLibrary.length + " источников",
                              detailEn: bridge.researchLibrary.length + " sources" },
                            { key: "orchestrate", titleRu: "Оркестрация", titleEn: "Orchestrate",
                              detailRu: bridge.lastSteps.length + " узлов · " + bridge.events.length + " событий",
                              detailEn: bridge.lastSteps.length + " nodes · " + bridge.events.length + " events" }
                        ]
                        delegate: Button {
                            id: workspaceModeButton
                            required property var modelData
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            readonly property bool selected: root.host.activePage === modelData.key
                            objectName: "overviewMode_" + modelData.key
                            Accessible.name: (root.host.lang === "en" ? modelData.titleEn : modelData.titleRu)
                                + " · " + (root.host.lang === "en" ? modelData.detailEn : modelData.detailRu)
                            onClicked: root.host.navigateTo(modelData.key, false)

                            background: Rectangle {
                                radius: themeTokens.radiusPill
                                color: workspaceModeButton.selected ? themeTokens.primaryTint
                                    : workspaceModeButton.hovered ? themeTokens.surface2 : "transparent"
                                border.color: workspaceModeButton.selected ? themeTokens.lineStrong : "transparent"
                                Behavior on color {
                                    ColorAnimation { duration: bridge.motionEnabled ? 150 : 0; easing.type: Easing.OutCubic }
                                }
                            }
                            contentItem: RowLayout {
                                spacing: 9 * root.host.densityScale
                                Rectangle {
                                    width: 8
                                    height: width
                                    radius: width / 2
                                    color: modelData.key === "forge" ? themeTokens.primary
                                        : modelData.key === "explore" ? themeTokens.cobalt : themeTokens.amber
                                }
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 1
                                    Text {
                                        text: root.host.lang === "en" ? modelData.titleEn : modelData.titleRu
                                        color: themeTokens.ink
                                        font.family: themeTokens.display
                                        font.pixelSize: Math.round(12.5 * root.host.textScale)
                                        font.bold: workspaceModeButton.selected
                                        elide: Text.ElideRight
                                        Layout.fillWidth: true
                                    }
                                    Text {
                                        text: root.host.lang === "en" ? modelData.detailEn : modelData.detailRu
                                        color: themeTokens.ink3
                                        font.family: themeTokens.mono
                                        font.pixelSize: Math.round(8.5 * root.host.textScale)
                                        elide: Text.ElideRight
                                        Layout.fillWidth: true
                                    }
                                }
                            }
                        }
                    }
                }
            }

            // ── журнал и среда ──────────────────────────────
            Component {
                id: activityPanelComponent
            RowLayout {
                anchors.fill: parent
                Layout.fillWidth: true
                Layout.preferredHeight: root.host.height < 860 ? 104 : 148
                spacing: 16 * root.host.densityScale

                GlassCard {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    inset: 0
                    ColumnLayout {
                        anchors.fill: parent
                        anchors.margins: root.host.height < 860 ? 8 : 14
                        spacing: 0 * root.host.densityScale
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 8 * root.host.densityScale
                            Text {
                                text: root.host.tr("НЕДАВНЯЯ АКТИВНОСТЬ", "RECENT ACTIVITY")
                                color: themeTokens.ink3
                                font.family: themeTokens.mono
                                font.pixelSize: Math.round(10 * root.host.textScale)
                                font.letterSpacing: 1.4
                            }
                            Item { Layout.fillWidth: true }
                            Text {
                                text: root.host.recentActivity.length
                                visible: root.host.recentActivity.length > 0
                                color: themeTokens.ink4
                                font.family: themeTokens.mono
                                font.pixelSize: Math.round(10 * root.host.textScale)
                            }
                        }
                        ListView {
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            Layout.topMargin: 4 * root.host.densityScale
                            clip: true
                            spacing: 0 * root.host.densityScale
                            visible: root.host.recentActivity.length > 0
                            model: root.host.recentActivity.slice(0, root.host.height < 860 ? 3 : 4)
                            delegate: Item {
                                required property var modelData
                                width: ListView.view.width
                                height: root.host.height < 860 ? 20 : 24
                                Rectangle {
                                    anchors.left: parent.left
                                    anchors.right: parent.right
                                    anchors.bottom: parent.bottom
                                    height: 1
                                    color: themeTokens.lineSoft
                                }
                                RowLayout {
                                    anchors.fill: parent
                                    spacing: 8 * root.host.densityScale
                                    Rectangle {
                                        width: 5
                                        height: 5
                                        radius: 3
                                        color: modelData.kind === "error" ? themeTokens.fail
                                             : modelData.kind === "report" ? themeTokens.verified
                                             : modelData.kind === "tool" ? themeTokens.aqua
                                             : modelData.kind === "step" ? themeTokens.primary : themeTokens.ink4
                                    }
                                    Text {
                                        text: {
                                            const data = modelData.data || ({})
                                            const name = String(data.name || modelData.kind || "")
                                            const summary = String(data.summary || "")
                                            return summary.length > 0 ? name + " · " + summary : name
                                        }
                                        color: themeTokens.ink2
                                        font.pixelSize: Math.round(10.5 * root.host.textScale)
                                        elide: Text.ElideRight
                                        Layout.fillWidth: true
                                    }
                                    Text {
                                        text: modelData.kind === "report" ? root.host.tr("отчёт", "report")
                                            : modelData.kind === "error" ? root.host.tr("ошибка", "error")
                                            : modelData.kind === "tool" ? root.host.tr("инструмент", "tool")
                                            : root.host.tr("этап", "step")
                                        color: themeTokens.ink4
                                        font.family: themeTokens.mono
                                        font.pixelSize: Math.round(8.5 * root.host.textScale)
                                    }
                                }
                            }
                        }
                        Text {
                            visible: root.host.recentActivity.length === 0
                            text: root.host.tr(
                                "Ключевые действия появятся после запуска задачи.",
                                "Key actions will appear after a task starts."
                            )
                            color: themeTokens.ink4
                            font.pixelSize: Math.round(10.5 * root.host.textScale)
                            horizontalAlignment: Text.AlignHCenter
                            verticalAlignment: Text.AlignVCenter
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                        }
                    }
                }

                GlassCard {
                    Layout.preferredWidth: 300
                    Layout.fillHeight: true
                    inset: 0
                    ColumnLayout {
                        anchors.fill: parent
                        anchors.margins: root.host.height < 860 ? 8 : 14
                        spacing: 0 * root.host.densityScale
                        Text {
                            text: root.hasLatestTaskFiles
                                ? root.host.tr("ПОСЛЕДНИЕ РЕЗУЛЬТАТЫ", "LATEST RESULTS")
                                : root.host.tr("СРЕДА", "ENVIRONMENT")
                            color: themeTokens.ink3
                            font.family: themeTokens.mono
                            font.pixelSize: Math.round(10 * root.host.textScale)
                            font.letterSpacing: 1.4
                            Layout.bottomMargin: 4 * root.host.densityScale
                        }
                        RowLayout {
                            visible: root.hasLatestTaskFiles
                            Layout.fillWidth: true
                            Layout.bottomMargin: 3 * root.host.densityScale
                            Text {
                                text: root.latestTaskReport
                                    && root.latestTaskReport.verification_status === "passed"
                                    ? root.host.tr("Проверено", "Verified")
                                    : root.host.tr("Принято", "Accepted")
                                color: themeTokens.verified
                                font.family: themeTokens.mono
                                font.pixelSize: Math.round(8.5 * root.host.textScale)
                            }
                            Item { Layout.fillWidth: true }
                            Text {
                                text: latestTaskFiles.length + root.host.tr(" файла", " files")
                                color: themeTokens.ink4
                                font.family: themeTokens.mono
                                font.pixelSize: Math.round(8.5 * root.host.textScale)
                            }
                        }
                        Repeater {
                            model: root.latestTaskFiles.slice(0, root.host.height < 860 ? 1 : 3)
                            delegate: Button {
                                required property var modelData
                                required property int index
                                objectName: "overviewArtifact_" + index
                                Component.onCompleted: {
                                    if (index === 0)
                                        root.firstTaskArtifactButton = this
                                }
                                Component.onDestruction: {
                                    if (root.firstTaskArtifactButton === this)
                                        root.firstTaskArtifactButton = null
                                }
                                Layout.fillWidth: true
                                Layout.preferredHeight: 29 * root.host.densityScale
                                enabled: !!modelData.path && !bridge.running
                                Accessible.name: root.host.tr("Открыть файл ", "Open file ")
                                    + String(modelData.path || "")
                                ToolTip.visible: hovered
                                ToolTip.text: String(modelData.path || "")
                                ToolTip.delay: 500
                                onClicked: {
                                    bridge.requestOpenFile(String(modelData.path || ""), bridge.editorContents)
                                    root.host.navigateTo("files", false)
                                }
                                background: Rectangle {
                                    radius: themeTokens.radiusControl
                                    color: parent.hovered ? themeTokens.surface2 : "transparent"
                                    border.color: parent.hovered ? themeTokens.line : "transparent"
                                }
                                contentItem: RowLayout {
                                    spacing: 6 * root.host.densityScale
                                    FileTypeIcon {
                                        path: String(modelData.path || "")
                                        size: Math.round(18 * root.host.densityScale)
                                    }
                                    Text {
                                        text: String(modelData.path || "")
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
                        Repeater {
                            model: [
                                { k: root.host.tr("проект", "project"), v: bridge.projectName },
                                { k: root.host.tr("файлов", "files"), v: String(bridge.files.length) },
                                { k: root.host.tr("ролей", "roles"), v: String(bridge.agents.length) },
                                { k: root.host.tr("модель", "model"), v: bridge.modelName },
                                { k: root.host.tr("правки", "edits"), v: bridge.approvalMode === "ask" ? root.host.tr("спрашивать", "ask") : root.host.tr("разрешать", "allow") }
                            ]
                            delegate: Item {
                                required property var modelData
                                visible: !root.hasLatestTaskFiles
                                Layout.fillWidth: true
                                Layout.preferredHeight: 20
                                Rectangle {
                                    anchors.left: parent.left
                                    anchors.right: parent.right
                                    anchors.bottom: parent.bottom
                                    height: 1
                                    color: themeTokens.lineSoft
                                }
                                RowLayout {
                                    anchors.fill: parent
                                    spacing: 8 * root.host.densityScale
                                    Text {
                                        text: modelData.k
                                        color: themeTokens.ink4
                                        font.family: themeTokens.mono
                                        font.pixelSize: Math.round(10 * root.host.textScale)
                                    }
                                    Item { Layout.fillWidth: true }
                                    Text {
                                        text: modelData.v
                                        color: themeTokens.ink2
                                        font.family: themeTokens.mono
                                        font.pixelSize: Math.round(10 * root.host.textScale)
                                        elide: Text.ElideRight
                                        Layout.maximumWidth: 180
                                    }
                                }
                            }
                        }
                    }
                }
            }
            }

            Repeater {
                model: root.dashboardPanelOrder
                delegate: Item {
                    id: movablePanel
                    required property string modelData
                    required property int index
                    property int orderIndex: index
                    Layout.fillWidth: true
                    Layout.preferredHeight: modelData === "task"
                        ? (root.hasTaskProgress
                            ? (root.compactTaskLayout ? 204 : 312)
                            : (root.compactTaskLayout ? 136 : 180))
                        : modelData === "environments"
                            ? ((root.compactTaskLayout ? 42 : 58) * root.host.densityScale)
                        : modelData === "activity" && root.host.height < 860 ? 104 : 148
                    opacity: panelDrag.active ? 0.88 : 1.0

                    Drag.active: panelDrag.active
                    Drag.source: movablePanel
                    Drag.keys: ["gigaforge-dashboard-panel"]
                    Drag.supportedActions: Qt.MoveAction
                    Drag.hotSpot.x: width / 2
                    Drag.hotSpot.y: 16

                    Loader {
                        anchors.fill: parent
                        sourceComponent: movablePanel.modelData === "task" ? taskPanelComponent
                            : movablePanel.modelData === "environments" ? environmentPanelComponent
                            : activityPanelComponent
                    }

                    DropArea {
                        anchors.fill: parent
                        keys: ["gigaforge-dashboard-panel"]
                        onDropped: function(drop) {
                            if (drop.source && drop.source.orderIndex !== movablePanel.orderIndex)
                                root.moveDashboardPanel(drop.source.orderIndex, movablePanel.orderIndex)
                        }
                    }

                    Rectangle {
                        anchors.right: parent.right
                        anchors.top: parent.top
                        anchors.rightMargin: 10
                        anchors.topMargin: 8
                        width: 28
                        height: 24
                        z: 10
                        radius: themeTokens.radiusPill
                        color: panelHandleHover.hovered || panelDrag.active ? themeTokens.surface3 : themeTokens.surface
                        border.color: themeTokens.line
                        Accessible.name: root.host.tr("Перетащить панель", "Drag to move panel")
                        ToolTip.visible: panelHandleHover.hovered
                        ToolTip.text: root.host.tr("Перетащите, чтобы изменить порядок панелей", "Drag to reorder dashboard panels")
                        Grid {
                            anchors.centerIn: parent
                            columns: 2
                            spacing: 3
                            Repeater {
                                model: 6
                                delegate: Rectangle {
                                    required property int index
                                    width: 3
                                    height: 3
                                    radius: 2
                                    color: panelHandleHover.hovered || panelDrag.active ? themeTokens.primary : themeTokens.ink3
                                }
                            }
                        }
                        HoverHandler {
                            id: panelHandleHover
                            cursorShape: panelDrag.active ? Qt.ClosedHandCursor : Qt.OpenHandCursor
                        }
                        DragHandler {
                            id: panelDrag
                            target: null
                            onActiveChanged: movablePanel.Drag.active = active
                        }
                    }
                }
            }
        }
    }
}
