import QtQuick

// Experimental stand only. Offscreen passes are released when disabled.
Item {
    id: root
    property Item sourceField
    property bool bloomEnabled: true
    property bool farEnabled: true
    property real bloomGain: 1.0
    property vector4d maskA: Qt.vector4d(0,0,0,0)
    property vector4d maskB: Qt.vector4d(0,0,0,0)
    property real protection: 1
    property real exposure: 1.15
    property real glassGain: 0.9
    property bool hdr: true
    readonly property bool nearOn: bloomEnabled && bloomGain > 0 && width > 0 && height > 0
    readonly property bool farOn: nearOn && farEnabled
    readonly property size halfSize: Qt.size(Math.max(1,Math.ceil(width/2)),Math.max(1,Math.ceil(height/2)))
    readonly property size quarterSize: Qt.size(Math.max(1,Math.ceil(width/4)),Math.max(1,Math.ceil(height/4)))
    ShaderEffectSource { format: root.hdr ? ShaderEffectSource.RGBA16F : ShaderEffectSource.RGBA8; id: scene; sourceItem: root.sourceField; hideSource: true; visible: false; smooth: true; wrapMode: ShaderEffectSource.ClampToEdge }
    ShaderEffect { id: nearX; width: root.halfSize.width; height: root.halfSize.height; visible: root.nearOn
        property var source: scene
        property vector2d stepSize: Qt.vector2d(2/Math.max(1,root.width),0)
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
    ShaderEffect { anchors.fill: parent
        property var source: scene
        property var nearField: root.nearOn ? ny : scene
        property var farField: root.farOn ? fy : scene
        property real nearGain: root.nearOn ? root.bloomGain*.85 : 0
        property real farGain: root.farOn ? root.bloomGain*.65 : 0
        property real protection: root.protection
        property vector4d maskA: root.maskA
        property vector4d maskB: root.maskB
        property vector4d optics: Qt.vector4d(root.exposure,root.glassGain,0,0)
        fragmentShader: "qrc:/singularity/shaders/hyperion_composite.frag.qsb" }
}
