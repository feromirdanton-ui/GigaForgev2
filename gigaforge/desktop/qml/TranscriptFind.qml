pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// The unit of navigation is a displayed message, not every occurrence. Keep
// at most one range per message and never search raw events or attachments.
ColumnLayout {
    id: bar
    objectName: "transcriptFindBar"
    required property var events
    required property ThemeTokens tokens
    property string language: "ru"
    property real textScale: 1
    property bool opened: false
    property int cursor: 0
    readonly property string query: field.text.trim()
    readonly property var matches: {
        const rows = []
        if (!opened || !query) return rows
        // Quote metacharacters, including backslashes. Match against the
        // original text so case folding never changes UTF-16 offsets.
        const literal = query.replace(/[.*+?^${}()|[\]\\]/g, "\\$&").replace(/[её]/gi, "[её]")
        const pattern = new RegExp(literal, "i")
        for (let i = 0; i < events.length; ++i) {
            const row = events[i]
            const role = (row.data || {}).role
            if (row.kind !== "say" && !(row.kind === "command" && role === "user")) continue
            const match = pattern.exec(String(row.text || "").replace(/\r\n/g, "\n"))
            if (match) rows.push({row: i, start: match.index, end: match.index + match[0].length})
        }
        return rows
    }
    readonly property var hit: matches[cursor] || null
    readonly property string status: !query ? tr("Поиск по загруженным сообщениям", "Find in loaded messages")
        : hit ? tr("Сообщение ", "Message ") + (cursor + 1) + tr(" из ", " of ") + matches.length
        : tr("Совпадений нет", "No matches")
    signal dismiss()
    signal reveal()
    visible: opened
    spacing: 4
    onQueryChanged: cursor = 0
    onMatchesChanged: if (cursor >= matches.length) cursor = 0
    onHitChanged: if (hit) Qt.callLater(bar.reveal)
    onStatusChanged: if (opened && query) feedback.restart()

    function tr(ru, en) { return language === "en" ? en : ru }

    function open() {
        opened = true
        field.forceActiveFocus(Qt.ShortcutFocusReason)
        field.selectAll()
    }

    function reset() {
        feedback.stop()
        opened = false
        field.clear()
    }

    function move(step) {
        if (!matches.length) return
        if (matches.length === 1) reveal()
        else cursor = (cursor + step + matches.length) % matches.length
    }

    Keys.onEscapePressed: function(event) {
        if (field.inputMethodComposing) { event.accepted = false; return }
        dismiss()
    }

    Timer {
        id: feedback
        interval: 260
        onTriggered: {
            if (bar.opened && bar.query && typeof field.Accessible.announce === "function")
                field.Accessible.announce(bar.status)
        }
    }

    RowLayout {
        Layout.fillWidth: true
        spacing: 8
        Text {
            objectName: "transcriptFindStatus"
            Layout.fillWidth: true
            elide: Text.ElideRight
            text: bar.status
            color: bar.hit ? bar.tokens.primaryInk : bar.tokens.ink
            font.family: bar.tokens.text
            font.pixelSize: Math.max(11, Math.round(12 * bar.textScale))
            font.bold: true
        }
        Text {
            visible: bar.width >= 520 * bar.textScale
            text: bar.tr("Enter · далее     Shift+Enter · назад     Esc · закрыть",
                         "Enter · next     Shift+Enter · previous     Esc · close")
            color: bar.tokens.ink3
            font.family: bar.tokens.text
            font.pixelSize: Math.max(10, Math.round(11 * bar.textScale))
        }
    }

    component FindButton: Button {
        id: button
        required property string label
        Layout.preferredWidth: 34
        Layout.preferredHeight: 34
        padding: 0
        Accessible.name: label
        ToolTip.visible: hovered
        ToolTip.text: label
        background: Rectangle {
            radius: bar.tokens.radiusControl
            color: button.hovered && button.enabled ? bar.tokens.primaryTint : bar.tokens.surface2
            border.width: button.visualFocus ? 2 : 1
            border.color: button.visualFocus ? bar.tokens.primaryInk : bar.tokens.controlLine
        }
        contentItem: Text {
            text: button.text
            color: button.enabled ? bar.tokens.ink : bar.tokens.ink4
            font.pixelSize: 18
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
        }
    }

    RowLayout {
        Layout.fillWidth: true
        spacing: 5
        TextField {
            id: field
            objectName: "transcriptFindInput"
            Layout.fillWidth: true
            Layout.minimumWidth: 0
            Layout.preferredHeight: 34
            placeholderText: bar.tr("Найти в чате…", "Find in chat…")
            Accessible.name: bar.tr("Поиск по загруженным сообщениям", "Find in loaded messages")
            Accessible.description: bar.status
            maximumLength: 256
            selectByMouse: true
            font.family: bar.tokens.text
            font.pixelSize: Math.max(12, Math.round(13 * bar.textScale))
            leftPadding: 12
            rightPadding: 12
            color: bar.tokens.ink
            placeholderTextColor: bar.tokens.ink3
            background: Rectangle {
                radius: bar.tokens.radiusControl
                color: bar.tokens.surface2
                border.width: field.activeFocus ? 2 : 1
                border.color: field.activeFocus ? bar.tokens.primaryInk : bar.tokens.controlLine
            }
            Keys.onPressed: function(event) {
                if (inputMethodComposing) return
                if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) {
                    event.accepted = true
                    bar.move(event.modifiers & Qt.ShiftModifier ? -1 : 1)
                }
            }
        }
        FindButton {
            objectName: "transcriptFindPrevious"
            text: "↑"
            label: bar.tr("Предыдущее сообщение", "Previous message") + " · Shift+Enter"
            enabled: !!bar.hit
            onClicked: bar.move(-1)
        }
        FindButton {
            objectName: "transcriptFindNext"
            text: "↓"
            label: bar.tr("Следующее сообщение", "Next message") + " · Enter"
            enabled: !!bar.hit
            onClicked: bar.move(1)
        }
        FindButton {
            objectName: "transcriptFindClose"
            text: "×"
            label: bar.tr("Закрыть поиск", "Close search") + " · Esc"
            onClicked: bar.dismiss()
        }
    }
}
