import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "photonic/tempo.js" as Tempo

Item {
    id: root
    objectName: "taskResultCard"
    property var host
    property var reportData: ({})
    property string reportId: ""
    property real arrivalEmphasis: 0
    readonly property var reportFiles: Array.isArray(reportData.files) ? reportData.files : []
    readonly property var verificationChecks: Array.isArray(reportData.checks) ? reportData.checks : []
    readonly property var evidence: Tempo.evidence(reportData)
    readonly property var checkCounts: evidence.counts
    readonly property bool materia: root.host && root.host.materialDesign === true
    readonly property bool tempo: root.host && root.host.temporalDesign === true
    readonly property bool checksExpanded: root.host.expandedActionDetails[
        root.reportId + ":checks"] === true
    readonly property string status: String(reportData.verification_status || "")
    readonly property bool successful: status === "passed" || status === "accepted"

    implicitHeight: reportBody.implicitHeight + (20 * host.densityScale)

    function checkStatusLabel(status) {
        if (status === "passed") return root.host.tr("Пройдено", "Passed")
        if (status === "failed") return root.host.tr("Ошибка", "Failed")
        if (status === "skipped") return root.host.tr("Пропущено", "Skipped")
        return root.host.tr("Недоступно", "Unavailable")
    }

    function checkStatusColor(status) {
        if (status === "passed") return themeTokens.mint
        if (status === "failed") return themeTokens.fail
        if (status === "skipped") return themeTokens.ink4
        return themeTokens.lime
    }

    ThemeTokens {
        id: themeTokens
        themeName: bridge.appearanceTheme
        light: bridge.isLightTheme
        compact: bridge.density === "compact"
        motion: bridge.motionEnabled
    }

    GlassCard {
        materialRole: "monitoring"
        anchors.fill: parent
        accent: root.tempo ? Qt.rgba(themeTokens.aqua.r, themeTokens.aqua.g, themeTokens.aqua.b, root.arrivalEmphasis * .65) : "transparent"
        inset: 10 * root.host.densityScale
        glass: true

        ColumnLayout {
            id: reportBody
            anchors.fill: parent
            spacing: (root.tempo ? 10 : 7) * root.host.densityScale

            RowLayout {
                Layout.fillWidth: true
                spacing: 7 * root.host.densityScale

                Rectangle {
                    Layout.preferredWidth: 26 * root.host.densityScale
                    Layout.preferredHeight: 26 * root.host.densityScale
                    radius: themeTokens.radiusPill
                    color: root.tempo ? themeTokens.surface3 : root.successful ? themeTokens.mintTint : themeTokens.limeTint
                    Text {
                        anchors.centerIn: parent
                        text: root.tempo ? "◇" : root.successful ? "✓" : "!"
                        color: root.tempo ? themeTokens.aquaInk : root.status === "failed" ? themeTokens.fail : themeTokens.mint
                        font.pixelSize: Math.round(12 * root.host.textScale)
                        font.bold: true
                    }
                }

                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 1
                    Text {
                        text: root.host.tr("Результат задачи", "Task result")
                        color: themeTokens.ink
                        font.family: themeTokens.text
                        font.pixelSize: Math.round((root.materia ? 14 : root.tempo ? 13 : 9.5) * root.host.textScale)
                        font.bold: true
                    }
                    Text {
                        visible: !root.tempo
                        text: root.reportFiles.length > 0
                            ? root.host.tr("Изменено файлов: ", "Files changed: ") + root.reportFiles.length
                                + " · " + (root.reportData.accepted
                                    ? root.host.tr("сохранено в проекте", "saved to project")
                                    : root.host.tr("изменения не опубликованы", "changes not published"))
                            : root.host.tr("Файлы проекта не менялись", "No project files changed")
                        color: themeTokens.ink4
                        font.family: themeTokens.text
                        font.pixelSize: Math.round(7.5 * root.host.textScale)
                    }
                }

                Rectangle {
                    visible: !root.tempo
                    radius: themeTokens.radiusPill
                    color: root.successful ? themeTokens.mintTint
                        : root.status === "failed" ? themeTokens.failTint : themeTokens.limeTint
                    implicitWidth: verificationLabel.implicitWidth + 16 * root.host.densityScale
                    implicitHeight: 21 * root.host.densityScale
                    Text {
                        id: verificationLabel
                        anchors.centerIn: parent
                        text: {
                            if (root.status === "passed") return root.host.tr("Проверено", "Verified")
                            if (root.status === "accepted") return root.host.tr("Принято", "Accepted")
                            if (root.status === "failed") return root.host.tr("Проверка не пройдена", "Verification failed")
                            if (root.status === "unavailable") return root.host.tr("Проверка недоступна", "Verification unavailable")
                            return root.host.tr("Не подтверждено", "Not verified")
                        }
                        color: root.status === "failed" ? themeTokens.fail : themeTokens.ink2
                        font.family: themeTokens.text
                        font.pixelSize: Math.round(7.5 * root.host.textScale)
                        font.bold: true
                    }
                }
            }

            Loader {
                active: root.tempo && root.visible
                visible: active
                Layout.fillWidth: true
                sourceComponent: EvidenceRibbon {
                    host: root.host
                    summary: root.evidence
                }
            }
            Button {
                objectName: "taskReportChecksToggle"
                visible: root.verificationChecks.length > 0
                Layout.fillWidth: true
                Layout.preferredHeight: visible ? (root.tempo ? 32 : 25) * root.host.densityScale : 0
                Accessible.name: root.host.tr("Показать результаты проверок", "Show verification results")
                onClicked: root.host.toggleActionDetails(root.reportId, "checks")
                background: Rectangle {
                    radius: themeTokens.radiusInner
                    color: parent.hovered ? themeTokens.aquaTint : themeTokens.surface2
                    border.color: parent.activeFocus ? (root.materia ? themeTokens.ink : themeTokens.aqua) : parent.hovered ? themeTokens.lineStrong : themeTokens.lineSoft
                    border.width: root.materia && parent.activeFocus ? 2 : 1
                }
                contentItem: RowLayout {
                    spacing: 6 * root.host.densityScale
                    Text {
                        text: root.tempo ? (root.checksExpanded ? root.host.tr("Скрыть подробности", "Hide details") : root.host.tr("Подробности проверок", "Check details")) : root.host.tr("Проверки", "Checks")
                        color: themeTokens.ink2
                        font.family: themeTokens.text
                        font.pixelSize: Math.round((root.materia ? 11 : root.tempo ? 10 : 8) * root.host.textScale)
                        font.bold: true
                    }
                    Text {
                        visible: !root.tempo
                        text: root.checkCounts.passed + " " + root.host.tr("пройдено", "passed")
                        color: themeTokens.mint
                        font.family: themeTokens.text
                        font.pixelSize: Math.round(7.5 * root.host.textScale)
                    }
                    Text {
                        visible: !root.tempo && root.checkCounts.failed > 0
                        text: root.checkCounts.failed + " " + root.host.tr("ошибка", "failed")
                        color: themeTokens.fail
                        font.family: themeTokens.text
                        font.pixelSize: Math.round(7.5 * root.host.textScale)
                    }
                    Text {
                        visible: !root.tempo && root.checkCounts.skipped > 0
                        text: root.checkCounts.skipped + " " + root.host.tr("пропущено", "skipped")
                        color: themeTokens.ink4
                        font.family: themeTokens.text
                        font.pixelSize: Math.round(7.5 * root.host.textScale)
                    }
                    Text {
                        visible: !root.tempo && root.checkCounts.unavailable > 0
                        text: root.checkCounts.unavailable + " " + root.host.tr("недоступно", "unavailable")
                        color: themeTokens.lime
                        font.family: themeTokens.text
                        font.pixelSize: Math.round(7.5 * root.host.textScale)
                    }
                    Item { Layout.fillWidth: true }
                    Text {
                        text: "›"
                        rotation: root.checksExpanded ? 90 : 0
                        color: themeTokens.ink4
                        font.pixelSize: Math.round(10 * root.host.textScale)
                    }
                }
            }

            ColumnLayout {
                objectName: "taskResultChecksDetails"
                visible: root.checksExpanded && root.verificationChecks.length > 0
                Layout.fillWidth: true
                spacing: 2 * root.host.densityScale
                Repeater {
                    model: root.verificationChecks
                    delegate: RowLayout {
                        required property var modelData
                        Layout.fillWidth: true
                        Layout.preferredHeight: (root.tempo ? 28 : 19) * root.host.densityScale
                        spacing: 6 * root.host.densityScale
                        Text {
                            text: modelData.status === "passed" ? "✓"
                                : modelData.status === "failed" ? "×"
                                : modelData.status === "skipped" ? "–" : "•"
                            color: root.checkStatusColor(String(modelData.status || "unavailable"))
                            font.family: themeTokens.mono
                            font.pixelSize: Math.round(8 * root.host.textScale)
                            font.bold: true
                        }
                        Text {
                            text: String(modelData.name || root.host.tr("Проверка", "Verification check"))
                            textFormat: Text.PlainText
                            color: themeTokens.ink3
                            font.family: themeTokens.text
                            font.pixelSize: Math.round((root.tempo ? 10 : 7.5) * root.host.textScale)
                            elide: Text.ElideRight
                            Layout.fillWidth: true
                        }
                        Text {
                            text: root.checkStatusLabel(String(modelData.status || "unavailable"))
                                + (root.tempo && modelData.required === false ? root.host.tr(" · необяз.", " · optional") : "")
                            color: root.checkStatusColor(String(modelData.status || "unavailable"))
                            font.family: themeTokens.text
                            font.pixelSize: Math.round(7 * root.host.textScale)
                        }
                        Text {
                            visible: Number(modelData.elapsed_s) > 0
                            text: Number(modelData.elapsed_s).toFixed(1) + " s"
                            color: themeTokens.ink4
                            font.family: themeTokens.mono
                            font.pixelSize: Math.round(7 * root.host.textScale)
                        }
                    }
                }
            }

            Flow {
                visible: root.reportFiles.length > 0
                Layout.fillWidth: true
                spacing: 5 * root.host.densityScale

                Repeater {
                    model: root.reportFiles
                    delegate: Column {
                        id: fileEntry
                        required property var modelData
                        required property int index
                        readonly property string filePath: String(modelData.path || "")
                        readonly property var preview: modelData.preview || []
                        readonly property bool diffOpen: root.host.expandedActionDetails[
                            root.reportId + ":file:" + String(index)] === true
                        spacing: 3 * root.host.densityScale
                        width: root.tempo ? Math.max(0, root.width - 20 * root.host.densityScale) : Math.min(Math.max(175 * root.host.densityScale,
                            filePath.length * 5.1 * root.host.densityScale + 84 * root.host.densityScale),
                            Math.max(150 * root.host.densityScale, root.width - 24 * root.host.densityScale))

                        RowLayout {
                            width: parent.width
                            spacing: 4 * root.host.densityScale
                            Button {
                                Layout.fillWidth: true
                                Layout.preferredHeight: 28 * root.host.densityScale
                                enabled: fileEntry.preview.length > 0
                                Accessible.name: fileEntry.filePath + root.host.tr(" diff раскрыть", " open diff")
                                onClicked: root.host.toggleActionDetails(
                                    root.reportId, "file:" + String(fileEntry.index))
                                background: Rectangle {
                                    radius: themeTokens.radiusPill
                                    color: parent.hovered ? themeTokens.aquaTint : themeTokens.surface2
                                    border.color: themeTokens.lineSoft
                                }
                                contentItem: RowLayout {
                                    spacing: 5 * root.host.densityScale
                                    FileTypeIcon { path: fileEntry.filePath; size: Math.round(17 * root.host.densityScale) }
                                    Text {
                                        text: fileEntry.filePath
                                        textFormat: Text.PlainText
                                        color: themeTokens.ink2
                                        font.family: themeTokens.mono
                                        font.pixelSize: Math.round(7.7 * root.host.textScale)
                                        elide: Text.ElideMiddle
                                        Layout.fillWidth: true
                                    }
                                    Text {
                                        visible: Number(fileEntry.modelData.added) > 0
                                        text: "+" + Number(fileEntry.modelData.added)
                                        color: themeTokens.mint
                                        font.family: themeTokens.mono
                                        font.pixelSize: Math.round(8 * root.host.textScale)
                                        font.bold: true
                                    }
                                    Text {
                                        visible: Number(fileEntry.modelData.removed) > 0
                                        text: "−" + Number(fileEntry.modelData.removed)
                                        color: themeTokens.fail
                                        font.family: themeTokens.mono
                                        font.pixelSize: Math.round(8 * root.host.textScale)
                                        font.bold: true
                                    }
                                    Text {
                                        visible: fileEntry.preview.length > 0
                                        text: "›"
                                        rotation: fileEntry.diffOpen ? 90 : 0
                                        color: themeTokens.ink4
                                        font.pixelSize: 10
                                    }
                                }
                            }
                            Button {
                                objectName: "taskResultOpenFile_" + String(fileEntry.index)
                                property string artifactPath: fileEntry.filePath
                                Layout.preferredWidth: 28 * root.host.densityScale
                                Layout.preferredHeight: 28 * root.host.densityScale
                                Accessible.name: root.host.tr("Открыть файл в редакторе: ", "Open file in editor: ")
                                    + fileEntry.filePath
                                ToolTip.visible: hovered
                                ToolTip.text: root.host.tr("Открыть в редакторе проекта", "Open in project editor")
                                onClicked: root.host.openProjectFile(fileEntry.filePath)
                                background: Rectangle {
                                    radius: themeTokens.radiusPill
                                    color: parent.hovered ? themeTokens.aquaTint : themeTokens.surface2
                                    border.color: parent.activeFocus ? themeTokens.aqua : parent.hovered ? themeTokens.lineStrong : themeTokens.lineSoft
                                }
                                contentItem: Text {
                                    text: "↗"
                                    color: themeTokens.aquaInk
                                    font.family: themeTokens.text
                                    font.pixelSize: Math.round(10 * root.host.textScale)
                                    horizontalAlignment: Text.AlignHCenter
                                    verticalAlignment: Text.AlignVCenter
                                }
                            }
                        }

                        Column {
                            visible: fileEntry.diffOpen && fileEntry.preview.length > 0
                            width: parent.width
                            spacing: 2 * root.host.densityScale
                            Repeater {
                                model: fileEntry.preview
                                delegate: Rectangle {
                                    required property string modelData
                                    width: parent.width
                                    height: 21 * root.host.densityScale
                                    radius: themeTokens.radiusInner
                                    color: modelData.charAt(0) === "+" ? themeTokens.mintTint : modelData.charAt(0) === "-" ? themeTokens.failTint : themeTokens.surface2
                                    RowLayout {
                                        anchors.fill: parent
                                        anchors.leftMargin: 6 * root.host.densityScale
                                        spacing: 6 * root.host.densityScale
                                        Text {
                                            text: modelData.charAt(0)
                                            color: modelData.charAt(0) === "+" ? themeTokens.mint : modelData.charAt(0) === "-" ? themeTokens.fail : themeTokens.ink3
                                            font.family: themeTokens.mono
                                            font.pixelSize: 9
                                            font.bold: true
                                        }
                                        Text {
                                            text: modelData.slice(1)
                                            textFormat: Text.PlainText
                                            color: themeTokens.ink2
                                            font.family: themeTokens.mono
                                            font.pixelSize: Math.round(7.5 * root.host.textScale)
                                            elide: Text.ElideRight
                                            Layout.fillWidth: true
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }

        }
    }
}
