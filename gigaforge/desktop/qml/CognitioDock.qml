import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Popup {
    id: root
    property var host
    property var entries: []
    property string errorText: ""
    property string selectedId: ""
    property string kindFilter: "all"
    readonly property var visibleEntries: entries.filter(function(r) {
        return (kindFilter === "all" || r.kind === kindFilter) &&
               (!search.text.trim() || (r.title + " " + r.kind + " " + r.file).toLowerCase().indexOf(search.text.trim().toLowerCase()) >= 0)
    })
    readonly property var selected: entries.find(function(r) { return r.id === selectedId }) || null
    readonly property bool en: host.lang === "en"
    function tr(ru,enText) { return en ? enText : ru }
    function kindName(k) { return k === "draft" ? tr("Черновик","Draft") : k === "template" ? tr("Шаблон","Template") : tr("Закладка","Bookmark") }
    function reload() {
        const result = bridge.cognitioList()
        entries = result.items || []
        errorText = result.ok ? "" : result.error
        if (!entries.some(function(r){return r.id === selectedId})) selectedId = ""
    }
    function show() { selectedId = ""; kindFilter = "all"; search.text = ""; nameField.text = ""; reload(); open() }
    function saveItem(release) {
        const result = host.saveCognitioItem(saveKind.currentValue, nameField.text, release)
        if (!result.ok) { errorText = result.error; return }
        nameField.clear(); reload()
        if (entries.length) selectedId = entries[0].id
    }
    function restoreItem() {
        if (!selected) return
        const result = host.restoreCognitioItem(selected.id)
        if (!result.ok) errorText = result.error
        else close()
    }
    parent: Overlay.overlay
    anchors.centerIn: parent
    width: Math.min(880,parent.width-40)
    height: Math.min(650,parent.height-40)
    padding: 18
    modal: true
    focus: true
    closePolicy: Popup.CloseOnEscape
    onOpened: search.forceActiveFocus()
    Overlay.modal: Rectangle { color: "#B0000812" }
    ThemeTokens { id: theme; themeName: bridge.appearanceTheme; light: bridge.isLightTheme; compact: bridge.density === "compact" }
    palette.window: theme.plate
    palette.base: theme.surface2
    palette.text: theme.ink
    palette.windowText: theme.ink
    palette.button: theme.surface2
    palette.buttonText: theme.ink
    palette.highlight: theme.primaryDeep
    background: Rectangle { radius: theme.radius; color: theme.rail; border.color: theme.lineStrong }
    contentItem: ColumnLayout {
        spacing: 10
        RowLayout {
            Layout.fillWidth: true
            ColumnLayout {
                Layout.fillWidth: true; spacing: 3
                Label { text: "C O G N I T I O"; color: theme.primaryDeep; font.bold: true; font.pixelSize: 14 }
                Label { Layout.fillWidth: true; wrapMode: Text.Wrap; text: root.tr("Библиотека рабочих сессий · ","Workspace library · ")+bridge.projectName; textFormat: Text.PlainText; color: theme.ink2 }
            }
            Button { text: root.tr("Закрыть","Close"); onClicked: root.close() }
        }
        Label { Layout.fillWidth: true; wrapMode: Text.Wrap; color: theme.ink2; font.pixelSize: 12; text: root.tr("Сохранение только по вашей команде. Черновики и шаблоны хранят текст локально без шифрования; не сохраняйте секреты. Вложения — только ссылки на файлы проекта, не их копии.","Explicit saves only. Drafts and templates store unencrypted text locally; do not save secrets. Attachments are project file references, not copies.") }
        RowLayout {
            Layout.fillWidth: true
            ComboBox { id: saveKind; textRole: "label"; valueRole: "key"; model: [{key:"draft",label:root.kindName("draft")},{key:"template",label:root.kindName("template")},{key:"bookmark",label:root.kindName("bookmark")}] }
            TextField { id: nameField; Layout.fillWidth: true; maximumLength: 100; placeholderText: root.tr("Название нового элемента…","Name new item…") }
            Button { text: root.tr("Сохранить","Save"); enabled: !bridge.running && root.entries.length<48 && !!nameField.text.trim(); onClicked: root.saveItem(false) }
        }
        RowLayout {
            Layout.fillWidth: true
            Label { Layout.fillWidth: true; color: theme.ink2; wrapMode: Text.Wrap; font.pixelSize: 11; text: root.tr("Черновик можно сохранить и освободить рабочее поле для другой задачи.","Save and release a draft to free the composer for another task.") }
            Button { visible: saveKind.currentValue === "draft"; text: root.tr("Сохранить и освободить","Save & release"); enabled: !bridge.running && root.entries.length<48 && !!nameField.text.trim(); onClicked: root.saveItem(true) }
        }
        RowLayout {
            Layout.fillWidth: true
            TextField { id: search; Layout.fillWidth: true; placeholderText: root.tr("Найти сохранённое…","Find saved work…") }
            ComboBox { textRole: "label"; valueRole: "key"; model: [{key:"all",label:root.tr("Все","All")},{key:"draft",label:root.kindName("draft")},{key:"template",label:root.kindName("template")},{key:"bookmark",label:root.kindName("bookmark")}]; onActivated: root.kindFilter=currentValue; currentIndex: ["all","draft","template","bookmark"].indexOf(root.kindFilter) }
            Label { text: root.visibleEntries.length+" / "+root.entries.length+" · 48"; color: theme.ink3 }
        }
        RowLayout {
            Layout.fillWidth: true; Layout.fillHeight: true; spacing: 10
            ListView {
                id: libraryList; Layout.fillWidth: true; Layout.fillHeight: true; Layout.preferredWidth: 340; clip: true; spacing: 4; model: root.visibleEntries
                ScrollBar.vertical: ScrollBar {}
                delegate: ItemDelegate {
                    id: savedRow
                    required property var modelData
                    width: libraryList.width; height: 62; highlighted: root.selectedId === modelData.id
                    onClicked: {root.selectedId=modelData.id;root.errorText=""}
                    background: Rectangle { radius: theme.radiusControl; color: savedRow.highlighted ? theme.surface2 : theme.plate; border.color: savedRow.highlighted ? theme.primaryDeep : theme.lineStrong }
                    contentItem: ColumnLayout {
                        spacing: 3
                        Label { Layout.fillWidth: true; text: modelData.title; textFormat: Text.PlainText; color: theme.ink; elide: Text.ElideRight; font.bold: true }
                        Label { Layout.fillWidth: true; text: root.kindName(modelData.kind)+" · "+modelData.created.slice(0,10)+ (modelData.kind === "draft" ? " · "+modelData.attachments.length+root.tr(" влож."," files") : ""); color: theme.ink2; elide: Text.ElideRight; font.pixelSize: 11 }
                    }
                }
            }
            ColumnLayout {
                Layout.fillWidth: true; Layout.fillHeight: true; Layout.preferredWidth: 410; spacing: 7
                Label { Layout.fillWidth: true; text: root.selected ? root.selected.title : root.tr("Выберите элемент","Select an item"); textFormat: Text.PlainText; wrapMode: Text.Wrap; color: theme.ink; font.bold: true; font.pixelSize: 17 }
                Label { Layout.fillWidth: true; wrapMode: Text.Wrap; textFormat: Text.PlainText; color: theme.ink2; text: !root.selected ? root.tr("Черновик сохраняет текст и подготовленный контекст. Шаблон — только текст. Закладка — раздел, фокус и открытый файл.","Drafts retain text and staged context. Templates retain text only. Bookmarks retain the page, focus and open file.") : root.kindName(root.selected.kind)+" · "+root.selected.page+(root.selected.kind==="draft" ? " · "+(root.selected.chat===bridge.activeSessionId?root.tr("Текущий чат","Current chat"):root.tr("Другой чат","Other chat")) : "") }
                RowLayout {
                    Layout.fillWidth: true
                    visible: !!root.selected && root.selected.kind==="draft" && root.selected.chat!==bridge.activeSessionId
                    Label { Layout.fillWidth: true; textFormat: Text.PlainText; elide: Text.ElideRight; color: theme.ink2; text: {
                        if (!root.selected || !root.selected.chat) return root.tr("Новый разговор","New conversation")
                        const chat=bridge.chatSessions.find(function(r){return r.id===root.selected.chat})
                        return chat ? chat.title : root.selected.chat
                    } }
                    Button { text: root.tr("Открыть чат","Open chat"); enabled: !bridge.running && !bridge.attachments.length && !bridge.synapseDraftPending && !bridge.floatingDraftPending; onClicked: {
                        const result=host.openCognitioChat(root.selected.chat)
                        root.errorText=result.ok?"":result.error
                    } }
                }
                ScrollView {
                    Layout.fillWidth: true; Layout.fillHeight: true; clip: true
                    TextArea { readOnly: true; selectByMouse: true; wrapMode: TextEdit.Wrap; textFormat: TextEdit.PlainText; color: theme.ink; text: !root.selected ? "" : (root.selected.kind==="bookmark" ? (root.selected.file || root.selected.page) : root.selected.text + (root.selected.attachments.length ? "\n\n"+root.tr("Файлы:","Files:")+"\n"+root.selected.attachments.join("\n") : "")); background: Rectangle { color: theme.surface2; radius: theme.radiusControl } }
                }
                RowLayout {
                    Layout.fillWidth: true
                    Button { text: root.tr("Удалить…","Delete…"); enabled: !!root.selected; onClicked: { deleteDialog.itemId=root.selectedId; deleteDialog.open() } }
                    Item { Layout.fillWidth: true }
                    Button { text: root.selected && root.selected.kind==="bookmark" ? root.tr("Перейти","Go to") : root.tr("Восстановить","Restore"); enabled: !!root.selected && !bridge.running && (root.selected.kind!=="draft" || root.selected.chat===bridge.activeSessionId); onClicked: root.restoreItem() }
                }
            }
        }
        Label { Layout.fillWidth: true; wrapMode: Text.Wrap; textFormat: Text.PlainText; color: theme.ink2; text: root.errorText || root.tr("Восстановление не отправляет задачу, не меняет режим или разрешения и не заменяет открытый черновик.","Restore does not submit a task, change mode or permissions, or replace a staged draft.") }
    }
    Dialog {
        id: deleteDialog; property string itemId: ""; title: root.tr("Удалить сохранённый элемент?","Delete saved item?"); modal: true; anchors.centerIn: parent; standardButtons: Dialog.Yes | Dialog.No
        onAccepted: { const result=bridge.cognitioDelete(itemId); if(result.ok) root.reload(); else root.errorText=result.error }
    }
}
