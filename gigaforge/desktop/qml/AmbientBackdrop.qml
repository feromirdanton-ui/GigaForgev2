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
    property real energyLevel: 0.12
    property real railWidth: 216
    property bool motionEnabled: true
    property bool fieldActive: true

    readonly property bool animationActive: fieldActive && (!Window.window || Window.window.active)
    readonly property string rendererName: livingField.rendererName
    readonly property int qualityPressure: livingField.loadPressure
    readonly property string qualityState: livingField.qualityState
    readonly property real renderScale: livingField.renderScale
    readonly property real renderedPixels: livingField.estimatedPixels * renderScale * renderScale

    clip: true

    Rectangle {
        anchors.fill: parent
        color: root.fieldColor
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
    }
}
