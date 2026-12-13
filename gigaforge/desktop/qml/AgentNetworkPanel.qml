import QtQuick
import QtQuick.Window
import QtQuick.Controls
import QtQuick.Layouts
import "AgentEvidence.js" as Evidence
import "photonic/composition.js" as Composition
import "photonic/anatomy.js" as Anatomy

Item {
    id: root
    objectName: "agentNetworkPanel"

    property var host
    property string activeView: "graph"
    property string selectedAgentId: ""
    property bool traceOnly: false
    property int graphPage: 0
    property real flowPhase: 0
    property bool showConfiguredAgentsWhenIdle: false

    readonly property real densityScale: host ? host.densityScale : 1.0
    readonly property var evidence: Window.window && Window.window.agentEvidenceStore
        ? Window.window.agentEvidenceStore.current : Evidence.snapshot(bridge.events, bridge.agents, bridge.running)
    readonly property var participants: evidence.participants
    readonly property int boundary: evidence.boundary
    property int previousBoundary: -1
    readonly property bool showingConfiguredAgents: showConfiguredAgentsWhenIdle
        && !bridge.running && participants.length === 0 && !evidence.demo
        && evidence.dispatched === null && evidence.configured.length > 0
    readonly property var roster: showingConfiguredAgents ? evidence.configured : participants
    readonly property int pageSize: width < 360 || height < 400 * densityScale ? 3 : 6
    readonly property int pageCount: Math.max(1, Math.ceil(roster.length / pageSize))
    readonly property var graphParticipants: roster.slice(graphPage * pageSize, (graphPage + 1) * pageSize)
    readonly property var selectedAgent: roster.find(function(agent) {
        return agent.id === root.selectedAgentId
    }) || null
    readonly property var traceAgent: traceOnly && selectedAgent && selectedAgent.trace.length
        ? selectedAgent : null
    // Keep the user's selected tab, page and agent, not the hidden delegates
    // or a reversed copy of the full event stream. Evidence stays current.
    readonly property var runtimeEvents: !visible || activeView !== "flow" ? []
        : traceAgent ? traceAgent.trace : evidence.events.slice().reverse()
    readonly property bool animateGraph: bridge.motionEnabled && root.visible && root.activeView === "graph"
        && root.host.jubileeVisualSettings.motion !== false && root.host.jubileeVisualSettings.safeGraphics !== true
        && root.graphParticipants.some(function(agent) { return agent.state === "running" })
    // The global reference field owns the moving photonic connections when
    // available. The native graph retains restrained structural links.
    readonly property bool referenceGraph: !!host && host.photonicReferenceActive === true
        && host.jubileeVisualSettings.neural !== false
    readonly property bool nativeGraphMotion: animateGraph && !referenceGraph
    readonly property var graphLayout: Composition.graphPlan(networkArea.width, networkArea.height,
        graphParticipants.length, densityScale)
    readonly property var planItems: {
        if (!visible || activeView !== "tasks") return []
        const steps = evidence.plan ? evidence.plan.plan : boundary < 0 && !evidence.demo ? bridge.lastSteps : []
        return (steps || []).map(function(step) {
            const data = step || ({})
            return { label: String(data.label || data.title || data.node || data.stage || step || "").trim() }
        }).filter(function(step) { return step.label.length > 0 })
    }
    readonly property string summary: {
        if (showingConfiguredAgents)
            return tr("Каталог: ", "In catalog: ") + roster.length
        if (participants.length === 0) {
            if (evidence.demo)
                return tr("Демо · без запуска агентов", "Demo · no agent run")
            if (evidence.dispatched !== null)
                return tr("Назначено задач: ", "Dispatched: ") + evidence.dispatched
            return tr("Нет данных об участниках", "No participants reported")
        }
        const counts = evidence.counts
        const parts = []
        if (counts.error) parts.push(tr("Ошибок: ", "Errors: ") + counts.error)
        if (counts.running) parts.push(tr("В работе: ", "Running: ") + counts.running)
        if (counts.queued) parts.push(tr("В очереди: ", "Queued: ") + counts.queued)
        if (counts.completed) parts.push(tr("Готово: ", "Done: ") + counts.completed)
        if (counts.unknown) parts.push(tr("Без итога: ", "No result: ") + counts.unknown)
        return parts.join(" · ")
    }

    onBoundaryChanged: {
        // Preserve the filter on rolling-window eviction, not on a new command
        // that already contains activity from the same role in this update.
        const evicted = boundary < previousBoundary && bridge.running && evidence.events.length > 0
        previousBoundary = boundary
        if (evicted)
            return
        graphPage = 0
        selectedAgentId = ""
        traceOnly = false
    }
    onPageCountChanged: graphPage = Math.min(graphPage, pageCount - 1)
    Keys.onEscapePressed: function(event) {
        event.accepted = root.traceOnly || root.selectedAgentId.length > 0
        root.traceOnly = false
        root.selectedAgentId = ""
    }

    function tr(ru, en) { return bridge.language === "en" ? en : ru }

    function pointFor(index) {
        const p = graphLayout.positions[index]
        return p ? Qt.point(p[0], p[1]) : Qt.point(networkArea.width/2, networkArea.height/2)
    }

    ThemeTokens {
        id: tokens
        themeName: bridge.appearanceTheme
        light: bridge.isLightTheme
        compact: bridge.density === "compact"
        motion: bridge.motionEnabled
    }

    GlassCard {
        anchors.fill: parent
        materialRole: "graph"
        inset: 13
        glass: true
        glassTint: tokens.aquaTint

        ColumnLayout {
            anchors.fill: parent
            spacing: 9 * root.densityScale

            RowLayout {
                Layout.fillWidth: true
                spacing: 8 * root.densityScale
                SmartIcon {
                    kind: "subagents"
                    accent: tokens.aqua
                    selected: true
                    ring: tokens.lineSoft
                    Layout.preferredWidth: 27 * root.densityScale
                    Layout.preferredHeight: 27 * root.densityScale
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 1
                    Text {
                        text: root.tr("Оркестрация агентов", "Agent orchestration")
                        color: tokens.ink
                        font.family: tokens.display
                        font.pixelSize: Math.round(13 * root.host.textScale)
                        font.bold: true
                        elide: Text.ElideRight
                        Layout.fillWidth: true
                    }
                    Text {
                        objectName: "agentNetworkSummary"
                        text: root.summary
                        Accessible.name: text
                        ToolTip.visible: summaryHover.hovered && truncated
                        ToolTip.text: text
                        HoverHandler { id: summaryHover }
                        color: root.evidence.counts.error ? tokens.redInk : tokens.ink3
                        font.family: tokens.mono
                        font.pixelSize: Math.round(8 * root.host.textScale)
                        elide: Text.ElideRight
                        Layout.fillWidth: true
                    }
                }
                Item {
                    id: movePositionButton
                    objectName: "agentNetworkMovePositionButton"
                    Layout.preferredWidth: 27 * root.densityScale
                    Layout.preferredHeight: 27 * root.densityScale
                    property real pressX: 0
                    Accessible.name: root.host.tr(
                        bridge.agentNetworkPanelOnLeft
                            ? "Переместить граф направо" : "Переместить граф налево",
                        bridge.agentNetworkPanelOnLeft
                            ? "Move graph to the right" : "Move graph to the left")
                    Accessible.role: Accessible.Button
                    activeFocusOnTab: true
                    Keys.onSpacePressed: bridge.toggleAgentNetworkPanelPosition()
                    Keys.onReturnPressed: bridge.toggleAgentNetworkPanelPosition()
                    ToolTip.visible: movePositionHover.hovered
                    ToolTip.delay: 350
                    ToolTip.text: Accessible.name + root.tr(" · щёлкните или перетащите", " · click or drag")
                    HoverHandler {
                        id: movePositionHover
                        cursorShape: Qt.OpenHandCursor
                    }
                    Rectangle {
                        anchors.fill: parent
                        radius: width / 2
                        color: movePositionHover.hovered ? tokens.aquaTint : tokens.surface2
                        border.color: tokens.lineSoft
                    }
                    Text {
                        anchors.fill: parent
                        text: "↔"
                        color: tokens.aqua
                        font.pixelSize: Math.round(14 * root.host.textScale)
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                    }
                    MouseArea {
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: pressed ? Qt.ClosedHandCursor : Qt.OpenHandCursor
                        onPressed: function(mouse) { movePositionButton.pressX = mouse.x }
                        onReleased: function(mouse) {
                            const delta = mouse.x - movePositionButton.pressX
                            if (Math.abs(delta) >= 36)
                                bridge.setAgentNetworkPanelPosition(delta < 0)
                            else
                                bridge.toggleAgentNetworkPanelPosition()
                        }
                    }
                }
                Button {
                    objectName: "agentNetworkOpenCatalog"
                    text: root.tr("Агенты", "Agents")
                    onClicked: root.host.navigateTo("agents", true)
                    background: Rectangle {
                        radius: tokens.radiusPill
                        color: parent.hovered ? tokens.surface3 : tokens.surface2
                        border.color: tokens.lineSoft
                    }
                    contentItem: Text {
                        text: parent.text
                        color: tokens.ink2
                        font.family: tokens.text
                        font.pixelSize: Math.round(9 * root.host.textScale)
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                        leftPadding: 9
                        rightPadding: 9
                    }
                }
            }

            RowLayout {
                objectName: "agentNetworkTabs"
                Layout.fillWidth: true
                spacing: 3 * root.densityScale
                Repeater {
                    model: [
                        { key: "graph", ru: "Граф", en: "Graph", icon: "\uE902" },
                        { key: "flow", ru: "Поток", en: "Flow", icon: "\uE9D9" },
                        { key: "tasks", ru: "Задачи", en: "Tasks", icon: "\uE9F5" }
                    ]
                    delegate: Button {
                        required property var modelData
                        objectName: "agentNetworkTab_" + modelData.key
                        Layout.fillWidth: true
                        Layout.preferredHeight: 29 * root.densityScale
                        padding: 5
                        Accessible.name: root.tr(modelData.ru, modelData.en)
                        Accessible.selected: root.activeView === modelData.key
                        onClicked: {
                            root.traceOnly = false
                            root.activeView = modelData.key
                        }
                        background: Rectangle {
                            radius: tokens.radiusPill
                            color: root.activeView === modelData.key
                                ? tokens.navActive : parent.hovered ? tokens.surface2 : "transparent"
                            border.color: parent.visualFocus ? tokens.aquaInk
                                : root.activeView === modelData.key ? tokens.lineStrong : "transparent"
                        }
                        contentItem: RowLayout {
                            spacing: 5
                            Text {
                                visible: bridge.windowsIconFontAvailable
                                text: modelData.icon
                                color: root.activeView === modelData.key ? tokens.aquaInk : tokens.ink3
                                font.family: bridge.iconFontFamily
                                font.pixelSize: Math.round(11 * root.host.textScale)
                            }
                            Text {
                                text: root.tr(modelData.ru, modelData.en)
                                color: root.activeView === modelData.key ? tokens.ink : tokens.ink3
                                font.family: tokens.text
                                font.pixelSize: Math.round(10 * root.host.textScale)
                                font.bold: root.activeView === modelData.key
                                horizontalAlignment: Text.AlignHCenter
                                Layout.fillWidth: true
                            }
                        }
                    }
                }
            }

            Item {
                id: networkArea
                objectName: "agentNetworkGraph"
                visible: root.activeView === "graph"
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.minimumHeight: 125 * root.densityScale
                clip: true

                Canvas {
                    id: networkLinks
                    anchors.fill: parent
                    onPaint: {
                        const ctx = getContext("2d")
                        ctx.reset()
                        if (root.graphParticipants.length === 0)
                            return
                        const cx = width * 0.5
                        const cy = height * 0.5
                        const orbitX = Math.min(width * 0.24, 142)
                        const orbitY = Math.min(height * 0.19, 96)
                        ctx.globalCompositeOperation = "lighter"
                        for (let orbit = 0; orbit < 2; orbit++) {
                            const tilt = orbit === 0 ? -0.24 : 0.34
                            const factor = orbit === 0 ? 0.82 : 1.08
                            const orbitGradient = ctx.createLinearGradient(
                                cx - orbitX * factor, cy,
                                cx + orbitX * factor, cy)
                            orbitGradient.addColorStop(0, tokens.aqua.toString())
                            orbitGradient.addColorStop(0.52, tokens.cobalt.toString())
                            orbitGradient.addColorStop(1, tokens.lilac.toString())
                            ctx.beginPath()
                            ctx.ellipse(cx, cy, orbitX * factor, orbitY * factor,
                                tilt, 0, Math.PI * 2)
                            ctx.globalAlpha = root.referenceGraph ? 0.08 : orbit === 0 ? 0.20 : 0.14
                            ctx.strokeStyle = orbitGradient
                            ctx.lineWidth = 1.1
                            ctx.stroke()

                            if (!root.nativeGraphMotion) continue
                            const angle = root.flowPhase * Math.PI * 2 + orbit * Math.PI
                            const localX = Math.cos(angle) * orbitX * factor
                            const localY = Math.sin(angle) * orbitY * factor
                            const sparkX = cx + localX * Math.cos(tilt) - localY * Math.sin(tilt)
                            const sparkY = cy + localX * Math.sin(tilt) + localY * Math.cos(tilt)
                            ctx.globalAlpha = 0.82
                            ctx.beginPath()
                            ctx.arc(sparkX, sparkY, 2.8, 0, Math.PI * 2)
                            ctx.fillStyle = orbit === 0 ? tokens.aqua.toString() : tokens.lilac.toString()
                            ctx.fill()
                        }

                        for (let index = 0; index < root.graphParticipants.length && index < 6; index++) {
                            const agent = root.graphParticipants[index] || ({})
                            const point = root.pointFor(index)
                            const deltaX = point.x - cx
                            const deltaY = point.y - cy
                            const distance = Math.max(1, Math.hypot(deltaX, deltaY))
                            const normalX = -deltaY / distance
                            const normalY = deltaX / distance
                            const gradient = ctx.createLinearGradient(cx, cy, point.x, point.y)
                            gradient.addColorStop(0, tokens.aqua.toString())
                            gradient.addColorStop(1, String(Evidence.ink(agent.state, tokens)))
                            ctx.lineCap = "round"
                            for (let strand = -1; strand <= 1; strand++) {
                                const sway = Math.sin(root.flowPhase * Math.PI * 2
                                    + index * 0.83 + strand * 0.72) * 2.2
                                const lane = strand * 3.6 + sway
                                const c1x = cx + deltaX * 0.28 + normalX * lane
                                const c1y = cy + deltaY * 0.18 + normalY * lane
                                const c2x = cx + deltaX * 0.78 + normalX * lane * 0.72
                                const c2y = cy + deltaY * 0.82 + normalY * lane * 0.72
                                ctx.beginPath()
                                ctx.moveTo(cx, cy)
                                ctx.bezierCurveTo(c1x, c1y, c2x, c2y, point.x, point.y)
                                ctx.strokeStyle = gradient
                                ctx.globalAlpha = root.referenceGraph ? (strand === 0 ? 0.22 : 0.07)
                                    : agent.state === "running" ? (strand === 0 ? 0.72 : 0.28)
                                    : (strand === 0 ? 0.38 : 0.13)
                                ctx.lineWidth = strand === 0 ? 1.35 : 0.86
                                ctx.stroke()
                            }

                            if (agent.state !== "running" || !root.nativeGraphMotion)
                                continue
                            const progress = (root.flowPhase + index * 0.173) % 1
                            const inverse = 1 - progress
                            const pulseX = inverse * inverse * inverse * cx
                                + 3 * inverse * inverse * progress * (cx + deltaX * 0.28)
                                + 3 * inverse * progress * progress * (cx + deltaX * 0.78)
                                + progress * progress * progress * point.x
                            const pulseY = inverse * inverse * inverse * cy
                                + 3 * inverse * inverse * progress * (cy + deltaY * 0.18)
                                + 3 * inverse * progress * progress * (cy + deltaY * 0.82)
                                + progress * progress * progress * point.y
                            ctx.globalAlpha = 0.42
                            ctx.lineWidth = 1.1
                            ctx.beginPath()
                            ctx.arc(pulseX, pulseY, 7.2, 0, Math.PI * 2)
                            ctx.strokeStyle = String(Evidence.ink(agent.state, tokens))
                            ctx.stroke()
                            ctx.globalAlpha = 0.92
                            ctx.beginPath()
                            ctx.arc(pulseX, pulseY, 2.8, 0, Math.PI * 2)
                            ctx.fillStyle = String(Evidence.ink(agent.state, tokens))
                            ctx.fill()
                            ctx.globalAlpha = 1
                        }
                    }
                    onVisibleChanged: if (visible) requestPaint()
                    Component.onCompleted: if (visible) requestPaint()
                    onWidthChanged: if (visible) requestPaint()
                    onHeightChanged: if (visible) requestPaint()
                    Connections {
                        enabled: networkArea.visible
                        target: root
                        function onGraphParticipantsChanged() { networkLinks.requestPaint() }
                        function onActiveViewChanged() { networkLinks.requestPaint() }
                        function onGraphLayoutChanged() { networkLinks.requestPaint() }
                        function onReferenceGraphChanged() { networkLinks.requestPaint() }
                        function onNativeGraphMotionChanged() { networkLinks.requestPaint() }
                    }
                    Connections {
                        enabled: networkArea.visible
                        target: tokens
                        function onThemeNameChanged() { networkLinks.requestPaint() }
                        function onLightChanged() { networkLinks.requestPaint() }
                    }
                }

                Timer {
                    interval: 48
                    repeat: true
                    running: root.nativeGraphMotion
                    onTriggered: {
                        root.flowPhase = (root.flowPhase + 0.018) % 1
                        networkLinks.requestPaint()
                    }
                }

                LivingCore {
                    id: networkCore
                    objectName: "agentNetworkCore"
                    anchors.centerIn: parent
                    width: root.graphLayout.coreSize
                    height: width
                    visible: root.graphParticipants.length > 0
                    active: networkArea.visible && root.evidence.counts.running > 0
                    energy: root.host.organismEnergy
                    organismState: root.host.organismState
                    motionEnabled: root.animateGraph
                    accent: root.host.organismAccent
                    secondary: root.host.organismSecondary
                }
                Column {
                    id: coreLabel
                    objectName: "agentNetworkCoreLabel"
                    readonly property var placement: Composition.graphLabel(root.graphLayout,
                        networkArea.width, networkArea.height, implicitWidth, implicitHeight, 4 * root.densityScale)
                    x: placement.x
                    y: placement.y
                    spacing: 1
                    visible: placement.visible
                    Text {
                        text: "GigaCore"
                        color: tokens.ink
                        font.family: tokens.display
                        font.pixelSize: Math.round(10 * root.host.textScale)
                        font.bold: true
                        horizontalAlignment: Text.AlignHCenter
                    }
                    Text {
                        text: root.showingConfiguredAgents ? root.tr("Каталог", "Catalog") : root.tr("Трасса", "Trace")
                        color: tokens.ink3
                        font.family: tokens.mono
                        font.pixelSize: Math.round(7.5 * root.host.textScale)
                        horizontalAlignment: Text.AlignHCenter
                    }
                }

                Repeater {
                    // A count model keeps the focused button alive on every trace update.
                    model: networkArea.visible ? root.graphParticipants.length : 0
                    delegate: Button {
                        id: agentNode
                        required property int index
                        readonly property var modelData: root.graphParticipants[index]
                            || ({id: "", name: "", state: "unknown", trace: []})
                        readonly property color agentAccent: Evidence.ink(modelData.state, tokens)
                        readonly property string stateLabel: Evidence.label(modelData.state, bridge.language)
                        readonly property point point: root.pointFor(index)
                        readonly property var identity: Anatomy.agentIdentity(modelData)
                        readonly property bool sculpted: root.host.sculptedAnatomy === true
                        objectName: "agentNetworkNode_" + index
                        width: root.graphLayout.nodeWidth
                        height: root.graphLayout.nodeHeight
                        x: point.x - width / 2
                        y: point.y - height / 2
                        Accessible.name: modelData.name + " · " + stateLabel + " · " + root.host.agentRoleLabel(modelData)
                        Accessible.description: modelData.trace.length ? Evidence.detail(modelData.trace[0]) : ""
                        Accessible.selected: root.selectedAgentId === modelData.id
                        ToolTip.visible: hovered || visualFocus
                        ToolTip.text: Accessible.name
                        ToolTip.delay: 300
                        onClicked: {
                            root.traceOnly = false
                            root.selectedAgentId = root.selectedAgentId === modelData.id ? "" : modelData.id
                        }
                        background: Rectangle {
                            radius: tokens.radiusPill
                            color: parent.down ? tokens.surface2 : Qt.rgba(tokens.surface3.r, tokens.surface3.g, tokens.surface3.b, 0.97)
                            border.color: parent.visualFocus || root.selectedAgentId === modelData.id
                                ? parent.agentAccent : tokens.lineStrong
                            border.width: parent.visualFocus || root.selectedAgentId === modelData.id ? 1.5 : 1
                            Behavior on border.color {
                                ColorAnimation { duration: bridge.motionEnabled ? 170 : 0; easing.type: Easing.OutCubic }
                            }
                        }
                        contentItem: RowLayout {
                            anchors.fill: parent
                            anchors.leftMargin: 7 * root.densityScale
                            anchors.rightMargin: 7 * root.densityScale
                            spacing: 6 * root.densityScale
                            Rectangle {
                                visible: agentNode.width >= 104 * root.densityScale && agentNode.height >= 28 * root.densityScale
                                Layout.preferredWidth: Math.min(25 * root.densityScale, agentNode.height - 6)
                                Layout.preferredHeight: Layout.preferredWidth
                                radius: width / 2
                                readonly property color roleInk: agentNode.sculpted
                                    ? Qt.color(agentNode.identity.color) : agentNode.agentAccent
                                color: Qt.rgba(roleInk.r, roleInk.g, roleInk.b, 0.12)
                                border.color: roleInk
                                AgentGlyph {
                                    anchors.fill: parent
                                    anchors.margins: 3
                                    visible: agentNode.sculpted
                                    agent: agentNode.modelData
                                }
                                Text {
                                    visible: !agentNode.sculpted
                                    anchors.centerIn: parent
                                    text: String(modelData.name || "?").slice(0, 1).toUpperCase()
                                    color: agentNode.agentAccent
                                    font.family: tokens.display
                                    font.pixelSize: Math.round(10 * root.host.textScale)
                                    font.bold: true
                                }
                            }
                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: 0
                                Text {
                                    text: modelData.name
                                    textFormat: Text.PlainText
                                    color: tokens.ink
                                    font.family: tokens.text
                                    font.pixelSize: Math.round(9 * root.host.textScale)
                                    font.bold: true
                                    elide: Text.ElideRight
                                    Layout.fillWidth: true
                                }
                                Text {
                                    text: Evidence.label(modelData.state, bridge.language)
                                    color: Evidence.ink(modelData.state, tokens)
                                    font.family: tokens.text
                                    font.pixelSize: Math.round(7.5 * root.host.textScale)
                                    elide: Text.ElideRight
                                    Layout.fillWidth: true
                                }
                            }
                            AgentGlyph {
                                visible: agentNode.sculpted && agentNode.width >= 65 * root.densityScale
                                Layout.preferredWidth: 13 * root.densityScale
                                Layout.preferredHeight: 13 * root.densityScale
                                agent: agentNode.modelData
                                statusMarker: true
                                statusColor: agentNode.agentAccent
                            }
                            Rectangle {
                                visible: !agentNode.sculpted && agentNode.width >= 65 * root.densityScale
                                Layout.preferredWidth: 5 * root.densityScale
                                Layout.preferredHeight: 5 * root.densityScale
                                radius: width / 2
                                color: agentNode.agentAccent
                            }
                        }
                    }
                }

                ColumnLayout {
                    anchors.centerIn: parent
                    width: Math.min(parent.width - 28, 280)
                    spacing: 6 * root.densityScale
                    visible: root.graphParticipants.length === 0
                    Text {
                        text: bridge.running
                            ? root.tr("Runtime ещё не сообщил участников", "Runtime has not reported participants yet")
                            : root.tr("У этого запуска нет подтверждённых участников", "This run has no verified participants")
                        color: tokens.ink2
                        font.family: tokens.text
                        font.pixelSize: Math.round(10 * root.host.textScale)
                        wrapMode: Text.WordWrap
                        horizontalAlignment: Text.AlignHCenter
                        Layout.fillWidth: true
                    }
                    Text {
                        text: root.tr("Список ролей доступен в каталоге агентов.",
                                      "Available roles are listed in the agent catalog.")
                        color: tokens.ink4
                        font.family: tokens.mono
                        font.pixelSize: Math.round(8 * root.host.textScale)
                        wrapMode: Text.WordWrap
                        horizontalAlignment: Text.AlignHCenter
                        Layout.fillWidth: true
                    }
                }
            }

            ListView {
                objectName: "agentNetworkFlow"
                visible: root.activeView === "flow"
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                spacing: 4 * root.densityScale
                model: root.runtimeEvents
                ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                delegate: RowLayout {
                    required property var modelData
                    width: ListView.view.width
                    spacing: 7 * root.densityScale
                    Rectangle {
                        Layout.preferredWidth: 6 * root.densityScale
                        Layout.preferredHeight: 6 * root.densityScale
                        radius: width / 2
                        color: Evidence.ink(modelData.state, tokens)
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 1
                        Text {
                            text: Evidence.caption(modelData, bridge.language)
                            textFormat: Text.PlainText
                            color: tokens.ink2
                            font.family: tokens.mono
                            font.pixelSize: Math.round(8.5 * root.host.textScale)
                            elide: Text.ElideRight
                            Layout.fillWidth: true
                        }
                        Text {
                            text: Evidence.detail(modelData)
                            textFormat: Text.PlainText
                            color: tokens.ink4
                            font.family: tokens.text
                            font.pixelSize: Math.round(8 * root.host.textScale)
                            elide: Text.ElideRight
                            Layout.fillWidth: true
                        }
                    }
                }
                ColumnLayout {
                    anchors.centerIn: parent
                    visible: root.runtimeEvents.length === 0
                    Text {
                        text: root.tr("В этом запуске ещё нет событий потока", "No runtime events in this run yet")
                        color: tokens.ink3
                        font.family: tokens.text
                        font.pixelSize: Math.round(9 * root.host.textScale)
                    }
                }
            }

            ListView {
                objectName: "agentNetworkTasks"
                visible: root.activeView === "tasks"
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                spacing: 5 * root.densityScale
                model: root.planItems
                delegate: RowLayout {
                    required property var modelData
                    required property int index
                    width: ListView.view.width
                    spacing: 8 * root.densityScale
                    Rectangle {
                        Layout.preferredWidth: 22 * root.densityScale
                        Layout.preferredHeight: 22 * root.densityScale
                        radius: width / 2
                        color: tokens.surface2
                        border.color: tokens.lineSoft
                        Text {
                            anchors.centerIn: parent
                            text: ("0" + String(index + 1)).slice(-2)
                            color: tokens.ink3
                            font.family: tokens.mono
                            font.pixelSize: Math.round(7.5 * root.host.textScale)
                        }
                    }
                    Text {
                        text: modelData.label
                        textFormat: Text.PlainText
                        color: tokens.ink2
                        font.family: tokens.text
                        font.pixelSize: Math.round(9 * root.host.textScale)
                        wrapMode: Text.WordWrap
                        Layout.fillWidth: true
                    }
                }
                ColumnLayout {
                    anchors.centerIn: parent
                    visible: root.planItems.length === 0
                    Text {
                        text: root.tr("План появится, когда его сообщит runtime", "The plan appears when runtime reports it")
                        color: tokens.ink3
                        font.family: tokens.text
                        font.pixelSize: Math.round(9 * root.host.textScale)
                    }
                }
            }

            Rectangle { Layout.fillWidth: true; height: 1; color: tokens.rule }
            RowLayout {
                Layout.fillWidth: true
                spacing: 5
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 1
                    Text {
                        objectName: "agentNetworkSelection"
                        Layout.fillWidth: true
                        text: root.activeView === "flow"
                            ? (root.traceAgent ? root.traceAgent.name : root.tr("Все события", "All events")) + " · " + root.runtimeEvents.length
                            : root.activeView === "tasks" ? root.tr("Шагов: ", "Steps: ") + root.planItems.length
                            : root.selectedAgent ? root.selectedAgent.name + " · " + Evidence.label(root.selectedAgent.state, bridge.language)
                            : root.showingConfiguredAgents ? root.tr("Каталог · нет запуска", "Catalog · no active run")
                            : root.participants.length ? root.tr("Выберите участника", "Select a participant")
                            : root.summary
                        textFormat: Text.PlainText
                        elide: Text.ElideRight
                        color: tokens.ink2
                        font.family: tokens.text
                        font.pixelSize: Math.round(9.5 * root.host.textScale)
                    }
                    Text {
                        objectName: "agentNetworkEvidence"
                        Layout.fillWidth: true
                        visible: root.activeView === "graph" && root.selectedAgent !== null
                        text: !root.selectedAgent ? "" : root.selectedAgent.trace.length
                            ? Evidence.detail(root.selectedAgent.trace[0]) : root.host.agentRoleLabel(root.selectedAgent)
                        textFormat: Text.PlainText
                        color: tokens.ink3
                        font.family: tokens.mono
                        font.pixelSize: Math.round(8.5 * root.host.textScale)
                        elide: Text.ElideRight
                    }
                }
                Button {
                    objectName: "agentNetworkShowTrace"
                    visible: (root.activeView === "graph" && root.selectedAgent !== null
                        && root.selectedAgent.trace.length > 0) || (root.activeView === "flow" && root.traceAgent !== null)
                    text: root.traceAgent ? root.tr("Все", "All") : root.tr("События", "Trace")
                    Accessible.name: root.traceAgent ? root.tr("Все события", "Show all events")
                        : root.tr("События участника", "Show participant events")
                    onClicked: {
                        root.traceOnly = !root.traceOnly
                        root.activeView = "flow"
                    }
                    background: Rectangle { radius: tokens.radiusControl; color: tokens.aquaTint; border.color: parent.visualFocus ? tokens.aquaInk : tokens.lineSoft }
                    contentItem: Text { text: parent.text; color: tokens.aquaInk; font.family: tokens.text; font.pixelSize: Math.round(10 * root.host.textScale); horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                }
                Button {
                    objectName: "agentNetworkNextPage"
                    visible: root.activeView === "graph" && root.pageCount > 1
                    text: (root.graphPage + 1) + "/" + root.pageCount + " ›"
                    Accessible.name: root.tr("Следующая группа", "Next group") + " · " + text
                    onClicked: {
                        root.selectedAgentId = ""
                        root.graphPage = (root.graphPage + 1) % root.pageCount
                    }
                    background: Rectangle { radius: tokens.radiusControl; color: tokens.surface2; border.color: parent.visualFocus ? tokens.aquaInk : tokens.lineSoft }
                    contentItem: Text { text: parent.text; color: tokens.ink2; font.family: tokens.mono; font.pixelSize: Math.round(10 * root.host.textScale); horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                }
            }
        }
    }
}
