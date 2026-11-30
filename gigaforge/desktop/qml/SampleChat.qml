import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// The reference's demo transcript, reproduced as a component.
//
// The reference is not "a chat panel with some blocks in it" -- it is a
// specific composition: a 33px avatar beside a bubble, the user's bubble
// carrying a gradient and a 3px top-left corner while the assistant's carries
// no fill at all, and three nested disclosure blocks whose header is 12px/600
// with a chevron pushed to the right edge.  Every number below is taken from
// the reference's own stylesheet (`.message`, `.avatar`, `.bubble`,
// `.msg-meta`, `.nested`, `.steps`, `.trace`, `.actions`), not eyeballed.
//
// It is shown only while the transcript is empty, so it never stands in for
// real events: as soon as the bridge reports one, the ListView takes over.
Item {
    id: root

    property var tokens
    property real textScale: 1.0
    property real densityScale: 1.0
    property string language: "ru"

    function tr(ru, en) {
        return root.language === "en" ? en : ru
    }

    // `.chat-scroll { padding: 16px 15px 9px }`
    readonly property real padTop: 16 * root.densityScale
    readonly property real padSide: 15 * root.densityScale
    readonly property real padBottom: 9 * root.densityScale

    // `.message { gap: 11px; margin-bottom: 12px }`
    readonly property real msgGap: 11 * root.densityScale
    readonly property real msgGapY: 12 * root.densityScale
    // `.avatar { width: 33px; height: 33px }`
    readonly property real avatarSize: 33 * root.densityScale

    readonly property var demoSteps: [
        tr("Инициализация окружения", "Environment bootstrap"),
        tr("Запуск интерфейса", "Interface launch"),
        tr("Проверка навигации", "Navigation check"),
        tr("Тест чата и агента", "Chat and agent test"),
        tr("Проверка оркестрации", "Orchestration check"),
        tr("Работа с файлами", "File operations")
    ]

    Flickable {
        id: scroll
        anchors.fill: parent
        clip: true
        contentWidth: width
        contentHeight: column.implicitHeight + root.padTop + root.padBottom
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

        ColumnLayout {
            id: column
            x: root.padSide
            y: root.padTop
            width: scroll.width - root.padSide * 2
            spacing: 0

            // ── message 1: the user ────────────────────────────────────────
            RowLayout {
                objectName: "sampleChatUserMessage"
                Layout.fillWidth: true
                Layout.minimumWidth: 0
                Layout.bottomMargin: root.msgGapY
                spacing: root.msgGap

                // `.avatar` -- 33px, 1px line, #17374c fill, #a4d8ec glyph.
                Rectangle {
                    Layout.alignment: Qt.AlignTop
                    Layout.preferredWidth: root.avatarSize
                    Layout.preferredHeight: root.avatarSize
                    radius: width / 2
                    color: "#17374C"
                    border.width: 1
                    border.color: root.tokens ? root.tokens.line : "#28556A"
                    Text {
                        anchors.centerIn: parent
                        text: "\u25CF"
                        color: root.tokens ? root.tokens.avatarInk : "#A4D8EC"
                        font.pixelSize: Math.round(11 * root.textScale)
                    }
                }

                // `.message.user .bubble` -- gradient, 1px #2b5164, and the
                // asymmetric 3px/13px corner that marks the speaker.
                Rectangle {
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0
                    Layout.preferredHeight: userColumn.implicitHeight + 20 * root.densityScale
                    radius: 13 * root.densityScale
                    border.width: 1
                    border.color: "#2B5164"
                    gradient: Gradient {
                        orientation: Gradient.Horizontal
                        GradientStop { position: 0.0; color: "#14394D" }
                        GradientStop { position: 1.0; color: "#0D2532" }
                    }

                    ColumnLayout {
                        id: userColumn
                        anchors.fill: parent
                        anchors.leftMargin: 12 * root.densityScale
                        anchors.rightMargin: 12 * root.densityScale
                        anchors.topMargin: 10 * root.densityScale
                        anchors.bottomMargin: 10 * root.densityScale
                        spacing: 0

                        // `.msg-meta` -- 10px muted, the name 11px accent.
                        Text {
                            Layout.fillWidth: true
                            Layout.minimumWidth: 0
                            textFormat: Text.StyledText
                            text: "<b>" + root.tr("Вы", "You") + "</b> \u00b7 "
                                + root.tr("из референса", "from the reference")
                            color: root.tokens ? root.tokens.ink3 : "#92ADBC"
                            font.family: root.tokens ? root.tokens.text : "sans-serif"
                            font.pixelSize: Math.round(10 * root.textScale)
                            elide: Text.ElideRight
                        }
                        Text {
                            Layout.fillWidth: true
                            Layout.minimumWidth: 0
                            Layout.topMargin: 3 * root.densityScale
                            text: root.tr("Ответь коротко: интерфейсный smoke-test пройден?",
                                          "Answer briefly: did the interface smoke-test pass?")
                            color: root.tokens ? root.tokens.ink : "#E8F4FA"
                            font.family: root.tokens ? root.tokens.text : "sans-serif"
                            font.pixelSize: Math.round(14 * root.textScale)
                            wrapMode: Text.WordWrap
                        }
                    }
                }
            }

            // ── message 2: GigaForge ───────────────────────────────────────
            RowLayout {
                objectName: "sampleChatAiMessage"
                Layout.fillWidth: true
                Layout.minimumWidth: 0
                spacing: root.msgGap

                // `.avatar.ai` -- the reference's radial orb.  QML has no
                // radial gradient, so the same read is built from a dark disc
                // with a teal rim and a soft inner bloom.
                Item {
                    Layout.alignment: Qt.AlignTop
                    Layout.preferredWidth: root.avatarSize
                    Layout.preferredHeight: root.avatarSize
                    Rectangle {
                        anchors.fill: parent
                        radius: width / 2
                        color: "#10232F"
                        border.width: 1
                        border.color: "#2FE8CC"
                    }
                    Rectangle {
                        anchors.centerIn: parent
                        width: parent.width * 0.46
                        height: width
                        radius: width / 2
                        color: "#89FFF4"
                        opacity: 0.85
                    }
                    Rectangle {
                        anchors.centerIn: parent
                        width: parent.width * 0.24
                        height: width
                        radius: width / 2
                        color: "#12B7C6"
                    }
                }

                // `.bubble` for the assistant has NO fill and NO border in the
                // reference -- it is plain text on the panel.  Drawing a card
                // here was the single biggest reason the transcript read as a
                // different design.
                ColumnLayout {
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0
                    spacing: 0

                    Text {
                        Layout.fillWidth: true
                        Layout.minimumWidth: 0
                        textFormat: Text.StyledText
                        text: "<b>GigaForge</b> \u00b7 " + root.tr("демонстрация", "demonstration")
                        color: root.tokens ? root.tokens.ink3 : "#92ADBC"
                        font.family: root.tokens ? root.tokens.text : "sans-serif"
                        font.pixelSize: Math.round(10 * root.textScale)
                        elide: Text.ElideRight
                    }
                    // `.bubble h3 { font-size:16px; letter-spacing:-.018em }`
                    Text {
                        Layout.fillWidth: true
                        Layout.minimumWidth: 0
                        Layout.topMargin: 4 * root.densityScale
                        text: root.tr("Интерфейсный smoke-test", "Interface smoke-test")
                        color: root.tokens ? root.tokens.ink : "#E8F4FA"
                        font.family: root.tokens ? root.tokens.display : "sans-serif"
                        font.pixelSize: Math.round(16 * root.textScale)
                        font.letterSpacing: -0.018 * 16 * root.textScale
                        font.bold: true
                        wrapMode: Text.WordWrap
                    }
                    Text {
                        Layout.fillWidth: true
                        Layout.minimumWidth: 0
                        Layout.topMargin: 6 * root.densityScale
                        Layout.bottomMargin: 9 * root.densityScale
                        text: root.tr("В исходном диалоге модель сообщила об успехе. Отчёт тестов отсутствует — это демонстрация интерфейса.",
                                      "In the source dialogue the model reported success. There is no test report — this is an interface demonstration.")
                        color: root.tokens ? root.tokens.ink3 : "#92ADBC"
                        font.family: root.tokens ? root.tokens.text : "sans-serif"
                        font.pixelSize: Math.round(14 * root.textScale)
                        wrapMode: Text.WordWrap
                    }

                    // ── nested block 1: the plan, open ─────────────────────
                    Rectangle {
                        objectName: "sampleChatPlanBlock"
                        Layout.fillWidth: true
                        Layout.minimumWidth: 0
                        Layout.topMargin: 9 * root.densityScale
                        Layout.preferredHeight: planColumn.implicitHeight
                        radius: 12 * root.densityScale
                        color: "#0B2330"
                        border.width: 1
                        border.color: root.tokens ? root.tokens.line : "#28556A"

                        ColumnLayout {
                            id: planColumn
                            anchors.fill: parent
                            spacing: 0

                            // `.nested summary` -- 9/11 padding, 12px/600,
                            // chevron at the far right, rule under it when open.
                            Item {
                                Layout.fillWidth: true
                                Layout.preferredHeight: 36 * root.densityScale
                                RowLayout {
                                    anchors.fill: parent
                                    anchors.leftMargin: 11 * root.densityScale
                                    anchors.rightMargin: 11 * root.densityScale
                                    spacing: 8 * root.densityScale
                                    Text {
                                        text: "\u2630"
                                        color: root.tokens ? root.tokens.primary : "#33F2D2"
                                        font.pixelSize: Math.round(13 * root.textScale)
                                    }
                                    Text {
                                        Layout.fillWidth: true
                                        Layout.minimumWidth: 0
                                        text: root.tr("План выполнения", "Execution plan")
                                        color: root.tokens ? root.tokens.ink : "#E8F4FA"
                                        font.family: root.tokens ? root.tokens.text : "sans-serif"
                                        font.pixelSize: Math.round(12 * root.textScale)
                                        font.bold: true
                                        elide: Text.ElideRight
                                    }
                                    Text {
                                        Layout.minimumWidth: 0
                                        Layout.maximumWidth: 90 * root.densityScale
                                        text: "\u00b7 " + root.tr("6 демо-этапов", "6 demo stages")
                                        color: root.tokens ? root.tokens.ink3 : "#92ADBC"
                                        font.family: root.tokens ? root.tokens.text : "sans-serif"
                                        font.pixelSize: Math.round(11 * root.textScale)
                                        elide: Text.ElideRight
                                    }
                                    Text {
                                        text: "\u2303"
                                        color: root.tokens ? root.tokens.ink3 : "#92ADBC"
                                        font.pixelSize: Math.round(12 * root.textScale)
                                    }
                                }
                            }
                            Rectangle {
                                Layout.fillWidth: true
                                Layout.preferredHeight: 1
                                color: "#2E4C5A"
                                opacity: 0.55
                            }
                            // `.steps { padding: 8px 13px; gap: 4px; font-size: 12px }`
                            ColumnLayout {
                                Layout.fillWidth: true
                                Layout.minimumWidth: 0
                                Layout.leftMargin: 13 * root.densityScale
                                Layout.rightMargin: 13 * root.densityScale
                                Layout.topMargin: 8 * root.densityScale
                                Layout.bottomMargin: 8 * root.densityScale
                                spacing: 4 * root.densityScale
                                Repeater {
                                    model: root.demoSteps
                                    delegate: RowLayout {
                                        required property int index
                                        required property var modelData
                                        Layout.fillWidth: true
                                        Layout.minimumWidth: 0
                                        spacing: 8 * root.densityScale
                                        // `.stepdot` -- 16px ring, 1px #456271.
                                        Rectangle {
                                            Layout.preferredWidth: 16 * root.densityScale
                                            Layout.preferredHeight: 16 * root.densityScale
                                            radius: width / 2
                                            color: "transparent"
                                            border.width: 1
                                            border.color: "#456271"
                                        }
                                        Text {
                                            Layout.fillWidth: true
                                            Layout.minimumWidth: 0
                                            text: (index + 1) + ". " + modelData
                                            color: root.tokens ? root.tokens.ink3 : "#92ADBC"
                                            font.family: root.tokens ? root.tokens.text : "sans-serif"
                                            font.pixelSize: Math.round(12 * root.textScale)
                                            elide: Text.ElideRight
                                        }
                                    }
                                }
                            }
                        }
                    }

                    // ── nested block 2: the event stream, open ─────────────
                    Rectangle {
                        objectName: "sampleChatTraceBlock"
                        Layout.fillWidth: true
                        Layout.minimumWidth: 0
                        Layout.topMargin: 9 * root.densityScale
                        Layout.preferredHeight: traceColumn.implicitHeight
                        radius: 12 * root.densityScale
                        color: "#0B2330"
                        border.width: 1
                        border.color: root.tokens ? root.tokens.line : "#28556A"

                        ColumnLayout {
                            id: traceColumn
                            anchors.fill: parent
                            spacing: 0
                            Item {
                                Layout.fillWidth: true
                                Layout.preferredHeight: 36 * root.densityScale
                                RowLayout {
                                    anchors.fill: parent
                                    anchors.leftMargin: 11 * root.densityScale
                                    anchors.rightMargin: 11 * root.densityScale
                                    spacing: 8 * root.densityScale
                                    Text {
                                        text: "</>"
                                        color: root.tokens ? root.tokens.primary : "#33F2D2"
                                        font.family: root.tokens ? root.tokens.mono : "monospace"
                                        font.pixelSize: Math.round(11 * root.textScale)
                                    }
                                    Text {
                                        Layout.fillWidth: true
                                        Layout.minimumWidth: 0
                                        text: root.tr("Поток событий", "Event stream")
                                        color: root.tokens ? root.tokens.ink : "#E8F4FA"
                                        font.family: root.tokens ? root.tokens.text : "sans-serif"
                                        font.pixelSize: Math.round(12 * root.textScale)
                                        font.bold: true
                                        elide: Text.ElideRight
                                    }
                                    Text {
                                        Layout.minimumWidth: 0
                                        Layout.maximumWidth: 80 * root.densityScale
                                        text: "\u00b7 " + root.tr("локальный", "local")
                                        color: root.tokens ? root.tokens.ink3 : "#92ADBC"
                                        font.family: root.tokens ? root.tokens.text : "sans-serif"
                                        font.pixelSize: Math.round(11 * root.textScale)
                                        elide: Text.ElideRight
                                    }
                                    Text {
                                        text: "\u2303"
                                        color: root.tokens ? root.tokens.ink3 : "#92ADBC"
                                        font.pixelSize: Math.round(12 * root.textScale)
                                    }
                                }
                            }
                            Rectangle {
                                Layout.fillWidth: true
                                Layout.preferredHeight: 1
                                color: "#2E4C5A"
                                opacity: 0.55
                            }
                            // `.trace` -- 11px/1.7 monospace, #a9c2ce.  The
                            // reference's own trace is empty at rest and prints
                            // exactly this line.
                            Text {
                                Layout.fillWidth: true
                                Layout.minimumWidth: 0
                                Layout.leftMargin: 12 * root.densityScale
                                Layout.rightMargin: 12 * root.densityScale
                                Layout.topMargin: 8 * root.densityScale
                                Layout.bottomMargin: 8 * root.densityScale
                                text: root.tr("Нет событий", "No events")
                                color: root.tokens ? root.tokens.traceInk : "#A9C2CE"
                                font.family: root.tokens ? root.tokens.mono : "monospace"
                                font.pixelSize: Math.round(11 * root.textScale)
                                wrapMode: Text.WordWrap
                            }
                        }
                    }

                    // ── nested block 3: artefacts, collapsed ───────────────
                    Rectangle {
                        objectName: "sampleChatArtefactsBlock"
                        Layout.fillWidth: true
                        Layout.minimumWidth: 0
                        Layout.topMargin: 9 * root.densityScale
                        Layout.preferredHeight: 36 * root.densityScale
                        radius: 12 * root.densityScale
                        color: "#0B2330"
                        border.width: 1
                        border.color: root.tokens ? root.tokens.line : "#28556A"
                        RowLayout {
                            anchors.fill: parent
                            anchors.leftMargin: 11 * root.densityScale
                            anchors.rightMargin: 11 * root.densityScale
                            spacing: 8 * root.densityScale
                            Text {
                                text: "\u25A4"
                                color: root.tokens ? root.tokens.primary : "#33F2D2"
                                font.pixelSize: Math.round(12 * root.textScale)
                            }
                            Text {
                                Layout.fillWidth: true
                                Layout.minimumWidth: 0
                                text: root.tr("Результаты и артефакты", "Results and artefacts")
                                color: root.tokens ? root.tokens.ink : "#E8F4FA"
                                font.family: root.tokens ? root.tokens.text : "sans-serif"
                                font.pixelSize: Math.round(12 * root.textScale)
                                font.bold: true
                                elide: Text.ElideRight
                            }
                            Text {
                                text: "\u2304"
                                color: root.tokens ? root.tokens.ink3 : "#92ADBC"
                                font.pixelSize: Math.round(12 * root.textScale)
                            }
                        }
                    }

                    // `.actions { gap:5px; margin:8px 0 0 }`
                    RowLayout {
                        Layout.fillWidth: true
                        Layout.minimumWidth: 0
                        Layout.topMargin: 8 * root.densityScale
                        spacing: 5 * root.densityScale
                        Rectangle {
                            Layout.preferredWidth: 28 * root.densityScale
                            Layout.preferredHeight: 27 * root.densityScale
                            radius: 9 * root.densityScale
                            color: "transparent"
                            Text {
                                anchors.centerIn: parent
                                text: "\u29C9"
                                color: root.tokens ? root.tokens.ink3 : "#92ADBC"
                                font.pixelSize: Math.round(12 * root.textScale)
                            }
                        }
                        Text {
                            Layout.fillWidth: true
                            Layout.minimumWidth: 0
                            text: root.tr("Данные демонстрационного сценария", "Demo scenario data")
                            color: root.tokens ? root.tokens.ink3 : "#92ADBC"
                            font.family: root.tokens ? root.tokens.text : "sans-serif"
                            font.pixelSize: Math.round(11 * root.textScale)
                            elide: Text.ElideRight
                        }
                    }
                }
            }
        }
    }
}
