import QtQuick
import QtQuick.Controls
import "OrchestraGraph.js" as Graph
Item {
    id:root
    property var tasks: []
    property string selected: ""
    property bool en: false
    signal chosen(string ident)
    property bool focusBranch: false
    readonly property var shownTasks: focusBranch ? Graph.focusTasks(tasks,selected) : tasks
    readonly property var graph: Graph.layout(shownTasks,width,height)
    function revealSelected() {
        const n=graph.nodes.find(t=>t.id===selected)
        if(!n || !visible) return
        if(n.x<scroll.contentX || n.x+n.w>scroll.contentX+scroll.width)
            scroll.contentX=Math.max(0,Math.min(scroll.contentWidth-scroll.width,n.x+(n.w-scroll.width)/2))
        if(n.y<scroll.contentY || n.y+n.h>scroll.contentY+scroll.height)
            scroll.contentY=Math.max(0,Math.min(scroll.contentHeight-scroll.height,n.y+(n.h-scroll.height)/2))
    }
    onSelectedChanged: Qt.callLater(revealSelected)
    onFocusBranchChanged: Qt.callLater(revealSelected)
    Component.onCompleted: Qt.callLater(revealSelected)
    ThemeTokens { id:theme; themeName:bridge.appearanceTheme; light:bridge.isLightTheme; compact:bridge.density==="compact" }
    Rectangle { anchors.fill:parent; color:theme.plate; radius:theme.radiusControl; border.color:theme.lineStrong }
    Canvas {
        id:edges; anchors.fill:parent
        onWidthChanged:requestPaint(); onHeightChanged:requestPaint()
        onPaint:{
            const ctx=getContext("2d");ctx.clearRect(0,0,width,height)
            root.graph.edges.forEach(function(e){
                const a=e.from,b=e.to,x1=a.x+a.w-scroll.contentX,y1=a.y+a.h/2-scroll.contentY,x2=b.x-scroll.contentX,y2=b.y+b.h/2-scroll.contentY
                if(x2<0||x1>width||Math.max(y1,y2)<0||Math.min(y1,y2)>height)return
                const mid=(x1+x2)/2, active=a.id===root.selected||b.id===root.selected
                ctx.strokeStyle=String(active?theme.primaryDeep:theme.lineStrong);ctx.lineWidth=active?2:1;ctx.beginPath();ctx.moveTo(x1,y1);ctx.bezierCurveTo(mid,y1,mid,y2,x2-5,y2);ctx.stroke();ctx.beginPath();ctx.moveTo(x2-10,y2-4);ctx.lineTo(x2-4,y2);ctx.lineTo(x2-10,y2+4);ctx.stroke()
            })
        }
        Connections { target:root; function onGraphChanged(){edges.requestPaint()} function onSelectedChanged(){edges.requestPaint()} }
        Connections { target:theme; function onLineStrongChanged(){edges.requestPaint()} function onPrimaryDeepChanged(){edges.requestPaint()} }
    }
    Flickable {
        id:scroll; anchors.fill:parent; clip:true; boundsBehavior:Flickable.StopAtBounds; contentWidth:Math.max(width,root.graph.width);contentHeight:Math.max(height,root.graph.height)
        onContentXChanged:edges.requestPaint();onContentYChanged:edges.requestPaint()
        ScrollBar.horizontal:ScrollBar{} ScrollBar.vertical:ScrollBar{}
        Repeater { model:root.graph.nodes
            Button { id:node; required property var modelData; x:modelData.x;y:modelData.y;width:modelData.w;height:modelData.h; text:modelData.title
                ToolTip.visible:hovered;ToolTip.text:modelData.title
                onClicked:root.chosen(modelData.id)
                contentItem:Column { spacing:4; Label { width:parent.width; text:node.text; textFormat:Text.PlainText; elide:Text.ElideRight; color:theme.ink; font.bold:true } Label { width:parent.width; text:(root.en?"Layer ":"Уровень ")+node.modelData.layer+" · "+(node.modelData.blocked?(root.en?"Blocked":"Ожидает"):node.modelData.state==="done"?(root.en?"Marked done":"Завершена"):root.en?"Available":"Доступна"); elide:Text.ElideRight; color:theme.ink2; font.pixelSize:11 } }
                background:Rectangle { radius:theme.radiusControl; color:node.hovered?theme.surface2:theme.rail; border.color:root.selected===node.modelData.id?theme.primaryDeep:theme.lineStrong; border.width:root.selected===node.modelData.id?2:1 }
            }
        }
    }
}
