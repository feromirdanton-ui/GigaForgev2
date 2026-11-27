import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Rectangle {
    id: root
    property var host
    readonly property color ink: root.host.ink
    readonly property color inkSoft: root.host.inkSoft
    readonly property color ocean: root.host.ocean
    readonly property color mint: root.host.mint
        objectName: "contextPane"

    ThemeTokens {
        id: themeTokens
        themeName: bridge.appearanceTheme
        light: bridge.isLightTheme
        compact: bridge.density === "compact"
        motion: bridge.motionEnabled
    }
    visible: root.host.contextVisible && root.host.width >= 1120
    SplitView.minimumWidth: root.host.width < 1320 ? 260 : 300
    SplitView.preferredWidth: root.host.width < 1320
        ? Math.max(280, Math.min(300, bridge.contextPanelWidth))
        : Math.max(320, bridge.contextPanelWidth)
    SplitView.maximumWidth: 400
    SplitView.fillHeight: true
    color: themeTokens.plate
    border.color: themeTokens.lineStrong
    border.width: 1
    radius: themeTokens.radius
    gradient: Gradient {
        GradientStop { position: 0.0; color: themeTokens.surface2 }
        GradientStop { position: 1.0; color: themeTokens.surface }
    }

    Rectangle {
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.margins: 1
        height: 1
        color: themeTokens.glassHighlight
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 14
        spacing: 12 * root.host.densityScale

        RowLayout {
            Layout.fillWidth: true
            Text {
                text: root.host.tr("ЖИВОЙ КОНТЕКСТ", "LIVE CONTEXT")
                color: themeTokens.ink
                font.family: themeTokens.mono
                font.pixelSize: Math.round(10 * root.host.textScale)
                font.letterSpacing: 1.4
                font.capitalization: Font.AllUppercase
            }
            Item { Layout.fillWidth: true }
            Rectangle {
                width: 5
                height: 5
                radius: 3
                color: bridge.running ? themeTokens.ember : themeTokens.verified
            }
        }

        ColumnLayout {
            Layout.fillWidth: true
            spacing: 5 * root.host.densityScale
            Text {
                text: root.host.contextTaskTitle
                color: themeTokens.mist
                font.family: themeTokens.display
                font.pixelSize: Math.round(10 * root.host.textScale)
                font.bold: true
                font.letterSpacing: 1.4
                font.capitalization: Font.AllUppercase
            }
            Text {
                text: root.host.contextTaskText
                color: themeTokens.ink
                font.pixelSize: Math.round(12.5 * root.host.textScale)
                wrapMode: Text.WordWrap
                maximumLineCount: 4
                elide: Text.ElideRight
                Layout.fillWidth: true
            }
            Text {
                text: root.host.contextTaskStatus
                color: themeTokens.ink3
                font.pixelSize: Math.round(10.5 * root.host.textScale)
                wrapMode: Text.WordWrap
                Layout.fillWidth: true
            }
        }

        ColumnLayout {
            Layout.fillWidth: true
            spacing: 5 * root.host.densityScale
            Rectangle {
                Layout.fillWidth: true
                height: 3
                radius: 1
                color: themeTokens.surface3
                Rectangle {
                    objectName: "contextProgressFill"
                    height: 3
                    radius: 1
                    width: parent.width * root.host.displayProgressPercent / 100
                    color: root.host.displayProgressPercent >= 100 ? themeTokens.mint : themeTokens.aqua
                }
            }
            RowLayout {
                Layout.fillWidth: true
                Text {
                    text: root.host.displayProgress
                    color: themeTokens.graphite
                    font.family: themeTokens.mono
                    font.pixelSize: Math.round(9.5 * root.host.textScale)
                }
                Item { Layout.fillWidth: true }
                Text {
                    text: root.host.displayRunStatus
                    color: themeTokens.mist
                    font.family: themeTokens.mono
                    font.pixelSize: Math.round(9.5 * root.host.textScale)
                    elide: Text.ElideRight
                    Layout.maximumWidth: 140
                }
            }
        }

        ColumnLayout {
            Layout.fillWidth: true
            spacing: 6 * root.host.densityScale
            Text {
                text: root.host.tr("КОНТЕКСТ", "CONTEXT")
                color: themeTokens.mist
                font.family: themeTokens.mono
                font.pixelSize: Math.round(9.5 * root.host.textScale)
                font.letterSpacing: 1.2
            }
            Flow {
                Layout.fillWidth: true
                Layout.preferredHeight: implicitHeight
                spacing: 6 * root.host.densityScale
                Repeater {
                    model: [
                        { value: bridge ? bridge.projectName : "", tint: themeTokens.surface3, accent: themeTokens.graphite },
                        { value: bridge ? bridge.modelName : "", tint: themeTokens.aquaTint, accent: themeTokens.aqua },
                        { value: bridge ? String(bridge.mode || "").toUpperCase() : "", tint: themeTokens.mintTint, accent: themeTokens.mint }
                    ]
                    delegate: Rectangle {
                        required property var modelData
                        width: contextChipLabel.implicitWidth + 28
                        height: 23
                        radius: themeTokens.radiusPill
                        color: modelData.tint
                        border.color: themeTokens.line
                        border.width: 1
                        Row {
                            anchors.fill: parent
                            anchors.leftMargin: 8
                            anchors.rightMargin: 8
                            spacing: 5
                            Rectangle {
                                width: 5
                                height: 5
                                radius: 3
                                anchors.verticalCenter: parent.verticalCenter
                                color: modelData.accent
                            }
                            Text {
                                id: contextChipLabel
                                text: modelData.value
                                color: themeTokens.ink2
                                font.family: themeTokens.mono
                                font.pixelSize: Math.round(9 * root.host.textScale)
                                anchors.verticalCenter: parent.verticalCenter
                            }
                        }
                    }
                }
            }
        }

        ColumnLayout {
            Layout.fillWidth: true
            spacing: 5 * root.host.densityScale
            RowLayout {
                Layout.fillWidth: true
                Text {
                    text: root.host.tr("РАСХОД / ЛИМИТ", "USAGE / LIMIT")
                    color: themeTokens.mist
                    font.family: themeTokens.mono
                    font.pixelSize: Math.round(9.5 * root.host.textScale)
                    font.letterSpacing: 1.2
                }
                Item { Layout.fillWidth: true }
                Text {
                    text: {
                        const used = root.host.contextRunTokens
                        const cap = root.host.contextTaskBudget
                        const usedText = root.host.formatCount(used)
                        return cap > 0
                            ? usedText + " / " + root.host.formatCount(cap)
                            : (used > 0 ? usedText + root.host.tr(" токенов", " tokens") : root.host.tr("Без лимита", "Unlimited"))
                    }
                    color: themeTokens.ink2
                    font.family: themeTokens.mono
                    font.pixelSize: Math.round(9.5 * root.host.textScale)
                }
            }
            Rectangle {
                visible: root.host.contextTaskBudget > 0
                Layout.fillWidth: true
                height: 5
                radius: 3
                color: themeTokens.lineSoft
                Rectangle {
                    width: parent.width * Math.min(
                        1,
                        root.host.contextRunTokens / Math.max(1, root.host.contextTaskBudget)
                    )
                    height: parent.height
                    radius: parent.radius
                    color: root.host.contextRunTokens >= root.host.contextTaskBudget
                        ? themeTokens.amber : themeTokens.mint
                }
            }
            Text {
                text: root.host.tr(
                    "Токены последнего прогона · лимит из настроек",
                    "Last-run tokens · limit from settings"
                )
                color: themeTokens.ink3
                font.family: themeTokens.text
                font.pixelSize: Math.round(9.5 * root.host.textScale)
                wrapMode: Text.WordWrap
                Layout.fillWidth: true
            }
        }

        Rectangle {
            Layout.fillWidth: true
            height: 1
            color: themeTokens.rule
        }

        ColumnLayout {
            Layout.fillWidth: true
            spacing: 2 * root.host.densityScale
            RowLayout {
                Layout.fillWidth: true
                Layout.bottomMargin: 4 * root.host.densityScale
                Text {
                    text: root.host.contextActivityTitle
                    color: themeTokens.mist
                    font.family: themeTokens.display
                    font.pixelSize: Math.round(10 * root.host.textScale)
                    font.bold: true
                    font.letterSpacing: 1.4
                    font.capitalization: Font.AllUppercase
                }
                Item { Layout.fillWidth: true }
                Text {
                    text: contextEvents.count
                    color: themeTokens.mist
                    font.family: themeTokens.mono
                    font.pixelSize: Math.round(9.5 * root.host.textScale)
                }
            }
            Repeater {
                id: contextEvents
                model: root.host.recentActivity.slice(
                    0, root.host.height < 820 || root.width < 320 ? 6 : 8
                )
                delegate: Item {
                    required property var modelData
                    Layout.fillWidth: true
                    Layout.preferredHeight: root.host.height < 820 || root.width < 320 ? 38 : 46
                    Rectangle {
                        anchors.left: parent.left
                        anchors.right: parent.right
                        anchors.bottom: parent.bottom
                        height: 1
                        color: themeTokens.rule
                    }
                    RowLayout {
                        anchors.fill: parent
                        spacing: 9 * root.host.densityScale
                        Rectangle {
                            width: 7
                            height: 7
                            radius: 4
                            color: modelData.kind === "error" ? themeTokens.fail
                                 : modelData.kind === "tool" ? themeTokens.ember : themeTokens.verified
                        }
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 1 * root.host.densityScale
                            Text {
                                text: {
                                    const data = modelData.data || {}
                                    return String(data.node || data.name
                                        || (modelData.kind === "error" ? root.host.tr("Ошибка", "Error")
                                        : modelData.kind === "tool" ? root.host.tr("Инструмент", "Tool")
                                        : root.host.tr("Этап", "Stage")))
                                }
                                color: modelData.kind === "error" ? themeTokens.fail : themeTokens.ink
                                font.family: themeTokens.text
                                font.pixelSize: Math.round(11 * root.host.textScale)
                                font.bold: true
                                elide: Text.ElideRight
                                Layout.fillWidth: true
                            }
                            Text {
                                text: {
                                    const data = modelData.data || {}
                                    return String(data.summary || modelData.text
                                        || data.status || data.event || "")
                                }
                                color: themeTokens.graphite
                                font.family: themeTokens.text
                                font.pixelSize: Math.round(9.5 * root.host.textScale)
                                elide: Text.ElideRight
                                Layout.fillWidth: true
                            }
                        }
                    }
                }
            }
            Text {
                visible: contextEvents.count === 0
                text: bridge.running
                    ? root.host.tr("Подготовка задачи и контекста…", "Preparing the task and context…")
                    : root.host.tr("События выполнения появятся здесь.", "Execution events will appear here.")
                color: themeTokens.graphite
                font.family: themeTokens.text
                font.pixelSize: Math.round(10.5 * root.host.textScale)
                wrapMode: Text.WordWrap
                Layout.fillWidth: true
                Layout.topMargin: 6 * root.host.densityScale
            }
        }

        Item { Layout.fillHeight: true }
    }
}
