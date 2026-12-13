import QtQuick
import QtQuick.Controls
import "CognitioGraph.js" as Graph

Item {
    id: root
    property string source: ""
    property var links: ({topics:[],related:[]})
    property bool en: false
    readonly property var graph: Graph.layout(source,links)
    readonly property int hiddenCount: graph.hidden
    signal fileRequested(string path)
    signal topicRequested(string id)
    implicitHeight: 208
    ThemeTokens { id: theme; themeName: bridge.appearanceTheme; light: bridge.isLightTheme; compact: bridge.density === "compact" }
    Rectangle { anchors.fill: parent; radius: theme.radiusControl; color: theme.plate; border.color: theme.lineStrong }
    Canvas {
        id: edges; anchors.fill: parent
        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()
        onPaint: {
            const ctx=getContext("2d");ctx.clearRect(0,0,width,height)
            const nodes=root.graph.nodes
            root.graph.edges.forEach(function(e){
                const a=nodes.find(function(n){return n.id===e.from}), b=nodes.find(function(n){return n.id===e.to})
                if(!a||!b)return
                const x1=a.x*width,y1=a.y*height,x2=b.x*width,y2=b.y*height
                const mid=(x1+x2)/2
                ctx.strokeStyle=String(theme.lineStrong);ctx.lineWidth=1.5;ctx.beginPath();ctx.moveTo(x1,y1);ctx.bezierCurveTo(mid,y1,mid,y2,x2,y2);ctx.stroke()
            })
        }
        Connections { target: root; function onGraphChanged(){edges.requestPaint()} }
        Connections { target: theme; function onLineStrongChanged(){edges.requestPaint()} }
    }
    Repeater {
        model: root.graph.nodes
        delegate: Button {
            id: node
            required property var modelData
            width: parent.width*.285; height: 32
            x: parent.width*modelData.x-width/2; y: parent.height*modelData.y-height/2
            text: modelData.title
            Accessible.name: (modelData.kind==="topic"?(root.en?"Research topic: ":"Тема: "):(root.en?"File: ":"Файл: "))+modelData.value
            ToolTip.visible: hovered
            ToolTip.text: modelData.value
            contentItem: Label { text: node.text; textFormat: Text.PlainText; color: theme.ink; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; elide: Text.ElideRight; font.pixelSize: 11 }
            background: Rectangle { radius: theme.radiusControl; color: node.hovered ? theme.surface2 : theme.rail; border.color: node.modelData.kind==="source" || node.activeFocus ? theme.primaryDeep : theme.lineStrong; border.width: node.activeFocus ? 2 : 1 }
            onClicked: if(modelData.kind==="topic")root.topicRequested(modelData.value);else root.fileRequested(modelData.value)
        }
    }
}
