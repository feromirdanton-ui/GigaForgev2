import QtQuick
import QtQuick.Window

Item {
    id: root
    objectName: "livingField"

    property string themeName: "pearl"
    property bool motionEnabled: true
    property bool active: true
    property real energyLevel: 0.18
    property color stateColor: "#28E8C5"
    property real phase: 0
    property int loadPressure: 0
    property int qualityWindowSamples: 0
    property int recoveryWindows: 0
    property int overloadSamples: 0
    property int stableSamples: 0
    property real lastFrameAt: 0
    property real pointerX: 0.5
    property real pointerY: 0.48
    property real pointerStrength: 0

    readonly property color energyColor: themeName === "graphite" ? "#28E8C5"
        : themeName === "verdant" ? "#44C6A0" : "#40B8AE"
    readonly property color secondaryEnergyColor: themeName === "graphite" ? "#4D9FFF"
        : themeName === "verdant" ? "#75CDE0" : "#7FA8E8"
    readonly property color tertiaryEnergyColor: themeName === "graphite" ? "#A58BFA"
        : themeName === "verdant" ? "#B5A0E8" : "#B4A2E5"

    readonly property bool hardwareRendering: GraphicsInfo.api !== GraphicsInfo.Software
        && GraphicsInfo.api !== GraphicsInfo.Null
        && GraphicsInfo.api !== GraphicsInfo.Unknown
    // Native multi-window RHI scenes can draw a valid QSB while Qt keeps the
    // status at Uncompiled. Fall back only for an explicit shader error.
    readonly property bool useGpuField: hardwareRendering
        && gpuField.status !== ShaderEffect.Error
    readonly property string rendererName: useGpuField ? "Qt Quick GPU · QSB"
        : hardwareRendering && gpuField.status === ShaderEffect.Error
            ? "Canvas 2D · QSB fallback" : "Canvas 2D"
    readonly property real deviceScale: Window.window ? Math.max(1, Window.window.devicePixelRatio) : 1
    readonly property real estimatedPixels: Math.max(1, width * height * deviceScale * deviceScale)
    readonly property real qualityScale: loadPressure === 0 ? 1.0
        : loadPressure === 1 ? 0.90 : 0.78
    readonly property real renderPixelBudget: useGpuField ? 2800000 : 1250000
    readonly property real renderScale: Math.min(1,
        Math.sqrt(renderPixelBudget / estimatedPixels)) * qualityScale
    readonly property real fiberBudget: loadPressure === 0 ? 1.0
        : loadPressure === 1 ? 0.92 : 0.82
    readonly property real particleBudget: loadPressure === 0 ? 1.0
        : loadPressure === 1 ? 0.78 : 0.55
    readonly property real opticsBudget: loadPressure === 0 ? 1.0
        : loadPressure === 1 ? 0.82 : 0.60
    readonly property real anatomyBudget: loadPressure === 0 ? 1.0
        : loadPressure === 1 ? 0.88 : 0.72
    readonly property real detailLevel: Math.max(0.34,
        (estimatedPixels > 2200000 ? 0.48 : estimatedPixels > 1050000 ? 0.72 : 1.0)
        * (loadPressure === 0 ? 1.0 : loadPressure === 1 ? 0.92 : 0.84))
    readonly property int baseFrameInterval: estimatedPixels > 2200000 ? 50
        : estimatedPixels > 1050000 ? 40 : 33
    readonly property int frameInterval: Math.round(baseFrameInterval
        * (loadPressure === 0 ? 1.0 : loadPressure === 1 ? 1.25 : 1.55))
    readonly property string qualityState: loadPressure === 0 ? "full"
        : loadPressure === 1 ? "reduced" : "economy"
    readonly property real fieldIntensity: themeName === "graphite" ? 0.86
        : themeName === "verdant" ? 0.72 : 0.55
    readonly property bool windowActive: !Window.window || Window.window.active
    readonly property bool shouldAnimate: motionEnabled && active && visible && windowActive

    function resetAdaptiveSampler() {
        lastFrameAt = 0
        qualityWindowSamples = 0
        recoveryWindows = 0
        overloadSamples = 0
        stableSamples = 0
    }

    clip: true
    ShaderEffect {
        id: gpuField
        objectName: "livingFieldGpu"
        anchors.fill: parent
        visible: root.useGpuField
        blending: true
        fragmentShader: "shaders/living_field.frag.qsb"

        property real phase: root.phase
        property real energy: root.energyLevel
        property real fieldIntensity: root.fieldIntensity
        property real detailLevel: root.detailLevel
        property vector4d renderBudget: Qt.vector4d(root.fiberBudget,
            root.particleBudget, root.opticsBudget, root.anatomyBudget)
        property real aspect: width / Math.max(1, height)
        property color energyColor: root.energyColor
        property color secondaryColor: root.secondaryEnergyColor
        property color tertiaryColor: root.tertiaryEnergyColor
        property color stateColor: root.stateColor
        property vector2d pointer: Qt.vector2d(root.pointerX, root.pointerY)
        property real pointerStrength: root.pointerStrength

        layer.enabled: visible
        layer.smooth: true
        layer.textureSize: Qt.size(
            Math.max(1, Math.round(width * root.deviceScale * root.renderScale)),
            Math.max(1, Math.round(height * root.deviceScale * root.renderScale)))
    }

    Canvas {
        id: canvasField
        objectName: "livingFieldCanvasFallback"
        width: Math.max(1, root.width * root.renderScale)
        height: Math.max(1, root.height * root.renderScale)
        scale: root.renderScale > 0 ? 1 / root.renderScale : 1
        transformOrigin: Item.TopLeft
        visible: !root.useGpuField
        z: 2
        renderStrategy: Canvas.Cooperative
        antialiasing: true
        contextType: "2d"

        function rgba(colour, alpha) {
            return "rgba(" + Math.round(colour.r * 255) + ","
                + Math.round(colour.g * 255) + ","
                + Math.round(colour.b * 255) + "," + alpha + ")"
        }

        function glow(ctx, x, y, radius, colour, strength) {
            const gradient = ctx.createRadialGradient(x, y, 0, x, y, radius)
            gradient.addColorStop(0, rgba(colour, strength))
            gradient.addColorStop(1, "rgba(0,0,0,0)")
            ctx.fillStyle = gradient
            ctx.fillRect(x - radius, y - radius, radius * 2, radius * 2)
        }

        function ribbon(ctx, startX, endX, centerY, amplitude, offset, gradient, lineWidth, alpha) {
            const span = Math.max(1, endX - startX)
            ctx.beginPath()
            const motion = root.phase
            ctx.moveTo(startX, centerY + offset + Math.sin(motion * 0.21) * amplitude * 0.08)
            ctx.bezierCurveTo(startX + span * 0.15,
                centerY - amplitude + offset + Math.sin(motion * 0.34 + 0.7) * amplitude * 0.24,
                startX + span * 0.31,
                centerY + amplitude * 0.78 + offset + Math.cos(motion * 0.29 + 1.4) * amplitude * 0.28,
                startX + span * 0.49,
                centerY - amplitude * 0.12 + offset + Math.sin(motion * 0.32 + 2.8) * amplitude * 0.24)
            ctx.bezierCurveTo(startX + span * 0.66,
                centerY - amplitude * 0.95 + offset + Math.cos(motion * 0.31 + 3.4) * amplitude * 0.24,
                startX + span * 0.83,
                centerY + amplitude * 0.9 + offset + Math.sin(motion * 0.27 + 4.9) * amplitude * 0.28,
                endX, centerY + offset * 0.18 + Math.cos(motion * 0.2 + 5.7) * amplitude * 0.08)
            ctx.strokeStyle = gradient
            ctx.lineCap = "round"
            ctx.lineJoin = "round"
            ctx.globalAlpha = alpha * (0.84 + root.energyLevel * 0.16)
            ctx.shadowColor = rgba(root.energyColor, 0.72)
            ctx.shadowBlur = Math.max(8, lineWidth * 3.8)
            ctx.lineWidth = lineWidth * 4.2
            ctx.stroke()
            ctx.shadowBlur = Math.max(4, lineWidth * 1.5)
            ctx.globalAlpha *= 0.76
            ctx.lineWidth = lineWidth
            ctx.stroke()
            ctx.shadowBlur = 0
            ctx.globalAlpha = 1
        }

        function flowFiber(ctx, startX, endX, centerY, amplitude, offset,
                           phaseOffset, gradient, lineWidth, alpha) {
            const span = Math.max(1, endX - startX)
            const motion = root.phase + phaseOffset
            const waveA = Math.sin(motion * 0.27 + 0.8) * amplitude * 0.24
            const waveB = Math.cos(motion * 0.22 + 2.1) * amplitude * 0.22
            const waveC = Math.sin(motion * 0.31 + 4.2) * amplitude * 0.20
            const lane = offset
            ctx.beginPath()
            ctx.moveTo(startX, centerY + lane + Math.sin(motion * 0.20) * amplitude * 0.06)
            ctx.bezierCurveTo(startX + span * 0.17,
                centerY - amplitude * 0.72 + lane + waveA,
                startX + span * 0.31,
                centerY + amplitude * 0.74 + lane + waveB,
                startX + span * 0.49,
                centerY - amplitude * 0.08 + lane + waveC)
            ctx.bezierCurveTo(startX + span * 0.67,
                centerY - amplitude * 0.80 + lane + waveB,
                startX + span * 0.83,
                centerY + amplitude * 0.78 + lane + waveA,
                endX,
                centerY + lane * 0.18 + Math.cos(motion * 0.23 + 1.7) * amplitude * 0.06)
            ctx.strokeStyle = gradient
            ctx.lineCap = "round"
            ctx.lineJoin = "round"
            ctx.globalAlpha = alpha * (0.82 + root.energyLevel * 0.18)
            ctx.shadowColor = rgba(root.energyColor, 0.62)
            ctx.shadowBlur = Math.max(2, lineWidth * 2.8)
            ctx.lineWidth = lineWidth * 2.7
            ctx.stroke()
            ctx.shadowBlur = 0
            ctx.globalAlpha *= 0.86
            ctx.lineWidth = lineWidth * 0.72
            ctx.stroke()
            ctx.globalAlpha = 1
        }

        function cubicY(a, b, c, d, t) {
            const inverse = 1 - t
            return inverse * inverse * inverse * a
                + 3 * inverse * inverse * t * b
                + 3 * inverse * t * t * c
                + t * t * t * d
        }

        function flowY(x, startX, endX, centerY, amplitude, offset, phaseOffset) {
            const span = Math.max(1, endX - startX)
            const motion = root.phase + phaseOffset
            const waveA = Math.sin(motion * 0.27 + 0.8) * amplitude * 0.24
            const waveB = Math.cos(motion * 0.22 + 2.1) * amplitude * 0.22
            const waveC = Math.sin(motion * 0.31 + 4.2) * amplitude * 0.20
            const start = centerY + offset + Math.sin(motion * 0.20) * amplitude * 0.06
            const firstPeak = centerY - amplitude * 0.72 + offset + waveA
            const firstValley = centerY + amplitude * 0.74 + offset + waveB
            const middle = centerY - amplitude * 0.08 + offset + waveC
            const secondPeak = centerY - amplitude * 0.80 + offset + waveB
            const secondValley = centerY + amplitude * 0.78 + offset + waveA
            const end = centerY + offset * 0.18 + Math.cos(motion * 0.23 + 1.7) * amplitude * 0.06
            const progress = Math.max(0, Math.min(1, (x - startX) / span))
            return progress < 0.5
                ? cubicY(start, firstPeak, firstValley, middle, progress * 2)
                : cubicY(middle, secondPeak, secondValley, end, (progress - 0.5) * 2)
        }

        function edgeFiber(ctx, side, lane, gradient, lineWidth, alpha) {
            const inward = side === 0 ? 1 : -1
            const spread = lane - 2
            const motion = root.phase + lane * 0.47 + side * 1.3
            const startX = side === 0 ? width * 0.012 : width * 0.988
            const endX = side === 0
                ? width * (0.19 + lane * 0.018)
                : width * (0.81 - lane * 0.018)
            const startY = height * (0.63 + lane * 0.018)
            const endY = height * (0.965 + Math.sin(motion * 0.21) * 0.012)
            const bend = Math.sin(motion * 0.28) * height * 0.025

            ctx.beginPath()
            ctx.moveTo(startX, startY)
            ctx.bezierCurveTo(
                startX + inward * width * (0.025 + lane * 0.004),
                height * (0.76 + spread * 0.012),
                startX + inward * width * (0.15 + lane * 0.01),
                height * 0.92 + bend,
                endX, endY)
            ctx.strokeStyle = gradient
            ctx.lineCap = "round"
            ctx.lineJoin = "round"
            ctx.globalAlpha = alpha * (0.72 + 0.28 * Math.sin(motion * 0.18 + lane))
            ctx.lineWidth = lineWidth * 3.0
            ctx.stroke()
            ctx.globalAlpha *= 0.72
            ctx.lineWidth *= 0.48
            ctx.stroke()
            ctx.globalAlpha = 1
        }

        function orbitalCurrent(ctx, cx, cy, rx, ry, rotation,
                                colour, lineWidth, alpha) {
            ctx.save()
            ctx.globalCompositeOperation = "lighter"
            ctx.globalAlpha = alpha
            ctx.strokeStyle = rgba(colour, 0.74)
            ctx.lineWidth = lineWidth * 2.8
            ctx.lineCap = "round"
            ctx.beginPath()
            ctx.ellipse(cx, cy, rx, ry, rotation, 0, Math.PI * 2)
            ctx.stroke()
            ctx.globalAlpha *= 0.62
            ctx.strokeStyle = rgba(colour, 0.86)
            ctx.lineWidth = Math.max(0.45, lineWidth * 0.58)
            ctx.stroke()
            ctx.restore()
        }

        function photon(ctx, x, y, radius, colour, strength) {
            const halo = ctx.createRadialGradient(x, y, 0, x, y, radius * 3.8)
            halo.addColorStop(0, rgba(colour, strength * 0.48))
            halo.addColorStop(0.34, rgba(colour, strength * 0.20))
            halo.addColorStop(1, "rgba(0,0,0,0)")

            ctx.save()
            ctx.globalCompositeOperation = "lighter"
            ctx.globalAlpha = 1
            ctx.fillStyle = halo
            ctx.fillRect(x - radius * 3.8, y - radius * 3.8,
                radius * 7.6, radius * 7.6)

            const trail = ctx.createLinearGradient(x - radius * 7, y, x, y)
            trail.addColorStop(0, "rgba(0,0,0,0)")
            trail.addColorStop(0.66, rgba(colour, strength * 0.10))
            trail.addColorStop(1, rgba(colour, strength * 0.42))
            ctx.strokeStyle = trail
            ctx.lineWidth = Math.max(0.7, radius * 0.24)
            ctx.beginPath()
            ctx.moveTo(x - radius * 7, y)
            ctx.lineTo(x, y)
            ctx.stroke()

            ctx.fillStyle = "rgba(235,255,255," + Math.min(1, strength * 0.85) + ")"
            ctx.beginPath()
            ctx.arc(x, y, Math.max(0.8, radius * 0.34), 0, Math.PI * 2)
            ctx.fill()
            ctx.restore()
        }

        onPaint: {
            const ctx = getContext("2d")
            ctx.reset()
            ctx.globalCompositeOperation = "lighter"

            const palette = ctx.createLinearGradient(0, 0, width, 0)
            palette.addColorStop(0, rgba(root.energyColor, 0))
            palette.addColorStop(0.34, rgba(root.energyColor, 0.78))
            palette.addColorStop(0.46, rgba(root.secondaryEnergyColor, 0.82))
            palette.addColorStop(0.62, rgba(root.tertiaryEnergyColor, 0.82))
            palette.addColorStop(1, rgba(root.energyColor, 0))

            const phase = root.phase
            const textClearStart = width * 0.48
            const topY = height * (0.16 + Math.sin(phase * 0.24) * 0.014)
            const amplitude = Math.min(height * 0.082, 70)
            ribbon(ctx, textClearStart, width, topY, amplitude * 0.76, 0, palette,
                Math.max(0.9, width * 0.00125), root.fieldIntensity * 0.58)
            const upperBaseCount = root.detailLevel > 0.72 ? 9 : root.detailLevel > 0.48 ? 6 : 4
            const upperCount = Math.max(3, Math.round(upperBaseCount * root.fiberBudget))
            for (let lane = 0; lane < upperCount; lane++) {
                const spread = lane - (upperCount - 1) * 0.5
                flowFiber(ctx, width * 0.46, width, topY, amplitude * 0.72,
                    spread * height * 0.008, spread * 0.12, palette,
                    Math.max(0.68, width * 0.00068), root.fieldIntensity * 0.42)
            }

            const photonBaseCount = root.detailLevel > 0.72 ? 5 : root.detailLevel > 0.48 ? 3 : 1
            const photonCount = Math.max(1, Math.round(photonBaseCount * root.particleBudget))
            for (let index = 0; index < photonCount; index++) {
                const progress = 0.5 + ((phase * 0.055 + index * 0.193) % 0.5)
                const x = width * progress
                const lane = index % upperCount
                const spread = lane - (upperCount - 1) * 0.5
                const y = flowY(x, width * 0.46, width, topY, amplitude * 0.72,
                    spread * height * 0.008, spread * 0.12)
                const colour = progress > 0.76 ? root.tertiaryEnergyColor : root.secondaryEnergyColor
                photon(ctx, x, y, Math.max(2.2, Math.min(width, height) * 0.0048),
                    colour, root.fieldIntensity * root.particleBudget
                        * (0.58 + root.energyLevel * 0.24))
            }

            const midY = height * (0.50 + Math.sin(phase * 0.18) * 0.022)
            if (root.detailLevel > 0.56) {
                for (let lane = 0; lane < 4; lane++) {
                    const spread = lane - 1.5
                    flowFiber(ctx, width * 0.12, width * 0.94, midY,
                        Math.min(height * 0.054, 44), spread * height * 0.006,
                        1.2 + spread * 0.12, palette,
                        Math.max(0.56, width * 0.00056),
                        root.fieldIntensity * root.fiberBudget * 0.22)
                }
            }

            // Orbiting currents frame the living core; paired edge braids add
            // depth without sending bright strands through the text column.
            const coreX = width * 0.77
            const coreY = height * 0.19
            const orbitBaseX = Math.min(width * 0.12, height * 0.22)
            const orbitBaseY = Math.min(height * 0.09, width * 0.07)
            const orbitCount = Math.max(1, Math.ceil(3 * root.opticsBudget))
            for (let orbit = 0; orbit < orbitCount; orbit++) {
                const factor = 0.72 + orbit * 0.22
                const orbitColour = orbit === 1
                    ? root.tertiaryEnergyColor : root.secondaryEnergyColor
                orbitalCurrent(ctx, coreX, coreY, orbitBaseX * factor,
                    orbitBaseY * (1.16 - orbit * 0.06),
                    Math.sin(phase * 0.11 + orbit) * 0.16 + (orbit - 1) * 0.18,
                    orbitColour, Math.max(0.58, width * 0.00048),
                    root.fieldIntensity * root.opticsBudget * (0.14 - orbit * 0.018))
            }
            const orbitAngle = phase * 0.21
            const orbitSparkX = coreX + Math.cos(orbitAngle) * orbitBaseX * 0.92
            const orbitSparkY = coreY + Math.sin(orbitAngle) * orbitBaseY * 1.08
            ctx.fillStyle = rgba(root.secondaryEnergyColor, 0.92)
            ctx.beginPath()
            ctx.arc(orbitSparkX, orbitSparkY,
                Math.max(1.15, Math.min(width, height) * 0.0024), 0, Math.PI * 2)
            ctx.fill()
            if (root.detailLevel > 0.48 && root.opticsBudget > 0.55) {
                ctx.fillStyle = rgba(root.tertiaryEnergyColor, 0.84)
                ctx.beginPath()
                ctx.arc(coreX + Math.cos(orbitAngle + Math.PI) * orbitBaseX * 0.92,
                    coreY + Math.sin(orbitAngle + Math.PI) * orbitBaseY * 1.08,
                    Math.max(0.95, Math.min(width, height) * 0.0019), 0, Math.PI * 2)
                ctx.fill()
            }

            const lowerY = height * (0.985 + Math.sin(phase * 0.19) * 0.008)
            ribbon(ctx, width * 0.04, width, lowerY, Math.min(height * 0.034, 32),
                -height * 0.01, palette, Math.max(0.75, width * 0.0010),
                root.fieldIntensity * root.fiberBudget * 0.41)
            const lowerBaseCount = root.detailLevel > 0.72 ? 7 : root.detailLevel > 0.48 ? 5 : 4
            const lowerCount = Math.max(3, Math.round(lowerBaseCount * root.fiberBudget))
            for (let lane = 0; lane < lowerCount; lane++) {
                const spread = lane - (lowerCount - 1) * 0.5
                flowFiber(ctx, 0, width, lowerY, Math.min(height * 0.042, 38),
                    spread * height * 0.008, 2.3 + spread * 0.12, palette,
                    Math.max(0.68, width * 0.00068),
                    root.fieldIntensity * root.fiberBudget * 0.36)
            }

            const edgeBaseCount = root.detailLevel > 0.72 ? 5 : root.detailLevel > 0.48 ? 4 : 3
            const edgeCount = Math.max(2, Math.round(edgeBaseCount * root.anatomyBudget))
            for (let lane = 0; lane < edgeCount; lane++) {
                edgeFiber(ctx, 0, lane, palette,
                    Math.max(0.62, width * 0.00062),
                    root.fieldIntensity * root.anatomyBudget * 0.29)
                edgeFiber(ctx, 1, lane, palette,
                    Math.max(0.62, width * 0.00062),
                    root.fieldIntensity * root.anatomyBudget * 0.25)
            }

            glow(ctx, width * 0.76, height * 0.2, Math.min(width, height) * 0.25,
                root.energyColor, root.fieldIntensity * root.opticsBudget
                    * (0.045 + root.energyLevel * 0.045))
            glow(ctx, width * 0.82, height * 0.18, Math.min(width, height) * 0.12,
                root.stateColor, root.fieldIntensity * root.opticsBudget * 0.025)
            glow(ctx, width * 0.68, height * 0.17, Math.min(width, height) * 0.17,
                root.tertiaryEnergyColor, root.fieldIntensity * root.opticsBudget * 0.085)
            if (root.detailLevel > 0.5 && root.opticsBudget > 0.5) {
                glow(ctx, width * 0.93, height * 0.72, Math.min(width, height) * 0.2,
                    root.secondaryEnergyColor, root.fieldIntensity * root.opticsBudget * 0.045)
            }
            const pulseX = width * (0.48 + ((phase * 0.055) % 1) * 0.5)
            const pulseY = topY + Math.sin(phase * 0.58) * amplitude * 0.55
            const pulseColor = pulseX > width * 0.64
                ? root.tertiaryEnergyColor : root.secondaryEnergyColor
            glow(ctx, pulseX, pulseY, Math.min(width, height) * 0.055,
                pulseColor, root.fieldIntensity * root.opticsBudget
                    * (0.13 + root.energyLevel * 0.12))
            if (root.pointerStrength > 0.01) {
                glow(ctx, root.pointerX * width, root.pointerY * height,
                    Math.min(width, height) * 0.18,
                    root.secondaryEnergyColor,
                    root.fieldIntensity * root.pointerStrength * 0.18)
            }

            ctx.globalCompositeOperation = "source-over"
        }

        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()
        onVisibleChanged: if (visible) requestPaint()
    }

    Timer {
        id: pointerFade
        interval: 35
        repeat: true
        running: root.motionEnabled && root.active && root.pointerStrength > 0
        onTriggered: root.pointerStrength = Math.max(0, root.pointerStrength - 0.04)
    }

    HoverHandler {
        enabled: root.motionEnabled && root.active
        onPointChanged: {
            if (!hovered)
                return
            root.pointerX = Math.max(0, Math.min(1, point.position.x / Math.max(1, root.width)))
            root.pointerY = Math.max(0, Math.min(1, point.position.y / Math.max(1, root.height)))
            root.pointerStrength = 1
        }
        onHoveredChanged: if (!hovered) root.pointerStrength = 0
    }

    Timer {
        interval: root.frameInterval
        repeat: true
        running: root.shouldAnimate
        onTriggered: {
            const now = Date.now()
            const expected = root.frameInterval
            const elapsed = root.lastFrameAt > 0 ? Math.max(0, now - root.lastFrameAt) : expected
            root.lastFrameAt = now

            // Adapt after repeated stalls. Recover when at least 36 of the last
            // 48 samples fit the budget, tolerating occasional scheduler jitter.
            root.qualityWindowSamples += 1
            if (elapsed > expected * 4) {
                // One long pause can be a resize or app switch; repeated long
                // pauses count as severe pressure without overreacting once.
                root.overloadSamples = Math.min(3, root.overloadSamples + 2)
            } else if (elapsed > expected * 1.55) {
                root.overloadSamples += 1
            } else {
                root.overloadSamples = 0
            }
            if (elapsed < expected * 1.38)
                root.stableSamples += 1

            if (root.overloadSamples >= 3) {
                if (root.loadPressure < 2) {
                    root.loadPressure += 1
                    root.qualityWindowSamples = 0
                    root.stableSamples = 0
                    root.recoveryWindows = 0
                }
                root.overloadSamples = 0
            } else if (root.qualityWindowSamples >= 48) {
                if (root.stableSamples >= 36 && root.loadPressure > 0) {
                    if (root.loadPressure > 1) {
                        root.loadPressure -= 1
                        root.recoveryWindows = 0
                    } else {
                        root.recoveryWindows += 1
                        if (root.recoveryWindows >= 2) {
                            root.loadPressure = 0
                            root.recoveryWindows = 0
                        }
                    }
                } else {
                    root.recoveryWindows = 0
                }
                root.qualityWindowSamples = 0
                root.stableSamples = 0
            }

            root.phase = (root.phase + Math.min(elapsed, 250) / 1000) % 4096
        }
    }

    Connections {
        target: root
        function onEnergyLevelChanged() { canvasField.requestPaint() }
        function onEnergyColorChanged() { canvasField.requestPaint() }
        function onSecondaryEnergyColorChanged() { canvasField.requestPaint() }
        function onTertiaryEnergyColorChanged() { canvasField.requestPaint() }
        function onStateColorChanged() { canvasField.requestPaint() }
        function onThemeNameChanged() { canvasField.requestPaint() }
        function onPointerStrengthChanged() { canvasField.requestPaint() }
        function onPhaseChanged() {
            if (!root.useGpuField)
                canvasField.requestPaint()
        }
    }

    Connections {
        target: gpuField
        function onStatusChanged() { canvasField.requestPaint() }
    }

    onMotionEnabledChanged: {
        if (!motionEnabled)
            phase = 0
        if (!motionEnabled) {
            pointerStrength = 0
            loadPressure = 0
            recoveryWindows = 0
        }
        resetAdaptiveSampler()
    }
    onActiveChanged: {
        resetAdaptiveSampler()
        if (!active)
            pointerStrength = 0
    }
    onVisibleChanged: resetAdaptiveSampler()
    onWindowActiveChanged: resetAdaptiveSampler()
    onWidthChanged: resetAdaptiveSampler()
    onHeightChanged: resetAdaptiveSampler()
}
