import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "Intellectus.js" as Intellectus

Pane {
    id: root
    padding: 0
    background: Rectangle { radius:theme.radius; color:theme.rail; border.color:theme.lineSoft }
    objectName: "intellectusPage"
    property var host
    font.family:theme.text
    font.pixelSize:Math.round(13 * (host.textScale || 1))
    property var dataModel: ({tasks:[],artifacts:[],sessions:[],runs:[],recommendations:[],errors:{},timeline:{rows:[],total:0,invalid:0,partial:true}})
    property bool initialized: false
    Component.onCompleted: { initialized=true; if(visible)refresh() }
    property bool loaded: false
    property int section: 0
    readonly property var sectionNames: [tr("Обзор","Overview"),tr("Материалы","Materials"),tr("Сессии","Sessions"),tr("Процесс","Workflow"),tr("Знания","Insights"),tr("Холст","Canvas")]
    function selectSection(index) { if(section!==index){bridge.cancelIntellectusPreview();preview=({})};section=index;feedback="" }
    property bool workflowGraph: false
    property bool workflowFocus: false
    property bool editingLinks: false
    property var linkDraft: []
    property var linkImpact: ({})
    property int linkRevision: -1
    property string linkProject: ""
    property string linkMission: ""
    function beginLinks() {
        if(!mission || bridge.running || dataModel.boardRevision === undefined) return
        linkRevision=dataModel.boardRevision; linkProject=dataModel.boardProject; linkMission=mission.id
        linkDraft=mission.deps.slice(); editingLinks=true; previewLinks()
    }
    function cancelLinks() { editingLinks=false; linkDraft=[]; linkImpact=({}); linkRevision=-1; linkProject=""; linkMission="" }
    function linkPayload() { return {project:linkProject,id:linkMission,deps:linkDraft} }
    function previewLinks() { linkImpact=bridge.opusDependencyPreview(linkRevision,linkPayload()) }
    function toggleLink(id,checked) {
        linkDraft=checked?linkDraft.concat([id]):linkDraft.filter(x=>x!==id)
        previewLinks()
    }
    function saveLinks() {
        if(!editingLinks || !linkImpact.ok || !(linkImpact.added+linkImpact.removed) || bridge.running) return
        const r=bridge.opusDependencySave(linkRevision,linkPayload())
        if(!r.ok) { linkImpact=r; return }
        cancelLinks(); refresh(); feedback=tr("Связи сохранены","Dependencies saved")
    }
    onSectionChanged: if(section!==3) cancelLinks()
    onSelectedMissionChanged: if(editingLinks && selectedMission!==linkMission) cancelLinks()
    property string selectedMission: ""
    property string selectedSession: ""
    property string selectedMaterial: ""
    property var preview: ({})
    property string feedback: ""
    readonly property bool en: host.lang === "en"
    readonly property var summary: Intellectus.summary(dataModel)
    readonly property var mission: dataModel.tasks.find(t=>t.id===selectedMission) || null
    readonly property var session: dataModel.sessions.find(s=>s.id===selectedSession) || null
    readonly property var materials: visible && section===1 ? Intellectus.materials(bridge.files,bridge.researchLibrary,dataModel.artifacts,bridge.attachments,bridge.openPath,materialQuery.text,selectedMission,mission?mission.title:"",80) : ({rows:[],total:0})
    function tr(ru,enText) { return en?enText:ru }
    function count(value) { return value===null ? "—" : String(value) }
    function reset() {
        dataModel=({tasks:[],artifacts:[],sessions:[],runs:[],recommendations:[],errors:{},timeline:{rows:[],total:0,invalid:0,partial:true}})
        cancelLinks(); bridge.cancelIntellectusPreview(); loaded=false; section=0; workflowGraph=false; workflowFocus=false; selectedMission=""; selectedSession=""; selectedMaterial=""; preview=({}); feedback=""; materialQuery.clear(); sapientiaPage.reset(); canvasPage.reset()
    }
    function refresh() {
        if(!initialized||!visible) return
        dataModel=bridge.intellectusView(); loaded=true; lastRunning=bridge.running
        if(editingLinks) previewLinks()
        if(!mission) selectedMission=dataModel.recommendations.length?dataModel.recommendations[0]:(dataModel.tasks.length?dataModel.tasks[0].id:"")
        if(!session) selectedSession=dataModel.sessions.length?dataModel.sessions[0].id:""
    }
    function openSession(id) { section=2; refresh(); selectedSession=id; feedback=session?"":tr("Сессия недоступна","Session unavailable") }
    function openMission(id) { section=3; refresh(); selectedMission=id; feedback=mission?"":tr("Миссия недоступна","Mission unavailable") }
    function pickMaterial(path) { bridge.cancelIntellectusPreview(); selectedMaterial=path; preview=({}); feedback="" }
    function showPreview() {
        preview=({})
        feedback=bridge.requestIntellectusPreview(selectedMaterial)?tr("Чтение локального файла…","Reading local file…"):tr("Предпросмотр уже выполняется","Preview in progress")
    }
    function pin(kind,id,title) { feedback=host.pinIntellectus(kind,id,title)?tr("Закреплено на панели вкладок","Pinned to workspace tabs"):tr("Не удалось закрепить. Проверьте лимит вкладок и статус записи.","Could not pin. Check the tab limit and save status.") }
    function toCanvas(kind,id,title) {
        if(canvasPage.addReference(kind,id,title)) { bridge.cancelIntellectusPreview(); preview=({}); section=5; feedback="" }
        else feedback=canvasPage.notice
    }
    function actionLabel(a) {
        switch(a.kind) {
        case "running": return tr("Наблюдать исполнение","Observe execution")
        case "unconfirmed": return tr("Уточнить исход запуска","Inspect unconfirmed run")
        case "review": return tr("Проверить результат","Review result")
        case "revision": return tr("Изучить замечания","Inspect requested changes")
        case "accepted": return tr("Последний запуск принят · проверить плановый статус","Latest run accepted · inspect plan status")
        default: return tr("Доступна по плану","Available in plan")+(a.unlocks?tr(" · единственная предпосылка для "," · sole prerequisite for ")+a.unlocks:"")
        }
    }
    function openAction(a) { if(a.run)host.openIntellectusRun(a.run);else openMission(a.task) }
    function missionState(t) { return t.blocked.length?tr("Ожидает предпосылок","Blocked"):t.state==="done"?tr("Завершено вручную","Marked done"):t.state==="doing"?tr("В работе · план","In progress · plan"):tr("Готово к началу","Ready") }
    function sessionKind(s) { return s.kind==="draft"?tr("Черновик","Draft"):s.kind==="template"?tr("Шаблон","Template"):tr("Закладка","Bookmark") }
    onVisibleChanged: { if(initialized) { if(visible) refresh(); else { cancelLinks(); bridge.cancelIntellectusPreview(); preview=({}); feedback="" } } }
    // Read local stores on entry, explicit refresh, and actual run-state changes;
    // never on every token/event or while hidden.
    Connections { target: bridge; function onStateChanged() { if(root.visible && root.lastRunning!==bridge.running) { root.lastRunning=bridge.running; root.refresh() } } }
    Connections { target: bridge; function onIntellectusPreviewChanged() {
        if(!root.visible || root.section!==1 || bridge.intellectusPreviewBusy) return
        const r=bridge.intellectusPreviewResult
        if(r.path!==root.selectedMaterial || !r.path) return
        root.preview=r; root.feedback=r.ok?"":r.error
    } }
    property bool lastRunning: false
    ThemeTokens { id: theme; themeName: bridge.appearanceTheme; light: bridge.isLightTheme; compact: bridge.density === "compact" }
    palette.window: theme.plate
    palette.base: theme.surface2
    palette.text: theme.ink
    palette.windowText: theme.ink
    palette.button: theme.surface2
    palette.buttonText: theme.ink
    palette.highlight: theme.primaryDeep
    palette.highlightedText: theme.ink
    component Head: Label { color: theme.ink; font.pixelSize: Math.round(16*(root.host.textScale||1)); font.bold: true; wrapMode: Text.Wrap; textFormat: Text.PlainText }
    component Sub: Label { color: theme.ink2; font.pixelSize: Math.round(12*(root.host.textScale||1)); wrapMode: Text.Wrap; textFormat: Text.PlainText }
    component Plate: Rectangle { radius: theme.radius; color: theme.surface; border.color: theme.line; implicitHeight: 56 }
    ColumnLayout {
        anchors.fill: parent; anchors.margins: 8; spacing: 9
        RowLayout {
            Layout.fillWidth: true
            ComboBox { visible:root.width<740; Layout.fillWidth:true; model:root.sectionNames; currentIndex:root.section; onActivated:index=>root.selectSection(index); Accessible.name:root.tr("Раздел рабочего пространства","Workspace section") }
            Repeater {
                model: root.width>=740?root.sectionNames:[]
                delegate: Button { required property int index; required property string modelData; Layout.fillWidth:true; Layout.minimumWidth:0; text:modelData; checkable:true; checked:root.section===index; onClicked:root.selectSection(index) }
            }
            Button { text:"↻"; Accessible.name:root.tr("Обновить данные","Refresh data"); ToolTip.visible:hovered; ToolTip.text:Accessible.name; onClicked:root.refresh() }
        }
        Sub { visible:Object.keys(root.dataModel.errors||{}).length>0; Layout.fillWidth:true; text:root.tr("Часть данных недоступна · ","Some data unavailable · ")+Object.keys(root.dataModel.errors||{}).map(k=>k+": "+root.dataModel.errors[k]).join("; "); maximumLineCount:3; elide:Text.ElideRight }
        StackLayout {
            Layout.fillWidth:true; Layout.fillHeight:true; currentIndex:root.section
            ScrollView {
                id: overviewScroll; clip:true; contentWidth:availableWidth
                ColumnLayout {
                    width:overviewScroll.availableWidth; spacing:10
                    Head { Layout.fillWidth:true; text:bridge.running?root.tr("Harness выполняет задачу","Harness is running"):root.tr("Продолжите работу с нужного места","Continue where it matters") }
                    Sub { Layout.fillWidth:true; text:root.tr("Плановые статусы, записи исполнения и ручная приёмка показаны отдельно.","Plan status, execution receipts and human review are separate.") }
                    GridLayout {
                        Layout.fillWidth:true; columns:width>=610?4:2; rowSpacing:6; columnSpacing:6
                        Repeater {
                            model:[{v:root.summary.ready,n:root.tr("Готово к началу","Ready")},{v:root.summary.doing,n:root.tr("В работе · план","In progress · plan")},{v:root.summary.blocked,n:root.tr("Ожидают","Blocked")},{v:root.summary.done,n:root.tr("Завершены вручную","Marked done")},{v:root.summary.review,n:root.tr("Ожидают приёмки","Awaiting review")},{v:root.summary.uncertain,n:root.tr("Исход неизвестен","Unconfirmed")},{v:root.summary.sessions,n:root.tr("Сессии","Saved sessions")},{v:root.summary.artifacts,n:root.tr("Артефакты","Artifacts")}]
                            delegate: Plate { required property var modelData; Layout.fillWidth:true; Layout.minimumWidth:0; Layout.preferredHeight:66
                                ColumnLayout { anchors.fill:parent; anchors.margins:8; spacing:2; Label { text:root.count(modelData.v); font.pixelSize:22; font.bold:true; color:theme.ink } Sub { Layout.fillWidth:true; text:modelData.n; maximumLineCount:2; elide:Text.ElideRight } }
                            }
                        }
                    }
                    Head { Layout.fillWidth:true; text:root.tr("Действия по контексту","Contextual actions") }
                    Button { Layout.fillWidth:true; text:bridge.running?root.tr("Наблюдать текущий запуск","Observe current run"):root.tr("Вернуться к постановке задачи","Return to composer"); onClicked:bridge.running?host.navigateTo("orchestrate",false):host.navigateTo("forge",true) }
                    Button { Layout.fillWidth:true; visible:!!bridge.openPath; text:root.tr("Открытый файл · ","Open file · ")+bridge.openPath.split('/').pop(); onClicked:host.openProjectFile(bridge.openPath) }
                    Button { Layout.fillWidth:true; text:root.tr("Контекст · ","Context · ")+bridge.attachments.length+root.tr(" вложений"," attachments"); onClicked:{root.section=1;root.refresh()} }
                    Head { Layout.fillWidth:true; text:root.tr("Следующие действия","Next actions") }
                    Sub { Layout.fillWidth:true; visible:!(root.dataModel.nextActions||[]).length; text:root.tr("Нет подтверждённых рекомендаций. Проверьте план и журнал запусков.","No grounded suggestions. Check plan and execution history.") }
                    Repeater { model:(root.dataModel.nextActions||[]).slice(0,5)
                        delegate:ItemDelegate { required property var modelData; Layout.fillWidth:true; onClicked:root.openAction(modelData)
                            contentItem:Column { spacing:3; Label { width:parent.width; text:modelData.title; color:theme.ink; textFormat:Text.PlainText; elide:Text.ElideRight; font.bold:true } Sub { width:parent.width; text:root.actionLabel(modelData); maximumLineCount:2; elide:Text.ElideRight } }
                        }
                    }
                    Button { Layout.fillWidth:true; text:root.tr("Приёмка · журнал запусков","Review · execution history"); onClicked:host.openIntellectusRun("") }
                    Sub { Layout.fillWidth:true; text:root.tr("Предложения локальные. Ничего не запускается и не прикрепляется автоматически.","Local suggestions only. Nothing is launched or attached automatically.") }
                }
            }
            ColumnLayout {
                spacing:7
                RowLayout { Layout.fillWidth:true; TextField { id:materialQuery; Layout.fillWidth:true; placeholderText:root.tr("Поиск по именам и путям…","Search names and paths…"); onTextChanged:{bridge.cancelIntellectusPreview();root.preview=({});root.selectedMaterial=""} } Button { text:root.tr("Контекст","Context"); onClicked:host.openSynapse(0,false) } }
                Sub { Layout.fillWidth:true; text:root.tr("Ранжирование по метаданным · ","Metadata relevance · ")+root.materials.rows.length+" / "+root.materials.total+(root.mission?root.tr(" · Миссия: "," · Mission: ")+root.mission.title:""); maximumLineCount:2; elide:Text.ElideRight }
                ListView { Layout.fillWidth:true; Layout.fillHeight:true; Layout.minimumHeight:60; clip:true; spacing:3; model:root.materials.rows
                    ScrollBar.vertical: ScrollBar {}
                    delegate: ItemDelegate { required property var modelData; width:ListView.view.width; highlighted:root.selectedMaterial===modelData.path; onClicked:root.pickMaterial(modelData.path)
                        contentItem: Column { spacing:2; Label { width:parent.width; text:modelData.name; textFormat:Text.PlainText; color:theme.ink; elide:Text.ElideRight; font.bold:true } Sub { width:parent.width; text:modelData.path+(Intellectus.reason(modelData,root.en)?" · "+Intellectus.reason(modelData,root.en):""); maximumLineCount:1; elide:Text.ElideRight } }
                    }
                }
                RowLayout { Layout.fillWidth:true; visible:!!root.selectedMaterial
                    Button { Layout.fillWidth:true; text:bridge.intellectusPreviewBusy?root.tr("Чтение…","Reading…"):root.tr("Просмотр","Preview"); enabled:!bridge.intellectusPreviewBusy; onClicked:root.showPreview() }
                    Button { Layout.fillWidth:true; text:root.tr("Открыть","Open"); onClicked:host.openProjectFile(root.selectedMaterial) }
                    Button { Layout.fillWidth:true; text:root.tr("В контекст","Stage"); enabled:!bridge.running; onClicked:{root.feedback=bridge.attachProjectContext(root.selectedMaterial)?root.tr("Материал подготовлен","Material staged"):bridge.statusText} }
                    Button { text:"+"; Accessible.name:root.tr("Закрепить файл","Pin file"); onClicked:root.pin("file",root.selectedMaterial,root.selectedMaterial.split('/').pop()) }
                    Button { text:"▦"; Accessible.name:root.tr("На холст","Add to canvas"); ToolTip.visible:hovered; ToolTip.text:Accessible.name; onClicked:root.toCanvas("file",root.selectedMaterial,root.selectedMaterial.split('/').pop()) }
                }
                Sub { Layout.fillWidth:true; visible:root.preview.ok===true; text:root.tr("Снимок с диска · ","Disk snapshot · ")+root.preview.size+root.tr(" байт"," bytes")+(root.preview.truncated?root.tr(" · ограниченный предпросмотр"," · bounded preview"):"")+(root.preview.kind==="metadata"?root.tr(" · только метаданные"," · metadata only"):""); maximumLineCount:2; elide:Text.ElideRight }
                Sub { visible:root.preview.kind==="text"&&!!root.preview.previewNote; Layout.fillWidth:true; text:root.preview.previewNote||""; maximumLineCount:3; elide:Text.ElideRight }
                ScrollView { visible:root.preview.ok===true && root.preview.kind==="text"; Layout.fillWidth:true; Layout.preferredHeight:visible?Math.min(190,root.height*.36):0; clip:true; TextArea { text:root.preview.kind==="text"?root.preview.text:""; readOnly:true; selectByMouse:true; textFormat:TextEdit.PlainText; wrapMode:TextEdit.Wrap; font.family:theme.mono; font.pixelSize:12 } }
                Image { id:artifactImage; visible:root.preview.ok===true&&root.preview.kind==="image"; Layout.fillWidth:true; Layout.preferredHeight:visible?Math.min(190,root.height*.36):0; source:visible?root.preview.source:""; fillMode:Image.PreserveAspectFit; cache:false; asynchronous:true }
                Sub { visible:artifactImage.visible&&artifactImage.status===Image.Error; Layout.fillWidth:true; text:root.tr("Изображение не удалось декодировать","Image decoding failed") }
                Sub { visible:root.preview.kind==="metadata"&&!!root.preview.reason; Layout.fillWidth:true; text:root.preview.reason||"" }
            }
            ColumnLayout {
                spacing:8
                RowLayout { Layout.fillWidth:true; Head { Layout.fillWidth:true; text:root.tr("Сохранённые сессии","Saved sessions") } Button { text:root.tr("Управление","Manage"); onClicked:host.openCognitio() } }
                ListView { Layout.fillWidth:true; Layout.fillHeight:true; clip:true; model:root.dataModel.sessions; spacing:3; ScrollBar.vertical:ScrollBar{}
                    delegate: ItemDelegate { required property var modelData; width:ListView.view.width; highlighted:root.selectedSession===modelData.id; onClicked:root.selectedSession=modelData.id
                        contentItem:Column { spacing:3; Label { width:parent.width; text:modelData.title; textFormat:Text.PlainText; color:theme.ink; elide:Text.ElideRight } Sub { width:parent.width; text:root.sessionKind(modelData); elide:Text.ElideRight } }
                    }
                }
                Sub { Layout.fillWidth:true; text:root.session?(root.session.kind==="draft"&&root.session.chat!==bridge.activeSessionId?root.tr("Черновик другого чата · сначала откройте исходный диалог.","Draft belongs to another chat · open its original conversation first."):root.tr("Восстановление — явное действие. Содержимое открытых черновиков защищено.","Restore is explicit. Existing drafts are protected.")):root.tr("Сохраните черновик, шаблон или закладку в COGNITIO.","Save a draft, template or bookmark in COGNITIO.") }
                RowLayout { Layout.fillWidth:true; visible:!!root.session
                    Button { Layout.fillWidth:true; text:root.tr("Восстановить","Restore"); enabled:!!root.session&&!bridge.running&&!(root.session.kind==="draft"&&root.session.chat!==bridge.activeSessionId); onClicked:{const r=host.restoreCognitioItem(root.selectedSession);root.feedback=r.ok?root.tr("Восстановлено","Restored"):r.error} }
                    Button { Layout.fillWidth:true; text:root.tr("Исходный чат","Original chat"); visible:!!root.session&&root.session.kind==="draft"&&root.session.chat!==bridge.activeSessionId; enabled:!bridge.running; onClicked:{const r=host.openCognitioChat(root.session.chat);if(!r.ok)root.feedback=r.error} }
                    Button { text:"+"; Accessible.name:root.tr("Закрепить сессию","Pin session"); onClicked:root.pin("session",root.selectedSession,root.session.title) }
                    Button { text:"▦"; Accessible.name:root.tr("На холст","Add to canvas"); ToolTip.visible:hovered; ToolTip.text:Accessible.name; onClicked:root.toCanvas("session",root.selectedSession,root.session.title) }
                }
            }
            ColumnLayout {
                spacing:7
                RowLayout { Layout.fillWidth:true; Head { Layout.fillWidth:true; text:root.tr("Миссии и зависимости","Missions and dependencies") } Button { text:root.workflowGraph?root.tr("Список","List"):root.tr("Граф","Graph"); enabled:!root.editingLinks; onClicked:root.workflowGraph=!root.workflowGraph } Button { text:"OPUS"; enabled:!root.editingLinks; onClicked:host.openOpus() } }
                RowLayout { Layout.fillWidth:true; visible:root.workflowGraph&&!root.editingLinks
                    CheckBox { text:root.tr("Только связанные задачи","Related branch only"); checked:root.workflowFocus; onToggled:root.workflowFocus=checked; enabled:!!root.mission }
                    Sub { Layout.fillWidth:true; text:root.tr("Предки и потомки · не весь план","Ancestors and descendants · not the whole plan"); elide:Text.ElideRight; maximumLineCount:1 }
                }
                StackLayout {
                    Layout.fillWidth:true; Layout.fillHeight:true; Layout.minimumHeight:60; visible:!root.editingLinks; currentIndex:root.workflowGraph?1:0
                    ListView { clip:true; model:root.dataModel.tasks; spacing:3; ScrollBar.vertical:ScrollBar{}
                        delegate:ItemDelegate { required property var modelData; width:ListView.view.width; highlighted:root.selectedMission===modelData.id; onClicked:root.selectedMission=modelData.id
                            contentItem:Column { spacing:2; Label { width:parent.width; text:modelData.title; textFormat:Text.PlainText; color:theme.ink; elide:Text.ElideRight } Sub { width:parent.width; text:root.missionState(modelData)+" · L"+modelData.layer; elide:Text.ElideRight } }
                        }
                    }
                    Loader { active:root.visible&&root.section===3&&root.workflowGraph&&!root.editingLinks; sourceComponent:Component { OrchestraGraph { tasks:root.dataModel.tasks; selected:root.selectedMission; en:root.en; focusBranch:root.workflowFocus; onChosen:ident=>root.selectedMission=ident } } }
                }
                Sub { Layout.fillWidth:true; visible:!!root.mission&&!root.editingLinks; text:root.mission?root.tr("Предпосылки: ","Prerequisites: ")+(root.mission.deps.map(id=>{const t=root.dataModel.tasks.find(x=>x.id===id);return t?t.title:id}).join(" · ")||root.tr("нет","none")):""; maximumLineCount:3; elide:Text.ElideRight }
                RowLayout { Layout.fillWidth:true; visible:!!root.mission&&!root.editingLinks
                    Button { Layout.fillWidth:true; text:root.tr("Миссия","Edit mission"); onClicked:host.openIntellectusMission(root.selectedMission,false) }
                    Button { Layout.fillWidth:true; text:root.tr("Запуск…","Launch…"); enabled:!!root.mission&&!root.mission.blocked.length&&root.mission.state!=="done"&&!bridge.running; onClicked:host.openIntellectusMission(root.selectedMission,true) }
                    Button { Layout.fillWidth:true; text:root.tr("Материалы","Materials"); onClicked:{root.section=1;materialQuery.clear()} }
                    Button { text:"+"; Accessible.name:root.tr("Закрепить миссию","Pin mission"); onClicked:root.pin("mission",root.selectedMission,root.mission.title) }
                    Button { text:"▦"; Accessible.name:root.tr("На холст","Add to canvas"); ToolTip.visible:hovered; ToolTip.text:Accessible.name; onClicked:root.toCanvas("mission",root.selectedMission,root.mission.title) }
                }
                Button { Layout.fillWidth:true; visible:!!root.mission&&!root.editingLinks; enabled:!bridge.running; text:root.tr("Изменить связи…","Edit dependencies…"); onClicked:root.beginLinks() }
                ColumnLayout {
                    visible:root.editingLinks; Layout.fillWidth:true; Layout.fillHeight:true; spacing:6
                    Head { Layout.fillWidth:true; text:root.mission?root.mission.title:""; maximumLineCount:2; elide:Text.ElideRight }
                    Sub { Layout.fillWidth:true; text:root.tr("Выберите непосредственные предпосылки. Изменения временные до сохранения.","Select direct prerequisites. Changes are temporary until saved.") }
                    TextField { id:linkSearch; Layout.fillWidth:true; placeholderText:root.tr("Поиск предпосылки…","Find prerequisite…"); onVisibleChanged:if(!visible)clear() }
                    ListView {
                        Layout.fillWidth:true; Layout.fillHeight:true; Layout.minimumHeight:50; clip:true; spacing:2
                        model:root.editingLinks?root.dataModel.tasks.filter(t=>t.id!==root.linkMission&&t.title.toLowerCase().includes(linkSearch.text.toLowerCase())):[]
                        ScrollBar.vertical:ScrollBar{}
                        delegate:CheckDelegate { id:linkChoice; required property var modelData; width:ListView.view.width; text:modelData.title; checked:root.linkDraft.indexOf(modelData.id)!==-1; enabled:!bridge.running; onToggled:root.toggleLink(modelData.id,checked)
                            contentItem:Label { text:linkChoice.text; textFormat:Text.PlainText; color:theme.ink; elide:Text.ElideRight; verticalAlignment:Text.AlignVCenter; rightPadding:linkChoice.indicator?linkChoice.indicator.width+8:8 }
                        }
                    }
                    Sub { Layout.fillWidth:true; text:root.linkImpact.ok?root.tr("Добавлено: ","Added: ")+root.linkImpact.added+root.tr(" · удалено: "," · removed: ")+root.linkImpact.removed+root.tr(" · новые блокировки: "," · newly blocked: ")+root.linkImpact.newlyBlocked+root.tr(" · готовы: "," · newly ready: ")+root.linkImpact.newlyReady:(root.linkImpact.error||""); maximumLineCount:3; elide:Text.ElideRight }
                    ListView { Layout.fillWidth:true; Layout.preferredHeight:Math.min(96,root.height*.18); visible:root.linkImpact.ok===true&&root.linkImpact.changes.length>0; clip:true; model:root.linkImpact.ok?root.linkImpact.changes:[]; ScrollBar.vertical:ScrollBar{}
                        delegate:Sub { required property var modelData; width:ListView.view.width; text:modelData.title+" · L"+modelData.beforeLayer+" → L"+modelData.afterLayer+(modelData.beforeBlocked!==modelData.afterBlocked?(modelData.afterBlocked?root.tr(" · ожидает"," · blocked"):root.tr(" · доступна"," · ready")):""); maximumLineCount:2; elide:Text.ElideRight }
                    }
                    RowLayout { Layout.fillWidth:true
                        Button { Layout.fillWidth:true; text:root.tr("Отмена","Cancel"); onClicked:root.cancelLinks() }
                        Button { Layout.fillWidth:true; text:root.tr("Сохранить связи","Save dependencies"); enabled:root.linkImpact.ok===true&&(root.linkImpact.added+root.linkImpact.removed)>0&&!bridge.running; onClicked:root.saveLinks() }
                    }
                }
                Head { Layout.fillWidth:true; visible:!root.editingLinks; text:root.tr("Последние запуски","Recent runs") }
                ListView { Layout.fillWidth:true; visible:!root.editingLinks; Layout.preferredHeight:Math.min(120,root.height*.24); clip:true; model:root.dataModel.runs.slice(0,12); spacing:2; ScrollBar.vertical:ScrollBar{}
                    delegate:ItemDelegate { required property var modelData; width:ListView.view.width; onClicked:host.openIntellectusRun(modelData.id)
                        contentItem:RowLayout { Label { Layout.fillWidth:true; text:modelData.title; textFormat:Text.PlainText; color:theme.ink; elide:Text.ElideRight } Sub { text:modelData.displayState+" · "+modelData.review } Button { text:"+"; Accessible.name:root.tr("Закрепить запуск","Pin run"); onClicked:root.pin("run",modelData.id,modelData.title) } }
                    }
                }
            }
            SapientiaPage {
                id:sapientiaPage
                host:root.host
                timelineModel:root.dataModel.timeline||({rows:[],total:0,invalid:0,partial:true})
            }
            UniversalisPage { id:canvasPage; host:root.host; workspace:root; dataModel:root.dataModel; canvasActive:root.visible&&root.section===5 }
        }
        Sub { Layout.fillWidth:true; visible:!!root.feedback; text:root.feedback; maximumLineCount:2; elide:Text.ElideRight }
    }
}
