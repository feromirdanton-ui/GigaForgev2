pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// The form carries only a provider ID, URL and model. Key values never enter
// this component. Browsing, validating and applying do not request the API.
Popup {
    id: root
    required property var host
    required property ThemeTokens tokens
    required property bool staged
    signal gigaSettingsRequested()

    objectName: "providerDialog"
    modal: true
    focus: true
    closePolicy: Popup.CloseOnEscape
    anchors.centerIn: parent
    width: Math.min(host.width - 80, compact ? 760 : 866)
    height: Math.min(host.height - 64, compact ? 624 : 692)
    padding: compact ? 18 : 24
    Overlay.modal: Rectangle { color: "#99041019" }
    background: Rectangle {
        color: root.tokens.field
        border.color: root.tokens.lineStrong
        radius: root.tokens.radius
    }

    readonly property bool compact: host.width < 1200 || host.height < 870
    readonly property real scaleFactor: compact ? 1 : 1.12
    readonly property var options: bridge.providerOptions
    readonly property var choice: options[providers.currentIndex] || ({})
    readonly property bool giga: choice.id === "giga"
    readonly property bool custom: choice.id === "custom"
    readonly property bool changesServer: choice.id !== bridge.activeProvider
        || (custom && url.text.trim() !== bridge.providerBaseUrl)
    readonly property bool blockedByDraft: changesServer && staged
    readonly property bool local: !giga && url.text.trim().toLowerCase().startsWith("http://")
    readonly property bool busy: bridge.running || bridge.credentialBusy || bridge.modelCatalogBusy
    readonly property string problem: opened && choice.id
        ? bridge.providerIssue(choice.id, giga ? "" : url.text, giga ? "" : modelName.text) : ""
    property string failure: ""
    property var drafts: ({})

    function tr(ru, en) { return host.tr(ru, en) }
    function label(item) {
        return item.id === "custom" ? tr("Свой сервер", "Custom server") : item.label
    }

    function resetFields() {
        if (!choice.id) return
        const current = choice.id === bridge.activeProvider
        const draft = drafts[choice.id]
        url.text = choice.id === "giga" ? bridge.credentialBaseUrl : draft ? draft.url
            : current ? bridge.providerBaseUrl : choice.baseUrl
        modelName.text = choice.id === "giga" ? "" : draft ? draft.model : current ? bridge.modelName : ""
        url.cursorPosition = 0
        trusted.checked = false
        failure = ""
    }

    function rememberDraft() {
        failure = ""
        drafts[choice.id] = { url: url.text, model: modelName.text }
    }

    function message(code) {
        switch (code) {
        case "url": return tr("Укажите HTTPS Base URL без ключа, параметров и фрагмента. HTTP доступен только на этом компьютере.",
                              "Use an HTTPS base URL without credentials, query or fragment. HTTP is for loopback only.")
        case "suffix": return tr("Удалите /chat/completions в конце адреса. Клиент добавит путь сам.",
                                 "Remove /chat/completions from the URL. The client adds this path.")
        case "model": return tr("Введите точный ID модели без пробелов. Список моделей не запрашивается.",
                                "Enter the exact model ID without spaces. No model list is requested.")
        case "key": return custom
            ? tr("До запуска задайте GIGAFORGE_CUSTOM_BASE_URL и GIGAFORGE_CUSTOM_API_KEY.",
                 "Set GIGAFORGE_CUSTOM_BASE_URL and GIGAFORGE_CUSTOM_API_KEY before starting the app.")
            : tr("Задайте переменную ключа в окружении и перезапустите приложение.",
                              "Set the key variable in the environment and restart the app.")
        case "binding": return tr("Для этого ключа укажите тот же адрес в GIGAFORGE_CUSTOM_BASE_URL до запуска.",
                                  "Set GIGAFORGE_CUSTOM_BASE_URL to this exact address before starting the app.")
        case "busy": return tr("Дождитесь завершения активной задачи или обновления.", "Wait for the current task or refresh to finish.")
        case "draft": return tr("Сначала сохраните черновик отдельно и очистите поле чата и вложения.",
                                "Save your draft elsewhere, then clear the composer and attachments before changing servers.")
        case "unavailable": return tr("Смена провайдера недоступна в этой среде.", "This runtime cannot switch providers.")
        case "": return ""
        default: return tr("Настройки не применены. Проверьте конфигурацию провайдера.", "Not applied. Check the provider configuration.")
        }
    }

    function applySelection() {
        if (!applyButton.enabled) return
        if (giga && bridge.activeProvider === "giga") {
            close()
            gigaSettingsRequested()
            return
        }
        failure = bridge.applyProvider(choice.id, giga ? "" : url.text, giga ? "" : modelName.text)
        if (!failure) close()
    }

    onChoiceChanged: if (opened) resetFields()
    onOpened: {
        providers.currentIndex = Math.max(0, options.findIndex(item => item.id === bridge.activeProvider))
        resetFields()
        providers.forceActiveFocus(Qt.PopupFocusReason)
    }
    onClosed: {
        drafts = ({})
        url.clear()
        modelName.clear()
    }

    component LabelText: Text {
        Layout.fillWidth: true
        textFormat: Text.PlainText
        font.family: root.tokens.text
        font.pixelSize: Math.round(13 * root.scaleFactor)
        color: root.tokens.ink2
        wrapMode: Text.Wrap
    }

    component Entry: TextField {
        Layout.fillWidth: true
        Layout.preferredHeight: root.compact ? 38 : 44
        selectByMouse: true
        leftPadding: 10
        rightPadding: 10
        color: root.tokens.ink
        font.family: root.tokens.mono
        font.pixelSize: Math.round(13 * root.scaleFactor)
        placeholderTextColor: root.tokens.ink3
        background: Rectangle {
            radius: root.tokens.radiusControl
            color: root.tokens.surface
            border.width: parent.activeFocus ? 2 : 1
            border.color: parent.activeFocus ? root.tokens.primaryInk : root.tokens.lineStrong
        }
    }

    component ActionButton: Button {
        id: action
        property bool primary: false
        Layout.preferredHeight: 40
        Layout.preferredWidth: buttonText.implicitWidth + 32
        padding: 0
        Keys.onReturnPressed: click()
        background: Rectangle {
            radius: root.tokens.radiusControl
            color: action.enabled && action.primary ? root.tokens.primary
                : action.hovered ? root.tokens.surface2 : root.tokens.surface
            border.width: action.visualFocus ? 2 : 1
            border.color: action.visualFocus ? root.tokens.ink : root.tokens.lineStrong
        }
        contentItem: Text {
            id: buttonText
            text: action.text
            color: !action.enabled ? root.tokens.ink3 : action.primary ? root.tokens.actionInk : root.tokens.ink
            font.family: root.tokens.text
            font.pixelSize: Math.round(12.5 * root.scaleFactor)
            font.bold: true
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
        }
    }

    contentItem: ColumnLayout {
        spacing: root.compact ? 12 : 16
        LabelText {
            text: root.tr("Провайдер и модель", "Provider and model")
            font.family: root.tokens.display
            font.pixelSize: Math.round(22 * root.scaleFactor)
            font.bold: true
            color: root.tokens.ink
        }
        LabelText {
            objectName: "activeProviderSummary"
            text: (bridge.offlinePreview ? root.tr("Автономный просмотр", "Offline preview")
                   : root.tr("Сейчас", "Current")) + "   ·   " + bridge.providerLabel + "   /   " + bridge.modelName
                + "   ·   " + ({ chat: root.tr("Чат", "Chat"), agent: root.tr("Агент", "Agent"),
                                  goal: root.tr("Цель", "Goal") })[bridge.mode]
            color: root.tokens.primaryInk
            font.bold: true
            maximumLineCount: 1
            elide: Text.ElideMiddle
        }
        Rectangle { Layout.fillWidth: true; height: 1; color: root.tokens.line }
        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: root.compact ? 18 : 24
            ListView {
                id: providers
                objectName: "providerPresets"
                Layout.preferredWidth: root.compact ? 182 : 206
                Layout.fillHeight: true
                model: root.options
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                activeFocusOnTab: true
                Accessible.name: root.tr("Провайдеры. Выберите стрелками, Tab для ввода.",
                                         "Providers. Choose with arrows, then Tab to edit.")
                spacing: 2
                Keys.onReturnPressed: {
                    if (root.custom) url.forceActiveFocus(Qt.TabFocusReason)
                    else if (!root.giga) modelName.forceActiveFocus(Qt.TabFocusReason)
                    else applyButton.forceActiveFocus(Qt.TabFocusReason)
                }
                delegate: Button {
                    id: option
                    required property int index
                    required property var modelData
                    readonly property bool selected: providers.currentIndex === index
                    readonly property bool current: bridge.activeProvider === modelData.id
                    objectName: "provider_" + modelData.id
                    width: providers.width
                    height: Math.floor((providers.height - providers.spacing * (providers.count - 1)) / providers.count)
                    padding: 0
                    focusPolicy: Qt.NoFocus
                    Accessible.name: root.label(modelData) + (current ? root.tr(" · используется", " · active") : "")
                    Accessible.selected: selected
                    onClicked: {
                        providers.currentIndex = index
                        providers.forceActiveFocus(Qt.MouseFocusReason)
                    }
                    background: Rectangle {
                        radius: root.tokens.radiusControl
                        color: option.selected ? root.tokens.primaryTint
                            : option.hovered ? root.tokens.surface2 : "transparent"
                        border.width: providers.activeFocus ? 2 : 1
                        border.color: option.selected ? root.tokens.primaryInk : "transparent"
                    }
                    contentItem: RowLayout {
                        Text {
                            Layout.leftMargin: 12
                            Layout.fillWidth: true
                            text: root.label(option.modelData)
                            color: option.selected ? root.tokens.primaryInk : root.tokens.ink
                            font.family: root.tokens.text
                            font.pixelSize: Math.round(13 * root.scaleFactor)
                            font.bold: option.selected
                            elide: Text.ElideRight
                        }
                        Text {
                            Layout.rightMargin: 12
                            text: option.current ? "✓" : ""
                            color: root.tokens.primaryInk
                            font.bold: true
                        }
                    }
                }
            }
            Rectangle { Layout.fillHeight: true; width: 1; color: root.tokens.line }
            ColumnLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: root.compact ? 7 : 9
                LabelText {
                    text: root.giga ? "GigaChat   ·   OAuth"
                        : root.choice.protocol === "anthropic" ? "Anthropic   ·   Messages"
                        : root.tr("Совместимый с OpenAI", "OpenAI-compatible") + "   ·   Chat Completions"
                    color: root.tokens.ink
                    font.pixelSize: Math.round(15 * root.scaleFactor)
                    font.bold: true
                }
                LabelText {
                    text: root.custom ? root.tr("Base URL · без /chat/completions", "Base URL · omit /chat/completions")
                        : root.tr("Base URL · профиль провайдера", "Base URL · provider preset")
                    Layout.topMargin: 5
                }
                Entry {
                    id: url
                    objectName: "providerBaseUrl"
                    readOnly: !root.custom
                    activeFocusOnTab: root.custom
                    Accessible.name: "Base URL"
                    placeholderText: "https://api.example.org/v1"
                    onTextEdited: {
                        trusted.checked = false
                        root.rememberDraft()
                    }
                    onAccepted: if (!root.giga) modelName.forceActiveFocus(Qt.TabFocusReason)
                }
                LabelText {
                    visible: !root.giga
                    text: root.tr("ID модели", "Model ID")
                }
                Entry {
                    id: modelName
                    objectName: "providerModelId"
                    visible: !root.giga
                    Accessible.name: root.tr("ID модели", "Model ID")
                    placeholderText: root.tr("Точный ID из каталога провайдера", "Exact ID from your provider")
                    onTextEdited: root.rememberDraft()
                    onAccepted: {
                        if (trusted.visible && !trusted.checked) trusted.forceActiveFocus(Qt.TabFocusReason)
                        else if (applyButton.enabled) applyButton.forceActiveFocus(Qt.TabFocusReason)
                    }
                }
                LabelText {
                    Layout.topMargin: 5
                    text: root.giga ? root.tr("У GigaChat отдельные настройки OAuth и TLS.",
                                             "GigaChat has separate OAuth and TLS settings.")
                        : root.local && root.problem !== "url"
                            ? root.tr("Локальный HTTP. Ключ не передаётся.", "Local HTTP. No key is sent.")
                            : root.tr("Ключ из окружения · не вводите его в форму", "Environment key · do not paste it here")
                }
                LabelText {
                    objectName: "providerKeySource"
                    visible: !root.giga && !root.local
                    text: String(root.choice.keyName || "") + "   ·   " + (root.choice.hasKey
                        ? root.tr("задана", "set") : root.tr("не задана", "not set"))
                    font.family: root.tokens.mono
                    color: root.choice.hasKey ? root.tokens.primaryInk : root.tokens.amberInk
                }
                CheckBox {
                    id: trusted
                    objectName: "providerTrustOrigin"
                    Layout.fillWidth: true
                    visible: root.custom
                    text: root.tr("Я доверяю этому серверу и разрешаю отправлять ему запросы.",
                                  "I trust this server to receive my requests.")
                    contentItem: LabelText {
                        text: trusted.text
                        leftPadding: trusted.indicator.width + 10
                        verticalAlignment: Text.AlignVCenter
                    }
                    background: Rectangle {
                        radius: root.tokens.radiusControl
                        color: "transparent"
                        border.color: trusted.visualFocus ? root.tokens.primaryInk : "transparent"
                    }
                }
                Item { Layout.fillHeight: true }
                LabelText {
                    visible: root.changesServer
                    text: root.host.hasParkedDrafts ? root.host.draftLifetime
                        : root.tr("При смене сервера откроется новый чат. История останется на этом компьютере.",
                                  "Switching servers starts a new chat. Previous conversations stay on this computer.")
                    color: root.host.hasParkedDrafts ? root.tokens.amberInk : root.tokens.primaryInk
                }
                LabelText {
                    id: feedback
                    objectName: "providerFeedback"
                    readonly property string code: root.busy ? "busy" : root.blockedByDraft ? "draft" : root.failure || root.problem
                    text: root.message(code) || (bridge.offlinePreview
                        ? root.tr("Автономный режим останется включённым. Запросы к моделям не отправляются.",
                                  "Offline preview stays on. No model requests are sent.")
                        : root.tr("Применение настроек не отправляет запросов к API.",
                                  "Applying settings makes no API requests."))
                    color: code ? root.tokens.amberInk : root.tokens.ink2
                    Accessible.name: text
                }
            }
        }
        Rectangle { Layout.fillWidth: true; height: 1; color: root.tokens.line }
        RowLayout {
            Layout.fillWidth: true
            spacing: 10
            LabelText {
                text: root.tr("Выбор действует до закрытия приложения.", "Selection lasts until the app closes.")
                color: root.tokens.ink3
            }
            ActionButton {
                objectName: "cancelProvider"
                text: root.tr("Отмена", "Cancel")
                onClicked: root.close()
            }
            ActionButton {
                id: applyButton
                objectName: "applyProvider"
                primary: true
                text: root.giga && bridge.activeProvider === "giga"
                    ? root.tr("Настройки GigaChat", "GigaChat settings") : root.tr("Применить к сеансу", "Apply for session")
                enabled: !root.problem && !root.busy && !root.blockedByDraft && (!root.custom || trusted.checked)
                Accessible.description: feedback.text
                onClicked: root.applySelection()
            }
        }
    }
}
