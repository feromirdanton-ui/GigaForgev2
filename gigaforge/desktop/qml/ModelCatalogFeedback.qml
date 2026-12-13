pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls

// The bridge merges saved choices into the API list. A catalog source is not
// evidence that every entry is available. Errors may contain untrusted response
// bodies; use only known categories and never echo them, even to accessibility.
Rectangle {
    id: panel
    objectName: "modelCatalogStatus"
    required property ThemeTokens tokens
    required property string source
    required property string problem
    required property bool connected
    required property bool offline
    required property bool refreshing
    required property bool saving
    property string language: "ru"
    property real textScale: 1
    signal settingsRequested()

    function tr(ru, en) { return language === "en" ? en : ru }

    readonly property string issue: {
        if (saving) return "saving"
        if (offline || problem === "Offline preview") return "offline"
        if (refreshing) return "refreshing"
        if (!connected || problem === "API client is not available") return "connection"
        if (!problem) return ""
        if (/(^SSLCertVerificationError:|\bCERTIFICATE_VERIFY_FAILED\b|\bcertificate verify failed\b)/i.test(problem.slice(0, 512)))
            return "tls"
        if (problem.startsWith("AuthError:") || problem.startsWith("ConfigurationError:"))
            return "access"
        if (problem.startsWith("RateLimitError:")) return "limit"
        if (/^(NetworkError|RequestTimeout|ConnectTimeout|ReadTimeout|ConnectError):/.test(problem))
            return "network"
        if (problem === "Provider API returned an empty model catalog") return "empty"
        if (/^(Сохранённая модель |Не удалось (выбрать|восстановить) модель )/.test(problem))
            return "selection"
        if (problem.startsWith("Не удалось применить роли моделей:")) return "roles"
        return "failure"
    }
    readonly property bool waiting: issue === "saving" || issue === "refreshing"
    readonly property bool attention: !!issue && !waiting && issue !== "offline"
    readonly property bool canRefresh: !waiting && issue !== "offline" && issue !== "connection"
    readonly property string heading: {
        if (issue === "saving") return tr("Проверка подключения…", "Checking connection…")
        if (issue === "refreshing") return tr("Обновление каталога…", "Refreshing catalog…")
        if (issue === "offline") return tr("Автономный просмотр", "Offline preview")
        if (issue === "connection") return tr("Нет подключения к API", "API not connected")
        if (issue === "empty") return tr("Каталог API пуст", "Empty API catalog")
        if (source === "live")
            return attention ? tr("Проверьте выбор модели", "Check model selection")
                             : tr("Каталог получен из API", "API catalog loaded")
        if (source === "cache")
            return attention ? tr("Каталог не обновлён · кэш", "Refresh failed · using cache")
                             : tr("Каталог из кэша", "Cached catalog")
        return attention ? tr("Сбой обновления · настройки", "Refresh failed · configured models")
                         : tr("Модели из настроек", "Configured models")
    }
    readonly property string detail: {
        switch (issue) {
        case "saving": return tr("Дождитесь результата проверки.", "Wait for the connection check to finish.")
        case "refreshing": return tr("Ждём ответ API.", "Waiting for the API to respond.")
        case "offline": return tr("Список локальный. Запросы к API не отправляются.",
                                  "This list is local. Preview does not query the API.")
        case "connection": return tr("Настройте подключение, чтобы запросить каталог.",
                                     "Set up a connection to request the catalog.")
        case "tls": return tr("Сертификат API не прошёл проверку. Укажите доверенный набор сертификатов провайдера в GIGAFORGE_CA_CERT.",
                              "API certificate verification failed. Set GIGAFORGE_CA_CERT to a trusted provider CA bundle.")
        case "access": return tr("Не удалось подтвердить доступ. Проверьте подключение и права аккаунта.",
                                 "Could not verify access. Check connection settings and account permissions.")
        case "limit": return tr("Превышен лимит запросов. Повторите позже.",
                                "Rate limit reached. Try again later.")
        case "network": return tr("Нет ответа от API. Проверьте сеть и обновите список.",
                                  "No API response. Check your network and refresh the list.")
        case "empty": return tr("API не вернул моделей. Проверьте доступ к каталогу.",
                                "The API returned no models. Check catalog access.")
        case "selection": return tr("Не удалось применить сохранённый выбор. Выберите модель из списка.",
                                    "Could not apply the previous selection. Choose a model from the list.")
        case "roles": return tr("Каталог загружен, но роли моделей не применены.",
                                "Catalog loaded, but model roles could not be applied.")
        case "failure": return tr("Не удалось обновить каталог. Повторите позже.",
                                  "Could not refresh the catalog. Try again later.")
        }
        if (source === "live") return tr("Список также может включать модели из настроек.",
                                         "The list may also include configured models.")
        return tr("Доступность не проверена. Обновите список через API.",
                  "Availability is unverified. Refresh the list from the API.")
    }
    readonly property string text: heading + (waiting ? " " : ". ") + detail

    implicitHeight: body.implicitHeight + 20
    radius: tokens.radiusControl
    color: attention ? tokens.warnTint : tokens.surface2
    border.width: activeFocus ? 2 : 1
    border.color: activeFocus ? tokens.primaryInk : tokens.line
    activeFocusOnTab: true
    Accessible.role: Accessible.Grouping
    Accessible.name: text
    Accessible.focusable: true
    onTextChanged: if (visible) announcement.restart()
    Timer {
        id: announcement
        interval: 200
        onTriggered: {
            if (panel.visible && typeof panel.Accessible.announce === "function")
                panel.Accessible.announce(panel.text)
        }
    }

    Column {
        id: body
        width: Math.max(0, panel.width - 22)
        x: 11
        y: 10
        spacing: 5
        Text {
            objectName: "modelCatalogHeading"
            width: parent.width
            text: panel.heading
            textFormat: Text.PlainText
            wrapMode: Text.Wrap
            font.family: panel.tokens.text
            font.pixelSize: Math.round(12 * panel.textScale)
            font.bold: true
            color: panel.attention ? panel.tokens.warn : panel.tokens.primaryInk
            Accessible.ignored: true
        }
        Text {
            objectName: "modelCatalogDetail"
            width: parent.width
            text: panel.detail
            textFormat: Text.PlainText
            wrapMode: Text.Wrap
            font.family: panel.tokens.text
            font.pixelSize: Math.round(11 * panel.textScale)
            color: panel.tokens.ink2
            Accessible.ignored: true
        }
        Button {
            id: settings
            objectName: "modelConnectionSettings"
            width: parent.width
            height: Math.max(32, implicitHeight)
            visible: panel.issue === "connection" || panel.issue === "access"
            text: panel.tr("Настройки подключения", "Connection settings")
            onClicked: panel.settingsRequested()
            background: Rectangle {
                radius: panel.tokens.radiusControl
                color: settings.hovered ? panel.tokens.primaryTint : panel.tokens.surface
                border.width: settings.visualFocus ? 2 : 1
                border.color: settings.visualFocus ? panel.tokens.primaryInk : panel.tokens.controlLine
            }
            contentItem: Text {
                text: settings.text
                font.family: panel.tokens.text
                font.pixelSize: Math.round(11 * panel.textScale)
                font.bold: true
                color: panel.tokens.primaryInk
                wrapMode: Text.Wrap
                verticalAlignment: Text.AlignVCenter
                horizontalAlignment: Text.AlignHCenter
            }
        }
    }
}
