import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: root
    property var host
    property var dashboardPanelOrder: bridge.dashboardPanelOrder
    readonly property bool compactTaskLayout: width < 980 || root.host.height < 820
    readonly property bool hasTaskContext: bridge.running || bridge.lastSteps.length > 0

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
            spacing: 12 * root.host.densityScale

            // ── текущая задача ───────────────────────────────
            Component {
                id: taskPanelComponent
            GlassCard {
                anchors.fill: parent
                Layout.fillWidth: true
                Layout.preferredHeight: root.hasTaskContext
                    ? (root.compactTaskLayout ? 204 : 224)
                    : (root.compactTaskLayout ? 146 : 162)
                inset: 0
                glass: true
                glassTint: themeTokens.mintGlass
                accent: bridge.running ? themeTokens.aqua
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
                                text: bridge.running
                                    ? root.host.tr("ТЕКУЩАЯ РАБОТА", "CURRENT WORK")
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
                            readonly property bool good: !bridge.running && root.host.displayProgressPercent >= 100
                            Layout.preferredHeight: 22
                            Layout.preferredWidth: stateLabel.implicitWidth + 16
                            radius: themeTokens.radiusControl
                            color: bridge.running ? themeTokens.aquaTint : (good ? themeTokens.mintDeep : themeTokens.surface3)
                            border.color: bridge.running ? "#BFE0E7" : (good ? themeTokens.mintDeep : themeTokens.line)
                            border.width: 1
                            Text {
                                id: stateLabel
                                anchors.centerIn: parent
                                text: bridge.running ? root.host.tr("ИДЁТ ВЫПОЛНЕНИЕ", "RUNNING")
                                      : (root.host.displayProgressPercent >= 100 ? root.host.tr("ЗАВЕРШЕНО", "COMPLETED")
                                      : root.host.tr("ОЖИДАНИЕ", "IDLE"))
                                color: bridge.running ? themeTokens.aquaInk : (root.host.displayProgressPercent >= 100 ? themeTokens.actionInk : themeTokens.ink3)
                                font.family: themeTokens.mono
                                font.pixelSize: Math.round(10 * root.host.textScale)
                                font.letterSpacing: 0.8
                            }
                        }
                        Button {
                            objectName: "overviewOpenRunButton"
                            visible: bridge.running || bridge.lastSteps.length > 0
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
                        visible: !root.hasTaskContext
                        text: root.host.tr(
                            "Опишите задачу внизу — GigaForge спланирует работу, внесёт изменения и покажет результат.",
                            "Describe a task below. GigaForge will plan the work, make changes and show the result."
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

                    Text {
                        text: root.host.displayStatusText
                        visible: bridge.running
                            || ["failed", "cancelled"].indexOf(
                                String(bridge.lastRunStatus || "").toLowerCase()) >= 0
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
                        visible: bridge.running || bridge.lastSteps.length > 0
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
                Layout.fillWidth: true
                Layout.preferredHeight: 120
                spacing: 16 * root.host.densityScale

                Repeater {
                    model: [
                        { key: "forge", title: "Chat", ru: "диалоги", en: "conversations",
                          bodyRu: "История разговоров и проекты — в одном пространстве чата.",
                          bodyEn: "Project folders and conversation history in one chat workspace.",
                          footRu: bridge.chatSessions.length + " чатов · " + bridge.projectName,
                          footEn: bridge.chatSessions.length + " chats · " + bridge.projectName,
                          ready: true },
                        { key: "explore", title: "Explore", ru: "глубокое исследование", en: "deep research",
                          bodyRu: "Параллельные поиски, граф ссылок и сохраняемая библиотека источников.",
                          bodyEn: "Parallel searches, a source-link graph and a saved knowledge library.",
                          footRu: bridge.researchTopics.length + " поисков · " + bridge.researchLibrary.length + " источников",
                          footEn: bridge.researchTopics.length + " searches · " + bridge.researchLibrary.length + " sources",
                          ready: true },
                        { key: "orchestrate", title: "Orchestrate", ru: "координация", en: "coordination",
                          bodyRu: "Измеренные узлы, реальные участники и события выполнения.",
                          bodyEn: "Measured nodes, live participants and execution events.",
                          footRu: bridge.lastSteps.length + " узлов трассы · "
                              + bridge.events.length
                              + " событий выполнения",
                          footEn: bridge.lastSteps.length + " trace nodes · "
                              + bridge.events.length
                              + " runtime events",
                          ready: true }
                    ]
                    delegate: GlassCard {
                        required property var modelData
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        inset: 0
                        opacity: modelData.ready ? 1 : 0.62

                        ColumnLayout {
                            anchors.fill: parent
                            anchors.margins: 14
                            spacing: 0 * root.host.densityScale

                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 8 * root.host.densityScale
                                Text {
                                    text: modelData.title
                                    color: themeTokens.ink
                                    font.family: themeTokens.display
                                    font.pixelSize: Math.round(14 * root.host.textScale)
                                    font.bold: true
                                }
                                Text {
                                    text: root.host.lang === "en" ? modelData.en : modelData.ru
                                    color: themeTokens.ink4
                                    font.family: themeTokens.mono
                                    font.pixelSize: Math.round(10 * root.host.textScale)
                                    font.letterSpacing: 1
                                }
                                Item { Layout.fillWidth: true }
                                Rectangle {
                                    width: 6
                                    height: 6
                                    radius: 3
                                    color: modelData.key === "forge" ? themeTokens.mint
                                          : modelData.key === "explore" ? themeTokens.aqua : themeTokens.amber
                                }
                            }
                            Text {
                                text: root.host.lang === "en" ? modelData.bodyEn : modelData.bodyRu
                                color: themeTokens.ink2
                                font.pixelSize: Math.round(10.5 * root.host.textScale)
                                wrapMode: Text.WordWrap
                                maximumLineCount: 2
                                elide: Text.ElideRight
                                Layout.fillWidth: true
                                Layout.topMargin: 8 * root.host.densityScale
                            }
                            Item { Layout.fillHeight: true }
                            Text {
                                text: root.host.lang === "en" ? modelData.footEn : modelData.footRu
                                color: themeTokens.ink4
                                font.family: themeTokens.mono
                                font.pixelSize: Math.round(10 * root.host.textScale)
                            }
                        }

                        MouseArea {
                            anchors.fill: parent
                            enabled: modelData.ready
                            cursorShape: modelData.ready ? Qt.PointingHandCursor : Qt.ArrowCursor
                            onClicked: root.host.navigateTo(modelData.key, false)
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
                Layout.preferredHeight: 148
                spacing: 16 * root.host.densityScale

                GlassCard {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    inset: 0
                    ColumnLayout {
                        anchors.fill: parent
                        anchors.margins: 14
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
                                text: bridge.events.length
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
                            visible: bridge.events.length > 0
                            model: bridge.events.slice(-4).reverse()
                            delegate: Item {
                                required property var modelData
                                width: ListView.view.width
                                height: 24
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
                                             : modelData.kind === "tool" ? themeTokens.aqua
                                             : modelData.kind === "step" ? themeTokens.primary : themeTokens.ink4
                                    }
                                    Text {
                                        text: String((modelData.data || {}).summary || modelData.text || "")
                                        color: themeTokens.ink2
                                        font.pixelSize: Math.round(10.5 * root.host.textScale)
                                        elide: Text.ElideRight
                                        Layout.fillWidth: true
                                    }
                                    Text {
                                        text: String(modelData.kind || "")
                                        color: themeTokens.ink4
                                        font.family: themeTokens.mono
                                        font.pixelSize: Math.round(10 * root.host.textScale)
                                    }
                                }
                            }
                        }
                        Text {
                            visible: bridge.events.length === 0
                            text: root.host.tr("События появятся после запуска задачи.\nЖурнал покажет шаги, инструменты и результат.", "Events appear after a task starts.\nThe log will show steps, tools and the result.")
                            color: themeTokens.ink4
                            font.pixelSize: Math.round(11 * root.host.textScale)
                            horizontalAlignment: Text.AlignHCenter
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            verticalAlignment: Text.AlignVCenter
                        }
                    }
                }

                GlassCard {
                    Layout.preferredWidth: 300
                    Layout.fillHeight: true
                    inset: 0
                    ColumnLayout {
                        anchors.fill: parent
                        anchors.margins: 14
                        spacing: 0 * root.host.densityScale
                        Text {
                            text: root.host.tr("СРЕДА", "ENVIRONMENT")
                            color: themeTokens.ink3
                            font.family: themeTokens.mono
                            font.pixelSize: Math.round(10 * root.host.textScale)
                            font.letterSpacing: 1.4
                            Layout.bottomMargin: 4 * root.host.densityScale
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
                        ? (root.hasTaskContext
                            ? (root.compactTaskLayout ? 280 : 312)
                            : (root.compactTaskLayout ? 166 : 180))
                        : modelData === "environments" ? 120 : 148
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
