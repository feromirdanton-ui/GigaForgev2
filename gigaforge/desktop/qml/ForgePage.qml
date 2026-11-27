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
    signal projectFolderRequested()

    ThemeTokens {
        id: themeTokens
        themeName: bridge.appearanceTheme
        light: bridge.isLightTheme
        compact: bridge.density === "compact"
        motion: bridge.motionEnabled
    }
    GlassCard {
        anchors.fill: parent
        inset: 16
        ColumnLayout {
            anchors.fill: parent
            spacing: 10 * root.host.densityScale
            RowLayout {
                Layout.fillWidth: true
                spacing: 9 * root.host.densityScale
                Rectangle { width: 36
                    height: 36
                    radius: themeTokens.radius
                    color: themeTokens.emberTint
                    Text {
    anchors.centerIn: parent
                    text: bridge.windowsIconFontAvailable ? "\uE943" : "C"
                    font.family: bridge.iconFontFamily
                    color: ocean
                    font.pixelSize: Math.round(17 * root.host.textScale) } }
                ColumnLayout {
                    spacing: 1 * root.host.densityScale
                    Text {
    font.family: themeTokens.text
    text: root.host.tr("ДИАЛОГ", "CONVERSATION")
                        color: ink
                        font.pixelSize: Math.round(14 * root.host.textScale)
                        font.bold: true }
                    Text {
    font.family: themeTokens.text
    text: bridge.running ? root.host.displayStatusText
        : bridge.mode === "chat" ? root.host.tr("История проекта и новый диалог", "Project history and new conversations")
        : bridge.mode === "agent" ? root.host.tr("Один цикл разработки", "Single development cycle")
        : root.host.tr("Последовательные циклы до результата", "Iterate until the outcome is verified")
                        color: inkSoft
                        font.pixelSize: Math.round(10.5 * root.host.textScale)
                        elide: Text.ElideRight
                        Layout.fillWidth: true }
                }
                Item { Layout.fillWidth: true }
                Text {
    font.family: themeTokens.text
    text: bridge.approvalMode === "ask"
        ? root.host.tr("Ask · подтверждение правок", "Ask · approve edits")
        : root.host.tr("Always allow · автоприменение", "Always allow · apply edits")
                    color: inkSoft
                    font.pixelSize: Math.round(9.5 * root.host.textScale) }
            }
            Rectangle { Layout.fillWidth: true
                height: 1
                color: themeTokens.rule }
            ListView {
                id: transcript
                objectName: "chatTranscript"
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                spacing: 11 * root.host.densityScale
                model: root.host.chatTranscriptEvents
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                delegate: Item {
                    id: messageRow
                    required property var modelData
                    property bool fromUser: (modelData.data || {}).role === "user"
                    property bool toolGroup: modelData.kind === "toolGroup"
                    property bool toolGroupExpanded: toolGroup
                        && root.host.expandedToolGroups[String(modelData.groupId)] === true
                    property bool eventStep: modelData.kind === "step" || modelData.kind === "tool"
                    width: transcript.width
                    height: toolGroup
                        ? toolGroupBubble.height + 8 : messageBubble.implicitHeight + 8
                    Rectangle {
                        id: messageBubble
                        visible: !messageRow.toolGroup
                        x: messageRow.fromUser ? messageRow.width - width : 0
                        y: 4
                        width: messageRow.fromUser
                            ? Math.min(messageRow.width * 0.76, Math.max(180, bodyText.implicitWidth + 28))
                            : messageRow.width * (messageRow.eventStep ? 0.76 : 0.82)
                        implicitHeight: messageColumn.implicitHeight + 24
                        radius: messageRow.eventStep ? 13 : 20
                        color: modelData.kind === "error" ? "#12D36F83"
                             : messageRow.fromUser ? themeTokens.emberTint
                             : messageRow.eventStep ? themeTokens.surface : themeTokens.surface2
                        border.color: modelData.kind === "error" ? themeTokens.fail
                                    : messageRow.fromUser ? themeTokens.lineStrong : themeTokens.lineSoft
                        ColumnLayout {
                            id: messageColumn
                            anchors.fill: parent
                            anchors.margins: 13
                            spacing: 4 * root.host.densityScale
                            Text {
                                font.family: themeTokens.text
                                visible: messageRow.fromUser
                                         || messageRow.eventStep
                                         || modelData.kind === "error"
                                text: {
                                    const data = modelData.data || {}
                                    if (messageRow.fromUser)
                                        return root.host.tr("Вы", "You")
                                    if (modelData.kind === "step")
                                        return String(data.node || root.host.tr("Этап", "Stage"))
                                            + " · " + root.host.statusLabel(data.status)
                                    if (modelData.kind === "tool")
                                        return String(data.name || root.host.tr("Инструмент", "Tool"))
                                    return root.host.tr("Ошибка", "Error")
                                }
                                color: modelData.kind === "error" ? themeTokens.fail
                                     : messageRow.fromUser ? themeTokens.ember : ocean
                                font.pixelSize: Math.round(9.5 * root.host.textScale)
                                font.bold: true
                                Layout.fillWidth: true
                                elide: Text.ElideRight
                            }
                            Text {
                                id: bodyText
                                font.family: themeTokens.text
                                visible: !!modelData.text
                                         && modelData.kind !== "snapshot"
                                         && modelData.kind !== "step"
                                text: String(modelData.text || "")
                                color: modelData.kind === "error" ? themeTokens.fail
                                     : messageRow.fromUser ? ink : inkSoft
                                font.pixelSize: Math.round((messageRow.fromUser ? 11.5 : 10.5) * root.host.textScale)
                                font.bold: messageRow.fromUser
                                wrapMode: Text.Wrap
                                textFormat: Text.PlainText
                                Layout.fillWidth: true
                            }
                        }
                        Rectangle {
                            id: toolGroupBubble
                            visible: messageRow.toolGroup
                            x: 0
                            y: 4
                            width: messageRow.width * 0.76
                            height: toolGroupColumn.implicitHeight + 18
                            radius: 13
                            color: themeTokens.surface
                            border.color: themeTokens.lineSoft
                            ColumnLayout {
                                id: toolGroupColumn
                                anchors.fill: parent
                                anchors.margins: 9
                                spacing: 5 * root.host.densityScale
                                Button {
                                    objectName: messageRow.toolGroup
                                        ? "toggleToolCallsGroup_" + messageRow.modelData.groupId : ""
                                    Accessible.name: root.host.tr(
                                        "Показать или скрыть вызовы инструментов",
                                        "Show or hide tool calls"
                                    )
                                    Layout.fillWidth: true
                                    Layout.preferredHeight: 24
                                    onClicked: root.host.toggleToolGroup(messageRow.modelData.groupId)
                                    background: Item {}
                                    contentItem: RowLayout {
                                        spacing: 7
                                        Text {
                                            text: {
                                                const count = (messageRow.modelData.toolEvents || []).length
                                                return root.host.tr(
                                                    "Вызовы инструментов · " + count,
                                                    "Tool calls · " + count
                                                )
                                            }
                                            color: themeTokens.ink2
                                            font.family: themeTokens.text
                                            font.pixelSize: Math.round(9.5 * root.host.textScale)
                                            font.bold: true
                                            Layout.fillWidth: true
                                        }
                                        Text {
                                            text: messageRow.toolGroupExpanded ? "⌃" : "⌄"
                                            color: themeTokens.aquaInk
                                            font.pixelSize: Math.round(12 * root.host.textScale)
                                        }
                                    }
                                }
                                Repeater {
                                    model: messageRow.modelData.toolEvents || []
                                    delegate: ColumnLayout {
                                        required property var modelData
                                        visible: messageRow.toolGroupExpanded
                                        Layout.fillWidth: true
                                        spacing: 2
                                        Text {
                                            text: String((modelData.data || {}).name
                                                || root.host.tr("Инструмент", "Tool"))
                                            color: themeTokens.aquaInk
                                            font.family: themeTokens.mono
                                            font.pixelSize: Math.round(8.5 * root.host.textScale)
                                            elide: Text.ElideRight
                                            Layout.fillWidth: true
                                        }
                                        Text {
                                            visible: !!modelData.text
                                            text: String(modelData.text || "")
                                            color: themeTokens.ink3
                                            font.family: themeTokens.text
                                            font.pixelSize: Math.round(9 * root.host.textScale)
                                            wrapMode: Text.Wrap
                                            textFormat: Text.PlainText
                                            Layout.fillWidth: true
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
                ColumnLayout {
                    anchors.centerIn: parent
                    width: Math.min(parent.width - 40, 820)
                    spacing: (root.host.width < 1320 ? 8 : 12) * root.host.densityScale
                    visible: bridge.events.length === 0

                    RowLayout {
                        objectName: "chatWelcomeHero"
                        Layout.fillWidth: true
                        spacing: (root.host.width < 1320 ? 14 : 22) * root.host.densityScale
                        Rectangle {
                            Layout.preferredWidth: root.host.width < 1320
                                ? 84 * root.host.densityScale : 132 * root.host.densityScale
                            Layout.preferredHeight: Layout.preferredWidth
                            radius: width / 2
                            color: themeTokens.surface2
                            border.color: themeTokens.lineStrong
                            gradient: Gradient {
                                GradientStop { position: 0.0; color: themeTokens.aquaTint }
                                GradientStop { position: 1.0; color: themeTokens.mintTint }
                            }
                            LivingCore {
                                anchors.fill: parent
                                anchors.margins: 5 * root.host.densityScale
                                energy: 0.2
                                accent: themeTokens.aqua
                                secondary: themeTokens.cobalt
                                active: bridge.motionEnabled
                                motionEnabled: bridge.motionEnabled
                            }
                        }
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 7 * root.host.densityScale
                            RowLayout {
                                spacing: 6
                                Rectangle {
                                    width: 6
                                    height: 6
                                    radius: 3
                                    color: bridge.running ? themeTokens.aqua : themeTokens.mint
                                }
                                Text {
                                    text: root.host.tr("GIGAFORGE · ГОТОВ К РАБОТЕ", "GIGAFORGE · READY TO WORK")
                                    color: themeTokens.ink3
                                    font.family: themeTokens.mono
                                    font.pixelSize: Math.round(8 * root.host.textScale)
                                    font.letterSpacing: 0.9
                                }
                            }
                            Text {
                                text: bridge.mode === "chat"
                                    ? root.host.tr("Чем займёмся?", "What can we work on?")
                                    : root.host.tr("Начните с одной задачи", "Start with one task")
                                color: ink
                                font.family: themeTokens.display
                                font.pixelSize: Math.round((root.host.width < 1320 ? 24 : 29) * root.host.textScale)
                                font.bold: true
                                Layout.fillWidth: true
                                wrapMode: Text.WordWrap
                            }
                            Text {
                                text: bridge.mode === "chat"
                                    ? root.host.tr("Идеи, проект и исследования — в одном живом рабочем пространстве.",
                                                "Ideas, project work and research — together in one live workspace.")
                                    : bridge.mode === "agent"
                                        ? root.host.tr("Опишите задачу для одного цикла работы и проверки.",
                                                    "Describe a task for one focused cycle of work and verification.")
                                        : root.host.tr("Задайте измеримый результат — Goal будет проверять каждый цикл.",
                                                    "Define an outcome for Goal to verify after each cycle.")
                                color: inkSoft
                                font.family: themeTokens.text
                                font.pixelSize: Math.round(10.5 * root.host.textScale)
                                Layout.fillWidth: true
                                Layout.maximumWidth: 560
                                wrapMode: Text.WordWrap
                            }
                            RowLayout {
                                Layout.topMargin: 2 * root.host.densityScale
                                spacing: 6 * root.host.densityScale
                                Rectangle {
                                    Layout.preferredWidth: 22
                                    Layout.preferredHeight: 22
                                    radius: 11
                                    color: themeTokens.aquaTint
                                    Text {
                                        anchors.centerIn: parent
                                        text: "▣"
                                        color: themeTokens.aquaInk
                                        font.pixelSize: 10
                                    }
                                }
                                Text {
                                    text: bridge.projectName
                                    color: themeTokens.ink
                                    font.family: themeTokens.text
                                    font.pixelSize: Math.round(9.5 * root.host.textScale)
                                    font.bold: true
                                    elide: Text.ElideRight
                                }
                                Text {
                                    text: "· " + bridge.files.length + root.host.tr(" файлов в контексте", " project files in context")
                                    color: themeTokens.ink3
                                    font.family: themeTokens.text
                                    font.pixelSize: Math.round(8.5 * root.host.textScale)
                                    elide: Text.ElideRight
                                    Layout.fillWidth: true
                                }
                                Button {
                                    objectName: "welcomeSwitchProjectButton"
                                    text: root.host.tr("Сменить", "Switch")
                                    Accessible.name: root.host.tr("Сменить текущий проект", "Switch the current project")
                                    onClicked: root.projectFolderRequested()
                                    background: Rectangle {
                                        radius: themeTokens.radiusPill
                                        color: parent.hovered ? themeTokens.mintTint : "transparent"
                                    }
                                    contentItem: Text {
                                        text: parent.text
                                        color: themeTokens.primaryDeep
                                        font.family: themeTokens.text
                                        font.pixelSize: Math.round(8.5 * root.host.textScale)
                                        font.bold: true
                                        horizontalAlignment: Text.AlignHCenter
                                        verticalAlignment: Text.AlignVCenter
                                        leftPadding: 8
                                        rightPadding: 8
                                    }
                                }
                            }
                        }
                    }
                    GridLayout {
                        objectName: "forgeStarterGrid"
                        Layout.fillWidth: true
                        columns: width < 560 ? 1 : 2
                        columnSpacing: 10 * root.host.densityScale
                        rowSpacing: (root.host.width < 1320 ? 6 : 10) * root.host.densityScale
                        Repeater {
                            objectName: "forgeStarterRepeater"
                            model: root.host.forgeStarters
                            delegate: Button {
                                required property int index
                                required property var modelData
                                objectName: "forgeStarterButton_" + index
                                Layout.fillWidth: true
                                Layout.preferredHeight: (root.host.width < 1320 ? 78 : 96) * root.host.densityScale
                                padding: 0
                                Accessible.name: modelData.title + ". " + modelData.detail
                                onClicked: {
                                    composer.text = modelData.prompt
                                    composer.forceActiveFocus()
                                }

                                background: Rectangle {
                                    radius: themeTokens.radiusControl
                                    color: parent.down ? themeTokens.emberTint
                                         : parent.hovered
                                             ? Qt.rgba(modelData.tint.r, modelData.tint.g, modelData.tint.b, 0.34)
                                             : themeTokens.surface2
                                    border.color: parent.activeFocus ? ocean
                                                 : parent.down ? themeTokens.ember
                                                 : parent.hovered ? themeTokens.lineStrong : themeTokens.lineSoft
                                    border.width: parent.activeFocus ? 2 : 1
                                    Behavior on color { ColorAnimation { duration: bridge.motionEnabled ? 140 : 0 } }
                                    Behavior on border.color { ColorAnimation { duration: bridge.motionEnabled ? 140 : 0 } }
                                }

                                contentItem: RowLayout {
                                    anchors.fill: parent
                                    anchors.margins: 13 * root.host.densityScale
                                    spacing: 11 * root.host.densityScale
                                    Rectangle {
                                        Layout.preferredWidth: 34 * root.host.densityScale
                                        Layout.preferredHeight: 34 * root.host.densityScale
                                        radius: themeTokens.radius
                                        color: modelData.tint
                                        Item {
                                            anchors.centerIn: parent
                                            width: 20
                                            height: 20
                                            visible: modelData.icon === "inspect"
                                            Rectangle {
                                                x: 2
                                                y: 2
                                                width: 11
                                                height: 11
                                                radius: 6
                                                color: "transparent"
                                                border.color: ocean
                                                border.width: 2
                                            }
                                            Rectangle {
                                                x: 12
                                                y: 12
                                                width: 6
                                                height: 2
                                                radius: 1
                                                rotation: 45
                                                color: ocean
                                            }
                                        }
                                        Item {
                                            anchors.centerIn: parent
                                            width: 20
                                            height: 20
                                            visible: modelData.icon === "create"
                                            Rectangle {
                                                anchors.centerIn: parent
                                                width: 2
                                                height: 13
                                                radius: 1
                                                color: ocean
                                            }
                                            Rectangle {
                                                anchors.centerIn: parent
                                                width: 13
                                                height: 2
                                                radius: 1
                                                color: ocean
                                            }
                                        }
                                        Item {
                                            anchors.centerIn: parent
                                            width: 20
                                            height: 20
                                            visible: modelData.icon === "quality"
                                            Rectangle {
                                                x: 2
                                                y: 9
                                                width: 7
                                                height: 2
                                                radius: 1
                                                rotation: 45
                                                color: ocean
                                            }
                                            Rectangle {
                                                x: 6
                                                y: 9
                                                width: 12
                                                height: 2
                                                radius: 1
                                                rotation: -45
                                                color: ocean
                                            }
                                        }
                                    }
                                    ColumnLayout {
                                        Layout.fillWidth: true
                                        spacing: 4 * root.host.densityScale
                                        Text {
                                            text: modelData.title
                                            color: ink
                                            font.family: themeTokens.text
                                            font.pixelSize: Math.round(12 * root.host.textScale)
                                            font.bold: true
                                        }
                                        Text {
                                            text: modelData.detail
                                            color: inkSoft
                                            font.family: themeTokens.text
                                            font.pixelSize: Math.round(10 * root.host.textScale)
                                            wrapMode: Text.WordWrap
                                            elide: Text.ElideRight
                                            Layout.fillWidth: true
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
                onCountChanged: Qt.callLater(positionViewAtEnd)
            }
            RowLayout {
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
}
