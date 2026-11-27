import QtQuick

Item {
    id: root

    property string themeName: "pearl"
    property bool light: true
    property color fieldColor: "#E7EFF3"
    property color railColor: "#DDEAF2F4"
    property real railWidth: 216

    clip: true

    Rectangle {
        anchors.fill: parent
        color: root.fieldColor
    }

    Image {
        anchors.fill: parent
        visible: root.light
        source: "../../assets/watercolor-wash-v3.png"
        fillMode: Image.PreserveAspectCrop
        opacity: 0.48
        smooth: true
    }

    Rectangle {
        anchors.left: parent.left
        anchors.top: parent.top
        anchors.bottom: parent.bottom
        width: root.railWidth
        color: root.railColor
    }

    Canvas {
        id: auroraCanvas
        anchors.fill: parent
        renderStrategy: Canvas.Cooperative
        antialiasing: true

        onPaint: {
            var ctx = getContext("2d")
            ctx.reset()

            function blob(x, y, radius, colour) {
                var gradient = ctx.createRadialGradient(x, y, 0, x, y, radius)
                gradient.addColorStop(0, colour)
                gradient.addColorStop(1, "rgba(255,255,255,0)")
                ctx.fillStyle = gradient
                ctx.fillRect(x - radius, y - radius, radius * 2, radius * 2)
            }

            if (root.themeName === "pearl") {
                blob(width * 0.86, height * 0.02, width * 0.43, "rgba(18,166,196,0.11)")
                blob(width * 0.02, height * 0.38, width * 0.36, "rgba(15,165,127,0.08)")
                blob(width * 0.56, height * 1.02, width * 0.40, "rgba(31,91,224,0.045)")
                blob(width * 0.93, height * 0.67, width * 0.32, "rgba(15,165,127,0.06)")
                ctx.strokeStyle = "rgba(11,27,36,0.022)"
            } else if (root.themeName === "graphite") {
                blob(width * 0.85, height * 0.02, width * 0.35, "rgba(45,212,191,0.06)")
                blob(width * 0.03, height * 0.72, width * 0.32, "rgba(109,141,255,0.055)")
                blob(width * 0.68, height * 1.02, width * 0.34, "rgba(183,166,255,0.045)")
                ctx.strokeStyle = "rgba(150,176,196,0.052)"
            } else {
                blob(width * 0.88, height * 0.03, width * 0.42, "rgba(52,211,153,0.085)")
                blob(width * 0.03, height * 0.75, width * 0.34, "rgba(94,234,212,0.06)")
                blob(width * 0.62, height * 1.02, width * 0.36, "rgba(124,140,255,0.055)")
                blob(width * 0.37, height * 0.12, width * 0.25, "rgba(240,194,123,0.04)")
                ctx.strokeStyle = "rgba(134,239,195,0.018)"
            }

            if (root.themeName !== "graphite")
                return

            ctx.lineWidth = 1
            for (var x = 0; x <= width; x += 56) {
                ctx.beginPath()
                ctx.moveTo(x, 0)
                ctx.lineTo(x, height)
                ctx.stroke()
            }
            for (var y = 0; y <= height; y += 56) {
                ctx.beginPath()
                ctx.moveTo(0, y)
                ctx.lineTo(width, y)
                ctx.stroke()
            }
        }

        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()
    }

    onThemeNameChanged: auroraCanvas.requestPaint()
}
