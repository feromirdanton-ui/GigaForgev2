import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "Synapse.js" as Synapse
import "photonic/tempo.js" as Tempo

Popup {
    id: root
    objectName: "synapseDock"
    property bool initialized: false
    Component.onCompleted: initialized = true
    property var host
    property int section: 0
    property string profileId: "general"
    property var selectionSnapshot: null
    property string actionId: "explain"
    property string feedback: ""
    property string selectedSource: ""
    property bool openLibraryOnClose: false
    property bool openOpusOnClose: false
    onClosed: { if (openOpusOnClose) { openOpusOnClose=false; Qt.callLater(function(){host.openOpus()}) } else if (openLibraryOnClose) { openLibraryOnClose=false; Qt.callLater(function(){host.openCognitio()}) } }
    readonly property bool en: host.lang === "en"
    readonly property var sources: visible ? Synapse.contextRows(bridge.files, bridge.researchLibrary, search.text, savedOnly.checked ? "saved" : "all", bridge.openPath) : ({rows:[],total:0})
    readonly property var links: visible ? Synapse.knowledge(selectedSource, bridge.researchLibrary, bridge.researchTopics) : ({topics:[],related:[],note:""})
    readonly property var observation: visible && section === 2 ? (bridge.synapseObservation.known ? bridge.synapseObservation : Synapse.observatory(bridge.events,bridge.running)) : ({known:false,rows:[],plan:[],counts:{step:0,tool:0,error:0}})
    readonly property var evidence: observation.report ? Tempo.evidence(observation.report) : null
    function tr(ru,enText) { return en ? enText : ru }
    function show(tab,snapshot) {
        section = tab
        feedback = ""
        if (snapshot) {
            selectionSnapshot = snapshot
            actionId = "explain"
            if (!preview.text.trim()) preview.text = Synapse.selectionDraft(actionId,selectionSnapshot,en)
            else feedback = tr("Новый снимок готов. Прежний черновик сохранён; нажмите «Сформировать», чтобы заменить его.","New snapshot ready. Previous draft preserved; select Generate to replace it.")
        }
        open()
    }
    function reset() {
        selectionSnapshot = null; selectedSource = ""; feedback = ""
        objective.clear(); deliverable.clear(); constraints.clear(); checks.clear(); preview.clear(); search.clear()
        profileId = "general"
    }
    function stage(path) {
        if (bridge.running) return
        if (bridge.attachProjectContext(path)) feedback = tr("Подготовлено: ","Staged: ")+path
        else feedback = bridge.statusText
    }
    function openSource(path) { close(); host.openProjectFile(path) }
    function showTopic(id) { close(); host.openSynapseTopic(id) }
    function useDraft() {
        if (bridge.running || !preview.text.trim()) return
        host.appendSynapseDraft(preview.text)
        reset(); close()
    }
    Overlay.modal: Rectangle { color: "#B0000812" }
    parent: Overlay.overlay
    anchors.centerIn: parent
    width: Math.min(880,parent.width-48)
    height: Math.min(690,parent.height-40)
    padding: 18
    font.family: theme.text
    font.pixelSize: Math.round(13 * Math.min(host.textScale,1.3))
    palette.window: theme.plate
    palette.base: theme.surface2
    palette.text: theme.ink
    palette.windowText: theme.ink
    palette.button: theme.surface2
    palette.buttonText: theme.ink
    palette.highlight: theme.primaryDeep
    palette.highlightedText: theme.ink
    modal: true
    focus: true
    closePolicy: Popup.CloseOnEscape
    onOpened: { if(section===0) search.forceActiveFocus(); else if(section===1) { if(selectionSnapshot) preview.forceActiveFocus(); else objective.forceActiveFocus() } }
    ThemeTokens { id: theme; themeName: bridge.appearanceTheme; light: bridge.isLightTheme; compact: bridge.density === "compact" }
    background: Rectangle { radius: theme.radius; color: Qt.rgba(theme.rail.r,theme.rail.g,theme.rail.b,0.98); border.color: theme.lineStrong }
    contentItem: ColumnLayout {
        spacing: 10
        RowLayout {
            Layout.fillWidth: true
            ColumnLayout {
                Layout.fillWidth: true; spacing: 3
                Label { text: "S Y N A P S E"; color: theme.primaryDeep; font.pixelSize: 13; font.bold: true }
                Label { text: root.tr("Контекст · постановка · наблюдение · знания","Context · composition · observatory · knowledge"); color: theme.ink2; font.pixelSize: 12; wrapMode: Text.Wrap; Layout.fillWidth: true }
            }
            Button { text: "OPUS"; onClicked: {root.openOpusOnClose=true;root.close()} }
            Button { text: root.tr("Сессии","Sessions"); onClicked: {root.openLibraryOnClose=true;root.close()} }
            Button { text: root.tr("Закрыть","Close"); onClicked: root.close() }
        }
        RowLayout {
            Layout.fillWidth: true; spacing: 4
            Repeater {
                model: [root.tr("Контекст","Context"),root.tr("Постановка","Compose"),root.tr("Наблюдение","Observe"),root.tr("Знания","Knowledge")]
                delegate: Button { required property int index; required property string modelData; Layout.fillWidth: true; text: modelData; checkable: true; checked: root.section===index; onClicked: root.section=index }
            }
        }
        StackLayout {
            Layout.fillWidth: true; Layout.fillHeight: true; currentIndex: root.section
            // Context: the bridge is the single source of truth for attachments.
            ColumnLayout {
                spacing: 7
                Label { text: root.tr("Подготовленные вложения: ","Staged attachments: ")+bridge.attachments.length+" / "+bridge.attachmentLimit; color: theme.ink; font.bold: true }
                Label { Layout.fillWidth: true; text: root.tr("При отправке используется версия на диске. Для поддерживаемых текстовых файлов до ","Submission uses the disk version. For supported text files up to ")+(bridge.attachmentPolicy.bytes/1024)+root.tr(" КиБ: до "," KiB: up to ")+bridge.attachmentPolicy.perFile+root.tr(" символов на файл, "," characters per file, ")+bridge.attachmentPolicy.total+root.tr(" суммарно (без учёта служебных ссылок и diff). Для других форматов передаются метаданные имени файла."," total (excluding reference metadata and diffs). Other formats provide file-name metadata."); color: theme.ink2; wrapMode: Text.Wrap; font.pixelSize: 12 }
                AttachmentChips { Layout.fillWidth: true; Layout.preferredHeight: 28; visible: bridge.attachments.length>0; attachments: bridge.attachments; language: host.lang; enabled: !bridge.running; onRemoveRequested: function(path) { bridge.removeAttachment(path) } }
                RowLayout {
                    Layout.fillWidth: true
                    TextField { id: search; Layout.fillWidth: true; placeholderText: root.tr("Фильтр файлов и заметок…","Filter files and notes…"); selectByMouse: true }
                    CheckBox { id: savedOnly; text: root.tr("Источники","Sources") }
                    Button { text: root.tr("Другой файл…","Other file…"); enabled: !bridge.running && bridge.attachments.length<bridge.attachmentLimit; onClicked: { root.close(); host.openExternalAttachment() } }
                }
                Label { text: root.sources.rows.length+" / "+root.sources.total+root.tr(" · локальный индекс"," · local index"); color: theme.ink3 }
                ListView {
                    id: contextList; Layout.fillWidth: true; Layout.fillHeight: true; clip: true; spacing: 3; model: root.sources.rows
                    ScrollBar.vertical: ScrollBar {}
                    delegate: Rectangle {
                        required property var modelData
                        width: contextList.width; height: 54; radius: theme.radiusControl; color: theme.surface2
                        RowLayout {
                            anchors.fill: parent; anchors.margins: 6; spacing: 5
                            ColumnLayout {
                                Layout.fillWidth: true; spacing: 2
                                Label { text: modelData.name; textFormat: Text.PlainText; color: theme.ink; elide: Text.ElideRight; Layout.fillWidth: true }
                                Label { text: modelData.path+(modelData.saved?root.tr(" · источник"," · source"):"")+(modelData.current && host.synapseEditorDirty?root.tr(" · версия на диске"," · disk version"):""); textFormat: Text.PlainText; color: theme.ink3; elide: Text.ElideMiddle; Layout.fillWidth: true; font.pixelSize: 11 }
                            }
                            Button { text: root.tr("Открыть","Open"); onClicked: root.openSource(modelData.path) }
                            Button {
                                readonly property bool included: Synapse.staged(bridge.attachments,modelData.path)
                                text: included?root.tr("Добавлено","Staged"):root.tr("Добавить","Add")
                                enabled: !bridge.running && !included && bridge.attachments.length<bridge.attachmentLimit
                                onClicked: root.stage(modelData.path)
                            }
                        }
                    }
                }
                Label { visible: root.sources.total===0; text: root.tr("Нет совпадений в доступном индексе.","No matches in the available index."); color: theme.ink2 }
            }
            // Profiles only compose drafts; they never change runtime permissions.
            ColumnLayout {
                spacing: 7
                RowLayout {
                    Layout.fillWidth: true
                    Label { text: root.tr("Профиль задачи","Task profile"); color: theme.ink }
                    ComboBox { id: profile; Layout.fillWidth: true; model: Synapse.profiles.map(function(p){return root.en?p.en:p.ru}); currentIndex: Math.max(0,Synapse.profiles.findIndex(function(p){return p.id===root.profileId})); onActivated: function(i){root.profileId=Synapse.profiles[i].id} }
                    Button { text: root.tr("Открыть пространство","Open workspace"); onClicked: {root.close();host.openSynapseWorkspace(root.profileId)} }
                }
                Label { Layout.fillWidth: true; text: root.tr("Шаблон черновика, не режим выполнения. Текущий режим: ","Draft template, not execution mode. Current mode: ")+bridge.mode; wrapMode: Text.Wrap; color: theme.ink2; font.pixelSize: 11 }
                RowLayout {
                    Layout.fillWidth: true; visible: root.selectionSnapshot!==null
                    Label { Layout.fillWidth: true; text: root.selectionSnapshot ? (root.selectionSnapshot.kind==="answer"?root.tr("Цитата ответа","Answer excerpt"):root.selectionSnapshot.path+":"+root.selectionSnapshot.startLine+"–"+root.selectionSnapshot.endLine) : ""; textFormat: Text.PlainText; elide: Text.ElideMiddle; color: theme.ink2 }
                    ComboBox { model: Synapse.actions.map(function(a){return root.en?a.en:a.ru}); currentIndex: Math.max(0,Synapse.actions.findIndex(function(a){return a.id===root.actionId})); onActivated: function(i){root.actionId=Synapse.actions[i].id} }
                    Button { text: root.tr("Сформировать","Generate"); onClicked: preview.text=Synapse.selectionDraft(root.actionId,root.selectionSnapshot,root.en) }
                    Button { text: root.tr("Убрать снимок","Clear snapshot"); onClicked: root.selectionSnapshot=null }
                }
                GridLayout {
                    Layout.fillWidth: true; columns: 2; columnSpacing: 8; rowSpacing: 3
                    ColumnLayout { Layout.fillWidth: true; Layout.minimumWidth: 0; spacing: 2
                        Label { text: root.tr("Цель","Objective"); color: theme.ink2; font.pixelSize: 11 }
                        TextField { id: objective; Layout.fillWidth: true; Layout.minimumWidth: 0; maximumLength: 6000; placeholderText: root.en?Synapse.profiles[Math.max(0,profile.currentIndex)].enHint:Synapse.profiles[Math.max(0,profile.currentIndex)].ruHint; selectByMouse: true; Accessible.name: root.tr("Цель","Objective") }
                    }
                    ColumnLayout { Layout.fillWidth: true; Layout.minimumWidth: 0; spacing: 2
                        Label { text: root.tr("Результат","Deliverable"); color: theme.ink2; font.pixelSize: 11 }
                        TextField { id: deliverable; Layout.fillWidth: true; Layout.minimumWidth: 0; maximumLength: 3000; placeholderText: root.tr("Ожидаемый результат","Expected deliverable"); selectByMouse: true; Accessible.name: root.tr("Результат","Deliverable") }
                    }
                    ColumnLayout { Layout.fillWidth: true; Layout.minimumWidth: 0; spacing: 2
                        Label { text: root.tr("Ограничения","Constraints"); color: theme.ink2; font.pixelSize: 11 }
                        TextField { id: constraints; Layout.fillWidth: true; Layout.minimumWidth: 0; maximumLength: 3000; placeholderText: root.tr("Ограничения и требования","Constraints and requirements"); selectByMouse: true; Accessible.name: root.tr("Ограничения","Constraints") }
                    }
                    ColumnLayout { Layout.fillWidth: true; Layout.minimumWidth: 0; spacing: 2
                        Label { text: root.tr("Критерии приёмки","Acceptance criteria"); color: theme.ink2; font.pixelSize: 11 }
                        TextField { id: checks; Layout.fillWidth: true; Layout.minimumWidth: 0; maximumLength: 3000; placeholderText: root.tr("Как проверить результат","Acceptance criteria"); selectByMouse: true; Accessible.name: root.tr("Критерии приёмки","Acceptance criteria") }
                    }
                }
                Button { text: root.tr("Собрать черновик","Compose draft"); enabled: objective.text.trim().length>0; onClicked: preview.text=Synapse.structured(root.profileId,objective.text,deliverable.text,constraints.text,checks.text,root.en) }
                Label { text: root.tr("Редактируемое представление · ничего не отправлено","Editable preview · nothing submitted"); color: theme.ink2 }
                ScrollView {
                    Layout.fillWidth: true; Layout.fillHeight: true; clip: true
                    TextArea { id: preview; wrapMode: TextEdit.Wrap; textFormat: TextEdit.PlainText; selectByMouse: true; color: theme.ink; placeholderText: root.tr("Черновик команды…","Command draft…") }
                }
                RowLayout {
                    Layout.fillWidth: true
                    Label { Layout.fillWidth: true; text: root.tr("Добавляет к тексту задачи. До отправки или очистки смена чата и проекта заблокирована.","Appends to composer. Chat and project switching is locked until submission or clearing."); color: theme.ink3; wrapMode: Text.Wrap; font.pixelSize: 11 }
                    Button { text: root.tr("Очистить","Clear"); onClicked: root.reset() }
                    Button { text: root.tr("В редактор задачи","Add to composer"); enabled: !bridge.running && preview.text.trim().length>0; onClicked: root.useDraft() }
                }
            }
            ColumnLayout {
                spacing: 8
                Label { Layout.fillWidth: true; text: bridge.running?root.tr("Выполняется задача","Run active"):root.tr("Нет активного запуска","No active run"); color: theme.primaryDeep; font.bold: true }
                Label { Layout.fillWidth: true; text: root.observation.known?root.observation.task:root.tr("Начало задачи отсутствует в доступном журнале. Атрибуция событий невозможна.","Task boundary is missing from the available log. Events cannot be attributed safely."); textFormat: Text.PlainText; wrapMode: Text.Wrap; color: theme.ink; maximumLineCount: 3; elide: Text.ElideRight }
                Label { visible: root.observation.known; text: root.tr("Этапы / инструменты / ошибки: ","Steps / tools / errors: ")+root.observation.counts.step+" / "+root.observation.counts.tool+" / "+root.observation.counts.error; color: theme.ink2 }
                Label { Layout.fillWidth: true; visible: !!root.evidence; text: root.evidence?root.tr("Проверка: ","Verification: ")+root.evidence.verification+root.tr(" · публикация: "," · publication: ")+root.evidence.publication+" · "+root.evidence.total+root.tr(" проверок"," checks"):""; wrapMode: Text.Wrap; color: theme.ink2 }
                ComboBox { visible: root.observation.plan.length>0; Layout.fillWidth: true; model: root.observation.plan; currentIndex: -1; displayText: currentIndex<0?root.tr("Сообщённый план · ","Reported plan · ")+root.observation.plan.length:currentText }
                ListView {
                    id: eventsList; Layout.fillWidth: true; Layout.fillHeight: true; clip: true; spacing: 4; model: root.observation.rows
                    ScrollBar.vertical: ScrollBar {}
                    delegate: Rectangle {
                        required property var modelData; width: eventsList.width; height: 58; radius: theme.radiusControl; color: theme.surface2
                        ColumnLayout { anchors.fill: parent; anchors.margins: 7; spacing: 3
                            Label { Layout.fillWidth: true; text: modelData.title; textFormat: Text.PlainText; elide: Text.ElideRight; color: modelData.kind==="error"?theme.fail:theme.ink; font.bold: true }
                            Label { Layout.fillWidth: true; text: modelData.detail; textFormat: Text.PlainText; elide: Text.ElideRight; color: theme.ink3 }
                        }
                    }
                }
                Button { text: root.tr("Полная оркестрация","Full orchestration"); onClicked: {root.close();host.navigateTo("orchestrate",false)} }
                Label { text: root.observation.live?root.tr("Счётчики всего живого запуска · последние 40 событий","Whole live run counts · latest 40 events"):root.tr("События доступного журнала · не процент выполнения","Available history events · not completion percentage"); color: theme.ink3; font.pixelSize: 11 }
            }
            ColumnLayout {
                spacing: 8
                Label { Layout.fillWidth: true; text: root.tr("Связи из сохранённых исследований и заметок. Не построение новых связей ИИ.","Links from saved research and notes. No inferred AI relationships."); color: theme.ink2; wrapMode: Text.Wrap }
                ComboBox { id: sourceChoice; Layout.fillWidth: true; Layout.minimumWidth: 0; Layout.preferredWidth: 0; model: bridge.researchLibrary; textRole: "path"; currentIndex: bridge.researchLibrary.findIndex(function(r){return r.path===root.selectedSource}); onActivated: function(i){root.selectedSource=bridge.researchLibrary[i].path} }
                Label { visible: !root.selectedSource; text: root.tr("Выберите сохранённый источник.","Select a saved source."); color: theme.ink3 }
                RowLayout { visible: !!root.selectedSource; Layout.fillWidth: true
                    Button { text: root.tr("Открыть источник","Open source"); onClicked: root.openSource(root.selectedSource) }
                    Button { text: root.tr("В контекст","Stage source"); enabled: !bridge.running && bridge.attachments.length<bridge.attachmentLimit && !Synapse.staged(bridge.attachments,root.selectedSource); onClicked: root.stage(root.selectedSource) }
                }
                ScrollView { id: knowledgeScroll; Layout.fillWidth: true; Layout.fillHeight: true; clip: true
                    ColumnLayout { width: knowledgeScroll.availableWidth; spacing: 6
                        CognitioGraph {
                            id: knowledgeGraph
                            Layout.fillWidth: true; Layout.preferredHeight: 208
                            visible: !!root.selectedSource
                            source: root.selectedSource; links: root.links; en: root.en
                            onFileRequested: function(path) { root.openSource(path) }
                            onTopicRequested: function(id) { root.showTopic(id) }
                        }
                        Label { Layout.fillWidth: true; visible: knowledgeGraph.visible && knowledgeGraph.hiddenCount>0; color: theme.ink2; font.pixelSize: 11; text: root.tr("Дополнительные связи в списке: ","Additional links in list: ")+knowledgeGraph.hiddenCount }
                        Label { Layout.fillWidth: true; text: root.links.note; textFormat: Text.PlainText; wrapMode: Text.Wrap; color: theme.ink2; visible: !!root.links.note }
                        Label { text: root.tr("Темы исследования","Research topics")+" · "+root.links.topics.length; color: theme.ink; font.bold: true }
                        Repeater { model: root.links.topics; delegate: Button { required property var modelData; Layout.fillWidth: true; text: modelData.query; onClicked: root.showTopic(modelData.id) } }
                        Label { text: root.tr("Связанные файлы","Related files")+" · "+root.links.related.length; color: theme.ink; font.bold: true }
                        Repeater { model: root.links.related; delegate: RowLayout { required property string modelData; Layout.fillWidth: true
                            Label { Layout.fillWidth: true; text: modelData; textFormat: Text.PlainText; elide: Text.ElideMiddle; color: theme.ink2 }
                            Button { text: root.tr("Открыть","Open"); onClicked: root.openSource(modelData) }
                            Button { text: root.tr("Добавить","Add"); enabled: !bridge.running && bridge.attachments.length<bridge.attachmentLimit && !Synapse.staged(bridge.attachments,modelData); onClicked: root.stage(modelData) }
                        } }
                    }
                }
            }
        }
        Label { Layout.fillWidth: true; text: root.feedback || (bridge.running?root.tr("Изменение контекста и черновика заблокировано до завершения запуска.","Context and composer changes are locked during a run."):root.tr("Локальные данные · никакой автоматической отправки","Local data · no automatic submission")); textFormat: Text.PlainText; wrapMode: Text.Wrap; color: theme.ink2; font.pixelSize: 11 }
    }
}
