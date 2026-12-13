import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "Intellectus.js" as Intellectus

RowLayout {
    id: root
    objectName: "intellectusShelf"
    property var host
    spacing: 5
    ThemeTokens { id: theme; themeName: bridge.appearanceTheme; light: bridge.isLightTheme; compact: bridge.density === "compact" }
    Button {
        text: "INTELLECTUS"
        Accessible.name: host.tr("Единое рабочее пространство", "Unified workspace")
        ToolTip.visible:hovered; ToolTip.text:Accessible.name+" · Ctrl+Shift+I"
        checkable:true; checked:host.activePage==="intellectus"; onClicked:host.navigateTo("intellectus",false)
        font.pixelSize:11; font.bold:true
    }
    ListView {
        id: list; Layout.fillWidth:true; Layout.preferredHeight:32; orientation:ListView.Horizontal; clip:true; spacing:4; model:host.intellectusPins
        ScrollBar.horizontal:ScrollBar { policy:ScrollBar.AsNeeded }
        delegate:Rectangle {
            required property var modelData
            width:Math.min(180,Math.max(92,tabLabel.implicitWidth+38)); height:28; radius:theme.radiusControl
            color:host.intellectusIsCurrent(modelData)?theme.primaryTint:theme.surface2; border.color:theme.controlLine
            RowLayout { anchors.fill:parent; spacing:0
                Button { id:tabLabel; Layout.fillWidth:true; Layout.minimumWidth:0; Layout.fillHeight:true; text:modelData.title; padding:4; flat:true; ToolTip.visible:hovered; ToolTip.text:modelData.title; Accessible.name:modelData.title; onClicked:host.activateIntellectus(modelData)
                    contentItem:Label { text:tabLabel.text; textFormat:Text.PlainText; elide:Text.ElideRight; color:theme.ink; verticalAlignment:Text.AlignVCenter; font.pixelSize:11 }
                }
                Button { Layout.preferredWidth:24; Layout.fillHeight:true; text:"×"; flat:true; Accessible.name:host.tr("Открепить ","Unpin ")+modelData.title; onClicked:host.unpinIntellectus(modelData.key) }
            }
        }
    }
    Button { text:"+"; Accessible.name:host.tr("Закрепить текущее пространство","Pin current workspace"); ToolTip.visible:hovered; ToolTip.text:Accessible.name; enabled:host.intellectusPins.length<8; onClicked:host.pinCurrentIntellectus() }
}
