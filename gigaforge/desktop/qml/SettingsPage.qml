pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: root
    objectName: "settingsMenu"
    property var host
    property var visualSettings: ({})
    property bool staged: false
    readonly property bool endpointChanged: baseUrl.text.trim() !== bridge.credentialBaseUrl
        || oauthUrl.text.trim() !== bridge.credentialOauthUrl
    readonly property bool editable: bridge.activeProvider === "giga" && !bridge.offlinePreview && !bridge.credentialBusy
    property alias credentialInput: credential
    signal visualSettingsEdited(var values)
    property int section: 0
    readonly property bool animate: bridge.motionEnabled && !host.safeGraphics
    readonly property bool condensed: height < 600 || bridge.density === "compact"
    readonly property bool stacked: content.width < 660
    readonly property int gap: condensed ? 10 : 14
    readonly property var tabs: [appearanceTab, lightingTab, connectionTab, runTab]

    function tr(ru, en) { return host.tr(ru, en) }
    function choose(index) {
        section = (index + tabs.length) % tabs.length
        tabs[section].forceActiveFocus(Qt.ShortcutFocusReason)
    }

    // The settings route can be entered directly from the provider dialog.
    // Wait for the new grid geometry before positioning a password field.
    function focusCredentials() {
        section = 2
        Qt.callLater(function() {
            if (root.visible && root.section === 2) {
                credential.forceActiveFocus(Qt.ShortcutFocusReason)
                root.reveal(credential)
            }
        })
    }

    function reveal(control) {
        if (!control || !control.visible || !visible) return
        let ancestor = control
        while (ancestor && ancestor !== content) ancestor = ancestor.parent
        if (!ancestor) return
        const view = settingsScroll.contentItem
        const y = control.mapToItem(content, 0, 0).y
        const margin = control === credential ? 64 : 12
        if (y < view.contentY + margin)
            view.contentY = Math.max(0, y - margin)
        else if (y + control.height + margin > view.contentY + view.height)
            view.contentY = Math.min(Math.max(0, view.contentHeight - view.height),
                y + control.height + margin - view.height)
    }

    Connections {
        target: root.visible ? root.host : null
        function onActiveFocusItemChanged() { root.reveal(root.host.activeFocusItem) }
    }

    onSectionChanged: {
        settingsScroll.contentItem.contentY = 0
        if (animate) sectionFade.restart()
    }
    NumberAnimation {
        id: sectionFade
        target: content
        property: "opacity"
        from: 0.72; to: 1
        duration: 135
        easing.type: Easing.OutCubic
    }
    onAnimateChanged: if (!animate && sectionFade.running) sectionFade.complete()

    ThemeTokens {
        id: tokens
        themeName: bridge.appearanceTheme
        light: bridge.isLightTheme
        compact: bridge.density === "compact"
        motion: bridge.motionEnabled
    }

    component Group: SettingsGroup {
        host: root.host
        tokens: root.tokensForSettings
        Layout.fillWidth: true
        Layout.minimumWidth: 0
        Layout.alignment: Qt.AlignTop
    }
    readonly property ThemeTokens tokensForSettings: tokens
    component Action: SettingsAction {
        host: root.host
        tokens: root.tokensForSettings
    }
    component Option: SettingsToggle {
        host: root.host
        tokens: root.tokensForSettings
        Layout.fillWidth: true
    }
    component ThemeTile: SettingsTheme {
        host: root.host
        tokens: root.tokensForSettings
        text: root.host.themeLabel(theme)
        Layout.fillWidth: true
        Layout.minimumWidth: 0
        Layout.preferredWidth: 1
        previewHeight: root.condensed ? 72 : Math.min(115, Math.round(width * 0.48))
    }
    component LabelText: Text {
        Layout.fillWidth: true
        Layout.minimumWidth: 0
        color: tokens.ink
        font.family: tokens.text
        font.pixelSize: Math.round(12 * root.host.textScale)
        font.weight: Font.Medium
        textFormat: Text.PlainText
        wrapMode: Text.Wrap
    }
    component Hint: LabelText {
        color: tokens.ink2
        font.pixelSize: Math.round(11 * root.host.textScale)
        font.weight: Font.Normal
        lineHeight: 1.15
    }
    component Divider: Rectangle {
        Layout.fillWidth: true
        implicitHeight: 1
        color: tokens.line
    }
    component Entry: TextField {
        required property string label
        readOnly: !root.editable
        Layout.fillWidth: true
        Layout.minimumWidth: 0
        Layout.preferredHeight: 40
        Layout.topMargin: -5
        Accessible.name: label
        selectByMouse: true
        color: tokens.ink
        placeholderTextColor: tokens.ink3
        font.family: tokens.mono
        font.pixelSize: Math.round(11 * root.host.textScale)
        leftPadding: 10
        rightPadding: 10
        background: Rectangle {
            radius: tokens.radiusControl
            color: tokens.field2
            border.color: parent.activeFocus ? tokens.primaryInk : tokens.lineStrong
            border.width: parent.activeFocus ? 2 : 1
        }
    }

    component SectionButton: Action {
        required property int position
        objectName: "settingsTab_" + position
        selected: root.section === position
        shield: true
        Accessible.role: Accessible.PageTab
        Layout.fillWidth: true
        Layout.minimumWidth: 0
        Layout.preferredWidth: 1
        Layout.preferredHeight: 42
        onClicked: root.section = position
        Keys.onPressed: function(event) {
            if (event.modifiers !== Qt.NoModifier) return
            if (event.key === Qt.Key_Left) root.choose(position - 1)
            else if (event.key === Qt.Key_Right) root.choose(position + 1)
            else if (event.key === Qt.Key_Home) root.choose(0)
            else if (event.key === Qt.Key_End) root.choose(root.tabs.length - 1)
            else return
            event.accepted = true
        }
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: root.gap

        // Fixed navigation keeps settings reachable independently of each
        // section's scroll depth. Changing sections never recreates inputs.
        RowLayout {
            Layout.fillWidth: true
            spacing: root.gap
            GridLayout {
                columns: root.width < 532 ? 2 : 4
                columnSpacing: 5
                rowSpacing: 5
                Layout.fillWidth: true
                Layout.minimumWidth: 0
                SectionButton {
                    id: appearanceTab
                    position: 0
                    text: root.tr("Стиль", "Style")
                }
                SectionButton {
                    id: lightingTab
                    position: 1
                    text: root.tr("Свет", "Lighting")
                    accent: tokens.lilacInk
                }
                SectionButton {
                    id: connectionTab
                    position: 2
                    text: root.width < 660 ? root.tr("Связь", "Connect") : root.tr("Подключение", "Connection")
                    accent: tokens.cobaltInk
                    Accessible.name: root.tr("Подключение", "Connection")
                }
                SectionButton {
                    id: runTab
                    position: 3
                    text: root.tr("Запуск", "Run")
                    accent: tokens.amberInk
                    Accessible.name: root.tr("Правки и циклы цели", "Edits and Goal cycles")
                }
            }

            Button {
                id: providerButton
                objectName: "settingsProviderButton"
                Layout.preferredWidth: Math.round(Math.min(300, root.width * 0.31))
                Layout.preferredHeight: root.width < 532 ? 60 : 46
                padding: 0
                hoverEnabled: true
                Accessible.name: root.tr("Провайдер и модель", "Provider and model")
                Accessible.description: bridge.providerLabel + " · " + activeProvider.text
                onClicked: root.host.openProviders()
                Keys.onReturnPressed: click()
                Keys.onEnterPressed: click()
                ToolTip.visible: hovered
                ToolTip.text: Accessible.name
                ToolTip.delay: 450
                scale: down && root.animate ? 0.975 : 1
                Behavior on scale {
                    enabled: root.animate
                    NumberAnimation { duration: 95 }
                }
                background: Rectangle {
                    radius: tokens.radiusControl
                    color: Qt.tint(tokens.readingMiddle, providerButton.hovered ? tokens.primaryTint : tokens.rail)
                    border.color: providerButton.visualFocus ? tokens.primaryInk : tokens.lineStrong
                    border.width: providerButton.visualFocus ? 2 : 1
                }
                contentItem: RowLayout {
                    spacing: 8
                    Rectangle {
                        Layout.leftMargin: 12
                        implicitWidth: 8; implicitHeight: 8; radius: 4
                        color: bridge.connected && !bridge.offlinePreview ? tokens.mint : tokens.amber
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        Layout.minimumWidth: 0
                        spacing: 1
                        Text {
                            Layout.fillWidth: true
                            Layout.minimumWidth: 0
                            text: bridge.providerLabel
                            textFormat: Text.PlainText
                            color: tokens.ink
                            font.family: tokens.text
                            font.pixelSize: Math.round(11 * root.host.textScale)
                            font.weight: Font.DemiBold
                            elide: Text.ElideRight
                        }
                        Text {
                            id: activeProvider
                            objectName: "settingsProviderSummary"
                            Layout.fillWidth: true
                            Layout.minimumWidth: 0
                            text: bridge.offlinePreview ? root.tr("Автономно", "Offline") : bridge.modelName
                            textFormat: Text.PlainText
                            color: tokens.ink2
                            font.family: tokens.mono
                            font.pixelSize: Math.round(9.5 * root.host.textScale)
                            elide: Text.ElideMiddle
                        }
                    }
                    Text {
                        Layout.rightMargin: 13
                        text: "›"
                        color: tokens.primaryInk
                        font.pixelSize: 24
                    }
                }
            }
        }

        ScrollView {
            id: settingsScroll
            objectName: "settingsScrollView"
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            contentWidth: availableWidth
            // A wrapped layout can settle after the initial focus event,
            // especially when the credentials card moves below the provider.
            onContentHeightChanged: if (visible && root.host)
                Qt.callLater(root.reveal, root.host.activeFocusItem)
            onHeightChanged: if (visible && root.host)
                Qt.callLater(root.reveal, root.host.activeFocusItem)
            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

            ColumnLayout {
                id: content
                width: Math.max(0, settingsScroll.availableWidth - 12)
                spacing: root.gap

                Group {
                    visible: root.section === 0
                    title: root.tr("Цвет панелей и света", "Panel and light colours")
                    note: root.host.themeLabel(bridge.appearanceTheme)
                    GridLayout {
                        Layout.fillWidth: true
                        columns: width < 515 ? 2 : 4
                        columnSpacing: 10
                        rowSpacing: 10
                        ThemeTile { theme: "jubilee" }
                        ThemeTile { theme: "graphite" }
                        ThemeTile { theme: "verdant" }
                        ThemeTile { theme: "pearl" }
                    }
                }

                GridLayout {
                    visible: root.section === 0
                    Layout.fillWidth: true
                    columns: root.stacked ? 1 : 2
                    columnSpacing: root.gap
                    rowSpacing: root.gap
                    Group {
                        title: root.tr("Интерфейс", "Interface")
                        accent: root.tokensForSettings.lilacInk
                        Layout.preferredWidth: 1
                        Layout.fillHeight: true
                        LabelText { text: root.tr("Плотность", "Spacing") }
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 7
                            Action {
                                objectName: "settingsDensity_airy"
                                text: root.tr("Свободно", "Airy")
                                selected: bridge.density === "airy"
                                Layout.fillWidth: true; Layout.preferredWidth: 1
                                onClicked: bridge.setDensity("airy")
                            }
                            Action {
                                objectName: "settingsDensity_compact"
                                text: root.tr("Компактно", "Compact")
                                selected: bridge.density === "compact"
                                Layout.fillWidth: true; Layout.preferredWidth: 1
                                onClicked: bridge.setDensity("compact")
                            }
                        }
                        Divider {}
                        Option {
                            objectName: "settingsMotionSwitch"
                            text: root.tr("Анимация интерфейса", "Interface motion")
                            checked: bridge.motionEnabled
                            onToggled: bridge.setMotionEnabled(checked)
                        }
                        Hint {
                            text: root.host.safeGraphics
                                ? root.tr("Безопасная графика приостанавливает анимацию. Цвета и яркость можно менять.",
                                          "Safe graphics pauses motion. You can still change colours and brightness.")
                                : root.tr("Управляет движением кнопок и фона. Чтобы остановить только фон, откройте «Свет».",
                                          "Controls motion in buttons and the background. To pause only the background, use Lighting.")
                        }
                    }

                    Group {
                        title: root.tr("Рабочая область", "Workspace")
                        accent: root.tokensForSettings.cobaltInk
                        Layout.preferredWidth: 1
                        Layout.fillHeight: true
                        Option {
                            objectName: "adaptiveWorkspaceSwitch"
                            text: root.tr("Адаптивные панели", "Adaptive panels")
                            checked: bridge.adaptiveWorkspaceEnabled
                            onToggled: {
                                bridge.setAdaptiveWorkspaceEnabled(checked)
                                if (checked && bridge.mode !== "chat" && root.host.adaptiveWorkspaceIntent !== "general")
                                    root.host.applyAdaptiveWorkspace(root.host.adaptiveWorkspaceIntent)
                                else if (!checked)
                                    root.host.restoreAdaptiveWorkspace()
                            }
                        }
                        Hint {
                            text: root.tr("Чат предлагает раскладку. «Агент» и «Цель» сами показывают нужные панели.",
                                          "Chat suggests a layout. Agent and Goal show the relevant panels automatically.")
                        }
                        Divider {}
                        GridLayout {
                            Layout.fillWidth: true
                            columns: width < 350 ? 1 : 2
                            columnSpacing: 10
                            rowSpacing: 8
                            Hint {
                                text: root.tr("Перетащите угол панели, чтобы переместить её.",
                                              "Drag the corner of an overview panel to move it.")
                            }
                            Action {
                                objectName: "resetPanelOrder"
                                text: root.tr("Сбросить порядок", "Reset order")
                                onClicked: bridge.resetDashboardPanelOrder()
                            }
                        }
                    }
                }

                JubileeStudio {
                    visible: root.section === 1
                    host: root.host
                    visualSettings: root.visualSettings
                    onVisualSettingsEdited: function(values) { root.visualSettingsEdited(values) }
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0
                    Layout.preferredHeight: implicitHeight
                }

                GridLayout {
                    visible: root.section === 2
                    Layout.fillWidth: true
                    columns: content.width < 775 ? 1 : 2
                    columnSpacing: root.gap
                    rowSpacing: root.gap

                    Group {
                        title: root.tr("Провайдер и модель", "Provider and model")
                        accent: root.tokensForSettings.cobaltInk
                        Layout.preferredWidth: 4
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 6
                            LabelText {
                                text: bridge.providerLabel + "  /  " + bridge.modelName
                                font.family: tokens.mono
                            }
                            Hint {
                                text: bridge.offlinePreview ? root.tr("Автономно. Запросов к модели нет.", "Offline. No model requests.")
                                      : bridge.connected ? root.tr("Провайдер настроен.", "Provider configured.")
                                      : root.tr("Подключение не настроено.", "Provider not configured.")
                                color: bridge.connected ? tokens.mintInk : tokens.amberInk
                            }
                        }
                        Action {
                            text: root.tr("Выбрать провайдера", "Choose provider")
                            onClicked: root.host.openProviders()
                        }
                        Divider {}
                        Hint {
                            text: bridge.activeProvider === "giga"
                                ? root.tr("Ключ GigaChat: ", "GigaChat key: ") + (bridge.credentialConfigured
                                    ? root.tr("задан", "set") : root.tr("не задан", "not set"))
                                    + "   ·   TLS: " + (bridge.verifyTls ? root.tr("вкл.", "on") : root.tr("выкл.", "off"))
                                : (bridge.activeProvider === "anthropic" ? "Messages" : "Chat Completions")
                                    + "\n" + bridge.providerBaseUrl
                            font.family: tokens.mono
                        }
                        Hint {
                            text: root.tr("Выбор провайдера действует до конца сеанса. Для внешних API ключ берётся из переменной окружения.",
                                          "Provider choice lasts for this session. External API keys come from environment variables.")
                        }
                        Hint {
                            text: root.tr("Форма GigaChat сохраняет ключ и адреса в .env.",
                                          "The GigaChat form saves its key and URLs to .env.")
                        }
                    }

                    Group {
                        title: root.tr("Доступ к GigaChat", "GigaChat access")
                        Layout.preferredWidth: 5
                        Hint {
                            text: bridge.activeProvider !== "giga"
                                ? root.tr("Чтобы изменить OAuth, сначала выберите GigaChat.", "Select GigaChat before editing OAuth settings.")
                                : bridge.offlinePreview
                                ? root.tr("В автономном режиме ввод и проверка ключа отключены.", "Key entry and verification are disabled in offline preview.")
                                : bridge.credentialConfigured
                                ? root.tr("Чтобы заменить сохранённый ключ, введите новый.", "Enter a new key to replace the saved one.")
                                : root.tr("Ключ GigaChat не задан.", "No GigaChat key configured.")
                        }
                        LabelText { text: root.tr("Новый ключ GigaChat", "New GigaChat key") }
                        Entry {
                            id: credential
                            label: root.tr("Ключ GigaChat", "GigaChat key")
                            objectName: "settingsCredentialField"
                            placeholderText: "base64(client_id:client_secret)"
                            echoMode: TextInput.Password
                        }
                        LabelText { text: "GigaChat API URL" }
                        Entry { id: baseUrl; label: "GigaChat API URL"; text: bridge.credentialBaseUrl }
                        LabelText { text: "OAuth URL" }
                        Entry { id: oauthUrl; label: "OAuth URL"; text: bridge.credentialOauthUrl }
                        LabelText { text: "Scope" }
                        Entry { id: scope; label: "Scope"; text: bridge.credentialScope }

                        Option {
                            id: tlsCheck
                            objectName: "settingsTlsCheck"
                            enabled: root.editable
                            text: root.tr("Проверять TLS-сертификат", "Verify TLS certificate")
                            checked: bridge.verifyTls
                        }
                        Hint {
                            text: tlsCheck.checked
                                ? root.tr("При ошибке сертификата укажите доверенный набор сертификатов провайдера в GIGAFORGE_CA_CERT.",
                                          "For certificate errors, set GIGAFORGE_CA_CERT to a trusted provider CA bundle.")
                                : root.tr("Только для разработки. Перед отправкой ключа включите проверку TLS.",
                                          "Development only. Enable TLS verification before sending a real key.")
                            color: tlsCheck.checked ? tokens.ink2 : tokens.amberInk
                        }
                        Hint {
                            visible: root.endpointChanged && root.editable
                            text: root.staged
                                ? root.tr("Сохраните черновик отдельно и очистите поле чата и вложения перед сменой сервера.",
                                          "Save your draft elsewhere and clear the composer and attachments before changing servers.")
                                : root.host.hasParkedDrafts ? root.host.draftLifetime
                                : root.tr("Смена сервера начнёт новый чат. История останется на этом компьютере.",
                                          "Switching servers starts a new chat. History stays on this computer.")
                            color: root.staged ? tokens.amberInk : tokens.primaryInk
                        }
                        Action {
                            objectName: "settingsSaveCredentialsButton"
                            text: bridge.credentialBusy ? root.tr("Проверяю подключение…", "Checking connection…")
                                : bridge.credentialConfigured ? root.tr("Сохранить и проверить", "Save and verify")
                                : root.tr("Подключить GigaChat", "Connect GigaChat")
                            enabled: root.editable && !bridge.running && !bridge.modelCatalogBusy
                                && !(root.staged && root.endpointChanged)
                            onClicked: bridge.saveCredentials(credential.text, baseUrl.text, oauthUrl.text, scope.text, tlsCheck.checked)
                            prominent: true
                            Layout.fillWidth: true
                        }
                    }
                }

                GridLayout {
                    visible: root.section === 3
                    Layout.fillWidth: true
                    columns: root.stacked ? 1 : 2
                    columnSpacing: root.gap
                    rowSpacing: root.gap
                    Group {
                        title: root.tr("Правки файлов", "File changes")
                        note: root.tr("Файлов: ", "Files: ") + bridge.files.length
                        accent: root.tokensForSettings.amberInk
                        Layout.preferredWidth: 1
                        Layout.fillHeight: true
                        Hint {
                            text: root.tr("«Спрашивать» показывает весь diff перед записью. «Всегда разрешать» записывает изменения без подтверждения.",
                                          "Ask each time shows the full diff before writing. Always allow writes without confirmation.")
                        }
                        Action {
                            objectName: "settingsApprovalButton_ask"
                            text: root.tr("Спрашивать", "Ask each time")
                            Layout.fillWidth: true
                            enabled: !bridge.running
                            selected: bridge.approvalMode === "ask"
                            onClicked: bridge.setApprovalMode("ask")
                        }
                        Action {
                            objectName: "settingsApprovalButton_always_allow"
                            text: root.tr("Всегда разрешать", "Always allow")
                            Layout.fillWidth: true
                            enabled: !bridge.running
                            selected: bridge.approvalMode === "always_allow"
                            accent: root.tokensForSettings.amberInk
                            onClicked: bridge.setApprovalMode("always_allow")
                        }
                        Hint {
                            visible: bridge.approvalMode === "always_allow"
                            text: root.tr("Запись без подтверждения включена. Откат доступен в Diff.",
                                          "Automatic writing is on. Revert changes in Diff.")
                            color: tokens.amberInk
                        }
                    }
                    Group {
                        title: root.tr("Циклы цели", "Goal cycles")
                        accent: root.tokensForSettings.mintInk
                        Layout.preferredWidth: 1
                        Layout.fillHeight: true
                        LabelText {
                            text: root.host.goalRuntimeStatusLabel(bridge.goalRuntimeStatus)
                            color: bridge.goalRuntimeReady ? tokens.mintInk
                                : bridge.goalRuntimeRunning ? tokens.ink : tokens.redInk
                        }
                        Hint {
                            text: root.tr("Автор → проверка → правка. Незавершённую цель можно продолжить из истории.",
                                          "Author → check → fix. Resume an unfinished goal from History.")
                        }
                        Action {
                            visible: !bridge.goalRuntimeReady && !bridge.goalRuntimeRunning
                            text: root.tr("Повторить проверку", "Re-run check")
                            onClicked: bridge.startGoalRuntimeSetup()
                        }
                        Divider {}
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 6
                            LabelText { text: root.tr("За один запуск", "Per run") }
                            Action {
                                objectName: "goalCyclesDecrementButton"
                                text: "−"
                                Accessible.name: root.tr("Уменьшить число циклов", "Decrease cycle count")
                                Layout.preferredWidth: 38
                                enabled: !bridge.running && bridge.goalMaxCycles > 1
                                onClicked: bridge.setGoalMaxCycles(Math.max(1, bridge.goalMaxCycles - 1))
                            }
                            SpinBox {
                                id: goalCyclesSpinBox
                                objectName: "settingsGoalCycles"
                                Accessible.name: root.tr("Циклов за один запуск", "Cycles per run")
                                from: 1; to: 20; stepSize: 1
                                value: bridge.goalMaxCycles
                                editable: true
                                enabled: !bridge.running
                                Layout.preferredWidth: 52
                                Layout.preferredHeight: 38
                                up.indicator: Item { implicitWidth: 0; implicitHeight: 0; visible: false }
                                down.indicator: Item { implicitWidth: 0; implicitHeight: 0; visible: false }
                                onValueModified: bridge.setGoalMaxCycles(value)
                                padding: 0
                                background: Rectangle {
                                    radius: tokens.radiusControl
                                    color: tokens.field2
                                    border.color: parent.activeFocus ? tokens.primaryInk : tokens.lineStrong
                                }
                                contentItem: TextInput {
                                    text: goalCyclesSpinBox.displayText
                                    color: tokens.ink
                                    font.family: tokens.mono
                                    font.pixelSize: Math.round(12 * root.host.textScale)
                                    verticalAlignment: TextInput.AlignVCenter
                                    horizontalAlignment: TextInput.AlignHCenter
                                    validator: goalCyclesSpinBox.validator
                                    inputMethodHints: Qt.ImhDigitsOnly
                                    readOnly: !goalCyclesSpinBox.editable
                                    selectByMouse: true
                                }
                            }
                            Action {
                                objectName: "goalCyclesIncrementButton"
                                text: "+"
                                Accessible.name: root.tr("Увеличить число циклов", "Increase cycle count")
                                Layout.preferredWidth: 38
                                enabled: !bridge.running && bridge.goalMaxCycles < 20
                                onClicked: bridge.setGoalMaxCycles(Math.min(20, bridge.goalMaxCycles + 1))
                            }
                        }
                    }
                }
                Group {
                    visible: root.section === 3
                    title: root.tr("Горячие клавиши", "Shortcuts")
                    accent: root.tokensForSettings.lilacInk
                    GridLayout {
                        Layout.fillWidth: true
                        columns: width > 680 ? 2 : 1
                        columnSpacing: 26
                        rowSpacing: 10
                        Repeater {
                            model: [
                                [root.tr("Раздел", "Page"), "Ctrl+1…8"],
                                [root.tr("Задача", "Task"), "Ctrl+L"],
                                [root.tr("Поиск файла", "Find file"), "Ctrl+Shift+F"],
                                [root.tr("Отправить", "Send"), "Ctrl+Enter"]
                            ]
                            delegate: RowLayout {
                                required property var modelData
                                Layout.fillWidth: true
                                Layout.preferredWidth: 1
                                Hint { text: modelData[0] }
                                LabelText {
                                    Layout.fillWidth: false
                                    text: modelData[1]
                                    font.family: tokens.mono
                                    color: tokens.lilacInk
                                }
                            }
                        }
                    }
                }
                Item { implicitHeight: 2; Layout.fillWidth: true }
            }
        }
    }
}
