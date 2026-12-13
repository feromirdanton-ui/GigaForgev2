import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: root
    property var host

    ThemeTokens {
        id: themeTokens
        themeName: bridge.appearanceTheme
        light: bridge.isLightTheme
        compact: bridge.density === "compact"
        motion: bridge.motionEnabled
    }
    objectName: "monitoringWorkspace"
    property string eventFilter: "all"
    readonly property var runtimeEvents: {
        const events = bridge.events
        let latestCommand = -1
        for (let index = 0; index < events.length; index++) {
            const event = events[index]
            if (event.kind === "command" && ((event.data || {}).role === "user"))
                latestCommand = index
        }
        return events.slice(latestCommand + 1).filter(function(event) {
            return event.kind === "step" || event.kind === "tool" || event.kind === "error"
        })
    }
    readonly property int currentErrorCount: root.runtimeEvents.filter(function(event) {
        return event.kind === "error"
    }).length
    readonly property int toolCallCount: root.runtimeEvents.filter(function(event) {
        return event.kind === "tool"
    }).length
    readonly property var activeAgents: bridge.agents.filter(function(agent) {
        const status = String(agent.status || "")
        return status !== "В каталоге" && status !== "Available"
    })
    readonly property var filteredEvents: root.runtimeEvents.slice().reverse().filter(function(event) {
        if (root.eventFilter === "errors")
            return event.kind === "error"
        if (root.eventFilter === "tools")
            return event.kind === "tool"
        return true
    })
    readonly property real measuredNodeTimeMs: bridge.lastSteps.reduce(function(total, step) {
        return total + Math.max(0, Number(step.ms) || 0)
    }, 0)
    function durationLabel(value) {
        const seconds = Math.round(Math.max(0, Number(value) || 0) / 1000)
        if (!seconds)
            return "—"
        const remainder = seconds % 60
        return Math.floor(seconds / 60) + ":" + (remainder < 10 ? "0" : "") + remainder
    }
    GlassCard {
        materialRole: "monitoring"
        anchors.fill: parent
        inset: 0
        ColumnLayout {
            anchors.fill: parent
            spacing: 0 * root.host.densityScale

            RowLayout {
                Layout.fillWidth: true
                Layout.margins: 16
                Text {
                    text:root.host.tr("СОСТОЯНИЕ СИСТЕМЫ", "SYSTEM HEALTH")
                    color: themeTokens.mist
                    font.family: themeTokens.display
                    font.pixelSize: Math.round(10 * root.host.textScale)
                    font.bold: true
                    font.letterSpacing: 1.6
                    font.capitalization: Font.AllUppercase
                }
                Item { Layout.fillWidth: true }
                Text {
                    text: bridge.connectionStatus
                    color: themeTokens.graphite
                    font.family: themeTokens.mono
                    font.pixelSize: Math.round(9.5 * root.host.textScale)
                }
            }
            Rectangle { Layout.fillWidth: true; height: 1; color: themeTokens.rule }

            RowLayout {
                objectName: "monitoringResources"
                Layout.fillWidth: true
                Layout.preferredHeight: 78
                Layout.leftMargin: 16
                Layout.rightMargin: 16
                Repeater {
                    model: [
                        {
                            label: root.host.tr("ТОКЕНЫ · ПОСЛЕДНИЙ ЗАПУСК", "TOKENS · LAST RUN"),
                            value: bridge.runTokenTotal > 0
                                ? bridge.runTokenTotal.toLocaleString()
                                : "—",
                            note: bridge.taskTokenBudget > 0
                                ? root.host.tr("лимит ", "limit ") + bridge.taskTokenBudget.toLocaleString()
                                : root.host.tr("последний сохранённый запуск", "latest recorded run")
                        },
                        {
                            label: root.host.tr("СУММА ДЛИТЕЛЬНОСТЕЙ УЗЛОВ", "NODE DURATION SUM"),
                            value: root.durationLabel(root.measuredNodeTimeMs),
                            note: root.host.tr("сумма фактических замеров", "sum of measured node times")
                        },
                        {
                            label: root.host.tr("ВЫЗОВЫ ИНСТРУМЕНТОВ", "TOOL CALLS"),
                            value: String(root.toolCallCount),
                            note: root.host.tr("в текущей истории", "in current history")
                        }
                    ]
                    delegate: Item {
                        required property var modelData
                        required property int index
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        Rectangle {
                            anchors.left: parent.left
                            anchors.top: parent.top
                            anchors.bottom: parent.bottom
                            width: 1
                            color: themeTokens.rule
                            visible: index > 0
                        }
                        ColumnLayout {
                            anchors.fill: parent
                            anchors.margins: 12
                            spacing: 3
                            Text {
                                text: modelData.label
                                color: themeTokens.mist
                                font.family: themeTokens.mono
                                font.pixelSize: Math.round(8.5 * root.host.textScale)
                            }
                            Text {
                                text: modelData.value
                                color: themeTokens.ink
                                font.family: themeTokens.display
                                font.pixelSize: Math.round(18 * root.host.textScale)
                                font.bold: true
                            }
                            Text {
                                text: modelData.note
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

            RowLayout {
                Layout.fillWidth: true
                Layout.preferredHeight: 92
                Layout.maximumHeight: 92
                spacing: 0 * root.host.densityScale
                Repeater {
                    model: [
                        {
                            label: root.host.tr("ПОДКЛЮЧЕНИЕ", "CONNECTION"),
                            value: bridge.connected ? root.host.tr("Онлайн", "Online") : root.host.tr("Офлайн", "Offline"),
                            note: bridge.connectionStatus
                        },
                        {
                            label: root.host.tr("ПОСЛЕДНИЙ ЗАПУСК", "LATEST RUN"),
                            value: root.host.displayRunStatus,
                            note: bridge.running ? root.host.tr("выполняется сейчас", "currently running") : root.host.tr("текущее состояние", "current status")
                        },
                        {
                            label: root.host.tr("УЧАСТНИКИ ЗАПУСКА", "RUN PARTICIPANTS"),
                            value: String(root.activeAgents.length),
                            note: root.host.tr("сообщены runtime", "reported by runtime")
                        },
                        {
                            label: root.host.tr("ОШИБКИ", "ERRORS"),
                            value: String(root.currentErrorCount),
                            note: root.host.tr("записаны в событиях", "recorded in events")
                        }
                    ]
                    delegate: Item {
                        required property var modelData
                        required property int index
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        Rectangle {
                            anchors.left: parent.left
                            anchors.top: parent.top
                            anchors.bottom: parent.bottom
                            width: 1
                            color: themeTokens.rule
                            visible: index > 0
                        }
                        ColumnLayout {
                            anchors.fill: parent
                            anchors.margins: 16
                            spacing: 4 * root.host.densityScale
                            Text {
                                text: modelData.label
                                color: themeTokens.mist
                                font.family: themeTokens.display
                                font.pixelSize: Math.round(9 * root.host.textScale)
                                font.bold: true
                                font.letterSpacing: 1.4
                                font.capitalization: Font.AllUppercase
                            }
                            Text {
                                text: modelData.value
                                color: themeTokens.ink
                                font.family: themeTokens.display
                                font.pixelSize: Math.round(22 * root.host.textScale)
                                font.bold: true
                                elide: Text.ElideRight
                                Layout.fillWidth: true
                            }
                            Text {
                                text: modelData.note
                                color: themeTokens.mist
                                font.family: themeTokens.mono
                                font.pixelSize: Math.round(9 * root.host.textScale)
                                elide: Text.ElideRight
                                Layout.fillWidth: true
                            }
                        }
                    }
                }
            }
            Rectangle { Layout.fillWidth: true; height: 1; color: themeTokens.rule }

            RowLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: 0 * root.host.densityScale

                ColumnLayout {
                    Layout.preferredWidth: 250
                    Layout.minimumWidth: 180
                    Layout.fillHeight: true
                    Layout.margins: 16
                    spacing: 10 * root.host.densityScale
                    RowLayout {
                        Layout.fillWidth: true
                        Text {
                            text: root.host.tr("УЧАСТНИКИ ЗАПУСКА", "RUN PARTICIPANTS")
                            color: themeTokens.mist
                            font.family: themeTokens.display
                            font.pixelSize: Math.round(9 * root.host.textScale)
                            font.bold: true
                            font.letterSpacing: 1.1
                            font.capitalization: Font.AllUppercase
                        }
                        Item { Layout.fillWidth: true }
                        Text {
                            text: String(root.activeAgents.length)
                            color: themeTokens.ink3
                            font.family: themeTokens.mono
                            font.pixelSize: Math.round(9.5 * root.host.textScale)
                        }
                    }
                    ListView {
                        id: monitoringAgentsList
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        clip: true
                        spacing: 4 * root.host.densityScale
                        model: root.activeAgents
                        delegate: RowLayout {
                            required property var modelData
                            width: monitoringAgentsList.width
                            height: 38
                            spacing: 8 * root.host.densityScale
                            Rectangle {
                                width: 7
                                height: 7
                                radius: 4
                                color: modelData.statusColor || themeTokens.mint
                            }
                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: 1
                                Text {
                                    text: modelData.name || modelData.role || root.host.tr("Участник", "Participant")
                                    color: themeTokens.ink
                                    font.pixelSize: Math.round(10.5 * root.host.textScale)
                                    font.bold: true
                                    elide: Text.ElideRight
                                    Layout.fillWidth: true
                                }
                                Text {
                                    text: modelData.roleRu || modelData.role || ""
                                    color: themeTokens.ink3
                                    font.pixelSize: Math.round(9 * root.host.textScale)
                                    elide: Text.ElideRight
                                    Layout.fillWidth: true
                                }
                            }
                            Text {
                                text: modelData.status || ""
                                color: modelData.statusColor || themeTokens.ink3
                                font.family: themeTokens.mono
                                font.pixelSize: Math.round(8.5 * root.host.textScale)
                                elide: Text.ElideRight
                                Layout.maximumWidth: 80
                            }
                        }
                        Text {
                            anchors.centerIn: parent
                            visible: root.activeAgents.length === 0
                            text: root.host.tr("Нет участников, сообщённых runtime.", "No participants reported by runtime.")
                            color: themeTokens.ink3
                            font.pixelSize: Math.round(10 * root.host.textScale)
                            wrapMode: Text.WordWrap
                            horizontalAlignment: Text.AlignHCenter
                            width: parent.width - 20
                        }
                    }
                }

                Rectangle { Layout.fillHeight: true; width: 1; color: themeTokens.rule }

                ColumnLayout {
                    Layout.preferredWidth: 420
                    Layout.fillHeight: true
                    Layout.margins: 16
                    spacing: 6 * root.host.densityScale
                    RowLayout {
                        Layout.fillWidth: true
                        Text {
                            text: root.host.tr("АКТИВНОСТЬ RUNTIME", "RUNTIME ACTIVITY")
                            color: themeTokens.mist
                            font.family: themeTokens.display
                            font.pixelSize: Math.round(9 * root.host.textScale)
                            font.bold: true
                            font.letterSpacing: 1.4
                            font.capitalization: Font.AllUppercase
                        }
                        Item { Layout.fillWidth: true }
                        Text {
                            text: String(root.filteredEvents.length)
                            color: themeTokens.ink3
                            font.family: themeTokens.mono
                            font.pixelSize: Math.round(9.5 * root.host.textScale)
                        }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 5 * root.host.densityScale
                        Repeater {
                            model: [
                                { key: "all", ru: "Все", en: "All" },
                                { key: "errors", ru: "Ошибки", en: "Errors" },
                                { key: "tools", ru: "Инструменты", en: "Tools" }
                            ]
                            delegate: Button {
                                required property var modelData
                                text: root.host.language === "en" ? modelData.en : modelData.ru
                                onClicked: root.eventFilter = modelData.key
                                background: Rectangle {
                                    radius: themeTokens.radiusPill
                                    color: root.eventFilter === modelData.key ? themeTokens.primaryTint : themeTokens.surface2
                                    border.color: root.eventFilter === modelData.key ? themeTokens.primary : themeTokens.line
                                }
                                contentItem: Text {
                                    text: parent.text
                                    color: root.eventFilter === modelData.key ? themeTokens.primaryDeep : themeTokens.ink3
                                    font.family: themeTokens.text
                                    font.pixelSize: Math.round(9 * root.host.textScale)
                                    horizontalAlignment: Text.AlignHCenter
                                    verticalAlignment: Text.AlignVCenter
                                    leftPadding: 8
                                    rightPadding: 8
                                }
                                Layout.preferredHeight: 24
                            }
                        }
                        Item { Layout.fillWidth: true }
                    }
                    Item {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        ListView {
                            anchors.fill: parent
                            visible: root.filteredEvents.length > 0
                            clip: true
                            spacing: 0 * root.host.densityScale
                            model: root.filteredEvents
                            delegate: Item {
                                required property var modelData
                                width: ListView.view.width
                                height: 30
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
                                    Text {
                                        text: modelData.kind === "error" ? "ошибка"
                                            : modelData.kind === "step" ? "этап"
                                            : modelData.kind === "tool" ? "инстр."
                                            : modelData.kind === "command" ? "задача" : "событие"
                                        color: modelData.kind === "error" ? themeTokens.fail : themeTokens.mist
                                        font.family: themeTokens.mono
                                        font.pixelSize: Math.round(9 * root.host.textScale)
                                        Layout.preferredWidth: 44
                                    }
                                    Text {
                                        text: ((modelData.data || {}).summary || modelData.text || ((modelData.data || {}).status || "обновление состояния"))
                                        color: modelData.kind === "error" ? themeTokens.fail : themeTokens.graphite
                                        font.pixelSize: Math.round(10.5 * root.host.textScale)
                                        elide: Text.ElideRight
                                        Layout.fillWidth: true
                                    }
                                }
                            }
                        }
                        Text {
                            anchors.centerIn: parent
                            visible: root.filteredEvents.length === 0
                            text: root.runtimeEvents.length === 0
                                ? root.host.tr("События появятся после запуска задачи.", "Events will appear after a task starts.")
                                : root.host.tr("Нет событий в этом фильтре.", "No events match this filter.")
                            color: themeTokens.mist
                            font.pixelSize: Math.round(10.5 * root.host.textScale)
                        }
                    }
                }
            }
        }
    }
}
