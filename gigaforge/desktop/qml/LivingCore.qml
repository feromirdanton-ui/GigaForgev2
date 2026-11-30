import QtQuick

// The reference's ``.core-anchor`` orb.
//
// The reference does not draw a logo here: it paints a soft nebula -- a bright
// violet nucleus, a pink inner bloom, a teal rim and a wide, very faint halo,
// with no hard edge anywhere.  Our previous version put a 3D mark image in the
// middle, which read as a different object entirely (a mechanical badge with
// yellow accents against the reference's ethereal sphere).
//
// QML has no radial gradient item, so the orb is a Canvas: four concentric
// radial gradients plus two elliptical orbit rings.  Everything is derived
// from ``energy`` so the orb still reacts to the run, which is the one thing
// the reference's static demo cannot do.
Item {
    id: root

    property real energy: 0.14
    property bool active: true
    property bool motionEnabled: true
    property color accent: "#A88BFF"
    property color secondary: "#F18A9E"
    property real pulse: 0.55

    readonly property real boundedEnergy: Math.max(0, Math.min(1, energy))
    readonly property int orbitDuration: boundedEnergy > 0.72 ? 5600 : 14500

    // The reference's nucleus is violet with a pink core; the rim is the
    // phase colour.  Keeping the three stops as properties lets the orb follow
    // the theme without repainting the whole gradient logic.
    readonly property color nucleus: accent
    readonly property color bloom: secondary
    readonly property color rim: "#33EFD0"

    Canvas {
        id: orb
        anchors.fill: parent
        onPaint: {
            var ctx = getContext("2d")
            ctx.reset()
            var cx = width / 2
            var cy = height / 2
            var r = Math.min(width, height) * 0.5
            // The first paint happens before layout; a zero radius makes
            // createRadialGradient throw and leaves the orb black.
            if (r < 2)
                return

            var e = root.boundedEnergy
            var p = root.pulse

            // 1. the wide halo -- almost invisible, but it is what makes the
            //    orb sit in the panel instead of on top of it.
            var halo = ctx.createRadialGradient(cx, cy, r * 0.10, cx, cy, r * 1.75)
            halo.addColorStop(0.0, Qt.rgba(root.nucleus.r, root.nucleus.g, root.nucleus.b, 0.42 + e * 0.18))
            halo.addColorStop(0.45, Qt.rgba(root.nucleus.r, root.nucleus.g, root.nucleus.b, 0.16 + e * 0.08))
            halo.addColorStop(1.0, Qt.rgba(root.nucleus.r, root.nucleus.g, root.nucleus.b, 0.0))
            ctx.fillStyle = halo
            ctx.fillRect(0, 0, width, height)

            // 2. the body -- violet shell, pink bloom, white-hot centre.
            var body = ctx.createRadialGradient(cx - r * 0.10, cy - r * 0.12, r * 0.04, cx, cy, r * 0.98)
            body.addColorStop(0.00, Qt.rgba(1, 1, 1, 0.95))
            body.addColorStop(0.12, Qt.rgba(root.bloom.r, root.bloom.g, root.bloom.b, 0.90))
            body.addColorStop(0.38, Qt.rgba(root.nucleus.r, root.nucleus.g, root.nucleus.b, 0.78))
            body.addColorStop(0.72, Qt.rgba(root.nucleus.r * 0.55, root.nucleus.g * 0.45, root.nucleus.b * 0.85, 0.46))
            body.addColorStop(1.00, Qt.rgba(0.02, 0.05, 0.09, 0.0))
            ctx.globalAlpha = 0.68 + e * 0.26 * p
            ctx.fillStyle = body
            ctx.beginPath()
            ctx.arc(cx, cy, r * 0.98, 0, Math.PI * 2)
            ctx.fill()

            // 3. the rim -- a thin teal edge, brightest at the top-left, which
            //    is what gives the sphere its volume.
            ctx.globalAlpha = 0.30 + e * 0.22
            var rimGrad = ctx.createLinearGradient(cx - r * 0.7, cy - r * 0.7, cx + r * 0.7, cy + r * 0.7)
            rimGrad.addColorStop(0.0, Qt.rgba(root.rim.r, root.rim.g, root.rim.b, 0.85))
            rimGrad.addColorStop(0.55, Qt.rgba(root.rim.r, root.rim.g, root.rim.b, 0.10))
            rimGrad.addColorStop(1.0, Qt.rgba(root.rim.r, root.rim.g, root.rim.b, 0.0))
            ctx.strokeStyle = rimGrad
            ctx.lineWidth = Math.max(1, r * 0.035)
            ctx.beginPath()
            ctx.arc(cx, cy, r * 0.80, 0, Math.PI * 2)
            ctx.stroke()

            // 4. the orbit rings -- two flattened ellipses, the reference's
            //    "living core" signature.
            ctx.globalAlpha = 0.16 + e * 0.14
            ctx.strokeStyle = root.rim.toString()
            ctx.lineWidth = 0.9
            ctx.save()
            ctx.translate(cx, cy)
            ctx.scale(1, 0.42)
            for (var i = 0; i < 2; i++) {
                ctx.beginPath()
                ctx.arc(0, 0, r * (0.62 + i * 0.20), 0, Math.PI * 2)
                ctx.stroke()
            }
            ctx.restore()
            ctx.globalAlpha = 1
        }
        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()
    }

    Connections {
        target: root
        function onPulseChanged() { orb.requestPaint() }
        function onEnergyChanged() { orb.requestPaint() }
        function onAccentChanged() { orb.requestPaint() }
        function onSecondaryChanged() { orb.requestPaint() }
    }

    // The two travelling sparks.  They are the only moving parts, and they
    // stop dead when reduced motion is on.
    Item {
        id: outerOrbit
        width: parent.width * 0.86
        height: parent.height * 0.52
        anchors.centerIn: parent
        NumberAnimation on rotation {
            running: root.motionEnabled && root.active
            loops: Animation.Infinite
            from: 0
            to: 360
            duration: root.orbitDuration
        }
        Rectangle {
            width: 5 + root.boundedEnergy * 2
            height: width
            radius: width / 2
            x: outerOrbit.width * 0.14
            y: outerOrbit.height / 2 - height / 2
            color: root.rim
            opacity: 0.85
        }
    }

    Item {
        id: innerOrbit
        width: parent.width * 0.66
        height: parent.height * 0.38
        anchors.centerIn: parent
        NumberAnimation on rotation {
            running: root.motionEnabled && root.active
            loops: Animation.Infinite
            from: 360
            to: 0
            duration: Math.round(root.orbitDuration * 0.72)
        }
        Rectangle {
            width: 4
            height: width
            radius: width / 2
            x: innerOrbit.width * 0.88
            y: innerOrbit.height / 2 - height / 2
            color: root.bloom
            opacity: 0.8
        }
    }

    SequentialAnimation on pulse {
        running: root.motionEnabled && root.active
        loops: Animation.Infinite
        onStopped: root.pulse = 0.72
        NumberAnimation {
            to: root.boundedEnergy > 0.72 ? 1 : 0.82
            duration: root.boundedEnergy > 0.72 ? 680 : 1900
            easing.type: Easing.InOutSine
        }
        NumberAnimation {
            to: 0.42
            duration: root.boundedEnergy > 0.72 ? 680 : 1900
            easing.type: Easing.InOutSine
        }
    }

    onMotionEnabledChanged: {
        if (!motionEnabled)
            pulse = 0.72
    }
    onActiveChanged: {
        if (!active)
            pulse = 0.72
    }
}
