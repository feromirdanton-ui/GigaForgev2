import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// The reference's ``.orchestration`` panel: the right half of ``.mainarea``.
//
//   .orchestration   flex column, gradient #071e2bd9 -> #06121c93
//   .section-head    padding 11px 14px, min-height 46, h2 13px
//   .graph-tabs      width min(88%,250px), margin 8px 13px
//   .graph-area      flex 1, isolation isolate
//   .graph-core      94x94, left 50% top 49%
//   .graph-node      126px wide, min-height 47, radius 30, icon 30
//   .graph-foot      margin 7px 11px 11px, padding 9px 10px, radius 11, 11px
//
// The nodes are laid out on an ellipse around the core rather than at the
// reference's hand-placed coordinates: the reference hard-codes a demo
// topology, while this panel has to show whatever agents the bridge reports.
// The *shape* of a node (126x47, radius 30, 30px icon, name + role, status
// dot) is what carries the design, and that is matched exactly.
Item {
    id: root

    property var tokens
    property real textScale: 1.0
    property real densityScale: 1.0
    property string language: "ru"

    readonly property var agents: bridge ? bridge.agents : []
    readonly property int nodeCount: Math.min(6, agents.length)
    property int selectedNode: 0
    property int activeTab: 0

    function nodeColor(index) {
        if (!root.tokens) return "#75A5FF"
        var palette = [root.tokens.aqua, root.tokens.mint,
                       root.tokens.lilac, root.tokens.amber,
                       root.tokens.cobalt, root.tokens.primary]
        return palette[index % palette.length]
    }

    Rectangle {
        anchors.fill: parent
        radius: root.tokens ? root.tokens.radius : 20
        border.width: 1
        border.color: root.tokens ? root.tokens.line : "#28556A"
        gradient: Gradient {
            GradientStop { position: 0.0; color: "#D9071E2B" }
            GradientStop { position: 1.0; color: "#9306121C" }
        }
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        // ── section head ──────────────────────────────────────────────────
        Item {
            objectName: "orchestrationHead"
            Layout.fillWidth: true
            Layout.minimumWidth: 0
            Layout.preferredHeight: 46 * root.densityScale
            Layout.minimumHeight: 46 * root.densityScale

            Rectangle {
                anchors.bottom: parent.bottom
                width: parent.width
                height: 1
                color: root.tokens ? root.tokens.lineSoft : "#1E4054"
            }
            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 14 * root.densityScale
                anchors.rightMargin: 14 * root.densityScale
                spacing: 8 * root.densityScale
                Text {
                    Layout.minimumWidth: 0
                    Layout.fillWidth: true
                    text: root.language === "en" ? "Orchestration" : "Оркестрация"
                    color: root.tokens ? root.tokens.ink : "#E8F4FA"
                    font.family: root.tokens ? root.tokens.display : "Segoe UI"
                    font.pixelSize: Math.round(13 * root.textScale)
                    font.bold: true
                    elide: Text.ElideRight
                }
                // An inline pill rather than ``StatusChip``: that component
                // reads the *context* property ``bridge``, which is still
                // undefined while this panel is being constructed (the parent
                // assigns ``bridge`` only after the object exists), so it
                // logged "Cannot read property 'appearanceTheme' of undefined"
                // and fell back to its own defaults.  The pill is three lines.
                Rectangle {
                    Layout.minimumWidth: 0
                    Layout.preferredWidth: roleCount.implicitWidth + 22 * root.densityScale
                    Layout.preferredHeight: 22 * root.densityScale
                    radius: 100
                    color: root.tokens ? root.tokens.mintTint : "#1F2BE5B9"
                    border.width: 1
                    border.color: root.tokens ? root.tokens.line : "#28556A"
                    RowLayout {
                        anchors.centerIn: parent
                        spacing: 6 * root.densityScale
                        Rectangle {
                            Layout.preferredWidth: 6
                            Layout.preferredHeight: 6
                            radius: 3
                            color: root.tokens ? root.tokens.mint : "#2BE5B9"
                        }
                        Text {
                            id: roleCount
                            text: root.agents.length + (root.language === "en" ? " roles" : " ролей")
                            color: root.tokens ? root.tokens.mintInk : "#7FF0D6"
                            font.family: root.tokens ? root.tokens.text : "Segoe UI"
                            font.pixelSize: Math.round(11 * root.textScale)
                        }
                    }
                }
            }
        }

        // ── graph / flow / tasks tabs ─────────────────────────────────────
        Rectangle {
            objectName: "graphTabs"
            Layout.alignment: Qt.AlignHCenter
            Layout.topMargin: 8 * root.densityScale
            Layout.bottomMargin: 8 * root.densityScale
            Layout.preferredWidth: Math.min(parent.width * 0.88, 250 * root.densityScale)
            Layout.minimumWidth: 0
            Layout.preferredHeight: 30 * root.densityScale
            radius: 30 * root.densityScale
            color: "#E6071725"
            border.width: 1
            border.color: root.tokens ? root.tokens.line : "#28556A"

            RowLayout {
                anchors.fill: parent
                anchors.margins: 3 * root.densityScale
                spacing: 2 * root.densityScale
                Repeater {
                    model: root.language === "en"
                        ? ["Graph", "Flow", "Tasks"] : ["Граф", "Поток", "Задачи"]
                    delegate: Item {
                        required property int index
                        required property string modelData
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        Rectangle {
                            anchors.fill: parent
                            radius: 30 * root.densityScale
                            color: root.activeTab === index ? "#E615595D" : "transparent"
                            border.width: root.activeTab === index ? 1 : 0
                            border.color: "#2EACAA"
                        }
                        Text {
                            anchors.centerIn: parent
                            text: modelData
                            color: root.activeTab === index
                                ? (root.tokens ? root.tokens.ink : "#E8F4FA")
                                : (root.tokens ? root.tokens.ink4 : "#7C99AB")
                            font.family: root.tokens ? root.tokens.text : "Segoe UI"
                            font.pixelSize: Math.round(11 * root.textScale)
                            font.bold: root.activeTab === index
                        }
                        MouseArea {
                            anchors.fill: parent
                            cursorShape: Qt.PointingHandCursor
                            onClicked: root.activeTab = index
                        }
                    }
                }
            }
        }

        // ── graph area ────────────────────────────────────────────────────
        Item {
            objectName: "graphArea"
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.minimumWidth: 0
            Layout.minimumHeight: 0
            clip: true

            // The core, 94x94, at the centre of the area.
            Item {
                objectName: "graphCore"
                width: 94 * root.densityScale
                height: 94 * root.densityScale
                x: (parent.width - width) / 2
                y: (parent.height - height) / 2

                LivingCore {
                    anchors.fill: parent
                    energy: 0.22 + Math.min(0.5, root.nodeCount * 0.08)
                    accent: root.tokens ? root.tokens.lilac : "#A68BFF"
                    secondary: root.tokens ? root.tokens.aqua : "#75A5FF"
                    active: bridge ? bridge.motionEnabled : true
                    motionEnabled: bridge ? bridge.motionEnabled : true
                }
                Rectangle {
                    anchors.horizontalCenter: parent.horizontalCenter
                    anchors.bottom: parent.bottom
                    anchors.bottomMargin: -6 * root.densityScale
                    width: coreLabel.implicitWidth + 16 * root.densityScale
                    height: coreLabel.implicitHeight + 6 * root.densityScale
                    radius: 10 * root.densityScale
                    color: "#C4071624"
                    Text {
                        id: coreLabel
                        anchors.centerIn: parent
                        text: "GigaCore"
                        color: root.tokens ? root.tokens.ink : "#E8F4FA"
                        font.family: root.tokens ? root.tokens.display : "Segoe UI"
                        font.pixelSize: Math.round(13 * root.textScale)
                        font.bold: true
                    }
                }
            }

            // Nodes on an ellipse around the core.
            Repeater {
                model: root.nodeCount
                delegate: Item {
                    required property int index
                    readonly property real angle: -Math.PI / 2
                        + index * (2 * Math.PI / Math.max(1, root.nodeCount))
                    readonly property real rx: Math.max(0, parent.width / 2 - 70 * root.densityScale)
                    readonly property real ry: Math.max(0, parent.height / 2 - 40 * root.densityScale)
                    readonly property var agent: root.agents[index] || ({})

                    width: Math.min(126 * root.densityScale, parent.width * 0.46)
                    height: 47 * root.densityScale
                    x: parent.width / 2 + Math.cos(angle) * rx - width / 2
                    y: parent.height / 2 + Math.sin(angle) * ry - height / 2

                    Rectangle {
                        anchors.fill: parent
                        radius: 30 * root.densityScale
                        color: "#F50B1B2B"
                        border.width: 1
                        border.color: Qt.rgba(root.nodeColor(index).r,
                                              root.nodeColor(index).g,
                                              root.nodeColor(index).b, 0.7)
                    }
                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 8 * root.densityScale
                        anchors.rightMargin: 8 * root.densityScale
                        spacing: 7 * root.densityScale
                        Rectangle {
                            Layout.preferredWidth: 30 * root.densityScale
                            Layout.preferredHeight: 30 * root.densityScale
                            radius: 15 * root.densityScale
                            color: Qt.rgba(root.nodeColor(index).r,
                                           root.nodeColor(index).g,
                                           root.nodeColor(index).b, 0.24)
                            Text {
                                anchors.centerIn: parent
                                text: String(agent.name || "?").slice(0, 1).toUpperCase()
                                color: root.themeTokens ? root.themeTokens.ink : "#E8F4FA"
                                font.family: root.tokens ? root.tokens.display : "Segoe UI"
                                font.pixelSize: Math.round(12 * root.textScale)
                                font.bold: true
                            }
                        }
                        ColumnLayout {
                            Layout.fillWidth: true
                            Layout.minimumWidth: 0
                            spacing: 0
                            Text {
                                Layout.fillWidth: true
                                Layout.minimumWidth: 0
                                text: String(agent.name || "")
                                color: root.tokens ? root.tokens.ink : "#E8F4FA"
                                font.family: root.tokens ? root.tokens.text : "Segoe UI"
                                font.pixelSize: Math.round(11 * root.textScale)
                                font.bold: true
                                elide: Text.ElideRight
                            }
                            Text {
                                Layout.fillWidth: true
                                Layout.minimumWidth: 0
                                text: String(agent.role || "")
                                color: root.tokens ? root.tokens.ink4 : "#7C99AB"
                                font.family: root.tokens ? root.tokens.text : "Segoe UI"
                                font.pixelSize: Math.round(9 * root.textScale)
                                elide: Text.ElideRight
                            }
                        }
                    }
                    Rectangle {
                        width: 6 * root.densityScale
                        height: 6 * root.densityScale
                        radius: 3 * root.densityScale
                        anchors.right: parent.right
                        anchors.rightMargin: 9 * root.densityScale
                        anchors.top: parent.top
                        anchors.topMargin: 8 * root.densityScale
                        color: root.nodeColor(index)
                    }
                    MouseArea {
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        onClicked: root.selectedNode = index
                    }
                }
            }
        }

        // ── graph foot ────────────────────────────────────────────────────
        Rectangle {
            objectName: "graphFoot"
            Layout.fillWidth: true
            Layout.minimumWidth: 0
            Layout.leftMargin: 11 * root.densityScale
            Layout.rightMargin: 11 * root.densityScale
            Layout.topMargin: 7 * root.densityScale
            Layout.bottomMargin: 11 * root.densityScale
            Layout.preferredHeight: footColumn.implicitHeight + 18 * root.densityScale
            radius: 11 * root.densityScale
            color: "#E8091C29"
            border.width: 1
            border.color: root.tokens ? root.tokens.line : "#28556A"

            ColumnLayout {
                id: footColumn
                anchors.fill: parent
                anchors.margins: 9 * root.densityScale
                spacing: 2 * root.densityScale
                Text {
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0
                    text: {
                        var a = root.agents[root.selectedNode] || root.agents[0] || {}
                        return String(a.name || (root.language === "en" ? "No roles" : "Нет ролей"))
                    }
                    color: root.tokens ? root.tokens.ink : "#E8F4FA"
                    font.family: root.tokens ? root.tokens.text : "Segoe UI"
                    font.pixelSize: Math.round(11 * root.textScale)
                    font.bold: true
                    elide: Text.ElideRight
                }
                Text {
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0
                    text: {
                        var a = root.agents[root.selectedNode] || root.agents[0] || {}
                        return String(a.role || "") + " · " + String(a.status || "")
                    }
                    color: root.tokens ? root.tokens.ink4 : "#7C99AB"
                    font.family: root.tokens ? root.tokens.text : "Segoe UI"
                    font.pixelSize: Math.round(10 * root.textScale)
                    elide: Text.ElideRight
                }
            }
        }
    }
}
