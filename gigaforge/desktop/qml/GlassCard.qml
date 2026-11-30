import QtQuick
import QtQuick.Effects

Rectangle {
    id: root
    ThemeTokens { id: themeTokens; themeName: bridge.appearanceTheme; light: bridge.isLightTheme; compact: bridge.density === "compact"; motion: bridge.motionEnabled }
    default property alias contentData: body.data
    property int inset: 16
    property bool flat: false
    property bool dark: false
    // The reference gives every panel a real drop shadow --
    // ``0 18px 38px rgba(0,0,0,.28)`` plus a faint teal bloom
    // ``0 0 26px rgba(45,229,209,.06)`` -- and the QML had none, which is why
    // the panels read as flat rectangles pasted on the field.  ``shadow`` is
    // opt-in because the shadow is drawn by a MultiEffect on the card itself,
    // and a card nested inside another card would double it.
    property bool shadow: false
    property real shadowBlur: 38
    property color shadowColor: "#47000000"
    // ``dark`` used to force a square, borderless card, which is why setting a
    // radius on the sidebar had no effect at all: GlassCard overwrote it.  The
    // reference draws the rail as a rounded floating card, so the square look
    // is now its own opt-in flag rather than a side effect of being dark.
    property bool square: root.dark
    property bool glass: false
    property color glassTint: themeTokens.light ? "#B8DFF0E5" : "#CC0B251B"
    property color surface: "transparent"
    property color accent: "transparent"

    readonly property color face: root.surface.a > 0
                                  ? root.surface
                                  : (root.dark ? themeTokens.rail : themeTokens.surface)

    radius: root.square ? 0 : themeTokens.radius
    color: root.face
    gradient: Gradient {
        GradientStop {
            position: 0.0
            color: root.surface.a > 0 ? root.surface
                  : root.dark ? themeTokens.rail2 : root.glass ? themeTokens.glassTop : themeTokens.surface2
        }
        GradientStop {
            position: 1.0
            color: root.surface.a > 0 ? root.surface
                  : root.dark ? themeTokens.rail : root.glass ? root.glassTint : themeTokens.glassBottom
        }
    }
    border.color: root.dark ? "#00000000" : root.glass ? themeTokens.lineStrong : themeTokens.line
    border.width: root.flat || root.square ? 0 : 1

    Rectangle {
        visible: root.glass && !root.dark
        anchors.fill: parent
        anchors.margins: 1
        radius: Math.max(0, root.radius - 1)
        color: "transparent"
        border.color: themeTokens.glassHighlight
        border.width: 1
    }

    Rectangle {
        visible: root.glass && !root.dark
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.margins: 1
        height: 1
        color: themeTokens.glassHighlight
        radius: 1
    }

    Rectangle {
        visible: root.accent.a > 0
        anchors.left: parent.left
        anchors.top: parent.top
        anchors.bottom: parent.bottom
        width: 3
        color: root.accent
        radius: 2
    }

    Item {
        id: body
        anchors.fill: parent
        anchors.margins: root.inset
    }

    // The reference's panel shadow.  A MultiEffect on the card would shadow the
    // card's own children too, so the shadow is a separate rounded rectangle
    // placed *behind* the face and blurred: same geometry, same radius, no
    // content.  ``layer.enabled`` is what makes the blur cheap -- the source is
    // rasterised once instead of every frame.
    //
    // ``z: -1`` is not enough on its own: a child declared after the card's own
    // background still paints over it, and the card's background is the card
    // itself (a Rectangle), not a child.  So the shadow is only drawn when the
    // card is *not* the thing being shadowed -- i.e. the caller uses
    // ``PanelShadow`` as a sibling instead.  Kept here for the flat case.
    Rectangle {
        id: shadowSource
        visible: false
        anchors.fill: parent
        radius: root.radius
        color: root.shadowColor
        layer.enabled: root.shadow
    }
    MultiEffect {
        anchors.fill: shadowSource
        source: shadowSource
        visible: root.shadow
        shadowEnabled: true
        shadowBlur: root.shadowBlur / 100
        shadowColor: root.shadowColor
        shadowVerticalOffset: 18
        shadowOpacity: 0.9
        blurEnabled: true
        blur: 0.6
        blurMax: 48
        z: -1
    }
}
