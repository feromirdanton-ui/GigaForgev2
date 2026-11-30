import QtQuick

// The living field: the reference's signature background, in QML.
//
// The reference draws it on a canvas with a WebGL fast path and a Canvas 2D
// fallback, and spends most of its code on adaptive quality, frame budgets and
// effect governance.  None of that is ported here, and the reason is worth
// stating: this is a *background*.  It has no data in it, it never carries
// meaning, and a frame budget that drops fibres is a solution to a problem this
// surface does not have -- Qt Quick already composites it on the GPU.
//
// What is ported is the look: a deep field, three drifting colour wells, a
// slow lattice of fibres that bends toward the pointer, and a soft vignette.
// What is deliberately *not* ported is the reference's own admission that its
// "circulation" and "flow sculpting" controls are decorative -- there is no
// settings panel here pretending they change anything.
//
// Cost control: the canvas repaints on a timer, not every frame, and the timer
// stops when ``motionEnabled`` is false or the window is not visible.  A static
// field is a single paint.
Item {
    id: root

    property bool motionEnabled: true
    property color accent: "#33F2D2"
    property color secondary: "#75A5FF"
    property color tertiary: "#A68BFF"
    property color base: "#030B14"
    property real intensity: 1.0
    // 0 = still, 1 = full drift.  Bound to the run state so the field calms
    // when nothing is happening and quickens while a task runs.
    property real energy: 0.35

    readonly property int fibreCount: 26
    readonly property int stepCount: 34

    // Pointer position in local coordinates, or (-1,-1) when outside.
    property real pointerX: -1
    property real pointerY: -1

    property real phase: 0

    onMotionEnabledChanged: timer.running = motionEnabled && root.visible
    onVisibleChanged: timer.running = motionEnabled && root.visible
    Component.onCompleted: timer.running = motionEnabled && root.visible

    Timer {
        id: timer
        interval: 40
        repeat: true
        running: root.motionEnabled && root.visible
        onTriggered: {
            root.phase += 0.012 * (0.4 + root.energy)
            field.requestPaint()
        }
    }

    Canvas {
        id: field
        anchors.fill: parent
        renderStrategy: Canvas.Cooperative

        onPaint: {
            var ctx = getContext("2d")
            ctx.reset()
            var w = width
            var h = height
            if (w <= 0 || h <= 0)
                return

            // Base wash: the field colour, then three radial wells.  The wells
            // are the only place the accent colours appear at full strength;
            // everything else is a low-alpha tint of them.
            ctx.fillStyle = root.base
            ctx.fillRect(0, 0, w, h)

            function well(cx, cy, radius, colour, alpha) {
                var g = ctx.createRadialGradient(cx, cy, 0, cx, cy, radius)
                g.addColorStop(0, colour)
                g.addColorStop(1, "rgba(0,0,0,0)")
                ctx.globalAlpha = alpha * root.intensity
                ctx.fillStyle = g
                ctx.fillRect(cx - radius, cy - radius, radius * 2, radius * 2)
            }

            // The alphas are a contrast budget, not a taste call.  At 0.10 /
            // 0.09 / 0.07 the three wells composite to #1F4454 at the centre
            // of the brightest one, and ink4 (#7C99AB) is 3.48:1 on it --
            // below AA, on the surface that carries every 9px label.  At 0.55
            // of those values the same point is #142D39 and ink4 is 4.78:1.
            // test_qml_living_field_contrast.py recomputes this from these
            // numbers, so raising one fails the suite.
            var drift = Math.sin(root.phase * 0.6) * 0.04
            well(w * (0.45 + drift), h * 0.02, w * 0.55, root.accent, 0.055)
            well(w * 1.02, h * 1.0, w * 0.46, root.tertiary, 0.050)
            well(w * 0.02, h * 0.72, w * 0.40, root.secondary, 0.039)

            // Fibres: each is a polyline that starts on one edge and drifts
            // across, bending toward the pointer when it is inside the field.
            // The bend is the only interactive part, and it is what makes the
            // surface feel alive rather than animated.
            ctx.globalAlpha = 1
            ctx.lineWidth = 1
            var hasPointer = root.pointerX >= 0 && root.pointerY >= 0
            for (var f = 0; f < root.fibreCount; f++) {
                var seed = f * 0.618
                var y0 = h * ((f + 0.5) / root.fibreCount)
                var amp = h * (0.05 + 0.03 * Math.sin(seed * 6.28))
                var colour = f % 3 === 0 ? root.accent : (f % 3 === 1 ? root.secondary : root.tertiary)
                ctx.strokeStyle = colour
                ctx.globalAlpha = 0.030 + 0.017 * Math.sin(seed * 3.1 + root.phase)
                ctx.beginPath()
                for (var s = 0; s <= root.stepCount; s++) {
                    var t = s / root.stepCount
                    var x = t * w
                    var y = y0
                        + Math.sin(t * 6.28 * 1.4 + seed * 9 + root.phase * 0.9) * amp
                        + Math.sin(t * 6.28 * 0.6 + seed * 4) * amp * 0.5
                    if (hasPointer) {
                        var dx = x - root.pointerX
                        var dy = y - root.pointerY
                        var d2 = dx * dx + dy * dy
                        var reach = w * 0.16
                        if (d2 < reach * reach) {
                            var k = 1 - Math.sqrt(d2) / reach
                            y += (root.pointerY - y) * k * k * 0.22
                        }
                    }
                    if (s === 0)
                        ctx.moveTo(x, y)
                    else
                        ctx.lineTo(x, y)
                }
                ctx.stroke()
            }

            // Vignette: darkens the corners so the glass panels above read as
            // lit from the centre, which is what the reference's panels rely on.
            var vg = ctx.createRadialGradient(w * 0.5, h * 0.45, Math.min(w, h) * 0.25,
                                              w * 0.5, h * 0.45, Math.max(w, h) * 0.78)
            vg.addColorStop(0, "rgba(0,0,0,0)")
            vg.addColorStop(1, "rgba(0,0,0,0.55)")
            ctx.globalAlpha = 1
            ctx.fillStyle = vg
            ctx.fillRect(0, 0, w, h)
        }

        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()
    }

    MouseArea {
        anchors.fill: parent
        hoverEnabled: true
        acceptedButtons: Qt.NoButton
        onPositionChanged: function(mouse) {
            root.pointerX = mouse.x
            root.pointerY = mouse.y
            if (!root.motionEnabled)
                field.requestPaint()
        }
        onExited: {
            root.pointerX = -1
            root.pointerY = -1
            if (!root.motionEnabled)
                field.requestPaint()
        }
    }
}
