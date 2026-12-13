import QtQuick
import QtQuick.Window
import GigaForge.Experimental 1.0
Window {
    id: win; visible: true; width: 1540; height: 900; color: "#030b14"
    title: "Apotheosis R10 — experimental HDR optics"
    property bool motion: true
    property bool previewPrism: true
    property bool bloomOn: true
    property bool maskOn: true
    property bool glassOn: true
    property bool hdrOn: true
    property double lastFrame: 0
    property real averageFrameMs: 0
    property int frameSamples: 0
    function region(item) {
        if (!item.visible || win.width <= 0 || win.height <= 0) return Qt.vector4d(0,0,0,0)
        return Qt.vector4d(item.x/win.width,item.y/win.height,item.width/win.width,item.height/win.height)
    }
    onFrameSwapped: {
        const now = Date.now()
        if (motion && active && visible && lastFrame > 0) {
            const dt=now-lastFrame
            field.observeFrame(dt)
            if(dt >= 1 && dt <= 250) {
                averageFrameMs = frameSamples ? averageFrameMs*.9 + dt*.1 : dt
                frameSamples++
            }
        }
        lastFrame = motion && active && visible ? now : 0
    }
    onMotionChanged: lastFrame = 0
    onActiveChanged: lastFrame = 0
    onVisibleChanged: lastFrame = 0
    GpuFiberItem { id: field; anchors.fill: parent; prism: win.previewPrism; fibers: 29; intensity: 1.1; silk: 0.9; bloom: win.bloomOn ? 0.9 : 0
        routes: [
            {points:[[.16,.19],[.27,.10],[.39,.20],[.50,.12],[.62,.19],[.79,.12]],width:34,opacity:.75},
            {points:[[.16,.20],[.15,.34],[.17,.49],[.15,.67],[.16,.84]],width:19,opacity:.5},
            {points:[[.16,.84],[.30,.81],[.43,.86],[.58,.81],[.79,.85]],width:27,opacity:.65},
            {points:[[.80,.17],[.78,.36],[.81,.54],[.78,.73],[.80,.87]],width:20,opacity:.5}
        ]
        property double phaseTick: 0
        Timer {
            interval: 16; repeat: true; running: win.motion && win.active && win.visible
            onRunningChanged: field.phaseTick = 0
            onTriggered: {
                const now = Date.now()
                const dt = field.phaseTick > 0 ? Math.max(0, Math.min(100, now-field.phaseTick)) : 16
                field.phaseTick = now
                field.phase = (field.phase + dt * .00125) % 4096
            }
        }
    }
    ApotheosisOptics { anchors.fill: parent; sourceField: field; bloomEnabled: win.bloomOn; farEnabled: field.tier === 0
        hdr: win.hdrOn; glassGain: win.glassOn ? .9 : 0; bloomGain: field.tier >= 2 ? .35 : 1.0; protection: win.maskOn ? 1 : 0
        regions: [win.region(chatPanel), win.region(contextPanel), win.region(headerLabel), win.region(graphPanel)] }
    Rectangle { id: chatPanel; x: win.width*.18; y: win.height*.24; width: win.width*.31; height: win.height*.48; radius: 16; color: "#80112435"; border.color: "#486779"
        Text { anchors.centerIn: parent; color: "#c5dce7"; text: "Protected content · test panel" } }
    Rectangle { id: contextPanel; x: win.width*.81; y: win.height*.22; width: win.width*.16; height: win.height*.50; radius: 16; color: "#80112435"; border.color: "#486779"
        Text { anchors.centerIn: parent; color: "#c5dce7"; text: "Context · test" } }
    Rectangle { id: graphPanel; x: win.width*.55; y: win.height*.40; width: win.width*.16; height: win.height*.32; radius: 16; color: "#80112435"; border.color: "#486779"
        Text { anchors.centerIn: parent; color: "#c5dce7"; text: "Orchestration · test" } }
    Text { id: headerLabel; x: 24; y: 20; color: "#d8edf8"; text: "Apotheosis · Space: pause · P: spectrum · A: adaptive · B: bloom · M: mask · G: glass · H: HDR · tier " + field.tier + (win.frameSamples ? " · frame interval " + win.averageFrameMs.toFixed(1) + " ms" : ""); font.pixelSize: 17 }
    Item { anchors.fill: parent; focus: true; Keys.onSpacePressed: win.motion = !win.motion; Keys.onPressed: function(event) { if (event.key === Qt.Key_G) { win.glassOn = !win.glassOn; event.accepted = true } else if (event.key === Qt.Key_H) { win.hdrOn = !win.hdrOn; event.accepted = true } else if (event.key === Qt.Key_A) { field.adaptive = !field.adaptive; event.accepted = true } else if (event.key === Qt.Key_B) { win.bloomOn = !win.bloomOn; event.accepted = true } else if (event.key === Qt.Key_M) { win.maskOn = !win.maskOn; event.accepted = true } else if (event.key === Qt.Key_P) { win.previewPrism = !win.previewPrism; event.accepted = true } } }
}
