import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: root
    property var host
    property alias credentialInput: credential

    ThemeTokens {
        id: themeTokens
        themeName: bridge.appearanceTheme
        light: bridge.isLightTheme
        compact: bridge.density === "compact"
        motion: bridge.motionEnabled
    }

    GlassCard {
        anchors.fill: parent
        inset: 0

        RowLayout {
            anchors.fill: parent
            spacing: 0 * root.host.densityScale

            ScrollView {
                id: settingsScroll
                objectName: "settingsScrollView"
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                contentWidth: availableWidth
                ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

                ColumnLayout {
                    x: Math.max(20, (settingsScroll.availableWidth - width) / 2)
                    width: Math.min(settingsScroll.availableWidth - 40, 640)
                    spacing: 10 * root.host.densityScale

                    Item { Layout.fillWidth: true; height: 16 }

                    Text {
                        text:root.host.tr("00 · Оформление", "00 · Appearance")
                        color: themeTokens.mist
                        font.family: themeTokens.display
                        font.pixelSize: Math.round(9.5 * root.host.textScale)
                        font.bold: true
                        font.letterSpacing: 1.6
                        font.capitalization: Font.AllUppercase
                    }
                    Rectangle { Layout.fillWidth: true; height: 1; color: themeTokens.rule }
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 6 * root.host.densityScale
                        Repeater {
                            model: [
                                { key: "pearl", ru: "Жемчуг", en: "Pearl", swatchA: "#D5F5E8", swatchB: "#83CEC0" },
                                { key: "graphite", ru: "Графит", en: "Graphite", swatchA: "#28333A", swatchB: "#2DD4BF" },
                                { key: "verdant", ru: "Живая зелень", en: "Verdant", swatchA: "#0B2B22", swatchB: "#34D399" }
                            ]
                            delegate: Button {
                                objectName: "settingsThemeButton_" + modelData.key
                                required property var modelData
                                Layout.fillWidth: true
                                Layout.preferredHeight: 38
                                onClicked: bridge.setAppearanceTheme(modelData.key)
                                background: Rectangle {
                                    radius: themeTokens.radius
                                    color: bridge.appearanceTheme === modelData.key ? themeTokens.primaryTint : themeTokens.surface
                                    border.color: bridge.appearanceTheme === modelData.key ? themeTokens.lineStrong : themeTokens.line
                                }
                                contentItem: RowLayout {
                                    spacing: 7 * root.host.densityScale
                                    Rectangle {
                                        Layout.preferredWidth: 17
                                        Layout.preferredHeight: 17
                                        radius: 9
                                        border.color: themeTokens.lineStrong
                                        border.width: 1
                                        gradient: Gradient {
                                            GradientStop { position: 0; color: modelData.swatchA }
                                            GradientStop { position: 1; color: modelData.swatchB }
                                        }
                                    }
                                    Text {
                                        Layout.fillWidth: true
                                        text: root.host.lang === "en" ? modelData.en : modelData.ru
                                        color: bridge.appearanceTheme === modelData.key ? themeTokens.primaryDeep : themeTokens.ink2
                                        font.family: themeTokens.text
                                        font.pixelSize: Math.round(10 * root.host.textScale)
                                        font.bold: bridge.appearanceTheme === modelData.key
                                        horizontalAlignment: Text.AlignHCenter
                                        verticalAlignment: Text.AlignVCenter
                                    }
                                    Text {
                                        text: bridge.appearanceTheme === modelData.key ? "✓" : ""
                                        color: themeTokens.primaryDeep
                                        font.pixelSize: Math.round(10 * root.host.textScale)
                                        font.bold: true
                                    }
                                }
                            }
                        }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 12 * root.host.densityScale
                        Text { text:root.host.tr("Плотность", "Density"); color: themeTokens.ink; font.family: themeTokens.text; font.pixelSize: Math.round(10.5 * root.host.textScale); Layout.fillWidth: true }
                        Repeater {
                            model: [
                                { key: "airy", ru: "Воздушная", en: "Airy" },
                                { key: "compact", ru: "Компактная", en: "Compact" }
                            ]
                            delegate: Button {
                                required property var modelData
                                onClicked: bridge.setDensity(modelData.key)
                                background: Rectangle { radius: themeTokens.radiusPill; color: bridge.density === modelData.key ? themeTokens.primaryTint : "transparent"; border.color: bridge.density === modelData.key ? themeTokens.lineStrong : themeTokens.line }
                                contentItem: Text { text: root.host.lang === "en" ? modelData.en : modelData.ru; color: bridge.density === modelData.key ? themeTokens.primaryDeep : themeTokens.ink3; font.family: themeTokens.text; font.pixelSize: Math.round(9.5 * root.host.textScale); horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; leftPadding: 9; rightPadding: 9 }
                            }
                        }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        Text { text:root.host.tr("Плавные переходы", "Motion effects"); color: themeTokens.ink; font.family: themeTokens.text; font.pixelSize: Math.round(10.5 * root.host.textScale); Layout.fillWidth: true }
                        ThemedSwitch {
                            checked: bridge.motionEnabled
                            text: ""
                            Accessible.name: root.host.tr("Плавные переходы", "Motion effects")
                            accent: themeTokens.primary
                            trackColor: themeTokens.surface3
                            trackBorder: themeTokens.line
                            labelColor: themeTokens.ink3
                            activeLabelColor: themeTokens.ink
                            onToggled: bridge.setMotionEnabled(checked)
                        }
                    }
                    Rectangle {
                        Layout.fillWidth: true
                        Layout.preferredHeight: graphicsStatus.implicitHeight + 20 * root.host.densityScale
                        radius: themeTokens.radius
                        color: themeTokens.surface
                        border.color: themeTokens.line
                        RowLayout {
                            id: graphicsStatus
                            anchors.fill: parent
                            anchors.margins: 10 * root.host.densityScale
                            spacing: 10 * root.host.densityScale
                            SmartIcon {
                                Layout.preferredWidth: 22
                                Layout.preferredHeight: 22
                                kind: "agent"
                                accent: themeTokens.aquaInk
                            }
                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: 2
                                Text {
                                    text: root.host.tr("Графическая среда", "Graphics renderer")
                                    color: themeTokens.ink
                                    font.family: themeTokens.text
                                    font.pixelSize: Math.round(10 * root.host.textScale)
                                }
                                Text {
                                    text: root.host.graphicsRenderer + " · "
                                        + Math.round(root.host.graphicsRenderedPixels / 1000000 * 10) / 10
                                        + " MP"
                                    color: themeTokens.ink2
                                    font.family: themeTokens.mono
                                    font.pixelSize: Math.round(9 * root.host.textScale)
                                    elide: Text.ElideRight
                                    Layout.fillWidth: true
                                }
                            }
                            Text {
                                text: "LOD " + Math.round(root.host.graphicsRenderScale * 100) + "%"
                                color: root.host.graphicsQualityPressure === 0
                                    ? themeTokens.mint
                                    : root.host.graphicsQualityPressure === 1
                                        ? themeTokens.aquaInk : themeTokens.amberInk
                                font.family: themeTokens.mono
                                font.pixelSize: Math.round(9.5 * root.host.textScale)
                                Accessible.name: root.host.tr("Масштаб рендеринга ", "Render scale ")
                                    + Math.round(root.host.graphicsRenderScale * 100) + "%"
                            }
                        }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 12 * root.host.densityScale
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 2 * root.host.densityScale
                            Text {
                                text: root.host.tr("Адаптивная рабочая среда", "Adaptive workspace")
                                color: themeTokens.ink
                                font.family: themeTokens.text
                                font.pixelSize: Math.round(10.5 * root.host.textScale)
                                Layout.fillWidth: true
                            }
                            Text {
                                text: root.host.tr(
                                    "Меняет только видимость панелей; разрешения и режим агента не трогает.",
                                    "Changes panel visibility only; agent mode and permissions are untouched."
                                )
                                color: themeTokens.ink3
                                font.family: themeTokens.text
                                font.pixelSize: Math.round(9.5 * root.host.textScale)
                                wrapMode: Text.WordWrap
                                Layout.fillWidth: true
                            }
                        }
                        ThemedSwitch {
                            objectName: "adaptiveWorkspaceSwitch"
                            checked: bridge.adaptiveWorkspaceEnabled
                            text: ""
                            Accessible.name: root.host.tr("Адаптивная рабочая среда", "Adaptive workspace")
                            accent: themeTokens.primary
                            trackColor: themeTokens.surface3
                            trackBorder: themeTokens.line
                            labelColor: themeTokens.ink3
                            activeLabelColor: themeTokens.ink
                            onToggled: {
                                bridge.setAdaptiveWorkspaceEnabled(checked)
                                if (checked && root.host.adaptiveWorkspaceIntent !== "general")
                                    root.host.applyAdaptiveWorkspace(root.host.adaptiveWorkspaceIntent)
                                else if (!checked)
                                    root.host.restoreAdaptiveWorkspace()
                            }
                        }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 12 * root.host.densityScale
                        Text {
                            text: root.host.tr("Переставляйте панели обзора за маркер в их углу.", "Drag dashboard panels by the handle in each corner.")
                            color: themeTokens.ink3
                            font.family: themeTokens.text
                            font.pixelSize: Math.round(10 * root.host.textScale)
                            wrapMode: Text.WordWrap
                            Layout.fillWidth: true
                        }
                        Button {
                            text: root.host.tr("Сбросить порядок", "Reset order")
                            onClicked: bridge.resetDashboardPanelOrder()
                            background: Rectangle { radius: themeTokens.radiusPill; color: themeTokens.surface; border.color: themeTokens.line }
                            contentItem: Text { text: parent.text; color: themeTokens.ink2; font.family: themeTokens.text; font.pixelSize: Math.round(9.5 * root.host.textScale); horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; leftPadding: 10; rightPadding: 10 }
                        }
                    }

                    Text {
                        text:root.host.tr("01 · Подключение", "01 · Connection")
                        color: themeTokens.mist
                        font.family: themeTokens.display
                        font.pixelSize: Math.round(9.5 * root.host.textScale)
                        font.bold: true
                        font.letterSpacing: 1.6
                        font.capitalization: Font.AllUppercase
                    }
                    Rectangle { Layout.fillWidth: true; height: 1; color: themeTokens.rule }

                    Text {
                        text: bridge.credentialConfigured
                              ? root.host.tr("Ключ сохранён в .env проекта. Введите новый, чтобы заменить.",
                                          "A key is saved in the project .env. Enter a new one to replace it.")
                              : root.host.tr("Ключ ещё не сохранён: окно работает только на чтение.",
                                          "No key is saved yet; the window is read-only.")
                        color: themeTokens.graphite
                        font.pixelSize: Math.round(11.5 * root.host.textScale)
                        wrapMode: Text.WordWrap
                        Layout.fillWidth: true
                    }

                    Text {
                        text: root.host.tr("Новый ключ · base64(client_id:client_secret)",
                                        "New key · base64(client_id:client_secret)")
                        color: themeTokens.mist
                        font.family: themeTokens.display
                        font.pixelSize: Math.round(9 * root.host.textScale)
                        font.bold: true
                        font.letterSpacing: 1.3
                        font.capitalization: Font.AllUppercase
                    }
                    TextField {
                        id: credential
                        objectName: "settingsCredentialField"
                        Layout.fillWidth: true
                        Layout.preferredHeight: 34
                        placeholderText: bridge.credentialConfigured
                            ? root.host.tr("Введите новый ключ для замены сохранённого", "Enter a new key to replace the saved one")
                            : root.host.tr("Введите credential", "Enter credential")
                        echoMode: TextInput.Password
                        Layout.topMargin: 2 * root.host.densityScale
                        selectByMouse: true
                        color: themeTokens.ink
                        font.family: themeTokens.mono
                        font.pixelSize: Math.round(11.5 * root.host.textScale)
                        leftPadding: 9
                        rightPadding: 9
                        topPadding: 6
                        bottomPadding: 6
                        background: Rectangle {
                            radius: themeTokens.radiusControl
                            color: themeTokens.surface
                            border.color: parent.activeFocus ? themeTokens.primary : themeTokens.controlLine
                            border.width: 1
                        }
                    }
                    Text {
                        text: "GigaChat API URL"
                        color: themeTokens.mist
                        font.family: themeTokens.display
                        font.pixelSize: Math.round(9 * root.host.textScale)
                        font.bold: true
                        font.letterSpacing: 1.3
                        font.capitalization: Font.AllUppercase
                    }
                    TextField {
                        id: baseUrl
                        Layout.fillWidth: true
                        Layout.preferredHeight: 34
                        placeholderText: ""
                        text: bridge.credentialBaseUrl

                        selectByMouse: true
                        color: themeTokens.ink
                        font.family: themeTokens.mono
                        font.pixelSize: Math.round(11.5 * root.host.textScale)
                        leftPadding: 9
                        rightPadding: 9
                        topPadding: 6
                        bottomPadding: 6
                        background: Rectangle {
                            radius: themeTokens.radiusControl
                            color: themeTokens.surface
                            border.color: parent.activeFocus ? themeTokens.primary : themeTokens.controlLine
                            border.width: 1
                        }
                    }
                    Text {
                        text: "OAuth URL"
                        color: themeTokens.mist
                        font.family: themeTokens.display
                        font.pixelSize: Math.round(9 * root.host.textScale)
                        font.bold: true
                        font.letterSpacing: 1.3
                        font.capitalization: Font.AllUppercase
                    }
                    TextField {
                        id: oauthUrl
                        Layout.fillWidth: true
                        Layout.preferredHeight: 34
                        placeholderText: ""
                        text: bridge.credentialOauthUrl

                        selectByMouse: true
                        color: themeTokens.ink
                        font.family: themeTokens.mono
                        font.pixelSize: Math.round(11.5 * root.host.textScale)
                        leftPadding: 9
                        rightPadding: 9
                        topPadding: 6
                        bottomPadding: 6
                        background: Rectangle {
                            radius: themeTokens.radiusControl
                            color: themeTokens.surface
                            border.color: parent.activeFocus ? themeTokens.primary : themeTokens.controlLine
                            border.width: 1
                        }
                    }
                    Text {
                        text: "Scope"
                        color: themeTokens.mist
                        font.family: themeTokens.display
                        font.pixelSize: Math.round(9 * root.host.textScale)
                        font.bold: true
                        font.letterSpacing: 1.3
                        font.capitalization: Font.AllUppercase
                    }
                    TextField {
                        id: scope
                        Layout.fillWidth: true
                        Layout.preferredHeight: 34
                        placeholderText: ""
                        text: bridge.credentialScope

                        selectByMouse: true
                        color: themeTokens.ink
                        font.family: themeTokens.mono
                        font.pixelSize: Math.round(11.5 * root.host.textScale)
                        leftPadding: 9
                        rightPadding: 9
                        topPadding: 6
                        bottomPadding: 6
                        background: Rectangle {
                            radius: themeTokens.radiusControl
                            color: themeTokens.surface
                            border.color: parent.activeFocus ? themeTokens.primary : themeTokens.controlLine
                            border.width: 1
                        }
                    }

                    Item { Layout.fillWidth: true; height: 2 }

                    CheckBox {
                        id: tlsCheck
                        objectName: "settingsTlsCheck"
                        text:root.host.tr("Проверять TLS-сертификат", "Verify TLS certificate")
                        checked: bridge.verifyTls
                        Layout.fillWidth: true
                        contentItem: Text {
                            text: tlsCheck.text
                            color: themeTokens.ink
                            font.pixelSize: Math.round(11 * root.host.textScale)
                            leftPadding: 22
                            verticalAlignment: Text.AlignVCenter
                        }
                        indicator: Rectangle {
                            x: 0
                            y: parent.height / 2 - 8
                            width: 16
                            height: 16
                            radius: 3
                            color: tlsCheck.checked ? themeTokens.primary : themeTokens.surface
                            border.color: tlsCheck.checked ? themeTokens.primary : themeTokens.controlLine
                            border.width: 1
                            Text {
                                anchors.centerIn: parent
                                visible: tlsCheck.checked
                                text: "✓"
                                color: themeTokens.plate
                                font.pixelSize: Math.round(9 * root.host.textScale)
                            }
                        }
                    }
                    Text {
                        text: tlsCheck.checked
                              ? root.host.tr("Проверка включена. Отключите, если цепочка API нестабильна.",
                                          "Verification is enabled. Disable it only if the API certificate chain is unstable.")
                              : root.host.tr("Проверка отключена для текущей нестабильной цепочки API.",
                                          "Verification is disabled for the currently unstable API certificate chain.")
                        color: themeTokens.mist
                        font.pixelSize: Math.round(10.5 * root.host.textScale)
                        wrapMode: Text.WordWrap
                        Layout.fillWidth: true
                    }

                    RowLayout {
                        Layout.fillWidth: true
                        Layout.topMargin: 4 * root.host.densityScale
                        spacing: 8 * root.host.densityScale
                        Button {
                            objectName: "settingsSaveCredentialsButton"
                            text: bridge.credentialConfigured
                                ? root.host.tr("Сохранить и проверить", "Save and verify")
                                : root.host.tr("Подключить GigaChat", "Connect GigaChat")
                            enabled: !bridge.running && !bridge.credentialBusy
                            onClicked: bridge.saveCredentials(credential.text, baseUrl.text, oauthUrl.text, scope.text, tlsCheck.checked)
                            Layout.preferredHeight: 30
                            background: Rectangle {
                                radius: themeTokens.radius
                                color: parent.enabled ? (parent.pressed ? themeTokens.emberDeep : themeTokens.ember) : themeTokens.rule
                            }
                            contentItem: Text {
                                text: parent.text
                                color: themeTokens.actionInk
                                font.pixelSize: Math.round(10.5 * root.host.textScale)
                                font.bold: true
                                horizontalAlignment: Text.AlignHCenter
                                verticalAlignment: Text.AlignVCenter
                                leftPadding: 14
                                rightPadding: 14
                            }
                        }
                        Text {
                            visible: bridge.credentialBusy
                            text:root.host.tr("Проверяю подключение…", "Checking connection…")
                            color: themeTokens.mist
                            font.pixelSize: Math.round(10 * root.host.textScale)
                            elide: Text.ElideRight
                            Layout.fillWidth: true
                        }
                    }

                    Item { Layout.fillWidth: true; height: 8 }

                    Text {
                        text:root.host.tr("02 · Правки файлов", "02 · File changes")
                        color: themeTokens.mist
                        font.family: themeTokens.display
                        font.pixelSize: Math.round(9.5 * root.host.textScale)
                        font.bold: true
                        font.letterSpacing: 1.6
                        font.capitalization: Font.AllUppercase
                    }
                    Rectangle { Layout.fillWidth: true; height: 1; color: themeTokens.rule }

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 6 * root.host.densityScale
                        Repeater {
                            model: [
                                { key: "ask", label: root.host.tr("Спрашивать", "Ask each time") },
                                { key: "always_allow", label: root.host.tr("Разрешить всегда", "Always allow") }
                            ]
                            delegate: Button {
                                required property var modelData
                                required property int index
                                objectName: "settingsApprovalButton_" + modelData.key
                                Layout.fillWidth: true
                                Layout.preferredHeight: 30
                                text: modelData.label
                                enabled: !bridge.running
                                onClicked: bridge.setApprovalMode(modelData.key)
                                background: Rectangle {
                                    radius: themeTokens.radiusControl
                                    color: bridge.approvalMode === modelData.key ? themeTokens.primaryTint : themeTokens.surface
                                    border.color: bridge.approvalMode === modelData.key ? themeTokens.lineStrong : themeTokens.controlLine
                                    border.width: 1
                                }
                                contentItem: Text {
                                    text: parent.text
                                    color: bridge.approvalMode === modelData.key ? themeTokens.primaryDeep : themeTokens.ink2
                                    font.pixelSize: Math.round(10.5 * root.host.textScale)
                                    font.bold: bridge.approvalMode === modelData.key
                                    horizontalAlignment: Text.AlignHCenter
                                    verticalAlignment: Text.AlignVCenter
                                }
                            }
                        }
                    }
                    Text {
                        text: root.host.tr(
                            "«Спрашивать» — один запрос на полный дифф перед записью. «Разрешить всегда» — запись без подтверждения; откат доступен в Diff.",
                            "Ask each time requests approval for the full diff before writing. Always allow writes without confirmation; changes can still be reverted in Diff."
                        )
                        color: themeTokens.mist
                        font.pixelSize: Math.round(10.5 * root.host.textScale)
                        wrapMode: Text.WordWrap
                        Layout.fillWidth: true
                    }

                    Item { Layout.fillWidth: true; height: 8 }

                    Text {
                        text:root.host.tr("03 · Цель", "03 · Goal")
                        color: themeTokens.mist
                        font.family: themeTokens.display
                        font.pixelSize: Math.round(9.5 * root.host.textScale)
                        font.bold: true
                        font.letterSpacing: 1.6
                        font.capitalization: Font.AllUppercase
                    }
                    Rectangle { Layout.fillWidth: true; height: 1; color: themeTokens.rule }

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 10 * root.host.densityScale
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 2 * root.host.densityScale
                            Text {
                                text: root.host.goalRuntimeStatusLabel(bridge.goalRuntimeStatus)
                                color: bridge.goalRuntimeReady ? themeTokens.verified : bridge.goalRuntimeRunning ? themeTokens.graphite : themeTokens.fail
                                font.pixelSize: Math.round(11 * root.host.textScale)
                                wrapMode: Text.WordWrap
                                Layout.fillWidth: true
                            }
                            Text {
                                text:root.host.tr("Цикл: автор → проверка → правка. Незавершённая цель продолжается из «Истории».", "Cycle: author → check → fix. An unfinished goal continues from History.")
                                color: themeTokens.mist
                                font.pixelSize: Math.round(10 * root.host.textScale)
                                wrapMode: Text.WordWrap
                                Layout.fillWidth: true
                            }
                        }
                        BusyIndicator {
                            visible: bridge.goalRuntimeRunning
                            running: visible
                            Layout.preferredWidth: 20
                            Layout.preferredHeight: 20
                        }
                        Button {
                            visible: !bridge.goalRuntimeReady && !bridge.goalRuntimeRunning
                            text:root.host.tr("Повторить проверку", "Re-run check")
                            onClicked: bridge.startGoalRuntimeSetup()
                            Layout.preferredHeight: 28
                            background: Rectangle {
                                radius: themeTokens.radius
                                color: themeTokens.plate
                                border.color: parent.activeFocus ? themeTokens.ember : themeTokens.ruleStrong
                                border.width: 1
                            }
                            contentItem: Text {
                                text: parent.text
                                color: themeTokens.ink
                                font.pixelSize: Math.round(10 * root.host.textScale)
                                horizontalAlignment: Text.AlignHCenter
                                verticalAlignment: Text.AlignVCenter
                                leftPadding: 10
                                rightPadding: 10
                            }
                        }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 10 * root.host.densityScale
                        Text {
                            text:root.host.tr("Циклов Goal за один запуск", "Goal cycles per run")
                            color: themeTokens.ink
                            font.pixelSize: Math.round(11 * root.host.textScale)
                            Layout.fillWidth: true
                        }
                        RowLayout {
                            Layout.preferredWidth: 108
                            Layout.preferredHeight: 36
                            spacing: 4
                            Button {
                                objectName: "goalCyclesDecrementButton"
                                Accessible.name: root.host.tr("Уменьшить число циклов", "Decrease cycle count")
                                Layout.preferredWidth: 28
                                Layout.preferredHeight: 34
                                padding: 0
                                enabled: !bridge.running && bridge.goalMaxCycles > 1
                                onClicked: bridge.setGoalMaxCycles(Math.max(1, bridge.goalMaxCycles - 1))
                                background: Rectangle {
                                    radius: 7
                                    color: parent.hovered ? themeTokens.mintTint : themeTokens.surface2
                                    border.color: themeTokens.line
                                }
                                contentItem: Text {
                                    text: "−"
                                    color: parent.enabled ? themeTokens.primaryDeep : themeTokens.ink4
                                    font.pixelSize: Math.round(14 * root.host.textScale)
                                    font.bold: true
                                    horizontalAlignment: Text.AlignHCenter
                                    verticalAlignment: Text.AlignVCenter
                                }
                            }
                            SpinBox {
                                id: goalCyclesSpinBox
                                objectName: "settingsGoalCycles"
                                from: 1
                                to: 20
                                stepSize: 1
                                value: bridge.goalMaxCycles
                                editable: true
                                enabled: !bridge.running
                                Layout.preferredWidth: 48
                                Layout.preferredHeight: 36
                                up.indicator: Item { implicitWidth: 0; implicitHeight: 0; visible: false }
                                down.indicator: Item { implicitWidth: 0; implicitHeight: 0; visible: false }
                                onValueModified: bridge.setGoalMaxCycles(value)
                            }
                            Button {
                                objectName: "goalCyclesIncrementButton"
                                Accessible.name: root.host.tr("Увеличить число циклов", "Increase cycle count")
                                Layout.preferredWidth: 28
                                Layout.preferredHeight: 34
                                padding: 0
                                enabled: !bridge.running && bridge.goalMaxCycles < 20
                                onClicked: bridge.setGoalMaxCycles(Math.min(20, bridge.goalMaxCycles + 1))
                                background: Rectangle {
                                    radius: 7
                                    color: parent.hovered ? themeTokens.mintTint : themeTokens.surface2
                                    border.color: themeTokens.line
                                }
                                contentItem: Text {
                                    text: "+"
                                    color: parent.enabled ? themeTokens.primaryDeep : themeTokens.ink4
                                    font.pixelSize: Math.round(14 * root.host.textScale)
                                    font.bold: true
                                    horizontalAlignment: Text.AlignHCenter
                                    verticalAlignment: Text.AlignVCenter
                                }
                            }
                        }
                    }
                    Item { Layout.fillWidth: true; height: 16 }
                }
            }

            Rectangle {
                Layout.preferredWidth: 1
                Layout.fillHeight: true
                color: themeTokens.rule
            }

            Rectangle {
                Layout.preferredWidth: 328
                Layout.fillHeight: true
                color: themeTokens.paper

                ColumnLayout {
                    anchors.fill: parent
                    anchors.margins: 16
                    spacing: 10 * root.host.densityScale

                    Text {
                        text:root.host.tr("Состояние", "Status")
                        color: themeTokens.mist
                        font.family: themeTokens.display
                        font.pixelSize: Math.round(9.5 * root.host.textScale)
                        font.bold: true
                        font.letterSpacing: 1.6
                        font.capitalization: Font.AllUppercase
                    }
                    Rectangle { Layout.fillWidth: true; height: 1; color: themeTokens.rule }

                    Repeater {
                        model: [
                            { k: root.host.tr("Ключ", "Key"),
                              v: bridge.credentialConfigured ? root.host.tr("сохранён", "saved") : root.host.tr("не задан", "not set"),
                              c: bridge.credentialConfigured ? themeTokens.verified : themeTokens.fail },
                            { k: root.host.tr("Проверка TLS", "TLS verification"),
                              v: bridge.verifyTls ? root.host.tr("включена", "on") : root.host.tr("выключена", "off"),
                              c: bridge.verifyTls ? themeTokens.verified : themeTokens.warn },
                            { k: root.host.tr("Модель", "Model"), v: bridge.modelName, c: themeTokens.ink },
                            { k: root.host.tr("Файлов", "Files"), v: String(bridge.files.length), c: themeTokens.ink },
                            { k: root.host.tr("Правки", "File changes"),
                              v: bridge.approvalMode === "ask" ? root.host.tr("спрашивать", "ask") : root.host.tr("разрешать", "allow"),
                              c: themeTokens.ink },
                            { k: root.host.tr("Среда Goal", "Goal environment"),
                              v: bridge.goalRuntimeRunning ? root.host.tr("готовится", "setting up")
                                  : bridge.goalRuntimeReady ? root.host.tr("готова", "ready") : root.host.tr("не готова", "not ready"),
                              c: bridge.goalRuntimeReady ? themeTokens.verified : bridge.goalRuntimeRunning ? themeTokens.graphite : themeTokens.warn }
                        ]
                        delegate: Item {
                            required property var modelData
                            Layout.fillWidth: true
                            Layout.preferredHeight: 22
                            Layout.maximumHeight: 22
                            Rectangle {
                                anchors.left: parent.left
                                anchors.right: parent.right
                                anchors.bottom: parent.bottom
                                height: 1
                                color: themeTokens.rule
                            }
                            RowLayout {
                                anchors.fill: parent
                                spacing: 8 * root.host.densityScale
                                Text {
                                    text: modelData.k
                                    color: themeTokens.mist
                                    font.pixelSize: Math.round(10.5 * root.host.textScale)
                                }
                                Item { Layout.fillWidth: true }
                                Text {
                                    text: modelData.v
                                    color: modelData.c
                                    font.family: themeTokens.mono
                                    font.pixelSize: Math.round(10 * root.host.textScale)
                                    elide: Text.ElideMiddle
                                    Layout.maximumWidth: 160
                                }
                            }
                        }
                    }

                    Item { Layout.fillWidth: true; height: 6 }

                    Text {
                        text:root.host.tr("Где хранится", "Where it is stored")
                        color: themeTokens.mist
                        font.family: themeTokens.display
                        font.pixelSize: Math.round(9.5 * root.host.textScale)
                        font.bold: true
                        font.letterSpacing: 1.6
                        font.capitalization: Font.AllUppercase
                    }
                    Text {
                        text: root.host.tr(
                            "Ключ и адреса — в .env проекта. Без ключа окно работает только на чтение: телеметрия, индекс и команды доступны, запуск — нет.",
                            "The key and URLs are stored in the project .env. Without a key, the window is read-only: telemetry, the index and commands remain available, but runs cannot start."
                        )
                        color: themeTokens.graphite
                        font.pixelSize: Math.round(11 * root.host.textScale)
                        lineHeight: 1.5
                        wrapMode: Text.WordWrap
                        Layout.fillWidth: true
                    }
                    Text {
                        text:root.host.tr("В трассы, логи и диффы попадает только имя переменной.", "Only the variable name reaches traces, logs and diffs.")
                        color: themeTokens.mist
                        font.pixelSize: Math.round(10 * root.host.textScale)
                        wrapMode: Text.WordWrap
                        Layout.fillWidth: true
                    }

                    Item { Layout.fillWidth: true; Layout.fillHeight: true }

                    Text {
                        text:root.host.tr("Клавиши", "Keys")
                        color: themeTokens.mist
                        font.family: themeTokens.display
                        font.pixelSize: Math.round(9.5 * root.host.textScale)
                        font.bold: true
                        font.letterSpacing: 1.6
                        font.capitalization: Font.AllUppercase
                    }
                    Repeater {
                        model: [
                            { k: root.host.tr("Раздел", "Page"), v: "Ctrl+1…8" },
                            { k: root.host.tr("Задача", "Task"), v: "Ctrl+L" },
                            { k: root.host.tr("Поиск файла", "Find file"), v: "Ctrl+Shift+F" },
                            { k: root.host.tr("Отправить", "Send"), v: "Ctrl+Enter" }
                        ]
                        delegate: Item {
                            required property var modelData
                            Layout.fillWidth: true
                            Layout.preferredHeight: 22
                            Layout.maximumHeight: 22
                            Rectangle {
                                anchors.left: parent.left
                                anchors.right: parent.right
                                anchors.bottom: parent.bottom
                                height: 1
                                color: themeTokens.rule
                            }
                            RowLayout {
                                anchors.fill: parent
                                spacing: 8 * root.host.densityScale
                                Text {
                                    text: modelData.k
                                    color: themeTokens.mist
                                    font.pixelSize: Math.round(10.5 * root.host.textScale)
                                }
                                Item { Layout.fillWidth: true }
                                Text {
                                    text: modelData.v
                                    color: themeTokens.graphite
                                    font.family: themeTokens.mono
                                    font.pixelSize: Math.round(10 * root.host.textScale)
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
