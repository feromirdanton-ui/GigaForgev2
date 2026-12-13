pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: root

    property var tokens
    property real textScale: 1
    property string language: "ru"
    property string phase: "ready"

    readonly property var phases: [
        { key: "ready", ru: "Готовность", en: "Ready", glyph: "✓", color: "#33EFD0" },
        { key: "thinking", ru: "Размышление", en: "Thinking", glyph: "◈", color: "#6CA9FF" },
        { key: "research", ru: "Исследование", en: "Research", glyph: "⌕", color: "#A88BFF" },
        { key: "working", ru: "Выполнение", en: "Working", glyph: "▶", color: "#FFCB75" },
        { key: "checking", ru: "Проверка", en: "Checking", glyph: "⛨", color: "#75D9FF" },
        { key: "done", ru: "Завершение", en: "Done", glyph: "⚑", color: "#72E8A5" },
        { key: "attention", ru: "Внимание", en: "Attention", glyph: "⚠", color: "#F18A9E" }
    ]

    implicitWidth: 0
    implicitHeight: 43
    Layout.minimumWidth: 0
    Layout.minimumHeight: 43
    Layout.preferredHeight: 43
    Layout.maximumHeight: 43

    Flickable {
        id: strip
        anchors.fill: parent
        clip: true
        contentWidth: phaseRow.width
        contentHeight: height
        boundsBehavior: Flickable.StopAtBounds
        flickableDirection: Flickable.HorizontalFlick

        ScrollBar.horizontal: ScrollBar {
            policy: strip.contentWidth > strip.width
                ? ScrollBar.AsNeeded : ScrollBar.AlwaysOff
            height: 3
        }

        RowLayout {
            id: phaseRow
            width: Math.max(strip.width, root.phases.length * 72)
            height: strip.height
            spacing: 2

            Repeater {
                model: root.phases

                delegate: Item {
                    id: phaseItem
                    required property var modelData
                    readonly property bool current: phaseItem.modelData.key === root.phase
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    Layout.minimumWidth: 0

                    Rectangle {
                        anchors.fill: parent
                        anchors.margins: 1
                        radius: 30
                        color: parent.current
                            ? Qt.rgba(Qt.color(phaseItem.modelData.color).r,
                                Qt.color(phaseItem.modelData.color).g,
                                Qt.color(phaseItem.modelData.color).b, 0.20)
                            : "#071824"
                        border.width: 1
                        border.color: parent.current ? phaseItem.modelData.color : "#284757"
                    }

                    Rectangle {
                        anchors.fill: parent
                        anchors.margins: -2
                        radius: 32
                        visible: parent.current
                        color: "transparent"
                        border.width: 2
                        border.color: Qt.rgba(Qt.color(phaseItem.modelData.color).r,
                            Qt.color(phaseItem.modelData.color).g,
                            Qt.color(phaseItem.modelData.color).b, 0.30)
                    }

                    RowLayout {
                        anchors.centerIn: parent
                        spacing: 5

                        Rectangle {
                            Layout.preferredWidth: 5
                            Layout.preferredHeight: 5
                            radius: 2.5
                            color: phaseItem.modelData.color
                            opacity: phaseItem.current ? 1 : 0.75
                        }

                        Text {
                            text: root.language === "en"
                                ? phaseItem.modelData.en : phaseItem.modelData.ru
                            color: phaseItem.current && root.tokens
                                ? root.tokens.ink
                                : root.tokens ? root.tokens.ink2 : "#C3D8E4"
                            font.family: root.tokens ? root.tokens.mono : "monospace"
                            font.pixelSize: Math.round(11 * root.textScale)
                            font.bold: phaseItem.current
                        }
                    }
                }
            }
        }
    }
}
