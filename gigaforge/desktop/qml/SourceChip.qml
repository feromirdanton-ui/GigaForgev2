import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Button {
    id: root

    property var host
    property var sourceData: ({})

    readonly property string sourceTitle: String(sourceData.title || sourceData.url || "Source")
    readonly property string sourceUrl: String(sourceData.url || "").trim()
    readonly property string sourceSnippet: String(sourceData.snippet || "").trim()
    readonly property string sourceDomain: {
        const declared = String(sourceData.domain || sourceData.site || "").trim()
        if (declared.length > 0)
            return declared
        const match = sourceUrl.match(/^https?:\/\/([^/:?#]+)/i)
        return match ? match[1].replace(/^www\./i, "")
            : root.host.tr("Внешний источник", "External source")
    }

    implicitWidth: Math.min(232 * host.densityScale,
        Math.max(148 * host.densityScale, sourceTitle.length * 5.4 * host.densityScale + 58 * host.densityScale))
    implicitHeight: 40 * host.densityScale
    padding: 6 * host.densityScale
    Accessible.name: sourceTitle + " · " + sourceDomain
    Accessible.description: sourceSnippet
    ToolTip {
        id: preview
        visible: root.hovered && (root.sourceSnippet.length > 0 || root.sourceUrl.length > 0)
        delay: 420
        text: root.sourceSnippet.length > 0 ? root.sourceSnippet + "\n" + root.sourceUrl : root.sourceUrl
        contentItem: Text {
            text: preview.text
            textFormat: Text.PlainText
            color: preview.palette.toolTipText
            font: preview.font
            wrapMode: Text.Wrap
            maximumLineCount: 6
            elide: Text.ElideRight
        }
        width: Math.min(420, implicitWidth)
    }

    onClicked: {
        if (sourceUrl.toLowerCase().indexOf("https://") === 0
                || sourceUrl.toLowerCase().indexOf("http://") === 0)
            Qt.openUrlExternally(sourceUrl)
    }

    ThemeTokens {
        id: themeTokens
        themeName: bridge.appearanceTheme
        light: bridge.isLightTheme
        compact: bridge.density === "compact"
        motion: bridge.motionEnabled
    }

    background: Rectangle {
        radius: themeTokens.radiusInner
        gradient: Gradient {
            GradientStop {
                position: 0
                color: root.hovered ? themeTokens.aquaTint : themeTokens.glassTop
            }
            GradientStop {
                position: 1
                color: root.hovered ? themeTokens.aquaTint : themeTokens.surface2
            }
        }
        border.color: root.hovered ? themeTokens.lineStrong : themeTokens.lineSoft
        Behavior on border.color {
            ColorAnimation { duration: bridge.motionEnabled ? 130 : 0; easing.type: Easing.OutCubic }
        }
    }

    contentItem: RowLayout {
        spacing: 6 * host.densityScale
        SmartIcon {
            Layout.preferredWidth: 19 * host.densityScale
            Layout.preferredHeight: 19 * host.densityScale
            kind: "notebook"
            accent: themeTokens.aqua
            selected: true
        }
        ColumnLayout {
            spacing: 0
            Layout.fillWidth: true
            Text {
                text: root.sourceTitle
                textFormat: Text.PlainText
                color: themeTokens.ink2
                font.family: themeTokens.text
                font.pixelSize: Math.round(8.5 * host.textScale)
                font.bold: true
                elide: Text.ElideRight
                Layout.fillWidth: true
            }
            Text {
                text: root.sourceDomain
                textFormat: Text.PlainText
                color: themeTokens.ink4
                font.family: themeTokens.mono
                font.pixelSize: Math.round(7 * host.textScale)
                elide: Text.ElideRight
                Layout.fillWidth: true
            }
        }
        Text {
            text: "↗"
            color: themeTokens.aquaInk
            font.pixelSize: Math.round(9 * host.textScale)
        }
    }
}
