import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// The reference's ``.hero`` band, reproduced from its stylesheet:
//
//   .hero            grid-template-rows: minmax(0,1fr) 43px
//                    padding: 8px 12px 9px
//   .hero .hero-top  grid-template-columns: 1fr 180px 1fr; gap 9px;
//                    align-items: center
//   .hero-copy       padding 3px 10px; align-self start; margin-top 4px;
//                    max-width 300px
//   .hero-copy h1    font-size 20px; letter-spacing -.035em; line-height 1.15
//   .core-anchor     height 113px; align-items flex-end; justify-content center
//   .core-label      padding 4px 15px 3px; b 19px; small 10px
//   .hero-state      width min(100%,200px); padding 9px; radius 12px
//   .statebar        gap 5px; buttons flex:1, radius 30, 11px, padding 8px 6px
//
// This is laid out with anchors rather than nested Row/ColumnLayouts.  A
// ``RowLayout`` with ``Layout.fillHeight`` and no ``Layout.preferredHeight``
// collapses to zero height inside a ``ColumnLayout`` -- measured, not guessed:
// the band came back 656x106 instead of 1314x106, the core sat at y=32 (above
// the band, clipped) and the state card was 0px wide.  Anchors express the
// same three-column grid without that failure mode.
Item {
    id: root

    property var tokens
    property real textScale: 1.0
    property real densityScale: 1.0
    property string language: "ru"
    property string eyebrow: ""
    property string title: ""
    property string micro: ""

    // The state card's select shows the CURRENT phase name, exactly as the
    // reference's ``#stateSelect`` does.  It is read from the band rather than
    // duplicated, so the card and the band can never disagree.
    property string phaseLabel: ""

    // The reference's hero breakpoints, from its media queries:
    //   <=1370  hero-top 1fr 142px 1fr, h1 18px, copy padding 5px
    //   <=1120  micro hidden
    //   <=900   hero-top 1fr 120px 1fr, core anchor 92px, h1 17px
    //   <=660   hero-top 1fr 105px, hero-state hidden, h1 15px
    readonly property bool narrow: width <= 900
    readonly property bool tiny: width <= 660
    readonly property bool medium: width <= 1120
    readonly property real coreColumn: tiny ? 105 : narrow ? 120 : medium ? 142 : 180
    readonly property real coreSize: tiny ? 79 : narrow ? 92 : 113
    readonly property real titleSize: tiny ? 15 : narrow ? 17 : medium ? 18 : 20
    readonly property real padH: 12 * densityScale
    readonly property real padTop: 8 * densityScale
    readonly property real padBottom: 9 * densityScale
    readonly property real barHeight: 43 * densityScale

    // ``.hero`` is a surface with its own gradient: no border, no shadow.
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

    // ── row 1: copy · core · state ────────────────────────────────────────
    Item {
        id: heroTop
        objectName: "heroTop"
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.bottom: stateBar.top
        anchors.leftMargin: root.padH
        anchors.rightMargin: root.padH
        anchors.topMargin: root.padTop

        // 1fr -- the copy column, capped at 300px like ``.hero-copy``.
        Column {
            id: heroCopy
            objectName: "heroCopy"
            anchors.left: parent.left
            anchors.top: parent.top
            anchors.topMargin: 4 * root.densityScale
            width: Math.min(300 * root.densityScale, parent.width * 0.42)
            spacing: 0

            Text {
                objectName: "heroEyebrow"
                width: parent.width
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
                width: parent.width
                topPadding: 2 * root.densityScale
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
                width: Math.min(200 * root.densityScale, parent.width)
                topPadding: 4 * root.densityScale
                text: root.micro
                color: root.tokens ? root.tokens.ink4 : "#7C99AB"
                font.family: root.tokens ? root.tokens.text : "Segoe UI"
                font.pixelSize: Math.round(11 * root.textScale)
                // The reference's micro is 200px wide and WRAPS: "GigaForge-main
                // · локальная" then "демонстрация" on a second line.  Eliding it
                // to one line shortened the copy column by 14px and made the
                // band read as a single-line caption.
                wrapMode: Text.WordWrap
                maximumLineCount: 2
                elide: Text.ElideRight
            }
        }

        // 180px -- the core anchor, ``align-items: flex-end``.
        Item {
            id: coreAnchor
            objectName: "heroCoreAnchor"
            width: root.coreColumn * root.densityScale
            height: Math.min(113 * root.densityScale, parent.height)
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: parent.bottom

            // ``.core-anchor`` is 113px tall and the orb is drawn *inside* it,
            // centred, with the label overlapping its bottom edge.  Anchoring
            // the orb above the label instead pushed it 35px above the band
            // (measured y=17 against a band starting at 52) where it was
            // clipped away entirely.
            LivingCore {
                objectName: "heroCore"
                width: Math.min(root.coreSize * root.densityScale, parent.height)
                height: width
                anchors.horizontalCenter: parent.horizontalCenter
                anchors.verticalCenter: parent.verticalCenter
                energy: bridge && bridge.running
                    ? 0.66 + Math.min(0.3, Number(bridge.progressPercent || 0) / 350)
                    : 0.14
                accent: root.tokens ? root.tokens.aqua : "#75A5FF"
                secondary: root.tokens ? root.tokens.cobalt : "#75A5FF"
                active: bridge ? bridge.motionEnabled : true
                motionEnabled: bridge ? bridge.motionEnabled : true
            }

            Column {
                id: coreLabel
                anchors.horizontalCenter: parent.horizontalCenter
                anchors.bottom: parent.bottom
                spacing: 0
                Text {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: "GigaCore"
                    color: root.tokens ? root.tokens.ink : "#E8F4FA"
                    font.family: root.tokens ? root.tokens.display : "Segoe UI"
                    font.pixelSize: Math.round(19 * root.textScale)
                    font.bold: true
                    font.letterSpacing: -0.6
                }
                Text {
                    anchors.horizontalCenter: parent.horizontalCenter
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
            width: Math.min(200 * root.densityScale, parent.width * 0.3)
            height: stateColumn.implicitHeight + 18 * root.densityScale
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            radius: 12 * root.densityScale
            color: root.tokens && root.tokens.light ? "#F2F7FBFD" : "#D9071824"
            border.width: 1
            border.color: root.tokens ? root.tokens.lineSoft : "#1C414C"

            Column {
                id: stateColumn
                anchors.fill: parent
                anchors.margins: 9 * root.densityScale
                spacing: 5 * root.densityScale

                Text {
                    width: parent.width
                    // `.hero-state .eyebrow` reads "Состояние · демо" in the
                    // reference -- the card names the DEMO state, not a live
                    // connection, because the band below it is a demo
                    // selector.
                    text: root.language === "en" ? "State · demo" : "Состояние · демо"
                    color: root.tokens ? root.tokens.ink4 : "#7C99AB"
                    font.family: root.tokens ? root.tokens.mono : "monospace"
                    font.pixelSize: Math.round(9 * root.textScale)
                    font.letterSpacing: 1.2
                    font.capitalization: Font.AllUppercase
                    elide: Text.ElideRight
                }
                // `.hero-state select` -- the reference's card holds a SELECT
                // whose value is the current phase name, not a status string.
                // A plain label here read as a different control entirely.
                Rectangle {
                    objectName: "heroStateSelect"
                    width: parent.width
                    height: 26 * root.densityScale
                    radius: 7 * root.densityScale
                    color: root.tokens && root.tokens.light ? "#FFFFFF" : "#0B1E2A"
                    border.width: 1
                    border.color: root.tokens ? root.tokens.line : "#28556A"
                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 8 * root.densityScale
                        anchors.rightMargin: 6 * root.densityScale
                        spacing: 4
                        Text {
                            objectName: "heroStateValue"
                            Layout.fillWidth: true
                            Layout.minimumWidth: 0
                            text: root.phaseLabel
                            color: root.tokens ? root.tokens.ink : "#E8F4FA"
                            font.family: root.tokens ? root.tokens.text : "Segoe UI"
                            font.pixelSize: Math.round(11 * root.textScale)
                            elide: Text.ElideRight
                        }
                        Text {
                            text: "\u25BE"
                            color: root.tokens ? root.tokens.ink3 : "#92ADBC"
                            font.pixelSize: Math.round(9 * root.textScale)
                        }
                    }
                }
            }
        }
    }

    // ── row 2: the seven-phase state bar, 43px ─────────────────────────────
    GfStateBar {
        id: stateBar
        objectName: "heroStateBar"
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.leftMargin: root.padH
        anchors.rightMargin: root.padH
        anchors.bottomMargin: root.padBottom
        height: root.barHeight
        tokens: root.tokens
        textScale: root.textScale
        language: root.language
    }
}
