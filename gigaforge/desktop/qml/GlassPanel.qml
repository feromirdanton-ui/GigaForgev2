import QtQuick

// A glass panel: the reference's ``.surface``, in QML.
//
// The reference builds it from four stacked effects -- a gradient body, a
// 1px inner highlight along the top edge, an inset bottom shadow, and a
// ``backdrop-filter: blur(22px) saturate(150%)``.  Qt Quick has no backdrop
// filter, so the blur is *not* faked with a translucent fill and a promise:
// the panel is opaque enough to be legible on its own, and the highlight and
// inset shadow are drawn as real rectangles.  That is the honest version --
// a panel that claims to blur what is behind it and does not is worse than a
// panel that simply sits on top.
//
// ``tone`` tints the body: ``neutral`` (default), ``accent``, ``mint``,
// ``amber``, ``danger``.  The tint is a low-alpha wash of the tone's *fill*
// token, never its ink token -- a panel is seen, not read.
Rectangle {
    id: root

    ThemeTokens {
        id: themeTokens
        themeName: bridge.appearanceTheme
        light: bridge.isLightTheme
        compact: bridge.density === "compact"
        motion: bridge.motionEnabled
    }

    default property alias contentData: body.data
    property int inset: 14
    property string tone: "neutral"
    property bool interactive: false
    property bool elevated: false
    property color accentEdge: "transparent"

    readonly property color toneWash: tone === "accent" ? themeTokens.primaryTint
        : tone === "mint" ? themeTokens.mintTint
        : tone === "amber" ? themeTokens.amberTint
        : tone === "danger" ? themeTokens.redTint
        : "transparent"

    radius: themeTokens.radius
    color: "transparent"
    border.width: 1
    border.color: interactive && hoverArea.containsMouse
        ? themeTokens.lineStrong : themeTokens.line

    gradient: Gradient {
        GradientStop {
            position: 0.0
            color: root.toneWash.a > 0
                ? Qt.rgba(root.toneWash.r, root.toneWash.g, root.toneWash.b, 0.55)
                : themeTokens.glassTop
        }
        GradientStop {
            position: 1.0
            color: root.toneWash.a > 0
                ? Qt.rgba(root.toneWash.r, root.toneWash.g, root.toneWash.b, 0.30)
                : themeTokens.glassBottom
        }
    }

    // The top-edge highlight.  One pixel, full width, inset by the radius so it
    // does not poke out of the rounded corners.
    Rectangle {
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.leftMargin: root.radius * 0.6
        anchors.rightMargin: root.radius * 0.6
        height: 1
        color: themeTokens.glassHighlight
        radius: 1
    }

    // The inset bottom shadow: a short gradient strip that reads as depth
    // without a real shadow pass.
    Rectangle {
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.margins: 1
        height: Math.min(18, root.height * 0.25)
        radius: Math.max(0, root.radius - 1)
        gradient: Gradient {
            GradientStop { position: 0.0; color: "transparent" }
            GradientStop { position: 1.0; color: Qt.rgba(0, 0, 0, 0.18) }
        }
    }

    // An optional accent edge on the left, used by the task card to show run
    // state without recolouring the whole panel.
    Rectangle {
        visible: root.accentEdge.a > 0
        anchors.left: parent.left
        anchors.top: parent.top
        anchors.bottom: parent.bottom
        anchors.topMargin: root.radius * 0.5
        anchors.bottomMargin: root.radius * 0.5
        width: 3
        radius: 2
        color: root.accentEdge
    }

    MouseArea {
        id: hoverArea
        anchors.fill: parent
        hoverEnabled: true
        acceptedButtons: Qt.NoButton
        enabled: root.interactive
    }

    Item {
        id: body
        anchors.fill: parent
        anchors.margins: root.inset
    }
}
