pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "JubileeReference.js" as JubileeReference

Item {
    id: root
    property var host
    property var visualSettings: ({})
    signal visualSettingsEdited(var values)
    implicitHeight: controls.implicitHeight
    readonly property bool safe: visualSettings.safeGraphics === true
    readonly property bool lit: visualSettings.intensity > 0
    readonly property bool canAnimate: !safe && lit && bridge.motionEnabled && visualSettings.motion !== false
    readonly property bool nativeField: !safe && lit && !host.photonicReferenceActive

    function setValue(key, value) {
        const next = Object.assign({}, visualSettings)
        next[key] = value
        visualSettingsEdited(JubileeReference.unifiedVisual(next))
    }
    function tr(ru, en) { return host.tr(ru, en) }

    ThemeTokens {
        id: theme
        themeName: bridge.appearanceTheme
        light: bridge.isLightTheme
        compact: bridge.density === "compact"
        motion: bridge.motionEnabled
    }

    component Group: SettingsGroup {
        host: root.host
        tokens: theme
        Layout.fillWidth: true
        Layout.fillHeight: true
        Layout.minimumWidth: 0
        Layout.preferredWidth: 1
        Layout.alignment: Qt.AlignTop
    }
    component Hint: Text {
        Layout.fillWidth: true
        Layout.minimumWidth: 0
        textFormat: Text.PlainText
        color: theme.ink2
        font.family: theme.text
        font.pixelSize: Math.round(11 * root.host.textScale)
        lineHeight: 1.15
        wrapMode: Text.Wrap
    }

    component Quality: SettingsAction {
        required property string quality
        objectName: "settingsQuality_" + quality
        host: root.host
        tokens: theme
        accent: theme.lilacInk
        enabled: !root.safe && root.lit
        selected: root.visualSettings.quality === quality
        onClicked: root.setValue("quality", quality)
        Layout.fillWidth: true
        Layout.minimumWidth: 0
        Layout.preferredWidth: 1
    }

    component LightLevel: ColumnLayout {
        id: level
        required property string key
        required property string title
        required property color tint
        required property int maximum
        Layout.fillWidth: true
        spacing: 0
        RowLayout {
            Layout.fillWidth: true
            Hint {
                text: level.title
                color: level.enabled ? theme.ink : theme.ink3
                font.weight: Font.Medium
            }
            Hint {
                text: Math.round(track.value) + "%"
                color: level.enabled ? level.tint : theme.ink3
                font.family: theme.mono
                Layout.fillWidth: false
            }
        }
        Slider {
            id: track
            objectName: "settingsLevel_" + level.key
            Accessible.name: level.title
            Layout.fillWidth: true
            implicitHeight: 38
            horizontalPadding: 1
            from: 0
            to: level.maximum
            stepSize: 1
            value: Number(root.visualSettings[level.key] || 0)
            onMoved: root.setValue(level.key, Math.round(value))
            // Qt Quick's Basic slider handles arrows but not both endpoints.
            // Write the preference, not track.value, to preserve its binding.
            Keys.onPressed: function(event) {
                if (event.modifiers !== Qt.NoModifier) return
                if (event.key === Qt.Key_Home) root.setValue(level.key, track.from)
                else if (event.key === Qt.Key_End) root.setValue(level.key, track.to)
                else return
                event.accepted = true
            }
            background: Rectangle {
                x: track.leftPadding
                y: (track.height - height) / 2
                width: track.availableWidth
                height: 6
                radius: 3
                color: theme.field
                border.color: theme.lineStrong
                Rectangle {
                    width: track.visualPosition * parent.width
                    height: parent.height
                    radius: parent.radius
                    gradient: Gradient {
                        orientation: Gradient.Horizontal
                        GradientStop { position: 0; color: track.enabled ? theme.primary : theme.line }
                        GradientStop { position: 1; color: track.enabled ? level.tint : theme.lineStrong }
                    }
                }
            }
            handle: Rectangle {
                x: track.leftPadding + track.visualPosition * (track.availableWidth - width)
                y: (track.height - height) / 2
                implicitWidth: 21
                implicitHeight: 21
                radius: 11
                color: track.enabled ? level.tint : theme.ink3
                border.color: track.visualFocus ? theme.ink : theme.field2
                border.width: track.visualFocus ? 3 : 2
                scale: root.host.shellMotion && track.pressed ? 1.18 : 1
                Behavior on scale {
                    enabled: root.host.shellMotion
                    NumberAnimation { duration: 95 }
                }
            }
        }
    }

    GridLayout {
        id: controls
        width: parent.width
        columns: width < 670 ? 1 : 2
        columnSpacing: 12
        rowSpacing: 12

        Group {
            objectName: "settingsLightingPalette"
            title: root.tr("Световые волны", "Light waves")
            note: root.host.themeLabel(bridge.appearanceTheme)
            SettingsToggle {
                objectName: "settingsLightMotion"
                host: root.host
                tokens: theme
                Layout.fillWidth: true
                enabled: !root.safe
                checked: root.visualSettings.motion !== false
                onToggled: root.setValue("motion", checked)
                text: root.tr("Анимация фона", "Animate background")
                Accessible.description: lightNote.text
            }
            LightLevel {
                key: "intensity"
                title: root.tr("Яркость", "Intensity")
                tint: theme.amberInk
                maximum: 100
            }
            LightLevel {
                key: "speed"
                title: root.tr("Скорость", "Speed")
                tint: theme.lilacInk
                maximum: 200
                enabled: root.canAnimate
            }
            Hint {
                id: lightNote
                text: !root.lit
                    ? root.tr("Повысьте яркость, чтобы вернуть световые волны.", "Raise the brightness to bring back the waves.")
                    : root.safe
                    ? root.tr("Яркость меняет статичный рисунок. При 0% волны исчезнут.",
                              "Brightness adjusts the still pattern. Set it to 0% to hide the waves.")
                    : !bridge.motionEnabled
                    ? root.tr("Чтобы вернуть движение, включите «Анимацию интерфейса» на вкладке «Стиль».",
                              "To restore motion, enable Interface motion in Style.")
                    : root.canAnimate && root.visualSettings.speed === 0
                    ? root.tr("Скорость 0% останавливает движение фона.", "Speed at 0% pauses background motion.")
                    : root.tr("Цвета волн следуют теме на вкладке «Стиль». Яркость 0% скрывает волны.",
                              "The waves follow your theme in Style. Set brightness to 0% to hide them.")
            }
        }

        Group {
            title: root.tr("Качество графики", "Render quality")
            accent: theme.lilacInk
            SettingsToggle {
                objectName: "safeGraphicsPreference"
                host: root.host
                tokens: theme
                Layout.fillWidth: true
                enabled: !root.host.graphicsForced
                checked: root.safe
                onToggled: root.setValue("safeGraphics", checked)
                text: root.tr("Безопасная графика", "Safe graphics")
                Accessible.description: safetyNote.text
            }
            Hint {
                id: safetyNote
                text: root.host.graphicsForced
                    ? root.tr("Только для этого запуска. Перезапустите без GIGAFORGE_SAFE_GRAPHICS=1, чтобы использовать сохранённые настройки.",
                              "This launch only. Restart without GIGAFORGE_SAFE_GRAPHICS=1 to use your saved preferences.")
                    : root.tr("Та же тема и панели, но без анимации, WebEngine и световых шейдеров.",
                              "Keeps your theme and panels without motion, WebEngine or lighting shaders.")
            }
            Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: theme.line }
            RowLayout {
                Layout.fillWidth: true
                spacing: 6
                Quality { quality: "eco"; text: root.tr("Эконом", "Eco") }
                Quality { quality: "balanced"; text: root.tr("Баланс", "Balanced") }
                Quality { quality: "high"; text: root.tr("Высокое", "High") }
            }
            Hint {
                text: root.safe || !root.lit
                    ? root.tr("Качество сохранено для обычного режима.", "Quality is saved for normal lighting.")
                    : root.visualSettings.quality === "eco"
                    ? root.tr("Меньше деталей, чтобы снизить нагрузку на устройство.", "Fewer details to reduce device load.")
                    : root.visualSettings.quality === "high"
                    ? root.tr("Больше световых нитей, если позволяет производительность.", "More light strands when performance permits.")
                    : root.tr("Детализация подстраивается под нагрузку.", "Detail adapts to the current load.")
            }
        }

        Group {
            Layout.columnSpan: controls.columns
            title: root.tr("Отрисовка фона", "Background renderer")
            accent: !root.nativeField || root.host.graphicsQualityPressure === 0 ? theme.mintInk
                : root.host.graphicsQualityPressure === 1 ? theme.aquaInk : theme.amberInk
            note: !root.lit ? root.tr("Свет выключен", "Light off")
                : root.host.graphicsMoving ? root.tr("В движении", "Moving") : root.tr("Без движения", "Still")
            GridLayout {
                Layout.fillWidth: true
                columns: controls.width < 560 ? 2 : 3
                columnSpacing: 10
                rowSpacing: 8
                Hint {
                    objectName: "settingsRendererSummary"
                    Layout.columnSpan: parent.columns === 2 ? 2 : 1
                    text: !root.lit ? root.tr("Осталась только заливка темы.", "Only the theme background is shown.")
                        : root.safe ? root.tr("Статичные векторные волны Qt", "Static Qt vector waves")
                        : root.host.photonicReferenceActive ? root.tr("Световой слой WebEngine", "WebEngine lighting layer")
                        : root.host.graphicsReferenceStatus === "starting"
                            ? root.tr("Фон Qt, пока запускается WebEngine", "Qt background while WebEngine starts")
                        : root.tr("Встроенный световой слой Qt", "Native Qt lighting layer")
                }
                SettingsAction {
                    id: details
                    objectName: "settingsRendererDetails"
                    host: root.host
                    tokens: theme
                    checkable: true
                    selected: checked
                    text: root.tr("Диагностика", "Diagnostics")
                }
                SettingsAction {
                    objectName: "settingsLightingReset"
                    host: root.host
                    tokens: theme
                    text: root.tr("Сбросить свет", "Reset lighting")
                    Accessible.description: root.tr("Сохраняет выбор анимации и безопасной графики.", "Keeps animation and safe graphics preferences.")
                    onClicked: root.visualSettingsEdited(JubileeReference.resetUnifiedVisual(root.visualSettings))
                }
            }
            // Report the renderer's own status, including fallback reasons.
            // The Qt field budget is not a measurement of WebEngine or a
            // static vector surface. Never display it for those renderers.
            Hint {
                objectName: "settingsRendererStatus"
                visible: details.checked
                text: root.host.graphicsRenderer
                font.family: theme.mono
            }
            Hint {
                objectName: "settingsNativeBudget"
                visible: details.checked && root.nativeField
                text: root.tr("Масштаб Qt: ", "Qt scale: ") + Math.round(root.host.graphicsRenderScale * 100)
                    + "%  ·  ≈ " + Math.round(root.host.graphicsRenderedPixels / 100000) / 10 + " MP"
                font.family: theme.mono
            }
        }
    }
}
