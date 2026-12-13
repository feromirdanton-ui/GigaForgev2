import QtQuick
import QtQuick.Window
import QtQuick.Controls
import QtQuick.Layouts
import "AgentEvidence.js" as Evidence

Item {
    id: root
    signal openChatRequested()
    signal historyRequested()
    property string language: bridge.language
    property real textScale: 1.0
    property int selectedStepIndex: -1
    readonly property bool demoOnly: evidence.demo && runtimeAgents.length === 0
    readonly property var measuredSteps: demoOnly ? [] : bridge.lastSteps
    readonly property var selectedStep: selectedStepIndex >= 0 && selectedStepIndex < root.measuredSteps.length
        ? root.measuredSteps[selectedStepIndex] : null
    readonly property var evidence: Window.window && Window.window.agentEvidenceStore
        ? Window.window.agentEvidenceStore.current : Evidence.snapshot(bridge.events, bridge.agents, bridge.running)
    readonly property int boundary: evidence.boundary
    property int previousBoundary: -1
    readonly property var runtimeAgents: evidence.participants
    property string traceId: ""
    property bool errorsOnly: false
    readonly property var selectedAgent: runtimeAgents.find(function(agent) {
        return agent.id === root.traceId
    }) || null
    readonly property var traceEvents: selectedAgent ? selectedAgent.trace
        : evidence.events.filter(function(event) { return event.tag !== "pipeline.plan" }).reverse()
    readonly property var errorEvents: traceEvents.filter(function(event) { return event.state === "error" })
    readonly property var runtimeEvents: errorsOnly ? errorEvents : traceEvents
    readonly property int reportedOutcomes: evidence.counts.completed + evidence.counts.error
    readonly property var taskPlan: {
        const data = evidence.plan
        if (!data) return null
        const steps = data.plan.map(function(step) { return String(step || "").trim() })
            .filter(function(step) { return step.length > 0 }).slice(0, 24)
        return steps.length ? {steps: steps, strategy: String(data.strategy || ""),
                               score: Number(data.score) || 0, judge: data.judge === true} : null
    }
    onBoundaryChanged: {
        // Preserve the filter on rolling-window eviction, not on a new command
        // that already contains activity from the same role in this update.
        const evicted = boundary < previousBoundary && bridge.running && evidence.events.length > 0
        previousBoundary = boundary
        if (evicted)
            return
        root.traceId = ""
        root.errorsOnly = false
        root.selectedStepIndex = -1
    }
    Keys.onEscapePressed: function(event) {
        event.accepted = root.errorsOnly || root.traceId.length > 0
        if (root.errorsOnly)
            root.errorsOnly = false
        else
            root.traceId = ""
    }

    ThemeTokens { id: themeTokens; themeName: bridge.appearanceTheme; light: bridge.isLightTheme; compact: bridge.density === "compact" }
    function tr(ru, en) { return language === "en" ? en : ru }
    function stepStatusColor(status) {
        return Evidence.ink(Evidence.stateOf(status), themeTokens)
    }

    ScrollView {
        id: orchestrateScroll
        anchors.fill: parent
        clip: true
        ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
        ColumnLayout {
            width: orchestrateScroll.availableWidth
            spacing: 14 * (bridge.density === "compact" ? 0.85 : 1.0)

            RowLayout {
                Layout.fillWidth: true
                spacing: 12
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 3
                    Text { text: root.tr("ОРКЕСТРАЦИЯ", "ORCHESTRATION"); color: themeTokens.mist; font.family: themeTokens.mono; font.pixelSize: Math.round(9.5 * root.textScale); font.letterSpacing: 1.4 }
                    Text { text: root.tr("Ход задачи", "Task execution"); color: themeTokens.ink; font.family: themeTokens.display; font.pixelSize: Math.round(22 * root.textScale); font.bold: true }
                    Text {
                        text: bridge.running
                            ? root.tr("Трасса, участники и события, сообщённые во время выполнения.", "Trace, participants and events reported during execution.")
                            : root.tr("Фактические данные последнего запуска без условных этапов.", "Actual data from the latest run, without synthetic stages.")
                        color: themeTokens.graphite; font.family: themeTokens.text; font.pixelSize: Math.round(11.5 * root.textScale); wrapMode: Text.WordWrap; Layout.fillWidth: true
                    }
                }
                Button {
                    visible: bridge.canResumeGoal
                    text: root.tr("Продолжить Goal", "Continue Goal")
                    enabled: !bridge.running
                    onClicked: bridge.continueGoal()
                    background: Rectangle { radius: themeTokens.radiusControl; color: themeTokens.primaryTint; border.color: themeTokens.lineStrong }
                    contentItem: Text { text: parent.text; color: themeTokens.primaryDeep; font.family: themeTokens.text; font.pixelSize: Math.round(10.5 * root.textScale); font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; leftPadding: 10; rightPadding: 10 }
                }
                Button {
                    text: root.tr("История Goal", "Goal history")
                    onClicked: root.historyRequested()
                    background: Rectangle { radius: themeTokens.radiusControl; color: themeTokens.surface2; border.color: themeTokens.line }
                    contentItem: Text { text: parent.text; color: themeTokens.ink2; font.family: themeTokens.text; font.pixelSize: Math.round(10 * root.textScale); horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; leftPadding: 10; rightPadding: 10 }
                }
            }

            GlassCard {
                materialRole: "orchestration"
                Layout.fillWidth: true
                Layout.preferredHeight: 160
                Layout.minimumHeight: 140
                inset: 16
                glass: true
                accent: bridge.running ? themeTokens.aqua : "transparent"
                ColumnLayout {
                    anchors.fill: parent
                    spacing: 10
                    RowLayout {
                        Layout.fillWidth: true
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 3
                            Text { text: root.tr("ЗАПУСК", "RUN"); color: themeTokens.mist; font.family: themeTokens.mono; font.pixelSize: Math.round(9 * root.textScale); font.letterSpacing: 1.3 }
                            Text { text: bridge.lastGoal; color: themeTokens.ink; font.family: themeTokens.display; font.pixelSize: Math.round(15 * root.textScale); font.bold: true; elide: Text.ElideRight; maximumLineCount: 2; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                        }
                        Rectangle {
                            Layout.preferredHeight: 26
                            Layout.preferredWidth: runState.implicitWidth + 18
                            radius: themeTokens.radiusPill
                            color: root.demoOnly ? themeTokens.surface3 : bridge.running ? themeTokens.aquaTint : (bridge.progressPercent >= 100 ? themeTokens.primaryTint : themeTokens.surface3)
                            border.color: bridge.running ? themeTokens.aqua : themeTokens.line
                            Text {
                                id: runState
                                objectName: "orchestrationRunState"
                                anchors.centerIn: parent
                                text: root.demoOnly ? root.tr("ДЕМО", "DEMO")
                                    : bridge.running ? root.tr("ВЫПОЛНЯЕТСЯ", "RUNNING")
                                    : String(bridge.lastRunStatus || root.tr("Ожидание", "Idle")).toUpperCase()
                                color: bridge.running ? themeTokens.aquaInk : themeTokens.ink2
                                font.family: themeTokens.mono
                                font.pixelSize: Math.round(9 * root.textScale)
                                font.bold: true
                            }
                        }
                    }
                    RowLayout {
                        visible: !root.demoOnly
                        Layout.fillWidth: true
                        spacing: 12
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 5
                            RowLayout {
                                Layout.fillWidth: true
                                Text { text: root.tr("ПРОГРЕСС RUNTIME", "RUNTIME PROGRESS"); color: themeTokens.ink3; font.family: themeTokens.mono; font.pixelSize: Math.round(8.5 * root.textScale) }
                                Item { Layout.fillWidth: true }
                                Text {
                                    text: bridge.running || bridge.progressPercent > 0
                                        ? String(Math.max(0, Math.min(100, bridge.progressPercent))) + "%"
                                        : "—"
                                    color: themeTokens.ink2
                                    font.family: themeTokens.mono
                                    font.pixelSize: Math.round(9 * root.textScale)
                                }
                            }
                            Rectangle {
                                Layout.fillWidth: true
                                height: 4
                                radius: 2
                                color: themeTokens.surface3
                                Rectangle {
                                    width: parent.width * Math.max(0, Math.min(100, bridge.progressPercent)) / 100
                                    height: parent.height
                                    radius: 2
                                    color: bridge.running ? themeTokens.aqua : themeTokens.mint
                                }
                            }
                        }
                        Text {
                            text: String(root.measuredSteps.length) + root.tr(" измеренных узлов", " measured nodes")
                            color: themeTokens.ink3
                            font.family: themeTokens.mono
                            font.pixelSize: Math.round(8.5 * root.textScale)
                        }
                    }
                }
            }

            GlassCard {
                materialRole: "orchestration"
                objectName: "orchestrateTaskPlanCard"
                Layout.fillWidth: true
                Layout.preferredHeight: root.taskPlan
                    ? Math.min(300, 100 + Math.min(6, root.taskPlan.steps.length) * 30)
                    : 92
                Layout.minimumHeight: 88
                inset: 13
                glass: true
                accent: root.taskPlan ? themeTokens.aqua : "transparent"

                ColumnLayout {
                    anchors.fill: parent
                    spacing: 6

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 8
                        Text {
                            text: root.tr("ПЛАН ЗАДАЧИ", "TASK PLAN")
                            color: themeTokens.mist
                            font.family: themeTokens.mono
                            font.pixelSize: Math.round(9.5 * root.textScale)
                            font.letterSpacing: 1.2
                        }
                        Rectangle {
                            visible: !!root.taskPlan
                            radius: themeTokens.radiusPill
                            color: themeTokens.aquaTint
                            border.color: themeTokens.lineSoft
                            implicitWidth: planCount.implicitWidth + 14
                            implicitHeight: 20
                            Text {
                                id: planCount
                                anchors.centerIn: parent
                                text: root.taskPlan
                                    ? root.taskPlan.steps.length + root.tr(" шагов", " steps") : ""
                                color: themeTokens.aquaInk
                                font.family: themeTokens.mono
                                font.pixelSize: Math.round(8 * root.textScale)
                                font.bold: true
                            }
                        }
                        Item { Layout.fillWidth: true }
                        Text {
                            visible: !!root.taskPlan && root.taskPlan.strategy.length > 0
                            text: root.taskPlan ? root.taskPlan.strategy : ""
                            color: themeTokens.ink3
                            font.family: themeTokens.mono
                            font.pixelSize: Math.round(8 * root.textScale)
                            elide: Text.ElideRight
                            Layout.maximumWidth: 170
                        }
                    }

                    ListView {
                        objectName: "orchestratePlanSteps"
                        visible: !!root.taskPlan
                        model: root.taskPlan ? root.taskPlan.steps : []
                        Layout.fillWidth: true
                        Layout.preferredHeight: root.taskPlan
                            ? Math.min(190, Math.max(34, root.taskPlan.steps.length * 32)) : 0
                        clip: true
                        spacing: 2
                        ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                        delegate: RowLayout {
                            required property string modelData
                            required property int index
                            width: ListView.view.width
                            height: Math.max(30, planStepText.implicitHeight + 8)
                            spacing: 8
                            Rectangle {
                                Layout.preferredWidth: 20
                                Layout.preferredHeight: 20
                                radius: themeTokens.radiusPill
                                color: themeTokens.surface3
                                border.color: themeTokens.lineSoft
                                Text {
                                    anchors.centerIn: parent
                                    text: index < 9 ? "0" + String(index + 1) : String(index + 1)
                                    color: themeTokens.aquaInk
                                    font.family: themeTokens.mono
                                    font.pixelSize: Math.round(7.5 * root.textScale)
                                    font.bold: true
                                }
                            }
                            Text {
                                id: planStepText
                                text: modelData
                                color: themeTokens.ink2
                                font.family: themeTokens.text
                                font.pixelSize: Math.round(9.5 * root.textScale)
                                wrapMode: Text.WordWrap
                                maximumLineCount: 2
                                elide: Text.ElideRight
                                Layout.fillWidth: true
                            }
                        }
                    }

                    Text {
                        visible: !root.taskPlan
                        text: bridge.running
                            ? root.tr("План появится после завершения этапа планирования.", "The plan will appear when planning finishes.")
                            : root.tr("Этот запуск не сохранил список шагов плана.", "This run did not record a step-by-step plan.")
                        color: themeTokens.ink3
                        font.family: themeTokens.text
                        font.pixelSize: Math.round(10 * root.textScale)
                        wrapMode: Text.WordWrap
                        Layout.fillWidth: true
                    }

                    Text {
                        visible: !!root.taskPlan && root.taskPlan.score > 0
                        text: root.taskPlan
                            ? root.tr("Оценка плана · ", "Plan score · ") + root.taskPlan.score.toFixed(2)
                            : ""
                        color: themeTokens.ink4
                        font.family: themeTokens.mono
                        font.pixelSize: Math.round(7.5 * root.textScale)
                    }
                }
            }

            GridLayout {
                Layout.fillWidth: true
                columns: width >= 900 ? 2 : 1
                columnSpacing: 14
                rowSpacing: 14

                GlassCard {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    Layout.preferredHeight: 310
                    Layout.minimumHeight: 260
                    inset: 14
                    ColumnLayout {
                        anchors.fill: parent
                        spacing: 10
                        RowLayout {
                            Layout.fillWidth: true
                            Text { text: root.tr("УЧАСТНИКИ ЗАПУСКА", "RUN PARTICIPANTS"); color: themeTokens.mist; font.family: themeTokens.mono; font.pixelSize: Math.round(9.5 * root.textScale); font.letterSpacing: 1.2 }
                            Item { Layout.fillWidth: true }
                            Text {
                                objectName: "orchestrationOutcomes"
                                text: root.tr("С итогом: ", "Outcomes: ") + root.reportedOutcomes + "/" + root.runtimeAgents.length
                                visible: root.runtimeAgents.length > 0
                                color: themeTokens.ink3
                                font.family: themeTokens.mono
                                font.pixelSize: Math.round(9 * root.textScale)
                                Accessible.name: text
                                Accessible.description: root.tr("Итоги включают ошибки. Учитываются только участники с именами.",
                                    "Outcomes include errors. Only named participants are counted.")
                            }
                        }
                        ListView {
                            id: runTeamList
                            objectName: "orchestrationParticipants"
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            clip: true
                            model: root.runtimeAgents.length
                            spacing: 3
                            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                            delegate: Button {
                                id: participant
                                required property int index
                                readonly property var modelData: root.runtimeAgents[index]
                                    || ({id: "", name: "", state: "unknown", trace: []})
                                readonly property string stateLabel: Evidence.label(modelData.state, root.language)
                                readonly property string evidenceLabel: modelData.trace.length
                                    ? Evidence.detail(modelData.trace[0])
                                    : root.tr("Только сводка", "Summary only")
                                objectName: "orchestrationParticipant_" + index
                                width: runTeamList.width
                                height: Math.max(42, 38 * root.textScale)
                                enabled: modelData.trace.length > 0
                                Accessible.name: modelData.name + " · " + stateLabel + " · " + evidenceLabel
                                Accessible.selected: root.traceId === modelData.id
                                ToolTip.visible: hovered || visualFocus
                                ToolTip.text: Accessible.name
                                ToolTip.delay: 350
                                onClicked: {
                                    root.errorsOnly = false
                                    root.traceId = root.traceId === modelData.id ? "" : modelData.id
                                }
                                background: Rectangle {
                                    radius: themeTokens.radiusControl
                                    color: root.traceId === participant.modelData.id ? themeTokens.aquaTint
                                        : participant.hovered ? themeTokens.surface2 : "transparent"
                                    border.color: participant.visualFocus ? themeTokens.aquaInk : "transparent"
                                }
                                contentItem: RowLayout {
                                    spacing: 8
                                    Rectangle {
                                        Layout.preferredWidth: 7
                                        Layout.preferredHeight: 7
                                        radius: 4
                                        color: Evidence.ink(participant.modelData.state, themeTokens)
                                    }
                                    ColumnLayout {
                                        Layout.fillWidth: true
                                        spacing: 1
                                        Text {
                                            text: participant.modelData.name
                                            textFormat: Text.PlainText
                                            color: themeTokens.ink
                                            font.family: themeTokens.text
                                            font.pixelSize: Math.round(11 * root.textScale)
                                            font.bold: true
                                            elide: Text.ElideRight
                                            Layout.fillWidth: true
                                        }
                                        Text {
                                            text: participant.evidenceLabel
                                            color: themeTokens.ink3
                                            font.family: themeTokens.mono
                                            font.pixelSize: Math.round(9 * root.textScale)
                                            elide: Text.ElideRight
                                            Layout.fillWidth: true
                                        }
                                    }
                                    Text {
                                        text: participant.stateLabel
                                        color: Evidence.ink(participant.modelData.state, themeTokens)
                                        font.family: themeTokens.text
                                        font.pixelSize: Math.round(10 * root.textScale)
                                        font.bold: true
                                    }
                                }
                            }
                            Text {
                                anchors.centerIn: parent
                                visible: root.runtimeAgents.length === 0
                                text: root.evidence.demo ? root.tr("Демо · без запуска агентов", "Demo · no agent run")
                                    : root.evidence.dispatched !== null
                                        ? root.tr("Назначено задач: ", "Dispatched: ") + root.evidence.dispatched
                                            + root.tr(". Имена не сообщены.", ". No names reported.")
                                        : root.tr("Нет данных об участниках этого запуска.", "No participants reported for this run.")
                                color: themeTokens.ink3
                                font.family: themeTokens.text
                                font.pixelSize: Math.round(10 * root.textScale)
                                horizontalAlignment: Text.AlignHCenter
                                wrapMode: Text.WordWrap
                                width: parent.width - 24
                            }
                        }
                    }
                }

                GlassCard {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    Layout.preferredHeight: 310
                    Layout.minimumHeight: 260
                    inset: 14
                    ColumnLayout {
                        anchors.fill: parent
                        spacing: 10
                        RowLayout {
                            Layout.fillWidth: true
                            Text {
                                objectName: "orchestrationTraceName"
                                Layout.fillWidth: true
                                text: root.selectedAgent ? root.selectedAgent.name : root.tr("СОБЫТИЯ ВЫПОЛНЕНИЯ", "EXECUTION EVENTS")
                                textFormat: Text.PlainText
                                elide: Text.ElideRight
                                color: themeTokens.mist
                                font.family: themeTokens.mono
                                font.pixelSize: Math.round(9.5 * root.textScale)
                                font.letterSpacing: 1.2
                            }
                            Button {
                                objectName: "orchestrationErrorsOnly"
                                visible: root.errorsOnly || root.errorEvents.length > 0
                                text: root.errorsOnly ? root.tr("Снять фильтр", "Clear filter")
                                    : root.tr("Ошибки: ", "Errors: ") + root.errorEvents.length
                                Accessible.name: text
                                Accessible.description: root.tr("Только события с ошибками в текущей выборке",
                                    "Only errors in the retained events for this selection")
                                onClicked: root.errorsOnly = !root.errorsOnly
                                background: Rectangle {
                                    radius: themeTokens.radiusControl
                                    color: themeTokens.redTint
                                    border.color: parent.visualFocus || root.errorsOnly ? themeTokens.redInk : "transparent"
                                }
                                contentItem: Text {
                                    text: parent.text
                                    color: themeTokens.redInk
                                    font.family: themeTokens.text
                                    font.pixelSize: Math.round(10 * root.textScale)
                                    horizontalAlignment: Text.AlignHCenter
                                    verticalAlignment: Text.AlignVCenter
                                }
                            }
                            Button {
                                visible: root.selectedAgent !== null
                                objectName: "orchestrationAllEvents"
                                text: root.tr("Все события", "All events")
                                onClicked: {
                                    root.errorsOnly = false
                                    root.traceId = ""
                                }
                                background: Rectangle { radius: themeTokens.radiusControl; color: themeTokens.surface2; border.color: parent.visualFocus ? themeTokens.aquaInk : themeTokens.line }
                                contentItem: Text { text: parent.text; color: themeTokens.ink2; font.family: themeTokens.text; font.pixelSize: Math.round(10 * root.textScale); horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                            }
                            Text { text: String(root.runtimeEvents.length); color: themeTokens.ink3; font.family: themeTokens.mono; font.pixelSize: Math.round(9 * root.textScale) }
                        }
                        ListView {
                            id: latestEventsList
                            objectName: "orchestrationEvents"
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            clip: true
                            spacing: 1
                            model: root.runtimeEvents
                            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                            delegate: RowLayout {
                                required property var modelData
                                width: latestEventsList.width
                                height: 42
                                spacing: 8
                                Rectangle { width: 6; height: 6; radius: 3; color: Evidence.ink(modelData.state, themeTokens) }
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 1
                                    Text { text: Evidence.caption(modelData, root.language); textFormat: Text.PlainText; color: modelData.state === "error" ? themeTokens.redInk : themeTokens.ink; font.family: themeTokens.text; font.pixelSize: Math.round(10.5 * root.textScale); font.bold: true; elide: Text.ElideRight; Layout.fillWidth: true }
                                    Text { text: Evidence.detail(modelData); textFormat: Text.PlainText; color: themeTokens.ink3; font.family: themeTokens.text; font.pixelSize: Math.round(9 * root.textScale); elide: Text.ElideRight; Layout.fillWidth: true }
                                }
                            }
                            Text {
                                anchors.centerIn: parent
                                visible: root.runtimeEvents.length === 0
                                text: root.errorsOnly ? root.tr("В текущей выборке нет ошибок.", "No errors in retained events.")
                                    : root.tr("События появятся, когда runtime сообщит шаг, инструмент или ошибку.", "Events appear when runtime reports a step, tool call or error.")
                                color: themeTokens.ink3
                                font.family: themeTokens.text
                                font.pixelSize: Math.round(10 * root.textScale)
                                horizontalAlignment: Text.AlignHCenter
                            }
                        }
                    }
                }
            }

            GlassCard {
                Layout.fillWidth: true
                Layout.preferredHeight: Math.max(220, Math.min(340, 112 + root.measuredSteps.length * 30))
                Layout.minimumHeight: 200
                inset: 14
                ColumnLayout {
                    anchors.fill: parent
                    spacing: 8
                    RowLayout {
                        Layout.fillWidth: true
                        Text { text: root.tr("ФАКТИЧЕСКАЯ ТРАССА", "MEASURED EXECUTION TRACE"); color: themeTokens.mist; font.family: themeTokens.mono; font.pixelSize: Math.round(9.5 * root.textScale); font.letterSpacing: 1.2 }
                        Item { Layout.fillWidth: true }
                        Button { text: root.tr("Открыть чат", "Open chat"); onClicked: root.openChatRequested(); background: Rectangle { radius: themeTokens.radiusControl; color: themeTokens.surface2; border.color: themeTokens.line } contentItem: Text { text: parent.text; color: themeTokens.ink2; font.family: themeTokens.text; font.pixelSize: Math.round(9.5 * root.textScale); horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; leftPadding: 8; rightPadding: 8 } }
                    }
                    Item {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        ListView {
                            id: runStepList
                            anchors.fill: parent
                            clip: true
                            spacing: 1
                            model: root.measuredSteps
                            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                            delegate: Item {
                                required property var modelData
                                required property int index
                                width: runStepList.width
                                height: 30
                                Rectangle {
                                    anchors.fill: parent
                                    radius: themeTokens.radiusControl
                                    color: root.selectedStepIndex === index ? themeTokens.surface2 : "transparent"
                                }
                                RowLayout {
                                    anchors.fill: parent
                                    anchors.leftMargin: 8
                                    anchors.rightMargin: 8
                                    spacing: 8
                                    Rectangle { width: 6; height: 6; radius: 3; color: root.stepStatusColor(modelData.status) }
                                    Text { text: modelData.node || root.tr("Неизвестный узел", "Unnamed node"); color: themeTokens.ink; font.family: themeTokens.mono; font.pixelSize: Math.round(10 * root.textScale); Layout.fillWidth: true; elide: Text.ElideRight }
                                    Text { text: String(modelData.attempts || 1) + root.tr(" попыт.", " attempt(s)"); color: themeTokens.ink3; font.family: themeTokens.text; font.pixelSize: Math.round(9 * root.textScale) }
                                    Text { text: Number(modelData.ms) > 0 ? String(modelData.ms) + " ms" : "—"; color: themeTokens.ink3; font.family: themeTokens.mono; font.pixelSize: Math.round(9 * root.textScale); Layout.preferredWidth: 70; horizontalAlignment: Text.AlignRight }
                                    Text { text: modelData.status || "—"; color: root.stepStatusColor(modelData.status); font.family: themeTokens.text; font.pixelSize: Math.round(9 * root.textScale); Layout.preferredWidth: 90; horizontalAlignment: Text.AlignRight; elide: Text.ElideRight }
                                }
                                TapHandler {
                                    onTapped: root.selectedStepIndex = index
                                }
                            }
                        }
                        Text {
                            anchors.centerIn: parent
                            width: Math.min(parent.width - 20, 420)
                            visible: root.measuredSteps.length === 0
                            text: root.tr("Измеренные узлы и длительность появятся, когда runtime сохранит трассу.", "Measured nodes and timings appear when runtime records a trace.")
                            color: themeTokens.ink3
                            font.family: themeTokens.text
                            font.pixelSize: Math.round(10 * root.textScale)
                            horizontalAlignment: Text.AlignHCenter
                            wrapMode: Text.WordWrap
                        }
                    }
                    Text {
                        visible: root.selectedStep !== null
                        Layout.fillWidth: true
                        text: root.selectedStep
                            ? String(root.selectedStep.node || "") + " · " + String(root.selectedStep.status || root.tr("статус не указан", "status not reported"))
                                + " · " + String(root.selectedStep.attempts || 1) + root.tr(" попыток", " attempts")
                                + " · " + (Number(root.selectedStep.ms) > 0 ? String(root.selectedStep.ms) + " ms" : root.tr("время не измерено", "duration not measured"))
                            : ""
                        color: themeTokens.ink3
                        font.family: themeTokens.mono
                        font.pixelSize: Math.round(9 * root.textScale)
                        elide: Text.ElideRight
                    }
                }
            }
        }
    }
}

