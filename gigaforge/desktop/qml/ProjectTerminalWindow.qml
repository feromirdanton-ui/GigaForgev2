import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

FloatingWindow {
    id: root
    property var host
    property alias commandInput: terminalQuickCommand
    readonly property color ink: root.host.ink
    readonly property color inkSoft: root.host.inkSoft
    readonly property color ocean: root.host.ocean
    readonly property color mint: root.host.mint
    objectName: "floatingTerminalWindow"

    ThemeTokens {
        id: themeTokens
        themeName: bridge.appearanceTheme
        light: bridge.isLightTheme
        compact: bridge.density === "compact"
        motion: bridge.motionEnabled
    }
    visible: root.host.terminalWindowOpen
    stackLevel: root.host.terminalWindowZ
    onVisibleChanged: if (visible) root.host.raiseFloatingWindow("terminal")
    onRaiseRequested: root.host.raiseFloatingWindow("terminal")
    title: root.host.tr("Консоль проекта", "Project terminal") + " · " + bridge.projectName
    iconText: ">_"
    accent: bridge.terminalBusy ? themeTokens.amber : themeTokens.aqua
    closeLabel: root.host.tr("Закрыть панель", "Close panel")
    minimizeLabel: root.host.tr("Свернуть панель", "Minimize panel")
    maximizeLabel: root.host.tr("Развернуть панель", "Maximize panel")
    minWidth: 370
    minHeight: 270
    maxWidth: Math.max(370, root.host.width - 24)
    maxHeight: Math.max(270, root.host.height - 70)
    width: Math.min(Math.max(minWidth, root.host.terminalWindowGeometry[2]), root.host.width - 32)
    height: Math.min(Math.max(minHeight, root.host.terminalWindowGeometry[3]), root.host.height - 94)
    x: root.host.terminalWindowGeometry[0] < 0
        ? Math.max(16, root.host.width - width - 30)
        : Math.max(16, Math.min(root.host.terminalWindowGeometry[0], root.host.width - width - 16))
    y: root.host.terminalWindowGeometry[1] < 0
        ? Math.max(60, root.host.height - height - 82)
        : Math.max(54, Math.min(root.host.terminalWindowGeometry[1], root.host.height - height - 52))
    onCloseRequested: root.host.terminalWindowOpen = false
    onMinimizeRequested: root.host.terminalWindowOpen = false
    onGeometryCommitted: function(x, y, width, height) {
        bridge.saveFloatingTerminalGeometry(x, y, width, height)
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 7 * root.host.densityScale

        RowLayout {
            Layout.fillWidth: true
            spacing: 8 * root.host.densityScale
            Rectangle {
                width: 6
                height: 6
                radius: 3
                color: bridge.terminalBusy ? themeTokens.amber
                    : bridge.terminalReady ? themeTokens.mint : themeTokens.ink4
            }
            Text {
                Layout.fillWidth: true
                text: bridge.terminalBusy
                    ? root.host.tr("Команда выполняется", "Command running")
                    : bridge.terminalReady
                        ? bridge.terminalShell + " · " + bridge.projectName
                        : root.host.tr("Оболочка запустится с первой команды", "Shell starts with the first command")
                color: themeTokens.ink3
                font.family: themeTokens.mono
                font.pixelSize: Math.round(9.5 * root.host.textScale)
                elide: Text.ElideMiddle
            }
            Button {
                visible: bridge.terminalRunning
                text: bridge.terminalBusy
                    ? root.host.tr("Остановить", "Stop")
                    : root.host.tr("Закрыть оболочку", "Close shell")
                Accessible.name: text
                onClicked: bridge.stopCommand()
                background: Rectangle {
                    radius: themeTokens.radiusControl
                    color: themeTokens.surface
                    border.color: themeTokens.line
                }
                contentItem: Text {
                    text: parent.text
                    color: bridge.terminalBusy ? themeTokens.fail : themeTokens.ink3
                    font.pixelSize: Math.round(9 * root.host.textScale)
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                    leftPadding: 8
                    rightPadding: 8
                }
            }
        }

        TextArea {
            id: floatingTerminalLog
            objectName: "floatingTerminalLog"
            Layout.fillWidth: true
            Layout.fillHeight: true
            text: bridge.terminalOutput
            readOnly: true
            selectByMouse: true
            wrapMode: TextEdit.NoWrap
            color: themeTokens.consoleInk
            font.family: themeTokens.mono
            font.pixelSize: Math.round(10.5 * root.host.textScale)
            background: Rectangle {
                radius: themeTokens.radiusInner
                color: themeTokens.consoleBg
                border.color: themeTokens.lineSoft
            }
            onTextChanged: cursorPosition = length
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 7 * root.host.densityScale
            TextField {
                id: terminalQuickCommand
                objectName: "floatingTerminalCommand"
                Accessible.name: bridge.terminalBusy
                    ? root.host.tr("Ввод для активной команды", "Input for the active command")
                    : root.host.tr("Команда для выполнения в терминале", "Command to run in the terminal")
                Layout.fillWidth: true
                placeholderText: bridge.terminalBusy
                    ? root.host.tr("Ввод в поток активной команды…", "Send input to the active command…")
                    : root.host.tr("Команда в проекте · например pytest", "Command in the project · for example pytest")
                color: themeTokens.consoleInk
                font.family: themeTokens.mono
                font.pixelSize: Math.round(10.5 * root.host.textScale)
                placeholderTextColor: themeTokens.consoleDim
                background: Rectangle {
                    radius: themeTokens.radiusInner
                    color: themeTokens.consoleBg
                    border.color: parent.activeFocus ? themeTokens.aqua : themeTokens.line
                }
                Keys.onReturnPressed: {
                    bridge.runCommand(text)
                    clear()
                }
            }
            Button {
                objectName: "floatingTerminalRunButton"
                text: bridge.terminalBusy
                    ? root.host.tr("Отправить", "Send")
                    : bridge.terminalRunning && !bridge.terminalReady
                        ? root.host.tr("Подключение…", "Connecting…")
                        : root.host.tr("Выполнить", "Run")
                enabled: terminalQuickCommand.text.trim().length > 0
                    && (!bridge.terminalRunning || bridge.terminalReady || bridge.terminalBusy)
                onClicked: {
                    bridge.runCommand(terminalQuickCommand.text)
                    terminalQuickCommand.clear()
                }
                background: Rectangle {
                    radius: themeTokens.radiusControl
                    color: parent.enabled ? themeTokens.primary : themeTokens.surface
                }
                contentItem: Text {
                    text: parent.text
                    color: parent.enabled ? themeTokens.actionInk : themeTokens.ink4
                    font.pixelSize: Math.round(9.5 * root.host.textScale)
                    font.bold: true
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                    leftPadding: 10
                    rightPadding: 10
                }
            }
        }
    }
}
