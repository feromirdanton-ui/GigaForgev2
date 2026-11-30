import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// The reference's ``.hero``: a 166px band above the workspace, split into
// ``minmax(0,1fr) 43px`` rows -- the copy/core/state row, then the seven-phase
// state bar.
//
// Every number here is taken from the reference stylesheet rather than chosen:
//   .hero            padding 8px 12px 9px, rows 1fr / 43px
//   .hero .hero-top  grid-template-columns 1fr 180px 1fr, gap 9px
//   .hero-copy       padding 3px 10px, max-width 300px
//   .hero-copy h1    font-size 20px, letter-spacing -.035em
//   .core-anchor     height 113px, align-items flex-end
//   .hero-state      width min(100%,200px), padding 9px, radius 12px
//   .statebar button radius 30px, font-size 11px, padding 8px 6px
//
// The band is a *view*: it reads the bridge and the state bar, and owns no
// state of its own, so it cannot disagree with the core.
Item {
    id: root

    property var tokens
    property real textScale: 1.0
    property real densityScale: 1.0
    property string language: "ru"
    property string eyebrow: ""
    property string title: ""
    property string micro: ""

    // The reference's hero breakpoints, from its media queries:
    //   <=1370  hero-top 1fr 142px 1fr, h1 18px, copy padding 5px
    //   <=1120  micro hidden, core anchor 142px
    //   <=900   hero-top 1fr 120px 1fr, core anchor 92px, h1 17px
    //   <=660   hero-top 1fr 105px, hero-state hidden, h1 15px
    readonly property real available: width
    readonly property bool narrow: available <= 900
    readonly property bool tiny: available <= 660
    readonly property bool medium: available <= 1120
    readonly property real coreColumn: tiny ? 105 : narrow ? 120 : medium ? 142 : 180
    readonly property real coreSize: tiny ? 79 : narrow ? 92 : 94
    readonly property real titleSize: tiny ? 15 : narrow ? 17 : medium ? 18 : 20

    // The reference's ``.hero`` is a surface with its own gradient, not a
    // GlassCard: it has no border and no shadow, and it sits flush inside the
    // workspace column.
    Rectangle {
        anchors.fill: parent
        radius: root.tokens ? root.tokens.radius : 20
        border.width: 1
        border.color: root.tokens ? root.tokens.line : "#28556A"
        gradient: Gradient {
            GradientStop {
                position: 0.0
                color: root.tokens && root.tokens.symbioticTheme
                    ? "#0A2034A0" : (root.tokens ? root.tokens.surface2 : "#0A2034")
            }
            GradientStop {
                position: 1.0
                color: root.tokens && root.tokens.symbioticTheme
                    ? "#06111BAF" : (root.tokens ? root.tokens.surface : "#06111B")
            }
        }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.leftMargin: 12 * root.densityScale
        anchors.rightMargin: 12 * root.densityScale
        anchors.topMargin: 8 * root.densityScale
        anchors.bottomMargin: 9 * root.densityScale
        spacing: 0

        // ── row 1: copy · core · state ────────────────────────────────────
        RowLayout {
            objectName: "heroTop"
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.minimumHeight: 0
            spacing: 9 * root.densityScale

            // 1fr -- the copy column.  ``max-width: 300px`` in the reference,
            // and the h1 is 20px, not the 29px the page heading used.
            ColumnLayout {
                objectName: "heroCopy"
                Layout.fillWidth: true
                Layout.minimumWidth: 0
                Layout.preferredWidth: 0
                Layout.alignment: Qt.AlignTop
                Layout.topMargin: 4 * root.densityScale
                spacing: 0

                Text {
                    objectName: "heroEyebrow"
                    Layout.minimumWidth: 0
                    Layout.maximumWidth: 300 * root.densityScale
                    text: root.eyebrow
                    color: root.tokens ? root.tokens.ink3 : "#92ADBC"
                    font.family: root.tokens ? root.tokens.mono : "monospace"
                    font.pixelSize: Math.round(10 * root.textScale)
                    font.letterSpacing: 1.4
                    font.capitalization: Font.AllUppercase
                    elide: Text.ElideRight
                }
                Text {
                    objectName: "heroTitle"
                    Layout.minimumWidth: 0
                    Layout.maximumWidth: 300 * root.densityScale
                    Layout.topMargin: 2 * root.densityScale
                    text: root.title
                    color: root.tokens ? root.tokens.ink : "#E8F4FA"
                    font.family: root.tokens ? root.tokens.display : "Segoe UI"
                    font.pixelSize: Math.round(root.titleSize * root.textScale)
                    font.bold: true
                    font.letterSpacing: -0.7
                    wrapMode: Text.WordWrap
                    maximumLineCount: 2
                    elide: Text.ElideRight
                }
                Text {
                    objectName: "heroMicro"
                    // `.hero-copy .micro` is hidden below 1120px.
                    visible: !root.medium
                    Layout.minimumWidth: 0
                    Layout.maximumWidth: 200 * root.densityScale
                    Layout.topMargin: 4 * root.densityScale
                    text: root.micro
                    color: root.tokens ? root.tokens.ink4 : "#7C99AB"
                    font.family: root.tokens ? root.tokens.text : "Segoe UI"
                    font.pixelSize: Math.round(11 * root.textScale)
                    elide: Text.ElideRight
                }
            }

            // 180px -- the core anchor.  ``align-items: flex-end`` puts the
            // orb's bottom on the row's baseline, with the label under it.
            Item {
                objectName: "heroCoreAnchor"
                Layout.preferredWidth: root.coreColumn * root.densityScale
                Layout.fillHeight: true
                Layout.minimumHeight: 0

                Item {
                    objectName: "heroCore"
                    width: root.coreSize * root.densityScale
                    height: root.coreSize * root.densityScale
                    anchors.horizontalCenter: parent.horizontalCenter
                    anchors.bottom: coreLabel.top
                    anchors.bottomMargin: -6 * root.densityScale

                    LivingCore {
                        anchors.fill: parent
                        energy: bridge && bridge.running
                            ? 0.66 + Math.min(0.3, Number(bridge.progressPercent || 0) / 350)
                            : 0.14
                        accent: root.tokens ? root.tokens.aqua : "#75A5FF"
                        secondary: root.tokens ? root.tokens.cobalt : "#75A5FF"
                        active: bridge ? bridge.motionEnabled : true
                        motionEnabled: bridge ? bridge.motionEnabled : true
                    }
                }

                ColumnLayout {
                    id: coreLabel
                    anchors.horizontalCenter: parent.horizontalCenter
                    anchors.bottom: parent.bottom
                    spacing: 0
                    Text {
                        Layout.alignment: Qt.AlignHCenter
                        text: "GigaCore"
                        color: root.tokens ? root.tokens.ink : "#E8F4FA"
                        font.family: root.tokens ? root.tokens.display : "Segoe UI"
                        font.pixelSize: Math.round(19 * root.textScale)
                        font.bold: true
                        font.letterSpacing: -0.6
                    }
                    Text {
                        Layout.alignment: Qt.AlignHCenter
                        text: root.language === "en" ? "Living core" : "Живое ядро"
                        color: root.tokens ? root.tokens.ink4 : "#7C99AB"
                        font.family: root.tokens ? root.tokens.text : "Segoe UI"
                        font.pixelSize: Math.round(10 * root.textScale)
                    }
                }
            }

            // 1fr -- the state card, right-aligned, 200px wide.
            Rectangle {
                objectName: "heroState"
                // `.hero-state` is `display:none` below 660px.
                visible: !root.tiny
                Layout.preferredWidth: Math.min(200 * root.densityScale, root.width * 0.3)
                Layout.maximumWidth: 200 * root.densityScale
                Layout.alignment: Qt.AlignRight | Qt.AlignVCenter
                Layout.minimumWidth: 0
                implicitHeight: stateColumn.implicitHeight + 18 * root.densityScale
                radius: 12 * root.densityScale
                color: root.tokens && root.tokens.light ? "#F2F7FBFD" : "#D9071824"
                border.width: 1
                border.color: root.tokens ? root.tokens.lineSoft : "#1C414C"

                ColumnLayout {
                    id: stateColumn
                    anchors.fill: parent
                    anchors.margins: 9 * root.densityScale
                    spacing: 5 * root.densityScale

                    Text {
                        Layout.minimumWidth: 0
                        Layout.fillWidth: true
                        text: root.language === "en" ? "State · live" : "Состояние · живое"
                        color: root.tokens ? root.tokens.ink4 : "#7C99AB"
                        font.family: root.tokens ? root.tokens.mono : "monospace"
                        font.pixelSize: Math.round(9 * root.textScale)
                        font.letterSpacing: 1.2
                        font.capitalization: Font.AllUppercase
                        elide: Text.ElideRight
                    }
                    Text {
                        objectName: "heroStateValue"
                        Layout.minimumWidth: 0
                        Layout.fillWidth: true
                        text: bridge ? bridge.statusText : ""
                        color: root.tokens ? root.tokens.ink : "#E8F4FA"
                        font.family: root.tokens ? root.tokens.text : "Segoe UI"
                        font.pixelSize: Math.round(11 * root.textScale)
                        font.bold: true
                        elide: Text.ElideRight
                    }
                }
            }
        }

        // ── row 2: the seven-phase state bar, 43px ────────────────────────
        GfStateBar {
            objectName: "heroStateBar"
            Layout.fillWidth: true
            Layout.minimumWidth: 0
            Layout.preferredHeight: 43 * root.densityScale
            Layout.minimumHeight: 43 * root.densityScale
            Layout.maximumHeight: 43 * root.densityScale
            tokens: root.tokens
            textScale: root.textScale
            language: root.language
        }
    }
}
