import QtQuick
import QtQuick.Layouts
import "photonic/tempo.js" as Tempo

// A quiet proof ledger. Each stripe is a count, never task progress.
Item {
    id: root
    property var host
    property var summary: Tempo.evidence({})
    implicitHeight: body.implicitHeight + 20 * host.densityScale

    function verificationText() {
        switch (summary.verification) {
        case "verified": return host.tr("Подтверждена", "Verified")
        case "failed": return host.tr("Не пройдена", "Failed")
        case "unavailable": return host.tr("Недоступна", "Unavailable")
        default: return host.tr("Не подтверждена", "Unconfirmed")
        }
    }
    function publicationText() {
        switch (summary.publication) {
        case "accepted": return host.tr("Изменения приняты", "Changes accepted")
        case "unpublished": return host.tr("Не опубликованы", "Not published")
        case "no-files": return host.tr("Без изменений файлов", "No file changes")
        default: return host.tr("Не подтверждена", "Unconfirmed")
        }
    }
    ThemeTokens {
        id: tokens
        themeName: bridge.appearanceTheme
        light: bridge.isLightTheme
        compact: bridge.density === "compact"
        motion: bridge.motionEnabled
    }
    Rectangle {
        anchors.fill: parent
        radius: tokens.radiusInner
        color: tokens.surface2
        border.color: tokens.lineSoft
    }
    ColumnLayout {
        id: body
        anchors.fill: parent
        anchors.margins: 10 * root.host.densityScale
        spacing: 7 * root.host.densityScale
        Text {
            Layout.fillWidth: true
            text: root.host.tr("ДОКАЗАТЕЛЬСТВА РЕЗУЛЬТАТА", "RESULT EVIDENCE")
            color: tokens.ink3
            font.family: tokens.text
            font.pixelSize: Math.round(9 * root.host.textScale)
            font.letterSpacing: .6
            wrapMode: Text.Wrap
        }
        GridLayout {
            Layout.fillWidth: true
            columns: root.width >= 300 * root.host.densityScale ? 2 : 1
            columnSpacing: 12 * root.host.densityScale
            rowSpacing: 6 * root.host.densityScale
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 2
                Text {
                    text: root.host.tr("Проверка", "Verification")
                    color: tokens.ink3; font.family: tokens.text
                    font.pixelSize: Math.round(10 * root.host.textScale)
                }
                Text {
                    Layout.fillWidth: true
                    text: root.verificationText()
                    color: root.summary.verification === "verified" ? tokens.mintInk : root.summary.verification === "failed" ? tokens.redInk : tokens.ink
                    font.family: tokens.text
                    font.pixelSize: Math.round(12 * root.host.textScale)
                    font.bold: true; wrapMode: Text.Wrap
                }
            }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 2
                Text {
                    text: root.host.tr("Файлы · ", "Files · ") + root.summary.files
                    color: tokens.ink3; font.family: tokens.text
                    font.pixelSize: Math.round(10 * root.host.textScale)
                }
                Text {
                    Layout.fillWidth: true
                    text: root.publicationText()
                    color: tokens.ink
                    font.family: tokens.text
                    font.pixelSize: Math.round(12 * root.host.textScale)
                    font.bold: true; wrapMode: Text.Wrap
                }
            }
        }
        Rectangle { Layout.fillWidth: true; height: 1; color: tokens.lineSoft }
        Text {
            Layout.fillWidth: true
            text: root.summary.total ? root.host.tr("Представлено проверок: ", "Reported checks: ") + root.summary.total
                : root.host.tr("Подробности проверок не представлены", "No check details reported")
            color: tokens.ink2; font.family: tokens.text
            font.pixelSize: Math.round(10 * root.host.textScale); wrapMode: Text.Wrap
        }
        Canvas {
            id: rail
            Layout.fillWidth: true
            Layout.preferredHeight: 6 * root.host.densityScale
            visible: root.summary.total > 0
            property var counts: root.summary.counts
            property var colors: ({passed: tokens.mint, failed: tokens.red, skipped: tokens.ink4,
                                   unavailable: tokens.amber, hatch: tokens.surface3, empty: tokens.lineSoft})
            onCountsChanged: requestPaint()
            onColorsChanged: requestPaint()
            onWidthChanged: requestPaint()
            onHeightChanged: requestPaint()
            onAvailableChanged: if (available) requestPaint()
            onPaint: Tempo.drawRail(getContext("2d"), width, height, counts, colors)
        }
        Flow {
            visible: root.summary.total > 0
            Layout.fillWidth: true
            spacing: 8 * root.host.densityScale
            Repeater {
                model: [
                    {key:"passed",symbol:"✓",label:root.host.tr("Пройдено", "Passed"),color:tokens.mintInk},
                    {key:"failed",symbol:"×",label:root.host.tr("Ошибка", "Failed"),color:tokens.redInk},
                    {key:"skipped",symbol:"–",label:root.host.tr("Пропущено", "Skipped"),color:tokens.ink3},
                    {key:"unavailable",symbol:"?",label:root.host.tr("Недоступно", "Unavailable"),color:tokens.amberInk}
                ]
                delegate: Text {
                    required property var modelData
                    visible: root.summary.counts[modelData.key] > 0
                    text: modelData.symbol + " " + modelData.label + " " + root.summary.counts[modelData.key]
                    font.family: tokens.text
                    font.pixelSize: Math.round(10 * root.host.textScale)
                    color: modelData.color
                }
            }
        }
        Text {
            visible: root.summary.requiredFailed > 0 || root.summary.requiredUnconfirmed > 0
            Layout.fillWidth: true
            text: root.host.tr("Обязательные: ошибок ", "Required: failed ") + root.summary.requiredFailed
                + root.host.tr(" · не подтверждено ", " · unconfirmed ") + root.summary.requiredUnconfirmed
            color: tokens.amberInk; font.family: tokens.text
            font.pixelSize: Math.round(10 * root.host.textScale); wrapMode: Text.Wrap
        }
    }
}
