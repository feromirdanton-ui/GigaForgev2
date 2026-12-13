pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// The split handle, not the top-level window, decides how much room is
// available to a template. Keep every choice reachable in a short pane.
Flickable {
    id: root
    objectName: "starterViewport"
    required property var host
    required property ThemeTokens tokens
    signal projectRequested()
    clip: true
    boundsBehavior: Flickable.StopAtBounds
    flickableDirection: Flickable.VerticalFlick
    contentWidth: width
    contentHeight: Math.max(height, body.implicitHeight + 24)
    readonly property bool compact: width < 580 || height < 360
    readonly property bool locked: host.hasDraft || bridge.running
    readonly property bool interactiveMotion: visible && host.shellMotion === true
    readonly property var accents: [tokens.primaryInk, tokens.cobaltInk, tokens.lilacInk, tokens.amberInk]
    property int highlighted: -1


    ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

    function reveal(item) {
        const y = item.mapToItem(contentItem, 0, 0).y
        contentY = Math.max(0, Math.min(contentHeight - height,
            Math.max(y + item.height + 8 - height, Math.min(y - 8, contentY))))
    }

    // Only use the empty band above the welcome row. Never insert an item
    // into the layout or draw behind the templates, text or transcript.
    Loader {
        objectName: "prismWelcomeLoader"
        x: body.x
        width: body.width
        height: Math.max(0, Math.min(96, body.y - 12, width * 0.13))
        y: Math.round(body.y - height - Math.min(16, (body.y - height) / 2))
        active: root.visible && root.host.chatSurface && height >= 26 && width >= 340
            && root.host.jubileeVisualSettings.intensity > 0
        sourceComponent: PrismSeam {
            beamPalette: root.tokens.beamPalette
            phase: root.interactiveMotion && root.host.jubileeVisualSettings.motion !== false
                ? root.host.jubileeFieldPhase : 0
            intensity: root.host.jubileeVisualSettings.intensity / 100 * (root.host.hasDraft ? 0.55 : 0.98)
        }
    }

    ColumnLayout {
        id: body
        width: Math.min(root.host.chatSurface ? 850 : 780,
            Math.max(0, root.width - (root.compact ? 24 : 44)))
        x: Math.round((root.width - width) / 2)
        y: Math.max(12, Math.round((root.height - implicitHeight) / 2))
        spacing: root.compact ? 9 : 15
        RowLayout {
            objectName: "chatWelcomeHero"
            Layout.fillWidth: true
            spacing: 10
            // A four-facet signature echoes the four templates. It is
            // static at rest; changes are finite native item transforms.
            Item {
                objectName: "starterSignature"
                visible: root.host.chatSurface && !root.compact && body.width >= 580
                Layout.preferredWidth: 62
                Layout.preferredHeight: 62
                Layout.rightMargin: 5
                Accessible.ignored: true
                rotation: root.interactiveMotion && root.highlighted >= 0 ? (root.highlighted + 1) * 12 : 0
                Behavior on rotation {
                    enabled: root.interactiveMotion
                    NumberAnimation { duration: 280; easing.type: Easing.OutCubic }
                }
                Repeater {
                    model: 4
                    delegate: Rectangle {
                        required property int index
                        anchors.centerIn: parent
                        width: 40
                        height: 40
                        radius: 11
                        rotation: 20 + 15 * index
                        scale: root.interactiveMotion && root.highlighted === index ? 1.15 : 1
                        color: "transparent"
                        border.width: 2
                        border.color: root.accents[index]
                        opacity: root.highlighted === index ? 1 : 0.72
                        antialiasing: true
                        Behavior on scale {
                            enabled: root.interactiveMotion
                            NumberAnimation { duration: 180; easing.type: Easing.OutCubic }
                        }
                    }
                }
                Rectangle {
                    anchors.centerIn: parent
                    width: 13
                    height: width
                    radius: 3
                    rotation: 45
                    color: root.highlighted < 0 ? root.tokens.primaryInk : root.accents[root.highlighted]
                    antialiasing: true
                }
            }
            ColumnLayout {
                Layout.fillWidth: true
                Layout.minimumWidth: 0
                spacing: root.compact ? 4 : 7
                Text {
                    Layout.fillWidth: true
                    text: root.host.chatSurface
                        ? root.host.tr("С чего начнём?", "What would you like to work on?")
                        : root.host.tr("Черновики по шаблону", "Start with a template")
                    color: root.tokens.ink
                    font.family: root.tokens.display
                    font.pixelSize: Math.round((root.host.chatSurface ? (root.compact ? 19 : 26)
                        : (root.compact ? 15 : 18)) * root.host.textScale)
                    font.bold: true
                    font.letterSpacing: -0.5
                    wrapMode: Text.Wrap
                }
                Text {
                    objectName: "starterHint"
                    Layout.fillWidth: true
                    text: root.host.hasDraft
                        ? root.host.tr("Очистите черновик, чтобы выбрать другой шаблон.",
                                       "Clear your draft to choose another template.")
                        : root.host.tr("Можно написать свой запрос. Шаблон вставится в черновик без отправки.",
                                       "Write your own message or choose a template to fill the draft.")
                    color: root.host.hasDraft ? root.tokens.primaryInk : root.tokens.ink2
                    font.family: root.tokens.text
                    font.pixelSize: Math.round(11 * root.host.textScale)
                    wrapMode: Text.Wrap
                }
            }
            Button {
                id: project
                objectName: "welcomeSwitchProjectButton"
                Layout.maximumWidth: Math.max(86, body.width * 0.4)
                visible: body.width >= 370
                enabled: !root.locked && !bridge.attachments.length
                text: bridge.projectName + "  ›"
                Accessible.name: root.host.tr("Сменить проект: ", "Switch project: ") + bridge.projectName
                onClicked: root.projectRequested()
                background: Rectangle {
                    radius: root.tokens.radiusControl
                    color: project.hovered ? root.tokens.primaryTint : root.tokens.surface
                    border.color: project.visualFocus ? root.tokens.primaryInk : root.tokens.line
                }
                contentItem: Text {
                    text: project.text
                    textFormat: Text.PlainText
                    color: project.enabled ? root.tokens.primaryInk : root.tokens.ink3
                    font.family: root.tokens.text
                    font.pixelSize: Math.round(10 * root.host.textScale)
                    elide: Text.ElideMiddle
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                }
            }
        }
        GridLayout {
            id: grid
            objectName: "forgeStarterGrid"
            Layout.fillWidth: true
            columns: body.width >= 470 ? 2 : 1
            columnSpacing: root.compact ? 10 : 14
            rowSpacing: root.compact ? 9 : 12
            Repeater {
                objectName: "forgeStarterRepeater"
                model: root.host.forgeStarters
                delegate: Button {
                    id: templateCard
                    required property int index
                    required property var modelData
                    readonly property bool lit: enabled && (hovered || visualFocus)
                    readonly property color accent: enabled ? root.accents[index % 4] : root.tokens.ink3
                    function wash(amount) {
                        return Qt.rgba(accent.r, accent.g, accent.b, amount)
                    }
                    onLitChanged: {
                        if (lit) root.highlighted = index % 4
                        else if (root.highlighted === index % 4) root.highlighted = -1
                    }
                    objectName: "forgeStarterButton_" + index
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0
                    Layout.preferredWidth: 1
                    Layout.preferredHeight: Math.max(root.compact ? 72 : 94, caption.implicitHeight + 20)
                    Layout.columnSpan: grid.columns === 2 && index === 2 && root.host.forgeStarters.length === 3 ? 2 : 1
                    enabled: !root.locked
                    padding: root.compact ? 10 : 14
                    Accessible.name: modelData.title
                    Accessible.description: modelData.detail + ". " + root.host.tr("Вставить черновик", "Insert draft")
                    onClicked: root.host.prepareSuggestedTask(modelData.prompt)
                    Keys.onReturnPressed: click()
                    onActiveFocusChanged: if (activeFocus) root.reveal(templateCard)
                    scale: !root.interactiveMotion ? 1 : down ? 0.974 : lit ? 1.012 : 1
                    Behavior on scale {
                        enabled: root.interactiveMotion
                        NumberAnimation { duration: 135; easing.type: Easing.OutCubic }
                    }
                    background: Rectangle {
                        radius: root.tokens.radiusInner
                        border.color: templateCard.visualFocus ? root.tokens.primaryInk
                            : templateCard.lit ? templateCard.accent : templateCard.wash(0.35)
                        border.width: templateCard.visualFocus ? 2 : 1
                        gradient: Gradient {
                            orientation: Gradient.Horizontal
                            GradientStop {
                                position: 0
                                color: Qt.tint(root.tokens.readingMiddle,
                                    templateCard.wash(templateCard.down ? 0.26 : templateCard.lit ? 0.21 : 0.14))
                            }
                            GradientStop {
                                position: 0.65
                                color: Qt.tint(root.tokens.readingMiddle, templateCard.wash(0.05))
                            }
                            GradientStop { position: 1; color: root.tokens.readingMiddle }
                        }
                        Rectangle {
                            anchors.horizontalCenter: parent.horizontalCenter
                            anchors.top: parent.top
                            width: Math.max(0, parent.width - 2 * parent.radius)
                            height: 1
                            gradient: Gradient {
                                orientation: Gradient.Horizontal
                                GradientStop { position: 0; color: "transparent" }
                                GradientStop { position: templateCard.lit ? 0.76 : 0.18
                                    color: templateCard.accent
                                    Behavior on position {
                                        enabled: root.interactiveMotion
                                        NumberAnimation { duration: 320; easing.type: Easing.OutCubic }
                                    }
                                }
                                GradientStop { position: 1; color: "transparent" }
                            }
                        }
                    }
                    contentItem: RowLayout {
                        spacing: root.compact ? 10 : 14
                        SmartIcon {
                            Layout.preferredWidth: root.compact ? 32 : 41
                            Layout.preferredHeight: Layout.preferredWidth
                            selected: templateCard.enabled
                            kind: ({inspect:"search", quality:"plan", create:"agent"})[templateCard.modelData.icon]
                                || templateCard.modelData.icon
                            accent: templateCard.accent
                            ring: "transparent"
                        }
                        ColumnLayout {
                            id: caption
                            spacing: 4
                            Layout.fillWidth: true
                            Layout.minimumWidth: 0
                            Text {
                                Layout.fillWidth: true
                                text: templateCard.modelData.title
                                color: templateCard.enabled ? root.tokens.ink : root.tokens.ink3
                                font.family: root.tokens.text
                                font.pixelSize: Math.round((root.compact ? 12 : 14) * root.host.textScale)
                                font.bold: true
                                wrapMode: Text.Wrap
                            }
                            Text {
                                Layout.fillWidth: true
                                text: templateCard.modelData.detail
                                color: root.tokens.ink2
                                font.family: root.tokens.text
                                font.pixelSize: Math.round(11 * root.host.textScale)
                                wrapMode: Text.Wrap
                            }
                        }
                        Text {
                            visible: templateCard.enabled && templateCard.width >= 300
                            text: "↗"
                            color: templateCard.accent
                            font.pixelSize: 18
                            Accessible.ignored: true
                        }
                    }
                }
            }
        }
    }
}
