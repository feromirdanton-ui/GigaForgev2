pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "photonic/materia.js" as Materia

// One header for the overview, conversation and task workspace. Compact
// layouts drop the decorative strip first, never the state or the action.
Item {
    id: root
    required property var host
    required property ThemeTokens tokens
    property string eyebrow: ""
    property string title: ""
    property string subtitle: ""
    property string language: "ru"
    property string phaseLabel: ""
    property string phase: "ready"
    property string actionText: ""
    property real textScale: 1
    property real densityScale: 1
    property bool light: false
    property bool motionEnabled: true
    signal actionRequested()

    readonly property bool compact: width < 820 || host.height < 830
    readonly property bool showCore: width >= 640
    readonly property bool showPhases: width >= 995 && host.height >= 830
    readonly property real inset: Math.round((compact ? 12 : 18) * densityScale)
    readonly property real barHeight: showPhases ? 36 : 0
    // The base plate is a native gradient, not part of the light engine.
    readonly property bool materialEnabled: host.materialDesign === true
    readonly property var material: Materia.surface("overview", 0)
    function mc(c) { return Qt.rgba(c[0], c[1], c[2], c[3]) }

    implicitHeight: Math.max(compact ? 76 : 90, copy.implicitHeight, stateColumn.implicitHeight)
        + 20 + (showPhases ? barHeight + 8 : 0)

    Rectangle {
        anchors.fill: parent
        radius: root.tokens.radius
        border.color: root.materialEnabled ? root.mc(root.material.edge) : root.tokens.line
        gradient: Gradient {
            GradientStop { position: 0; color: root.materialEnabled ? root.mc(root.material.top) : root.tokens.surface2 }
            GradientStop { position: 1; color: root.materialEnabled ? root.mc(root.material.bottom) : root.tokens.surface }
        }
    }

    Item {
        id: topRow
        objectName: "heroTop"
        anchors.fill: parent
        anchors.leftMargin: root.inset
        anchors.rightMargin: root.inset
        anchors.topMargin: 10
        anchors.bottomMargin: 10 + (root.showPhases ? root.barHeight + 8 : 0)

        Column {
            id: copy
            anchors.left: parent.left
            anchors.right: root.showCore ? coreAnchor.left : state.left
            anchors.rightMargin: 12
            anchors.verticalCenter: parent.verticalCenter
            spacing: 3
            Text {
                objectName: "heroEyebrow"
                width: parent.width
                text: root.eyebrow
                textFormat: Text.PlainText
                color: root.tokens.ink3
                font.family: root.tokens.mono
                font.pixelSize: Math.round(9.5 * root.textScale)
                font.letterSpacing: 0.6
                elide: Text.ElideMiddle
            }
            Text {
                objectName: "heroTitle"
                width: parent.width
                text: root.title
                textFormat: Text.PlainText
                color: root.tokens.ink
                font.family: root.tokens.display
                font.pixelSize: Math.round((root.compact ? 18 : 20) * root.textScale)
                font.bold: true
                elide: Text.ElideRight
                maximumLineCount: 1
            }
            Text {
                objectName: "heroSubtitle"
                width: parent.width
                text: root.subtitle
                textFormat: Text.PlainText
                color: root.tokens.ink2
                font.family: root.tokens.text
                font.pixelSize: Math.round(11 * root.textScale)
                wrapMode: Text.Wrap
                maximumLineCount: 2
                elide: Text.ElideRight
            }
        }

        Row {
            id: coreAnchor
            objectName: "heroCoreAnchor"
            visible: root.showCore
            anchors.verticalCenter: parent.verticalCenter
            x: Math.min(state.x - width - 12, Math.round((parent.width - width) / 2))
            spacing: 10
            LivingCore {
                objectName: root.host.activePage === "forge" ? "overviewLivingCore" : "heroCore"
                width: root.compact ? 62 : 82
                height: width
                energy: root.host.organismEnergy
                organismState: root.host.organismState
                accent: root.host.coreAccent
                secondary: root.host.organismSecondary
                active: root.visible
                motionEnabled: root.motionEnabled
                Accessible.name: "GigaCore · " + root.phaseLabel
            }
            Column {
                visible: !root.compact
                anchors.verticalCenter: parent.verticalCenter
                spacing: 2
                Text {
                    objectName: "heroCoreTitle"
                    text: "GigaCore"
                    color: root.tokens.ink
                    font.family: root.tokens.display
                    font.pixelSize: Math.round(14 * root.textScale)
                    font.bold: true
                }
                Text {
                    objectName: "heroCoreSubtitle"
                    text: root.host.tr("Ядро проекта", "Project core")
                    color: root.tokens.ink3
                    font.family: root.tokens.text
                    font.pixelSize: Math.round(10 * root.textScale)
                }
            }
        }

        Item {
            id: state
            objectName: "heroState"
            width: Math.min(parent.width * 0.46, 187 * root.textScale)
            height: stateColumn.implicitHeight
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            Column {
                id: stateColumn
                objectName: "overviewTeamStatus"
                width: parent.width
                spacing: 7
                Text {
                    objectName: "heroStateValue"
                    width: parent.width
                    text: root.phaseLabel
                    textFormat: Text.PlainText
                    color: root.phase === "attention" ? root.tokens.amberInk : root.tokens.ink2
                    font.family: root.tokens.text
                    font.pixelSize: Math.round(11 * root.textScale)
                    horizontalAlignment: Text.AlignHCenter
                    elide: Text.ElideRight
                }
                Button {
                    id: action
                    objectName: "overviewNewTaskButton"
                    text: root.actionText
                    width: parent.width
                    height: root.compact ? 32 : 36
                    Accessible.name: text
                    Accessible.description: root.phaseLabel
                    onClicked: root.actionRequested()
                    Keys.onReturnPressed: click()
                    background: Rectangle {
                        radius: root.tokens.radiusControl
                        color: action.hovered ? root.tokens.primaryDeep : root.tokens.primary
                        border.color: action.visualFocus ? root.tokens.ink : "transparent"
                        border.width: 2
                    }
                    contentItem: Text {
                        text: action.text
                        color: root.tokens.actionInk
                        font.family: root.tokens.text
                        font.pixelSize: Math.round(11 * root.textScale)
                        font.bold: true
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                        elide: Text.ElideRight
                    }
                }
            }
        }
    }
    GfStateBar {
        objectName: "heroStateBar"
        visible: root.showPhases
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.leftMargin: root.inset
        anchors.rightMargin: root.inset
        anchors.bottomMargin: 8
        height: root.barHeight
        tokens: root.tokens
        textScale: Math.min(root.textScale, 1.12)
        language: root.language
        phase: root.phase
    }
}
