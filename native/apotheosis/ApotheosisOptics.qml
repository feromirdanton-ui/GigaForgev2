import QtQuick

// Experimental stand only. Offscreen passes are released when disabled.
Item {
    id: root
    readonly property bool shaderFailed: composite.status === ShaderEffect.Error
        || (nearOn && (nearX.status === ShaderEffect.Error || nearY.status === ShaderEffect.Error))
        || (farOn && (farX.status === ShaderEffect.Error || farY.status === ShaderEffect.Error))
    property Item sourceField
    property bool bloomEnabled: true
    property bool farEnabled: true
    property real bloomGain: 1.0
    property vector4d maskA: Qt.vector4d(0,0,0,0)
    property vector4d maskB: Qt.vector4d(0,0,0,0)
    // Supply normalized Qt.vector4d rectangles from the same scene. Bind their coordinates to layout properties.
    property var regions: []
    function regionAt(index) {
        const r = regions[index]
        if (!r || !isFinite(r.x) || !isFinite(r.y) || !isFinite(r.z) || !isFinite(r.w) || r.z <= 0 || r.w <= 0) return Qt.vector4d(0,0,0,0)
        return r
    }
    property real protection: 1
    property real exposure: 1.15
    property real glassGain: 0.9
    property bool hdr: true
    readonly property bool nearOn: bloomEnabled && bloomGain > 0 && width > 0 && height > 0
    readonly property bool farOn: nearOn && farEnabled
    property size sceneTextureSize: Qt.size(Math.max(1,Math.round(width)),Math.max(1,Math.round(height)))
    readonly property size halfSize: Qt.size(Math.max(1,Math.ceil(sceneTextureSize.width/2)),Math.max(1,Math.ceil(sceneTextureSize.height/2)))
    readonly property size quarterSize: Qt.size(Math.max(1,Math.ceil(sceneTextureSize.width/4)),Math.max(1,Math.ceil(sceneTextureSize.height/4)))
    ShaderEffectSource { format: root.hdr ? ShaderEffectSource.RGBA16F : ShaderEffectSource.RGBA8; id: scene; sourceItem: root.sourceField; textureSize: root.sceneTextureSize; hideSource: true; visible: false; smooth: true; wrapMode: ShaderEffectSource.ClampToEdge }
    ShaderEffect { id: nearX; width: root.halfSize.width; height: root.halfSize.height; visible: root.nearOn
        property var source: scene
        property vector2d stepSize: Qt.vector2d(2/Math.max(1,root.sceneTextureSize.width),0)
        fragmentShader: "qrc:/singularity/shaders/genesis_blur.frag.qsb" }
    ShaderEffectSource { format: root.hdr ? ShaderEffectSource.RGBA16F : ShaderEffectSource.RGBA8; id: nx; sourceItem: root.nearOn ? nearX : null; hideSource: true; visible: false; smooth: true; textureSize: root.halfSize }
    ShaderEffect { id: nearY; width: root.halfSize.width; height: root.halfSize.height; visible: root.nearOn
        property var source: nx
        property vector2d stepSize: Qt.vector2d(0,1/root.halfSize.height)
        fragmentShader: "qrc:/singularity/shaders/genesis_blur.frag.qsb" }
    ShaderEffectSource { format: root.hdr ? ShaderEffectSource.RGBA16F : ShaderEffectSource.RGBA8; id: ny; sourceItem: root.nearOn ? nearY : null; hideSource: true; visible: false; smooth: true; textureSize: root.halfSize }
    ShaderEffect { id: farX; width: root.quarterSize.width; height: root.quarterSize.height; visible: root.farOn
        property var source: ny
        property vector2d stepSize: Qt.vector2d(2/root.halfSize.width,0)
        fragmentShader: "qrc:/singularity/shaders/genesis_blur.frag.qsb" }
    ShaderEffectSource { format: root.hdr ? ShaderEffectSource.RGBA16F : ShaderEffectSource.RGBA8; id: fx; sourceItem: root.farOn ? farX : null; hideSource: true; visible: false; smooth: true; textureSize: root.quarterSize }
    ShaderEffect { id: farY; width: root.quarterSize.width; height: root.quarterSize.height; visible: root.farOn
        property var source: fx
        property vector2d stepSize: Qt.vector2d(0,1/root.quarterSize.height)
        fragmentShader: "qrc:/singularity/shaders/genesis_blur.frag.qsb" }
    ShaderEffectSource { format: root.hdr ? ShaderEffectSource.RGBA16F : ShaderEffectSource.RGBA8; id: fy; sourceItem: root.farOn ? farY : null; hideSource: true; visible: false; smooth: true; textureSize: root.quarterSize }
    ShaderEffect { id: composite; anchors.fill: parent
        property var source: scene
        property var nearField: root.nearOn ? ny : scene
        property var farField: root.farOn ? fy : scene
        property real nearGain: root.nearOn ? root.bloomGain*.85 : 0
        property real farGain: root.farOn ? root.bloomGain*.65 : 0
        property real protection: root.protection
        property vector4d maskA: root.regions.length ? root.regionAt(0) : root.maskA
        property vector4d maskB: root.regions.length ? root.regionAt(1) : root.maskB
        property vector4d maskC: root.regionAt(2)
        property vector4d maskD: root.regionAt(3)
        property vector4d maskE: root.regionAt(4)
        property vector4d maskF: root.regionAt(5)
        property vector4d maskG: root.regionAt(6)
        property vector4d maskH: root.regionAt(7)
        property vector4d optics: Qt.vector4d(root.exposure,root.glassGain,0,0)
        fragmentShader: "qrc:/singularity/shaders/apotheosis_composite.frag.qsb" }
}
