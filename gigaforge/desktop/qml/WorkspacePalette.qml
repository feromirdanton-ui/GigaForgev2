import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "GeniusNavigation.js" as Genius

// Metadata-only navigation. The shell handles all opens through the same
// project, chat and editor guards as their corresponding workspace controls.
Popup {
    id: root
    required property var host
    required property ThemeTokens tokens
    required property bool staged
    required property bool dirty
    signal chosen(var row)

    modal: true
    focus: true
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
    // Anchor the input, not the result list. Short searches and empty states
    // collapse below the input without moving it under the pointer.
    readonly property int heightLimit: Math.min(Math.round(host.height * 0.77), 652)
    x: Math.round((host.width - width) / 2)
    y: Math.round((host.height - heightLimit) / 2)
    width: Math.min(Math.round(host.width * 0.72), 808)
    height: Math.min(heightLimit, 2 * padding + header.height + filters.height
        + 4 * contentItem.spacing + 1 + footer.implicitHeight
        + Math.max(rows.length ? 72 : 88, Math.ceil(list.contentHeight)))
    padding: 16
    Overlay.modal: Rectangle { color: "#92041118" }
    background: Rectangle {
        radius: root.tokens.radius
        color: root.tokens.field
        border.color: root.tokens.lineStrong
    }

    readonly property var commandItems: [
        { id: "overview", ru: "Обзор", en: "Overview", key: "Ctrl+1" },
        { id: "forge", ru: "Чат · история диалогов", en: "Chat · conversation history", key: "Ctrl+2" },
        { id: "explore", ru: "Explore · глубокое исследование", en: "Explore · deep research", key: "Ctrl+3" },
        { id: "orchestrate", ru: "Orchestrate · ход запуска", en: "Orchestrate · run timeline", key: "Ctrl+4", aliases: "оркестрация orchestration" },
        { id: "files", ru: "Файлы и редактор", en: "Files and editor", key: "Ctrl+5" },
        { id: "agents", ru: "Агенты", en: "Agents", key: "Ctrl+6", aliases: "роли roles" },
        { id: "monitoring", ru: "Мониторинг", en: "Monitoring", key: "Ctrl+7" },
        { id: "settings", ru: "Настройки", en: "Settings", key: "Ctrl+8", aliases: "параметры preferences" },
        { id: "focusTask", ru: "Перейти к вводу задачи", en: "Focus task composer", key: "Ctrl+L" },
        { id: "newChat", ru: "Новый чат", en: "New chat", key: "Ctrl+N", disabled: staged || bridge.running },
        { id: "toggleChat", ru: "Открыть плавающий чат", en: "Open floating chat", key: "Ctrl+Shift+C" },
        { id: "chatGraph", ru: "Показать или скрыть граф агентов в чате", en: "Toggle the agent graph in chat",
            key: "Ctrl+Shift+G", disabled: !host.chatSurface },
        { id: "toggleTerminal", ru: "Открыть консоль проекта", en: "Open project terminal", key: "Ctrl+Shift+J" },
        { id: "providerSetup", ru: "Провайдер и модель", en: "Provider and model", key: "",
          aliases: "base url api endpoint подключения сервер openai anthropic ollama" },
        { id: "theme", ru: "Сменить тему", en: "Cycle theme", key: "" },
        { id: "safeGraphics", ru: "Включить безопасную графику", en: "Enable safe graphics", key: "Ctrl+Shift+F12",
          aliases: "фон мерцание артефакты gpu black screen flicker static" },
        { id: "help", ru: "Сочетания клавиш", en: "Keyboard shortcuts", key: "Ctrl+/" }
    ]

    readonly property var scopes: [
        { key: "all", prefix: "", label: host.tr("Все", "All") },
        { key: "command", prefix: ">", label: host.tr("Команды", "Commands") },
        { key: "file", prefix: "/", label: host.tr("Файлы", "Files") },
        { key: "chat", prefix: "@", label: host.tr("Чаты", "Chats") },
        { key: "agent", prefix: "#", label: host.tr("Роли", "Roles") }
    ]
    readonly property var catalog: {
        if (!visible) return []
        const entries = Genius.index(commandItems, bridge.files, bridge.chatSessions, bridge.agents,
            [], [], bridge.running, host.lang,
            {page: host.activePage, running: bridge.running, staged: staged, dirty: dirty, openPath: bridge.openPath})
        // Even reopening the current chat would reload its transcript.
        if (bridge.running || staged)
            entries.forEach(row => { if (row.kind === "chat") row.disabled = true })
        return entries
    }
    readonly property var scopeKeys: scopes.map(scope => scope.key)
    readonly property var results: Genius.search(catalog, query.text, 60, scopeKeys)
    readonly property int scopeIndex: scopeKeys.indexOf(results.scope)
    readonly property var rows: results.rows
    // Keep an explicit selection by identity across refreshes. If it disappears
    // Enter must not activate a different item at that same list position.
    property string selectedId: ""
    property var lastQuery: null
    onRowsChanged: {
        if (!visible) {
            lastQuery = null
            selectedId = ""
        } else if (lastQuery !== query.text) {
            lastQuery = query.text
            const first = Genius.nextEnabled(rows, -1, 1)
            selectedId = first < 0 ? "" : rows[first].id
        }
    }
    readonly property int selectedIndex: rows.findIndex(row => row.id === selectedId && !row.disabled)
    readonly property var selected: rows[selectedIndex] || null
    property string failure: ""
    readonly property bool showKinds: results.scope === "all" && query.text.trim().length > 0
    readonly property bool noSelection: rows.length > 0 && !selected
    readonly property string scopeHint: host.tr("Ctrl+Tab  Фильтры", "Ctrl+Tab  Filters")

    function isPage(row) {
        return row.kind === "command" && /^Ctrl\+[1-8]$/.test(row.detail)
    }

    function kindLabel(row) {
        const kind = row.kind
        if (isPage(row)) return host.tr("Раздел", "Page")
        if (kind === "file") return host.tr("Файл", "File")
        if (kind === "chat") return host.tr("Чат", "Chat")
        if (kind === "agent") return host.tr("Роль", "Role")
        return host.tr("Команда", "Command")
    }

    function detail(row) {
        if (row.disabled) {
            if (row.kind === "file")
                return row.detail + host.tr("   ·   Сначала сохраните правки", "   ·   Save your edits first")
            if (row.kind === "command" && row.value === "chatGraph")
                return host.tr("Доступно в разделе «Чат» в режиме чата.", "Available on the Chat page in chat mode.")
            if (bridge.running)
                return host.tr("Дождитесь завершения задачи.", "Wait for the task to finish.")
            if (bridge.attachments.length)
                return host.tr("Сначала уберите вложения.", "Remove attachments first.")
            if (bridge.credentialBusy)
                return host.tr("Дождитесь завершения подключения.", "Wait for the connection to finish.")
            return host.tr("Завершите ввод или уберите черновик задачи.", "Finish editing or clear the task draft.")
        }
        if (row.kind === "command") return ""
        if (row.kind === "chat")
            return (row.active ? host.tr("Открыт   ·   ", "Open   ·   ") : "")
                + Qt.formatDateTime(new Date(row.updated * 1000), "dd.MM.yyyy   hh:mm")
        return row.detail
    }

    function setScope(prefix) {
        // Keep the original spelling, not Genius.parse's case-folded search.
        // A leading backslash is a file prefix too (Windows paths). Going back
        // to All must not accidentally apply a second prefix (e.g. //src).
        const marker = prefix ? /^\s*[>\\/@#]\s*/ : /^(?:\s*[>\\/@#])+\s*/
        query.text = prefix + query.text.replace(marker, "")
        query.cursorPosition = query.length
        query.forceActiveFocus(Qt.ShortcutFocusReason)
    }

    function cycleScope(step) {
        setScope(scopes[(scopeIndex + step + scopes.length) % scopes.length].prefix)
    }

    function move(step) {
        failure = ""
        const next = Genius.nextEnabled(rows, selectedIndex, step)
        selectedId = next < 0 ? "" : rows[next].id
    }

    function movePage(step) {
        if (selectedIndex < 0) { move(step); return }
        // A page is approximately one viewport. Unlike the arrow keys,
        // PgUp / PgDn stop at either end, even with disabled rows at the tail.
        const size = Math.max(1, Math.floor(list.height * rows.length / Math.max(1, list.contentHeight)))
        let next = Math.max(0, Math.min(rows.length - 1, selectedIndex + step * size))
        while (next !== selectedIndex && rows[next].disabled) next -= step
        failure = ""
        if (next === selectedIndex) reveal()
        else selectedId = rows[next].id
    }

    function reveal() {
        if (visible && selectedIndex >= 0)
            list.positionViewAtIndex(selectedIndex, ListView.Contain)
    }

    function reject(message) {
        failure = message
        query.forceActiveFocus(Qt.ShortcutFocusReason)
    }

    onSelectedIndexChanged: Qt.callLater(root.reveal)
    onClosed: {
        feedback.stop()
        query.text = ""
    }
    onOpened: {
        failure = ""
        query.forceActiveFocus(Qt.PopupFocusReason)
        list.positionViewAtBeginning()
    }

    Shortcut {
        sequence: "Ctrl+Tab"
        enabled: root.opened && !query.inputMethodComposing
        onActivated: root.cycleScope(1)
    }
    Shortcut {
        sequence: "Ctrl+Shift+Tab"
        enabled: root.opened && !query.inputMethodComposing
        onActivated: root.cycleScope(-1)
    }

    // Focus stays in the input while arrows change the highlighted result.
    // Announce the final row, not every intermediate keystroke.
    Timer {
        id: feedback
        interval: 250
        onTriggered: {
            if (root.opened && query.activeFocus && typeof query.Accessible.announce === "function")
                query.Accessible.announce(query.summary)
        }
    }

    contentItem: ColumnLayout {
        spacing: 10
        RowLayout {
            id: header
            Layout.fillWidth: true
            spacing: 8
            TextField {
                id: query
                objectName: "commandSearch"
                Layout.fillWidth: true
                Layout.preferredHeight: 48
                Layout.minimumWidth: 0
                placeholderText: root.host.tr("Раздел, файл, название чата или роль…", "Page, file, chat title or role…")
                Accessible.name: root.host.tr("Быстрый переход по проекту", "Quick workspace navigation")
                readonly property string summary: {
                    if (root.failure) return root.failure
                    const prefix = root.scopes[root.scopeIndex].label + ". " + count.text + ". "
                    if (!root.rows.length) return prefix + emptyLabel.text
                    if (!root.selected)
                        return prefix + (root.rows[0].disabled ? root.detail(root.rows[0]) : status.text)
                    return prefix + root.kindLabel(root.selected) + ": " + root.selected.title
                        + ". " + root.detail(root.selected)
                }
                Accessible.description: summary + (root.selected && !root.failure ? ". " + status.text : "")
                    + ". " + root.scopeHint + ". " + root.host.tr("Esc закрыть", "Esc close")
                onSummaryChanged: if (root.opened && activeFocus) feedback.restart()
                selectByMouse: true
                color: root.tokens.ink
                placeholderTextColor: root.tokens.ink3
                leftPadding: 42
                font.family: root.tokens.text
                font.pixelSize: Math.round(14 * root.host.textScale)
                background: Rectangle {
                    radius: root.tokens.radiusControl
                    color: root.tokens.surface
                    border.color: query.activeFocus ? root.tokens.primaryInk : root.tokens.controlLine
                    border.width: query.activeFocus ? 2 : 1
                }
                SmartIcon {
                    anchors.verticalCenter: parent.verticalCenter
                    x: 10
                    width: 24
                    height: 24
                    kind: "search"
                    ring: "transparent"
                    accent: root.tokens.primaryInk
                }
                onTextChanged: {
                    root.failure = ""
                    list.positionViewAtBeginning()
                }
                onAccepted: if (root.selected) root.chosen(root.selected)
                Keys.onPressed: function(event) {
                    if (inputMethodComposing || event.modifiers !== Qt.NoModifier) return
                    if (event.key === Qt.Key_Down || event.key === Qt.Key_Up)
                        root.move(event.key === Qt.Key_Down ? 1 : -1)
                    else if (event.key === Qt.Key_PageDown || event.key === Qt.Key_PageUp)
                        root.movePage(event.key === Qt.Key_PageDown ? 1 : -1)
                    else return
                    event.accepted = true
                }
            }
            Button {
                objectName: "closeCommandPalette"
                Layout.preferredWidth: 54
                Layout.preferredHeight: 38
                Accessible.name: root.host.tr("Закрыть поиск", "Close search") + " · Esc"
                onClicked: root.close()
                Keys.onReturnPressed: root.close()
                background: Rectangle {
                    radius: root.tokens.radiusControl
                    color: parent.hovered ? root.tokens.surface2 : root.tokens.surface
                    border.color: parent.visualFocus ? root.tokens.primaryInk : root.tokens.lineStrong
                    border.width: parent.visualFocus ? 2 : 1
                }
                contentItem: Text {
                    text: "Esc"
                    color: root.tokens.ink2
                    font.family: root.tokens.mono
                    font.pixelSize: Math.round(12 * root.host.textScale)
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                }
            }
        }
        RowLayout {
            id: filters
            Layout.fillWidth: true
            spacing: 6
            Repeater {
                model: root.scopes
                delegate: Button {
                    id: scope
                    required property var modelData
                    readonly property bool current: root.results.scope === modelData.key
                    objectName: "navigationScope_" + modelData.key
                    Layout.preferredHeight: 36
                    Layout.preferredWidth: caption.implicitWidth + 24
                    padding: 0
                    Accessible.name: caption.text
                    Accessible.selected: current
                    Accessible.description: root.host.tr("Ctrl+Tab вперёд, Ctrl+Shift+Tab назад", "Ctrl+Tab next, Ctrl+Shift+Tab previous")
                    ToolTip.visible: hovered
                    ToolTip.delay: 750
                    ToolTip.text: Accessible.description
                    onClicked: root.setScope(modelData.prefix)
                    Keys.onReturnPressed: click()
                    background: Rectangle {
                        radius: root.tokens.radiusControl
                        color: scope.current ? root.tokens.primaryTint : scope.hovered ? root.tokens.surface2 : "transparent"
                        border.color: scope.visualFocus ? root.tokens.primaryInk : "transparent"
                        border.width: scope.visualFocus ? 2 : 1
                    }
                    contentItem: Text {
                        id: caption
                        text: (modelData.prefix ? modelData.prefix + "  " : "") + modelData.label
                        color: scope.current ? root.tokens.primaryInk : root.tokens.ink2
                        font.family: root.tokens.text
                        font.weight: Font.DemiBold
                        font.pixelSize: Math.round(11.5 * root.host.textScale)
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                    }
                }
            }
            Item { Layout.fillWidth: true }
            Text {
                id: count
                objectName: "navigationCount"
                text: (root.selected
                    ? (root.selectedIndex + 1) + root.host.tr(" из ", " of ") + root.rows.length
                    : root.host.tr("Найдено: ", "Matches: ") + root.rows.length)
                    + (root.rows.length < root.results.total ? root.host.tr(" · всего ", " · total ") + root.results.total : "")
                color: root.tokens.ink2
                font.family: root.tokens.mono
                font.pixelSize: Math.round(10 * root.host.textScale)
            }
        }
        ListView {
            id: list
            objectName: "commandResults"
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            spacing: 3
            currentIndex: -1
            model: root.rows
            readonly property bool scrollable: contentHeight > height + 1
            ScrollBar.vertical: ScrollBar {
                id: bar
                policy: list.scrollable ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff
                contentItem: Rectangle {
                    implicitWidth: 5
                    radius: 3
                    color: bar.pressed || bar.hovered ? root.tokens.primaryInk : root.tokens.ink3
                    opacity: bar.active ? 1 : 0.6
                }
            }
            onHeightChanged: Qt.callLater(root.reveal)
            delegate: Button {
                id: result
                required property var modelData
                required property int index
                readonly property bool current: root.selectedIndex === index
                readonly property string description: root.detail(modelData)
                width: list.width - (list.scrollable ? 14 : 0)
                height: Math.round((description ? 49 : 37) * root.host.textScale)
                padding: 0
                enabled: !modelData.disabled
                focusPolicy: Qt.NoFocus
                Accessible.name: root.kindLabel(modelData) + ": " + modelData.title
                Accessible.description: description + (modelData.kind === "command" ? " " + modelData.detail : "")
                Accessible.selected: current
                onClicked: root.chosen(modelData)
                background: Rectangle {
                    radius: root.tokens.radiusControl
                    color: result.current ? root.tokens.primaryTint : result.hovered ? root.tokens.surface2 : "transparent"
                    Rectangle {
                        anchors.left: parent.left
                        anchors.leftMargin: 4
                        anchors.verticalCenter: parent.verticalCenter
                        width: 3
                        height: Math.round(parent.height * 0.6)
                        radius: 2
                        visible: result.current
                        color: root.tokens.primaryInk
                    }
                }
                contentItem: RowLayout {
                    spacing: 10
                    Text {
                        Layout.leftMargin: 12
                        Layout.preferredWidth: 26
                        text: root.isPage(modelData) ? "↗" : root.scopes[root.scopeKeys.indexOf(modelData.kind)].prefix
                        horizontalAlignment: Text.AlignHCenter
                        color: result.current ? root.tokens.primaryInk : root.tokens.ink3
                        font.family: root.tokens.mono
                        font.pixelSize: Math.round(14 * root.host.textScale)
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        Layout.minimumWidth: 0
                        spacing: 2
                        Text {
                            Layout.fillWidth: true
                            text: modelData.title
                            textFormat: Text.PlainText
                            color: result.enabled ? root.tokens.ink : root.tokens.ink2
                            font.family: root.tokens.text
                            font.pixelSize: Math.round(12.5 * root.host.textScale)
                            font.weight: result.current ? Font.DemiBold : Font.Normal
                            elide: Text.ElideRight
                        }
                        Text {
                            Layout.fillWidth: true
                            visible: !!result.description
                            text: result.description
                            textFormat: Text.PlainText
                            color: result.enabled ? root.tokens.ink2 : root.tokens.amberInk
                            font.family: modelData.kind === "file" && result.enabled ? root.tokens.mono : root.tokens.text
                            font.pixelSize: Math.round(11 * root.host.textScale)
                            elide: Text.ElideMiddle
                        }
                    }
                    Text {
                        visible: root.showKinds
                        text: root.kindLabel(modelData)
                        color: root.tokens.ink3
                        font.family: root.tokens.text
                        font.pixelSize: Math.round(10.5 * root.host.textScale)
                    }
                    Rectangle {
                        Layout.rightMargin: 12
                        Layout.preferredWidth: shortcut.implicitWidth + 16
                        Layout.preferredHeight: shortcut.implicitHeight + 8
                        color: root.tokens.surface
                        border.color: root.tokens.line
                        radius: 5
                        visible: !!shortcut.text
                        Text {
                            id: shortcut
                            anchors.centerIn: parent
                            text: modelData.kind === "command" && modelData.detail
                                ? modelData.detail : result.current ? "Enter" : ""
                            color: result.current ? root.tokens.primaryInk : root.tokens.ink2
                            font.family: root.tokens.mono
                            font.pixelSize: Math.round(10.5 * root.host.textScale)
                        }
                    }
                }
            }
            ColumnLayout {
                objectName: "navigationEmptyState"
                anchors.centerIn: parent
                width: parent.width - 24
                spacing: 8
                visible: !root.rows.length
                Text {
                    id: emptyLabel
                    Layout.fillWidth: true
                    text: root.host.tr("Совпадений нет", "No matches")
                    horizontalAlignment: Text.AlignHCenter
                    color: root.tokens.ink
                    font.family: root.tokens.text
                    font.pixelSize: Math.round(13 * root.host.textScale)
                    font.weight: Font.DemiBold
                }
                Button {
                    id: retry
                    objectName: "navigationRetry"
                    readonly property bool scoped: root.results.scope !== "all"
                    Layout.alignment: Qt.AlignHCenter
                    Layout.preferredWidth: actionLabel.implicitWidth + 30
                    Layout.preferredHeight: 36
                    Accessible.name: actionLabel.text
                    onClicked: {
                        if (!scoped) query.clear()
                        root.setScope("")
                    }
                    Keys.onReturnPressed: click()
                    background: Rectangle {
                        radius: root.tokens.radiusControl
                        color: retry.hovered ? root.tokens.surface2 : root.tokens.primaryTint
                        border.color: retry.visualFocus ? root.tokens.primaryInk : "transparent"
                        border.width: 2
                    }
                    contentItem: Text {
                        id: actionLabel
                        text: retry.scoped ? root.host.tr("Искать везде", "Search all")
                                           : root.host.tr("Очистить запрос", "Clear search")
                        color: root.tokens.primaryInk
                        font.family: root.tokens.text
                        font.pixelSize: Math.round(11.5 * root.host.textScale)
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                    }
                }
            }
        }
        Rectangle { Layout.fillWidth: true; height: 1; color: root.tokens.line }
        RowLayout {
            id: footer
            Layout.fillWidth: true
            spacing: 12
            Text {
                id: status
                objectName: "navigationStatus"
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: root.failure || (root.noSelection
                    ? root.host.tr("Выберите другой результат или уточните запрос.", "Choose another result or refine the search.")
                    : !root.rows.length ? root.host.tr("Измените запрос или фильтр.", "Try another query or filter.")
                    : root.host.tr("↑ ↓  Выбор      PgUp / PgDn  Страница      Enter  Открыть",
                                   "↑ ↓  Select      PgUp / PgDn  Page      Enter  Open"))
                color: root.failure || root.noSelection ? root.tokens.amberInk : root.tokens.ink2
                font.family: root.tokens.text
                font.pixelSize: Math.round(11 * root.host.textScale)
            }
            Text {
                text: root.scopeHint
                color: root.tokens.ink2
                font.family: root.tokens.text
                font.pixelSize: Math.round(11 * root.host.textScale)
            }
        }
    }
}
