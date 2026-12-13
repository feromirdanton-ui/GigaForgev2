import QtQuick
import QtQuick.Window
import "photonic/anatomy.js" as Anatomy

Item {
    id: root

    property real energy: 0.14
    property real visualEmphasis: 1.0
    opacity: Math.max(0.65, Math.min(1, visualEmphasis))
    Behavior on visualEmphasis {
        NumberAnimation { duration: root.animateCore ? 350 : 0; easing.type: Easing.OutCubic }
    }
    property bool active: true
    property bool motionEnabled: true
    property string organismState: "awake"
    property color accent: "#0D9488"
    property color secondary: "#3B5BDB"
    property string logoSource: "../../assets/gigaforge-mark.png"
    property real glowPulse: organismState === "completed" ? 0.36 : animateCore ? 0.46 + 0.34 * breathWave : 0.46
    readonly property real breathPhase: sharedClock && typeof Window.window.jubileeFieldPulse === "number"
        ? (motionEnabled && active ? Window.window.jubileeFieldPulse : 0) : phase
    readonly property real breathWave: 0.5 - 0.5 * Math.cos(breathPhase * 1.15)
    property real localPhase: 0
    readonly property bool sharedClock: Window.window !== null && Window.window !== undefined
        && typeof Window.window.jubileeFieldPhase === "number"
    readonly property real phase: sharedClock
        ? (motionEnabled && active ? Window.window.jubileeFieldPhase : 0) : localPhase
    readonly property bool animateCore: motionEnabled && active && visible
        && (!Window.window || (Window.window.active && Window.window.safeGraphics !== true))
        && (!Window.window || Window.window.active)

    readonly property real boundedEnergy: Math.max(0, Math.min(1, energy))
    readonly property int orbitDuration: organismState === "attention" ? 5200
        : organismState === "verifying" ? 7200
        : organismState === "executing" ? 6500
        : organismState === "exploring" ? 7600
        : organismState === "thinking" ? 10500
        : organismState === "completed" ? 13500
        : organismState === "dormant" ? 26000 : 18000
    readonly property int breathDuration: organismState === "attention" ? 850
        : organismState === "verifying" ? 1050
        : organismState === "executing" ? 1300
        : organismState === "exploring" ? 1800
        : organismState === "thinking" ? 2500
        : organismState === "completed" ? 1700
        : organismState === "dormant" ? 6000 : 3500
    readonly property real glowRange: organismState === "attention" ? 0.24
        : organismState === "verifying" ? 0.20
        : organismState === "executing" ? 0.22
        : organismState === "exploring" ? 0.18
        : organismState === "thinking" ? 0.15
        : organismState === "completed" ? 0.16 : 0.1
    readonly property bool sculpted: !!Window.window && Window.window.sculptedAnatomy === true
    readonly property string activity: sculpted && Window.window.semanticColorEnabled && Window.window.semanticActivity
        ? String(Window.window.semanticActivity.activity || "neutral") : "neutral"
    readonly property var targetShape: Anatomy.anatomyProfile(activity, organismState)
    property real fold: targetShape[0]
    property real twist: targetShape[1]
    property real spread: targetShape[2]
    property real complexity: targetShape[3]
    Behavior on fold { NumberAnimation { duration: root.animateCore ? 520 : 0; easing.type: Easing.InOutSine } }
    Behavior on twist { NumberAnimation { duration: root.animateCore ? 520 : 0; easing.type: Easing.InOutSine } }
    Behavior on spread { NumberAnimation { duration: root.animateCore ? 520 : 0; easing.type: Easing.InOutSine } }
    Behavior on complexity { NumberAnimation { duration: root.animateCore ? 520 : 0; easing.type: Easing.InOutSine } }
    // Use the unidirectional pulse clock, not the reversing transport clock.
    // Keep a local accumulated phase so pause and renderer switch do not reset it.
    readonly property real sourcePhase: sharedClock && typeof Window.window.jubileeFieldPulse === "number"
        ? Window.window.jubileeFieldPulse : localPhase
    property real previousSourcePhase: 0
    property real sculptPhase: 0
    property real sculptTarget: 0
    onSourcePhaseChanged: {
        if (sculpted && animateCore)
            sculptTarget += Anatomy.clockDelta(previousSourcePhase, sourcePhase)
        previousSourcePhase = sourcePhase
    }
    onAnimateCoreChanged: if (!animateCore) sculptTarget = sculptPhase
    Component.onCompleted: previousSourcePhase = sourcePhase
    readonly property bool hardwareRendering: GraphicsInfo.api !== GraphicsInfo.Software
        && GraphicsInfo.api !== GraphicsInfo.Null
        && GraphicsInfo.api !== GraphicsInfo.Unknown
    // On native multi-window RHI setups the shader can draw while status stays
    // Uncompiled; only an explicit shader error should activate the Canvas core.
    readonly property bool shaderFailed: coreShader.status === ShaderEffect.Error
    readonly property bool useGpuCore: hardwareRendering && !shaderFailed && !sculpted
        && (!Window.window || Window.window.safeGraphics !== true)
    readonly property string rendererName: sculpted ? "Anima · Canvas 3D projection" : useGpuCore ? "Qt Quick GPU · QSB" : "Canvas 2D"
    readonly property int graphicsApiCode: GraphicsInfo.api
    readonly property int shaderStatusCode: coreShader.status
    readonly property bool coreShaderVisible: coreShader.visible
    readonly property real coreShaderWidth: coreShader.width
    readonly property real coreShaderHeight: coreShader.height
    readonly property string coreShaderUrl: coreShader.fragmentShader.toString()

    Behavior on energy {
        NumberAnimation { duration: root.motionEnabled ? 420 : 0; easing.type: Easing.OutCubic }
    }
    Behavior on accent {
        ColorAnimation { duration: root.motionEnabled ? 460 : 0; easing.type: Easing.OutCubic }
    }
    Behavior on secondary {
        ColorAnimation { duration: root.motionEnabled ? 460 : 0; easing.type: Easing.OutCubic }
    }

    function drawCoreFilaments(ctx, cx, cy, sphereRadius, time, energy, accent, secondary) {
        for (let strand = 0; strand < 12; strand++) {
            const tilt = strand * 2.399 + time * 0.10
            const flatten = 0.18 + (strand % 4) * 0.20
            const cs = Math.cos(tilt), sn = Math.sin(tilt)
            ctx.beginPath()
            for (let j = 0; j <= 48; j++) {
                const a = j / 48 * Math.PI * 2
                const r = sphereRadius * (0.80 + 0.055 * Math.sin(a * 3 + strand + time * 0.2))
                const z = Math.sin(a) * Math.sqrt(Math.max(0, 1-flatten*flatten))
                const projection = 1 / (1 - 0.14 * z)
                const xx = Math.cos(a) * r * projection, yy = Math.sin(a) * r * flatten * projection
                const px = cx + xx * cs - yy * sn, py = cy + xx * sn + yy * cs
                if (j === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py)
            }
            ctx.closePath()
            ctx.strokeStyle = strand % 3 === 0 ? secondary : accent
            const near = 0.5 + 0.5 * Math.cos(tilt + time * 0.21)
            if (strand % 4 === 0) {
                ctx.globalAlpha = 0.09 + energy * 0.09
                ctx.lineWidth = Math.max(2, sphereRadius * 0.05); ctx.stroke()
            }
            ctx.globalAlpha = 0.25 + energy * 0.18 + near * 0.28
            ctx.lineWidth = Math.max(0.48, sphereRadius * (0.011 + near * 0.008))
            ctx.stroke()
            if (strand % 2 === 0) {
                const a = time * 0.28 + strand * 1.7
                const rr = sphereRadius * (0.80 + 0.055 * Math.sin(a * 3 + strand + time * 0.2))
                const z = Math.sin(a) * Math.sqrt(Math.max(0, 1-flatten*flatten))
                const projection = 1 / (1 - 0.14 * z)
                const xx = Math.cos(a) * rr * projection, yy = Math.sin(a) * rr * flatten * projection
                const px = cx + xx * cs - yy * sn, py = cy + xx * sn + yy * cs
                ctx.beginPath(); ctx.arc(px, py, Math.max(0.8, sphereRadius * 0.022), 0, Math.PI * 2)
                ctx.fillStyle = strand % 3 === 0 ? secondary : accent
                ctx.globalAlpha = 0.85; ctx.fill()
            }
        }
    }

    Canvas {
        id: aura
        anchors.fill: parent
        opacity: root.sculpted ? 1 : 0.58 + root.glowPulse * root.glowRange
        onPaint: {
            var ctx = getContext("2d")
            ctx.reset()
            if (root.sculpted) {
                Anatomy.drawCore(ctx, width, height, {
                    phase: root.sculptPhase, energy: root.boundedEnergy,
                    shape: [root.fold, root.twist, root.spread, root.complexity],
                    accent: [root.accent.r, root.accent.g, root.accent.b],
                    secondary: [root.secondary.r, root.secondary.g, root.secondary.b]
                })
                return
            }
            var cx = width / 2
            var cy = height / 2
            var radius = Math.max(width, height) * 0.48
            var color = root.accent.toString()
            var glow = ctx.createRadialGradient(cx, cy, 2, cx, cy, radius)
            glow.addColorStop(0, color)
            glow.addColorStop(0.22, "rgba(255,255,255,0.28)")
            glow.addColorStop(1, "rgba(255,255,255,0)")
            ctx.globalAlpha = 0.12 + root.boundedEnergy * 0.18
            ctx.fillStyle = glow
            ctx.fillRect(0, 0, width, height)

            if (!root.useGpuCore) {
                const sphereRadius = Math.min(width, height) * 0.35
                const sphereGlow = ctx.createRadialGradient(
                    cx - sphereRadius * 0.34, cy - sphereRadius * 0.38,
                    sphereRadius * 0.03, cx, cy, sphereRadius * 1.18)
                sphereGlow.addColorStop(0, "rgba(225,255,252,0.88)")
                sphereGlow.addColorStop(0.30, root.accent.toString())
                sphereGlow.addColorStop(0.72, root.secondary.toString())
                sphereGlow.addColorStop(0.94, "rgba(5,25,42,0.82)")
                sphereGlow.addColorStop(1, "rgba(5,25,42,0)")
                ctx.save()
                ctx.globalCompositeOperation = "lighter"
                ctx.globalAlpha = 0.38 + root.boundedEnergy * 0.22
                ctx.fillStyle = sphereGlow
                ctx.beginPath()
                ctx.arc(cx, cy, sphereRadius * 1.18, 0, Math.PI * 2)
                ctx.fill()
                ctx.globalAlpha = 0.18 + root.boundedEnergy * 0.16
                ctx.strokeStyle = root.secondary.toString()
                ctx.lineWidth = Math.max(0.5, sphereRadius * 0.012)
                ctx.beginPath()
                ctx.arc(cx, cy, sphereRadius * 0.94, 0, Math.PI * 2)
                ctx.stroke()

                ctx.beginPath()
                ctx.arc(cx, cy, sphereRadius * 0.90, 0, Math.PI * 2)
                ctx.clip()
                ctx.globalAlpha = 0.16 + root.boundedEnergy * 0.18
                for (var longitude = 0; longitude < 5; longitude++) {
                    var arcWidth = sphereRadius * (0.12 + longitude * 0.17)
                    ctx.beginPath()
                    ctx.ellipse(cx, cy, arcWidth, sphereRadius,
                        root.phase * 0.14 + longitude * 0.11, 0, Math.PI * 2)
                    ctx.strokeStyle = longitude % 2 === 0
                        ? root.accent.toString() : root.secondary.toString()
                    ctx.lineWidth = Math.max(0.45, sphereRadius * 0.009)
                    ctx.stroke()
                }
                for (var latitude = -2; latitude <= 2; latitude++) {
                    var latitudeY = latitude * sphereRadius * 0.27
                    var latitudeWidth = Math.sqrt(Math.max(0,
                        sphereRadius * sphereRadius - latitudeY * latitudeY))
                    ctx.beginPath()
                    ctx.ellipse(cx, cy + latitudeY, latitudeWidth,
                        sphereRadius * 0.11, 0, 0, Math.PI * 2)
                    ctx.strokeStyle = latitude % 2 === 0
                        ? root.accent.toString() : root.secondary.toString()
                    ctx.stroke()
                }
                root.drawCoreFilaments(ctx, cx, cy, sphereRadius, root.phase,
                    root.boundedEnergy, root.accent, root.secondary)
                ctx.restore()

                ctx.save()
                ctx.globalCompositeOperation = "lighter"
                for (var photon = 0; photon < 4; photon++) {
                    var angle = root.phase * 0.42 + photon * Math.PI * 0.5
                    var photonX = cx + Math.cos(angle) * sphereRadius * 1.36
                    var photonY = cy + Math.sin(angle) * sphereRadius * 0.54
                    var photonRadius = Math.max(1, sphereRadius * 0.045)
                    var photonGlow = ctx.createRadialGradient(
                        photonX, photonY, 0, photonX, photonY, photonRadius * 4)
                    photonGlow.addColorStop(0, "rgba(236,255,255,0.94)")
                    photonGlow.addColorStop(0.24, root.accent.toString())
                    photonGlow.addColorStop(1, "rgba(0,0,0,0)")
                    ctx.globalAlpha = 0.48 + root.boundedEnergy * 0.3
                    ctx.fillStyle = photonGlow
                    ctx.fillRect(photonX - photonRadius * 4,
                        photonY - photonRadius * 4, photonRadius * 8, photonRadius * 8)
                }
                ctx.restore()
            }

            ctx.globalAlpha = 0.14 + root.boundedEnergy * 0.14
            ctx.strokeStyle = root.secondary.toString()
            ctx.lineWidth = 0.8
            ctx.save()
            ctx.translate(cx, cy)
            ctx.scale(1, 0.58)
            for (var orbit = 0; orbit < 3; orbit++) {
                ctx.beginPath()
                ctx.arc(0, 0, Math.min(width * 0.28, height * 0.39) + orbit * 10, 0, Math.PI * 2)
                ctx.stroke()
            }
            ctx.restore()
            ctx.globalAlpha = 1
        }
        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()
    }

    ShaderEffect {
        id: coreShader
        objectName: "livingCoreGpu"
        anchors.fill: parent
        z: 1
        visible: root.hardwareRendering && !root.sculpted
        blending: true
        fragmentShader: Qt.resolvedUrl("shaders/living_core.frag.qsb")
        property real phase: root.phase
        property real energy: root.boundedEnergy
        property real aspect: width / Math.max(1, height)
        property color accentColor: root.accent
        property color secondaryColor: root.secondary
    }

    Connections {
        target: root
        function onEnergyChanged() { aura.requestPaint() }
        function onAccentChanged() { aura.requestPaint() }
        function onSecondaryChanged() { aura.requestPaint() }
        function onSculptedChanged() { aura.requestPaint() }
        function onSculptPhaseChanged() { if (root.sculpted && root.visible) aura.requestPaint() }
        function onFoldChanged() { if (root.sculpted) aura.requestPaint() }
        function onTwistChanged() { if (root.sculpted) aura.requestPaint() }
        function onSpreadChanged() { if (root.sculpted) aura.requestPaint() }
        function onComplexityChanged() { if (root.sculpted) aura.requestPaint() }
        function onVisibleChanged() { if (root.visible) aura.requestPaint() }
    }

    Connections {
        target: coreShader
        function onStatusChanged() { aura.requestPaint() }
    }

    Item {
        id: outerOrbit
        visible: !root.sculpted
        width: parent.width * 0.86
        height: parent.height * 0.52
        anchors.centerIn: parent
        rotation: root.phase * 20
        Rectangle {
            width: 7 + root.boundedEnergy * 2
            height: width
            radius: width / 2
            x: outerOrbit.width * 0.14
            y: outerOrbit.height / 2 - height / 2
            color: root.accent
            border.width: 1
            border.color: "#DFFFFFFF"
        }
    }

    Item {
        id: innerOrbit
        visible: !root.sculpted
        width: parent.width * 0.66
        height: parent.height * 0.38
        anchors.centerIn: parent
        rotation: 360 - root.phase * 27
        Rectangle {
            width: 5
            height: width
            radius: width / 2
            x: innerOrbit.width * 0.88
            y: innerOrbit.height / 2 - height / 2
            color: root.secondary
            border.width: 1
            border.color: "#DFFFFFFF"
        }
    }

    Image {
        id: coreMark
        anchors.fill: parent
        anchors.margins: root.sculpted ? Math.min(root.width, root.height) * 0.37 : 8
        z: 2
        source: root.logoSource
        sourceSize.width: 180
        sourceSize.height: 180
        fillMode: Image.PreserveAspectFit
        smooth: true
        scale: root.sculpted ? 1 : root.animateCore ? 1 + (0.012 + root.boundedEnergy * 0.024) * root.breathWave : 1
    }

    Timer {
        interval: 33
        repeat: true
        running: root.animateCore && (root.sculpted || !root.sharedClock)
        onTriggered: {
            if (!root.sharedClock) root.localPhase = (root.localPhase + 0.033) % 4096
            // WebEngine reports at 100ms intervals. Ease the sampled phase at
            // 30fps without extrapolating beyond confirmed clock updates.
            if (root.sculpted && Math.abs(root.sculptTarget - root.sculptPhase) > 0.0001)
                root.sculptPhase += (root.sculptTarget - root.sculptPhase) * (1 - Math.exp(-14 * 0.033))
        }
    }

    onPhaseChanged: if (!sculpted && !useGpuCore && active && visible) aura.requestPaint()

    onOrganismStateChanged: aura.requestPaint()
    onMotionEnabledChanged: aura.requestPaint()
    onActiveChanged: aura.requestPaint()
}
