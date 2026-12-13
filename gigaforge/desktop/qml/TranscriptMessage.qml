pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "TranscriptBlocks.js" as Blocks

// Both transcript windows receive the *projected* event. Keep the fenced
// preview separate from the original string used by Copy and Ctrl+F.
Item {
    id: messageView
    objectName: "transcriptMessage"
    required property var host
    required property ThemeTokens tokens
    required property var message
    required property bool userMessage
    required property ListView viewport
    property var match: null
    readonly property var matchEditor: match ? plainBody.item : null
    readonly property var details: message.data || ({})
    readonly property string body: String(message.text || "")
    readonly property bool failure: message.kind === "error"
    readonly property bool assistant: !userMessage && message.kind === "say"
    readonly property bool report: host.isTaskReport(details)
    readonly property var blocks: assistant && !match ? Blocks.split(body) : []
    readonly property real scale: host.densityScale
    readonly property int bodySize: Math.round(13.5 * host.textScale)
    readonly property int labelSize: Math.round(11 * host.textScale)
    readonly property int inset: userMessage || failure ? Math.round(13 * scale) : 0
    readonly property string speaker: failure ? host.tr("Ошибка", "Error")
        : userMessage ? host.tr("Вы", "You") : assistant ? "GigaForge" : host.tr("Система", "System")
    implicitHeight: bubble.height

    function reveal(control) {
        const y = control.mapToItem(viewport, 0, 0).y
        if (y >= 0 && y + control.height <= viewport.height) return
        viewport.followTail = false
        viewport.contentY += y < 0 ? y : y + control.height - viewport.height
    }

    component CopyAction: Button {
        id: copyAction
        required property string payload
        property bool code: false
        property bool copied: false
        readonly property string title: code
            ? messageView.host.tr("Копировать код", "Copy code")
            : messageView.host.tr("Копировать сообщение", "Copy message")
        readonly property string feedback: copied
            ? messageView.host.tr("Скопировано", "Copied")
            : messageView.host.tr("Буфер обмена недоступен", "Clipboard unavailable")
        readonly property color ink: code ? messageView.tokens.consoleInk
            : hovered || visualFocus ? messageView.tokens.primaryInk : messageView.tokens.ink3
        objectName: code ? "copyTranscriptCode" : "copyTranscriptMessage"
        implicitHeight: 28
        implicitWidth: code ? label.implicitWidth + 34 : 28
        focusPolicy: Qt.TabFocus
        padding: 0
        Accessible.name: title
        Accessible.description: code ? "" : messageView.speaker
        ToolTip.visible: ack.running || hovered
        ToolTip.delay: ack.running ? 0 : 450
        ToolTip.text: ack.running ? feedback : title
        onPayloadChanged: ack.stop()
        onVisualFocusChanged: if (visualFocus) messageView.reveal(copyAction)
        Keys.onReturnPressed: doCopy()
        Keys.onEnterPressed: doCopy()
        onClicked: doCopy()
        function doCopy() {
            copied = bridge.copyTranscriptText(payload)
            ack.restart()
            if (typeof Accessible.announce === "function") Accessible.announce(feedback)
        }
        Timer { id: ack; interval: 1300 }
        background: Rectangle {
            radius: 7
            color: copyAction.hovered || copyAction.down
                ? (copyAction.code ? messageView.tokens.console3 : messageView.tokens.primaryTint)
                : "transparent"
            border.width: copyAction.visualFocus ? 2 : 0
            border.color: copyAction.ink
        }
        contentItem: Row {
            spacing: 5
            leftPadding: 7
            Item {
                width: 14
                height: copyAction.height
                Rectangle {
                    visible: !ack.running
                    x: 1; y: 7; width: 10; height: 11; radius: 2
                    border.color: copyAction.ink
                    color: "transparent"
                }
                Rectangle {
                    visible: !ack.running
                    x: 4; y: 10; width: 10; height: 11; radius: 2
                    border.color: copyAction.ink
                    color: copyAction.code ? messageView.tokens.console2 : messageView.tokens.surface3
                }
                Text {
                    anchors.centerIn: parent
                    visible: ack.running
                    text: copyAction.copied ? "✓" : "!"
                    color: copyAction.ink
                    font.pixelSize: 16
                }
            }
            Text {
                id: label
                visible: copyAction.code
                text: messageView.host.tr("Копировать", "Copy")
                font.family: messageView.tokens.text
                font.pixelSize: Math.max(11, messageView.labelSize - 1)
                color: copyAction.ink
                height: copyAction.height
                verticalAlignment: Text.AlignVCenter
            }
        }
    }

    component Selectable: TextEdit {
        objectName: "transcriptText"
        readOnly: true
        selectByMouse: true
        activeFocusOnTab: false
        textFormat: TextEdit.PlainText
        wrapMode: TextEdit.Wrap
        color: messageView.failure ? messageView.tokens.redInk : messageView.tokens.ink
        selectionColor: messageView.tokens.primaryInk
        selectedTextColor: messageView.tokens.actionInk
        font.family: messageView.tokens.text
        font.pixelSize: messageView.bodySize
    }

    FontMetrics {
        id: measure
        font.family: messageView.tokens.text
        font.pixelSize: messageView.bodySize
    }

    Rectangle {
        id: bubble
        objectName: "transcriptBubble"
        readonly property real limit: Math.min(messageView.width, 47 * messageView.bodySize)
        width: {
            if (!messageView.userMessage) return messageView.report ? messageView.width : limit
            const cap = Math.min(limit, messageView.width * (messageView.width < 540 ? 0.94 : 0.82))
            const text = messageView.body
            if (text.length > 180 || text.includes("\n")) return cap
            const minimum = (messageView.details.attachments || []).length ? 270 : 156
            return Math.min(cap, Math.max(minimum, Math.ceil(measure.advanceWidth(text)) + 2 * messageView.inset + 2))
        }
        x: messageView.userMessage ? messageView.width - width : 0
        height: content.implicitHeight + 2 * content.y
        color: messageView.failure ? messageView.tokens.redTint
            : messageView.userMessage ? messageView.tokens.primaryTint : "transparent"
        radius: messageView.tokens.radiusInner
        Column {
            id: content
            x: messageView.inset
            y: messageView.inset ? Math.round(8 * messageView.scale) : 0
            width: Math.max(0, parent.width - x * 2)
            spacing: 5 * messageView.scale
            RowLayout {
                width: parent.width
                spacing: 6
                Rectangle {
                    visible: messageView.assistant
                    implicitWidth: 22
                    implicitHeight: 22
                    radius: 7
                    color: messageView.tokens.mintTint
                    Text {
                        anchors.centerIn: parent
                        text: "G"
                        font.family: messageView.tokens.display
                        font.pixelSize: 13
                        font.bold: true
                        color: messageView.tokens.mintInk
                        Accessible.ignored: true
                    }
                }
                Text {
                    objectName: "transcriptSpeaker"
                    text: messageView.speaker
                    font.family: messageView.tokens.text
                    font.pixelSize: messageView.labelSize
                    font.weight: Font.DemiBold
                    color: messageView.failure ? messageView.tokens.redInk
                         : messageView.userMessage ? messageView.tokens.primaryInk : messageView.tokens.ink2
                    elide: Text.ElideRight
                    Layout.fillWidth: messageView.userMessage
                    Layout.minimumWidth: 0
                }
                CopyAction {
                    visible: payload.length > 0
                    payload: messageView.body
                }
                Item { visible: !messageView.userMessage; Layout.fillWidth: true }
            }
            // No markup interpretation. The search editor sees one unaltered
            // string so the original UTF-16 ranges still refer to exact glyphs.
            Loader {
                id: plainBody
                width: parent.width
                active: messageView.body.length > 0 && !messageView.blocks.length
                visible: active
                onLoaded: if (messageView.match) item.select(messageView.match.start, messageView.match.end)
                sourceComponent: messageView.match || messageView.body.length <= 65536 ? editor : longText
                Component {
                    id: editor
                    Selectable {
                        objectName: messageView.match ? "transcriptMatchText" : "transcriptText"
                        text: messageView.body
                        activeFocusOnPress: !messageView.match
                        persistentSelection: !!messageView.match
                    }
                }
                Component {
                    id: longText
                    Text {
                        objectName: "longTranscriptText"
                        text: messageView.body
                        textFormat: Text.PlainText
                        wrapMode: Text.Wrap
                        color: messageView.failure ? messageView.tokens.redInk : messageView.tokens.ink
                        font.family: messageView.tokens.text
                        font.pixelSize: messageView.bodySize
                    }
                }
            }
            Repeater {
                model: messageView.blocks
                delegate: Rectangle {
                    id: fragment
                    required property var modelData
                    readonly property bool code: modelData.code
                    width: content.width
                    height: piece.height + piece.y + (code ? 12 : 0)
                    radius: messageView.tokens.radiusControl
                    color: code ? messageView.tokens.consoleBg : "transparent"
                    border.color: code ? messageView.tokens.line : "transparent"
                    RowLayout {
                        id: codeTitle
                        visible: fragment.code
                        x: 12; y: 3
                        width: Math.max(0, parent.width - 18)
                        Text {
                            text: fragment.modelData.language || messageView.host.tr("Код", "Code")
                            textFormat: Text.PlainText
                            font.family: Qt.platform.os === "windows" ? messageView.tokens.mono : "monospace"
                            font.pixelSize: Math.max(11, messageView.labelSize - 1)
                            color: messageView.tokens.consoleDim
                            elide: Text.ElideRight
                            Layout.minimumWidth: 0
                            Layout.fillWidth: true
                        }
                        CopyAction {
                            code: true
                            payload: fragment.modelData.text
                        }
                    }
                    Selectable {
                        id: piece
                        objectName: fragment.code ? "transcriptCode" : "transcriptText"
                        text: fragment.modelData.text
                        x: fragment.code ? 12 : 0
                        y: fragment.code ? codeTitle.height + 8 : 0
                        width: Math.max(0, parent.width - 2 * x)
                        font.family: fragment.code
                            ? (Qt.platform.os === "windows" ? messageView.tokens.mono : "monospace")
                            : messageView.tokens.text
                        font.pixelSize: messageView.bodySize - (fragment.code ? 1 : 0)
                        color: fragment.code ? messageView.tokens.consoleInk : messageView.tokens.ink
                    }
                }
            }
            Flow {
                visible: messageView.userMessage && attachmentRows.count > 0
                width: parent.width
                spacing: 4
                Repeater {
                    id: attachmentRows
                    model: messageView.details.attachments || []
                    delegate: Rectangle {
                        id: attachment
                        required property var modelData
                        readonly property string name: String(modelData.name || "")
                        width: Math.min(content.width, 260, Math.max(94, fileName.implicitWidth + 40))
                        height: 26
                        radius: messageView.tokens.radiusControl
                        color: messageView.tokens.surface2
                        border.color: messageView.tokens.lineSoft
                        Accessible.name: messageView.host.tr("Прикреплённый файл: ", "Attached file: ") + name
                        RowLayout {
                            anchors.fill: parent
                            anchors.leftMargin: 7
                            anchors.rightMargin: 7
                            spacing: 5
                            FileTypeIcon { path: attachment.name; size: 15 }
                            Text {
                                id: fileName
                                text: attachment.name
                                textFormat: Text.PlainText
                                color: messageView.tokens.ink2
                                font.family: messageView.tokens.text
                                font.pixelSize: Math.max(11, messageView.labelSize - 1)
                                elide: Text.ElideMiddle
                                Layout.fillWidth: true
                                Layout.minimumWidth: 0
                            }
                        }
                    }
                }
            }
            Loader {
                width: parent.width
                active: messageView.report
                visible: active
                sourceComponent: TaskResultCard {
                    host: messageView.host
                    reportData: messageView.details
                    reportId: String(messageView.message.reportId || "")
                }
            }
            Flow {
                visible: sources.count > 0
                width: parent.width
                spacing: 5
                Repeater {
                    id: sources
                    model: messageView.details.sources || []
                    delegate: SourceChip {
                        required property var modelData
                        width: Math.min(content.width, implicitWidth)
                        host: messageView.host
                        sourceData: modelData
                    }
                }
            }
        }
    }
}
