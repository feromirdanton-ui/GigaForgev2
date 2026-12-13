import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: root
    property var host
    property alias editorField: editor
    property alias searchField: fileSearch
    property int editorLineCount: 1
    property string editorLineNumbers: "1"
    property string editorLongestLine: ""
    property bool editorFindOpen: false
    property string editorFindQuery: ""
    property int editorFindMatches: 0
    property int editorFindCurrent: 0
    readonly property real editorGutterWidth: Math.max(
        56, 22 + String(editorLineCount).length * Math.ceil(11.5 * root.host.textScale * 0.7)
    )
    readonly property color ink: root.host.ink
    readonly property color inkSoft: root.host.inkSoft
    readonly property color ocean: root.host.ocean
    readonly property color mint: root.host.mint
    signal newFileRequested()
    signal diffRequested(string diff)

    function scheduleLineNumberRefresh() {
        lineNumberRefresh.restart()
    }

    function refreshLineNumbers() {
        const source = String(editor.text || "")
        const lines = source.split("\n")
        let longestLine = ""
        for (let line = 0; line < lines.length; line++) {
            if (lines[line].length > longestLine.length)
                longestLine = lines[line]
        }
        editorLineCount = lines.length
        editorLineNumbers = Array.from({ length: lines.length }, (_, line) => String(line + 1)).join("\n")
        editorLongestLine = longestLine
    }

    function openEditorFind() {
        if (!bridge.openPath)
            return
        editorFindOpen = true
        Qt.callLater(function() {
            editorFindInput.forceActiveFocus()
            editorFindInput.selectAll()
        })
    }

    function updateEditorFind() {
        const query = String(editorFindQuery || "")
        const source = String(editor.text || "")
        if (!query.length) {
            editorFindMatches = 0
            editorFindCurrent = 0
            return
        }
        let count = 0
        let offset = 0
        while ((offset = source.indexOf(query, offset)) >= 0) {
            count++
            offset += query.length
        }
        editorFindMatches = count
        editorFindCurrent = count > 0 ? 1 : 0
        if (count > 0) {
            const first = source.indexOf(query)
            editor.select(first, first + query.length)
        }
    }

    function findEditorMatch(direction) {
        const query = String(editorFindQuery || "")
        const source = String(editor.text || "")
        if (!query.length || !source.length)
            return
        let found = -1
        if (direction >= 0) {
            const start = editor.selectionStart !== editor.selectionEnd
                ? editor.selectionEnd : editor.cursorPosition
            found = source.indexOf(query, start)
            if (found < 0)
                found = source.indexOf(query)
        } else {
            const start = editor.selectionStart !== editor.selectionEnd
                ? editor.selectionStart - query.length : editor.cursorPosition - query.length
            found = source.lastIndexOf(query, Math.max(0, start))
            if (found < 0)
                found = source.lastIndexOf(query)
        }
        if (found < 0)
            return
        let occurrence = 0
        let offset = 0
        while ((offset = source.indexOf(query, offset)) >= 0) {
            occurrence++
            if (offset === found)
                break
            offset += query.length
        }
        editorFindCurrent = occurrence
        editor.select(found, found + query.length)
    }

    function closeEditorFind() {
        editorFindOpen = false
        Qt.callLater(function() { editor.forceActiveFocus() })
    }

    ThemeTokens {
        id: themeTokens
        themeName: bridge.appearanceTheme
        light: bridge.isLightTheme
        compact: bridge.density === "compact"
        motion: bridge.motionEnabled
    }
    Timer {
        id: lineNumberRefresh
        interval: 140
        repeat: false
        onTriggered: root.refreshLineNumbers()
    }
    GlassCard {
        materialRole: "files"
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
                materialRole: "files"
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
                            id: fileEntry
                            required property var modelData
                            width: fileList.width
                            height: 26
                            Accessible.name: String(modelData.path || "")
                            ToolTip.visible: hovered
                            ToolTip.text: String(modelData.path || "")
                            onClicked: {
                                if (modelData.is_directory)
                                    fileSearch.text = String(modelData.path || "") + "/"
                                else
                                    bridge.requestOpenFile(modelData.path, editor.text)
                            }
                            background: Rectangle {
                                radius: themeTokens.radius
                                color: fileEntry.hovered ? themeTokens.surface2
                                    : bridge.openPath === modelData.path ? themeTokens.emberTint : "transparent"
                                Behavior on color { ColorAnimation { duration: bridge.motionEnabled ? 120 : 0 } }
                            }
                            contentItem: RowLayout {
                                spacing: 5 * root.host.densityScale
                                FileTypeIcon {
                                    path: String(modelData.path || "")
                                    kind: modelData.is_directory ? "folder" : ""
                                    size: Math.round(20 * root.host.densityScale)
                                }
                                Text {
                                    text: modelData.is_directory
                                        ? String(modelData.path || "").split("/").pop() + "/"
                                        : modelData.path
                                    color: modelData.is_directory ? ink : inkSoft
                                    font.pixelSize: Math.round(10.5 * root.host.textScale)
                                    font.bold: modelData.is_directory
                                    elide: Text.ElideMiddle
                                    Layout.fillWidth: true
                                }
                            }
                        }
                    }
                }
            }
            SplitView {
                id: workspaceSplit
                objectName: "workspaceSplit"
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
                            Button {
                                objectName: "synapseSelectionButton"
                                visible: !!bridge.openPath && editor.selectionEnd > editor.selectionStart
                                enabled: !bridge.running && editor.selectionEnd-editor.selectionStart <= 6000
                                text: "SYNAPSE"
                                Accessible.name: root.host.tr("Действия над выделением", "Selection actions")
                                ToolTip.visible: hovered
                                ToolTip.text: root.host.tr("Объяснить, проверить или предложить тесты · до 6000 символов", "Explain, review or suggest tests · up to 6000 characters")
                                onClicked: root.host.openSynapse(1,true)
                            }
                            Button {
                                objectName: "editorFindButton"
                                visible: !!bridge.openPath
                                text: root.host.tr("Найти", "Find")
                                Accessible.name: root.host.tr("Найти в открытом файле · Ctrl+F", "Find in the open file · Ctrl+F")
                                ToolTip.visible: hovered
                                ToolTip.text: Accessible.name
                                onClicked: root.openEditorFind()
                                background: Rectangle { radius: themeTokens.radiusControl; color: root.editorFindOpen ? themeTokens.emberTint : themeTokens.console2; border.color: root.editorFindOpen ? themeTokens.aqua : themeTokens.line }
                                contentItem: Text { text: parent.text; color: themeTokens.aqua; font.pixelSize: Math.round(9.5 * root.host.textScale); font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; leftPadding: 8; rightPadding: 8 }
                            }
                            TextField {
                                id: editorFindInput
                                objectName: "editorFindInput"
                                visible: root.editorFindOpen
                                Layout.preferredWidth: visible ? 170 * root.host.densityScale : 0
                                Layout.preferredHeight: 27 * root.host.densityScale
                                text: root.editorFindQuery
                                placeholderText: root.host.tr("Найти в файле", "Find in file")
                                color: themeTokens.consoleInk
                                placeholderTextColor: themeTokens.consoleDim
                                font.pixelSize: Math.round(10 * root.host.textScale)
                                selectByMouse: true
                                background: Rectangle { radius: themeTokens.radiusControl; color: themeTokens.console2; border.color: parent.activeFocus ? themeTokens.aqua : themeTokens.line }
                                onTextChanged: {
                                    if (root.editorFindQuery !== text) {
                                        root.editorFindQuery = text
                                        root.updateEditorFind()
                                    }
                                }
                                Keys.onPressed: function(event) {
                                    if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) {
                                        root.findEditorMatch(event.modifiers & Qt.ShiftModifier ? -1 : 1)
                                        event.accepted = true
                                    } else if (event.key === Qt.Key_Escape) {
                                        root.closeEditorFind()
                                        event.accepted = true
                                    }
                                }
                            }
                            Text {
                                visible: root.editorFindOpen
                                text: root.editorFindCurrent + " / " + root.editorFindMatches
                                color: themeTokens.consoleDim
                                font.family: themeTokens.mono
                                font.pixelSize: Math.round(9 * root.host.textScale)
                            }
                            Button {
                                visible: root.editorFindOpen
                                objectName: "editorFindPreviousButton"
                                text: "↑"
                                Accessible.name: root.host.tr("Предыдущее совпадение", "Previous match")
                                onClicked: root.findEditorMatch(-1)
                                background: Item {}
                                contentItem: Text { text: parent.text; color: themeTokens.consoleInk; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                            }
                            Button {
                                visible: root.editorFindOpen
                                objectName: "editorFindNextButton"
                                text: "↓"
                                Accessible.name: root.host.tr("Следующее совпадение", "Next match")
                                onClicked: root.findEditorMatch(1)
                                background: Item {}
                                contentItem: Text { text: parent.text; color: themeTokens.consoleInk; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                            }
                            Button {
                                visible: root.editorFindOpen
                                objectName: "editorFindCloseButton"
                                text: "×"
                                Accessible.name: root.host.tr("Закрыть поиск", "Close find")
                                onClicked: root.closeEditorFind()
                                background: Item {}
                                contentItem: Text { text: parent.text; color: themeTokens.consoleDim; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                            }
                            Text { text: editor.text !== bridge.savedEditorContents ? root.host.tr("● изменён", "● modified") : ""; color: themeTokens.amberInk; font.pixelSize: Math.round(9.5 * root.host.textScale) }
                            Button {
                                objectName: "fileDiffButton"
                                text: "Diff"
                                visible: !!bridge.openPath
                                enabled: visible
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
                                visible: !!bridge.openPath && editor.text !== bridge.savedEditorContents
                                Accessible.name: root.host.tr("Сохранить текущий файл · Ctrl+S", "Save current file · Ctrl+S")
                                enabled: visible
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
                            contentWidth: editorSurface.width
                            contentHeight: editorSurface.height
                            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                            ScrollBar.horizontal: ScrollBar { policy: ScrollBar.AsNeeded }
                            Item {
                                id: editorSurface
                                width: Math.max(editorScrollView.parent.width - 14,
                                    editorMetrics.width + root.editorGutterWidth + 14)
                                height: Math.max(editorScrollView.parent.height - 14,
                                    root.editorLineCount * editorMetrics.height + editor.topPadding + editor.bottomPadding + 1)

                                TextArea {
                                    id: editor
                                    objectName: "projectEditor"
                                    Accessible.name: root.host.tr(
                                        "Редактор файла " + (bridge.openPath || "не выбран"),
                                        "File editor " + (bridge.openPath || "not selected")
                                    )
                                    anchors.fill: parent
                                    text: bridge.editorContents
                                    enabled: !!bridge.openPath
                                    selectByMouse: true
                                    wrapMode: TextEdit.NoWrap
                                    leftPadding: root.editorGutterWidth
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
                                    Component.onCompleted: {
                                        text = bridge.editorContents
                                        root.scheduleLineNumberRefresh()
                                        bridge.attachEditorSyntaxHighlighter(editor.textDocument, bridge.openPath)
                                    }
                                    onTextChanged: root.scheduleLineNumberRefresh()
                                    Keys.onPressed: function(event) {
                                        if ((event.key === Qt.Key_F) && (event.modifiers & Qt.ControlModifier)) {
                                            root.openEditorFind()
                                            event.accepted = true
                                        } else if (event.key === Qt.Key_S && (event.modifiers & Qt.ControlModifier)) {
                                            if (bridge.openPath && editor.text !== bridge.savedEditorContents)
                                                bridge.saveFile(editor.text)
                                            event.accepted = true
                                        }
                                    }
                                }
                                Text {
                                    id: editorLineNumberText
                                    objectName: "projectEditorLineNumbers"
                                    x: 8
                                    y: editor.topPadding
                                    width: root.editorGutterWidth - 18
                                    height: Math.max(0, editor.height - editor.topPadding)
                                    text: root.editorLineNumbers
                                    color: themeTokens.consoleDim
                                    opacity: 0.78
                                    font.family: editor.font.family
                                    font.pixelSize: editor.font.pixelSize
                                    horizontalAlignment: Text.AlignRight
                                    verticalAlignment: Text.AlignTop
                                    lineHeightMode: Text.FixedHeight
                                    lineHeight: editorMetrics.height
                                    wrapMode: Text.NoWrap
                                    clip: true
                                    enabled: false
                                    visible: !!bridge.openPath
                                }
                                Rectangle {
                                    x: root.editorGutterWidth - 7
                                    y: 8
                                    width: 1
                                    height: Math.max(0, editor.height - 16)
                                    color: themeTokens.line
                                    opacity: 0.55
                                    visible: !!bridge.openPath
                                }
                                TextMetrics {
                                    id: editorMetrics
                                    text: root.editorLongestLine || "0"
                                    font: editor.font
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
                            placeholderText: root.host.tr(
                                "Консоль готова · команды выполняются в папке проекта.",
                                "Terminal ready · commands run in the project folder."
                            )
                            placeholderTextColor: themeTokens.consoleDim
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
            if (root.editorFindQuery.length)
                root.updateEditorFind()
            bridge.attachEditorSyntaxHighlighter(editor.textDocument, bridge.openPath)
        }
        function onStateChanged() {
            bridge.attachEditorSyntaxHighlighter(editor.textDocument, bridge.openPath)
        }
    }
}
