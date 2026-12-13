import QtQuick
import QtQuick.Window
import "photonic/materia.js" as Materia

Rectangle {
    id: root
    ThemeTokens { id: themeTokens; themeName: bridge.appearanceTheme; light: bridge.isLightTheme; compact: bridge.density === "compact"; motion: bridge.motionEnabled }
    default property alias contentData: body.data
    property int inset: 16
    property bool flat: false
    property bool dark: false
    property bool glass: false
    property string compositionRole: "neutral"
    property string materialRole: compositionRole
    property color glassTint: themeTokens.glassBottom
    property color surface: "transparent"
    property color accent: "transparent"

    // The host opts into the denser reading surface. Never repaint a
    // caller-supplied surface or another theme using Jubilee's dark palette.
    readonly property bool materia: themeTokens.jubileeTheme && surface.a === 0
        && materialRole !== "neutral" && !!Window.window && Window.window.materialDesign === true
    readonly property var material: materia ? Materia.surface(materialRole, activeFocus ? 1 : 0) : null
    function tone(c) { return Qt.rgba(c[0], c[1], c[2], c[3]) }

    // A solid three-stop plate protects reading and editing from moving light
    // behind it. Other panels retain real translucency. Explicit caller colours
    // win even on glass panels (e.g. terminals and embedded file previews).
    readonly property bool readingPlate: materialRole === "reading" || materialRole === "settings"
    readonly property bool writingPlate: materialRole === "composer"
    readonly property color topTone: surface.a > 0 ? surface
        : readingPlate ? themeTokens.readingTop : writingPlate ? themeTokens.composerStart
        : dark ? themeTokens.rail2 : material ? tone(material.top)
        : glass ? themeTokens.glassTop : themeTokens.surface2
    readonly property color midTone: surface.a > 0 ? surface
        : writingPlate ? themeTokens.composerMiddle
        : readingPlate || dark ? themeTokens.readingMiddle
        : material ? tone(material.middle) : themeTokens.surface2
    readonly property color baseTone: surface.a > 0 ? surface
        : readingPlate ? themeTokens.readingBottom : writingPlate ? themeTokens.composerEnd
        : dark ? themeTokens.rail : material ? tone(material.bottom)
        : glass ? glassTint : themeTokens.glassBottom

    radius: root.dark ? 0 : themeTokens.radius
    color: baseTone
    gradient: Gradient {
        orientation: root.writingPlate ? Gradient.Horizontal : Gradient.Vertical
        GradientStop { position: 0; color: root.topTone }
        GradientStop { position: 0.48; color: root.midTone }
        GradientStop { position: 1; color: root.baseTone }
    }
    // Keep a palette-coloured silhouette on the reading plate even when
    // Safe removes the inset highlights. Explicit colours still win.
    border.color: root.readingPlate && root.glass && !root.surface.a ? themeTokens.lineStrong
        : root.material ? root.tone(root.material.edge)
        : root.glass ? themeTokens.lineStrong : themeTokens.line
    border.width: root.flat || root.dark ? 0 : 1

    // Native, non-interactive reflections below the controls. No blur pass,
    // layer capture, per-frame callbacks, or extra surface in safe graphics.
    readonly property bool faceted: (glass || dark || materia) && !flat && !surface.a
        && width > 64 && height > 32 && (!Window.window || Window.window.safeGraphics !== true)
    readonly property var optics: faceted && Window.window ? Window.window.jubileeVisualSettings : null
    readonly property real polish: !faceted ? 0 : Math.min(1, (optics?.reflection ?? 85) / 115)
    readonly property real depth: !faceted ? 0 : Math.min(1, (optics?.glassDepth ?? 90) / 130)

    Rectangle {
        visible: root.depth > 0 && !root.dark
        anchors.fill: parent
        anchors.margins: 2
        radius: Math.max(0, root.radius - 2)
        color: "transparent"
        opacity: root.depth
        border.color: themeTokens.glassHighlight
    }
    Rectangle {
        visible: root.polish > 0 && !root.dark
        anchors.top: parent.top
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.topMargin: 1
        width: Math.max(0, parent.width - 2 * root.radius)
        height: 1
        opacity: root.polish
        gradient: Gradient {
            orientation: Gradient.Horizontal
            GradientStop { position: 0; color: "transparent" }
            GradientStop { position: 0.16; color: themeTokens.rimStart }
            GradientStop { position: 0.26; color: themeTokens.light ? themeTokens.rimStart : "#DBFFFF" }
            GradientStop { position: 0.56; color: "transparent" }
            GradientStop { position: 0.86; color: themeTokens.rimEnd }
            GradientStop { position: 1; color: "transparent" }
        }
    }
    Rectangle {
        visible: root.depth > 0 && !root.dark
        anchors.bottom: parent.bottom
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottomMargin: 1
        width: Math.max(0, parent.width - 2 * root.radius)
        height: 1
        opacity: root.depth * 0.65
        gradient: Gradient {
            orientation: Gradient.Horizontal
            GradientStop { position: 0; color: "transparent" }
            GradientStop { position: 0.72; color: themeTokens.rimEnd }
            GradientStop { position: 1; color: "transparent" }
        }
    }
    Rectangle {
        visible: root.polish > 0
        x: root.dark ? parent.width - 1 : 1
        anchors.verticalCenter: parent.verticalCenter
        height: Math.max(0, parent.height - 2 * root.radius)
        width: 1
        opacity: root.polish * 0.62
        gradient: Gradient {
            GradientStop { position: 0; color: "transparent" }
            GradientStop { position: 0.18; color: themeTokens.rimStart }
            GradientStop { position: 0.68; color: "transparent" }
            GradientStop { position: 0.9; color: themeTokens.rimEnd }
            GradientStop { position: 1; color: "transparent" }
        }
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
}
