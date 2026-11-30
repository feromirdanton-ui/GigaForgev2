import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// The reference's ``.orchestration`` panel -- the right column of ``.mainarea``.
//
// Geometry is taken from the reference verbatim, not reinterpreted:
//
//   .orchestration   flex column, gradient #071e2bd9 -> #06121c93
//   .section-head    padding 11px 14px, min-height 46, h2 13px
//   .graph-tabs      width min(88%,250px), margin 8px 13px
//   .graph-area      flex 1, isolation isolate
//   .graph-core      94x94, left 50% top 49%, translate(-50%,-50%)
//   .graph-node      126px wide, max-width 46%, min-height 47, radius 30,
//                    padding 5px 8px, gap 7px, icon 30px, b 11px, small 9px,
//                    dot 6px at right 9px / top 8px
//   .graph-foot      margin 7px 11px 11px, padding 9px 10px, radius 11, 11px
//
// The node coordinates are the reference's own ``agents`` array:
//
//   Planner 50,12   Researcher 23,32   Architect 77,32
//   Developer 23,66  Reviewer 77,66     Validator 50,87
//
// An earlier version spread the nodes on an ellipse "because the reference
// shows a demo topology".  That was the wrong call: the composition *is* the
// design.  The positions below are the reference's, and the edge set is its
// ``topologyEdges()`` for the selected state (core -> every node, plus
// 0-1, 1-2, 1-4).
Item {
    id: root

    property var tokens
    property real textScale: 1.0
    property real densityScale: 1.0
    property string language: "ru"

    readonly property var agents: bridge ? bridge.agents : []
    property int selectedNode: 1
    property int activeTab: 0

    // The reference's demo topology, used when the bridge reports no roles so
    // the panel is never an empty box.  Names/roles/colours/positions are the
    // reference's; only the *source* of the list differs.
    readonly property var demoAgents: [
        { name: "Planner",    role: "Планирование",  color: "#43f2c1", x: 50, y: 12 },
        { name: "Researcher", role: "Исследование",  color: "#4ea9ff", x: 23, y: 32 },
        { name: "Architect",  role: "Архитектура",   color: "#b48aff", x: 77, y: 32 },
        { name: "Developer",  role: "Разработка",    color: "#aa85ff", x: 23, y: 66 },
        { name: "Reviewer",   role: "Проверка",      color: "#5dbdff", x: 77, y: 66 },
        { name: "Validator",  role: "Валидация",     color: "#43f2c1", x: 50, y: 87 }
    ]

    readonly property var nodes: {
        var live = root.agents
        if (!live || live.length === 0)
            return root.demoAgents
        var out = []
        for (var i = 0; i < Math.min(6, live.length); i++) {
            var d = root.demoAgents[i]
            out.push({
                name: String(live[i].name || d.name),
                role: String(live[i].role || d.role),
                color: d.color,
                x: d.x,
                y: d.y
            })
        }
        return out
    }

    // ``topologyEdges()`` for the reference's selected state: every node hangs
    // off the core, plus the three peer links of pattern 2.
    readonly property var edges: [
        { from: -1, to: 0 }, { from: -1, to: 1 }, { from: -1, to: 2 },
        { from: -1, to: 3 }, { from: -1, to: 4 }, { from: -1, to: 5 },
        { from: 0, to: 1 }, { from: 1, to: 2 }, { from: 1, to: 4 }
    ]

    function nodeColor(index) {
        var n = root.nodes[index]
        return n ? n.color : "#75A5FF"
    }

    // ``nodeColor`` returns a hex *string*; ``Qt.rgba`` needs numbers.  Reading
    // ``.r`` off a string yields undefined, so every border and icon tint built
    // that way came out transparent -- the nodes and the core were invisible
    // even though the layout was correct.  This converts once, properly.
    function nodeRgba(index, alpha) {
        var c = Qt.color(root.nodeColor(index))
        return Qt.rgba(c.r, c.g, c.b, alpha)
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
                    text: root.language === "en" ? "Agent orchestration" : "Оркестрация агентов"
                    color: root.tokens ? root.tokens.ink : "#E8F4FA"
                    font.family: root.tokens ? root.tokens.display : "Segoe UI"
                    font.pixelSize: Math.round(13 * root.textScale)
                    font.bold: true
                    elide: Text.ElideRight
                }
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
                            text: root.nodes.length + (root.language === "en" ? " roles" : " ролей")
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
            id: graphArea
            objectName: "graphArea"
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.minimumWidth: 0
            Layout.minimumHeight: 0
            clip: true

            // The links.  Drawn under the nodes, from the core's centre to each
            // node's centre, with the reference's slight bend (``bend`` in
            // ``buildNetwork``) so the graph reads as a living network rather
            // than a star of straight spokes.
            Canvas {
                id: links
                anchors.fill: parent
                onPaint: {
                    var ctx = getContext("2d")
                    ctx.reset()
                    if (width < 2 || height < 2)
                        return
                    var cx = width * 0.5
                    var cy = height * 0.49
                    for (var i = 0; i < root.edges.length; i++) {
                        var e = root.edges[i]
                        var a, b
                        if (e.from === -1) {
                            a = { x: cx, y: cy }
                            b = { x: width * root.nodes[e.to].x / 100,
                                  y: height * root.nodes[e.to].y / 100 }
                        } else {
                            a = { x: width * root.nodes[e.from].x / 100,
                                  y: height * root.nodes[e.from].y / 100 }
                            b = { x: width * root.nodes[e.to].x / 100,
                                  y: height * root.nodes[e.to].y / 100 }
                        }
                        var dx = b.x - a.x, dy = b.y - a.y
                        var len = Math.sqrt(dx * dx + dy * dy) || 1
                        var ux = dx / len, uy = dy / len
                        var core = e.from === -1
                        var idx = core ? e.to : e.from
                        var bend = (core ? Math.min(6, len * 0.045) : Math.min(20, len * 0.10))
                                 * (idx % 2 ? 1 : -1)
                        var col = root.nodeColor(idx)
                        ctx.beginPath()
                        ctx.moveTo(a.x, a.y)
                        ctx.quadraticCurveTo(
                            (a.x + b.x) / 2 - uy * bend * 2,
                            (a.y + b.y) / 2 + ux * bend * 2,
                            b.x, b.y)
                        // A wide, faint pass then a thin bright one: the
                        // reference's ``route()`` draws the same pair.
                        ctx.strokeStyle = col
                        ctx.globalAlpha = core ? 0.10 : 0.07
                        ctx.lineWidth = core ? 4.2 : 3.5
                        ctx.stroke()
                        ctx.globalAlpha = core ? 0.42 : 0.26
                        ctx.lineWidth = 1.0
                        ctx.stroke()
                    }
                    ctx.globalAlpha = 1
                }
                onWidthChanged: requestPaint()
                onHeightChanged: requestPaint()
                Connections {
                    target: root
                    function onNodesChanged() { links.requestPaint() }
                }
            }

            // The core, 94x94 at left 50% / top 49%.
            Item {
                objectName: "graphCore"
                width: 94 * root.densityScale
                height: 94 * root.densityScale
                x: (parent.width - width) / 2
                y: parent.height * 0.49 - height / 2

                LivingCore {
                    anchors.fill: parent
                    energy: 0.22 + Math.min(0.5, root.nodes.length * 0.08)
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

            // The nodes, at the reference's percentages, centred on their point.
            Repeater {
                model: root.nodes
                delegate: Item {
                    required property int index
                    required property var modelData
                    readonly property bool selected: root.selectedNode === index

                    width: Math.min(126 * root.densityScale, graphArea.width * 0.46)
                    height: 47 * root.densityScale
                    x: graphArea.width * modelData.x / 100 - width / 2
                    y: graphArea.height * modelData.y / 100 - height / 2

                    Rectangle {
                        anchors.fill: parent
                        radius: 30 * root.densityScale
                        color: "#F50B1B2B"
                        border.width: 1
                        border.color: root.nodeRgba(index, 0.7)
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
                            color: root.nodeRgba(index, 0.24)
                            Text {
                                anchors.centerIn: parent
                                text: String(modelData.name || "?").slice(0, 1).toUpperCase()
                                color: root.tokens ? root.tokens.ink : "#E8F4FA"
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
                                text: String(modelData.name || "")
                                color: root.tokens ? root.tokens.ink : "#E8F4FA"
                                font.family: root.tokens ? root.tokens.text : "Segoe UI"
                                font.pixelSize: Math.round(11 * root.textScale)
                                font.bold: true
                                elide: Text.ElideRight
                            }
                            Text {
                                Layout.fillWidth: true
                                Layout.minimumWidth: 0
                                text: String(modelData.role || "")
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
                        var a = root.nodes[root.selectedNode] || root.nodes[0] || {}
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
                        var a = root.nodes[root.selectedNode] || root.nodes[0] || {}
                        return String(a.role || "") + " · "
                            + (root.language === "en" ? "demo activity" : "демо-активность")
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
