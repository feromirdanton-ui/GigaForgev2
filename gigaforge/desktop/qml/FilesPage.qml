import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: root
    property var host
    property alias editorField: editor
    property alias searchField: fileSearch
    readonly property color ink: root.host.ink
    readonly property color inkSoft: root.host.inkSoft
    readonly property color ocean: root.host.ocean
    readonly property color mint: root.host.mint
    signal newFileRequested()
    signal diffRequested(string diff)

    ThemeTokens {
        id: themeTokens
        themeName: bridge.appearanceTheme
        light: bridge.isLightTheme
        compact: bridge.density === "compact"
        motion: bridge.motionEnabled
    }
    GlassCard {
        anchors.fill: parent
        inset: 10
        SplitView {
            id: projectSplit
            anchors.fill: parent
            orientation: Qt.Horizontal
            handle: Rectangle {
                implicitWidth: 7
                color: "transparent"
                radius: 4
                Rectangle {
                    anchors.centerIn: parent
                    width: 2
                    height: 34
                    radius: 1
                    color: projectSplit.resizing ? themeTokens.ember : themeTokens.verified
                }
            }
            onResizingChanged: {
                if (!resizing)
                    bridge.saveWorkspaceLayout(fileBrowser.width,
                                               workspaceSplit.orientation === Qt.Horizontal ? terminalPane.width : terminalPane.height)
            }
            GlassCard {
                id: fileBrowser
                SplitView.minimumWidth: 160
                SplitView.preferredWidth: bridge.filePaneWidth
                SplitView.fillHeight: true
                inset: 9
                ColumnLayout {
                    anchors.fill: parent
                    spacing: 6 * root.host.densityScale
                    RowLayout {
                        Layout.fillWidth: true
                        Text { text: root.host.tr("ПРОЕКТ", "PROJECT"); color: inkSoft; font.pixelSize: Math.round(9.5 * root.host.textScale); font.bold: true; font.letterSpacing: 1 }
                        Item { Layout.fillWidth: true }
                        Button {
                            objectName: "createProjectFileButton"
                            text: "+"
                            Accessible.name: root.host.tr("Создать файл проекта", "Create project file")
                            ToolTip.visible: hovered
                            ToolTip.text: root.host.tr("Создать файл проекта", "Create project file")
                            onClicked: root.newFileRequested()
                            background: Rectangle { radius: themeTokens.radius; color: themeTokens.rule }
                            contentItem: Text { text: parent.text; color: ocean; font.pixelSize: Math.round(14 * root.host.textScale); font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                        }
                        Button {
                            objectName: "refreshProjectFilesButton"
                            text: "↻"
                            Accessible.name: root.host.tr("Обновить список файлов", "Refresh file list")
                            ToolTip.visible: hovered
                            ToolTip.text: root.host.tr("Обновить список файлов", "Refresh file list")
                            onClicked: bridge.refreshFiles()
                            background: Rectangle { radius: themeTokens.radius; color: themeTokens.rule }
                            contentItem: Text { text: parent.text; color: ocean; font.pixelSize: Math.round(12.5 * root.host.textScale); horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                        }
                    }
                    Text { text: bridge.projectName; color: ink; font.pixelSize: Math.round(11.5 * root.host.textScale); font.bold: true; elide: Text.ElideMiddle; Layout.fillWidth: true }
                    TextField {
                        id: fileSearch
                        objectName: "fileSearch"
                        Layout.fillWidth: true
                        placeholderText:root.host.tr("Найти файл в проекте…", "Find a file in the project…")
                        selectByMouse: true
                        color: ink
                        font.pixelSize: Math.round(11 * root.host.textScale)
                        leftPadding: 9
                        background: Rectangle {
                            radius: themeTokens.radius
                            color: themeTokens.plate
                            border.color: parent.activeFocus ? ocean : themeTokens.rule
                            border.width: parent.activeFocus ? 2 : 1
                        }
                    }
                    ListView {
                        id: fileList
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        clip: true
                        spacing: 3 * root.host.densityScale
                        model: bridge.files.filter(function(row) {
                            return row.path.toLowerCase().includes(fileSearch.text.trim().toLowerCase())
                        })
                        ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                        delegate: Button {
                            required property var modelData
                            width: fileList.width
                            height: 26
                            onClicked: bridge.requestOpenFile(modelData.path, editor.text)
                            background: Rectangle { radius: themeTokens.radius; color: bridge.openPath === modelData.path ? themeTokens.emberTint : "transparent" }
                            contentItem: RowLayout {
                                spacing: 5 * root.host.densityScale
                                Text {
                                    text: String(modelData.suffix || "").replace(".", "").slice(0, 4) || "·"
                                    font.family: themeTokens.mono
                                    color: themeTokens.mist
                                    font.pixelSize: Math.round(10 * root.host.textScale)
                                    Layout.preferredWidth: 24
                                }
                                Text { text: modelData.path; color: inkSoft; font.pixelSize: Math.round(10.5 * root.host.textScale); elide: Text.ElideMiddle; Layout.fillWidth: true }
                            }
                        }
                    }
                }
            }
            SplitView {
                id: workspaceSplit
                SplitView.minimumWidth: 430
                SplitView.fillWidth: true
                SplitView.fillHeight: true
                orientation: bridge.terminalSideBySide ? Qt.Horizontal : Qt.Vertical
                handle: Rectangle {
                    implicitHeight: 7
                    implicitWidth: 7
                    color: "transparent"
                    radius: 4
                    Rectangle {
                        anchors.centerIn: parent
                        width: bridge.terminalSideBySide ? 2 : 34
                        height: bridge.terminalSideBySide ? 34 : 2
                        radius: 1
                        color: workspaceSplit.resizing ? themeTokens.ember : themeTokens.verified
                    }
                }
                onResizingChanged: {
                    if (!resizing)
                        bridge.saveWorkspaceLayout(fileBrowser.width,
                                                   orientation === Qt.Horizontal ? terminalPane.width : terminalPane.height)
                }
                spacing: 8 * root.host.densityScale
                GlassCard {
                    id: editorPane
                    surface: themeTokens.consoleBg
                    SplitView.minimumWidth: 360
                    SplitView.preferredWidth: Math.max(360, workspaceSplit.width - bridge.terminalSize)
                    SplitView.fillWidth: !bridge.terminalSideBySide
                    SplitView.minimumHeight: 250
                    SplitView.preferredHeight: Math.max(250, workspaceSplit.height - bridge.terminalSize)
                    SplitView.fillHeight: !bridge.terminalSideBySide
                    inset: 9
                    ColumnLayout {
                        anchors.fill: parent
                        spacing: 5 * root.host.densityScale
                        ListView {
                            id: editorTabs
                            Layout.fillWidth: true
                            Layout.preferredHeight: 30
                            orientation: ListView.Horizontal
                            spacing: 4 * root.host.densityScale
                            clip: true
                            model: bridge.openTabs
                            delegate: Rectangle {
                                required property var modelData
                                width: Math.min(260, Math.max(132, tabText.implicitWidth + 47))
                                height: 28
                                radius: themeTokens.radius
                                color: modelData === bridge.openPath ? themeTokens.console3 : themeTokens.console2
                                border.color: modelData === bridge.openPath ? themeTokens.primaryTint : "#00000000"
                                RowLayout {
                                    anchors.fill: parent
                                    anchors.leftMargin: 3
                                    anchors.rightMargin: 3
                                    spacing: 1 * root.host.densityScale
                                    Button {
                                        Layout.fillWidth: true
                                        text: modelData
                                        onClicked: bridge.requestOpenFile(modelData, editor.text)
                                        background: Item {}
                                        contentItem: Text {
                                            id: tabText
                                            text: String(modelData).split("/").pop()
                                            color: themeTokens.consoleInk
                                            font.pixelSize: Math.round(11 * root.host.textScale)
                                            elide: Text.ElideMiddle
                                            verticalAlignment: Text.AlignVCenter
                                        }
                                    }
                                    Button {
                                        objectName: "closeFileTabButton_" + String(modelData).replace(/[^A-Za-z0-9_-]/g, "_")
                                        text: "×"
                                        ToolTip.visible: hovered
                                        ToolTip.text: root.host.tr("Закрыть вкладку", "Close tab")
                                        onClicked: bridge.closeFileTab(modelData, editor.text)
                                        background: Item {}
                                        contentItem: Text {
                                            text: parent.text
                                            color: themeTokens.consoleDim
                                            font.pixelSize: Math.round(13 * root.host.textScale)
                                            horizontalAlignment: Text.AlignHCenter
                                            verticalAlignment: Text.AlignVCenter
                                        }
                                    }
                                }
                            }
                        }
                        RowLayout {
                            Layout.fillWidth: true
                            Rectangle { width: 7; height: 7; radius: 4; color: bridge.openPath ? mint : themeTokens.ember }
                            Text { text: bridge.openPath || root.host.tr("Выберите файл проекта", "Select a project file"); color: themeTokens.consoleInk; font.pixelSize: Math.round(11 * root.host.textScale); font.bold: true; elide: Text.ElideMiddle; Layout.fillWidth: true }
                            Text { text: editor.text !== bridge.savedEditorContents ? root.host.tr("● изменён", "● modified") : ""; color: themeTokens.amberInk; font.pixelSize: Math.round(9.5 * root.host.textScale) }
                            Button {
                                objectName: "fileDiffButton"
                                text: "Diff"
                                enabled: !!bridge.openPath
                                Accessible.name: root.host.tr("Показать изменения текущего файла", "Show changes in the current file")
                                onClicked: {
                                    root.diffRequested(root.host.formatDiff(bridge.editorDiff(editor.text)))
                                }
                                background: Rectangle { radius: themeTokens.radiusControl; color: themeTokens.console2; border.color: themeTokens.line }
                                contentItem: Text { text: parent.text; color: parent.enabled ? themeTokens.aqua : themeTokens.consoleDim; font.pixelSize: Math.round(10.5 * root.host.textScale); font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; leftPadding: 10; rightPadding: 10 }
                            }
                            Button {
                                objectName: "saveProjectFileButton"
                                text:root.host.tr("Сохранить", "Save")
                                Accessible.name: root.host.tr("Сохранить текущий файл · Ctrl+S", "Save current file · Ctrl+S")
                                enabled: !!bridge.openPath && editor.text !== bridge.savedEditorContents
                                onClicked: bridge.saveFile(editor.text)
                                background: Rectangle {
                                    radius: themeTokens.radiusControl
                                    color: parent.enabled ? themeTokens.console3 : themeTokens.console2
                                    border.color: parent.activeFocus ? themeTokens.aqua : themeTokens.line
                                    border.width: 1
                                }
                                contentItem: Text { text: parent.text; color: parent.enabled ? themeTokens.aqua : themeTokens.consoleDim; font.pixelSize: Math.round(10.5 * root.host.textScale); font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; leftPadding: 10; rightPadding: 10 }
                            }
                        }
                        ScrollView {
                            id: editorScrollView
                            objectName: "projectEditorScrollView"
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            clip: true
                            contentWidth: editor.width
                            contentHeight: editor.height
                            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                            ScrollBar.horizontal: ScrollBar { policy: ScrollBar.AsNeeded }
                            TextArea {
                                    id: editor
                                    objectName: "projectEditor"
                                    Accessible.name: root.host.tr(
                                        "Редактор файла " + (bridge.openPath || "не выбран"),
                                        "File editor " + (bridge.openPath || "not selected")
                                    )
                                    width: Math.max(editorScrollView.availableWidth, editor.contentWidth)
                                    height: Math.max(editorScrollView.availableHeight, editor.contentHeight)
                                    text: bridge.editorContents
                                    enabled: !!bridge.openPath
                                    selectByMouse: true
                                    wrapMode: TextEdit.NoWrap
                                    color: themeTokens.consoleInk
                                    font.family: themeTokens.mono
                                    font.pixelSize: Math.round(11.5 * root.host.textScale)
                                    placeholderTextColor: themeTokens.consoleDim
                                    background: Rectangle {
                                        radius: themeTokens.radiusControl
                                        color: themeTokens.console2
                                        border.color: parent.activeFocus ? themeTokens.aqua : themeTokens.line
                                        border.width: 1
                                    }
                                    placeholderText: root.host.tr(
                                        "Откройте текстовый файл слева или создайте новый.",
                                        "Open a text file on the left or create a new one."
                                    )
                                    Component.onCompleted: text = bridge.editorContents
                                    Keys.onPressed: function(event) {
                                        if (event.key === Qt.Key_S && (event.modifiers & Qt.ControlModifier)) {
                                            if (bridge.openPath && editor.text !== bridge.savedEditorContents)
                                                bridge.saveFile(editor.text)
                                            event.accepted = true
                                        }
                                    }
                            }
                        }
                    }
                }
                GlassCard {
                    id: terminalPane
                    surface: themeTokens.consoleBg
                    SplitView.minimumWidth: 280
                    SplitView.preferredWidth: bridge.terminalSize
                    SplitView.fillHeight: bridge.terminalSideBySide
                    SplitView.minimumHeight: 150
                    SplitView.preferredHeight: bridge.terminalSize
                    SplitView.fillWidth: bridge.terminalSideBySide
                    inset: 8
                    ColumnLayout {
                        anchors.fill: parent
                        spacing: 5 * root.host.densityScale
                        RowLayout {
                            Layout.fillWidth: true
                            Text {
                                text: root.host.tr("ТЕРМИНАЛ · ", "TERMINAL · ")
                                    + (bridge.terminalShell || bridge.projectName)
                                color: themeTokens.consoleInk
                                font.pixelSize: Math.round(10.5 * root.host.textScale)
                                font.bold: true
                                font.letterSpacing: 0.7
                            }
                            Item { Layout.fillWidth: true }
                            Button {
                            objectName: "terminalLayoutButton"
                            text: bridge.terminalSideBySide ? root.host.tr("Снизу", "Below") : root.host.tr("Справа", "Beside")
                                ToolTip.visible: hovered
                            ToolTip.text: bridge.terminalSideBySide
                                ? root.host.tr("Переместить консоль вниз", "Move terminal below")
                                : root.host.tr("Переместить консоль вправо", "Move terminal beside editor")
                                onClicked: bridge.setTerminalSideBySide(!bridge.terminalSideBySide)
                                background: Rectangle { radius: themeTokens.radiusControl; color: themeTokens.console3; border.color: themeTokens.line }
                                contentItem: Text { text: parent.text; color: themeTokens.aquaInk; font.pixelSize: Math.round(10.5 * root.host.textScale); horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; leftPadding: 8; rightPadding: 8 }
                            }
                            Button {
                                visible: bridge.terminalRunning
                                text: bridge.terminalBusy
                                    ? root.host.tr("Остановить", "Stop")
                                    : root.host.tr("Закрыть оболочку", "Close shell")
                                Accessible.name: text
                                onClicked: bridge.stopCommand()
                                background: Rectangle { radius: themeTokens.radius; color: themeTokens.plate }
                                contentItem: Text { text: parent.text; color: themeTokens.fail; font.pixelSize: Math.round(9.5 * root.host.textScale); horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; leftPadding: 8; rightPadding: 8 }
                            }
                        }
                        TextArea {
                            id: terminalLog
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            text: bridge.terminalOutput
                            readOnly: true
                            selectByMouse: true
                            wrapMode: TextEdit.NoWrap
                            color: themeTokens.consoleInk
                            font.family: themeTokens.mono
                            font.pixelSize: Math.round(11 * root.host.textScale)
                            background: Rectangle { radius: themeTokens.radiusControl; color: themeTokens.console2 }
                            onTextChanged: cursorPosition = length
                        }
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 6 * root.host.densityScale
                            TextField {
                                id: terminalCommand
                                objectName: "terminalCommand"
                                Accessible.name: bridge.terminalBusy
                                    ? root.host.tr("Ввод для активной команды", "Input for the active command")
                                    : root.host.tr("Команда для выполнения в терминале", "Command to run in the terminal")
                                Layout.fillWidth: true
                                placeholderText: bridge.terminalBusy
                                    ? root.host.tr("Ввод в поток активной команды…", "Send input to the active command…")
                                    : root.host.tr("Команда в проекте · например pytest", "Command in the project · for example pytest")
                                color: themeTokens.consoleInk
                                font.family: themeTokens.mono
                                font.pixelSize: Math.round(11 * root.host.textScale)
                                placeholderTextColor: themeTokens.consoleDim
                                background: Rectangle {
                                    radius: themeTokens.radiusControl
                                    color: themeTokens.console2
                                    border.color: parent.activeFocus ? themeTokens.aqua : themeTokens.line
                                    border.width: 1
                                }
                                Keys.onReturnPressed: {
                                    bridge.runCommand(text)
                                    clear()
                                }
                            }
                            Button {
                                objectName: "terminalRunButton"
                                text: bridge.terminalBusy
                                    ? root.host.tr("Отправить", "Send")
                                    : bridge.terminalReady
                                        ? root.host.tr("Выполнить", "Run")
                                        : bridge.terminalRunning
                                            ? root.host.tr("Подключение…", "Connecting…")
                                            : root.host.tr("Выполнить", "Run")
                                Accessible.name: bridge.terminalBusy
                                    ? root.host.tr("Отправить ввод в активную команду", "Send input to the active command")
                                    : root.host.tr("Выполнить команду в терминале", "Run command in the terminal")
                                enabled: terminalCommand.text.trim().length > 0
                                    && (!bridge.terminalRunning || bridge.terminalReady || bridge.terminalBusy)
                                onClicked: {
                                    bridge.runCommand(terminalCommand.text)
                                    terminalCommand.clear()
                                }
                                background: Rectangle {
                                    radius: themeTokens.radius
                                    color: parent.enabled ? themeTokens.ember : themeTokens.rule
                                    border.color: parent.activeFocus ? themeTokens.ink : "transparent"
                                    border.width: parent.activeFocus ? 2 : 0
                                }
                                contentItem: Text { text: parent.text; color: "white"; font.pixelSize: Math.round(10.5 * root.host.textScale); font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; leftPadding: 10; rightPadding: 10 }
                            }
                        }
                    }
                }
            }
        }
    }
    Connections {
        target: bridge
        function onEditorChanged() {
            editor.text = bridge.editorContents
        }
    }
}
