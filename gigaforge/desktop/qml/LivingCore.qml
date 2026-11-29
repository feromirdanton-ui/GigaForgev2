import QtQuick

Item {
    id: root

    property real energy: 0.14
    property bool active: true
    property bool motionEnabled: true
    property string organismState: "awake"
    property color accent: "#0D9488"
    property color secondary: "#3B5BDB"
    property string logoSource: "../../assets/gigaforge-mark.png"
    property real glowPulse: 0.46
    property real phase: 0

    readonly property real boundedEnergy: Math.max(0, Math.min(1, energy))
    readonly property int orbitDuration: organismState === "attention" ? 5200
        : organismState === "executing" ? 6500
        : organismState === "exploring" ? 7600
        : organismState === "thinking" ? 10500
        : organismState === "completed" ? 13500
        : organismState === "dormant" ? 26000 : 18000
    readonly property int breathDuration: organismState === "attention" ? 850
        : organismState === "executing" ? 1300
        : organismState === "exploring" ? 1800
        : organismState === "thinking" ? 2500
        : organismState === "completed" ? 1700
        : organismState === "dormant" ? 6000 : 3500
    readonly property real glowRange: organismState === "attention" ? 0.24
        : organismState === "executing" ? 0.22
        : organismState === "exploring" ? 0.18
        : organismState === "thinking" ? 0.15
        : organismState === "completed" ? 0.16 : 0.1
    readonly property bool hardwareRendering: GraphicsInfo.api !== GraphicsInfo.Software
        && GraphicsInfo.api !== GraphicsInfo.Null
        && GraphicsInfo.api !== GraphicsInfo.Unknown
    // On native multi-window RHI setups the shader can draw while status stays
    // Uncompiled; only an explicit shader error should activate the Canvas core.
    readonly property bool shaderFailed: coreShader.status === ShaderEffect.Error
    readonly property bool useGpuCore: hardwareRendering && !shaderFailed
    readonly property string rendererName: useGpuCore ? "Qt Quick GPU · QSB" : "Canvas 2D"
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

    Canvas {
        id: aura
        anchors.fill: parent
        opacity: 0.58 + root.glowPulse * root.glowRange
        onPaint: {
            var ctx = getContext("2d")
            ctx.reset()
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
        visible: root.hardwareRendering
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
    }

    Connections {
        target: coreShader
        function onStatusChanged() { aura.requestPaint() }
    }

    Item {
        id: outerOrbit
        width: parent.width * 0.86
        height: parent.height * 0.52
        anchors.centerIn: parent
        NumberAnimation on rotation {
            id: outerOrbitMotion
            running: root.motionEnabled && root.active
            loops: Animation.Infinite
            from: 0
            to: 360
            duration: root.orbitDuration
        }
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
        width: parent.width * 0.66
        height: parent.height * 0.38
        anchors.centerIn: parent
        NumberAnimation on rotation {
            id: innerOrbitMotion
            running: root.motionEnabled && root.active
            loops: Animation.Infinite
            from: 360
            to: 0
            duration: Math.round(root.orbitDuration * 0.72)
        }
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
        anchors.margins: 8
        z: 2
        source: root.logoSource
        sourceSize.width: 180
        sourceSize.height: 180
        fillMode: Image.PreserveAspectFit
        smooth: true
        scale: 1
        SequentialAnimation {
            id: coreBreathing
            running: root.motionEnabled && root.active
            loops: Animation.Infinite
            onStopped: coreMark.scale = 1
            NumberAnimation {
                target: coreMark
                property: "scale"
                to: 1.012 + root.boundedEnergy * 0.024
                duration: root.breathDuration
                easing.type: Easing.InOutSine
            }
            NumberAnimation {
                target: coreMark
                property: "scale"
                to: 1
                duration: root.breathDuration
                easing.type: Easing.InOutSine
            }
        }
    }

    SequentialAnimation {
        id: coreGlow
        running: root.motionEnabled && root.active
        loops: root.organismState === "completed" ? 1 : Animation.Infinite
        onStopped: root.glowPulse = root.organismState === "completed" ? 0.36 : 0.46
        NumberAnimation {
            target: root
            property: "glowPulse"
            to: 0.9
            duration: root.breathDuration
            easing.type: Easing.InOutSine
        }
        NumberAnimation {
            target: root
            property: "glowPulse"
            to: 0.36
            duration: root.breathDuration
            easing.type: Easing.InOutSine
        }
    }

    Timer {
        interval: 33
        repeat: true
        running: root.motionEnabled && root.active && root.visible
        onTriggered: {
            root.phase = (root.phase + 0.033) % 4096
            if (!root.useGpuCore)
                aura.requestPaint()
        }
    }

    onOrganismStateChanged: {
        aura.requestPaint()
        if (motionEnabled && active) {
            outerOrbitMotion.restart()
            innerOrbitMotion.restart()
            coreBreathing.restart()
            coreGlow.restart()
        }
    }
    onMotionEnabledChanged: {
        if (!motionEnabled) {
            glowPulse = 0.46
            coreMark.scale = 1
        }
    }
    onActiveChanged: {
        if (!active) {
            glowPulse = 0.46
            coreMark.scale = 1
        }
    }
}
