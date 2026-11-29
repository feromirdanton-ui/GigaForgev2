import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

GlassCard {
    id: root
    property var host
    property real workspaceWidth: 0
    property alias inputField: composer
    readonly property bool compactDock: root.host.height < 1080 || root.workspaceWidth < 1160
    readonly property color ink: root.host.ink
    readonly property color inkSoft: root.host.inkSoft
    readonly property color ocean: root.host.ocean
    readonly property color mint: root.host.mint
    signal projectFolderRequested()
    signal attachmentFileRequested()
    signal goalHistoryRequested()
    signal promptEdited()

    ThemeTokens {
        id: themeTokens
        themeName: bridge.appearanceTheme
        light: bridge.isLightTheme
        compact: bridge.density === "compact"
        motion: bridge.motionEnabled
    }
    visible: root.host.activePage !== "settings" && root.host.activePage !== "files"
    Layout.fillWidth: true
    Layout.preferredHeight: (root.compactDock
        ? (bridge.mode === "chat" ? 132 : bridge.mode === "goal" ? 180 : 150)
        : (bridge.mode === "chat" ? 172 : bridge.mode === "goal" ? 228 : 194)
            + (bridge.mode !== "chat" ? 30 : 0))
        + (bridge.attachments.length ? (root.compactDock ? 22 : 32) : 0)
        + (root.host.adaptiveWorkspaceIntent !== "general"
            ? (root.compactDock ? 20 : 30) : 0)
    Layout.leftMargin: 16 * root.host.densityScale
    Layout.rightMargin: 16 * root.host.densityScale
    Layout.bottomMargin: 14 * root.host.densityScale
    inset: root.compactDock ? 8 : 14
    glass: true
    ColumnLayout {
        anchors.fill: parent
        spacing: (root.compactDock ? 3 : 7) * root.host.densityScale
        RowLayout {
            Layout.fillWidth: true
            Layout.preferredHeight: root.compactDock ? 16 * root.host.densityScale : implicitHeight
            visible: bridge.mode === "agent" && root.host.activePage !== "forge"
            Text {
        font.family: themeTokens.text
        text: root.host.tr("ЗАДАЧА", "TASK")
                color: inkSoft
                font.pixelSize: Math.round(9.5 * root.host.textScale)
                font.bold: true
                font.letterSpacing: 1.1 }
            Item { Layout.fillWidth: true }
            Text {
        font.family: themeTokens.text
            text: bridge.mode === "goal" && !bridge.goalRuntimeReady
                ? (bridge.goalRuntimeRunning
                    ? root.host.tr("Подготавливаю среду Goal…", "Preparing Goal environment…")
                    : root.host.tr("Для режима Goal проверьте среду в настройках", "Check the Goal environment in Settings"))
                : root.host.tr("Enter · отправить   Shift+Enter · новая строка",
                            "Enter · send   Shift+Enter · new line")
                color: inkSoft
                font.pixelSize: Math.round(9.5 * root.host.textScale)
                elide: Text.ElideRight
            }
        }
        RowLayout {
            objectName: "goalModeBadge"
            visible: bridge.mode === "goal"
            Layout.fillWidth: true
            Layout.preferredHeight: (root.compactDock ? 18 : 24) * root.host.densityScale
            spacing: 7 * root.host.densityScale
            Rectangle {
                Layout.preferredWidth: (root.compactDock ? 50 : 54) * root.host.densityScale
                Layout.preferredHeight: (root.compactDock ? 17 : 21) * root.host.densityScale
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
                objectName: "leaveGoalModeButton"
                Layout.preferredWidth: 24 * root.host.densityScale
                Layout.preferredHeight: (root.compactDock ? 18 : 22) * root.host.densityScale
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
        RowLayout {
            objectName: "agentProfileSelector"
            visible: bridge.mode !== "chat"
            Layout.fillWidth: true
            Layout.preferredHeight: visible ? (root.compactDock ? 20 : 25) * root.host.densityScale : 0
            spacing: 7 * root.host.densityScale
            Text {
                text: root.host.tr("ПРОФИЛЬ", "PROFILE")
                color: themeTokens.ink4
                font.family: themeTokens.mono
                font.pixelSize: Math.round(7.5 * root.host.textScale)
                font.letterSpacing: 0.7
            }
            ComboBox {
                id: agentProfileCombo
                objectName: "agentProfileCombo"
                Layout.fillWidth: true
                Layout.preferredHeight: (root.compactDock ? 20 : 25) * root.host.densityScale
                model: root.host.agentProfileChoices
                textRole: "name"
                valueRole: "id"
                currentIndex: {
                    for (let i = 0; i < root.host.agentProfileChoices.length; i++) {
                        if (root.host.agentProfileChoices[i].id === bridge.activeAgentProfileId)
                            return i
                    }
                    return 0
                }
                enabled: !bridge.running
                onActivated: function(index) {
                    bridge.setActiveAgentProfile(String(root.host.agentProfileChoices[index].id))
                }
                background: Rectangle {
                    radius: themeTokens.radiusPill
                    color: themeTokens.surface2
                    border.color: parent.activeFocus ? themeTokens.lineStrong : themeTokens.lineSoft
                }
                contentItem: Text {
                    leftPadding: 10
                    rightPadding: 26
                    text: agentProfileCombo.displayText
                    color: themeTokens.primaryDeep
                    font.family: themeTokens.text
                    font.pixelSize: Math.round(9 * root.host.textScale)
                    elide: Text.ElideRight
                    verticalAlignment: Text.AlignVCenter
                }
                indicator: Text {
                    x: agentProfileCombo.width - width - 9
                    y: (agentProfileCombo.height - height) / 2
                    text: "⌄"
                    color: themeTokens.ink3
                    font.pixelSize: Math.round(12 * root.host.textScale)
                }
                delegate: ItemDelegate {
                    required property var modelData
                    required property int index
                    width: agentProfileCombo.width
                    height: 32
                    highlighted: agentProfileCombo.highlightedIndex === index
                    contentItem: Text {
                        text: modelData.name
                        color: agentProfileCombo.highlightedIndex === index
                            ? themeTokens.primaryDeep : themeTokens.ink2
                        font.family: themeTokens.text
                        font.pixelSize: Math.round(9.5 * root.host.textScale)
                        elide: Text.ElideRight
                        verticalAlignment: Text.AlignVCenter
                    }
                    background: Rectangle {
                        radius: themeTokens.radiusControl
                        color: parent.highlighted ? themeTokens.primaryTint : "transparent"
                    }
                }
                popup: Popup {
                    y: agentProfileCombo.height + 4
                    width: agentProfileCombo.width
                    implicitHeight: Math.min(contentItem.implicitHeight, 210)
                    padding: 4
                    contentItem: ListView {
                        clip: true
                        implicitHeight: contentHeight
                        model: agentProfileCombo.popup.visible
                            ? agentProfileCombo.delegateModel : null
                        currentIndex: agentProfileCombo.highlightedIndex
                    }
                    background: Rectangle {
                        radius: themeTokens.radiusControl
                        color: themeTokens.plate
                        border.color: themeTokens.lineStrong
                    }
                }
            }
            Button {
                objectName: "manageAgentProfilesButton"
                Layout.preferredWidth: 76 * root.host.densityScale
                Layout.preferredHeight: (root.compactDock ? 20 : 25) * root.host.densityScale
                text: root.host.tr("Профили", "Profiles")
                enabled: !bridge.running
                onClicked: agentProfileDialog.open()
                background: Rectangle {
                    radius: themeTokens.radiusPill
                    color: parent.hovered ? themeTokens.mintTint : themeTokens.surface
                    border.color: themeTokens.line
                }
                contentItem: Text {
                    text: parent.text
                    color: themeTokens.primaryDeep
                    font.family: themeTokens.text
                    font.pixelSize: Math.round(8.5 * root.host.textScale)
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                }
            }
        }
        RowLayout {
            objectName: "adaptiveWorkspaceNotice"
            visible: root.host.adaptiveWorkspaceIntent !== "general"
            Layout.fillWidth: true
            Layout.preferredHeight: visible ? (root.compactDock ? 20 : 25) * root.host.densityScale : 0
            spacing: 7 * root.host.densityScale
            Rectangle {
                Layout.preferredWidth: 7 * root.host.densityScale
                Layout.preferredHeight: 7 * root.host.densityScale
                radius: themeTokens.radiusPill
                color: root.host.adaptiveWorkspaceIntent === "automation"
                    ? themeTokens.aqua
                    : root.host.adaptiveWorkspaceIntent === "codebase"
                        ? themeTokens.verified : themeTokens.primary
            }
            Text {
                text: root.host.workspaceIntentLabel(root.host.adaptiveWorkspaceIntent)
                    + " · " + (root.host.appliedWorkspaceIntent === root.host.adaptiveWorkspaceIntent
                        ? root.host.tr("среда адаптирована", "workspace adapted")
                        : root.host.tr("предложение", "suggestion"))
                color: themeTokens.primaryDeep
                font.family: themeTokens.text
                font.pixelSize: Math.round(9 * root.host.textScale)
                font.bold: true
                elide: Text.ElideRight
            }
            Text {
                text: root.host.workspaceIntentReason(root.host.adaptiveWorkspaceIntent)
                color: themeTokens.ink3
                font.family: themeTokens.text
                font.pixelSize: Math.round(8.5 * root.host.textScale)
                elide: Text.ElideRight
                Layout.fillWidth: true
            }
            Button {
                objectName: "adaptiveWorkspaceAgentAction"
                visible: bridge.mode === "chat"
                    && (root.host.adaptiveWorkspaceIntent === "codebase"
                        || root.host.adaptiveWorkspaceIntent === "automation")
                Layout.preferredWidth: 62 * root.host.densityScale
                Layout.preferredHeight: (root.compactDock ? 18 : 23) * root.host.densityScale
                text: "Agent →"
                Accessible.name: root.host.tr(
                    "Переключиться в Agent для работы с проектом",
                    "Switch to Agent for project work"
                )
                enabled: !bridge.running
                onClicked: bridge.setMode("agent")
                background: Rectangle {
                    radius: themeTokens.radiusPill
                    color: parent.hovered ? themeTokens.aquaTint : themeTokens.surface2
                    border.color: themeTokens.line
                }
                contentItem: Text {
                    text: parent.text
                    color: themeTokens.aquaInk
                    font.family: themeTokens.text
                    font.pixelSize: Math.round(8.5 * root.host.textScale)
                    font.bold: true
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                }
            }
            Button {
                objectName: "adaptiveWorkspaceAction"
                Layout.preferredWidth: 76 * root.host.densityScale
                Layout.preferredHeight: (root.compactDock ? 18 : 23) * root.host.densityScale
                text: root.host.appliedWorkspaceIntent === root.host.adaptiveWorkspaceIntent
                    ? root.host.tr("Вернуть", "Undo") : root.host.tr("Применить", "Apply")
                onClicked: {
                    if (root.host.appliedWorkspaceIntent === root.host.adaptiveWorkspaceIntent)
                        root.host.restoreAdaptiveWorkspace()
                    else
                        root.host.applyAdaptiveWorkspace(root.host.adaptiveWorkspaceIntent)
                }
                background: Rectangle {
                    radius: themeTokens.radiusPill
                    color: parent.hovered ? themeTokens.mintTint : themeTokens.surface2
                    border.color: themeTokens.line
                }
                contentItem: Text {
                    text: parent.text
                    color: themeTokens.primaryDeep
                    font.family: themeTokens.text
                    font.pixelSize: Math.round(8.5 * root.host.textScale)
                    font.bold: true
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                }
            }
        }
        RowLayout {
            objectName: "composerProjectContext"
            visible: root.host.appliedWorkspaceIntent !== "writing"
            Layout.fillWidth: true
            Layout.preferredHeight: visible ? (root.compactDock ? 20 : 26) * root.host.densityScale : 0
            spacing: 7 * root.host.densityScale
            Rectangle {
                Layout.preferredWidth: 22 * root.host.densityScale
                Layout.preferredHeight: (root.compactDock ? 18 : 22) * root.host.densityScale
                radius: themeTokens.radiusPill
                color: themeTokens.aquaTint
                Text {
                    anchors.centerIn: parent
                    text: "▣"
                    color: themeTokens.aquaInk
                    font.pixelSize: Math.round(10 * root.host.textScale)
                }
            }
            Text {
                text: root.host.tr("КОНТЕКСТ", "CONTEXT")
                color: themeTokens.ink4
                font.family: themeTokens.mono
                font.pixelSize: Math.round(7.5 * root.host.textScale)
                font.letterSpacing: 0.7
            }
            Button {
                objectName: "composerProjectContextButton"
                text: bridge.projectName
                Accessible.name: root.host.tr(
                    "Контекст проекта. Нажмите, чтобы сменить проект.",
                    "Project context. Activate to switch projects."
                )
                ToolTip.visible: hovered
                ToolTip.text: bridge.projectPath
                onClicked: root.projectFolderRequested()
                Layout.maximumWidth: 220 * root.host.densityScale
                implicitHeight: (root.compactDock ? 19 : 24) * root.host.densityScale
                background: Rectangle {
                    radius: themeTokens.radiusPill
                    color: parent.hovered ? themeTokens.mintTint : themeTokens.surface2
                    border.color: parent.hovered ? themeTokens.lineStrong : themeTokens.lineSoft
                }
                contentItem: Text {
                    text: parent.text
                    color: themeTokens.primaryDeep
                    font.family: themeTokens.text
                    font.pixelSize: Math.round(9 * root.host.textScale)
                    font.bold: true
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                    leftPadding: 10
                    rightPadding: 10
                    elide: Text.ElideRight
                }
            }
            Text {
                text: bridge.files.length + root.host.tr(" файлов в проекте", " project files")
                color: themeTokens.ink3
                font.family: themeTokens.text
                font.pixelSize: Math.round(8.5 * root.host.textScale)
                elide: Text.ElideRight
                Layout.fillWidth: true
            }
        }
        AttachmentChips {
            objectName: "composerAttachmentChips"
            visible: bridge.attachments.length > 0
            Layout.fillWidth: true
            Layout.preferredHeight: visible ? (root.compactDock ? 20 : 26) * root.host.densityScale : 0
            attachments: bridge.attachments
            language: root.host.lang
            densityScale: root.host.densityScale
            textScale: root.host.textScale
            onRemoveRequested: function(path) { bridge.removeAttachment(path) }
        }
        TextArea {
            id: composer
            objectName: "taskComposer"
            Accessible.name: root.host.tr("Описание задачи", "Task description")
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.minimumHeight: (root.compactDock ? 40 : 58) * root.host.densityScale
            onTextChanged: {
                const cleaned = bridge.consumeGoalCommand(text)
                if (cleaned !== text) {
                    text = cleaned
                    cursorPosition = text.length
                    return
                }
                root.promptEdited()
            }
            placeholderText: root.host.lang === "en"
                ? (bridge.mode === "chat"
                    ? "Message… · type /goal to define an outcome"
                    : bridge.mode === "agent"
                        ? "Describe a task for one development cycle…"
                        : "State a goal — Goal verifies the result and keeps improving…")
                : (bridge.mode === "chat"
                    ? "Сообщение… · введите /goal для постановки цели"
                    : bridge.mode === "agent"
                        ? "Опишите задачу для одного цикла разработки…"
                        : "Сформулируйте цель — Goal проверит результат и продолжит улучшения…")
            placeholderTextColor: themeTokens.ink3
            wrapMode: TextEdit.Wrap
            selectByMouse: true
            color: themeTokens.ink
            font.pixelSize: Math.round((root.compactDock ? 13 : 14) * root.host.textScale)
            background: Rectangle {
                radius: themeTokens.radiusControl
                color: parent.activeFocus ? themeTokens.surface2 : "transparent"
                border.color: "transparent"
                border.width: 0
            }
            Keys.onPressed: function(event) {
                if (event.key === Qt.Key_Return && !(event.modifiers & Qt.ShiftModifier)) {
                    root.host.sendPrompt()
                    event.accepted = true
                }
            }
        }
        Rectangle {
            Layout.fillWidth: true
            height: 1
            color: themeTokens.lineSoft
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: 6 * root.host.densityScale
            ModeSelector {
                id: modeSelector
                objectName: "taskModeSelector"
                objectNamePrefix: "modeButton_"
                Layout.preferredWidth: (root.workspaceWidth < 620 ? 142 : 156)
                    * root.host.densityScale
                Layout.preferredHeight: (root.compactDock ? 28 : 34) * root.host.densityScale
                mode: bridge.mode
                language: root.host.lang
                textScale: root.host.textScale * root.host.densityScale
                densityScale: root.host.densityScale
                enabled: !bridge.running
                onModeSelected: function(value) { bridge.setMode(value) }
            }
            Button {
                objectName: "attachFileButton"
                visible: root.host.appliedWorkspaceIntent !== "writing"
                    || bridge.attachments.length > 0
                Layout.preferredWidth: 44 * root.host.densityScale
                Layout.preferredHeight: (root.compactDock ? 32 : 40) * root.host.densityScale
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
                    objectName: "attachFileIcon"
                    anchors.centerIn: parent
                    width: (root.compactDock ? 24 : 28) * root.host.densityScale
                    height: (root.compactDock ? 24 : 28) * root.host.densityScale
                    kind: "attach"
                    accent: themeTokens.ink3
                    ring: "transparent"
                }
            }
            Button {
                objectName: "subagentsButton"
                Layout.preferredWidth: 44 * root.host.densityScale
                Layout.preferredHeight: (root.compactDock ? 32 : 40) * root.host.densityScale
                visible: bridge.mode !== "chat"
                    && root.host.appliedWorkspaceIntent !== "writing"
                enabled: !bridge.running
                checkable: true
                checked: bridge.useSubagents
                Accessible.name: root.host.tr(
                    "Использовать субагентов для этой задачи",
                    "Use subagents for this task")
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
                    objectName: "subagentsIcon"
                    anchors.centerIn: parent
                    width: (root.compactDock ? 24 : 28) * root.host.densityScale
                    height: (root.compactDock ? 24 : 28) * root.host.densityScale
                    kind: "subagents"
                    accent: parent.checked ? themeTokens.primaryDeep : themeTokens.ink3
                    selected: parent.checked
                    ring: "transparent"
                }
            }
            Button {
                objectName: "goalHistoryButton"
                visible: bridge.mode === "goal"
                enabled: !bridge.running
                text:root.host.tr("История", "History")
                Accessible.name: root.host.tr(
                    "Открыть сохранённые цели проекта",
                    "Open saved goals for this project"
                )
                onClicked: {
                    root.goalHistoryRequested()
                }
                background: Rectangle {
                    radius: themeTokens.radius
                    color: themeTokens.plate
                    border.color: themeTokens.rule
                }
                contentItem: Text {
                    font.family: themeTokens.text
                    text: parent.text
                    color: inkSoft
                    font.pixelSize: Math.round(10.5 * root.host.textScale)
                    font.bold: true
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                    leftPadding: 10
                    rightPadding: 10
                }
            }
            Item { Layout.fillWidth: true }
            Text {
        font.family: themeTokens.text
        text: root.host.displayStatusText
                color: inkSoft
                font.pixelSize: Math.round(9.5 * root.host.textScale)
                elide: Text.ElideRight
                Layout.maximumWidth: 180 }
            Button {
                objectName: "composerSendButton"
                text: bridge.mode === "goal" && !bridge.goalRuntimeReady
                    ? (bridge.goalRuntimeRunning
                        ? root.host.tr("Подготовка…", "Preparing…")
                        : root.host.tr("Подготовить Goal", "Prepare Goal"))
                    : bridge.running ? root.host.tr("В работе…", "Running…")
                    : bridge.mode === "chat"
                        ? root.host.tr("Отправить", "Send")
                        : root.host.tr("Запустить", "Run")
                Accessible.name: bridge.running
                    ? root.host.tr("Задача выполняется", "Task is running")
                    : bridge.mode === "goal" && !bridge.goalRuntimeReady
                        ? (bridge.goalRuntimeRunning
                            ? root.host.tr("Среда Goal подготавливается", "Goal environment is preparing")
                            : root.host.tr("Подготовить среду Goal", "Prepare the Goal environment"))
                        : root.host.tr("Отправить задачу", "Send task")
                enabled: !bridge.running && !bridge.goalRuntimeRunning
                    && (composer.text.trim().length > 0 || bridge.attachments.length > 0)
                onClicked: root.host.sendPrompt()
                Layout.preferredHeight: (root.compactDock ? 32 : 38) * root.host.densityScale
                Layout.preferredWidth: 120 * root.host.densityScale
                background: Rectangle { radius: themeTokens.radiusControl
                    color: parent.enabled ? themeTokens.primary : themeTokens.lineStrong
                    border.color: parent.activeFocus ? themeTokens.ink : "transparent"
                    border.width: parent.activeFocus ? 2 : 0 }
                contentItem: Text {
        font.family: themeTokens.text
        text: !bridge.running && bridge.mode === "chat"
            ? parent.text + "  ↑"
            : parent.text
                    color: "white"
                    font.pixelSize: Math.round(11 * root.host.textScale)
                    font.bold: true
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                    leftPadding: 14
                    rightPadding: 14
                    topPadding: 6
                    bottomPadding: 6 }
            }
        }
    }
}
