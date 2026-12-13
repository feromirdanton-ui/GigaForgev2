import QtQuick
import GigaForge.Apotheosis 1.0

// Deliberately isolated: the main QML can start without the optional C++ module.
Item {
    id: root
    property var fieldHost: null
    readonly property bool usable: fieldHost !== null && fibers.routes.length > 0 && !optics.shaderFailed
    GpuFiberItem {
        id: fibers
        anchors.fill: parent
        routes: root.fieldHost ? root.fieldHost.nativeRouteSpecs : []
        phase: root.fieldHost ? root.fieldHost.phase : 0
        prism: root.fieldHost ? root.fieldHost.setting("spectrum", "symbiotic") === "kinetic" : false
        fibers: root.fieldHost ? Math.max(3, Math.round(40 * root.fieldHost.fiberBudget)) : 18
        intensity: root.fieldHost ? root.fieldHost.fieldIntensity : 0
        silk: root.fieldHost ? Math.min(1, Number(root.fieldHost.setting("fiberSilk", 90))/150) : 0.6
        bloom: root.fieldHost ? Math.min(1, Number(root.fieldHost.setting("bloom", 95))/150) : 0
        // Use the existing application's adaptive controller; avoid double governance.
        adaptive: false
    }
    ApotheosisOptics {
        id: optics
        anchors.fill: parent
        sourceField: fibers
        // Conservative SDR default: the prototype's float FBO path needs target RHI validation.
        hdr: false
        sceneTextureSize: root.fieldHost ? root.fieldHost.gpuFieldTextureSize : Qt.size(1,1)
        bloomEnabled: root.fieldHost ? root.fieldHost.gpuBloomEnabled : false
        farEnabled: root.fieldHost ? root.fieldHost.loadPressure === 0 : false
        bloomGain: root.fieldHost ? Math.min(1.2, Number(root.fieldHost.setting("bloom", 95))/100) * root.fieldHost.pressureOpticsBudget : 0
        glassGain: root.fieldHost ? Math.min(1, Number(root.fieldHost.setting("glassDepth", 90))/150) : 0
        protection: 1
        regions: root.fieldHost ? root.fieldHost.nativeRegions : []
    }
}
