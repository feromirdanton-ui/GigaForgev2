pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Window

Item {
    id: root

    property string themeName: "pearl"
    property bool light: true
    property color fieldColor: "#E7EFF3"
    property color railColor: "#DDEAF2F4"
    property color energyColor: "#28E8C5"
    property color secondaryEnergyColor: "#4D9FFF"
    property var beamPalette: []
    property color prismStart: energyColor
    property color prismEnd: secondaryEnergyColor
    property real energyLevel: 0.12
    property real railWidth: 216
    property bool motionEnabled: true
    property bool fieldActive: true
    property var visualSettings: ({})
    property string workMode: ""
    property bool typing: false
    property bool reading: false
    property string organismState: "awake"
    property var semanticActivity: ({})

    readonly property bool animationActive: fieldActive && (!Window.window || Window.window.active)
    readonly property bool fieldAnimating: livingField.shouldAnimate
    readonly property real fieldPhase: livingField.displayPhase
    readonly property real fieldPulse: livingField.displayPulse
    readonly property string fieldTint: livingField.displayTint
    readonly property bool photonicReferenceActive: livingField.useReferenceField
    readonly property string rendererName: livingField.rendererName
    readonly property string referenceStatus: livingField.referenceStatus
    readonly property int qualityPressure: livingField.loadPressure
    readonly property string qualityState: livingField.qualityState
    readonly property real renderScale: livingField.renderScale
    readonly property real renderedPixels: livingField.estimatedPixels * renderScale * renderScale

    clip: true

    Rectangle {
        anchors.fill: parent
        color: root.fieldColor
    }

    // Tint the glass with the same stops as the contours. A hard-coded
    // indigo wash used to persist even with the verdant/amber material.
    function wash(ink, alpha) {
        return Qt.rgba(ink.r, ink.g, ink.b, alpha)
    }

    Rectangle {
        anchors.fill: parent
        visible: !root.light
        opacity: 0.82 + root.energyLevel * 0.18
        gradient: Gradient {
            orientation: Gradient.Horizontal
            GradientStop { position: 0.0; color: root.wash(root.prismStart, 0.075) }
            GradientStop { position: 0.28; color: "transparent" }
            GradientStop { position: 0.70; color: root.wash(livingField.tertiaryEnergyColor, 0.055) }
            GradientStop { position: 1.0; color: root.wash(root.prismEnd, 0.095) }
        }
    }

    Rectangle {
        anchors.fill: parent
        visible: !root.light
        opacity: 0.72 + root.energyLevel * 0.22
        gradient: Gradient {
            orientation: Gradient.Vertical
            GradientStop { position: 0.0; color: root.wash(livingField.secondaryEnergyColor, 0.065) }
            GradientStop { position: 0.30; color: "transparent" }
            GradientStop { position: 0.68; color: root.wash(livingField.fourthEnergyColor, 0.055) }
            GradientStop { position: 1.0; color: root.wash(root.prismEnd, 0.075) }
        }
    }

    Image {
        id: watercolorWash
        anchors.fill: parent
        visible: root.light
        source: "../../assets/watercolor-wash-v3.png"
        fillMode: Image.PreserveAspectCrop
        opacity: 0.48
        scale: 1.025
        smooth: true
    }

    Rectangle {
        anchors.left: parent.left
        anchors.top: parent.top
        anchors.bottom: parent.bottom
        width: root.railWidth
        color: root.railColor
    }

    LivingField {
        id: livingField
        anchors.fill: parent
        themeName: root.themeName
        motionEnabled: root.motionEnabled
        active: root.animationActive
        energyLevel: root.energyLevel
        stateColor: root.energyColor
        beamPalette: root.beamPalette
        visualSettings: root.visualSettings
        workMode: root.workMode
        typing: root.typing
        reading: root.reading
        organismState: root.organismState
        semanticActivity: root.semanticActivity
    }

    // The safe renderer shuts down its full field, not the selected palette.
    // These vector contours use the same screen-space gutters in every mode.
    readonly property real ribbonGain: Math.max(0, Math.min(1.5,
        Number(livingField.setting("intensity", 100)) / 100))
        * livingField.contextCalm * (root.reading ? 0.55 : 1)
    readonly property real ribbonPhase: livingField.effectiveMotionEnabled ? fieldPhase : 0
    readonly property var workspace: livingField.sceneItemRect("mainWorkspacePane")
    readonly property var composer: workspace && livingField.sceneItemRect("taskComposerPanel")

    Loader {
        objectName: "prismSeamLoader"
        active: root.visible && root.ribbonGain > 0 && root.railWidth > 0 && width > 0 && height >= 120
        x: root.railWidth + 4
        y: root.workspace ? root.workspace.y + 1 : 58
        width: Math.min(16, root.composer ? Math.max(0, root.composer.x - x) : 16)
        height: Math.max(0, root.workspace ? root.workspace.height - 2 : root.height - 98)
        sourceComponent: PrismSeam {
            vertical: true
            startInk: root.prismStart
            endInk: root.prismEnd
            beamPalette: livingField.resolvedPalette
            phase: root.ribbonPhase
            intensity: root.ribbonGain
        }
    }

    Loader {
        objectName: "prismComposerLoader"
        active: root.visible && root.ribbonGain > 0 && width > 80 && height > 0 && y >= 0
        // Same control span as the full field, confined above the input plate.
        readonly property vector4d route: livingField.sceneRouteControlPoints("composer", 0)
        x: Math.round(route.x * root.width)
        y: root.composer ? root.composer.y - height : -height
        width: Math.max(0, Math.round(route.w * root.width) - x)
        height: Math.max(0, Math.min(9, Number(livingField.sceneTargets.mainWorkspacePane?.spacing ?? 9)))
        sourceComponent: PrismSeam {
            beamPalette: livingField.resolvedPalette
            phase: root.ribbonPhase
            intensity: root.ribbonGain * 0.83
        }
    }
}
