import QtQuick
import QtQuick.Window

import "JubileeReference.js" as JubileeReference

Item {
    id: root
    objectName: "livingField"

    property string themeName: "pearl"
    property var beamPalette: []
    property bool motionEnabled: true
    property bool active: true
    property var visualSettings: ({})
    property string workMode: ""
    property bool typing: false
    property bool reading: false
    property string organismState: "awake"
    property var semanticActivity: ({})
    property int photonicClickId: 0
    property var photonicClicks: []
    // Set by the real Qt launcher, not by isolated QML tests. An unavailable
    // optional WebEngine module must never prevent the native shell loading.
    property bool referenceAllowed: typeof referenceWebEngineAvailable !== "undefined" && referenceWebEngineAvailable
    property string referenceFailure: ""
    readonly property bool safeGraphics: setting("safeGraphics", false) === true
    readonly property bool conservativeGraphics: safeGraphics || referenceFailure.length > 0
    // A material change is a paint update, not a renderer change. In particular
    // switching dark/light must not tear down the WebEngine profile or its clock.
    readonly property bool knownMaterial: ["jubilee", "graphite", "verdant", "pearl"].indexOf(themeName) >= 0
    readonly property bool referenceRequested: knownMaterial && !safeGraphics && Number(setting("intensity", 100)) > 0
        && ["auto", "reference", "reference-canvas"].indexOf(String(setting("renderer", "auto"))) >= 0
    readonly property bool useReferenceField: referenceLoader.status === Loader.Ready
        && referenceLoader.item && referenceLoader.item.usable && !referenceLoader.item.failed
    readonly property real displayPhase: useReferenceField ? referenceLoader.item.referencePhase : phase
    readonly property real displayPulse: useReferenceField ? referenceLoader.item.referencePulse : phase
    readonly property string displayTint: useReferenceField ? referenceLoader.item.referenceTint : ""
    readonly property real contextCalm: setting("adaptive", "auto") === "off" ? 1
        : 1 - Math.min(1, Math.max(0, Number(setting("readingCalm", 85)) / 150))
            * (typing ? 0.62 : workMode === "files" || workMode === "settings" ? 0.48
                : setting("adaptive", "auto") === "calm" ? 0.42 : 0)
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
    property real memoryGlow: 0
    property real previousEnergyLevel: 0
    property var sceneTargets: ({})
    property var sceneRectCache: ({})
    property int sceneRectPass: 0
    property var interactions: []
    // Only immutable centerline geometry is cached, never animated force or phase.
    property var routeGeometryCache: ({})
    property int routeGeometryCacheSize: 0
    property int routeGeometryHits: 0
    property int routeGeometryMisses: 0
    function clearRouteGeometryCache() {
        routeGeometryCache = ({})
        routeGeometryCacheSize = 0
    }
    property int sceneGeometryRevision: 0
    property string gpuMaskGeometryKey: ""
    property string sceneTargetGeometryKey: ""
    readonly property var heroProtectionNames: ["heroEyebrow", "heroTitle", "heroSubtitle",
        "heroMicro", "heroCoreTitle", "heroCoreSubtitle", "heroState", "heroStateBar"]
    readonly property var forgeProtectionNames: ["forgeHeadingText", "overviewTeamStatus"]
    readonly property var sceneTargetNames: ["chatHistoryPanel", "mainWorkspacePane", "contextPane",
        "contextTabs", "topbarNavigationRow", "sidebarPrimaryNavigation", "sidebarProjectNavigation",
        "chatHistoryList", "pageHeading", "overviewLivingCore", "conversationLivingCore", "heroCore",
        "overviewHeroStrip", "taskComposerPanel", "taskComposer", "forgeChatPane", "chatTranscript",
        "forgeWorkspaceTabs", "forgeTaskProgressStrip", "forgeAgentNetwork",
        "agentNetworkPanel", "agentNetworkGraph", "agentNetworkCore", "agentNetworkCoreLabel",
        "agentNetworkHeader", "agentNetworkSummary", "agentNetworkTabs", "forgeConversationHeader",
        "chatWelcomeHero", "forgeStarterGrid",
        "agentNetworkNode_0", "agentNetworkNode_1", "agentNetworkNode_2",
        "agentNetworkNode_3", "agentNetworkNode_4", "agentNetworkNode_5"].concat(heroProtectionNames, forgeProtectionNames)
    function protectedSceneNames() {
        const hero = sceneItemRect("overviewHeroStrip")
        return ["topbarNavigationRow", "sidebarPrimaryNavigation", "sidebarProjectNavigation",
            "chatHistoryList", "chatHistoryPanel", "contextTabs", "contextPane", "chatTranscript",
            "forgeWorkspaceTabs", "forgeTaskProgressStrip", "taskComposer"]
            .concat(hero ? heroProtectionNames : workMode === "forge"
                && sceneItemRect("forgeHeadingText") && sceneItemRect("overviewLivingCore")
                ? forgeProtectionNames : ["pageHeading"])
    }
    readonly property int sceneInteractionCount: interactions.length

    // Accept only the five opaque sRGB stops supplied by the native shell.
    // Isolated/legacy fields without a material retain their own visual profile.
    readonly property var materialOptics: {
        if (!knownMaterial || !Array.isArray(beamPalette) || beamPalette.length !== 5)
            return null
        const stops = []
        for (const stop of beamPalette) {
            if (typeof stop !== "string" || !/^#[0-9a-fA-F]{6}$/.test(stop)) return null
            stops.push(stop)
        }
        return {theme: themeName, stops: stops}
    }
    readonly property var resolvedPalette: materialOptics ? materialOptics.stops
        : JubileeReference.paletteFor(visualSettings)
    readonly property color energyColor: Qt.color(String(resolvedPalette[0]))
    readonly property color secondaryEnergyColor: Qt.color(String(
        resolvedPalette[Math.round((resolvedPalette.length - 1) * 1 / 4)]))
    readonly property color tertiaryEnergyColor: Qt.color(String(
        resolvedPalette[Math.round((resolvedPalette.length - 1) * 2 / 4)]))
    readonly property color fourthEnergyColor: Qt.color(String(
        resolvedPalette[Math.round((resolvedPalette.length - 1) * 3 / 4)]))
    readonly property color fifthEnergyColor: Qt.color(String(
        resolvedPalette[Math.round((resolvedPalette.length - 1) * 4 / 4)]))

    function setting(key, fallback) {
        const value = visualSettings ? visualSettings[key] : undefined
        if (value === undefined || value === null)
            return fallback
        const numeric = Number(value)
        return typeof fallback === "number" && Number.isNaN(numeric) ? fallback : value
    }

    function collectSceneTargets(item, targets) {
        if (!item)
            return
        const names = sceneTargetNames
        const name = String(item.objectName || "")
        if (names.indexOf(name) >= 0
                && (!targets[name] || (!targets[name].visible && item.visible)))
            targets[name] = item
        const children = item.children || []
        for (let index = 0; index < children.length; index++)
            collectSceneTargets(children[index], targets)
    }

    function refreshSceneTargets() {
        const currentWindow = Window.window
        if (!currentWindow || !currentWindow.contentItem)
            return
        const targets = ({})
        collectSceneTargets(currentWindow.contentItem, targets)
        let identityChanged = false
        for (let i = 0; i < sceneTargetNames.length; i++) {
            const name = sceneTargetNames[i]
            if (targets[name] !== sceneTargets[name]) { identityChanged = true; break }
        }
        if (identityChanged) sceneTargets = targets
        const parts = [width, height, renderScale, workMode]
        for (let i = 0; i < sceneTargetNames.length; i++) {
            const r = sceneItemRect(sceneTargetNames[i])
            parts.push(r ? [r.x, r.y, r.width, r.height].map(function(v) {
                return Math.round(v * 2) / 2
            }).join(",") : "-")
        }
        const key = parts.join("|")
        if (identityChanged || key !== sceneTargetGeometryKey) {
            sceneTargetGeometryKey = key
            sceneGeometryRevision++
            if (!useReferenceField && !useGpuField) canvasField.requestPaint()
        }
    }

    function requestGpuMaskPaint() {
        if (!useGpuField) return
        beginSceneRectPass()
        const names = ["pageHeading", "forgeChatPane", "forgeAgentNetwork",
            "contextPane", "taskComposerPanel", "topbarNavigationRow",
            "sidebarPrimaryNavigation", "sidebarProjectNavigation",
            "chatHistoryList", "chatHistoryPanel", "contextTabs",
            "chatTranscript", "forgeWorkspaceTabs", "forgeTaskProgressStrip",
            "taskComposer"].concat(heroProtectionNames, forgeProtectionNames)
        const parts = [gpuMaskCanvas.width, gpuMaskCanvas.height, renderScale, workMode]
        for (let index = 0; index < names.length; index++) {
            const rect = sceneRect(names[index])
            parts.push(names[index], rect
                ? [rect.x, rect.y, rect.width, rect.height]
                    .map(function(value) { return Math.round(value * 100) / 100 })
                    .join(",")
                : "-")
        }
        const nextKey = parts.join("|")
        if (nextKey === gpuMaskGeometryKey)
            return
        gpuMaskGeometryKey = nextKey
        gpuMaskCanvas.requestPaint()
    }

    function beginSceneRectPass() {
        sceneRectPass++
        sceneRectCache = ({})
    }

    function sceneRect(name) {
        if (sceneRectCache[name])
            return sceneRectCache[name]
        const item = sceneTargets[name]
        if (!item || !item.visible || item.width <= 0 || item.height <= 0)
            return null
        const topLeft = item.mapToItem(canvasField, 0, 0)
        const bottomRight = item.mapToItem(canvasField, item.width, item.height)
        const rect = {
            x: topLeft.x,
            y: topLeft.y,
            width: bottomRight.x - topLeft.x,
            height: bottomRight.y - topLeft.y,
            right: bottomRight.x,
            bottom: bottomRight.y,
            centerX: (topLeft.x + bottomRight.x) * 0.5,
            centerY: (topLeft.y + bottomRight.y) * 0.5
        }
        sceneRectCache[name] = rect
        return rect
    }

    function drawRoundedMaskRect(ctx, rect, radius) {
        const x = rect.x
        const y = rect.y
        const width = rect.width
        const height = rect.height
        const r = Math.max(0, Math.min(radius, width * 0.5, height * 0.5))
        ctx.beginPath()
        ctx.moveTo(x + r, y)
        ctx.lineTo(x + width - r, y)
        ctx.quadraticCurveTo(x + width, y, x + width, y + r)
        ctx.lineTo(x + width, y + height - r)
        ctx.quadraticCurveTo(x + width, y + height, x + width - r, y + height)
        ctx.lineTo(x + r, y + height)
        ctx.quadraticCurveTo(x, y + height, x, y + height - r)
        ctx.lineTo(x, y + r)
        ctx.quadraticCurveTo(x, y, x + r, y)
        ctx.closePath()
    }

    function eraseReadingMask(ctx, rect, textMask, scale) {
        if (rect.width < 1 || rect.height < 1) return
        const inset = textMask ? -3 * scale : Math.min(4 * scale, rect.width / 4, rect.height / 4)
        const box = {x: rect.x + inset, y: rect.y + inset,
            width: rect.width - 2 * inset, height: rect.height - 2 * inset}
        drawRoundedMaskRect(ctx, box, 7 * scale)
        // Three nested soft edge bands. Protected interior is unchanged.
        // Destination-out only; no offscreen blur allocation per panel.
        ctx.strokeStyle = "#000000"
        ctx.globalAlpha = textMask ? 0.09 : 0.06; ctx.lineWidth = 26 * scale; ctx.stroke()
        ctx.globalAlpha = textMask ? 0.17 : 0.11; ctx.lineWidth = 16 * scale; ctx.stroke()
        ctx.globalAlpha = textMask ? 0.32 : 0.20; ctx.lineWidth = 7 * scale; ctx.stroke()
        ctx.globalAlpha = textMask ? 1 : 0.88
        ctx.fill()
    }

    function drawGpuReferenceMask(ctx) {
        ctx.clearRect(0, 0, gpuMaskCanvas.width, gpuMaskCanvas.height)
        ctx.save()

        const panelNames = ["pageHeading", "forgeChatPane", "forgeAgentNetwork",
            "contextPane", "taskComposerPanel"]
        ctx.strokeStyle = "rgba(0,255,0,1)"
        ctx.lineWidth = 12 * renderScale
        for (let index = 0; index < panelNames.length; index++) {
            const panel = sceneRect(panelNames[index])
            if (!panel)
                continue
            drawRoundedMaskRect(ctx, panel, 18 * renderScale)
            ctx.stroke()
        }

        const protectedNames = protectedSceneNames()
        ctx.fillStyle = "rgba(255,0,0,1)"
        ctx.shadowColor = "rgba(255,0,0,1)"
        ctx.shadowBlur = 5 * renderScale
        for (let index = 0; index < protectedNames.length; index++) {
            const bounds = sceneRect(protectedNames[index])
            if (!bounds)
                continue
            const inset = ["chatHistoryPanel", "contextPane", "chatTranscript"].indexOf(protectedNames[index]) >= 0 ? -4 : 2
            const rect = {
                x: bounds.x - inset * renderScale,
                y: bounds.y - inset * renderScale,
                width: Math.max(1, bounds.width + inset * 2 * renderScale),
                height: Math.max(1, bounds.height + inset * 2 * renderScale)
            }
            drawRoundedMaskRect(ctx, rect, 8 * renderScale)
            ctx.fill()
        }
        ctx.restore()
    }

    function sceneItemRect(name) {
        const revision = sceneGeometryRevision
        const item = sceneTargets[name]
        // mapToItem() alone does not subscribe a binding to x/y. In recovery
        // there is no geometry poll, so track position as well as size here.
        if (!item || !item.visible || item.width <= 0 || item.height <= 0
                || !Number.isFinite(item.x) || !Number.isFinite(item.y))
            return null
        const topLeft = item.mapToItem(root, 0, 0)
        const bottomRight = item.mapToItem(root, item.width, item.height)
        return {
            x: topLeft.x,
            y: topLeft.y,
            width: bottomRight.x - topLeft.x,
            height: bottomRight.y - topLeft.y,
            right: bottomRight.x,
            bottom: bottomRight.y,
            centerX: (topLeft.x + bottomRight.x) * 0.5,
            centerY: (topLeft.y + bottomRight.y) * 0.5,
            revision: revision
        }
    }

    function sceneFocusRect() {
        const revision = sceneGeometryRevision
        const currentWindow = Window.window
        const item = currentWindow ? currentWindow.activeFocusItem : null
        if (!item || item === root || item === currentWindow.contentItem || !item.visible
                || item.width <= 0 || item.height <= 0)
            return null
        const topLeft = item.mapToItem(root, 0, 0)
        const bottomRight = item.mapToItem(root, item.width, item.height)
        const itemWidth = bottomRight.x - topLeft.x
        const itemHeight = bottomRight.y - topLeft.y
        return {
            centerX: (topLeft.x + bottomRight.x) * 0.5,
            centerY: (topLeft.y + bottomRight.y) * 0.5,
            width: itemWidth,
            height: itemHeight,
            radius: Math.max(66, Math.min(145, Math.max(itemWidth, itemHeight) * 0.72 + 36)),
            revision: revision
        }
    }

    function sceneFocusWell() {
        const focus = sceneFocusRect()
        if (!focus || !effectiveMotionEnabled || !setting("interactive", true)
                || !setting("magnetic", true))
            return Qt.vector4d(0, 0, 0, 0)
        return Qt.vector4d(focus.centerX / Math.max(1, width),
            focus.centerY / Math.max(1, height), focus.radius / Math.max(1, height), 1)
    }

    function addSceneInteraction(x, y) {
        if (!effectiveMotionEnabled || !setting("interactive", true))
            return
        if (referenceRequested) {
            photonicClicks = photonicClicks.concat([{id: ++photonicClickId,
                x: Math.max(0, Math.min(width, x)), y: Math.max(0, Math.min(height, y)),
                timestamp: Date.now()}]).slice(-8)
        }
        if (useReferenceField) return
        const next = interactions.slice()
        next.push({
            x: Math.max(0, Math.min(width, x)),
            y: Math.max(0, Math.min(height, y)),
            radius: Math.max(45, Math.min(155, Math.min(width, height) * 0.14)),
            life: 1.35,
            boost: 1
        })
        if (next.length > 8)
            next.splice(0, next.length - 8)
        interactions = next
        canvasField.requestPaint()
    }

    function sceneInteraction(index) {
        const interactionIndex = interactions.length - 1 - index
        if (interactionIndex < 0)
            return Qt.vector4d(0, 0, 0, 0)
        const interaction = interactions[interactionIndex]
        return Qt.vector4d(interaction.x / Math.max(1, width),
            interaction.y / Math.max(1, height),
            interaction.radius / Math.max(1, height),
            interaction.life * interaction.boost)
    }

    function sceneRouteEnabled(kind) {
        if (kind === "header")
            return !!sceneItemRect("mainWorkspacePane") && !!sceneItemRect("pageHeading")
        if (kind === "composer")
            return !!sceneItemRect("taskComposerPanel")
        if (kind === "network")
            return !!sceneItemRect("forgeChatPane") && !!sceneItemRect("forgeAgentNetwork")
        if (kind === "context")
            return !!sceneItemRect("contextPane")
                && (!!sceneItemRect("forgeChatPane") || !!sceneItemRect("forgeAgentNetwork"))
        return false
    }

    function sceneRouteControlPoints(kind, axis) {
        const workspace = sceneItemRect("mainWorkspacePane")
        const heading = sceneItemRect("pageHeading")
        const context = sceneItemRect("contextPane")
        const chat = sceneItemRect("forgeChatPane")
        const network = sceneItemRect("forgeAgentNetwork")
        let points = []
        if (kind === "header" && workspace && heading) {
            const core = sceneItemRect("heroCore") || sceneItemRect("overviewLivingCore")
                || sceneItemRect("conversationLivingCore")
            const x0 = workspace.x
            const x3 = context ? context.x - 8 : workspace.right
            const span = Math.max(1, x3 - x0)
            const centerY = heading.y + heading.height * 0.52
            const amplitude = Math.min(heading.height * 0.34,
                core ? core.height * 0.42 : heading.height * 0.24)
            points = [
                [x0, centerY],
                [x0 + span * 0.28, centerY - amplitude],
                [x0 + span * 0.72, centerY + amplitude],
                [x3, centerY]
            ]
        } else if (kind === "composer") {
            const composer = sceneItemRect("taskComposerPanel")
            if (composer) {
                const x3 = context ? Math.min(composer.right, context.x - 8) : composer.right
                const span = Math.max(1, x3 - composer.x)
                const centerY = composer.y + 2
                const amplitude = Math.min(23, composer.height * 0.19)
                points = [
                    [composer.x, centerY],
                    [composer.x + span * 0.30, centerY - amplitude],
                    [composer.x + span * 0.70, centerY + amplitude],
                    [x3, centerY]
                ]
            }
        } else if (kind === "network" && chat && network) {
            const left = chat.centerX < network.centerX ? chat : network
            const right = chat.centerX < network.centerX ? network : chat
            const leftY = left.y + left.height * 0.12
            const rightY = right.y + right.height * 0.12
            points = [
                [left.x + left.width * 0.08, leftY],
                [left.x + left.width * 0.42, leftY - 18],
                [right.x + right.width * 0.20, rightY + 16],
                [right.x + right.width * 0.62, rightY]
            ]
        } else if (kind === "context" && context && (chat || network)) {
            const source = chat && network ? (chat.right >= network.right ? chat : network) : chat || network
            const x0 = source.right - 12
            const x3 = context.x + 12
            const span = Math.max(1, x3 - x0)
            points = [
                [x0, source.centerY],
                [x0 + span * 0.34, source.centerY - 18],
                [x0 + span * 0.68, context.y + context.height * 0.28],
                [x3, context.y + context.height * 0.58]
            ]
        }
        if (points.length !== 4)
            return Qt.vector4d(0, 0, 0, 0)
        const dimension = axis === 0 ? Math.max(1, root.width) : Math.max(1, root.height)
        return Qt.vector4d(points[0][axis] / dimension, points[1][axis] / dimension,
            points[2][axis] / dimension, points[3][axis] / dimension)
    }

    function catmullPoint(points, t) {
        const segments = points.length - 1
        const scaled = Math.max(0, Math.min(1, t)) * segments
        const segment = Math.min(segments - 1, Math.floor(scaled))
        const u = scaled - segment
        const p0 = points[Math.max(0, segment - 1)]
        const p1 = points[segment]
        const p2 = points[segment + 1]
        const p3 = points[Math.min(segments, segment + 2)]
        const point = []
        for (let axis = 0; axis < 2; axis++) {
            point[axis] = 0.5 * (2 * p1[axis]
                + (-p0[axis] + p2[axis]) * u
                + (2 * p0[axis] - 5 * p1[axis] + 4 * p2[axis] - p3[axis]) * u * u
                + (-p0[axis] + 3 * p1[axis] - 3 * p2[axis] + p3[axis]) * u * u * u)
        }
        return point
    }

    function sceneRouteSteps(points, routeWidth) {
        const maximum = Math.min(256, qualityProfile.steps)
        const minimum = Math.min(maximum, 24)
        let length = 0
        let turn = 0
        let previousAngle = 0
        const probes = 48
        let before = catmullPoint(points, 0)
        for (let index = 1; index <= probes; index++) {
            const after = catmullPoint(points, index / probes)
            const dx = after[0] - before[0]
            const dy = after[1] - before[1]
            length += Math.sqrt(dx * dx + dy * dy)
            const angle = Math.atan2(dy, dx)
            if (index > 1)
                turn += Math.abs(Math.atan2(Math.sin(angle - previousAngle),
                    Math.cos(angle - previousAngle)))
            previousAngle = angle
            before = after
        }
        const needed = Math.min(maximum, Math.max(minimum,
            Math.ceil(length / 13 + turn * 3 + routeWidth * 0.22)))
        const tessellation = Math.max(0, Math.min(1, Number(setting("tessellation", 100)) / 100))
        return tessellation <= 0 ? maximum
            : Math.max(minimum, Math.round(maximum + (needed - maximum) * tessellation))
    }

    function sceneRouteBase(points, u) {
        const point = catmullPoint(points, u)
        const previous = catmullPoint(points, Math.max(0, u - 0.004))
        const next = catmullPoint(points, Math.min(1, u + 0.004))
        const dx = next[0] - previous[0]
        const dy = next[1] - previous[1]
        const length = Math.max(0.001, Math.sqrt(dx * dx + dy * dy))
        const normalX = -dy / length
        const normalY = dx / length
        return { point: point, nx: normalX, ny: normalY }
    }

    function sceneRouteSample(points, u, base) {
        const b = base || sceneRouteBase(points, u)
        return { point: b.point, nx: b.nx, ny: b.ny,
            force: canvasField.fieldForceAt(b.point[0], b.point[1]) }
    }

    function sceneRouteGeometry(points, routeWidth) {
        const key = [qualityProfile.steps, setting("tessellation", 100), routeWidth,
            points.map(function(p) { return p[0] + "," + p[1] }).join(";")].join("|")
        const found = routeGeometryCache[key]
        if (found) { routeGeometryHits++; return found }
        if (routeGeometryCacheSize >= 32) clearRouteGeometryCache()
        const samples = sceneRouteSteps(points, routeWidth)
        const bases = []
        for (let j = 0; j <= samples; j++) bases.push(sceneRouteBase(points, j / samples))
        const result = { samples: samples, bases: bases }
        routeGeometryCache[key] = result
        routeGeometryCacheSize++
        routeGeometryMisses++
        return result
    }

    // Route-local gradient: vertical seams no longer inherit a nearly single
    // colour from the global horizontal gradient. Palette stays decorative.
    function sceneRoutePalette(ctx, points, fallback, seed) {
        if (!resolvedPalette || resolvedPalette.length < 2) return fallback
        const first = points[0], last = points[points.length - 1]
        if (Math.abs(first[0] - last[0]) + Math.abs(first[1] - last[1]) < 1)
            return fallback
        const gradient = ctx.createLinearGradient(first[0], first[1], last[0], last[1])
        // A cut-off bright end poking out from under an opaque plate reads
        // like a stray stroke. Fade both tips and align material hue order
        // with the vector contours instead of rotating each route separately.
        const shift = materialOptics ? 0 : Math.abs(seed) % resolvedPalette.length
        gradient.addColorStop(0, "transparent")
        for (let i = 0; i < resolvedPalette.length; i++)
            gradient.addColorStop(0.08 + 0.84 * i / (resolvedPalette.length - 1),
                String(resolvedPalette[(i + shift) % resolvedPalette.length]))
        gradient.addColorStop(1, "transparent")
        return gradient
    }

    // Per-frame route invariants: compute once, not once per strand and sample.
    function prepareRouteFrame(seed, routeWidth) {
        return { seed: seed, time: phase, pulse: energyLevel,
            curvature: Number(setting("curvature", 100)) / 100,
            turbulence: Number(setting("turbulence", 100)) / 100,
            branching: Number(setting("branching", 95)) / 100,
            width: routeWidth * Number(setting("flowWidth", 100)) / 100,
            harmony: Number(setting("harmony", 85)) / 150,
            aether: Number(setting("aetherFlow", 85)) / 150,
            depth: Number(setting("depth", 85)) / 100,
            fluid: Number(setting("fluid", 70)) / 100,
            signatures: setting("signatures", true) }
    }

    function prepareRoutePoint(base, u, f) {
        const sinU = Math.sin(Math.PI * u), t = f.time, seed = f.seed
        const width = f.width * (1.04 + 0.34 * Math.sin(u * 8 + seed + t * 0.13))
            * (1 + f.branching * 0.08)
        const ripple = Math.sin(u * (10.6 + f.turbulence * 0.7)
            + t * (0.44 + f.pulse * 0.08) + seed * 0.91) * (0.24 + 0.10 * f.curvature)
            + Math.sin(u * (19.7 + f.turbulence * 1.2) - t * 0.31 + seed) * (0.11 + 0.05 * f.branching)
            + Math.sin(u * (31 + f.turbulence * 1.4) + t * (0.18 + f.pulse * 0.04)
                + seed * 0.33) * (0.04 + 0.04 * f.branching)
        const force = base.force, x = base.point[0] * 0.008, y = base.point[1] * 0.008
        const ca = Math.cos(x + y * 0.73 - t * 0.32)
        const cb = Math.cos(y - x * 0.61 + t * 0.24)
        const fluid = f.fluid * sinU * 8
        return { base: base, sinU: sinU, width: width,
            env: 0.22 + 0.92 * Math.pow(Math.max(0, sinU), 0.82),
            twist: u * Math.PI * (2.8 + (Math.abs(seed) % 3) * 0.42)
                + seed * 0.37 + t * (0.19 + f.pulse * 0.04),
            ripple: ripple, h1: u * 12 - t * 0.40, h2: u * 23 + t * 0.28,
            fold0: f.aether * sinU * sinU * 0.34 * Math.sin(u * 7.5 - t * 0.32 + seed * 0.45),
            fold1: f.aether * sinU * sinU * 0.25 * Math.cos(u * 11.5 + t * 0.24 + seed * 0.19),
            bend1: u * (19 + f.turbulence * 2) + t * (0.62 + f.pulse * 0.1),
            bend2: -u * (23 + f.turbulence) + t * 0.37,
            forceOffset: width * force.amp * (0.1 * Math.sin(u * 16 + t * 1.1 + force.spin)
                + 0.07 * Math.cos(u * 24 - t * 0.7 + force.spin)),
            signature1: u * 23 + t * (0.78 + f.pulse * 0.16),
            signature2: 0.05 * Math.cos(u * 37 - t * 0.5 + seed),
            depth1: Math.sin(u * 13.4 - t * 0.61 + seed * 0.57),
            depth2: 0.21 * Math.cos(u * 21 + t * 0.42 + seed),
            fluidX: fluid * (ca * 0.73 + cb * 0.68) + force.mx,
            fluidY: fluid * (-ca + cb * 0.61 * 0.68) + force.my }
    }

    function sampleSceneRoute(points, u, across, seed, routeWidth, layer, shared, frame, prepared) {
        const f = frame || prepareRouteFrame(seed, routeWidth)
        const p = prepared || prepareRoutePoint(shared || sceneRouteSample(points, u), u, f)
        const twist = 0.28 + 1.05 * f.curvature * Math.cos(p.twist + layer * 0.38)
        const harmonic = f.harmony * p.sinU * (0.55 * Math.sin(p.h1 + across * 2.4)
            + 0.24 * Math.sin(p.h2 + across * 4))
        let offset = p.width * p.env * (across * twist + p.fold0 + p.fold1 * across
            + 0.24 * harmonic + f.curvature * (p.ripple
                + 0.18 * Math.sin(across * (6.1 + f.turbulence * 0.35) + p.bend1)
                + 0.06 * Math.cos(across * 9.6 + p.bend2))) + p.forceOffset
        if (f.signatures)
            offset = offset * (0.34 + 0.66 * p.sinU) + p.width * p.env * p.sinU
                * (0.12 * Math.sin(p.signature1 + across * 1.8) + p.signature2)
        const depth = f.depth * p.width * p.sinU * (across * p.depth1 + p.depth2)
        const displacement = offset * (420 / Math.max(250, 420 - depth)) - depth * 0.1
        return [p.base.point[0] + p.base.nx * displacement + p.fluidX,
            p.base.point[1] + p.base.ny * displacement + p.fluidY]
    }

    // Four lighting bins, batched into at most four fills per ribbon.
    // Signed projected separation controls fold lighting, not runtime activity.
    // Adaptive optical mesh: keep high curvature, simplify nearly straight
    // patches. Consistent winding prevents cancellation at twisted folds.
    function drawPhotonicSilk(ctx, routes, samples, palette, alpha, silk, folds) {
        const count = routes.length
        if (silk <= 0 || opticsBudget <= 0.30 || count < 5) return
        const bins = [[], [], [], []]
        const stride = opticsBudget > 0.8 ? 5 : opticsBudget > 0.55 ? 7 : 9
        const laneStride = opticsBudget > 0.65 ? 3 : 5
        for (let k = 0; k < count - 1; k += laneStride) {
            const a = routes[k], b = routes[k+1]
            for (let j = 0; j < samples;) {
                let end = Math.min(samples, j + stride)
                const mid = Math.floor((j + end) / 2)
                const w = (mid-j)/(end-j)
                const error = Math.max(Math.hypot(a[mid][0]-(a[j][0]*(1-w)+a[end][0]*w),
                    a[mid][1]-(a[j][1]*(1-w)+a[end][1]*w)),
                    Math.hypot(b[mid][0]-(b[j][0]*(1-w)+b[end][0]*w),
                    b[mid][1]-(b[j][1]*(1-w)+b[end][1]*w)))
                // Retain the
                // original samples on tight folds, use a quad elsewhere.
                const detailed = error > 1.8
                if (detailed) end = Math.min(end, j + 3)
                // Check the orientation at every original sample, not only
                // at the proposed endpoints: a narrow fold may cross twice.
                let sign = 0
                for (let k=j; k<=end; k++) {
                    const prev = Math.max(0,k-1), next = Math.min(samples,k+1)
                    const dx=a[next][0]-a[prev][0], dy=a[next][1]-a[prev][1]
                    const cross=dx*(b[k][1]-a[k][1])-dy*(b[k][0]-a[k][0])
                    const side=Math.abs(cross)<0.001 ? 0 : (cross<0?-1:1)
                    if (side && sign && side!==sign) { end=Math.max(j+1,k-1); break }
                    if (side) sign=side
                }
                let dx = a[end][0]-a[j][0], dy = a[end][1]-a[j][1]
                const sx = b[j][0]-a[j][0], sy = b[j][1]-a[j][1]
                let length = Math.max(0.01, Math.hypot(dx,dy))
                let signed = (dx*sy-dy*sx)/length
                let ex = b[end][0]-a[end][0], ey = b[end][1]-a[end][1]
                let signedEnd = (dx*ey-dy*ex)/length
                if (signed*signedEnd<0 && end>j+1) {
                    end=j+1; dx=a[end][0]-a[j][0]; dy=a[end][1]-a[j][1]
                    length=Math.max(0.01,Math.hypot(dx,dy)); signed=(dx*sy-dy*sx)/length
                    ex=b[end][0]-a[end][0]; ey=b[end][1]-a[end][1]; signedEnd=(dx*ey-dy*ex)/length
                }
                // Split a crossing source segment into two triangles at the
                // interpolated crossing instead of filling a bow-tie quad.
                // Multi-sample crossings are already shortened by the scan above.
                const separation = Math.abs(signed)
                const lit = 0.5 + 0.5 * Math.tanh((signed+signedEnd) * 0.11)
                const bin = Math.min(3, Math.max(0, Math.floor((0.5+(lit-0.5)*folds)*4)))
                if (separation > 0.12 || Math.abs(signedEnd) > 0.12) {
                    if (signed*signedEnd < 0) {
                        const t=signed/(signed-signedEnd)
                        const ax=a[j][0]+(a[end][0]-a[j][0])*t, ay=a[j][1]+(a[end][1]-a[j][1])*t
                        const bx=b[j][0]+(b[end][0]-b[j][0])*t, by=b[j][1]+(b[end][1]-b[j][1])*t
                        const cross=[(ax+bx)*0.5,(ay+by)*0.5]
                        bins[bin].push([signed<0?b:a,signed<0?a:b,j,end,false,cross])
                    } else {
                        const reverse = signed < 0 || (Math.abs(signed)<0.001 && signedEnd<0)
                        bins[bin].push([reverse?b:a,reverse?a:b,j,end,detailed])
                    }
                }
                j = end
            }
        }
        ctx.fillStyle = palette
        for (let i=0; i<4; i++) {
            if (!bins[i].length) continue
            ctx.beginPath()
            for (let k=0; k<bins[i].length; k++) {
                const q=bins[i][k], a=q[0], b=q[1], start=q[2], end=q[3]
                if (q[5]) {
                    const c=q[5]
                    ctx.moveTo(a[start][0],a[start][1]); ctx.lineTo(c[0],c[1]); ctx.lineTo(b[start][0],b[start][1]); ctx.closePath()
                    ctx.moveTo(a[end][0],a[end][1]); ctx.lineTo(c[0],c[1]); ctx.lineTo(b[end][0],b[end][1]); ctx.closePath()
                    continue
                }
                ctx.moveTo(a[start][0],a[start][1])
                if (q[4]) for (let j=start+1;j<end;j++) ctx.lineTo(a[j][0],a[j][1])
                ctx.lineTo(a[end][0],a[end][1]); ctx.lineTo(b[end][0],b[end][1])
                if (q[4]) for (let j=end-1;j>start;j--) ctx.lineTo(b[j][0],b[j][1])
                ctx.lineTo(b[start][0],b[start][1]); ctx.closePath()
            }
            ctx.globalAlpha=Math.min(0.19,alpha*silk*opticsBudget*(0.075+i*0.095))
            ctx.fill()
        }
    }

    // Independent organic envelopes: main bundle and side filaments share the
    // same cached backbone. No additional force or spline evaluations.
    function sculptRoutePoint(point, prepared, across, envelope, strength) {
        const side = across < 0 ? -1 : 1
        const outer = across * across
        const displacement = side * outer * envelope * strength
            * (0.72 + 0.28 * Math.cos(prepared.twist + across * 1.8))
            * (0.78 + 0.22 * Math.cos(envelope * 5.2 + across * 2.4))
        const weave = strength * envelope * envelope * across * 0.095
            * Math.sin(prepared.twist * 1.65 + across * 3.1)
        const filament = strength * envelope * envelope * across * across * 0.045 * Math.sin(prepared.twist * 2.3 + across * 4.2)
        return [point[0] + prepared.base.nx * (displacement + weave + filament),
                point[1] + prepared.base.ny * (displacement + weave + filament)]
    }

    function appendFiberPath(ctx, path) {
        ctx.moveTo(path[0][0], path[0][1])
        for (let j = 1; j < path.length; j++) ctx.lineTo(path[j][0], path[j][1])
    }

    // Analytic local reflection: select the closest point of the actual ribbon
    // to the chosen panel edge. Two strokes, no panel capture / blur texture.
    function drawOpticalEcho(ctx, path, rect, edge, palette, gain, seed) {
        if (!rect || gain < 0.015 || path.length < 4) return
        const horizontal = edge === "top" || edge === "bottom"
        const fixed = edge === "top" ? rect.y + 2 : edge === "bottom" ? rect.bottom - 2
                    : edge === "left" ? rect.x + 2 : rect.right - 2
        const start = (horizontal ? rect.x : rect.y) + 18
        const end = (horizontal ? rect.right : rect.bottom) - 18
        if (end <= start) return
        let distance = 48 * renderScale, position = -1, closestIndex = 0
        for (let j = 0; j < path.length; j += 3) {
            const p = path[j], axis = horizontal ? p[0] : p[1]
            if (axis < start || axis > end) continue
            const d = Math.abs((horizontal ? p[1] : p[0]) - fixed)
            if (d < distance) { distance = d; position = axis; closestIndex = j }
        }
        if (position < 0) return
        const size = Math.min(42 * renderScale, (end - start) * 0.18)
        const a = Math.max(start, position - size), b = Math.min(end, position + size)
        const visibility = 1 - distance / Math.max(1, 48 * renderScale)
        ctx.beginPath()
        ctx.moveTo(horizontal ? a : fixed, horizontal ? fixed : a)
        ctx.lineTo(horizontal ? b : fixed, horizontal ? fixed : b)
        let echoColor = palette
        if (resolvedPalette && resolvedPalette.length > 1 && Number.isFinite(seed)) {
            const index = Math.round(closestIndex / Math.max(1,path.length-1) * (resolvedPalette.length-1))
            echoColor = String(resolvedPalette[(index + Math.abs(seed)) % resolvedPalette.length])
        }
        ctx.strokeStyle = echoColor
        ctx.globalAlpha = Math.min(0.19, gain * visibility * 0.32)
        ctx.lineWidth = Math.max(1, 4 * renderScale); ctx.stroke()
        ctx.globalAlpha = Math.min(0.60, gain * visibility * 0.85)
        ctx.lineWidth = Math.max(0.7, renderScale); ctx.stroke()
        ctx.globalAlpha = 1
    }

    function drawSceneRoute(ctx, points, seed, lineWidth, alpha, palette, opticalPanel, opticalEdge) {
        if (points.length < 4)
            return
        alpha *= fieldIntensity * (setting("profile", "living") === "focus" ? 0.55 : 1)
        if (alpha < 0.005) return
        const routeWidth = lineWidth
        const geometry = sceneRouteGeometry(points, routeWidth)
        const samples = geometry.samples
        const strokeWidth = Math.max(0.48, routeWidth * 0.029)
        const frame = prepareRouteFrame(seed, routeWidth)
        const shared = []
        for (let j = 0; j <= samples; j++)
            shared.push(prepareRoutePoint(sceneRouteSample(points, j / samples, geometry.bases[j]), j / samples, frame))
        palette = sceneRoutePalette(ctx, points, palette, seed)
        const immersive = setting("profile", "living") === "immersive"
        const density = Math.max(0.3, Math.min(1.5, Number(setting("flowDensity", 100)) / 100))
        const count = Math.max(3, Math.min(32, Math.round((immersive ? 29 : 19)
            * fiberBudget * density)))
        const routes = [], envelopes = []
        const branch = Math.max(0, Math.min(1.5, Number(setting("branching", 95)) / 100))
        const micro = Math.max(0, Math.min(1.5, Number(setting("microstructure", 80)) / 100))
        const sculptStrength = branch * (setting("profile", "living") === "focus" ? 0.35 : 1)
        for (let j = 0; j <= samples; j++) {
            const u = j / samples
            const env = shared[j].sinU
            const lobe = Math.sin(u * 5.2 + seed * 0.37)
            envelopes.push(routeWidth * env * env * (0.28 + 0.32 * lobe * lobe))
        }
        for (let strand = 0; strand < count; strand++) {
            const f = (strand / (count - 1) * 2 - 1)
            const path = []
            for (let j = 0; j <= samples; j++) {
                const p = sampleSceneRoute(points, j / samples, f, seed, routeWidth, f * 0.55, null, frame, shared[j])
                path.push(sculptStrength > 0 ? sculptRoutePoint(p, shared[j], f, envelopes[j], sculptStrength) : p)
            }
            routes.push(path)
        }
        const silk = Number(setting("fiberSilk", 90)) / 100
        const folds = Math.max(0, Math.min(1.5, Number(setting("silkFolds", 95)) / 100))
        drawPhotonicSilk(ctx, routes, samples, palette, alpha, silk, folds)
        ctx.strokeStyle = palette
        ctx.lineCap = "round"; ctx.lineJoin = "round"
        // Three luminance groups + one highlight group: strokes are batched.
        const bloom = Math.max(0, Math.min(1.5, Number(setting("bloom", 95)) / 100))
        const groups = [[], [], [], []]
        for (let strand = 0; strand < count; strand++) {
            const hot = strand === Math.floor(count / 2) || strand === 0 || strand === count - 1
            const bin = hot ? 3 : Math.min(2, Math.floor((0.5 + 0.5 * Math.cos(strand * 2.399 + seed)) * 3))
            groups[bin].push(routes[strand])
        }
        for (let bin = 0; bin < groups.length; bin++) {
            if (!groups[bin].length) continue
            ctx.beginPath()
            for (let k = 0; k < groups[bin].length; k++) appendFiberPath(ctx, groups[bin][k])
            if (bin === 3 && opticsBudget > 0.25 && bloom > 0) {
                // Far/near/core bands, one shared path. The most expensive
                // wide halo is first to disappear under optical pressure.
                if (opticsBudget > 0.78) {
                    ctx.globalAlpha = Math.min(0.075, alpha * 0.10 * opticsBudget * bloom)
                    ctx.lineWidth = strokeWidth * 15; ctx.stroke()
                }
                ctx.globalAlpha = Math.min(0.19, alpha * 0.25 * opticsBudget * bloom)
                ctx.lineWidth = strokeWidth * 6.5; ctx.stroke()
                ctx.globalAlpha = Math.min(0.34, alpha * 0.42 * opticsBudget * bloom)
                ctx.lineWidth = strokeWidth * 2.8; ctx.stroke()
            }
            ctx.globalAlpha = Math.min(0.92, alpha * (bin === 3 ? 1.17 : 0.57 + bin * 0.10))
            ctx.lineWidth = Math.max(0.38, strokeWidth * (bin === 3 ? 1.03 : 0.48 + bin * 0.055))
            ctx.stroke()
        }
        // Fine peripheral strands: reuse existing paths, offset only the middle.
        if (micro > 0 && fiberBudget > 0.48 && samples > 24) {
            ctx.beginPath()
            const extra = Math.min(6, Math.floor(micro * 4 * fiberBudget))
            for (let k = 0; k < extra; k++) {
                const strand = k % 2 ? count - 1 : 0, side = k % 2 ? 1 : -1
                const path = routes[strand]
                for (let j = 0; j <= samples; j++) {
                    const u = j / samples, b = shared[j].base
                    const d = side * envelopes[j] * (0.12 + k * 0.085) * (0.7 + 0.3 * Math.sin(u * 13 + k))
                    const x = path[j][0] + b.nx * d, y = path[j][1] + b.ny * d
                    if (!j) ctx.moveTo(x,y); else ctx.lineTo(x,y)
                }
            }
            if (extra > 0) {
                ctx.globalAlpha = Math.min(0.38, alpha * 0.42 * micro)
                ctx.lineWidth = Math.max(0.38, strokeWidth * 0.38); ctx.stroke()
            }
        }
        const reflection = Math.max(0, Math.min(1.5, Number(setting("reflection", 85)) / 100))
        drawOpticalEcho(ctx, routes[Math.floor(count / 2)], opticalPanel, opticalEdge,
            palette, reflection * alpha * opticsBudget, seed)
        const resonance = Math.max(0, Math.min(1.5, Number(setting("resonance", 75)) / 100))
        const focus = Math.max(0, Math.min(1.5, Number(setting("lightFocus", 85)) / 100))
        if (resonance > 0 && opticsBudget > 0.35 && samples > 20) {
            // Decorative traveling highlights: bounded, batched, on actual
            // fiber paths; independent from runtime transfer signals.
            ctx.strokeStyle = palette
            ctx.beginPath()
            const clusters = opticsBudget > 0.75 ? 4 : 2
            for (let i=0;i<clusters;i++) {
                const u=((phase*0.022+seed*0.113+i*0.31)%1+1)%1
                const j=Math.min(samples-2,Math.floor(u*samples))
                const p=routes[Math.min(count-1,Math.floor((i+1)*count/(clusters+1)))]
                const tail=Math.max(0,j-Math.max(2,Math.round(samples*0.026*focus)))
                ctx.moveTo(p[tail][0],p[tail][1])
                for(let k=tail+1;k<=j+2;k++) ctx.lineTo(p[k][0],p[k][1])
            }
            if (focus > 0 && bloom > 0 && opticsBudget > 0.75) {
                ctx.globalAlpha=Math.min(0.17,alpha*0.22*focus*resonance*bloom)
                ctx.lineWidth=Math.max(3,strokeWidth*7.0); ctx.stroke()
            }
            ctx.globalAlpha=Math.min(0.75,alpha*0.72*resonance*opticsBudget)
            ctx.lineWidth=Math.max(0.8,strokeWidth*1.5); ctx.stroke()
            ctx.beginPath()
            const beads=Math.min(14,Math.floor(samples/10*opticsBudget))
            for(let k=0;k<beads;k++) {
                const u=((phase*0.018+seed*0.173+k*0.618)%1+1)%1
                const p=routes[(k*7+1)%count][Math.min(samples,Math.floor(u*samples))]
                ctx.moveTo(p[0],p[1]);ctx.lineTo(p[0]+0.55,p[1])
            }
            if (beads>0) {
                ctx.globalAlpha=Math.min(0.72,alpha*0.88*resonance)
                ctx.lineWidth=Math.max(1.25,strokeWidth*1.5);ctx.stroke()
            }
        }
        ctx.globalAlpha = 1
    }

    function drawSceneCaustics(ctx) {
        const causticLevel = Number(setting("caustics", 75)) / 100
        const profileScale = setting("profile", "living") === "focus" ? 0.4 : 1
        const gain = fieldIntensity * opticsBudget * causticLevel * profileScale
        if (gain < 0.01)
            return

        const panelNames = ["pageHeading", "chatHistoryPanel", "forgeChatPane",
            "forgeAgentNetwork", "contextPane", "taskComposerPanel"]
        const colour = secondaryEnergyColor
        for (let panelIndex = 0; panelIndex < panelNames.length; panelIndex++) {
            const panel = sceneRect(panelNames[panelIndex])
            if (!panel || panel.width < 45 * renderScale || panel.height < 35 * renderScale)
                continue
            const inset = Math.min(18 * renderScale, panel.height * 0.22)
            const edges = [
                [panel.x + inset, panel.y + 1, panel.right - inset, panel.y + 1],
                [panel.right - 1, panel.y + inset, panel.right - 1, panel.bottom - inset],
                [panel.x + inset, panel.bottom - 1, panel.right - inset, panel.bottom - 1],
                [panel.x + 1, panel.y + inset, panel.x + 1, panel.bottom - inset]
            ]
            for (let edgeIndex = 0; edgeIndex < edges.length; edgeIndex++) {
                const edge = edges[edgeIndex]
                const edgeLength = Math.sqrt(Math.pow(edge[2] - edge[0], 2)
                    + Math.pow(edge[3] - edge[1], 2))
                if (edgeLength < 12 * renderScale)
                    continue
                for (let highlight = 0; highlight < 2; highlight++) {
                    const progress = 0.12 + 0.76 * (0.5 + 0.5 * Math.sin(
                        phase * 0.32 + panel.centerX * 0.011
                            + edgeIndex * 2 + highlight * 3.6))
                    const halfSpan = Math.min(0.19, 42 * renderScale / edgeLength)
                    const start = Math.max(0, progress - halfSpan)
                    const end = Math.min(1, progress + halfSpan)
                    const x1 = edge[0] + (edge[2] - edge[0]) * start
                    const y1 = edge[1] + (edge[3] - edge[1]) * start
                    const x2 = edge[0] + (edge[2] - edge[0]) * end
                    const y2 = edge[1] + (edge[3] - edge[1]) * end
                    const gradient = ctx.createLinearGradient(x1, y1, x2, y2)
                    gradient.addColorStop(0, canvasField.rgba(colour, 0))
                    gradient.addColorStop(0.36,
                        canvasField.rgba(colour, gain * 0.38))
                    gradient.addColorStop(0.52,
                        canvasField.rgba(Qt.rgba(0.92, 1, 1, 1), gain * 0.82))
                    gradient.addColorStop(0.70,
                        canvasField.rgba(colour, gain * 0.44))
                    gradient.addColorStop(1, canvasField.rgba(colour, 0))
                    ctx.strokeStyle = gradient
                    ctx.lineCap = "round"
                    ctx.beginPath()
                    ctx.moveTo(x1, y1)
                    ctx.lineTo(x2, y2)
                    ctx.globalAlpha = Math.min(0.38, gain * 0.13)
                    ctx.lineWidth = 5 * renderScale
                    ctx.stroke()
                    ctx.globalAlpha = Math.min(0.76, gain * 0.42)
                    ctx.lineWidth = 1.1 * renderScale
                    ctx.stroke()
                }
            }
        }
        ctx.globalAlpha = 1
    }

    function drawSceneFocusWell(ctx) {
        const focus = sceneFocusRect()
        if (!focus || !effectiveMotionEnabled || !setting("interactive", true)
                || !setting("magnetic", true))
            return
        const centerX = focus.centerX * renderScale
        const centerY = focus.centerY * renderScale
        const radius = focus.radius * renderScale
        const alpha = Math.min(0.22, fieldIntensity * opticsBudget
            * Number(setting("magnet", 85)) / 100 * 0.14)
        if (alpha < 0.005)
            return
        ctx.save()
        ctx.globalCompositeOperation = "lighter"
        ctx.globalAlpha = alpha
        ctx.strokeStyle = canvasField.rgba(stateColor, 0.72)
        ctx.lineWidth = Math.max(0.8, 0.8 * renderScale)
        for (let ring = 0; ring < 3; ring++) {
            ctx.beginPath()
            ctx.ellipse(centerX, centerY, radius * (0.55 + ring * 0.15),
                radius * (0.38 + ring * 0.13), phase * 0.12 + ring * 0.55,
                0.3 + ring * 0.5, Math.PI * 1.65 + ring * 0.45)
            ctx.stroke()
        }
        ctx.restore()
    }

    function drawSceneInteractions(ctx) {
        if (!setting("interactive", true) || interactions.length === 0)
            return
        ctx.save()
        ctx.globalCompositeOperation = "screen"
        for (let index = 0; index < interactions.length; index++) {
            const interaction = interactions[index]
            const x = interaction.x * renderScale
            const y = interaction.y * renderScale
            const radius = interaction.radius * renderScale
            const strength = interaction.life * interaction.boost
            const halo = ctx.createRadialGradient(x, y, 0, x, y, radius)
            halo.addColorStop(0, canvasField.rgba(stateColor, strength * 0.20))
            halo.addColorStop(0.24, canvasField.rgba(stateColor, strength * 0.09))
            halo.addColorStop(0.68, canvasField.rgba(stateColor, strength * 0.035))
            halo.addColorStop(1, "rgba(0,0,0,0)")
            ctx.globalAlpha = fieldIntensity * 0.08 * strength
            ctx.fillStyle = halo
            ctx.fillRect(x - radius, y - radius, radius * 2, radius * 2)
            ctx.strokeStyle = canvasField.rgba(stateColor, 0.72)
            ctx.lineWidth = Math.max(0.7, 1.2 * renderScale)
            ctx.globalAlpha = fieldIntensity * 0.10 * strength
            for (let ring = 0; ring < 3; ring++) {
                const ringRadius = radius * (0.24 + ring * 0.13)
                    + Math.sin(phase * 1.2 + ring + interaction.x * 0.01) * 4 * renderScale
                ctx.beginPath()
                ctx.arc(x, y, Math.max(0, ringRadius),
                    Math.PI * (0.10 + ring * 0.14) + phase * 0.05,
                    Math.PI * (1.08 + ring * 0.20) + phase * 0.07)
                ctx.stroke()
            }
        }
        ctx.restore()
    }

    function drawSceneRoutes(ctx, palette) {
        const sidebar = sceneRect("chatHistoryPanel")
        const workspace = sceneRect("mainWorkspacePane")
        const context = sceneRect("contextPane")
        const heading = sceneRect("pageHeading")
        const core = sceneRect("heroCore") || sceneRect("overviewLivingCore") || sceneRect("conversationLivingCore")
        const composer = sceneRect("taskComposerPanel")
        const chat = sceneRect("forgeChatPane")
        const network = sceneRect("forgeAgentNetwork")
        const routeWidth = Math.max(10, Math.min(26, Math.min(width, height) * 0.024))
            * renderScale
        const rightEdge = context ? context.x - 8 * renderScale : workspace ? workspace.right : canvasField.width

        if (workspace && heading && core) {
            const centerY = heading.y + heading.height * 0.52
            const amplitude = Math.min(heading.height * 0.34, 52 * renderScale)
            const x0 = workspace.x - 8 * renderScale
            const span = Math.max(1, rightEdge - x0)
            // Fixed asymmetric backbone; movement comes from the live fiber field.
            // This preserves the silhouette and makes spline normals cacheable.
            const shape = [[0, 0.48], [0.12, -0.76], [0.26, 0.62],
                [0.40, -0.54], [0.53, 0.56], [0.68, -0.88],
                [0.82, 0.70], [1, -0.17]]
            const label = sceneRect("forgeHeadingText")
            const points = shape.map(function(p) {
                const x = x0 + span * p[0]
                let y = centerY + amplitude * p[1]
                // Blend the path towards the actual core position, then guide it
                // under the protected title where there is sufficient room.
                const coreInfluence = Math.max(0, 1 - Math.abs(x-core.centerX) / Math.max(1, span*0.19))
                y += (core.centerY - centerY) * coreInfluence * coreInfluence * 0.55
                if (label && label.bottom + 14 * renderScale < heading.bottom) {
                    const d = Math.max(0, label.x - x, x - label.right)
                    const blend = Math.max(0, 1 - d / Math.max(1, 160 * renderScale))
                    const soft = blend * blend * (3 - 2 * blend)
                    y += Math.max(0, label.bottom + 48 * renderScale - y) * soft
                }
                return [x, y]
            })
            drawSceneRoute(ctx, points, 1, routeWidth * 1.68, 0.74, palette, heading, "bottom")
            if (opticsBudget > 0.40)
                drawSceneRoute(ctx, points, 9, routeWidth * 1.10, 0.32, palette)
        }

        if (sidebar && workspace && heading) {
            const edge = sidebar.right
            const points = [
                [edge - 4, heading.y + 9 * renderScale],
                [edge + 15 * renderScale, heading.y + heading.height * 0.35],
                [edge - 4, heading.bottom + 12],
                [edge + 19 * renderScale, workspace.y + workspace.height * 0.36],
                [edge - 8, workspace.y + workspace.height * 0.63],
                [edge + 7, composer ? composer.y - 12 : workspace.bottom - 42],
                [edge - 18, composer ? composer.centerY : workspace.bottom - 12]
            ]
            drawSceneRoute(ctx, points, 20, routeWidth * 1.26, 0.51, palette, sidebar, "right")
        }

        if (composer) {
            const y = composer.y + 3
            const points = [
                [composer.x - 8, y + 14],
                [composer.x + composer.width * 0.12, y - 5],
                [composer.x + composer.width * 0.31, y + 9],
                [composer.x + composer.width * 0.5, y - 8],
                [composer.x + composer.width * 0.7, y + 8],
                [composer.x + composer.width * 0.88, y - 4],
                [Math.min(rightEdge, composer.right + 8), y + 5]
            ]
            drawSceneRoute(ctx, points, 42, routeWidth * 1.49, 0.61, palette, composer, "top")
            if (opticsBudget > 0.35 && Number(setting("circulation", 70)) > 0) {
                const bottom = composer.bottom - 3 * renderScale
                drawSceneRoute(ctx, [[composer.x, bottom],
                    [composer.x + composer.width * 0.27, bottom + 12 * renderScale],
                    [composer.x + composer.width * 0.66, bottom - 12 * renderScale],
                    [composer.right, bottom]], 52, routeWidth * 0.82, 0.16, palette)
            }
        }

        if (context && (chat || network)) {
            const points = [
                [context.x - 12, context.y + 10 * renderScale],
                [context.x - 35 * renderScale, context.y + context.height * 0.24],
                [context.x + 12 * renderScale, context.y + context.height * 0.46],
                [context.x - 19, context.y + context.height * 0.73],
                [context.x - 8, context.bottom - 18]
            ]
            drawSceneRoute(ctx, points, 58, routeWidth * 1.28, 0.49, palette, context, "left")
        }

        if (chat && network) {
            const left = chat.centerX < network.centerX ? chat : network
            const right = chat.centerX < network.centerX ? network : chat
            const leftY = left.y + left.height * 0.12
            const rightY = right.y + right.height * 0.12
            const points = [
                [left.x + left.width * 0.08, leftY],
                [left.x + left.width * 0.42, leftY - 18 * renderScale],
                [right.x + right.width * 0.20, rightY + 16 * renderScale],
                [right.x + right.width * 0.62, rightY]
            ]
            drawSceneRoute(ctx, points, 101, routeWidth * 0.95, 0.12, palette)
            const bottom = network.bottom - 9 * renderScale
            if (network.height > 100 * renderScale)
                drawSceneRoute(ctx, [[network.x, bottom - 8 * renderScale],
                    [network.x + network.width * 0.23, bottom - 30 * renderScale],
                    [network.x + network.width * 0.60, bottom + 4 * renderScale],
                    [network.right, bottom - 14 * renderScale]], 90, routeWidth * 1.30, 0.53, palette, network, "bottom")
        }
    }

    readonly property var qualityProfile: JubileeReference.qualities[
        conservativeGraphics ? "eco" : String(setting("quality", "balanced"))
    ] || JubileeReference.qualities.balanced
    readonly property bool effectiveMotionEnabled: motionEnabled && !conservativeGraphics
        && setting("motion", true) !== false

    readonly property bool hardwareRendering: GraphicsInfo.api !== GraphicsInfo.Software
        && GraphicsInfo.api !== GraphicsInfo.Null
        && GraphicsInfo.api !== GraphicsInfo.Unknown
    // Native multi-window RHI scenes can draw a valid QSB while Qt keeps the
    // status at Uncompiled. Fall back only for an explicit shader error.
    function photonicFocusPayload(rect) {
        if (!rect || ![rect.centerX, rect.centerY, rect.width, rect.height].every(Number.isFinite)
                || rect.width <= 0 || rect.height <= 0)
            return null
        return {x: rect.centerX - rect.width / 2, y: rect.centerY - rect.height / 2,
            w: rect.width, h: rect.height}
    }

    function photonicSnapshot() {
        const rects = ({}), masks = [], colors = [], marks = [], activeAgents = []
        function convert(r) {
            if (!r || ![r.x,r.y,r.width,r.height].every(Number.isFinite)
                    || r.width <= 0 || r.height <= 0) return null
            // Outward quantization prevents subpixel layout jitter from rebuilding
            // splines repeatedly, while never shrinking text protection.
            const x=Math.floor(r.x), y=Math.floor(r.y)
            return {x:x,y:y,w:Math.ceil(r.x+r.width)-x,h:Math.ceil(r.y+r.height)-y}
        }
        function map(key, names) {
            for (const name of names) { const r = convert(sceneItemRect(name)); if (r) { rects[key]=r; return r } }
            return null
        }
        function protect(name, pad) { const r = convert(sceneItemRect(name)); if (r) { r.pad=pad; masks.push(r) } }
        if (setting("spatialMorph",false)) map("workspace", ["mainWorkspacePane"])
        map("sidebar", ["chatHistoryPanel"])
        map("context", ["contextPane"])
        map("hero", ["overviewHeroStrip", "pageHeading"])
        map("heroCore", ["heroCore", "overviewLivingCore", "conversationLivingCore"])
        // On pages without a core no synthetic hero route is created.
        map("composer", ["taskComposerPanel"])
        map("chat", ["forgeChatPane"])
        map("orchestration", ["forgeAgentNetwork", "agentNetworkPanel"])
        map("graphArea", ["agentNetworkGraph"])
        map("graphCore", ["agentNetworkCore"])
        const protectedNames = protectedSceneNames()
        // Preserve the gutters around large reading surfaces; actual text remains masked.
        for (const name of protectedNames) {
            const large = ["chatHistoryPanel", "contextPane", "chatTranscript"].indexOf(name)>=0
            protect(name, large ? -4 : 2)
        }
        for (const name of ["heroCore", "overviewLivingCore", "conversationLivingCore", "agentNetworkCore", "agentNetworkCoreLabel", "agentNetworkHeader", "agentNetworkSummary", "agentNetworkTabs", "forgeConversationHeader", "chatWelcomeHero", "forgeStarterGrid"])
            protect(name, 3)
        // The Forge heading itself is not a text mask when its individual labels exist.
        // Non-chat pages conservatively protect their central body from overlay glare.
        if (workMode !== "forge" && workMode !== "overview") protect("mainWorkspacePane", -4)
        for (let i=0;i<6;i++) {
            const name="agentNetworkNode_"+i, r=map("node"+i,[name])
            if (!r) { colors.push(null); continue }
            protect(name, 3)
            const node=sceneTargets[name]
            const c=node && node.agentAccent ? String(node.agentAccent) : ""
            colors.push(/^#[0-9a-fA-F]{6}$/.test(c)?c:null)
            // Wave 6 exposes the actual run-scoped participant on each node.
            // Do not infer activity from the catalog or another worker with the same role.
            if (!semanticActivity.demo && node && node.modelData && node.modelData.state === "running")
                activeAgents.push(i)
        }
        const focusRect = sceneFocusRect()
        const state = ({dormant:0,awake:0,thinking:1,exploring:2,executing:3,verifying:4,completed:5,attention:6})[organismState]
        return {version:1,rects:rects,masks:masks,colors:colors,marks:marks,
            optics:materialOptics, settings:JubileeReference.sanitizeVisual(visualSettings),
            renderer:setting("renderer","auto")==="reference-canvas"?"canvas":"auto",
            state:state===undefined?0:state,view:workMode,typing:typing,reading:reading,smartComposition:setting("smartComposition",false),spatialMorph:setting("spatialMorph",false),luxOptics:setting("luxOptics",false),harmonia:setting("harmonia",false),
            semantic:{activity:semanticActivity.activity || "neutral",family:semanticActivity.family || "neutral",mode:semanticActivity.mode || "",parallel:!!semanticActivity.parallel}, activeAgents:activeAgents, semanticEnabled:setting("semanticChoreography",true), compositionEnabled:setting("aureaComposition",false),
            motion:effectiveMotionEnabled,active:active&&visible&&windowActive,
            pointer:effectiveMotionEnabled && Number(setting("speed", 100)) > 0 && pointerStrength>0.02?{x:pointerX*width,y:pointerY*height,active:true}:{x:0,y:0,active:false},
            focus:photonicFocusPayload(focusRect),
            clicks:photonicClicks}
    }
    readonly property bool useGpuField: !useReferenceField && !conservativeGraphics && fieldIntensity > 0 && hardwareRendering
        && setting("renderer", "auto") !== "canvas"
        && gpuField.status !== ShaderEffect.Error
        && gpuFieldComposite.status !== ShaderEffect.Error
        && (!gpuBloomEnabled || (bloomBlurHorizontal.status !== ShaderEffect.Error
            && bloomBlurVertical.status !== ShaderEffect.Error))
    readonly property vector4d gpuShaderStatusCodes: Qt.vector4d(
        gpuField.status, bloomBlurHorizontal.status,
        bloomBlurVertical.status, gpuFieldComposite.status)
    readonly property string nativeRendererName: useGpuField ? "Qt Quick GPU · QSB"
        : hardwareRendering && setting("renderer", "auto") !== "canvas"
            ? "Canvas 2D · QSB fallback" : "Canvas 2D"
    readonly property string referenceStatus: !knownMaterial ? "inactive-theme"
        : safeGraphics ? "safe-graphics"
        : Number(setting("intensity", 100)) <= 0 ? "light-off"
        : !referenceRequested ? "native-selected"
        : !referenceAllowed ? "webengine-not-initialized"
        : !hardwareRendering ? "qt-software-backend"
        : referenceFailure.length ? referenceFailure
        : referenceLoader.status === Loader.Error ? "qml-loader-error"
        : referenceLoader.item && referenceLoader.item.failed ? referenceLoader.item.failureReason
        : useReferenceField ? "ready" : "starting"
    readonly property string rendererName: safeGraphics ? "Static · safe graphics"
        : fieldIntensity <= 0 ? "Static · light off"
        : useReferenceField ? referenceLoader.item.rendererName
        : referenceStatus === "inactive-theme" || referenceStatus === "native-selected" ? nativeRendererName
        : nativeRendererName + " · " + referenceStatus
    readonly property real deviceScale: Window.window ? Math.max(1, Window.window.devicePixelRatio) : 1
    readonly property real estimatedPixels: Math.max(1, width * height * deviceScale * deviceScale)
    readonly property real qualityScale: setting("adaptive", "auto") === "off" ? 1.0
        : setting("adaptive", "auto") === "calm" ? 0.82
        : loadPressure === 0 ? 1.0 : loadPressure === 1 ? 0.90 : 0.78
    readonly property real renderPixelBudget: useGpuField ? 2800000 : 1250000
    readonly property real renderScale: Math.min(1, qualityProfile.dpr / deviceScale,
        Math.sqrt(renderPixelBudget / estimatedPixels)) * qualityScale
    readonly property size gpuFieldTextureSize: Qt.size(
        Math.max(1, Math.round(width * deviceScale * renderScale)),
        Math.max(1, Math.round(height * deviceScale * renderScale)))
    readonly property size gpuForceTextureSize: Qt.size(
        257, Math.max(1, Math.round(257 * height / Math.max(1, width))))
    readonly property size gpuRouteBaseTextureSize: Qt.size(257, 4)
    readonly property size gpuBloomTextureSize: Qt.size(
        Math.max(1, Math.round(gpuFieldTextureSize.width * 0.5)),
        Math.max(1, Math.round(gpuFieldTextureSize.height * 0.5)))
    readonly property bool gpuBloomEnabled: Number(setting("bloom", 95)) > 0
        && opticsBudget > 0.18
    readonly property real pressureFiberBudget: loadPressure === 0 ? 1.0
        : loadPressure === 1 ? 0.92 : 0.82
    readonly property real pressureParticleBudget: loadPressure === 0 ? 1.0
        : loadPressure === 1 ? 0.78 : 0.55
    readonly property real pressureOpticsBudget: loadPressure === 0 ? 1.0
        : loadPressure === 1 ? 0.82 : 0.60
    readonly property real pressureAnatomyBudget: loadPressure === 0 ? 1.0
        : loadPressure === 1 ? 0.88 : 0.72
    readonly property real fiberBudget: qualityProfile.fibers / 96 * pressureFiberBudget
    readonly property real particleBudget: qualityProfile.particles / 88 * pressureParticleBudget
    readonly property real opticsBudget: Math.sqrt(qualityProfile.fibers / 96)
        * pressureOpticsBudget * Number(setting("optics", 85)) / 85
        * Math.max(0, Math.min(1, Number(setting("frameBudget", 100)) / 100))
    readonly property real anatomyBudget: qualityProfile.fibers / 96 * pressureAnatomyBudget
    readonly property real detailLevel: Math.max(0.34,
        (estimatedPixels > 2200000 ? 0.48 : estimatedPixels > 1050000 ? 0.72 : 1.0)
        * qualityProfile.steps / 170
        * (loadPressure === 0 ? 1.0 : loadPressure === 1 ? 0.92 : 0.84))
    readonly property int baseFrameInterval: Math.round(1000 / qualityProfile.fps)
    readonly property int frameInterval: Math.round(baseFrameInterval
        * (loadPressure === 0 ? 1.0 : loadPressure === 1 ? 1.25 : 1.55))
    readonly property string qualityState: loadPressure === 0 ? "full"
        : loadPressure === 1 ? "reduced" : "economy"
    readonly property real fieldIntensity: safeGraphics ? 0 : (themeName === "jubilee" ? 1.0
        : themeName === "graphite" ? 0.86
        : themeName === "verdant" ? 0.72 : 0.55)
        * Math.max(0, Math.min(conservativeGraphics ? 0.35 : 1.5, Number(setting("intensity", 100)) / 100)) * contextCalm
    readonly property bool windowActive: !Window.window || Window.window.active
    readonly property bool shouldAnimate: effectiveMotionEnabled && active && visible && windowActive
        && fieldIntensity > 0 && Number(setting("speed", 100)) > 0

    function resetAdaptiveSampler() {
        lastFrameAt = 0
        qualityWindowSamples = 0
        recoveryWindows = 0
        overloadSamples = 0
        stableSamples = 0
    }

    clip: true
    Component.onCompleted: Qt.callLater(root.refreshSceneTargets)
    Loader {
        id: referenceLoader
        objectName: "referencePhotonicLoader"
        // Keep every decorative renderer in the background's stacking context.
        // A missing alpha channel (or a fully opaque WebEngine frame) must
        // never paint over a native control, dialog, or the user's text.
        parent: root
        anchors.fill: parent
        z: 3
        enabled: false
        active: root.referenceRequested && root.referenceAllowed && root.hardwareRendering && !root.referenceFailure.length
        visible: active && status !== Loader.Error && (!item || !item.failed)
        // Keep the native field visible during startup without blending two renderers.
        opacity: root.useReferenceField ? 1 : 0
        source: active ? "ReferencePhotonic.qml" : ""
        onLoaded: { item.fieldHost = root; Qt.callLater(root.refreshSceneTargets) }
    }
    Connections {
        target: referenceLoader.item
        ignoreUnknownSignals: true
        function onFailedChanged() {
            if (referenceLoader.item && referenceLoader.item.failed) {
                const reason = referenceLoader.item.failureReason
                // Destroy the failed WebEngine layer, not merely hide it.
                Qt.callLater(function() { root.referenceFailure = reason })
            }
        }
    }
    ShaderEffect {
        id: gpuRouteBase
        objectName: "livingFieldRouteBase"
        anchors.fill: parent
        visible: false
        blending: false
        fragmentShader: "shaders/living_field_base.frag.qsb"

        property real aspect: width / Math.max(1, height)
        property vector4d routeHeaderX: root.sceneRouteControlPoints("header", 0)
        property vector4d routeHeaderY: root.sceneRouteControlPoints("header", 1)
        property vector4d routeComposerX: root.sceneRouteControlPoints("composer", 0)
        property vector4d routeComposerY: root.sceneRouteControlPoints("composer", 1)
        property vector4d routeNetworkX: root.sceneRouteControlPoints("network", 0)
        property vector4d routeNetworkY: root.sceneRouteControlPoints("network", 1)
        property vector4d routeContextX: root.sceneRouteControlPoints("context", 0)
        property vector4d routeContextY: root.sceneRouteControlPoints("context", 1)

        layer.enabled: root.useGpuField
        layer.smooth: true
        layer.textureSize: root.gpuRouteBaseTextureSize
    }

    ShaderEffectSource {
        id: gpuRouteBaseTexture
        objectName: "livingFieldRouteBaseTexture"
        anchors.fill: parent
        sourceItem: gpuRouteBase
        hideSource: root.useGpuField
        live: root.useGpuField
        smooth: true
        textureSize: root.gpuRouteBaseTextureSize
        opacity: 0
    }

    ShaderEffect {
        id: gpuForceMap
        objectName: "livingFieldForceMap"
        anchors.fill: parent
        // ShaderEffectSource consumes this texture; its encoded data is not UI.
        visible: false
        blending: false
        fragmentShader: "shaders/living_field_force.frag.qsb"

        property real phase: root.phase
        property real aspect: width / Math.max(1, height)
        property vector2d viewportSize: Qt.vector2d(root.width, root.height)
        property vector2d pointer: Qt.vector2d(root.pointerX, root.pointerY)
        property real pointerStrength: root.pointerStrength
        property real pointerRadius: 104 / Math.max(1, root.height)
        property real magnetStrength: Number(root.setting("magnet", 85)) / 100
        property vector4d visualFlow: Qt.vector4d(0, 0, 0,
            Number(root.setting("turbulence", 100)) / 100)
        property vector4d visualAttention: Qt.vector4d(0, 0, 0,
            Number(root.setting("attention", 85)) / 100)
        property vector4d visualSystem: Qt.vector4d(0, 0, 0,
            root.setting("magnetic", true) ? 1 : 0)
        property vector4d focusWell: root.sceneFocusWell()
        property vector4d interaction0: root.sceneInteraction(0)
        property vector4d interaction1: root.sceneInteraction(1)
        property vector4d interaction2: root.sceneInteraction(2)
        property vector4d interaction3: root.sceneInteraction(3)
        property vector4d interaction4: root.sceneInteraction(4)
        property vector4d interaction5: root.sceneInteraction(5)
        property vector4d interaction6: root.sceneInteraction(6)
        property vector4d interaction7: root.sceneInteraction(7)

        layer.enabled: visible
        layer.smooth: true
        layer.textureSize: root.gpuForceTextureSize
    }

    ShaderEffectSource {
        id: gpuForceTexture
        objectName: "livingFieldForceTexture"
        anchors.fill: parent
        sourceItem: gpuForceMap
        hideSource: root.useGpuField
        live: root.useGpuField
        smooth: true
        textureSize: root.gpuForceTextureSize
        opacity: 0
    }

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
        property variant forceTexture: gpuForceTexture
        property variant routeBaseTexture: gpuRouteBaseTexture
        property real detailLevel: root.detailLevel
        property vector4d renderBudget: Qt.vector4d(root.fiberBudget,
            root.particleBudget, root.opticsBudget, root.anatomyBudget)
        property vector4d visualFlow: Qt.vector4d(
            Number(root.setting("flowWidth", 100)) / 100,
            Number(root.setting("curvature", 100)) / 100,
            Number(root.setting("flowDensity", 100)) / 100,
            Number(root.setting("turbulence", 100)) / 100)
        property vector4d visualLight: Qt.vector4d(
            Number(root.setting("aura", 100)) / 100,
            Number(root.setting("bloom", 95)) / 100,
            Number(root.setting("depth", 85)) / 100,
            Number(root.setting("fluid", 70)) / 100)
        property vector4d visualStructure: Qt.vector4d(
            Number(root.setting("branching", 95)) / 100,
            Number(root.setting("silkFolds", 95)) / 100,
            Number(root.setting("chromatic", 35)) / 100,
            Number(root.setting("emissive", 85)) / 100)
        property vector4d visualResponse: Qt.vector4d(
            Number(root.setting("harmony", 85)) / 100,
            Number(root.setting("resonance", 75)) / 100,
            Number(root.setting("reflection", 85)) / 100,
            Number(root.setting("scatter", 65)) / 100)
        property vector4d visualAttention: Qt.vector4d(
            Number(root.setting("attention", 85)) / 100,
            Number(root.setting("memory", 90)) / 100,
            Number(root.setting("readingCalm", 85)) / 100,
            root.setting("interactive", true) ? 1 : 0)
        property vector4d visualAnatomy: Qt.vector4d(
            Number(root.setting("routing", 85)) / 100,
            Number(root.setting("morph", 75)) / 100,
            Number(root.setting("membrane", 85)) / 100,
            Number(root.setting("topologyMorph", 100)) / 100)
        property vector4d visualAether: Qt.vector4d(
            Number(root.setting("aetherFlow", 85)) / 100,
            Number(root.setting("coreMorph", 80)) / 100,
            Number(root.setting("lightFocus", 85)) / 100,
            Number(root.setting("aetherGlass", 85)) / 100)
        property vector4d visualSystem: Qt.vector4d(
            root.setting("stateReactive", true) ? 1 : 0,
            root.setting("transfers", true) ? 1 : 0,
            root.setting("contextPhysics", true) ? 1 : 0,
            root.setting("magnetic", true) ? 1 : 0)
        property vector4d visualSculpt: Qt.vector4d(
            Number(root.setting("plasticity", 90)) / 100,
            Number(root.setting("densityMode", 0)) / 100,
            Number(root.setting("tessellation", 100)) / 100,
            Number(root.setting("frameBudget", 100)) / 100)
        property vector4d visualAdvanced: Qt.vector4d(
            Number(root.setting("circulation", 70)) / 100,
            Number(root.setting("microstructure", 80)) / 100,
            Number(root.setting("glassDepth", 90)) / 100,
            Number(root.setting("coreEvolution", 85)) / 100)
        property vector4d visualFiber: Qt.vector4d(
            Number(root.setting("fiberSilk", 90)) / 100,
            Number(root.setting("hierarchy", 85)) / 100, 0, 0)
        property vector4d featureFlags: Qt.vector4d(
            root.setting("strata", true) ? 1 : 0,
            root.setting("signatures", true) ? 1 : 0,
            root.setting("core3d", true) ? 1 : 0,
            root.setting("neural", true) ? 1 : 0)
        property vector2d profileSettings: Qt.vector2d(
            root.setting("profile", "living") === "focus" ? 0.0
                : root.setting("profile", "living") === "immersive" ? 2.0 : 1.0,
            root.setting("spectrum", "symbiotic") === "kinetic" ? 1.0 : 0.0)
        property real caustics: Number(root.setting("caustics", 75)) / 100
        property real lightScale: Number(root.setting("lightScale", 100)) / 100
        property real spectralBalance: Number(root.setting("spectralBalance", 60)) / 100
        property real choreographyEnabled: root.setting("choreography", true) ? 1 : 0
        property real magnetStrength: Number(root.setting("magnet", 85)) / 100
        property real visualThemeMode: root.setting("theme", "symbiotic") === "photon" ? 1
            : root.setting("theme", "symbiotic") === "obsidian" ? -1 : 0
        property real topologyMode: root.setting("topology", "adaptive") === "ring" ? 1
            : root.setting("topology", "adaptive") === "star" ? 2 : 0
        property real aspect: width / Math.max(1, height)
        property vector2d viewportSize: Qt.vector2d(root.width, root.height)
        property color energyColor: root.energyColor
        property color secondaryColor: root.secondaryEnergyColor
        property color tertiaryColor: root.tertiaryEnergyColor
        property color fourthColor: root.fourthEnergyColor
        property color fifthColor: root.fifthEnergyColor
        property color stateColor: root.stateColor
        property vector2d pointer: Qt.vector2d(root.pointerX, root.pointerY)
        property real pointerStrength: root.pointerStrength
        property vector4d focusWell: root.sceneFocusWell()
        property vector4d interaction0: root.sceneInteraction(0)
        property vector4d interaction1: root.sceneInteraction(1)
        property vector4d interaction2: root.sceneInteraction(2)
        property vector4d routeHeaderX: root.sceneRouteControlPoints("header", 0)
        property vector4d routeComposerX: root.sceneRouteControlPoints("composer", 0)
        property vector4d routeNetworkX: root.sceneRouteControlPoints("network", 0)
        property vector4d routeContextX: root.sceneRouteControlPoints("context", 0)
        property vector4d routeEnabled: Qt.vector4d(
            root.sceneRouteEnabled("header") ? 1 : 0,
            root.sceneRouteEnabled("composer") ? 1 : 0,
            root.sceneRouteEnabled("network") ? 1 : 0,
            root.sceneRouteEnabled("context") ? 1 : 0)

        layer.enabled: visible
        layer.smooth: true
        layer.textureSize: root.gpuFieldTextureSize
    }

    ShaderEffectSource {
        id: gpuSceneTexture
        objectName: "livingFieldSceneTexture"
        anchors.fill: parent
        sourceItem: gpuField
        hideSource: root.useGpuField
        live: root.useGpuField
        smooth: true
        textureSize: root.gpuFieldTextureSize
        opacity: 0
    }

    ShaderEffect {
        id: bloomBlurHorizontal
        objectName: "livingFieldBloomBlurHorizontal"
        anchors.fill: parent
        visible: root.useGpuField && root.gpuBloomEnabled
        fragmentShader: "shaders/living_field_blur.frag.qsb"
        property variant source: gpuSceneTexture
        property vector2d texelStep: Qt.vector2d(
            2.4 / root.gpuFieldTextureSize.width, 0)
        property real extractHighlights: 1
        layer.enabled: visible
        layer.textureSize: root.gpuBloomTextureSize
    }

    ShaderEffectSource {
        id: bloomHorizontalTexture
        anchors.fill: parent
        sourceItem: bloomBlurHorizontal
        hideSource: root.useGpuField && root.gpuBloomEnabled
        live: root.useGpuField && root.gpuBloomEnabled
        smooth: true
        textureSize: root.gpuBloomTextureSize
        opacity: 0
    }

    ShaderEffect {
        id: bloomBlurVertical
        objectName: "livingFieldBloomBlurVertical"
        anchors.fill: parent
        visible: root.useGpuField && root.gpuBloomEnabled
        fragmentShader: "shaders/living_field_blur.frag.qsb"
        property variant source: bloomHorizontalTexture
        property vector2d texelStep: Qt.vector2d(
            0, 1.7 / root.gpuBloomTextureSize.height)
        property real extractHighlights: 0
        layer.enabled: visible
        layer.textureSize: root.gpuBloomTextureSize
    }

    ShaderEffectSource {
        id: bloomBlurTextureSource
        anchors.fill: parent
        sourceItem: bloomBlurVertical
        hideSource: root.useGpuField && root.gpuBloomEnabled
        live: root.useGpuField && root.gpuBloomEnabled
        smooth: true
        textureSize: root.gpuBloomTextureSize
        opacity: 0
    }

    Canvas {
        id: gpuMaskCanvas
        objectName: "livingFieldMaskCanvas"
        width: canvasField.width
        height: canvasField.height
        scale: canvasField.scale
        transformOrigin: Item.TopLeft
        visible: root.useGpuField
        z: 1
        renderStrategy: Canvas.Cooperative
        contextType: "2d"

        onPaint: root.drawGpuReferenceMask(getContext("2d"))
        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()
        onVisibleChanged: if (visible) requestPaint()
    }

    ShaderEffectSource {
        id: gpuMaskTexture
        objectName: "livingFieldMaskTexture"
        anchors.fill: parent
        sourceItem: gpuMaskCanvas
        hideSource: root.useGpuField
        live: root.useGpuField
        smooth: true
        textureSize: root.gpuFieldTextureSize
        opacity: 0
    }

    ShaderEffect {
        id: gpuFieldComposite
        objectName: "livingFieldComposite"
        anchors.fill: parent
        visible: root.useGpuField
        blending: true
        fragmentShader: "shaders/living_field_composite.frag.qsb"
        property variant sceneTexture: gpuSceneTexture
        property variant bloomTexture: bloomBlurTextureSource
        property variant maskTexture: gpuMaskTexture
        property vector2d texelStep: Qt.vector2d(
            1 / root.gpuFieldTextureSize.width,
            1 / root.gpuFieldTextureSize.height)
        property real glow: root.gpuBloomEnabled
            ? Number(root.setting("bloom", 95)) / 100 * 0.75 * root.opticsBudget : 0
        property real glass: Number(root.setting("optics", 100)) / 100
        property real lightTheme: root.setting("theme", "symbiotic") === "photon" ? 1 : 0
        property real time: root.phase
    }

    Canvas {
        id: canvasField
        objectName: "livingFieldCanvasFallback"
        width: Math.max(1, root.width * root.renderScale)
        height: Math.max(1, root.height * root.renderScale)
        scale: root.renderScale > 0 ? 1 / root.renderScale : 1
        transformOrigin: Item.TopLeft
        visible: !root.useReferenceField && !root.useGpuField && root.fieldIntensity > 0
        z: 2
        renderStrategy: Canvas.Cooperative
        antialiasing: true
        contextType: "2d"
        property var frameFocus: null

        function rgba(colour, alpha) {
            return "rgba(" + Math.round(colour.r * 255) + ","
                + Math.round(colour.g * 255) + ","
                + Math.round(colour.b * 255) + "," + alpha + ")"
        }

        function fieldForceAt(x, y) {
            if (!root.setting("interactive", true) || !root.effectiveMotionEnabled)
                return { amp: 0, spin: 0, mx: 0, my: 0 }
            let amplitude = 0
            let spin = 0
            let mx = 0
            let my = 0
            if (root.pointerStrength > 0) {
                const dx = x - root.pointerX * width
                const dy = y - root.pointerY * height
                const radius = 104 * root.renderScale
                const distanceSquared = dx * dx + dy * dy
                if (distanceSquared < radius * radius) {
                    const distance = Math.sqrt(distanceSquared)
                    const falloff = 1 - distance / radius
                    const weight = 0.50 + root.pointerStrength * 0.65
                    amplitude = falloff * falloff * weight
                        * Number(root.setting("turbulence", 100)) / 100
                    spin = Math.sin(distance / Math.max(0.001, root.renderScale) * 0.075
                        + root.phase * 0.7) * falloff * weight
                }
            }
            for (let index = 0; index < root.interactions.length; index++) {
                const interaction = root.interactions[index]
                const dx = x - interaction.x * root.renderScale
                const dy = y - interaction.y * root.renderScale
                const radius = interaction.radius * root.renderScale
                const distanceSquared = dx * dx + dy * dy
                if (distanceSquared >= radius * radius)
                    continue
                const distance = Math.sqrt(distanceSquared)
                const falloff = 1 - distance / radius
                amplitude += falloff * falloff * interaction.boost * interaction.life
                spin += Math.sin(distance / Math.max(0.001, root.renderScale) * 0.075
                    + root.phase * 0.7) * falloff * interaction.boost * interaction.life
            }
            if (root.setting("magnetic", true)) {
                const focus = frameFocus
                if (focus) {
                    const dx = focus.centerX * root.renderScale - x
                    const dy = focus.centerY * root.renderScale - y
                    const radius = focus.radius * root.renderScale
                    const distanceSquared = dx * dx + dy * dy
                    if (distanceSquared < radius * radius) {
                        const falloff = 1 - distanceSquared / (radius * radius)
                        const force = falloff * falloff
                            * Number(root.setting("magnet", 85)) / 100 * 0.8 * 0.28
                        const maxDisplacement = 22 * root.renderScale
                        mx = Math.max(-maxDisplacement, Math.min(maxDisplacement, dx * force))
                        my = Math.max(-maxDisplacement, Math.min(maxDisplacement, dy * force))
                    }
                }
            }
            return {
                amp: Math.min(1.65, amplitude),
                spin: spin,
                mx: mx,
                my: my
            }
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

        function flowFiber(ctx, frame, startX, endX, centerY, amplitude, offset,
                           phaseOffset, gradient, lineWidth, alpha) {
            const span = Math.max(1, endX - startX)
            const fiberSilk = Math.max(0.45, Math.min(1.35,
                Number(root.setting("fiberSilk", 90)) / 100))
            const samples = Math.max(24, Math.round(root.qualityProfile.steps
                * root.renderScale))
            ctx.beginPath()
            ctx.moveTo(startX, flowY(frame, startX, startX, endX, centerY,
                amplitude, offset, phaseOffset))
            for (let index = 1; index <= samples; index++) {
                const x = startX + span * index / samples
                ctx.lineTo(x, flowY(frame, x, startX, endX, centerY,
                    amplitude, offset, phaseOffset))
            }
            ctx.strokeStyle = gradient
            ctx.lineCap = "round"
            ctx.lineJoin = "round"
            ctx.globalAlpha = alpha * (0.82 + root.energyLevel * 0.18) * fiberSilk
            ctx.shadowColor = rgba(root.energyColor, 0.62)
            ctx.shadowBlur = Math.max(2, lineWidth * 2.8)
            ctx.lineWidth = lineWidth * 2.7 * fiberSilk
            ctx.stroke()
            ctx.shadowBlur = 0
            ctx.globalAlpha *= 0.86
            ctx.lineWidth = lineWidth * 0.72 * fiberSilk
            ctx.stroke()
            ctx.globalAlpha = 1
        }

        // Every strip shares an edge with the next. Sample each lane only once
        // per paint (forces change over time), then reuse it for both fills and
        // the highlight. Two rolling buffers, at most 2 × 53 coordinates.
        function liquidSilkBands(ctx, frame, startX, endX, centerY, amplitude,
                                 firstLane, bandCount, gradient) {
            const samples = Math.min(52, Math.max(24,
                Math.round(root.qualityProfile.steps * 0.48)))
            const silk = Math.max(0, Math.min(1, Number(root.setting("fiberSilk", 90)) / 150))
            if (silk <= 0 || !bandCount)
                return
            const strokeWidth = Math.max(0.5, Number(root.setting("silkFolds", 95)) / 150 * 0.9)
            const span = endX - startX
            let previous = new Array(samples + 1), current = new Array(samples + 1)
            for (let lane = 0; lane <= bandCount; lane++) {
                const offset = (firstLane + lane) * height * 0.008
                const phaseOffset = (firstLane + lane) * 0.12
                for (let j = 0; j <= samples; j++) {
                    const x = startX + span * j / samples
                    current[j] = flowY(frame, x, startX, endX, centerY, amplitude, offset, phaseOffset)
                }
                if (lane > 0) {
                    ctx.beginPath()
                    ctx.moveTo(startX, previous[0])
                    for (let j = 1; j <= samples; j++)
                        ctx.lineTo(startX + span * j / samples, previous[j])
                    for (let j = samples; j >= 0; j--)
                        ctx.lineTo(startX + span * j / samples, current[j])
                    ctx.closePath()
                    ctx.fillStyle = gradient
                    ctx.globalAlpha = Math.min(0.16, root.fieldIntensity * silk * 0.15)
                    ctx.fill()
                    ctx.beginPath()
                    ctx.moveTo(startX, current[0])
                    for (let j = 1; j <= samples; j++)
                        ctx.lineTo(startX + span * j / samples, current[j])
                    ctx.strokeStyle = gradient
                    ctx.globalAlpha = Math.min(0.24, root.fieldIntensity * silk * 0.20)
                    ctx.lineWidth = strokeWidth
                    ctx.stroke()
                }
                const swap = previous
                previous = current
                current = swap
            }
            ctx.globalAlpha = 1
        }

        // Snapshot non-spatial inputs once, just as the reference prepares a
        // frame palette. No coefficient or pointer state is kept between paints.
        function flowFrame() {
            return {
                time: root.phase, energy: root.energyLevel,
                widthScale: Number(root.setting("flowWidth", 100)) / 100,
                curvature: Number(root.setting("curvature", 100)) / 100,
                turbulence: Number(root.setting("turbulence", 100)) / 100,
                harmony: Number(root.setting("harmony", 85)) / 150,
                aether: Number(root.setting("aetherFlow", 85)) / 150,
                choreography: root.setting("choreography", true) ? 1 : 0.55,
                topology: String(root.setting("topology", "adaptive")),
                morph: Number(root.setting("topologyMorph", 100)),
                signatures: root.setting("signatures", true),
                reading: Number(root.setting("readingCalm", 85)),
                depth: Number(root.setting("depth", 85)) / 100,
                fluid: Number(root.setting("fluid", 70)) / 100,
                force: root.effectiveMotionEnabled && root.setting("interactive", true)
                    && (root.pointerStrength > 0 || root.interactions.length > 0 || !!frameFocus)
            }
        }

        function flowY(frame, x, startX, endX, centerY, amplitude, offset, phaseOffset) {
            const span = Math.max(1, endX - startX)
            const u = Math.max(0, Math.min(1, (x - startX) / span))
            const time = frame.time
            const lane = offset / Math.max(1, height * 0.008)
            const across = Math.max(-1, Math.min(1, lane * 0.24))
            const seed = lane
            const widthScale = frame.widthScale, curvature = frame.curvature
            const turbulence = frame.turbulence, harmony = frame.harmony
            const aether = frame.aether, choreography = frame.choreography
            const sinU = Math.sin(Math.PI * u)
            const env = 0.20 + 0.91 * Math.pow(Math.max(0, sinU), 0.82)
            const twist = 0.23 + 1.05 * curvature
                * Math.cos(u * Math.PI * (2.65 + (Math.abs(seed) % 3) * 0.39)
                    + seed * 0.37 + time * (0.19 + frame.energy * 0.04) * choreography
                    + phaseOffset * 0.38)
            const ripple = Math.sin(u * (10.6 + turbulence * 0.7)
                    + time * 0.52 * choreography + seed * 0.91) * 0.30
                + Math.sin(u * 20 - time * 0.31 + seed) * 0.13
                + Math.sin(u * 31 + time * 0.2) * 0.06
            const harmonic = harmony * sinU
                * (0.55 * Math.sin(u * 12 - time * 0.40 + across * 2.4)
                    + 0.24 * Math.sin(u * 23 + time * 0.28 + across * 4))
            const fold = aether * Math.pow(sinU, 2)
                * (0.34 * Math.sin(u * 7.5 - time * 0.32 + seed * 0.45)
                    + 0.25 * across * Math.cos(u * 11.5 + time * 0.24 + seed * 0.19))
            const bend = curvature * (ripple
                + 0.15 * Math.sin(across * 6.1 + u * 19 + time * 0.72
                    + phaseOffset * 0.65)
                + 0.06 * Math.cos(across * 9.6 - u * (23 + turbulence) + time * 0.37))
            const width = 0.28 * widthScale
                * (1.02 + 0.29 * Math.sin(u * 8 + seed + time * 0.13))
                * (0.78 + 0.22 * choreography)
            const offsetField = width * env * (across * twist + fold
                + 0.24 * harmonic + bend)
            const topology = frame.topology
            const topologyPhase = topology === "ring" ? u * Math.PI * 2
                : topology === "star" ? u * Math.PI * 4 : 0
            const topologyBend = topology === "adaptive" ? 0
                : Math.sin(topologyPhase + phaseOffset + time * 0.12)
                    * frame.morph / 100 * height * 0.008
            const signature = frame.signatures
                ? width * env * sinU * 0.12
                    * Math.sin(u * 23 + time * (0.78 + frame.energy * 0.16)
                        + across * (1.8 + frame.reading * 0.0001))
                : 0
            const depth = frame.depth * width
                * sinU
                * (across * Math.sin(u * 13.4 - time * 0.61 + seed * 0.57)
                    + 0.21 * Math.cos(u * 21 + time * 0.42 + seed))
            const perspective = 420 / Math.max(250, 420 - depth * 700)
            const fluid = frame.fluid
                * sinU * 0.008
                * (Math.cos(u * 6 - time * 0.32) * 0.73
                    + Math.cos(u * 4 + time * 0.24) * 0.68)
            const pointY = centerY + offset
                + amplitude * (offsetField * perspective + signature - depth * 0.1)
                + height * fluid
            if (!frame.force) return pointY + topologyBend
            const force = fieldForceAt(x, pointY)
            const pointerOffset = width * force.amp
                * (0.1 * Math.sin(u * 16 + time * 1.1 + force.spin)
                    + 0.07 * Math.cos(u * 24 - time * 0.7 + force.spin))
            return pointY + force.my + pointerOffset + topologyBend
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
            ctx.clearRect(0, 0, width, height)
            if (root.fieldIntensity <= 0) return
            frameFocus = root.setting("interactive", true) && root.effectiveMotionEnabled
                && root.setting("magnetic", true) ? root.sceneFocusRect() : null
            ctx.globalCompositeOperation = "lighter"

            const palette = ctx.createLinearGradient(0, 0, width, 0)
            palette.addColorStop(0, rgba(root.energyColor, 0))
            for (let i = 0; i < root.resolvedPalette.length; i++) {
                palette.addColorStop(0.10 + 0.82 * i / Math.max(1, root.resolvedPalette.length - 1),
                    rgba(Qt.color(String(root.resolvedPalette[i])), 0.82))
            }
            palette.addColorStop(1, rgba(root.fifthEnergyColor, 0))

            const phase = root.phase
            if (root.setting("strata", true)) {
                ctx.save()
                ctx.globalAlpha = root.fieldIntensity * 0.045
                ctx.strokeStyle = palette
                ctx.lineWidth = Math.max(0.45, width * 0.00042)
                for (let layer = 0; layer < 3; layer++) {
                    ctx.beginPath()
                    for (let sample = 0; sample <= 32; sample++) {
                        const u = sample / 32
                        const x = width * u
                        const y = height * (0.17 + layer * 0.25)
                            + Math.sin(u * 6.2 + phase * 0.22 + layer * 1.7)
                                * height * 0.012
                        if (sample === 0)
                            ctx.moveTo(x, y)
                        else
                            ctx.lineTo(x, y)
                    }
                    ctx.stroke()
                }
                ctx.restore()
            }
            const frame = flowFrame()
            const textClearStart = width * 0.48
            const topY = height * (0.16 + Math.sin(phase * 0.24) * 0.014)
            const amplitude = Math.min(height * 0.082, 70)
            const anchoredHero = !!root.sceneRect("pageHeading") && !!(root.sceneRect("heroCore")
                || root.sceneRect("overviewLivingCore") || root.sceneRect("conversationLivingCore"))
            const ambientHeroScale = anchoredHero ? 0.20 : 1.0
            ribbon(ctx, textClearStart, width, topY, amplitude * 0.76, 0, palette,
                Math.max(0.9, width * 0.00125), root.fieldIntensity * 0.58 * ambientHeroScale)
            const hierarchy = Math.max(0.3, Math.min(1.5,
                Number(root.setting("hierarchy", 85)) / 100))
            const density = Math.max(0.3, Math.min(1.5,
                Number(root.setting("flowDensity", 100)) / 100))
            const upperBaseCount = Math.max(3, Math.round(
                root.qualityProfile.fibers / 6 * hierarchy * density))
            const upperCount = Math.max(3,
                Math.round(upperBaseCount * root.pressureFiberBudget))
            for (let lane = 0; lane < upperCount && !anchoredHero; lane++) {
                const spread = lane - (upperCount - 1) * 0.5
                flowFiber(ctx, frame, width * 0.46, width, topY, amplitude * 0.72,
                    spread * height * 0.008, spread * 0.12, palette,
                    Math.max(0.68, width * 0.00068), root.fieldIntensity * 0.42)
            }
            if (root.opticsBudget > 0.32 && !anchoredHero) {
                const bandCount = Math.min(upperCount - 1, 8)
                liquidSilkBands(ctx, frame, width * 0.46, width, topY, amplitude * 0.72,
                    -(upperCount - 1) * 0.5, bandCount, palette)
            }

            const photonCount = !anchoredHero && root.setting("transfers", true)
                && root.setting("neural", true)
                ? Math.max(1, Math.round(
                    root.qualityProfile.particles * root.pressureParticleBudget / 4)) : 0
            for (let index = 0; index < photonCount; index++) {
                const progress = 0.5 + ((phase * 0.055 + index * 0.193) % 0.5)
                const x = width * progress
                const lane = index % upperCount
                const spread = lane - (upperCount - 1) * 0.5
                const y = flowY(frame, x, width * 0.46, width, topY, amplitude * 0.72,
                    spread * height * 0.008, spread * 0.12)
                const colour = progress > 0.76 ? root.tertiaryEnergyColor : root.secondaryEnergyColor
                photon(ctx, x, y, Math.max(2.2, Math.min(width, height) * 0.0048),
                    colour, root.fieldIntensity * root.particleBudget
                        * (0.58 + root.energyLevel * 0.24))
            }

            const midY = height * (0.50 + Math.sin(phase * 0.18) * 0.022)
            if (root.detailLevel > 0.56 && !root.sceneRect("forgeChatPane")) {
                for (let lane = 0; lane < 4; lane++) {
                    const spread = lane - 1.5
                    flowFiber(ctx, frame, width * 0.12, width * 0.94, midY,
                        Math.min(height * 0.054, 44), spread * height * 0.006,
                        1.2 + spread * 0.12, palette,
                        Math.max(0.56, width * 0.00056),
                        root.fieldIntensity * root.fiberBudget * 0.22)
                }
            }

            // Orbiting currents frame the living core; paired edge braids add
            // depth without sending bright strands through the text column.
            const actualCore = root.sceneRect("heroCore") || root.sceneRect("overviewLivingCore")
                || root.sceneRect("conversationLivingCore")
            const coreX = actualCore ? actualCore.centerX : width * 0.77
            const coreY = actualCore ? actualCore.centerY : height * 0.19
            const coreMorph = Number(root.setting("coreMorph", 80)) / 100
            const coreEvolution = Number(root.setting("coreEvolution", 85)) / 100
            const orbitBaseX = Math.min(width * 0.12, height * 0.22)
                * (0.78 + coreMorph * 0.22)
            const orbitBaseY = Math.min(height * 0.09, width * 0.07)
                * (0.84 + Number(root.setting("glassDepth", 90)) / 500)
            if (root.setting("core3d", true)) {
                const orbitCount = Math.max(1, Math.ceil(3 * root.opticsBudget
                    * Number(root.setting("circulation", 70)) / 100))
                for (let orbit = 0; orbit < orbitCount; orbit++) {
                    const factor = 0.72 + orbit * 0.22
                    const orbitColour = orbit === 1
                        ? root.tertiaryEnergyColor : root.secondaryEnergyColor
                    orbitalCurrent(ctx, coreX, coreY, orbitBaseX * factor,
                        orbitBaseY * (1.16 - orbit * 0.06),
                        Math.sin(phase * 0.11 * coreEvolution + orbit) * 0.16
                            + (orbit - 1) * 0.18,
                        orbitColour, Math.max(0.58, width * 0.00048),
                        root.fieldIntensity * root.opticsBudget
                            * Number(root.setting("aetherGlass", 85)) / 100
                            * (0.14 - orbit * 0.018))
                }
                const orbitAngle = phase * 0.21 * (0.65 + coreEvolution * 0.35)
                ctx.beginPath()
                ctx.fillStyle = rgba(root.secondaryEnergyColor, 0.92)
                ctx.arc(coreX + Math.cos(orbitAngle) * orbitBaseX * 0.92,
                    coreY + Math.sin(orbitAngle) * orbitBaseY * 1.08,
                    Math.max(1.15, Math.min(width, height) * 0.0024), 0, Math.PI * 2)
                ctx.fill()
                if (root.detailLevel > 0.48 && root.opticsBudget > 0.55) {
                    ctx.beginPath()
                    ctx.fillStyle = rgba(root.tertiaryEnergyColor, 0.84)
                    ctx.arc(coreX + Math.cos(orbitAngle + Math.PI) * orbitBaseX * 0.92,
                        coreY + Math.sin(orbitAngle + Math.PI) * orbitBaseY * 1.08,
                        Math.max(0.95, Math.min(width, height) * 0.0019), 0, Math.PI * 2)
                    ctx.fill()
                }
            }

            const lowerY = height * (0.985 + Math.sin(phase * 0.19) * 0.008)
            ribbon(ctx, width * 0.04, width, lowerY, Math.min(height * 0.034, 32),
                -height * 0.01, palette, Math.max(0.75, width * 0.0010),
                root.fieldIntensity * root.fiberBudget * 0.41)
            const lowerBaseCount = Math.max(3, Math.round(root.qualityProfile.fibers / 8))
            const lowerCount = Math.max(3,
                Math.round(lowerBaseCount * root.pressureFiberBudget))
            for (let lane = 0; lane < lowerCount; lane++) {
                const spread = lane - (lowerCount - 1) * 0.5
                flowFiber(ctx, frame, 0, width, lowerY, Math.min(height * 0.042, 38),
                    spread * height * 0.008, 2.3 + spread * 0.12, palette,
                    Math.max(0.68, width * 0.00068),
                    root.fieldIntensity * root.fiberBudget * 0.36)
            }

            const edgeBaseCount = Math.max(2, Math.round(
                root.qualityProfile.fibers / 20 * hierarchy
                    * Number(root.setting("branching", 95)) / 100
                    * Number(root.setting("microstructure", 80)) / 100))
            const edgeCount = Math.max(2,
                Math.round(edgeBaseCount * root.pressureAnatomyBudget))
            for (let lane = 0; lane < edgeCount; lane++) {
                edgeFiber(ctx, 0, lane, palette,
                    Math.max(0.62, width * 0.00062),
                    root.fieldIntensity * root.anatomyBudget * 0.29)
                edgeFiber(ctx, 1, lane, palette,
                    Math.max(0.62, width * 0.00062),
                    root.fieldIntensity * root.anatomyBudget * 0.25)
            }

            if (root.setting("core3d", true)) {
                const lightFocus = Number(root.setting("lightFocus", 85)) / 100
                glow(ctx, width * 0.76, height * 0.2, Math.min(width, height)
                    * (0.18 + lightFocus * 0.07), root.energyColor,
                    root.fieldIntensity * root.opticsBudget
                        * (0.045 + root.energyLevel * 0.045))
            }
            glow(ctx, width * 0.82, height * 0.18, Math.min(width, height) * 0.12,
                root.stateColor, root.fieldIntensity * root.opticsBudget
                    * (root.setting("stateReactive", true) ? 0.025 : 0))
            if (root.memoryGlow > 0.01 && Number(root.setting("memory", 90)) > 0) {
                glow(ctx, width * 0.76, height * 0.2, Math.min(width, height) * 0.18,
                    root.stateColor, root.memoryGlow * root.fieldIntensity
                        * Number(root.setting("memory", 90)) / 100 * 0.06)
            }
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
                if (root.setting("magnetic", true)) {
                    const radius = Math.min(width, height) * 0.1
                        * (0.75 + Number(root.setting("magnet", 85)) / 150)
                    ctx.save()
                    ctx.globalAlpha = root.pointerStrength * root.opticsBudget
                        * Number(root.setting("magnet", 85)) / 150 * 0.14
                    ctx.strokeStyle = rgba(root.secondaryEnergyColor, 0.72)
                    ctx.lineWidth = Math.max(0.55, width * 0.0007)
                    for (let ring = 0; ring < 3; ring++) {
                        ctx.beginPath()
                        ctx.ellipse(root.pointerX * width, root.pointerY * height,
                            radius * (0.55 + ring * 0.15),
                            radius * (0.38 + ring * 0.13),
                            phase * 0.12 + ring * 0.55,
                            0.3 + ring * 0.5, Math.PI * 1.65 + ring * 0.45)
                        ctx.stroke()
                    }
                    ctx.restore()
                }
            }

            root.drawSceneFocusWell(ctx)
            root.drawSceneInteractions(ctx)
            root.drawSceneRoutes(ctx, palette)
            root.drawSceneCaustics(ctx)
            ctx.globalCompositeOperation = "destination-out"
            ctx.globalAlpha = 0.88
            ctx.fillStyle = "#000000"
            const protectedNames = root.protectedSceneNames()
            for (let i = 0; i < protectedNames.length; i++) {
                const rect = root.sceneRect(protectedNames[i])
                if (!rect || rect.width < 1 || rect.height < 1) continue
                const textMask = root.heroProtectionNames.indexOf(protectedNames[i]) >= 0
                    || root.forgeProtectionNames.indexOf(protectedNames[i]) >= 0
                root.eraseReadingMask(ctx, rect, textMask, root.renderScale)
            }
            ctx.globalAlpha = 1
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
        running: root.shouldAnimate && root.pointerStrength > 0
        onTriggered: root.pointerStrength = Math.max(0, root.pointerStrength - 0.04)
    }

    Timer {
        interval: 40
        repeat: true
        running: root.shouldAnimate && root.interactions.length > 0
        onTriggered: {
            const next = []
            for (let index = 0; index < root.interactions.length; index++) {
                const interaction = root.interactions[index]
                const life = interaction.life - interval / 1350
                if (life > 0)
                    next.push(Object.assign({}, interaction, { life: life }))
            }
            root.interactions = next
            canvasField.requestPaint()
        }
    }

    Timer {
        interval: 300
        repeat: true
        running: root.active && root.visible && root.windowActive && root.fieldIntensity > 0
        onTriggered: root.refreshSceneTargets()
    }

    Timer {
        interval: 40
        repeat: true
        running: root.shouldAnimate && root.memoryGlow > 0
            && Number(root.setting("memory", 90)) > 0
        onTriggered: root.memoryGlow = Math.max(0, root.memoryGlow
            - interval / (2500 + Number(root.setting("memory", 90)) * 75))
    }

    HoverHandler {
        enabled: root.effectiveMotionEnabled && root.active
            && root.setting("interactive", true)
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
        running: root.shouldAnimate && !root.useReferenceField
        onTriggered: {
            const now = Date.now()
            const expected = root.frameInterval
            const elapsed = root.lastFrameAt > 0 ? Math.max(0, now - root.lastFrameAt) : expected
            root.lastFrameAt = now

            // Adapt after repeated stalls. Recover when at least 36 of the last
            // 48 samples fit the budget, tolerating occasional scheduler jitter.
            if (root.setting("adaptive", "auto") !== "off") {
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

            }
            root.phase = (root.phase + Math.min(elapsed, 100) / 1000
                * Number(root.setting("speed", 100)) / 100 * (0.50 + 0.50 * root.contextCalm)) % 4096
        }
    }

    Connections {
        target: root
        function onSceneGeometryRevisionChanged() {
            root.clearRouteGeometryCache()
            root.requestGpuMaskPaint()
        }
        function onVisualSettingsChanged() {
            canvasField.requestPaint()
            root.requestGpuMaskPaint()
            root.resetAdaptiveSampler()
            if (root.setting("adaptive", "auto") === "off") root.loadPressure = 0
        }
        function onEnergyLevelChanged() {
            const increase = root.energyLevel - root.previousEnergyLevel
            if (increase > 0.01)
                root.memoryGlow = Math.min(1, root.memoryGlow + increase)
            root.previousEnergyLevel = root.energyLevel
            canvasField.requestPaint()
        }
        function onEnergyColorChanged() { canvasField.requestPaint() }
        function onSecondaryEnergyColorChanged() { canvasField.requestPaint() }
        function onTertiaryEnergyColorChanged() { canvasField.requestPaint() }
        function onStateColorChanged() { canvasField.requestPaint() }
        function onThemeNameChanged() { canvasField.requestPaint() }
        function onPointerStrengthChanged() { canvasField.requestPaint() }
        function onPhaseChanged() {
            if (!root.useReferenceField && !root.useGpuField)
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
    onEffectiveMotionEnabledChanged: {
        if (!effectiveMotionEnabled) {
            phase = 0
            pointerStrength = 0
            interactions = []
        }
    }
    onActiveChanged: {
        resetAdaptiveSampler()
        if (!active)
            pointerStrength = 0
    }
    onVisibleChanged: resetAdaptiveSampler()
    onWindowActiveChanged: {
        resetAdaptiveSampler()
        if (windowActive) Qt.callLater(root.refreshSceneTargets)
    }
    onWorkModeChanged: Qt.callLater(root.refreshSceneTargets)
    onSafeGraphicsChanged: { if (safeGraphics) referenceFailure = "" }
    onUseReferenceFieldChanged: { resetAdaptiveSampler(); if (!useReferenceField && fieldIntensity > 0) canvasField.requestPaint() }
    onUseGpuFieldChanged: if (useGpuField) Qt.callLater(root.requestGpuMaskPaint)
    onFieldIntensityChanged: if (!useReferenceField && !useGpuField) canvasField.requestPaint()
    onRenderScaleChanged: Qt.callLater(root.refreshSceneTargets)
    onWidthChanged: { resetAdaptiveSampler(); Qt.callLater(root.refreshSceneTargets) }
    onHeightChanged: { resetAdaptiveSampler(); Qt.callLater(root.refreshSceneTargets) }
}
