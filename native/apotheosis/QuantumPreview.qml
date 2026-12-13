import QtQuick
import QtQuick.Window
import GigaForge.Experimental 1.0
Window {
    id: win; visible: true; width: 1540; height: 900; color: "#030b14"
    title: "Quantum Native R6 — experimental QSG geometry"
    property bool motion: true
    FiberItem { id: field; anchors.fill: parent; prism: true; fibers: 29; intensity: 1.1; silk: 0.9; bloom: 0.9
        routes: [
            {points:[[.16,.19],[.27,.10],[.39,.20],[.50,.12],[.62,.19],[.79,.12]],width:34,opacity:.75},
            {points:[[.16,.20],[.15,.34],[.17,.49],[.15,.67],[.16,.84]],width:19,opacity:.5},
            {points:[[.16,.84],[.30,.81],[.43,.86],[.58,.81],[.79,.85]],width:27,opacity:.65},
            {points:[[.80,.17],[.78,.36],[.81,.54],[.78,.73],[.80,.87]],width:20,opacity:.5}
        ]
        NumberAnimation on phase { from: 0; to: 62.83185; duration: 50000; loops: Animation.Infinite; running: win.motion && win.active && win.visible }
    }
    Text { x: 24; y: 20; color: "#d8edf8"; text: "QSG experimental geometry · Space: pause · P: spectrum"; font.pixelSize: 17 }
    Item { anchors.fill: parent; focus: true; Keys.onSpacePressed: win.motion = !win.motion; Keys.onPressed: function(event) { if (event.key === Qt.Key_P) { field.prism = !field.prism; event.accepted = true } } }
}
